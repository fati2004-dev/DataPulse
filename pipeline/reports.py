# pipeline/reports.py
"""
Rapports Excel automatisés (XlsxWriter) depuis la couche Gold.

Feuilles : Synthèse (KPI), CA mensuel, Top produits, Villes, Annulations,
Croisé Ville × Catégorie (tableau croisé), Alertes stock, Qualité.
Chaque feuille porte un graphique natif Excel.
"""

from datetime import datetime
import io
import logging
from pathlib import Path

import pandas as pd
import xlsxwriter

from pipeline.config import REPORTS_DIR
from pipeline.gold import read_gold
from pipeline.silver import read_quarantine

log = logging.getLogger("datapulse.reports")

NAVY, ACCENT, LIGHT = "#0F172A", "#6366F1", "#EEF2FF"


def _write_table(wb, ws, df: pd.DataFrame, row: int, col: int, money_cols=(), pct_cols=()):
    hdr = wb.add_format({"bold": True, "font_color": "white", "bg_color": NAVY,
                         "border": 1, "align": "center", "valign": "vcenter"})
    money = wb.add_format({"num_format": '#,##0.00 "MAD"', "border": 1})
    pct = wb.add_format({"num_format": "0.0%", "border": 1})
    cell = wb.add_format({"border": 1})
    for j, c in enumerate(df.columns):
        ws.write(row, col + j, c, hdr)
        width = max(len(str(c)), *(len(str(v)) for v in df[c].head(50))) if len(df) else len(c)
        ws.set_column(col + j, col + j, min(max(width + 2, 12), 40))
    for i, rec in enumerate(df.itertuples(index=False), start=1):
        for j, v in enumerate(rec):
            name = df.columns[j]
            fmt = money if name in money_cols else pct if name in pct_cols else cell
            if pd.isna(v):
                ws.write_blank(row + i, col + j, None, fmt)
            elif isinstance(v, pd.Timestamp):
                ws.write(row + i, col + j, v.strftime("%Y-%m-%d"), fmt)
            else:
                ws.write(row + i, col + j, v.item() if hasattr(v, "item") else v, fmt)
    return row + len(df)


def _title(wb, ws, text, sub=None):
    ws.write(0, 0, text, wb.add_format({"bold": True, "font_size": 18, "font_color": NAVY}))
    if sub:
        ws.write(1, 0, sub, wb.add_format({"italic": True, "font_color": "#64748B"}))


def _chart(wb, ws, kind, sheet, n, cat_col, val_col, title, anchor, subtype=None, color=ACCENT):
    ch = wb.add_chart({"type": kind, **({"subtype": subtype} if subtype else {})})
    ch.add_series({
        "name": title,
        "categories": [sheet, 4, cat_col, 3 + n, cat_col],
        "values": [sheet, 4, val_col, 3 + n, val_col],
        **({"fill": {"color": color}, "line": {"color": color}} if kind != "pie" else
           {"data_labels": {"percentage": True}}),
    })
    ch.set_title({"name": title})
    ch.set_legend({"none": kind != "pie"})
    ch.set_size({"width": 720, "height": 360})
    ws.insert_chart(anchor, ch)


def build_report(target) -> None:
    kpis = read_gold("kpis").iloc[0]
    fv = read_gold("fait_ventes")
    wb = xlsxwriter.Workbook(target, {"in_memory": True, "nan_inf_to_errors": True})
    gen = f"Généré le {datetime.now():%d/%m/%Y %H:%M} — source : entrepôt DataPulse (couche Gold)"

    # ── Synthèse ──
    ws = wb.add_worksheet("Synthèse")
    _title(wb, ws, "DataPulse — Rapport de performance e-commerce", gen)
    lbl = wb.add_format({"bold": True, "bg_color": LIGHT, "border": 1, "font_color": NAVY})
    val_money = wb.add_format({"num_format": '#,##0.00 "MAD"', "border": 1, "bold": True})
    val_int = wb.add_format({"num_format": "#,##0", "border": 1, "bold": True})
    val_pct = wb.add_format({"num_format": "0.0%", "border": 1, "bold": True})
    rows = [("Chiffre d'affaires net", kpis["ca_net"], val_money),
            ("Commandes (uniques)", kpis["nb_commandes"], val_int),
            ("Commandes facturées", kpis["nb_commandes_ca"], val_int),
            ("Panier moyen", kpis["panier_moyen"], val_money),
            ("Clients actifs", kpis["nb_clients_actifs"], val_int),
            ("Articles vendus", kpis["articles_vendus"], val_int),
            ("Taux d'annulation", kpis["taux_annulation"], val_pct),
            ("Montant remboursé", kpis["montant_rembourse"], val_money),
            ("Délai moyen de livraison (j)", kpis["delai_moyen_livraison"], val_int),
            ("Produits en alerte stock", kpis["produits_en_alerte"], val_int)]
    ws.set_column(0, 0, 34)
    ws.set_column(1, 1, 22)
    for i, (k, v, f) in enumerate(rows):
        ws.write(3 + i, 0, k, lbl)
        ws.write(3 + i, 1, float(v), f)

    # ── Feuilles avec graphiques ──
    def sheet(name, df, title, kind, cat, val, money=(), pct=(), subtype=None):
        ws = wb.add_worksheet(name)
        _title(wb, ws, title, gen)
        _write_table(wb, ws, df, 3, 0, money, pct)
        if len(df):
            _chart(wb, ws, kind, name, len(df), cat, val, title,
                   f"{chr(ord('A') + len(df.columns) + 1)}4", subtype)

    cm = read_gold("ca_mensuel").rename(columns={"annee_mois": "mois"})
    cm["ca"] = cm["ca"].round(2)
    sheet("CA mensuel", cm, "Chiffre d'affaires mensuel", "column", 0, 1, money=("ca",))

    tp = read_gold("top_produits")
    sheet("Top produits", tp, "Top 10 produits par CA", "bar", 1, 4, money=("ca",))

    villes = read_gold("dim_villes")[["ville", "ca", "nb_commandes", "nb_clients", "taux_annulation"]]
    sheet("Villes", villes, "CA par ville", "column", 0, 1, money=("ca",), pct=("taux_annulation",))

    an = read_gold("annulations_par_motif")
    sheet("Annulations", an, "Annulations par motif", "pie", 0, 1, money=("montant",))

    # ── Tableau croisé ville × catégorie ──
    pv = (fv[fv["est_ca"]].pivot_table(index="ville_livraison", columns="categorie",
                                        values="montant_total", aggfunc="sum",
                                        fill_value=0, margins=True, margins_name="Total")
          .round(2).reset_index().rename(columns={"ville_livraison": "Ville"}))
    ws = wb.add_worksheet("Croisé Ville×Catégorie")
    _title(wb, ws, "Tableau croisé — CA par ville et catégorie", gen)
    _write_table(wb, ws, pv, 3, 0, money_cols=[c for c in pv.columns if c != "Ville"])
    cats = [c for c in pv.columns if c not in ("Ville", "Total")]
    ch = wb.add_chart({"type": "column", "subtype": "stacked"})
    palette = ["#6366F1", "#22D3EE", "#F472B6", "#F59E0B"]
    for j, c in enumerate(cats):
        cidx = list(pv.columns).index(c)
        ch.add_series({"name": c, "categories": [ws.name, 4, 0, 2 + len(pv), 0],
                       "values": [ws.name, 4, cidx, 2 + len(pv), cidx],
                       "fill": {"color": palette[j % len(palette)]}})
    ch.set_title({"name": "CA par ville (empilé par catégorie)"})
    ch.set_size({"width": 760, "height": 380})
    ws.insert_chart(f"{chr(ord('A') + len(pv.columns) + 1)}4", ch)

    # ── Alertes & qualité ──
    ws = wb.add_worksheet("Alertes stock")
    _title(wb, ws, "Produits sous le seuil d'alerte", gen)
    _write_table(wb, ws, read_gold("alertes_stock"), 3, 0)

    q = read_quarantine()
    ws = wb.add_worksheet("Qualité")
    _title(wb, ws, "Qualité des données — enregistrements en quarantaine", gen)
    if len(q):
        qq = (q.groupby(["table_source", "raison_rejet"]).size()
              .rename("nb_rejets").reset_index().sort_values("nb_rejets", ascending=False))
        _write_table(wb, ws, qq, 3, 0)
    wb.close()


def run() -> dict:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"rapport_datapulse_{datetime.now():%Y%m%d}.xlsx"
    build_report(path)
    log.info("rapport Excel → %s", path)
    return {"fichier": str(path.relative_to(REPORTS_DIR.parent))}


def build_report_bytes() -> bytes:
    buf = io.BytesIO()
    build_report(buf)
    return buf.getvalue()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(run())
