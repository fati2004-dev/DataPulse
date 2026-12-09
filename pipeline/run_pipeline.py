# pipeline/run_pipeline.py
"""
Exécution de bout en bout : Bronze → Silver → Gold → MongoDB → Excel.

Chaque exécution est journalisée (durée, volumes, statut par étape) dans
data/_state/pipeline_runs.json — historique affiché dans le dashboard.
Les mêmes fonctions sont appelées par le DAG Airflow (semaine 5).

Usage :  python -m pipeline.run_pipeline [--skip-bronze] [--skip-mongo]
"""

import argparse
from datetime import datetime, timezone
import json
import logging
import time
import uuid

from pipeline import bronze, gold, load_mongo, reports, silver
from pipeline.config import RUNS_FILE

log = logging.getLogger("datapulse")


def _step(run, name, fn):
    t0 = time.perf_counter()
    try:
        result = fn()
        status = "skipped" if isinstance(result, dict) and result.get("status") == "skipped" else "success"
    except Exception as e:  # noqa: BLE001 — on journalise puis on propage
        run["steps"].append({"step": name, "status": "failed", "error": str(e)[:300],
                             "duration_s": round(time.perf_counter() - t0, 2)})
        raise
    run["steps"].append({"step": name, "status": status, "result": result,
                         "duration_s": round(time.perf_counter() - t0, 2)})
    log.info("[OK] %-7s %.2fs", name, run["steps"][-1]["duration_s"])
    return result


def load_runs() -> list[dict]:
    if RUNS_FILE.exists():
        return json.loads(RUNS_FILE.read_text(encoding="utf-8"))
    return []


def _save(run):
    RUNS_FILE.parent.mkdir(parents=True, exist_ok=True)
    runs = load_runs()
    runs.append(run)
    RUNS_FILE.write_text(json.dumps(runs[-100:], ensure_ascii=False, indent=2, default=str),
                         encoding="utf-8")


def run_pipeline(skip_bronze=False, skip_mongo=False, trigger="manuel") -> dict:
    run = {"run_id": uuid.uuid4().hex[:10], "trigger": trigger,
           "started_at": datetime.now(timezone.utc).isoformat(), "steps": []}
    t0 = time.perf_counter()
    try:
        if not skip_bronze:
            _step(run, "bronze", bronze.run)
        _step(run, "silver", silver.run)
        _step(run, "gold", gold.run)
        if not skip_mongo:
            _step(run, "mongodb", load_mongo.try_run)
        _step(run, "excel", reports.run)
        run["status"] = "success"
    except Exception:
        run["status"] = "failed"
        raise
    finally:
        run["duration_s"] = round(time.perf_counter() - t0, 2)
        run["ended_at"] = datetime.now(timezone.utc).isoformat()
        _save(run)
    return run


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s",
                        datefmt="%H:%M:%S")
    p = argparse.ArgumentParser()
    p.add_argument("--skip-bronze", action="store_true")
    p.add_argument("--skip-mongo", action="store_true")
    a = p.parse_args()
    r = run_pipeline(a.skip_bronze, a.skip_mongo)
    print(f"\nRun {r['run_id']} : {r['status']} en {r['duration_s']}s")
