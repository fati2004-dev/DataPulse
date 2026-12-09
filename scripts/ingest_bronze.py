# scripts/ingest_bronze.py
"""
Ingestion des CSV bruts vers la couche Bronze (Parquet).
Aucune transformation : on ajoute seulement des métadonnées de traçabilité.
"""

import os
from datetime import datetime
import pandas as pd

RAW_DIR    = "data/raw"
BRONZE_DIR = "data/bronze"
INGEST_DATE = datetime.utcnow().strftime("%Y-%m-%d")
INGEST_TS   = datetime.utcnow()

TABLES = ["clients", "produits", "commandes", "paiements",
          "livraisons", "annulations", "stock"]


def ingest(table: str) -> int:
    src = os.path.join(RAW_DIR, f"{table}.csv")
    if not os.path.exists(src):
        print(f"  ⚠️  {src} introuvable, ignoré")
        return 0

    df = pd.read_csv(src, dtype=str)  # on garde tout en str (brut)

    # Métadonnées de traçabilité
    df["_ingested_at"] = INGEST_TS.isoformat()
    df["_source_file"] = f"{table}.csv"
    df["_ingest_date"] = INGEST_DATE

    # Partitionnement par date d'ingestion
    out_dir = os.path.join(BRONZE_DIR, table,
                           f"ingest_date={INGEST_DATE}")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{table}.parquet")

    df.to_parquet(out_path, index=False, engine="pyarrow")
    print(f"  ✅ {table:15s} → {len(df):5d} lignes  ({out_path})")
    return len(df)


if __name__ == "__main__":
    print(f"📥 Ingestion Bronze — date={INGEST_DATE}")
    total = 0
    for t in TABLES:
        total += ingest(t)
    print(f"\n✅ Ingestion terminée : {total} lignes au total.")