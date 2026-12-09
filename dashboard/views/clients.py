# dashboard/views/clients.py
import plotly.express as px
import streamlit as st

import data
import theme as t

SEG_COLORS = {"VIP": t.AMBER, "Fidèle": t.INDIGO, "Occasionnel": t.CYAN, "Inactif": "#475569"}


def render():
    cli = data.table("dim_clients")
    fv = data.apply_filters(data.table("fait_ventes"))
    t.hero("Clients", "Segmentation et valeur client.")
    if cli.empty:
        st.info("dim_clients vide.")
        return

    actifs = fv.groupby("client_id").agg(ca=("ca_net", "sum"), cmd=("commande_id", "count"))
    c = st.columns(4)
    with c[0]:
        t.kpi("Clients inscrits", t.fmt_int(len(cli)), "🧑‍🤝‍🧑")
    with c[1]:
        t.kpi("Clients actifs", t.fmt_int(len(actifs)), "⚡", "sur la période",
              accent="linear-gradient(90deg,#22D3EE,#34D399)")
    with c[2]:
        t.kpi("Valeur moyenne", t.fmt_mad(actifs["ca"].mean() if len(actifs) else 0, False), "💎",
              "CA par client actif", accent="linear-gradient(90deg,#FBBF24,#F472B6)")
    with c[3]:
        rec = (actifs["cmd"] > 1).mean() if len(actifs) else 0
        t.kpi("Clients récurrents", f"{rec * 100:.0f}%", "🔄", "≥ 2 commandes",
              accent="linear-gradient(90deg,#F472B6,#818CF8)")

    a, b, d = st.columns([1, 1.3, 1])
    with a:
        with st.container(border=True):
            t.section("Segments")
            seg = cli["segment"].value_counts().rename_axis("segment").reset_index(name="nb")
            fig = px.pie(seg, names="segment", values="nb", hole=0.6, color="segment",
                         color_discrete_map=SEG_COLORS)
            fig.update_traces(marker=dict(line=dict(color="#0B1020", width=3)))
            t.chart(fig, 320)
    with b:
        with st.container(border=True):
            t.section("Nouvelles inscriptions", "par mois")
            ins = cli.assign(mois=cli["date_inscription"].astype("datetime64[ns]")
                             .dt.to_period("M").dt.to_timestamp()).groupby("mois").size()
            fig = px.area(ins.rename("nb").reset_index(), x="mois", y="nb", line_shape="spline")
            fig.update_traces(line_color=t.CYAN, fillcolor="rgba(34,211,238,.12)")
            fig.update_layout(xaxis_title=None, yaxis_title=None)
            t.chart(fig, 320)
    with d:
        with st.container(border=True):
            t.section("Clients par ville")
            v = cli["ville"].value_counts().head(10).sort_values()
            fig = px.bar(v.rename("nb").reset_index(), x="nb", y="ville", orientation="h")
            fig.update_traces(marker_color=t.INDIGO, marker_cornerradius=6)
            fig.update_layout(xaxis_title=None, yaxis_title=None)
            t.chart(fig, 320)

    t.section("Meilleurs clients")
    top = cli.sort_values("ca_total", ascending=False).head(25)
    st.dataframe(top[["client_id", "nom_complet", "ville", "segment", "nb_commandes", "ca_total",
                      "derniere_commande", "email"]],
                 hide_index=True, width="stretch", height=360,
                 column_config={
                     "client_id": "ID", "nom_complet": "Client", "ville": "Ville",
                     "segment": "Segment", "nb_commandes": "Commandes",
                     "ca_total": st.column_config.ProgressColumn(
                         "CA", format="%.0f MAD", min_value=0,
                         max_value=float(top["ca_total"].max() or 1)),
                     "derniere_commande": st.column_config.DatetimeColumn(
                         "Dernière commande", format="DD/MM/YYYY"),
                     "email": "Email"})
