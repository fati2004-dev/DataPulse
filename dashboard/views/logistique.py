# dashboard/views/logistique.py
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import data
import theme as t
from pipeline.config import SEUIL_ALERTE_STOCK


def render():
    fv = data.apply_filters(data.table("fait_ventes"))
    liv = fv.dropna(subset=["transporteur"])
    prd = data.table("dim_produits")
    t.hero("Livraisons & Stock", "Performance des transporteurs et niveaux de stock.")

    c = st.columns(4)
    with c[0]:
        t.kpi("Expéditions", t.fmt_int(len(liv)), "🚚")
    with c[1]:
        t.kpi("Délai moyen", f"{liv['delai_jours'].mean() if len(liv) else 0:.1f} j", "⏱️",
              accent="linear-gradient(90deg,#22D3EE,#34D399)")
    with c[2]:
        ret = (liv["statut_livraison"] == "retournée").mean() if len(liv) else 0
        t.kpi("Taux de retour", f"{ret * 100:.1f}%", "📦", invert=True,
              accent="linear-gradient(90deg,#FB7185,#FBBF24)")
    with c[3]:
        n_alert = int(prd["alerte_stock"].sum()) if len(prd) else 0
        t.kpi("Alertes stock", str(n_alert), "🚨", f"stock < {SEUIL_ALERTE_STOCK} unités",
              accent="linear-gradient(90deg,#FBBF24,#FB7185)")

    a, b = st.columns(2)
    with a:
        with st.container(border=True):
            t.section("Transporteurs", "statut des livraisons")
            s = liv.groupby(["transporteur", "statut_livraison"]).size().rename("nb").reset_index()
            fig = px.bar(s, x="transporteur", y="nb", color="statut_livraison", barmode="stack",
                         color_discrete_map={"livrée": t.EMERALD, "en cours": t.CYAN,
                                             "retournée": t.ROSE})
            fig.update_traces(marker_cornerradius=5)
            fig.update_layout(xaxis_title=None, yaxis_title=None, legend=dict(title=None))
            t.chart(fig, 320)
    with b:
        with st.container(border=True):
            t.section("Délai moyen par transporteur", "jours")
            d = liv.groupby("transporteur")["delai_jours"].mean().sort_values().reset_index()
            fig = go.Figure()
            fig.add_scatter(x=d["delai_jours"], y=d["transporteur"], mode="markers+text",
                            marker=dict(size=22, color=d["delai_jours"],
                                        colorscale=[[0, t.EMERALD], [1, t.ROSE]]),
                            text=d["delai_jours"].round(1), textposition="middle right",
                            texttemplate="  %{text} j")
            for _, r in d.iterrows():
                fig.add_shape(type="line", x0=0, x1=r["delai_jours"], y0=r["transporteur"],
                              y1=r["transporteur"], line=dict(color="rgba(148,163,184,.3)", width=3))
            fig.update_layout(xaxis=dict(range=[0, max(d["delai_jours"].max() * 1.3, 1)]),
                              showlegend=False)
            t.chart(fig, 320)

    t.section("Niveaux de stock", f"seuil d'alerte : {SEUIL_ALERTE_STOCK} unités")
    if len(prd):
        p = prd.sort_values("stock_actuel").head(25)
        fig = px.bar(p, x="nom", y="stock_actuel",
                     color=p["alerte_stock"].map({True: "En alerte", False: "OK"}),
                     color_discrete_map={"En alerte": t.ROSE, "OK": t.INDIGO})
        fig.add_hline(y=SEUIL_ALERTE_STOCK, line_dash="dot", line_color=t.AMBER,
                      annotation_text="seuil", annotation_font_color=t.AMBER)
        fig.update_traces(marker_cornerradius=5)
        fig.update_layout(xaxis_title=None, yaxis_title="Unités", legend=dict(title=None))
        with st.container(border=True):
            t.chart(fig, 340)
        alert = prd[prd["alerte_stock"]]
        if len(alert):
            st.error(f"{len(alert)} produit(s) à réapprovisionner : "
                     + ", ".join(f"**{n}** ({s} u.)" for n, s in
                                 zip(alert["nom"], alert["stock_actuel"])), icon="🚨")
