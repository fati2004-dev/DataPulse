# dashboard/app.py
"""
DataPulse — tableau de bord décisionnel (Streamlit).

Lancement :  streamlit run dashboard/app.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT), str(ROOT / "dashboard")):
    if p not in sys.path:
        sys.path.insert(0, p)

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

st.set_page_config(page_title="DataPulse — Dashboard", page_icon="📊", layout="wide",
                   initial_sidebar_state="expanded")

import data  # noqa: E402
import theme  # noqa: E402
from views import (annulations, clients, logistique, overview, pipeline_page,  # noqa: E402
                   qualite, rapports, ventes, villes)

theme.inject_css()

fv_all = data.table("fait_ventes")

# ── Sidebar : marque + filtres globaux ──────────────────
st.logo(str(ROOT / "dashboard" / "assets" / "logo.svg"), size="large")

if fv_all.empty:
    st.warning("Aucune donnée Gold. Lancez d'abord : `python -m pipeline.run_pipeline`")
    if st.button("Lancer le pipeline maintenant", type="primary"):
        from pipeline.run_pipeline import run_pipeline
        with st.spinner("Exécution Bronze → Silver → Gold…"):
            run_pipeline(trigger="dashboard")
        data.clear_cache()
        st.rerun()
    st.stop()

dmin, dmax = fv_all["date"].min().date(), fv_all["date"].max().date()

pages = {
    "Analyse": [
        st.Page(overview.render, title="Vue d'ensemble", icon=":material/space_dashboard:",
                url_path="overview", default=True),
        st.Page(ventes.render, title="Ventes & Produits", icon=":material/shopping_bag:",
                url_path="ventes"),
        st.Page(villes.render, title="Villes", icon=":material/map:", url_path="villes"),
        st.Page(annulations.render, title="Annulations", icon=":material/assignment_return:",
                url_path="annulations"),
        st.Page(clients.render, title="Clients", icon=":material/group:", url_path="clients"),
        st.Page(logistique.render, title="Livraisons & Stock",
                icon=":material/local_shipping:", url_path="logistique"),
    ],
    "Plateforme data": [
        st.Page(qualite.render, title="Qualité & Medallion", icon=":material/verified:",
                url_path="qualite"),
        st.Page(pipeline_page.render, title="Pipeline & Monitoring",
                icon=":material/account_tree:", url_path="pipeline"),
        st.Page(rapports.render, title="Rapports Excel", icon=":material/table_view:",
                url_path="rapports"),
    ],
}
nav = st.navigation(pages)

with st.sidebar:
    st.markdown("##### Filtres")
    dates = st.date_input("Période", value=(dmin, dmax), min_value=dmin, max_value=dmax,
                          format="DD/MM/YYYY")
    preset = st.segmented_control("Raccourci", ["30 j", "90 j", "Tout"], default=None,
                                  label_visibility="collapsed")
    if preset == "30 j":
        dates = (max(dmin, (pd.Timestamp(dmax) - pd.Timedelta(days=29)).date()), dmax)
    elif preset == "90 j":
        dates = (max(dmin, (pd.Timestamp(dmax) - pd.Timedelta(days=89)).date()), dmax)
    elif preset == "Tout":
        dates = (dmin, dmax)
    villes_opts = sorted(fv_all["ville_livraison"].dropna().unique())
    cats_opts = sorted(fv_all["categorie"].dropna().unique())
    statuts_opts = sorted(fv_all["statut"].dropna().unique())
    sel_villes = st.multiselect("Villes", villes_opts, placeholder="Toutes")
    sel_cats = st.multiselect("Catégories", cats_opts, placeholder="Toutes")
    sel_statuts = st.multiselect("Statuts", statuts_opts, placeholder="Tous")
    st.session_state["filters"] = {"dates": dates if isinstance(dates, tuple) else (dates,),
                                   "villes": sel_villes, "categories": sel_cats,
                                   "statuts": sel_statuts}

    st.divider()
    src = data.source()
    chip = ("ok", "MongoDB connecté") if src == "mongodb" else ("warn", "Mode Parquet (Gold)")
    st.markdown(f'<span class="dp-chip {chip[0]}"><span class="dp-dot"></span>{chip[1]}</span>',
                unsafe_allow_html=True)
    runs = data.runs()
    if runs:
        last = runs[-1]
        st.caption(f"Dernier run : {last['started_at'][:16].replace('T', ' ')} UTC · "
                   f"{last['status']}")
    if st.button("Rafraîchir les données", icon=":material/refresh:", width="stretch"):
        data.clear_cache()
        st.rerun()

nav.run()
