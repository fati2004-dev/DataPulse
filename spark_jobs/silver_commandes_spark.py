# spark_jobs/silver_commandes_spark.py
"""
Version PySpark de la transformation Silver des commandes (mêmes règles que
pipeline/silver.py), avec écriture vers MongoDB via le MongoDB Spark Connector.

Nécessite Java 17 + PySpark (à lancer dans un conteneur Spark ou une machine avec Java) :
  spark-submit --packages org.mongodb.spark:mongo-spark-connector_2.12:10.4.0 \
      spark_jobs/silver_commandes_spark.py [--to-mongo]
"""

import sys

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

BRONZE = "data/bronze"
SILVER = "data/silver_spark"
MONGO_URI = "mongodb://admin:datapulse2026@localhost:27018/datapulse?authSource=admin"
STATUTS = ["payée", "expédiée", "livrée", "annulée", "remboursée"]
MOYENS = ["carte", "virement", "cash", "paypal"]

spark = (SparkSession.builder.appName("datapulse-silver-commandes")
         .config("spark.mongodb.write.connection.uri", MONGO_URI)
         .getOrCreate())

cmd = spark.read.parquet(f"{BRONZE}/commandes")
cli = spark.read.parquet(f"{BRONZE}/clients").select("client_id", F.col("ville").alias("ville_client")).dropDuplicates(["client_id"])
prd = spark.read.parquet(f"{BRONZE}/produits").select("produit_id").dropDuplicates()

df = (cmd
      .withColumn("quantite", F.col("quantite").cast("int"))
      .withColumn("prix_unitaire", F.round(F.col("prix_unitaire").cast("double"), 2))
      .withColumn("montant_total", F.round(F.col("montant_total").cast("double"), 2))
      .withColumn("date_commande", F.coalesce(
          F.to_timestamp("date_commande", "yyyy-MM-dd HH:mm:ss"),
          F.to_timestamp("date_commande", "dd/MM/yyyy")))
      .join(cli, "client_id", "left")
      .withColumn("ville_livraison", F.coalesce("ville_livraison", "ville_client", F.lit("Inconnue")))
      .join(prd.withColumn("_prd_ok", F.lit(True)), "produit_id", "left"))

# Raisons de rejet (une colonne tableau, vide = ligne valide)
rules = {
    "client_inconnu": F.col("ville_client").isNull(),
    "produit_inconnu": F.col("_prd_ok").isNull(),
    "quantite_invalide": ~(F.col("quantite") >= 1),
    "montant_negatif": F.col("montant_total") < 0,
    "date_invalide": F.col("date_commande").isNull(),
    "statut_inconnu": ~F.col("statut").isin(STATUTS),
    "moyen_paiement_inconnu": ~F.col("moyen_paiement").isin(MOYENS),
}
df = df.withColumn("raisons", F.array_compact(F.array(*[
    F.when(F.coalesce(cond, F.lit(True)), F.lit(name)) for name, cond in rules.items()])))

quarantine = (df.filter(F.size("raisons") > 0)
              .select(F.lit("commandes").alias("table_source"),
                      F.col("commande_id").alias("cle_metier"),
                      F.col("raisons")[0].alias("raison_rejet"),
                      F.concat_ws(";", "raisons").alias("raisons"),
                      F.to_json(F.struct(*cmd.columns)).alias("payload"),
                      F.current_timestamp().alias("date_rejet")))

# Déduplication : une ligne par commande_id, la plus récemment ingérée
w = Window.partitionBy("commande_id").orderBy(F.col("_ingested_at").desc())
silver = (df.filter(F.size("raisons") == 0)
          .withColumn("_rn", F.row_number().over(w)).filter("_rn = 1")
          .drop("_rn", "raisons", "ville_client", "_prd_ok"))

silver.write.mode("overwrite").parquet(f"{SILVER}/commandes")
quarantine.write.mode("overwrite").parquet(f"{SILVER}/_quarantine/commandes")
print(f"silver={silver.count()} quarantaine={quarantine.count()}")

if "--to-mongo" in sys.argv:
    # Upsert idempotent sur la clé métier commande_id
    (silver.write.format("mongodb").mode("append")
     .option("database", "datapulse").option("collection", "silver_commandes")
     .option("operationType", "replace").option("idFieldList", "commande_id")
     .save())
    quarantine.write.format("mongodb").mode("append") \
        .option("database", "datapulse").option("collection", "quarantine_records").save()

spark.stop()
