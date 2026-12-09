# scripts/generate_data.py
"""
Génération du jeu de données synthétique DataPulse.
Inclut des anomalies contrôlées : doublons, nulls, montants négatifs, formats incohérents.
"""

import os
import random
import uuid
from datetime import datetime, timedelta
import pandas as pd
from faker import Faker

fake = Faker("fr_FR")
random.seed(42)  # reproductibilité
Faker.seed(42)

OUTPUT_DIR = "data/raw"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ── Paramètres ──────────────────────────────────────────────
NB_CLIENTS   = 200
NB_PRODUITS  = 50
NB_COMMANDES = 500
VILLES = ["Casablanca", "Rabat", "Marrakech", "Fès", "Tanger",
          "Agadir", "Meknès", "Oujda", "Kénitra", "Tétouan"]
CATEGORIES = ["Vêtements", "Électronique", "Accessoires"]
STATUTS = ["payée", "expédiée", "livrée", "annulée", "remboursée"]


# ── 1. Clients ──────────────────────────────────────────────
def gen_clients(n: int) -> pd.DataFrame:
    rows = []
    for i in range(1, n + 1):
        rows.append({
            "client_id": f"CLI{i:04d}",
            "nom": fake.last_name(),
            "prenom": fake.first_name(),
            "email": fake.email(),
            "ville": random.choice(VILLES),
            "date_inscription": fake.date_between(
                start_date="-2y", end_date="today"
            ).isoformat(),
            "telephone": fake.phone_number(),
        })
    df = pd.DataFrame(rows)

    # ── Anomalies contrôlées ──
    # 1) 3% d'emails nulls
    idx_null = df.sample(frac=0.03, random_state=1).index
    df.loc[idx_null, "email"] = None

    # 2) 2% de villes manquantes
    idx_ville = df.sample(frac=0.02, random_state=2).index
    df.loc[idx_ville, "ville"] = None

    # 3) 1% de doublons exacts
    dup = df.sample(frac=0.01, random_state=3)
    df = pd.concat([df, dup], ignore_index=True)

    return df


# ── 2. Produits ─────────────────────────────────────────────
def gen_produits(n: int) -> pd.DataFrame:
    rows = []
    for i in range(1, n + 1):
        cat = random.choice(CATEGORIES)
        prix = round(random.uniform(50, 3000), 2)
        rows.append({
            "produit_id": f"PRD{i:03d}",
            "nom": fake.word().capitalize() + " " + cat[:4],
            "categorie": cat,
            "prix_unitaire": prix,
            "stock_initial": random.randint(10, 500),
        })
    return pd.DataFrame(rows)


# ── 3. Commandes ────────────────────────────────────────────
def gen_commandes(n: int, clients: pd.DataFrame,
                  produits: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for i in range(1, n + 1):
        cli = clients.sample(1).iloc[0]
        prod = produits.sample(1).iloc[0]
        qte = random.randint(1, 5)
        date_cmd = fake.date_time_between(
            start_date="-6M", end_date="now"
        )
        rows.append({
            "commande_id": f"CMD{i:05d}",
            "client_id": cli["client_id"],
            "produit_id": prod["produit_id"],
            "quantite": qte,
            "prix_unitaire": prod["prix_unitaire"],
            "montant_total": round(qte * prod["prix_unitaire"], 2),
            "ville_livraison": cli["ville"],
            "date_commande": date_cmd.strftime("%Y-%m-%d %H:%M:%S"),
            "statut": random.choice(STATUTS),
            "moyen_paiement": random.choice(
                ["carte", "virement", "cash", "paypal"]
            ),
        })
    df = pd.DataFrame(rows)

    # ── Anomalies contrôlées ──
    # 1) Doublon célèbre : commande #1042 reçue 2 fois (exemple du CDC)
    cmd_1042 = {
        "commande_id": "CMD01042",
        "client_id": "CLI0001",
        "produit_id": "PRD001",
        "quantite": 2,
        "prix_unitaire": 350.0,
        "montant_total": 700.0,
        "ville_livraison": "Casablanca",
        "date_commande": "2025-10-15 10:30:00",
        "statut": "payée",
        "moyen_paiement": "carte",
    }
    df = pd.concat([df, pd.DataFrame([cmd_1042, cmd_1042])],
                   ignore_index=True)

    # 2) 5% de doublons aléatoires
    dup = df.sample(frac=0.05, random_state=4)
    df = pd.concat([df, dup], ignore_index=True)

    # 3) 2% de montants négatifs (remboursements mal saisis)
    idx_neg = df.sample(frac=0.02, random_state=5).index
    df.loc[idx_neg, "montant_total"] = -df.loc[idx_neg, "montant_total"]

    # 4) 3% de villes manquantes
    idx_v = df.sample(frac=0.03, random_state=6).index
    df.loc[idx_v, "ville_livraison"] = None

    # 5) 1% de dates au format incohérent (DD/MM/YYYY au lieu de ISO)
    idx_date = df.sample(frac=0.01, random_state=7).index
    for idx in idx_date:
        try:
            d = datetime.strptime(df.loc[idx, "date_commande"],
                                  "%Y-%m-%d %H:%M:%S")
            df.loc[idx, "date_commande"] = d.strftime("%d/%m/%Y")
        except Exception:
            pass

    return df


# ── 4. Paiements ────────────────────────────────────────────
def gen_paiements(commandes: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, cmd in commandes.drop_duplicates("commande_id").iterrows():
        if cmd["statut"] in ("payée", "expédiée", "livrée", "remboursée"):
            rows.append({
                "paiement_id": f"PAY{uuid.uuid4().hex[:8].upper()}",
                "commande_id": cmd["commande_id"],
                "montant": cmd["montant_total"],
                "moyen": cmd["moyen_paiement"],
                "date_paiement": cmd["date_commande"],
                "statut_paiement": "succès" if cmd["statut"] != "remboursée"
                                   else "remboursé",
            })
    return pd.DataFrame(rows)


# ── 5. Livraisons ───────────────────────────────────────────
def gen_livraisons(commandes: pd.DataFrame) -> pd.DataFrame:
    rows = []
    transporteurs = ["Amana", "CTM", "Speedaf", "Ozone"]
    for _, cmd in commandes.drop_duplicates("commande_id").iterrows():
        if cmd["statut"] in ("expédiée", "livrée"):
            rows.append({
                "livraison_id": f"LIV{uuid.uuid4().hex[:8].upper()}",
                "commande_id": cmd["commande_id"],
                "transporteur": random.choice(transporteurs),
                "ville": cmd["ville_livraison"],
                "date_expedition": cmd["date_commande"],
                "statut_livraison": random.choice(
                    ["en cours", "livrée", "retournée"]
                ),
                "delai_jours": random.randint(1, 7),
            })
    return pd.DataFrame(rows)


# ── 6. Annulations ──────────────────────────────────────────
def gen_annulations(commandes: pd.DataFrame) -> pd.DataFrame:
    rows = []
    motifs = ["client injoignable", "rupture de stock",
              "erreur de prix", "demande client", "paiement refusé"]
    for _, cmd in commandes.drop_duplicates("commande_id").iterrows():
        if cmd["statut"] in ("annulée", "remboursée"):
            rows.append({
                "annulation_id": f"ANN{uuid.uuid4().hex[:8].upper()}",
                "commande_id": cmd["commande_id"],
                "motif": random.choice(motifs),
                "date_annulation": cmd["date_commande"],
                "montant_rembourse": cmd["montant_total"],
            })
    return pd.DataFrame(rows)


# ── 7. Stock ────────────────────────────────────────────────
def gen_stock(produits: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, p in produits.iterrows():
        for _ in range(random.randint(2, 5)):
            rows.append({
                "mouvement_id": f"MVT{uuid.uuid4().hex[:8].upper()}",
                "produit_id": p["produit_id"],
                "type_mouvement": random.choice(["entrée", "sortie"]),
                "quantite": random.randint(1, 50),
                "date_mouvement": fake.date_time_between(
                    start_date="-6M", end_date="now"
                ).strftime("%Y-%m-%d %H:%M:%S"),
            })
    return pd.DataFrame(rows)


# ── Main ────────────────────────────────────────────────────
if __name__ == "__main__":
    print("⏳ Génération des données synthétiques...")

    clients    = gen_clients(NB_CLIENTS)
    produits   = gen_produits(NB_PRODUITS)
    commandes  = gen_commandes(NB_COMMANDES, clients, produits)
    paiements  = gen_paiements(commandes)
    livraisons = gen_livraisons(commandes)
    annulations = gen_annulations(commandes)
    stock      = gen_stock(produits)

    tables = {
        "clients": clients,
        "produits": produits,
        "commandes": commandes,
        "paiements": paiements,
        "livraisons": livraisons,
        "annulations": annulations,
        "stock": stock,
    }

    for name, df in tables.items():
        path = os.path.join(OUTPUT_DIR, f"{name}.csv")
        df.to_csv(path, index=False, encoding="utf-8")
        print(f"  ✅ {name:15s} → {len(df):5d} lignes  ({path})")

    print("\n🎯 Anomalies injectées :")
    print("  • commandes  : doublons (5% + CMD01042 ×2), "
          "montants négatifs (2%), villes null (3%), dates DD/MM/YYYY (1%)")
    print("  • clients    : emails null (3%), villes null (2%), doublons (1%)")
    print("\n✅ Génération terminée.")