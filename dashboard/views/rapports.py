# dashboard/views/rapports.py
from datetime import datetime

import streamlit as st

import data
import theme as t
from pipeline.config import REPORTS_DIR
from pipeline.reports import build_report_bytes

SHEETS = [("📊", "Synthèse", "10 KPI clés"),
          ("📈", "CA mensuel", "tableau + histogramme"),
          ("🏆", "Top produits", "top 10 + barres"),
          ("📍", "Villes", "CA, clients, annulations"),
          ("↩️", "Annulations", "motifs + camembert"),
          ("🧮", "Croisé Ville×Catégorie", "tableau croisé + empilé"),
          ("🚨", "Alertes stock", "produits sous le seuil"),
          ("🛡️", "Qualité", "rejets de quarantaine")]


def render():
    t.hero("Rapports Excel", "Rapports .xlsx générés automatiquement depuis la couche Gold — "
           "mise en forme, tableaux croisés et graphiques natifs.")

    with st.container(border=True):
        t.section("Contenu du rapport")
        cols = st.columns(4)
        for i, (ico, name, d) in enumerate(SHEETS):
            with cols[i % 4]:
                t.insight(f"{ico} feuille {i + 1}", f"<b>{name}</b><br>"
                          f"<span style='color:#94A3B8'>{d}</span>")

        a, b = st.columns([1, 2])
        with a:
            if st.button("Générer le rapport", type="primary", icon=":material/bolt:",
                         width="stretch"):
                with st.spinner("Génération du fichier Excel…"):
                    st.session_state["xlsx"] = build_report_bytes()
                    st.session_state["xlsx_ts"] = datetime.now()
        if "xlsx" in st.session_state:
            with a:
                st.download_button(
                    "Télécharger le .xlsx", st.session_state["xlsx"],
                    file_name=f"rapport_datapulse_{st.session_state['xlsx_ts']:%Y%m%d_%H%M}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    icon=":material/download:", width="stretch")
            with b:
                st.success(f"Rapport prêt — {len(st.session_state['xlsx']) / 1024:.0f} Ko, "
                           f"généré à {st.session_state['xlsx_ts']:%H:%M:%S}.")

    t.section("Rapports archivés", "générés par le pipeline dans reports/")
    files = sorted(REPORTS_DIR.glob("*.xlsx"), reverse=True) if REPORTS_DIR.exists() else []
    if not files:
        st.caption("Aucun rapport archivé pour l'instant.")
    for f in files[:10]:
        c1, c2, c3 = st.columns([3, 1, 1])
        c1.markdown(f"📄 **{f.name}**")
        c2.caption(f"{f.stat().st_size / 1024:.0f} Ko · "
                   f"{datetime.fromtimestamp(f.stat().st_mtime):%d/%m %H:%M}")
        c3.download_button("Télécharger", f.read_bytes(), file_name=f.name, key=f"dl_{f.name}",
                           width="stretch")

    kp = data.table("kpis")
    if len(kp):
        t.section("Aperçu de la synthèse")
        k = kp.iloc[0]
        c = st.columns(4)
        with c[0]:
            t.kpi("CA net", t.fmt_mad(k["ca_net"]), "💰")
        with c[1]:
            t.kpi("Commandes", t.fmt_int(k["nb_commandes"]), "🧾")
        with c[2]:
            t.kpi("Panier moyen", t.fmt_mad(k["panier_moyen"], False), "🛒")
        with c[3]:
            t.kpi("Taux d'annulation", f"{k['taux_annulation'] * 100:.1f}%", "↩️")
