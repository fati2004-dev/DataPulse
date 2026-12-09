# tests/test_mongo_connection.py
"""Tests d'intégration MongoDB — ignorés si le conteneur n'est pas démarré."""

import pytest
from pymongo.errors import PyMongoError

from pipeline import load_mongo


@pytest.fixture(scope="module")
def db():
    try:
        return load_mongo.get_db(timeout_ms=1500)
    except PyMongoError:
        pytest.skip("MongoDB indisponible (docker compose up -d)")


def test_collections(db):
    cols = db.list_collection_names()
    for c in ["fait_ventes", "dim_clients", "quarantine_records"]:
        assert c in cols


def test_chargement_idempotent(db):
    load_mongo.run()
    second = load_mongo.run()
    assert second["fait_ventes"]["nouveaux"] == 0
    assert second["fait_ventes"]["modifies"] == 0


def test_1042_une_seule_fois_dans_mongo(db):
    assert db.fait_ventes.count_documents({"commande_id": "CMD01042"}) == 1
