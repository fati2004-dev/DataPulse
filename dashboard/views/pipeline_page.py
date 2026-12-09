# dashboard/views/pipeline_page.py
import pandas as pd
import plotly.express as px
import streamlit as st

import data
import theme as t

STEP_DESC = {
    "bronze": "CSV → Parquet brut partitionné, métadonnées de traçabilité",
    "silver": "Nettoyage, typage, validation, quarantaine, déduplication",
    "gold": "Faits & dimensions, indicateurs métier",
    "mongodb": "Upsert incrémental idempotent dans l'entrepôt",
    "excel": "Génération du rapport .xlsx",
}
STATUS_ICON = {"success": "🟢", "skipped": "🟡", "failed": "🔴"}


def render():
    t.hero("Pipeline & Monitoring", "Orchestration Bronze → Silver → Gold → MongoDB → Excel.")

    left, right = st.columns([1.1, 1])
    with left:
        with st.container(border=True):
            t.section("Lancer une exécution")
            o1, o2 = st.columns(2)
            skip_bronze = o1.toggle("Ignorer Bronze", help="Repartir des partitions existantes")
            skip_mongo = o2.toggle("Ignorer MongoDB")
            if st.button("Exécuter le pipeline", type="primary", icon=":material/play_arrow:",
                         width="stretch"):
                from pipeline.run_pipeline import run_pipeline
                with st.status("Exécution en cours…", expanded=True) as status:
                    try:
                        r = run_pipeline(skip_bronze, skip_mongo, trigger="dashboard")
                        for s in r["steps"]:
                            st.write(f"{STATUS_ICON.get(s['status'], '⚪')} **{s['step']}** — "
                                     f"{s['duration_s']} s")
                        status.update(label=f"Terminé en {r['duration_s']} s", state="complete")
                    except Exception as e:  # noqa: BLE001
                        status.update(label=f"Échec : {e}", state="error")
                data.clear_cache()
    with right:
        with st.container(border=True):
            t.section("Étapes du DAG")
            for i, (k, d) in enumerate(STEP_DESC.items(), 1):
                st.markdown(f"**{i}. {k.upper()}** — <span style='color:#94A3B8'>{d}</span>",
                            unsafe_allow_html=True)

    runs = data.runs()
    if not runs:
        st.info("Aucune exécution enregistrée.")
        return

    ok = sum(r["status"] == "success" for r in runs)
    last = runs[-1]
    c = st.columns(4)
    with c[0]:
        t.kpi("Exécutions", str(len(runs)), "🔁")
    with c[1]:
        t.kpi("Taux de succès", f"{ok / len(runs) * 100:.0f}%", "✅",
              accent="linear-gradient(90deg,#34D399,#22D3EE)")
    with c[2]:
        t.kpi("Durée dernier run", f"{last['duration_s']:.1f} s", "⏱️",
              accent="linear-gradient(90deg,#F472B6,#818CF8)")
    with c[3]:
        mongo = next((s for s in last["steps"] if s["step"] == "mongodb"), None)
        txt = "—" if not mongo else {"success": "Chargé", "skipped": "Hors ligne"}.get(
            mongo["status"], mongo["status"])
        t.kpi("MongoDB (dernier run)", txt, "🍃", accent="linear-gradient(90deg,#34D399,#FBBF24)")

    rows = []
    for r in runs:
        for s in r["steps"]:
            rows.append({"run_id": r["run_id"], "début": pd.to_datetime(r["started_at"]),
                         "étape": s["step"], "statut": s["status"], "durée_s": s["duration_s"]})
    steps = pd.DataFrame(rows)

    with st.container(border=True):
        t.section("Durée des étapes par exécution", "secondes")
        recent_ids = [r["run_id"] for r in runs[-15:]]
        sd = steps[steps["run_id"].isin(recent_ids)]
        fig = px.bar(sd, x="run_id", y="durée_s", color="étape",
                     category_orders={"run_id": recent_ids, "étape": list(STEP_DESC)})
        fig.update_traces(marker_cornerradius=4)
        fig.update_layout(xaxis_title=None, yaxis_title=None, legend=dict(title=None))
        t.chart(fig, 300)

    t.section("Historique des exécutions")
    hist = pd.DataFrame([{
        "Statut": STATUS_ICON.get(r["status"], "⚪") + " " + r["status"],
        "Run": r["run_id"], "Déclencheur": r.get("trigger", "—"),
        "Début (UTC)": r["started_at"][:19].replace("T", " "),
        "Durée (s)": r["duration_s"],
        "Étapes": " → ".join(STATUS_ICON.get(s["status"], "⚪") + s["step"] for s in r["steps"]),
    } for r in reversed(runs)])
    st.dataframe(hist, hide_index=True, width="stretch", height=320)

    with st.expander("Détail JSON du dernier run"):
        st.json(last)
