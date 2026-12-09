# DataPulse — plateforme d'ingénierie de données e-commerce

Pipeline Medallion **Bronze → Silver → Gold → MongoDB → Excel / Dashboard** pour une
boutique en ligne marocaine (PFA EMSI — Génie IA & Data).

```
data/raw/*.csv ─► BRONZE (Parquet brut, partitionné par date, métadonnées de traçabilité)
               ─► SILVER (nettoyage, typage, validation, quarantaine, déduplication)
               ─► GOLD   (faits + dimensions + indicateurs métier)
               ─► MongoDB (upsert incrémental idempotent sur clé métier)
               ─► Rapport Excel (.xlsx) + Dashboard Streamlit
```

## Démarrage rapide

```powershell
python -m venv .venv311
.venv311\Scripts\pip install -r requirements.txt
docker compose up -d                       # MongoDB (optionnel : le dashboard bascule sur Parquet sinon)
python scripts/generate_data.py            # jeu de données synthétique avec anomalies
python scripts/init_mongo.py               # collections, $jsonSchema, index
python -m pipeline.run_pipeline            # Bronze → Silver → Gold → MongoDB → Excel
streamlit run dashboard/app.py             # http://localhost:8501
pytest                                     # tests qualité (+ tests MongoDB si le conteneur tourne)
```

## Structure

| Dossier | Rôle |
|---|---|
| `pipeline/bronze.py` | CSV → Parquet brut (`data/bronze/{table}/ingest_date=…/`) |
| `pipeline/silver.py` | Règles de qualité, quarantaine (`data/silver/_quarantine/`), déduplication |
| `pipeline/gold.py` | `fait_ventes`, `fait_livraisons`, `dim_*`, agrégats (`data/gold/`) |
| `pipeline/load_mongo.py` | Chargement incrémental (hash par document, `UpdateOne(upsert=True)`) |
| `pipeline/reports.py` | Rapport Excel : synthèse, CA mensuel, top produits, villes, annulations, tableau croisé, alertes, qualité |
| `pipeline/run_pipeline.py` | Orchestration + journal des exécutions (`data/_state/pipeline_runs.json`) |
| `spark_jobs/` | Équivalent PySpark de la couche Silver (commandes) + MongoDB Spark Connector |
| `dashboard/` | Tableau de bord Streamlit (9 pages) |
| `mongodb/schemas/` | Validateurs `$jsonSchema` |

## Règles Silver (extrait)

- Doublons exacts supprimés, puis **une ligne par clé métier** (version la plus récente).
  → la commande **#1042** reçue plusieurs fois n'est comptée qu'une fois (700 MAD, pas 1 400).
- Rejets en quarantaine avec raison : montant négatif, montant ≠ quantité × prix, date invalide
  ou future, statut / moyen de paiement inconnu, client / produit / commande inconnu (intégrité référentielle).
- Normalisation : dates `DD/MM/YYYY` → ISO, villes canonisées, emails invalides → null,
  ville de livraison manquante imputée depuis la fiche client.
- CA net = commandes payées, expédiées ou livrées (annulées et remboursées exclues).

## Dashboard

Vue d'ensemble · Ventes & Produits · Villes (carte) · Annulations · Clients · Livraisons & Stock ·
Qualité & Medallion (démo #1042, explorateur de quarantaine) · Pipeline & Monitoring (lancement
et historique) · Rapports Excel (génération et téléchargement). Filtres globaux : période,
villes, catégories, statuts.
