# pipeline/gold.py
"""
Couche GOLD — modèle analytique (faits + dimensions) et indicateurs métier.

Sorties (data/gold/*.parquet) :
  • dimensions : dim_clients, dim_produits, dim_villes, dim_dates
  • faits      : fait_ventes (1 ligne = 1 commande enrichie), fait_livraisons
  • agrégats   : kpis, ca_mensuel, ca_journalier, ca_par_ville, ca_par_categorie,
                 top_produits, annulations_par_motif, statuts_commandes, alertes_stock

Règle du chiffre d'affaires : seules les commandes payées / expédiées / livrées
comptent (annulées et remboursées exclues), après déduplication Silver.
"""

import logging

import numpy as np
import pandas as pd

from pipeline.config import (GOLD_DIR, SEUIL_ALERTE_STOCK, STATUTS_ANNULES,
                             STATUTS_CA, VILLES_COORDS)
from pipeline.silver import read_silver

log = logging.getLogger("datapulse.gold")

MOIS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.",
           "août", "sept.", "oct.", "nov.", "déc."]
JOURS_FR = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]


def build_fait_ventes(cmd, cli, prd, pay, liv, ann) -> pd.DataFrame:
    f = cmd.drop(columns=[c for c in cmd.columns if c.startswith("_")]).copy()
    f = f.merge(cli[["client_id", "nom", "prenom", "email", "ville"]]
                .rename(columns={"nom": "client_nom", "prenom": "client_prenom",
                                 "email": "client_email", "ville": "client_ville"}),
                on="client_id", how="left")
    f = f.merge(prd[["produit_id", "nom", "categorie"]]
                .rename(columns={"nom": "produit_nom"}), on="produit_id", how="left")
    pay1 = (pay.sort_values("date_paiement").drop_duplicates("commande_id", keep="last")
            [["commande_id", "paiement_id", "montant", "statut_paiement", "date_paiement"]]
            .rename(columns={"montant": "montant_paye"}))
    liv1 = (liv.sort_values("date_expedition").drop_duplicates("commande_id", keep="last")
            [["commande_id", "livraison_id", "transporteur", "statut_livraison",
              "delai_jours", "date_expedition"]])
    ann1 = (ann.sort_values("date_annulation").drop_duplicates("commande_id", keep="last")
            [["commande_id", "annulation_id", "motif", "montant_rembourse", "date_annulation"]]
            .rename(columns={"motif": "motif_annulation"}))
    f = f.merge(pay1, on="commande_id", how="left")
    f = f.merge(liv1, on="commande_id", how="left")
    f = f.merge(ann1, on="commande_id", how="left")

    f["est_ca"] = f["statut"].isin(STATUTS_CA)
    f["est_annulee"] = f["statut"].isin(STATUTS_ANNULES)
    f["ca_net"] = np.where(f["est_ca"], f["montant_total"], 0.0)
    f["date"] = f["date_commande"].dt.normalize()
    f["annee_mois"] = f["date_commande"].dt.strftime("%Y-%m")
    f["jour_semaine"] = f["date_commande"].dt.dayofweek.map(lambda d: JOURS_FR[d])
    f["heure"] = f["date_commande"].dt.hour
    return f.sort_values("date_commande").reset_index(drop=True)


def build_dim_dates(dates: pd.Series) -> pd.DataFrame:
    rng = pd.date_range(dates.min().normalize(), dates.max().normalize(), freq="D")
    d = pd.DataFrame({"date": rng})
    d["date_id"] = d["date"].dt.strftime("%Y%m%d").astype(int)
    d["annee"] = d["date"].dt.year
    d["trimestre"] = d["date"].dt.quarter
    d["mois"] = d["date"].dt.month
    d["nom_mois"] = d["mois"].map(lambda m: MOIS_FR[m - 1])
    d["semaine"] = d["date"].dt.isocalendar().week.astype(int)
    d["jour_semaine"] = d["date"].dt.dayofweek.map(lambda x: JOURS_FR[x])
    d["est_weekend"] = d["date"].dt.dayofweek >= 5
    return d


def build_dim_clients(cli, fv) -> pd.DataFrame:
    agg = (fv.groupby("client_id")
           .agg(nb_commandes=("commande_id", "count"),
                ca_total=("ca_net", "sum"),
                derniere_commande=("date_commande", "max"))
           .reset_index())
    d = cli.drop(columns=[c for c in cli.columns if c.startswith("_")]).merge(
        agg, on="client_id", how="left")
    d["nb_commandes"] = d["nb_commandes"].fillna(0).astype(int)
    d["ca_total"] = d["ca_total"].fillna(0.0).round(2)
    d["nom_complet"] = d["prenom"] + " " + d["nom"]
    q80 = d.loc[d["ca_total"] > 0, "ca_total"].quantile(0.8) if (d["ca_total"] > 0).any() else 0
    d["segment"] = np.select(
        [(d["ca_total"] > 0) & (d["ca_total"] >= q80),
         d["nb_commandes"] >= 3, d["nb_commandes"] >= 1],
        ["VIP", "Fidèle", "Occasionnel"], default="Inactif")
    return d


def build_dim_produits(prd, fv, stk) -> pd.DataFrame:
    ventes = (fv[fv["est_ca"]].groupby("produit_id")
              .agg(qte_vendue=("quantite", "sum"), ca=("ca_net", "sum"),
                   nb_commandes=("commande_id", "count"))
              .reset_index())
    mvt = stk.assign(signe=np.where(stk["type_mouvement"] == "entrée", 1, -1))
    mvt = (mvt.assign(delta=mvt["signe"] * mvt["quantite"])
           .groupby("produit_id")["delta"].sum().rename("mouvements_net").reset_index())
    d = prd.drop(columns=[c for c in prd.columns if c.startswith("_")])
    d = d.merge(ventes, on="produit_id", how="left").merge(mvt, on="produit_id", how="left")
    for c in ["qte_vendue", "nb_commandes", "mouvements_net"]:
        d[c] = d[c].fillna(0).astype(int)
    d["ca"] = d["ca"].fillna(0.0).round(2)
    d["stock_actuel"] = (d["stock_initial"] + d["mouvements_net"]).clip(lower=0)
    d["alerte_stock"] = d["stock_actuel"] < SEUIL_ALERTE_STOCK
    return d


def build_dim_villes(fv, cli) -> pd.DataFrame:
    rows = []
    for v, (lat, lon) in VILLES_COORDS.items():
        rows.append({"ville": v, "lat": lat, "lon": lon})
    d = pd.DataFrame(rows)
    ca = (fv.groupby("ville_livraison")
          .agg(ca=("ca_net", "sum"), nb_commandes=("commande_id", "count"),
               nb_annulees=("est_annulee", "sum"))
          .reset_index().rename(columns={"ville_livraison": "ville"}))
    nb_cli = cli.groupby("ville")["client_id"].count().rename("nb_clients").reset_index()
    d = d.merge(ca, on="ville", how="outer").merge(nb_cli, on="ville", how="left")
    d = d.fillna({"ca": 0.0, "nb_commandes": 0, "nb_annulees": 0, "nb_clients": 0})
    d["taux_annulation"] = np.where(d["nb_commandes"] > 0,
                                    d["nb_annulees"] / d["nb_commandes"], 0.0)
    return d.sort_values("ca", ascending=False).reset_index(drop=True)


def build_aggregates(fv, dim_prd, liv) -> dict[str, pd.DataFrame]:
    ca = fv[fv["est_ca"]]
    n = len(fv)
    kpis = pd.DataFrame([{
        "ca_net": round(ca["montant_total"].sum(), 2),
        "nb_commandes": n,
        "nb_commandes_ca": len(ca),
        "panier_moyen": round(ca["montant_total"].mean(), 2) if len(ca) else 0.0,
        "nb_clients_actifs": fv["client_id"].nunique(),
        "taux_annulation": round(fv["est_annulee"].mean(), 4) if n else 0.0,
        "montant_rembourse": round(fv["montant_rembourse"].fillna(0).sum(), 2),
        "articles_vendus": int(ca["quantite"].sum()),
        "delai_moyen_livraison": round(liv["delai_jours"].mean(), 2) if len(liv) else 0.0,
        "produits_en_alerte": int(dim_prd["alerte_stock"].sum()),
    }])
    ca_mensuel = (fv.groupby("annee_mois")
                  .agg(ca=("ca_net", "sum"), nb_commandes=("commande_id", "count"),
                       nb_annulees=("est_annulee", "sum"))
                  .reset_index())
    ca_journalier = (fv.groupby("date").agg(ca=("ca_net", "sum"),
                                            nb_commandes=("commande_id", "count"))
                     .reset_index())
    ca_par_ville = (ca.groupby("ville_livraison")
                    .agg(ca=("montant_total", "sum"), nb_commandes=("commande_id", "count"))
                    .reset_index().sort_values("ca", ascending=False))
    ca_par_categorie = (ca.groupby("categorie")
                        .agg(ca=("montant_total", "sum"), qte=("quantite", "sum"))
                        .reset_index().sort_values("ca", ascending=False))
    top_produits = (dim_prd.sort_values("ca", ascending=False)
                    [["produit_id", "nom", "categorie", "qte_vendue", "ca", "stock_actuel"]]
                    .head(10).reset_index(drop=True))
    annul = fv[fv["est_annulee"]]
    annulations_par_motif = (annul.groupby(annul["motif_annulation"].fillna("non renseigné"))
                             .agg(nb=("commande_id", "count"),
                                  montant=("montant_total", "sum"))
                             .reset_index().rename(columns={"motif_annulation": "motif"})
                             .sort_values("nb", ascending=False))
    statuts = (fv.groupby("statut").agg(nb=("commande_id", "count"),
                                         montant=("montant_total", "sum"))
               .reset_index().sort_values("nb", ascending=False))
    alertes = (dim_prd[dim_prd["alerte_stock"]]
               [["produit_id", "nom", "categorie", "stock_actuel", "qte_vendue"]]
               .sort_values("stock_actuel"))
    return {"kpis": kpis, "ca_mensuel": ca_mensuel, "ca_journalier": ca_journalier,
            "ca_par_ville": ca_par_ville, "ca_par_categorie": ca_par_categorie,
            "top_produits": top_produits, "annulations_par_motif": annulations_par_motif,
            "statuts_commandes": statuts, "alertes_stock": alertes}


def run() -> dict:
    cli, prd, cmd = read_silver("clients"), read_silver("produits"), read_silver("commandes")
    pay, liv, ann = read_silver("paiements"), read_silver("livraisons"), read_silver("annulations")
    stk = read_silver("stock")

    fv = build_fait_ventes(cmd, cli, prd, pay, liv, ann)
    fait_liv = liv.drop(columns=[c for c in liv.columns if c.startswith("_")]).merge(
        fv[["commande_id", "client_id", "produit_id", "montant_total", "statut"]],
        on="commande_id", how="left")
    dim_prd = build_dim_produits(prd, fv, stk)
    tables = {
        "fait_ventes": fv,
        "fait_livraisons": fait_liv,
        "dim_clients": build_dim_clients(cli, fv),
        "dim_produits": dim_prd,
        "dim_villes": build_dim_villes(fv, cli),
        "dim_dates": build_dim_dates(fv["date_commande"]),
        **build_aggregates(fv, dim_prd, liv),
    }
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_parquet(GOLD_DIR / f"{name}.parquet", index=False)
        log.info("gold %-22s %5d lignes", name, len(df))
    return {name: len(df) for name, df in tables.items()}


def read_gold(name: str) -> pd.DataFrame:
    path = GOLD_DIR / f"{name}.parquet"
    return pd.read_parquet(path) if path.exists() else pd.DataFrame()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(run())
