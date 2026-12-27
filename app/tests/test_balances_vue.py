"""Balances (rapports 3 et 9) : une ligne par client par défaut, « + Commercial » = une ligne par client et par
commercial avec la colonne Commercial, filtre commercial (retour du 2026-12-27)."""
import pytest

from reporting import pdf_html, rapports
from reporting.generate import _vue_balance

TRANCHES = ["0-60j", "60-90j", "90-120j", "+120j"]


def _ligne(ref, nom, code, commercial, *tranches):
    return {"Ref Client": ref, "Nom Client": nom, "Code Commercial": code, "Commercial": commercial,
            **dict(zip(TRANCHES, tranches)), "Totale": sum(tranches)}


# Ce que renvoie l'API : une ligne par client et par commercial de la pièce, triée par Totale
LIGNES = [
    _ligne("C2", "BETA", 1, "NAFIL", 500.0, 0.0, 0.0, 0.0),
    _ligne("C1", "ALPHA", 1, "NAFIL", 100.0, 50.0, 0.0, 0.0),
    _ligne("C3", "GAMMA", 0, "Non identifié", 0.0, 0.0, 0.0, 120.0),
    _ligne("C1", "ALPHA", 2, "BOUJOUD", 0.0, 0.0, 0.0, 300.0),
]


def test_par_client_une_ligne_par_client():
    r = rapports.rapport_balance_agee(LIGNES)
    df = r.sections[0][1]
    assert list(df.columns) == ["Ref Client", "Nom Client", *TRANCHES, "Totale"]
    assert df["Ref Client"].tolist() == ["C2", "C1", "C3"]            # trié par encours décroissant
    alpha = df[df["Ref Client"] == "C1"].iloc[0]
    assert (alpha["0-60j"], alpha["60-90j"], alpha["+120j"], alpha["Totale"]) == (100.0, 50.0, 300.0, 450.0)
    assert r.totaux["nombre"] == 3 and r.totaux["Totale"] == 1070.0
    assert "Commercial" not in r.sous_titre


def test_par_commercial_lignes_d_un_client_cote_a_cote():
    r = rapports.rapport_balance_agee(LIGNES, par_commercial=True)
    df = r.sections[0][1]
    assert list(df.columns) == ["Ref Client", "Nom Client", "Commercial", *TRANCHES, "Totale"]
    assert list(zip(df["Ref Client"], df["Commercial"])) == [
        ("C2", "NAFIL"), ("C1", "BOUJOUD"), ("C1", "NAFIL"), ("C3", "Non identifié")]
    assert r.totaux["nombre"] == 3 and r.totaux["Totale"] == 1070.0  # mêmes totaux que par client
    assert "Par commercial" in r.sous_titre


def test_commercial_choisi_garde_ses_factures_et_la_colonne():
    r = rapports.rapport_balance_agee(LIGNES, commercial=1)
    df = r.sections[0][1]
    assert "Commercial" in df.columns and set(df["Commercial"]) == {"NAFIL"}
    assert df["Ref Client"].tolist() == ["C2", "C1"] and r.totaux["Totale"] == 650.0
    assert "Commercial : NAFIL" in r.sous_titre


def test_balance_par_mois_meme_regroupement():
    mois = ["2026-07", "2026-08"]
    lignes = [{"Ref Client": "C1", "Nom Client": "ALPHA", "Code Commercial": c, "Commercial": n, "A Nouveau": an,
               mois[0]: m1, mois[1]: m2, "En Cours": ec, "Totale": an + m1 + m2 + ec}
              for c, n, an, m1, m2, ec in [(1, "NAFIL", 10.0, 0.0, 5.0, 1.0), (2, "BOUJOUD", 0.0, 7.0, 0.0, 0.0)]]
    df = rapports.rapport_balance(lignes).sections[0][1]
    assert list(df.columns) == ["Ref Client", "Nom Client", "A Nouveau", *mois, "En Cours", "Totale"]
    assert df.iloc[0][["A Nouveau", mois[0], mois[1], "En Cours", "Totale"]].tolist() == [10.0, 7.0, 5.0, 1.0, 23.0]
    df = rapports.rapport_balance(lignes, par_commercial=True).sections[0][1]
    assert list(df.columns)[:3] == ["Ref Client", "Nom Client", "Commercial"] and len(df) == 2


def test_rapport_vide():
    for fn in (rapports.rapport_balance, rapports.rapport_balance_agee):
        assert fn([]).totaux == {"nombre": 0}


def test_filtres_de_la_vue():
    assert _vue_balance({}, []) == (None, False, {"par_commercial": False})
    assert _vue_balance({"commercial": 5}, []) == (5, True, {"commercial": 5, "par_commercial": True})
    # commercial choisi dans le front : passé en co_no, repris pour l'en-tête du PDF
    assert _vue_balance({"par_commercial": True}, [7]) == (7, True, {"par_commercial": True, "commercial": 7})
    assert _vue_balance({}, [7])[2] == {"par_commercial": False}   # collaborateur, vue par client
    with pytest.raises(ValueError):
        _vue_balance({"par_commercial": "oui"}, [])


@pytest.mark.parametrize("filtres, attendu, absent", [
    ({"par_commercial": False}, "Par client", "Client × commercial"),
    ({"par_commercial": True}, "Client × commercial", "Par client"),
])
def test_pastilles_du_pdf(filtres, attendu, absent):
    r = rapports.rapport_balance_agee(LIGNES, par_commercial=filtres["par_commercial"])
    r.filtres = filtres
    page = pdf_html.page_html(r, "muliparts", "2026-12-27T07:00:00")
    assert attendu in page and absent not in page
    assert ("BOUJOUD" in page) == filtres["par_commercial"]


def test_pastille_du_commercial_choisi():
    r = rapports.rapport_balance_agee(LIGNES, commercial=1)
    r.filtres = {"par_commercial": True, "commercial": 1}
    page = pdf_html.page_html(r, "muliparts", "")
    assert "Client × commercial" in page and "NAFIL" in page and "BOUJOUD" not in page
