# dashboard/views/annulations.py
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import data
import theme as t


def render():
    fv = data.apply_filters(data.table("fait_ventes"))
    an = fv[fv["est_annulee"]]
    t.hero("Annulations & Remboursements", "Comprendre les pertes de chiffre d'affaires.")

    taux = len(an) / len(fv) if len(fv) else 0
    c = st.columns(4)
    with c[0]:
        t.kpi("Commandes annulées", t.fmt_int(len(an)), "❌", f"sur {len(fv)} commandes",
              accent="linear-gradient(90deg,#FB7185,#F472B6)")
    with c[1]:
        t.kpi("Taux d'annulation", f"{taux * 100:.1f}%", "📉",
              accent="linear-gradient(90deg,#FBBF24,#FB7185)")
    with c[2]:
        t.kpi("CA perdu", t.fmt_mad(an["montant_total"].sum()), "💸",
              "montant des commandes annulées", accent="linear-gradient(90deg,#F472B6,#818CF8)")
    with c[3]:
        t.kpi("Montant remboursé", t.fmt_mad(an["montant_rembourse"].fillna(0).sum()), "🔁",
              f"{(fv['statut'] == 'remboursée').sum()} remboursements")

    left, right = st.columns([1.4, 1])
    with left:
        with st.container(border=True):
            t.section("Évolution mensuelle", "volume et taux d'annulation")
            m = fv.assign(mois=fv["date"].dt.to_period("M").dt.to_timestamp()).groupby("mois").agg(
                total=("commande_id", "count"), annulees=("est_annulee", "sum")).reset_index()
            m["taux"] = m["annulees"] / m["total"]
            fig = go.Figure()
            fig.add_bar(x=m["mois"], y=m["annulees"], name="Annulées",
                        marker=dict(color="rgba(251,113,133,.55)", cornerradius=6))
            fig.add_scatter(x=m["mois"], y=m["taux"], name="Taux", yaxis="y2", mode="lines+markers",
                            line=dict(color=t.AMBER, width=3, shape="spline"))
            fig.update_layout(yaxis=dict(title="Commandes"),
                              yaxis2=dict(title="Taux", overlaying="y", side="right",
                                          tickformat=".0%", showgrid=False),
                              legend=dict(y=1.1, x=1, xanchor="right"))
            t.chart(fig, 340)
    with right:
        with st.container(border=True):
            t.section("Motifs d'annulation")
            mot = (an.assign(motif=an["motif_annulation"].fillna("non renseigné"))
                   .groupby("motif").size().rename("nb").reset_index().sort_values("nb"))
            fig = px.bar(mot, x="nb", y="motif", orientation="h", text="nb",
                         color="nb", color_continuous_scale=["#7F1D1D", t.ROSE])
            fig.update_traces(marker_cornerradius=6, textposition="outside")
            fig.update_layout(coloraxis_showscale=False, xaxis_title=None, yaxis_title=None)
            t.chart(fig, 340)

    a, b = st.columns(2)
    with a:
        with st.container(border=True):
            t.section("Taux d'annulation par catégorie")
            cat = fv.groupby("categorie")["est_annulee"].mean().reset_index()
            fig = px.bar(cat, x="categorie", y="est_annulee", color="categorie", text_auto=".0%")
            fig.update_traces(marker_cornerradius=8)
            fig.update_layout(showlegend=False, yaxis_tickformat=".0%", xaxis_title=None,
                              yaxis_title=None)
            t.chart(fig, 300)
    with b:
        with st.container(border=True):
            t.section("Annulé vs remboursé par moyen de paiement")
            mp = an.groupby(["moyen_paiement", "statut"]).size().rename("nb").reset_index()
            fig = px.bar(mp, x="moyen_paiement", y="nb", color="statut", barmode="stack",
                         color_discrete_map=t.STATUT_COLORS)
            fig.update_traces(marker_cornerradius=5)
            fig.update_layout(xaxis_title=None, yaxis_title=None, legend=dict(title=None))
            t.chart(fig, 300)

    t.section("Détail des commandes annulées")
    st.dataframe(an.sort_values("date_commande", ascending=False)[
        ["commande_id", "date_commande", "client_nom", "produit_nom", "ville_livraison",
         "montant_total", "statut", "motif_annulation", "montant_rembourse"]],
        hide_index=True, width="stretch", height=320,
        column_config={
            "date_commande": st.column_config.DatetimeColumn("Date", format="DD/MM/YYYY"),
            "montant_total": st.column_config.NumberColumn("Montant", format="%.2f MAD"),
            "montant_rembourse": st.column_config.NumberColumn("Remboursé", format="%.2f MAD"),
            "motif_annulation": "Motif", "client_nom": "Client", "produit_nom": "Produit",
            "ville_livraison": "Ville", "commande_id": "Commande", "statut": "Statut"})
