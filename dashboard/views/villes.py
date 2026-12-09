# dashboard/views/villes.py
import plotly.express as px
import streamlit as st

import data
import theme as t
from pipeline.config import VILLES_COORDS


def render():
    fv = data.apply_filters(data.table("fait_ventes"))
    t.hero("Villes", "Performance géographique des ventes au Maroc.")

    g = (fv.groupby("ville_livraison")
         .agg(ca=("ca_net", "sum"), commandes=("commande_id", "count"),
              annulees=("est_annulee", "sum"), clients=("client_id", "nunique"))
         .reset_index().rename(columns={"ville_livraison": "ville"}))
    g["taux_annulation"] = g["annulees"] / g["commandes"]
    g["panier"] = g["ca"] / (g["commandes"] - g["annulees"]).clip(lower=1)
    g["lat"] = g["ville"].map(lambda v: VILLES_COORDS.get(v, (None, None))[0])
    g["lon"] = g["ville"].map(lambda v: VILLES_COORDS.get(v, (None, None))[1])
    g = g.sort_values("ca", ascending=False)

    if g.empty:
        st.info("Aucune donnée pour cette sélection.")
        return
    best = g.iloc[0]
    c = st.columns(4)
    with c[0]:
        t.kpi("Villes servies", str((g["ville"] != "Inconnue").sum()), "📍")
    with c[1]:
        t.kpi("Ville leader", best["ville"], "🏆", t.fmt_mad(best["ca"]),
              accent="linear-gradient(90deg,#FBBF24,#F472B6)")
    with c[2]:
        part = best["ca"] / g["ca"].sum() if g["ca"].sum() else 0
        t.kpi("Part de la n°1", f"{part * 100:.1f}%", "🥧", "du CA total",
              accent="linear-gradient(90deg,#22D3EE,#34D399)")
    with c[3]:
        worst = g[g["commandes"] >= 5].sort_values("taux_annulation").iloc[-1]
        t.kpi("Plus d'annulations", worst["ville"], "⚠️",
              f"{worst['taux_annulation'] * 100:.0f}% des commandes",
              accent="linear-gradient(90deg,#FB7185,#FBBF24)")

    left, right = st.columns([1.35, 1])
    with left:
        with st.container(border=True):
            t.section("Carte du chiffre d'affaires", "taille = CA, couleur = taux d'annulation")
            geo = g.dropna(subset=["lat"])
            fig = px.scatter_map(geo, lat="lat", lon="lon", size="ca", color="taux_annulation",
                                 hover_name="ville", size_max=55, zoom=4.6,
                                 center=dict(lat=32.6, lon=-6.6),
                                 color_continuous_scale=["#34D399", "#FBBF24", "#FB7185"],
                                 custom_data=["ca", "commandes", "taux_annulation"],
                                 map_style="carto-darkmatter")
            fig.update_traces(hovertemplate=(
                "<b>%{hovertext}</b><br>CA : %{customdata[0]:,.0f} MAD<br>"
                "Commandes : %{customdata[1]}<br>Annulation : %{customdata[2]:.0%}<extra></extra>"))
            fig.update_layout(margin=dict(l=0, r=0, t=0, b=0),
                              coloraxis_colorbar=dict(title="Annul.", tickformat=".0%",
                                                      thickness=10))
            t.chart(fig, 520)
    with right:
        with st.container(border=True):
            t.section("Classement des villes")
            st.dataframe(
                g[["ville", "ca", "commandes", "clients", "panier", "taux_annulation"]],
                hide_index=True, width="stretch", height=470,
                column_config={
                    "ville": "Ville",
                    "ca": st.column_config.ProgressColumn("CA", format="%.0f MAD", min_value=0,
                                                          max_value=float(g["ca"].max())),
                    "commandes": "Cmd", "clients": "Clients",
                    "panier": st.column_config.NumberColumn("Panier", format="%.0f MAD"),
                    "taux_annulation": st.column_config.NumberColumn("Annul.", format="percent")})

    with st.container(border=True):
        t.section("CA par ville et catégorie")
        ca = fv[fv["est_ca"]]
        pv = ca.pivot_table(index="ville_livraison", columns="categorie", values="montant_total",
                            aggfunc="sum", fill_value=0)
        pv = pv.loc[pv.sum(axis=1).sort_values(ascending=False).index]
        fig = px.bar(pv.reset_index().melt(id_vars="ville_livraison", value_name="ca"),
                     x="ville_livraison", y="ca", color="categorie", barmode="group")
        fig.update_traces(marker_cornerradius=5)
        fig.update_layout(xaxis_title=None, yaxis_title="MAD", legend=dict(title=None))
        t.chart(fig, 340)
