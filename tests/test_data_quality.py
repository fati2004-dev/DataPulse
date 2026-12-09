# tests/test_data_quality.py
"""Tests de qualité des couches Silver / Gold (pytest)."""

import pandas as pd
import pytest

from pipeline import gold, silver
from pipeline.config import STATUTS, VILLES, VILLE_INCONNUE


@pytest.fixture(scope="module", autouse=True)
def build_layers():
    silver.run()
    gold.run()


def test_commande_1042_comptee_une_fois():
    fv = gold.read_gold("fait_ventes")
    c = fv[fv["commande_id"] == "CMD01042"]
    assert len(c) == 1
    assert c["montant_total"].iloc[0] == pytest.approx(700.0)


@pytest.mark.parametrize("table,key", [("clients", "client_id"), ("produits", "produit_id"),
                                       ("commandes", "commande_id"),
                                       ("paiements", "paiement_id")])
def test_cle_metier_unique(table, key):
    df = silver.read_silver(table)
    assert len(df) > 0
    assert df[key].is_unique


def test_commandes_valides():
    c = silver.read_silver("commandes")
    assert (c["montant_total"] >= 0).all()
    assert (c["quantite"] >= 1).all()
    assert c["statut"].isin(STATUTS).all()
    assert c["date_commande"].notna().all()
    assert c["ville_livraison"].isin(VILLES + [VILLE_INCONNUE]).all()
    assert ((c["quantite"] * c["prix_unitaire"]).round(2) - c["montant_total"]).abs().max() <= 0.05


def test_integrite_referentielle():
    c = silver.read_silver("commandes")
    assert c["client_id"].isin(silver.read_silver("clients")["client_id"]).all()
    assert c["produit_id"].isin(silver.read_silver("produits")["produit_id"]).all()
    assert silver.read_silver("paiements")["commande_id"].isin(c["commande_id"]).all()


def test_quarantaine_trace_les_rejets():
    q = silver.read_quarantine()
    assert len(q) > 0
    assert q["raison_rejet"].notna().all()
    assert "montant_negatif" in set(q["raison_rejet"])


def test_dates_fr_normalisees():
    s = silver.parse_dates(pd.Series(["2026-01-05 10:00:00", "05/01/2026", "n/a"]))
    assert s.iloc[0].date() == s.iloc[1].date()
    assert pd.isna(s.iloc[2])


def test_silver_idempotent():
    first = silver.run()
    second = silver.run()
    assert first == second


def test_ca_exclut_annulations():
    fv = gold.read_gold("fait_ventes")
    kpis = gold.read_gold("kpis").iloc[0]
    attendu = fv.loc[fv["statut"].isin(["payée", "expédiée", "livrée"]), "montant_total"].sum()
    assert kpis["ca_net"] == pytest.approx(attendu, rel=1e-6)
