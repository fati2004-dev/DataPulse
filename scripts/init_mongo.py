# scripts/init_mongo.py
"""
Initialise la base datapulse :
- Crée les collections (dimensions + faits + quarantaine)
- Applique les validateurs $jsonSchema
- Crée les index analytiques
"""

import json
import os
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import CollectionInvalid

MONGO_URI = "mongodb://admin:datapulse2026@localhost:27018/?authSource=admin"
DB_NAME   = "datapulse"
SCHEMA_DIR = "mongodb/schemas"


def load_schema(name: str) -> dict:
    path = os.path.join(SCHEMA_DIR, f"{name}.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def create_collection(db, name: str, schema_file: str | None = None):
    try:
        if schema_file:
            db.create_collection(name, validator=load_schema(schema_file),
                                 validationLevel="moderate",
                                 validationAction="warn")
        else:
            db.create_collection(name)
        print(f"  ✅ collection '{name}' créée")
    except CollectionInvalid:
        print(f"  ℹ️  collection '{name}' existe déjà")


def main():
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]
    print(f"🔌 Connecté à {DB_NAME}")

    # ── Dimensions ──
    create_collection(db, "dim_clients",   "clients_schema")
    create_collection(db, "dim_produits",  "produits_schema")
    create_collection(db, "dim_villes")
    create_collection(db, "dim_dates")

    # ── Faits ──
    create_collection(db, "fait_ventes",      "faits_ventes_schema")
    create_collection(db, "fait_livraisons")

    # ── Qualité ──
    create_collection(db, "quarantine_records")

    # ── Index analytiques ──
    print("\n📇 Création des index...")

    # Dimensions
    db.dim_clients.create_index([("client_id", ASCENDING)], unique=True)
    db.dim_clients.create_index([("ville", ASCENDING)])
    db.dim_produits.create_index([("produit_id", ASCENDING)], unique=True)
    db.dim_produits.create_index([("categorie", ASCENDING)])
    db.dim_villes.create_index([("ville", ASCENDING)], unique=True)
    db.dim_dates.create_index([("date", ASCENDING)], unique=True)

    # Faits : index composites pour les requêtes analytiques
    db.fait_ventes.create_index([("commande_id", ASCENDING)], unique=True)
    db.fait_ventes.create_index([("date_commande", DESCENDING)])
    db.fait_ventes.create_index([("client_id", ASCENDING),
                                 ("date_commande", DESCENDING)])
    db.fait_ventes.create_index([("produit_id", ASCENDING),
                                 ("date_commande", DESCENDING)])
    db.fait_ventes.create_index([("ville_livraison", ASCENDING),
                                 ("date_commande", DESCENDING)])
    db.fait_ventes.create_index([("statut", ASCENDING)])

    db.fait_livraisons.create_index([("commande_id", ASCENDING)])
    db.fait_livraisons.create_index([("transporteur", ASCENDING)])

    db.quarantine_records.create_index([("table_source", ASCENDING)])
    db.quarantine_records.create_index([("raison_rejet", ASCENDING)])
    db.quarantine_records.create_index([("date_rejet", DESCENDING)])

    print("  ✅ index créés")
    print("\n🎉 Initialisation MongoDB terminée.")
    print(f"   Collections : {db.list_collection_names()}")


if __name__ == "__main__":
    main()