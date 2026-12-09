# pipeline/bronze.py
"""
Couche BRONZE — données brutes, sans transformation.

CSV (data/raw) → Parquet partitionné par date d'ingestion
(data/bronze/{table}/ingest_date=YYYY-MM-DD/{table}.parquet).
Toutes les colonnes restent en texte ; on ajoute seulement les métadonnées
de traçabilité (_ingested_at, _source_file, _ingest_date, _batch_id).
Ré-exécuter le même jour réécrit la même partition : l'étape est idempotente.
"""

from datetime import datetime, timezone
import logging
import uuid

import pandas as pd

from pipeline.config import BRONZE_DIR, RAW_DIR, TABLES

log = logging.getLogger("datapulse.bronze")


def ingest_table(table: str, ingest_ts: datetime, batch_id: str) -> int:
    src = RAW_DIR / f"{table}.csv"
    if not src.exists():
        log.warning("%s introuvable, ignoré", src)
        return 0

    df = pd.read_csv(src, dtype=str, keep_default_na=False, na_values=[""])
    ingest_date = ingest_ts.strftime("%Y-%m-%d")
    df["_ingested_at"] = ingest_ts.isoformat()
    df["_source_file"] = src.name
    df["_ingest_date"] = ingest_date
    df["_batch_id"] = batch_id

    out_dir = BRONZE_DIR / table / f"ingest_date={ingest_date}"
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_dir / f"{table}.parquet", index=False, engine="pyarrow")
    log.info("bronze %-12s %5d lignes", table, len(df))
    return len(df)


def run() -> dict:
    ingest_ts = datetime.now(timezone.utc).replace(microsecond=0)
    batch_id = uuid.uuid4().hex[:12]
    counts = {t: ingest_table(t, ingest_ts, batch_id) for t in TABLES}
    return {"batch_id": batch_id, "rows": counts, "total": sum(counts.values())}


def read_bronze(table: str) -> pd.DataFrame:
    """Lit toutes les partitions Bronze d'une table (union de l'historique)."""
    files = sorted((BRONZE_DIR / table).glob("ingest_date=*/*.parquet"))
    if not files:
        return pd.DataFrame()
    frames = [pd.read_parquet(f) for f in files]
    df = pd.concat(frames, ignore_index=True)
    if "_ingested_at" not in df.columns:
        df["_ingested_at"] = None
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(run())
