# pipeline/config.py
"""Configuration centrale du pipeline DataPulse (chemins, MongoDB, règles métier)."""

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"

RAW_DIR = DATA_DIR / "raw"
BRONZE_DIR = DATA_DIR / "bronze"
SILVER_DIR = DATA_DIR / "silver"
QUARANTINE_DIR = SILVER_DIR / "_quarantine"
GOLD_DIR = DATA_DIR / "gold"
STATE_DIR = DATA_DIR / "_state"
REPORTS_DIR = ROOT_DIR / "reports"

RUNS_FILE = STATE_DIR / "pipeline_runs.json"

# ── MongoDB ────────────────────────────────────────────────
MONGO_URI = os.getenv(
    "MONGO_URI", "mongodb://admin:datapulse2026@localhost:27018/?authSource=admin"
)
MONGO_DB = os.getenv("MONGO_DB", "datapulse")
MONGO_TIMEOUT_MS = int(os.getenv("MONGO_TIMEOUT_MS", "2000"))

# ── Tables sources ────────────────────────────────────────
TABLES = ["clients", "produits", "commandes", "paiements",
          "livraisons", "annulations", "stock"]

# Clé métier de chaque table (déduplication + upsert idempotent)
BUSINESS_KEYS = {
    "clients": "client_id",
    "produits": "produit_id",
    "commandes": "commande_id",
    "paiements": "paiement_id",
    "livraisons": "livraison_id",
    "annulations": "annulation_id",
    "stock": "mouvement_id",
}

# ── Référentiels métier ───────────────────────────────────
VILLES = ["Casablanca", "Rabat", "Marrakech", "Fès", "Tanger",
          "Agadir", "Meknès", "Oujda", "Kénitra", "Tétouan"]
CATEGORIES = ["Vêtements", "Électronique", "Accessoires"]
STATUTS = ["payée", "expédiée", "livrée", "annulée", "remboursée"]
STATUTS_CA = ["payée", "expédiée", "livrée"]          # comptent dans le CA
STATUTS_ANNULES = ["annulée", "remboursée"]
MOYENS_PAIEMENT = ["carte", "virement", "cash", "paypal"]
TYPES_MOUVEMENT = ["entrée", "sortie"]

VILLE_INCONNUE = "Inconnue"
SEUIL_ALERTE_STOCK = 30

# Coordonnées GPS des villes (carte du dashboard)
VILLES_COORDS = {
    "Casablanca": (33.5731, -7.5898),
    "Rabat": (34.0209, -6.8416),
    "Marrakech": (31.6295, -7.9811),
    "Fès": (34.0181, -5.0078),
    "Tanger": (35.7595, -5.8340),
    "Agadir": (30.4278, -9.5981),
    "Meknès": (33.8935, -5.5473),
    "Oujda": (34.6814, -1.9086),
    "Kénitra": (34.2610, -6.5802),
    "Tétouan": (35.5785, -5.3684),
}
