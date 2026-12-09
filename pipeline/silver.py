# pipeline/silver.py
"""
Couche SILVER — données nettoyées, typées, validées et dédupliquées.

Pour chaque table :
  1. lecture de toutes les partitions Bronze ;
  2. normalisation (types, dates ISO, villes, emails, casse) ;
  3. validation des règles de qualité → les lignes invalides partent en
     quarantaine avec la raison du rejet (jamais supprimées en silence) ;
  4. déduplication : doublons exacts, puis une seule ligne par clé métier
     (la plus récente) — la commande #1042 reçue deux fois n'est gardée qu'une fois.

La couche est entièrement recalculée depuis Bronze à chaque exécution :
même entrée → même sortie (idempotent).
"""

from datetime import datetime, timezone
import json
import logging
import re
import unicodedata

import numpy as np
import pandas as pd

from pipeline.bronze import read_bronze
from pipeline.config import (BUSINESS_KEYS, CATEGORIES, MOYENS_PAIEMENT,
                             QUARANTINE_DIR, SILVER_DIR, STATUTS,
                             TYPES_MOUVEMENT, VILLE_INCONNUE, VILLES)

log = logging.getLogger("datapulse.silver")

META_COLS = ["_ingested_at", "_source_file", "_ingest_date", "_batch_id"]
EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
NOW = pd.Timestamp.now()


# ── Helpers de normalisation ───────────────────────────────
def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


_VILLES_MAP = {_strip_accents(v).lower(): v for v in VILLES}


def normalize_ville(s: pd.Series) -> pd.Series:
    def _one(v):
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return None
        key = _strip_accents(str(v).strip()).lower()
        return _VILLES_MAP.get(key, str(v).strip().title() or None)
    return s.map(_one)


def parse_dates(s: pd.Series) -> pd.Series:
    """Accepte ISO (YYYY-MM-DD[ HH:MM:SS]) et DD/MM/YYYY ; sinon NaT."""
    s = s.astype("string").str.strip()
    iso = pd.to_datetime(s, format="%Y-%m-%d %H:%M:%S", errors="coerce")
    iso_d = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    fr = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(iso_d).fillna(fr)


def to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def blank(s: pd.Series) -> pd.Series:
    return s.isna() | (s.astype("string").str.strip() == "")


# ── Quarantaine ───────────────────────────────────────────
class Quarantine:
    def __init__(self):
        self.records: list[dict] = []

    def split(self, df: pd.DataFrame, table: str,
              rules: dict[str, pd.Series], raw: pd.DataFrame) -> pd.DataFrame:
        """Retire les lignes violant au moins une règle et les met en quarantaine."""
        if df.empty:
            return df
        reasons = pd.Series([[] for _ in range(len(df))], index=df.index)
        for reason, mask in rules.items():
            mask = mask.reindex(df.index, fill_value=False).fillna(True)
            for i in df.index[mask]:
                reasons[i].append(reason)
        bad = reasons.map(bool)
        key = BUSINESS_KEYS[table]
        now = datetime.now(timezone.utc).isoformat()
        for i in df.index[bad]:
            payload = {k: (None if pd.isna(v) else str(v))
                       for k, v in raw.loc[i].items() if k not in META_COLS}
            self.records.append({
                "table_source": table,
                "cle_metier": None if pd.isna(raw.at[i, key]) else str(raw.at[i, key]),
                "raison_rejet": reasons[i][0],
                "raisons": ";".join(reasons[i]),
                "payload": json.dumps(payload, ensure_ascii=False),
                "batch_id": raw.at[i, "_batch_id"] if "_batch_id" in raw else None,
                "date_rejet": now,
            })
        return df[~bad]

    def to_frame(self) -> pd.DataFrame:
        cols = ["table_source", "cle_metier", "raison_rejet", "raisons",
                "payload", "batch_id", "date_rejet"]
        return pd.DataFrame(self.records, columns=cols)


def dedup(df: pd.DataFrame, table: str, stats: dict) -> pd.DataFrame:
    """Doublons exacts puis une ligne par clé métier (la plus récente)."""
    business_cols = [c for c in df.columns if c not in META_COLS]
    before = len(df)
    df = df.sort_values("_ingested_at", ascending=False, kind="stable")
    df = df.drop_duplicates(subset=business_cols, keep="first")
    stats["doublons_exacts"] = before - len(df)
    before = len(df)
    df = df.drop_duplicates(subset=[BUSINESS_KEYS[table]], keep="first")
    stats["doublons_cle"] = before - len(df)
    return df.sort_values(BUSINESS_KEYS[table]).reset_index(drop=True)


# ── Transformations par table ─────────────────────────────
def clean_clients(raw, q):
    df = raw.copy()
    df["client_id"] = df["client_id"].str.strip().str.upper()
    df["nom"] = df["nom"].str.strip().str.title()
    df["prenom"] = df["prenom"].str.strip().str.title()
    df["email"] = df["email"].str.strip().str.lower()
    df.loc[~df["email"].fillna("").str.match(EMAIL_RE), "email"] = None
    df["ville"] = normalize_ville(df["ville"])
    df["ville_imputee"] = df["ville"].isna()
    df["ville"] = df["ville"].fillna(VILLE_INCONNUE)
    df["telephone"] = df["telephone"].str.replace(r"[^\d+]", "", regex=True)
    df["date_inscription"] = parse_dates(df["date_inscription"])
    rules = {
        "client_id_invalide": ~df["client_id"].fillna("").str.match(r"^CLI\d{4}$"),
        "nom_manquant": blank(df["nom"]) | blank(df["prenom"]),
        "date_invalide": df["date_inscription"].isna(),
    }
    return q.split(df, "clients", rules, raw)


def clean_produits(raw, q):
    df = raw.copy()
    df["produit_id"] = df["produit_id"].str.strip().str.upper()
    df["nom"] = df["nom"].str.strip()
    df["prix_unitaire"] = to_num(df["prix_unitaire"]).round(2)
    df["stock_initial"] = to_num(df["stock_initial"])
    rules = {
        "produit_id_invalide": ~df["produit_id"].fillna("").str.match(r"^PRD\d{3}$"),
        "categorie_inconnue": ~df["categorie"].isin(CATEGORIES),
        "prix_invalide": ~(df["prix_unitaire"] > 0),
        "stock_invalide": ~(df["stock_initial"] >= 0),
    }
    df = q.split(df, "produits", rules, raw)
    df["stock_initial"] = df["stock_initial"].astype(int)
    return df


def clean_commandes(raw, q, clients, produits):
    df = raw.copy()
    df["commande_id"] = df["commande_id"].str.strip().str.upper()
    df["quantite"] = to_num(df["quantite"])
    df["prix_unitaire"] = to_num(df["prix_unitaire"]).round(2)
    df["montant_total"] = to_num(df["montant_total"]).round(2)
    df["date_commande"] = parse_dates(df["date_commande"])
    df["statut"] = df["statut"].str.strip().str.lower()
    df["moyen_paiement"] = df["moyen_paiement"].str.strip().str.lower()
    # Ville de livraison : normalisée puis imputée depuis la fiche client
    df["ville_livraison"] = normalize_ville(df["ville_livraison"])
    df["ville_imputee"] = df["ville_livraison"].isna()
    ville_client = clients.set_index("client_id")["ville"]
    df["ville_livraison"] = (df["ville_livraison"]
                             .fillna(df["client_id"].map(ville_client))
                             .fillna(VILLE_INCONNUE))
    attendu = (df["quantite"] * df["prix_unitaire"]).round(2)
    rules = {
        "commande_id_invalide": ~df["commande_id"].fillna("").str.match(r"^CMD\d{5}$"),
        "client_inconnu": ~df["client_id"].isin(clients["client_id"]),
        "produit_inconnu": ~df["produit_id"].isin(produits["produit_id"]),
        "quantite_invalide": ~(df["quantite"] >= 1),
        "montant_negatif": df["montant_total"] < 0,
        "montant_incoherent": (df["montant_total"] >= 0) & ((df["montant_total"] - attendu).abs() > 0.05),
        "date_invalide": df["date_commande"].isna(),
        "date_future": df["date_commande"] > NOW,
        "statut_inconnu": ~df["statut"].isin(STATUTS),
        "moyen_paiement_inconnu": ~df["moyen_paiement"].isin(MOYENS_PAIEMENT),
    }
    df = q.split(df, "commandes", rules, raw)
    df["quantite"] = df["quantite"].astype(int)
    return df


def clean_paiements(raw, q, commandes):
    df = raw.copy()
    df["montant"] = to_num(df["montant"]).round(2)
    df["moyen"] = df["moyen"].str.strip().str.lower()
    df["date_paiement"] = parse_dates(df["date_paiement"])
    rules = {
        "commande_inconnue": ~df["commande_id"].isin(commandes["commande_id"]),
        "montant_negatif": ~(df["montant"] >= 0),
        "moyen_paiement_inconnu": ~df["moyen"].isin(MOYENS_PAIEMENT),
        "date_invalide": df["date_paiement"].isna(),
        "statut_inconnu": ~df["statut_paiement"].isin(["succès", "remboursé"]),
    }
    return q.split(df, "paiements", rules, raw)


def clean_livraisons(raw, q, commandes):
    df = raw.copy()
    df["delai_jours"] = to_num(df["delai_jours"])
    df["date_expedition"] = parse_dates(df["date_expedition"])
    df["ville"] = normalize_ville(df["ville"])
    ville_cmd = commandes.set_index("commande_id")["ville_livraison"]
    df["ville"] = df["ville"].fillna(df["commande_id"].map(ville_cmd)).fillna(VILLE_INCONNUE)
    rules = {
        "commande_inconnue": ~df["commande_id"].isin(commandes["commande_id"]),
        "delai_invalide": ~df["delai_jours"].between(0, 60),
        "date_invalide": df["date_expedition"].isna(),
        "statut_inconnu": ~df["statut_livraison"].isin(["en cours", "livrée", "retournée"]),
    }
    df = q.split(df, "livraisons", rules, raw)
    df["delai_jours"] = df["delai_jours"].astype(int)
    return df


def clean_annulations(raw, q, commandes):
    df = raw.copy()
    df["montant_rembourse"] = to_num(df["montant_rembourse"]).round(2)
    df["date_annulation"] = parse_dates(df["date_annulation"])
    df["motif"] = df["motif"].str.strip().str.lower()
    rules = {
        "commande_inconnue": ~df["commande_id"].isin(commandes["commande_id"]),
        "montant_negatif": ~(df["montant_rembourse"] >= 0),
        "date_invalide": df["date_annulation"].isna(),
    }
    return q.split(df, "annulations", rules, raw)


def clean_stock(raw, q, produits):
    df = raw.copy()
    df["quantite"] = to_num(df["quantite"])
    df["date_mouvement"] = parse_dates(df["date_mouvement"])
    df["type_mouvement"] = df["type_mouvement"].str.strip().str.lower()
    rules = {
        "produit_inconnu": ~df["produit_id"].isin(produits["produit_id"]),
        "type_inconnu": ~df["type_mouvement"].isin(TYPES_MOUVEMENT),
        "quantite_invalide": ~(df["quantite"] > 0),
        "date_invalide": df["date_mouvement"].isna(),
    }
    df = q.split(df, "stock", rules, raw)
    df["quantite"] = df["quantite"].astype(int)
    return df


# ── Orchestration ─────────────────────────────────────────
def _process(table, fn, q, report, *deps):
    raw = read_bronze(table).reset_index(drop=True)
    stats = {"bronze": len(raw)}
    n_q = len(q.records)
    if raw.empty:
        clean = raw
    else:
        clean = fn(raw, q, *deps)
        clean = dedup(clean, table, stats)
    stats["quarantaine"] = len(q.records) - n_q
    stats["silver"] = len(clean)
    report[table] = stats
    return clean


def write_silver(table: str, df: pd.DataFrame):
    out = SILVER_DIR / table
    out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out / f"{table}.parquet", index=False)


def run() -> dict:
    q = Quarantine()
    report: dict = {}
    clients = _process("clients", clean_clients, q, report)
    produits = _process("produits", clean_produits, q, report)
    commandes = _process("commandes", clean_commandes, q, report, clients, produits)
    paiements = _process("paiements", clean_paiements, q, report, commandes)
    livraisons = _process("livraisons", clean_livraisons, q, report, commandes)
    annulations = _process("annulations", clean_annulations, q, report, commandes)
    stock = _process("stock", clean_stock, q, report, produits)

    tables = {"clients": clients, "produits": produits, "commandes": commandes,
              "paiements": paiements, "livraisons": livraisons,
              "annulations": annulations, "stock": stock}
    for name, df in tables.items():
        write_silver(name, df)
        log.info("silver %-12s %s", name, report[name])

    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    q.to_frame().to_parquet(QUARANTINE_DIR / "quarantine.parquet", index=False)
    return report


def read_silver(table: str) -> pd.DataFrame:
    path = SILVER_DIR / table / f"{table}.parquet"
    return pd.read_parquet(path) if path.exists() else pd.DataFrame()


def read_quarantine() -> pd.DataFrame:
    path = QUARANTINE_DIR / "quarantine.parquet"
    return pd.read_parquet(path) if path.exists() else pd.DataFrame()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for t, s in run().items():
        print(t, s)
