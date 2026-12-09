# Architecture Medallion — DataPulse

## Vue d'ensemble

CSV sources → [BRONZE] → [SILVER] → [GOLD] → MongoDB → Rapports Excel / Dashboard

## Couche BRONZE (données brutes)
- **Rôle** : conserver les données d'origine telles quelles (traçabilité)
- **Format** : Parquet partitionné par date d'ingestion
- **Chemin** : `data/bronze/{table}/ingestion_date=YYYY-MM-DD/*.parquet`
- **Règles** : aucune transformation, ajout de métadonnées (_ingested_at, _source_file)
- **Anomalies conservées** : doublons, nulls, formats incohérents

## Couche SILVER (données nettoyées)
- **Rôle** : données dédupliquées, validées, normalisées
- **Format** : Parquet
- **Chemin** : `data/silver/{table}/*.parquet`
- **Transformations** :
  - Déduplication par clé métier (ex: commande_id)
  - Validation des champs obligatoires
  - Normalisation des formats (dates ISO, villes en majuscules)
  - Quarantaine des rejets → `data/silver/_quarantine/{table}/`

## Couche GOLD (données agrégées)
- **Rôle** : indicateurs métier prêts pour la restitution
- **Format** : Parquet + collections MongoDB
- **Indicateurs** :
  - CA par jour / par ville / par produit
  - Top 10 produits
  - Taux d'annulation
  - Nombre de commandes par statut

## Entrepôt MongoDB (modèle documentaire)
- Collections de **faits** : `fait_ventes`, `fait_livraisons`
- Collections de **dimensions** : `dim_clients`, `dim_produits`, `dim_villes`, `dim_dates`
- Collection de **quarantaine** : `quarantine_records`