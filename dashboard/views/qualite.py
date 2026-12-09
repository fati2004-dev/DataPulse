# dashboard/views/qualite.py
import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import data
import theme as t
from pipeline.bronze import read_bronze


def _silver_stats() -> dict:
    for run in reversed(data.runs()):
        for s in run.get("steps", []):
            if s["step"] == "silver" and s["status"] == "success":
                return s["result"]
    return {}


def render():
    t.hero("Qualité des données & architecture Medallion",
           "Du brut au fiable : chaque ligne est tracée, dédupliquée, validée ou mise en quarantaine.")
    stats = _silver_stats()
    q = data.quarantine()
    if not stats:
        st.info("Lancez le pipeline pour afficher les statistiques de qualité.")
        return

    tot = {k: sum(s.get(k, 0) for s in stats.values())
           for k in ["bronze", "doublons_exacts", "doublons_cle", "quarantaine", "silver"]}
    gold_rows = len(data.table("fait_ventes"))

    # ── Flux Medallion ──
    nodes = [("BRONZE", t.LAYER_COLORS["bronze"], tot["bronze"], "Parquet brut · partitions par date"),
             ("SILVER", t.LAYER_COLORS["silver"], tot["silver"], "nettoyé · typé · dédupliqué"),
             ("GOLD", t.LAYER_COLORS["gold"], gold_rows, "fait_ventes enrichi + agrégats"),
             ("MONGODB", "#34D399", gold_rows if data.source() == "mongodb" else "—",
              "entrepôt documentaire · upsert")]
    html = '<div class="dp-flow">'
    for i, (name, col, n, d) in enumerate(nodes):
        if i:
            html += '<div class="dp-arrow">➜</div>'
        n_txt = f"{n:,}".replace(",", " ") if isinstance(n, int) else n
        html += (f'<div class="dp-node" style="border-top:3px solid {col}"><div class="t" '
                 f'style="color:{col}">{name}</div><div class="n">{n_txt}</div>'
                 f'<div class="d">{d}</div></div>')
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)
    st.write("")

    c = st.columns(4)
    with c[0]:
        t.kpi("Doublons exacts supprimés", t.fmt_int(tot["doublons_exacts"]), "🧬",
              accent="linear-gradient(90deg,#D97706,#FBBF24)")
    with c[1]:
        t.kpi("Conflits de clé résolus", t.fmt_int(tot["doublons_cle"]), "🔑",
              "même clé métier, version la plus récente gardée")
    with c[2]:
        t.kpi("En quarantaine", t.fmt_int(tot["quarantaine"]), "🛡️",
              f"{tot['quarantaine'] / max(tot['bronze'], 1) * 100:.1f}% du brut",
              accent="linear-gradient(90deg,#FB7185,#F472B6)")
    with c[3]:
        valid = tot["silver"] / max(tot["silver"] + tot["quarantaine"], 1)
        t.kpi("Taux de validité", f"{valid * 100:.1f}%", "✅", "lignes uniques acceptées",
              accent="linear-gradient(90deg,#34D399,#22D3EE)")

    tab1, tab2, tab3 = st.tabs(["Bronze → Silver par table", "Quarantaine", "Démo commande #1042"])
    with tab1:
        df = pd.DataFrame(stats).T.reset_index(names="table")
        fig = go.Figure()
        for col, name, color in [("silver", "Gardées (Silver)", t.EMERALD),
                                 ("doublons_exacts", "Doublons exacts", t.AMBER),
                                 ("doublons_cle", "Conflits de clé", t.PINK),
                                 ("quarantaine", "Quarantaine", t.ROSE)]:
            fig.add_bar(y=df["table"], x=df[col], name=name, orientation="h",
                        marker=dict(color=color, cornerradius=4))
        fig.update_layout(barmode="stack", xaxis_title="Lignes Bronze",
                          legend=dict(y=1.12, x=0, xanchor="left"))
        with st.container(border=True):
            t.chart(fig, 380)
        st.dataframe(df, hide_index=True, width="stretch")

    with tab2:
        if q.empty:
            st.success("Aucun enregistrement en quarantaine.")
        else:
            a, b = st.columns([1, 1])
            with a:
                with st.container(border=True):
                    t.section("Rejets par raison")
                    r = q.groupby(["raison_rejet", "table_source"]).size().rename("nb").reset_index()
                    fig = px.bar(r, x="nb", y="raison_rejet", color="table_source",
                                 orientation="h")
                    fig.update_traces(marker_cornerradius=5)
                    fig.update_layout(yaxis_title=None, xaxis_title=None, legend=dict(title=None))
                    t.chart(fig, 300)
            with b:
                with st.container(border=True):
                    t.section("Rejets par table")
                    r2 = q["table_source"].value_counts().rename_axis("table").reset_index(name="nb")
                    fig = px.pie(r2, names="table", values="nb", hole=0.6)
                    fig.update_traces(marker=dict(line=dict(color="#0B1020", width=3)))
                    t.chart(fig, 300)
            t.section("Explorer la quarantaine")
            f1, f2 = st.columns(2)
            tsel = f1.multiselect("Table", sorted(q["table_source"].unique()))
            rsel = f2.multiselect("Raison", sorted(q["raison_rejet"].unique()))
            mask = pd.Series(True, index=q.index)
            if tsel:
                mask &= q["table_source"].isin(tsel)
            if rsel:
                mask &= q["raison_rejet"].isin(rsel)
            qq = q[mask]
            payload = pd.json_normalize(qq["payload"].map(json.loads).tolist())
            view = pd.concat([qq[["table_source", "cle_metier", "raisons"]].reset_index(drop=True),
                              payload.add_prefix("· ")], axis=1)
            st.dataframe(view, hide_index=True, width="stretch", height=320)

    with tab3:
        b = read_bronze("commandes")
        raw = b[b["commande_id"] == "CMD01042"]
        fv = data.table("fait_ventes")
        gold = fv[fv["commande_id"] == "CMD01042"]
        naive = pd.to_numeric(raw["montant_total"], errors="coerce").sum()
        st.markdown("La commande **#1042** (2 casques sans fil à 350 MAD) arrive plusieurs fois "
                    "dans les sources. Sans déduplication, son montant serait compté autant de fois.")
        c1, c2, c3 = st.columns(3)
        with c1:
            t.kpi("Lignes en Bronze", str(len(raw)), "🥉", "toutes partitions confondues",
                  accent="linear-gradient(90deg,#D97706,#FBBF24)")
        with c2:
            t.kpi("Somme naïve", t.fmt_mad(naive, False), "❌", "si on additionnait le brut",
                  accent="linear-gradient(90deg,#FB7185,#F472B6)")
        with c3:
            t.kpi("Comptée en Gold", t.fmt_mad(gold["montant_total"].sum(), False), "✅",
                  f"{len(gold)} document · upsert sur commande_id",
                  accent="linear-gradient(90deg,#34D399,#22D3EE)")
        st.dataframe(raw.drop(columns=[c for c in raw.columns if c.startswith("_")
                                       and c not in ("_ingested_at", "_batch_id")]),
                     hide_index=True, width="stretch")
