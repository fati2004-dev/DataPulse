# dashboard/data.py
"""
Accès aux données du dashboard.

Source principale : l'entrepôt MongoDB (collections fait_* / dim_*).
Repli automatique : la couche Gold Parquet si MongoDB n'est pas démarré,
pour que le tableau de bord reste démontrable hors Docker.
"""

import pandas as pd
import streamlit as st
from pymongo.errors import PyMongoError

from pipeline import gold, load_mongo, silver
from pipeline.run_pipeline import load_runs

_DROP = ["_id", "_row_hash", "_loaded_at"]


@st.cache_resource(ttl=30, show_spinner=False)
def _mongo():
    try:
        return load_mongo.get_db(timeout_ms=800)
    except PyMongoError:
        return None


def source() -> str:
    db = _mongo()
    if db is not None and db.fait_ventes.estimated_document_count() > 0:
        return "mongodb"
    return "parquet"


def _flatten_ventes(docs: list[dict]) -> pd.DataFrame:
    df = pd.json_normalize(docs)
    ren = {"client.nom": "client_nom", "client.prenom": "client_prenom",
           "client.email": "client_email", "client.ville": "client_ville",
           "produit.nom": "produit_nom", "paiement.paiement_id": "paiement_id",
           "paiement.montant": "montant_paye", "paiement.statut": "statut_paiement",
           "paiement.date": "date_paiement", "livraison.livraison_id": "livraison_id",
           "livraison.transporteur": "transporteur", "livraison.statut": "statut_livraison",
           "livraison.delai_jours": "delai_jours", "livraison.date_expedition": "date_expedition",
           "annulation.annulation_id": "annulation_id", "annulation.motif": "motif_annulation",
           "annulation.montant_rembourse": "montant_rembourse",
           "annulation.date": "date_annulation"}
    df = df.rename(columns=ren).drop(columns=["produit.categorie"] + _DROP, errors="ignore")
    df["date_commande"] = pd.to_datetime(df["date_commande"])
    df["date"] = df["date_commande"].dt.normalize()
    jours = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
    df["jour_semaine"] = df["date_commande"].dt.dayofweek.map(lambda d: jours[d])
    df["heure"] = df["date_commande"].dt.hour
    return df


@st.cache_data(ttl=60, show_spinner=False)
def table(name: str) -> pd.DataFrame:
    db = _mongo()
    if db is not None and name in db.list_collection_names():
        docs = list(db[name].find({}, {k: 0 for k in _DROP}))
        if docs:
            return _flatten_ventes(docs) if name == "fait_ventes" else pd.DataFrame(docs)
    return gold.read_gold(name)


@st.cache_data(ttl=60, show_spinner=False)
def quarantine() -> pd.DataFrame:
    return silver.read_quarantine()


@st.cache_data(ttl=60, show_spinner=False)
def silver_table(name: str) -> pd.DataFrame:
    return silver.read_silver(name)


def runs() -> list[dict]:
    return load_runs()


def clear_cache():
    st.cache_data.clear()
    st.cache_resource.clear()


# ── Filtres globaux (sidebar) ───────────────────────────
def filters() -> dict:
    return st.session_state.get("filters", {})


def apply_filters(fv: pd.DataFrame, f: dict | None = None, with_dates=True) -> pd.DataFrame:
    f = f if f is not None else filters()
    m = pd.Series(True, index=fv.index)
    if with_dates and f.get("dates") and len(f["dates"]) == 2:
        d0, d1 = (pd.Timestamp(x) for x in f["dates"])
        m &= fv["date"].between(d0, d1)
    for col, key in [("ville_livraison", "villes"), ("categorie", "categories"),
                     ("statut", "statuts")]:
        if f.get(key):
            m &= fv[col].isin(f[key])
    return fv[m]


def previous_period(fv: pd.DataFrame) -> pd.DataFrame:
    """Même durée juste avant la période filtrée (pour les variations des KPI)."""
    f = filters()
    if not f.get("dates") or len(f["dates"]) != 2:
        return fv.iloc[0:0]
    d0, d1 = (pd.Timestamp(x) for x in f["dates"])
    span = d1 - d0 + pd.Timedelta(days=1)
    base = apply_filters(fv, f, with_dates=False)
    return base[base["date"].between(d0 - span, d0 - pd.Timedelta(days=1))]


def delta(cur: float, prev: float) -> float | None:
    return None if not prev else (cur - prev) / abs(prev)
