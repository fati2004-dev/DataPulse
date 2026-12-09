# dashboard/views/ventes.py
import pandas as pd
import plotly.express as px
import streamlit as st

import data
import theme as t

JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]


def render():
    fv = data.apply_filters(data.table("fait_ventes"))
    ca = fv[fv["est_ca"]]
    t.hero("Ventes & Produits", "Quels produits et catégories portent le chiffre d'affaires ?")

    c = st.columns(4)
    with c[0]:
        t.kpi("Articles vendus", t.fmt_int(ca["quantite"].sum()), "📦")
    with c[1]:
        t.kpi("Produits vendus", t.fmt_int(ca["produit_id"].nunique()), "🏷️",
              accent="linear-gradient(90deg,#22D3EE,#34D399)")
    with c[2]:
        t.kpi("Prix moyen", t.fmt_mad(ca["prix_unitaire"].mean() if len(ca) else 0, False), "💳",
              accent="linear-gradient(90deg,#F472B6,#818CF8)")
    with c[3]:
        t.kpi("Qté / commande", f"{ca['quantite'].mean() if len(ca) else 0:.2f}", "🛍️",
              accent="linear-gradient(90deg,#FBBF24,#FB7185)")

    n = st.slider("Nombre de produits dans le classement", 5, 20, 10)
    left, right = st.columns([1.3, 1])
    with left:
        with st.container(border=True):
            t.section(f"Top {n} produits", "par chiffre d'affaires")
            top = (ca.groupby(["produit_nom", "categorie"])
                   .agg(ca=("montant_total", "sum"), qte=("quantite", "sum"))
                   .reset_index().nlargest(n, "ca").sort_values("ca"))
            fig = px.bar(top, x="ca", y="produit_nom", color="categorie", orientation="h",
                         custom_data=["qte"])
            fig.update_traces(marker_cornerradius=6, hovertemplate=(
                "%{y}<br>%{x:,.0f} MAD · %{customdata[0]} unités<extra></extra>"))
            fig.update_layout(xaxis_title="MAD", yaxis_title=None,
                              legend=dict(title=None, y=1.08, x=1, xanchor="right"))
            t.chart(fig, 30 * n + 120)
    with right:
        with st.container(border=True):
            t.section("Répartition catégorie → produit")
            tm = ca.groupby(["categorie", "produit_nom"])["montant_total"].sum().reset_index()
            fig = px.treemap(tm, path=[px.Constant("Toutes"), "categorie", "produit_nom"],
                             values="montant_total", color="categorie")
            fig.update_traces(root_color="rgba(0,0,0,0)", marker=dict(cornerradius=6),
                              hovertemplate="%{label}<br>%{value:,.0f} MAD<extra></extra>")
            fig.update_layout(margin=dict(t=10, l=0, r=0, b=0))
            t.chart(fig, 30 * n + 120)

    a, b = st.columns([1.4, 1])
    with a:
        with st.container(border=True):
            t.section("Quand achètent les clients ?", "nombre de commandes par jour et heure")
            hm = (fv.groupby(["jour_semaine", "heure"]).size().rename("nb").reset_index()
                  .pivot(index="jour_semaine", columns="heure", values="nb")
                  .reindex(index=JOURS, columns=range(24)).fillna(0))
            fig = px.imshow(hm, aspect="auto", color_continuous_scale=[
                "#0F172A", "#312E81", "#6366F1", "#22D3EE"], labels=dict(color="Commandes"))
            fig.update_layout(xaxis_title="Heure", yaxis_title=None, coloraxis_showscale=False)
            fig.update_xaxes(dtick=2)
            t.chart(fig, 320)
    with b:
        with st.container(border=True):
            t.section("CA mensuel par catégorie")
            m = ca.assign(mois=ca["date"].dt.to_period("M").dt.to_timestamp()).groupby(
                ["mois", "categorie"])["montant_total"].sum().reset_index()
            fig = px.area(m, x="mois", y="montant_total", color="categorie", line_shape="spline")
            fig.update_layout(xaxis_title=None, yaxis_title="MAD", legend=dict(title=None))
            t.chart(fig, 320)

    t.section("Catalogue produits", "performance, stock et alertes")
    prd = data.table("dim_produits")
    if len(prd):
        p = prd.sort_values("ca", ascending=False)
        st.dataframe(
            p[["produit_id", "nom", "categorie", "prix_unitaire", "qte_vendue", "ca",
               "stock_actuel", "alerte_stock"]],
            hide_index=True, width="stretch", height=380,
            column_config={
                "produit_id": "ID", "nom": "Produit", "categorie": "Catégorie",
                "prix_unitaire": st.column_config.NumberColumn("Prix", format="%.2f MAD"),
                "qte_vendue": "Qté vendue",
                "ca": st.column_config.ProgressColumn(
                    "CA", format="%.0f MAD", min_value=0, max_value=float(p["ca"].max() or 1)),
                "stock_actuel": st.column_config.NumberColumn("Stock"),
                "alerte_stock": st.column_config.CheckboxColumn("Alerte")})
