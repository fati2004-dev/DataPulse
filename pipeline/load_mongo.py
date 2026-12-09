# pipeline/load_mongo.py
"""
Chargement GOLD → entrepôt MongoDB, incrémental et idempotent.

• Chaque document reçoit une empreinte `_row_hash` de son contenu métier.
• On ne réécrit que les documents nouveaux ou modifiés (hash différent),
  via des `UpdateOne(..., upsert=True)` filtrés sur la clé métier.
• Rejouer le chargement sur les mêmes données = 0 écriture.

fait_ventes est un document riche : les infos client, produit, paiement,
livraison et annulation sont imbriquées (lecture analytique en une requête),
tout en gardant les clés plates indexées (client_id, produit_id, ...).
"""

from datetime import datetime, timezone
import hashlib
import json
import logging
import math

import pandas as pd
from pymongo import ASCENDING, DESCENDING, MongoClient, UpdateOne
from pymongo.errors import PyMongoError

from pipeline.config import MONGO_DB, MONGO_TIMEOUT_MS, MONGO_URI
from pipeline.gold import read_gold
from pipeline.silver import read_quarantine

log = logging.getLogger("datapulse.mongo")


def get_db(timeout_ms: int = MONGO_TIMEOUT_MS):
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=timeout_ms)
    client.admin.command("ping")
    return client[MONGO_DB]


def _clean(v):
    """Convertit les types pandas/numpy en types BSON."""
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.to_pydatetime()
    if v is pd.NaT:
        return None
    if hasattr(v, "item"):          # numpy scalar
        v = v.item()
        if isinstance(v, float) and math.isnan(v):
            return None
    return v


def _records(df: pd.DataFrame) -> list[dict]:
    return [{k: _clean(v) for k, v in row.items()} for row in df.to_dict("records")]


def _hash(doc: dict) -> str:
    return hashlib.sha1(json.dumps(doc, sort_keys=True, default=str).encode()).hexdigest()


def to_vente_document(r: dict) -> dict:
    doc = {k: r.get(k) for k in [
        "commande_id", "client_id", "produit_id", "quantite", "prix_unitaire",
        "montant_total", "ville_livraison", "date_commande", "statut",
        "moyen_paiement", "categorie", "est_ca", "est_annulee", "ca_net",
        "annee_mois", "ville_imputee"]}
    doc["client"] = {"nom": r.get("client_nom"), "prenom": r.get("client_prenom"),
                     "email": r.get("client_email"), "ville": r.get("client_ville")}
    doc["produit"] = {"nom": r.get("produit_nom"), "categorie": r.get("categorie")}
    if r.get("paiement_id"):
        doc["paiement"] = {"paiement_id": r["paiement_id"], "montant": r.get("montant_paye"),
                           "statut": r.get("statut_paiement"),
                           "date": r.get("date_paiement")}
    if r.get("livraison_id"):
        doc["livraison"] = {"livraison_id": r["livraison_id"],
                            "transporteur": r.get("transporteur"),
                            "statut": r.get("statut_livraison"),
                            "delai_jours": r.get("delai_jours"),
                            "date_expedition": r.get("date_expedition")}
    if r.get("annulation_id"):
        doc["annulation"] = {"annulation_id": r["annulation_id"],
                             "motif": r.get("motif_annulation"),
                             "montant_rembourse": r.get("montant_rembourse"),
                             "date": r.get("date_annulation")}
    return doc


def upsert(coll, docs: list[dict], key: str, run_ts: datetime) -> dict:
    """Upsert incrémental : n'écrit que les documents nouveaux/modifiés."""
    existing = {d[key]: d.get("_row_hash")
                for d in coll.find({}, {key: 1, "_row_hash": 1, "_id": 0})}
    ops = []
    for d in docs:
        h = _hash(d)
        if existing.get(d[key]) == h:
            continue
        ops.append(UpdateOne({key: d[key]},
                             {"$set": {**d, "_row_hash": h, "_loaded_at": run_ts}},
                             upsert=True))
    inserted = modified = 0
    if ops:
        res = coll.bulk_write(ops, ordered=False)
        inserted, modified = res.upserted_count, res.modified_count
    return {"total": len(docs), "nouveaux": inserted, "modifies": modified,
            "inchanges": len(docs) - len(ops)}


def replace_collection(coll, docs: list[dict]):
    """Agrégats Gold : petits, recalculés à chaque run → remplacement complet."""
    coll.delete_many({})
    if docs:
        coll.insert_many(docs)


def ensure_indexes(db):
    db.fait_ventes.create_index([("commande_id", ASCENDING)], unique=True)
    db.fait_ventes.create_index([("date_commande", DESCENDING)])
    db.fait_ventes.create_index([("ville_livraison", ASCENDING), ("date_commande", DESCENDING)])
    db.fait_ventes.create_index([("produit_id", ASCENDING), ("date_commande", DESCENDING)])
    db.fait_ventes.create_index([("client_id", ASCENDING), ("date_commande", DESCENDING)])
    db.fait_ventes.create_index([("statut", ASCENDING)])
    db.fait_livraisons.create_index([("livraison_id", ASCENDING)], unique=True)
    db.fait_livraisons.create_index([("transporteur", ASCENDING)])
    db.dim_clients.create_index([("client_id", ASCENDING)], unique=True)
    db.dim_produits.create_index([("produit_id", ASCENDING)], unique=True)
    db.dim_villes.create_index([("ville", ASCENDING)], unique=True)
    db.dim_dates.create_index([("date_id", ASCENDING)], unique=True)
    db.quarantine_records.create_index([("table_source", ASCENDING), ("raison_rejet", ASCENDING)])


def run() -> dict:
    db = get_db()
    ensure_indexes(db)
    run_ts = datetime.now(timezone.utc)
    report = {}

    fv = _records(read_gold("fait_ventes"))
    report["fait_ventes"] = upsert(db.fait_ventes, [to_vente_document(r) for r in fv],
                                   "commande_id", run_ts)
    for coll, key in [("fait_livraisons", "livraison_id"), ("dim_clients", "client_id"),
                      ("dim_produits", "produit_id"), ("dim_villes", "ville"),
                      ("dim_dates", "date_id")]:
        report[coll] = upsert(db[coll], _records(read_gold(coll)), key, run_ts)

    for agg in ["kpis", "ca_mensuel", "ca_par_ville", "ca_par_categorie", "top_produits",
                "annulations_par_motif", "statuts_commandes", "alertes_stock"]:
        replace_collection(db[f"gold_{agg}"], _records(read_gold(agg)))

    q = read_quarantine()
    replace_collection(db.quarantine_records, _records(q))
    report["quarantine_records"] = {"total": len(q)}
    for name, r in report.items():
        log.info("mongo %-20s %s", name, r)
    return report


def try_run() -> dict:
    """Variante tolérante : si MongoDB est injoignable, on le signale sans échouer."""
    try:
        return {"status": "ok", "collections": run()}
    except PyMongoError as e:
        log.warning("MongoDB indisponible (%s) - chargement ignore", type(e).__name__)
        return {"status": "skipped", "error": str(e).splitlines()[0][:200]}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(run())
