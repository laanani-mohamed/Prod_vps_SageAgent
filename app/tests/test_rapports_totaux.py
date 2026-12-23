"""Ligne « Total » des exports PDF / Excel (retour MULIPARTS n° 2)."""
import io

import openpyxl
import pandas as pd

from reporting import rapports


def _ca_par_commercial():
    rows = [
        {"co_no": 5, "co_fullname": "NAFIL", "ca_ht": 1000.5, "nb_factures": 3, "moyenne_facture": 333.5, "pct_ca": 66.7},
        {"co_no": 9, "co_fullname": "BOUJOUD", "ca_ht": 500.0, "nb_factures": 2, "moyenne_facture": 250.0, "pct_ca": 33.3},
    ]
    return rapports.rapport_ca(rows, "commercial", "2026-01-01", "2026-12-31")


def test_total_en_derniere_ligne_avec_les_totaux_du_rapport():
    r = _ca_par_commercial()
    (_, df), = r._sections_avec_total()
    total = df.iloc[-1]
    assert total["Code Collab."] == "Total"
    assert total["CA HT"] == 1500.5 and total["Nb Factures"] == 2 + 3
    assert total["Moyenne / Facture"] == 1500.5 / 5          # moyenne globale, pas somme des moyennes
    assert pd.isna(total["% du CA"]) and pd.isna(total["Collaborateur"])
    assert df["Nb Factures"].dtype.kind == "i"                # reste entier : « 5 » et non « 5,00 » dans le PDF


def test_rapport_en_cache_non_modifie():
    r = _ca_par_commercial()
    r.pdf(), r.excel()
    assert len(r.sections[0][1]) == 2 and "Total" not in r.sections[0][1].iloc[:, 0].tolist()


def test_excel_total_en_gras():
    ws = openpyxl.load_workbook(io.BytesIO(_ca_par_commercial().excel())).active
    derniere = [c for c in ws[ws.max_row]]
    assert derniere[0].value == "Total" and derniere[0].font.bold
    assert derniere[2].value == 1500.5
    assert not ws[2][0].font.bold


def test_pdf_genere():
    assert _ca_par_commercial().pdf().startswith(b"%PDF")


def test_sections_multiples_consommation():
    r = rapports.rapport_consommation({
        "par_famille": [{"Famille": "FILTRES", "Qté Totale Consommée": 12.0}, {"Famille": "HUILES", "Qté Totale Consommée": 3.0}],
        "par_article": [{"Famille": "FILTRES", "Réf. Article": "F1", "Article": "Filtre", "Mois en cours": 2.0, "Total Consommation": 12.0},
                        {"Famille": "HUILES", "Réf. Article": "H1", "Article": "Huile", "Mois en cours": 1.0, "Total Consommation": 3.0}],
    })
    familles, articles = [df for _, df in r._sections_avec_total()]
    assert familles.iloc[-1].tolist() == ["Total", 15.0]
    assert articles.iloc[-1]["Famille"] == "Total" and articles.iloc[-1]["Total Consommation"] == 15.0
    wb = openpyxl.load_workbook(io.BytesIO(r.excel()))
    assert [ws[ws.max_row][0].value for ws in wb.worksheets] == ["Total", "Total"]


def test_visite_client_sans_total_pour_la_comparaison_et_les_sections_vides():
    r = rapports.rapport_visite_client({
        "factures_non_reglees": [{"N° Facture": "FC1", "Date Facture": "2026-01-02", "Montant HT": 100.0, "Montant TTC": 120.0, "Reste à Payer": 20.0}],
        "familles_mortes": [{"Code Famille": "X", "Nom Famille": "Xénon"}],
        "comparaison_ca": [{"Période": "2026", "Janv.": 10.0, "Total": 10.0}, {"Période": "2025", "Janv.": 8.0, "Total": 8.0}],
    }, "C1", "Client 1")
    s = dict(r._sections_avec_total())
    assert s["2-Factures non réglées"].iloc[-1].tolist() == ["Total", None, 100.0, 120.0, 20.0]
    assert len(s["6-Familles jamais vendues"]) == 1     # pas de colonne numérique : pas de Total
    assert len(s["7-Comparaison CA"]) == 2              # une ligne par année : pas de Total
    assert r.pdf().startswith(b"%PDF")


def test_tous_les_rapports_simples_ont_un_total():
    vides = {"comparaison_ca": rapports.rapport_comparaison_ca(
        [{"do_tiers": "C1", "ct_intitule": "A", "ca_ht": 10.0}], [{"do_tiers": "C1", "ct_intitule": "A", "ca_ht": 15.0}],
        "client", ("2025-01-01", "2025-12-31"), ("2026-01-01", "2026-12-31")),
        "balance_agee": rapports.rapport_balance_agee([{"Ref Client": "C1", "Nom Client": "A", "Commercial": "X", "Code Commercial": 1,
                                                        "0-60j": 5.0, "60-90j": 0.0, "90-120j": 0.0, "+120j": 1.0, "Totale": 6.0}])}
    cmp = vides["comparaison_ca"]._sections_avec_total()[0][1].iloc[-1]
    assert cmp["Code"] == "Total" and cmp["Ecart (MAD)"] == 5.0 and cmp["Evolution (%)"] == 50.0
    assert vides["balance_agee"]._sections_avec_total()[0][1].iloc[-1]["Totale"] == 6.0
