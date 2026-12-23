"""Calculs des retours MULIPARTS (lots 1 et 2), sans base de données."""
import polars as pl

from api.bi.business_logic.analytique_calculations import calc_taux_retour
from api.bi.business_logic.rapport_calculations import group_ca
from api.bi.use_cases.consommation_uc import _pivot_consommation
from config.objectifs_config import OBJECTIF_CA_DEFAUT, objectif_ca
from reporting import rapports

# Deux factures : FC1 (2 lignes, 2 familles), FC2 (1 ligne) ; ville portée par le client
LIGNES = pl.DataFrame({
    "do_piece": ["FC1", "FC1", "FC2"], "do_date": ["2026-01-05", "2026-01-05", "2026-02-10"],
    "do_tiers": ["C1", "C1", "C2"], "ct_intitule": ["A", "A", "B"], "ct_ville": ["CASA", "CASA", "RABAT"],
    "fa_intitule": ["FILTRES", "HUILES", "FILTRES"], "do_totalht_f": [100.0, 50.0, 30.0],
})


def test_group_ca_compte_les_factures_distinctes():
    par_client = {r["do_tiers"]: r for r in group_ca(LIGNES, "client")}
    assert par_client["C1"]["nb_factures"] == 1 and par_client["C1"]["ca_ht"] == 150.0   # 2 lignes, 1 facture
    par_famille = group_ca(LIGNES, "famille")
    assert [(r["fa_intitule"], r["ca_ht"], r["nb_factures"]) for r in par_famille] == [("FILTRES", 130.0, 2), ("HUILES", 50.0, 1)]
    assert round(sum(r["pct_ca"] for r in par_famille), 6) == 100.0
    assert [r["ct_ville"] for r in group_ca(LIGNES, "ville")] == ["CASA", "RABAT"]   # CA décroissant


def test_group_ca_par_mois_chronologique():
    assert [(r["mois"], r["ca_ht"]) for r in group_ca(LIGNES, "mois")] == [("2026-01", 150.0), ("2026-02", 30.0)]


def test_taux_retour_bons_et_factures_negatives():
    fac = pl.DataFrame({"do_totalht_f": [100.0, 200.0, 300.0, -40.0]})   # 4 factures dont 1 facture de retour (AV)
    br = pl.DataFrame({"do_piece": ["BR1"]})
    assert calc_taux_retour(br, fac) == (1, 1, 50.0)   # (1 BR + 1 facture de retour) ÷ 4 factures
    assert calc_taux_retour(br.clear(), fac.clear()) == (0, 0, 0.0)


def test_objectif_par_client():
    assert objectif_ca("MULIPARTS") == 10_000_000.0
    assert objectif_ca("client_inconnu") == OBJECTIF_CA_DEFAUT == 10_000_000.0


def test_consommation_qte_actuelle_et_commandee():
    rows = [{"ar_ref": "F1", "ar_design": "Filtre", "fa_codefamille": "FI", "fa_intitule": "FILTRES", "do_date": "2026-12-01", "do_type": 6, "dl_qte": 4}]
    _, articles = _pivot_consommation(rows, [{"ar_ref": "F1", "qte_stock": 12, "qte_commandee": 5}, {"ar_ref": "X", "qte_stock": 1, "qte_commandee": 0}])
    assert (articles[0]["Qté Actuelle"], articles[0]["Qté Commandée"]) == (12.0, 5.0)
    _, sans = _pivot_consommation(rows, [])                      # article absent du stock : 0, pas vide
    assert (sans[0]["Qté Actuelle"], sans[0]["Qté Commandée"]) == (0.0, 0.0)


def test_rapport_ca_par_famille_sans_total_de_factures():
    r = rapports.rapport_ca(group_ca(LIGNES, "famille"), "famille", "2026-01-01", "2026-12-31", villes=["CASA"], familles=None)
    assert r.totaux == {"nombre": 2, "CA HT": 180.0}             # Nb Factures non additif par famille
    assert r.sous_titre.endswith("|  Ville : CASA")
    assert r._sections_avec_total()[0][1].iloc[-1]["CA HT"] == 180.0


def test_comparaison_par_ville():
    p1 = group_ca(LIGNES.filter(pl.col("do_date") < "2026-02-01"), "ville")
    p2 = group_ca(LIGNES, "ville")
    df = rapports.rapport_comparaison_ca(p1, p2, "ville", ("2025-01-01", "2025-12-31"), ("2026-01-01", "2026-12-31")).sections[0][1]
    assert df.columns.tolist() == ["Ville", "CA Période 1", "CA Période 2", "Ecart (MAD)", "Evolution (%)"]
    assert df.set_index("Ville").loc["RABAT", "Ecart (MAD)"] == 30.0
