# dashboard/views/overview.py
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import data
import theme as t


def render():
    fv_all = data.table("fait_ventes")
    fv = data.apply_filters(fv_all)
    prev = data.previous_period(fv_all)
    ca, ca_p = fv[fv["est_ca"]], prev[prev["est_ca"]]

    t.hero("Vue d'ensemble", "Indicateurs clés calculés sur les données dédupliquées et validées "
           "(couche Gold).", [(f"{len(fv)} commandes", ""),
                              (f"Source : {data.source()}", "ok")])

    ca_net, ca_net_p = ca["montant_total"].sum(), ca_p["montant_total"].sum()
    panier = ca["montant_total"].mean() if len(ca) else 0
    panier_p = ca_p["montant_total"].mean() if len(ca_p) else 0
    taux = fv["est_annulee"].mean() if len(fv) else 0
    taux_p = prev["est_annulee"].mean() if len(prev) else 0
    cols = st.columns(5)
    with cols[0]:
        t.kpi("Chiffre d'affaires", t.fmt_mad(ca_net), "💰", "commandes payées/expédiées/livrées",
              data.delta(ca_net, ca_net_p))
    with cols[1]:
        t.kpi("Commandes", t.fmt_int(len(fv)), "🧾", f"{len(ca)} facturées",
              data.delta(len(fv), len(prev)), accent="linear-gradient(90deg,#22D3EE,#34D399)")
    with cols[2]:
        t.kpi("Panier moyen", t.fmt_mad(panier, compact=False), "🛒", "par commande facturée",
              data.delta(panier, panier_p), accent="linear-gradient(90deg,#F472B6,#818CF8)")
    with cols[3]:
        t.kpi("Clients actifs", t.fmt_int(fv["client_id"].nunique()), "👥",
              f"{int(ca['quantite'].sum())} articles vendus",
              data.delta(fv["client_id"].nunique(), prev["client_id"].nunique()),
              accent="linear-gradient(90deg,#34D399,#22D3EE)")
    with cols[4]:
        t.kpi("Taux d'annulation", f"{taux * 100:.1f}%", "↩️", "annulées + remboursées",
              data.delta(taux, taux_p), invert=True,
              accent="linear-gradient(90deg,#FB7185,#FBBF24)")

    left, right = st.columns([2.2, 1])
    with left:
        with st.container(border=True):
            t.section("Évolution du chiffre d'affaires", "quotidien + moyenne mobile 7 jours")
            daily = (fv.groupby("date")["ca_net"].sum()
                     .reindex(pd.date_range(fv["date"].min(), fv["date"].max()), fill_value=0)
                     .rename_axis("date").reset_index()) if len(fv) else pd.DataFrame(
                         {"date": [], "ca_net": []})
            daily["mm7"] = daily["ca_net"].rolling(7, min_periods=1).mean()
            fig = go.Figure()
            fig.add_bar(x=daily["date"], y=daily["ca_net"], name="CA du jour",
                        marker_color="rgba(129,140,248,.35)",
                        hovertemplate="%{x|%d %b %Y}<br>%{y:,.0f} MAD<extra></extra>")
            fig.add_scatter(x=daily["date"], y=daily["mm7"], name="Moyenne 7 j", mode="lines",
                            line=dict(color=t.CYAN, width=3, shape="spline"),
                            fill="tozeroy", fillcolor="rgba(34,211,238,.08)",
                            hovertemplate="%{y:,.0f} MAD<extra>MM7</extra>")
            fig.update_layout(yaxis_title="MAD", bargap=0.15,
                              legend=dict(y=1.08, x=1, xanchor="right"))
            t.chart(fig, 340)
    with right:
        with st.container(border=True):
            t.section("CA par catégorie")
            cat = ca.groupby("categorie")["montant_total"].sum().reset_index()
            fig = px.pie(cat, names="categorie", values="montant_total", hole=0.62)
            fig.update_traces(textinfo="percent", marker=dict(line=dict(color="#0B1020", width=3)),
                              hovertemplate="%{label}<br>%{value:,.0f} MAD<extra></extra>")
            fig.add_annotation(text=f"<b>{t.fmt_mad(ca_net)}</b><br><span style='color:#94A3B8'>"
                               "CA net</span>", showarrow=False, font=dict(size=15))
            fig.update_layout(legend=dict(y=-0.05))
            t.chart(fig, 340)

    c1, c2, c3 = st.columns([1, 1, 1])
    with c1:
        with st.container(border=True):
            t.section("Commandes par statut")
            st_df = fv.groupby("statut").size().rename("nb").reset_index().sort_values("nb")
            fig = px.bar(st_df, x="nb", y="statut", orientation="h", color="statut",
                         color_discrete_map=t.STATUT_COLORS, text="nb")
            fig.update_layout(showlegend=False, xaxis_title=None, yaxis_title=None)
            fig.update_traces(textposition="outside", marker_cornerradius=6)
            t.chart(fig, 280)
    with c2:
        with st.container(border=True):
            t.section("Top 5 villes", "par CA")
            v = (ca.groupby("ville_livraison")["montant_total"].sum().nlargest(5)
                 .sort_values().reset_index())
            fig = px.bar(v, x="montant_total", y="ville_livraison", orientation="h",
                         color="montant_total", color_continuous_scale=["#312E81", t.CYAN])
            fig.update_layout(coloraxis_showscale=False, xaxis_title=None, yaxis_title=None)
            fig.update_traces(marker_cornerradius=6,
                              hovertemplate="%{y}<br>%{x:,.0f} MAD<extra></extra>")
            t.chart(fig, 280)
    with c3:
        with st.container(border=True):
            t.section("À retenir")
            if len(ca):
                top_v = ca.groupby("ville_livraison")["montant_total"].sum().idxmax()
                top_p = ca.groupby("produit_nom")["montant_total"].sum()
                best_day = ca.groupby("jour_semaine")["montant_total"].sum().idxmax()
                pay = ca["moyen_paiement"].value_counts(normalize=True)
                t.insight("Ville n°1", f"<b>{top_v}</b> génère le plus de chiffre d'affaires.")
                t.insight("Produit star", f"<b>{top_p.idxmax()}</b> — {t.fmt_mad(top_p.max())}")
                t.insight("Meilleur jour", f"Le <b>{best_day.lower()}</b> concentre le plus de ventes.")
                t.insight("Paiement préféré", f"<b>{pay.index[0]}</b> ({pay.iloc[0] * 100:.0f}% "
                          "des commandes facturées)")
            else:
                st.info("Aucune vente sur la sélection.")

    t.section("Dernières commandes")
    recent = fv.sort_values("date_commande", ascending=False).head(12)
    st.dataframe(
        recent[["commande_id", "date_commande", "client_nom", "produit_nom", "categorie",
                "ville_livraison", "quantite", "montant_total", "statut"]],
        hide_index=True, width="stretch",
        column_config={
            "commande_id": "Commande", "client_nom": "Client", "produit_nom": "Produit",
            "categorie": "Catégorie", "ville_livraison": "Ville", "quantite": "Qté",
            "date_commande": st.column_config.DatetimeColumn("Date", format="DD/MM/YYYY HH:mm"),
            "montant_total": st.column_config.NumberColumn("Montant", format="%.2f MAD"),
            "statut": "Statut"})
