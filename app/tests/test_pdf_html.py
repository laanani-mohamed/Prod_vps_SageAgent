"""PDF des rapports mis en page en HTML (reporting/pdf_html.py), d'après les maquettes : les 9 rapports, la mise en forme
des nombres, l'impression par Chrome (sautée sans Chrome) et le repli sur l'export FPDF.
Lancement : .venv/bin/python -m pytest tests/test_pdf_html.py -v"""
import re

import pandas as pd
import pytest

from reporting import pdf_html, rapports

NB = pdf_html.NB
MOIS = ["Juin 2026", "Juillet 2026", "Août 2026", "Septembre 2026", "Octobre 2026", "Novembre 2026"]


def _ca():
    r = rapports.rapport_ca([
        {"do_tiers": "C1", "ct_intitule": "A&B <script>x</script>", "ca_ht": 1234567.891, "nb_factures": 3, "moyenne_facture": 411522.63, "pct_ca": 75.0},
        {"do_tiers": "C2", "ct_intitule": "GAMMA", "ca_ht": 411522.63, "nb_factures": 1, "moyenne_facture": 411522.63, "pct_ca": 25.0},
    ], "client", "2026-01-01", "2026-12-24")
    r.filtres = {"group_by": "client", "date_from": "2026-01-01", "date_to": "2026-12-24"}
    return r


def _comparaison():
    r = rapports.rapport_comparaison_ca([{"do_tiers": "C1", "ct_intitule": "ALPHA", "ca_ht": 100.0}],
                                        [{"do_tiers": "C1", "ct_intitule": "ALPHA", "ca_ht": 80.0},
                                         {"do_tiers": "C2", "ct_intitule": "BETA", "ca_ht": 50.0}],
                                        "client", ("2025-01-01", "2025-12-24"), ("2026-01-01", "2026-12-24"))
    r.filtres = {"group_by": "client", "date_from_1": "2025-01-01", "date_to_1": "2025-12-24",
                 "date_from_2": "2026-01-01", "date_to_2": "2026-12-24"}
    return r


def _balance(agee=False):
    base = {"Ref Client": "C1", "Nom Client": "ALPHA", "Commercial": "NAFIL", "Code Commercial": 5}
    if agee:
        return rapports.rapport_balance_agee([{**base, "0-60j": 100.0, "60-90j": 0.0, "90-120j": 50.0, "+120j": 0.0, "Totale": 150.0}])
    return rapports.rapport_balance([{**base, "A Nouveau": 10.0, **{m: 0.0 for m in MOIS}, "En Cours": 1500.4, "Totale": 1510.4}])


def _stock():
    return rapports.rapport_valeur_stock([
        {"de_intitule": "SIEGE", "fa_intitule": "FILTRES", "ar_ref": "F-1", "ar_design": "Filtre", "qte_stock": 4, "prix_revient": 2.5, "valeur_stock": 10.0},
        {"de_intitule": "AGADIR", "fa_intitule": "HUILES", "ar_ref": "H-1", "ar_design": "Huile", "qte_stock": 1, "prix_revient": 5.0, "valeur_stock": 5.0},
    ])


def _visite():
    r = rapports.rapport_visite_client({
        "bc_en_cours": [{"N° BC": "BC1", "Date BC": "2026-12-01", "Montant HT": 100.0, "Montant TTC": 120.0}],
        "factures_non_reglees": [{"N° Facture": f"FA{i}", "Date Facture": f"2026-0{i}-01", "Montant HT": 10.0, "Montant TTC": 12.0,
                                  "Reste à Payer": 12.0} for i in range(1, 9)],
        "articles_par_mois": [{"Référence": "F-1", "Désignation": "Filtre", **{m: 1.0 for m in MOIS}, "En Cours": 0.0, "Total Qté Vendue": 6.0}],
        "familles_actives": [{"Code Famille": "FI", "Nom Famille": "FILTRES", "CA HT": 300.0}],
        "familles_dormantes": [{"Code Famille": "HU", "Nom Famille": "HUILES", "CA HT": 40.0}],
        "familles_mortes": [{"Code Famille": "PN", "Nom Famille": "PNEUS"}],
        "comparaison_ca": [{"Période": "2025", **{m.split()[0]: 10.0 for m in MOIS}, "En Cours": 1.0, "Total": 61.0, "Évolution (%)": None},
                           {"Période": "2026", **{m.split()[0]: 20.0 for m in MOIS}, "En Cours": 2.0, "Total": 122.0, "Évolution (%)": 100.0}],
    }, "C1", "ALPHA")
    r.filtres = {"client": "C1"}
    return r


def _dormants():
    r = rapports.rapport_dormants([
        {"ar_ref": "F-1", "ar_design": "Filtre", "quantite_totale": 3, "prix_achat": 2.0, "valeur_stock": 6.0,
         "derniere_date_vente": "2025-01-10", "nbr_jours_inactif": 600},
        {"ar_ref": "H-1", "ar_design": "Huile", "quantite_totale": 1, "prix_achat": 5.0, "valeur_stock": 5.0,
         "derniere_date_vente": None, "nbr_jours_inactif": 999999},
    ], 6)
    r.filtres = {"mois": 6}
    return r


def _peremption():
    r = rapports.rapport_peremption([
        {"ar_ref": "KX-1", "ar_design": "Canule", "fa_intitule": "CHIRURGIE", "ls_noserie": "L1", "ls_qterestant": 3.0,
         "ls_peremption": "2027-01-08", "jours_restants": 15},
    ], 60)
    r.filtres = {"jours": 60}
    return r


def _consommation():
    return rapports.rapport_consommation({
        "par_famille": [{"Famille": "FILTRES", "Qté Totale Consommée": 1200.0}],
        "par_article": [{"Famille": "FILTRES", "Réf. Article": "F-1", "Article": "Filtre", **{m: 200.0 for m in MOIS}, "Mois en cours": 0.0,
                         "Total Consommation": 1200.0, "Moyenne / Mois": 200.0, "Qté Actuelle": 5.0, "Qté Commandée": 2.0}],
    })


RAPPORTS = {"chiffre_affaire": _ca, "comparaison_ca": _comparaison, "balance": _balance, "balance_agee": lambda: _balance(True),
            "valeur_stock": _stock, "visite_client": _visite, "produits_dormants": _dormants,
            "lots_peremption": _peremption, "consommation": _consommation}


def test_nombres_a_la_francaise():
    assert pdf_html.fr(1234567.891) == f"1{NB}234{NB}567,89"
    assert pdf_html.fr(-0.001) == "0,00" and pdf_html.fr(-1500, 0) == f"-1{NB}500" and pdf_html.fr(float("nan")) == ""
    assert pdf_html.court(13377852.71) == "13,38 MMAD" and pdf_html.court(-2967612.44) == "-2,97 MMAD"
    assert pdf_html.court(97001.03) == "97,0 KMAD" and pdf_html.court(12.5) == "12,50 MAD"
    assert pdf_html.nb(1, "lot") == "1 lot" and pdf_html.nb(0, "lot") == "0 lot" and pdf_html.nb(1251, "article") == f"1{NB}251 articles"
    assert pdf_html.jour("2026-12-24") == "24/12/2026" and pdf_html.jour("05/05/2026") == "05/05/2026"


def test_decimales_selon_la_colonne():
    d = pdf_html.decimales
    assert d(pd.Series([2, 5], name="Code Collab.")) is None            # identifiant : texte, sans séparateur
    assert d(pd.Series([9008.0, 540.0], name="CA HT")) == 2             # montant : toujours 2 décimales
    assert d(pd.Series([18.0, 42.0], name="Qté Stock")) == 0
    assert d(pd.Series([3.67, 1.0], name="Moyenne / Mois")) == 2
    assert d(pd.Series(["8 mois", "Jamais vendu"], name="Mois Inactivité")) is None


@pytest.mark.parametrize("nom", RAPPORTS)
def test_page_des_9_rapports(nom):
    r = RAPPORTS[nom]()
    h = pdf_html.page_html(r, "muliparts", "2026-12-23T20:04:03+00:00")
    numero, accent, _ = pdf_html.RAPPORTS[nom]
    assert f">{numero:02d}<" in h and accent in h                    # pastille du rapport à sa couleur
    assert "données Sage du 23/12/2026 20:04" in h and 'src="data:image/png;base64,' in h   # logo du client
    assert f'"ITBORD · Rapport {numero} — ' in h and "counter(pages)" in h                   # pied de page
    assert "<tfoot>" in h and "<thead>" in h                         # en-tête et total répétés sur chaque page
    assert "nan" not in re.sub(r"<[^>]+>", " ", h).split() and "None" not in h


def test_contenu_du_rapport_ca():
    h = pdf_html.page_html(_ca(), "muliparts", "")
    assert "<script>x</script>" not in h and "A&amp;B &lt;script&gt;" in h   # valeurs de la base échappées
    assert f"1{NB}646{NB}090,52" in h and "2 clients" in h and "100,0 %" in h  # ligne Total
    assert "Période du 01/01/2026 au 24/12/2026" in h and "1,65 MMAD" in h


def test_visite_page_1_puis_listes_completes():
    h = pdf_html.page_html(_visite(), "muliparts", "")
    assert "8 factures · 5 plus anciennes" in h and "2 · Factures non réglées — liste complète" in h
    assert h.index("FA1<") < h.index("FA5<") and "▲ 100,0 %" in h       # plus anciennes d'abord, évolution du CA
    assert "1 · BCs en cours" in h and "3 · Articles par mois" in h


def test_client_sans_logo():
    h = pdf_html.page_html(_stock(), "client_inconnu", "")
    assert '<span class="logo-texte">CLIENT INCONNU</span>' in h


@pytest.fixture(scope="module")
def chrome():
    if not pdf_html.chrome():
        pytest.skip("Chrome headless introuvable")


@pytest.mark.parametrize("nom", RAPPORTS)
def test_pdf_imprime_par_chrome(chrome, nom):
    pdf = RAPPORTS[nom]().pdf("2026-12-23T20:04:03+00:00", "muliparts")
    assert pdf.startswith(b"%PDF") and b"Skia/PDF" in pdf
    assert b"/CIDFontType2" in pdf and b"/Type3" not in pdf          # polices statiques embarquées, pas en Type 3
    assert b"/StructElem" not in pdf                                  # sans balisage : PDF léger


def test_repli_sur_fpdf_sans_chrome(monkeypatch):
    monkeypatch.setenv("ITBORD_CHROME", "/chemin/absent/chrome")
    pdf = _ca().pdf()
    assert pdf.startswith(b"%PDF") and b"Skia/PDF" not in pdf


# ---------------------------------------------------------------------------
# Bon de commande client (A4 portrait)
# ---------------------------------------------------------------------------
def _lignes_bc():
    l = [{"ref": "FRE-PL-2041", "design": "Plaquettes de frein avant", "qte": 20.0, "pu": 185.0, "remise": 10.0, "stock": 14.0},
         {"ref": "KIT-DI-7710", "design": "Kit de distribution complet avec pompe à eau, galets tendeurs et courroie crantée & <b>",
          "qte": 1.0, "pu": 1250.0, "remise": 0.0, "stock": 0.0},
         {"ref": "FIL-HU-0815", "design": "Filtre à huile", "qte": 2.5, "pu": 42.5, "remise": 0.0, "stock": 120.0}]
    for b in l:
        b["total"] = b["pu"] * b["qte"] * (1 - b["remise"] / 100)
    return l


def _bc(remise_globale=5.0, commercial=None, lignes=None):
    from datetime import datetime
    lignes = lignes or _lignes_bc()
    brut = sum(b["total"] for b in lignes)
    ht = brut * (1 - remise_globale / 100)
    return pdf_html.bon_commande("muliparts", {"code": "C0003", "nom": "Atlas Pièces Auto"},
                                 commercial or {"code": 12, "nom": "AMRANI Youssef"}, lignes, remise_globale, 20.0,
                                 {"lignes": brut, "ht": ht, "tva": ht * 0.2, "ttc": ht * 1.2}, datetime(2026, 12, 24, 10, 42),
                                 "2026-12-23T20:04:03+00:00")


def test_bon_commande_page():
    h = _bc()
    assert "size:A4 portrait" in h and f'background:{pdf_html.BLEU}' in h and ">BC<" in h
    assert "Atlas Pièces Auto" in h and ">C0003<" in h and "AMRANI Youssef" in h and "<b>12</b>" in h
    assert ">24/12/2026<" in h and "Heure <b>10:42</b>" in h and "données Sage du 23/12/2026 20:04" in h
    assert '"ITBORD · Bon de commande — C0003"' in h and "counter(pages)" in h
    assert ">FRE-<wbr>PL-<wbr>2041<" in h                                         # coupure seulement après un séparateur
    assert "&lt;b&gt;" in h and "& <b>" not in h                                    # désignation échappée
    assert "Stock" not in re.sub(r"<[^>]+>", " ", h.split("<thead>")[1])           # pas de stock dans le tableau
    assert "text-overflow" not in h and "table-layout:fixed" in h                 # réf. et désignation jamais tronquées
    assert f"1{NB}250,00" in h and ">2,5<" in h and "10 %" in h                    # PU, quantité décimale, remise de ligne
    assert "Remise globale 5 %" in h and "Total lignes HT" in h and " MAD</span>" in h


def test_bon_commande_stock_insuffisant():
    h = _bc()
    texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h.split('class="alerte"')[1].split("</div></div>")[0]))
    assert "2 articles en stock insuffisant :" in texte
    assert "FRE-PL-2041 (20 commandés sur 14 en stock)" in texte and "KIT-DI-7710 (1 commandé sur 0 en stock)" in texte
    assert "FIL-HU-0815" not in texte


def test_bon_commande_sans_alerte_ni_remise_globale_commercial_inconnu():
    lignes = [l for l in _lignes_bc() if l["ref"] == "FIL-HU-0815"]
    h = _bc(0.0, {"code": 0, "nom": "Non identifié"}, lignes)
    assert 'class="alerte"' not in h and "Remise globale" not in h and "Total lignes HT" not in h
    assert "Non identifié" in h and "Code <b>0</b>" not in h and "1 article<" in h


def test_bon_commande_vue(monkeypatch):
    """api.bi.vues.bon_commande : stock relu dans Sage (with_stock) ; commercial connecté, sinon attitré du client,
    sinon « Non identifié » ; PDF Chrome ou FPDF."""
    from api.bi import vues, vues_analyse
    monkeypatch.setattr(vues_analyse, "_noms_commerciaux", lambda schema: {0: "Aucun Collaborateur", 7: "MOHAMED MED", 12: "AMRANI Youssef"})
    from api.referentiel.schemas import ArticleDetailRequest
    vus = []
    def ref(req, endpoint):
        vus.append(req)
        if endpoint == "comptes-tiers":
            return pd.DataFrame([{"ct_num": "C0003", "ct_intitule": "ATLAS", "co_no": 12.0, "co_nom": "AMRANI", "co_prenom": "Youssef"},
                                 {"ct_num": "C0004", "ct_intitule": "BETA", "co_no": None, "co_nom": None, "co_prenom": None}])
        return pd.DataFrame([{"ar_ref": "F-1", "ar_design": "Filtre", "fa_codefamille": "FI", "ar_prixven": 10.0, "qte_stock_totale": 3.0}])
    monkeypatch.setattr(vues, "_ref", ref)
    pages = []
    monkeypatch.setattr(pdf_html, "imprimer", lambda page: pages.append(page) or b"%PDF-1.4 test")
    nom, contenu = vues.bon_commande("muliparts", "C0003", [{"ar_ref": "F-1", "qte": 5, "remise_pct": 0}], 0, "2026-12-23T20:04:03+00:00")
    assert re.fullmatch(r"C0003_\d{4}-\d{2}-\d{2}\.pdf", nom) and contenu.startswith(b"%PDF")
    assert any(isinstance(r, ArticleDetailRequest) and r.with_stock for r in vus)
    assert "AMRANI Youssef" in pages[0] and "F-1</b> (5 commandés sur 3 en stock)" in pages[0]
    vues.bon_commande("muliparts", "C0004", [{"ar_ref": "F-1", "qte": 1, "remise_pct": 0}], 0, None)
    assert "Non identifié" in pages[1] and "Aucun Collaborateur" not in pages[1]
    vues.bon_commande("muliparts", "C0003", [{"ar_ref": "F-1", "qte": 1, "remise_pct": 0}], 0, None, co_no_session=7)
    assert "MOHAMED MED" in pages[2] and "<b>7</b>" in pages[2] and "AMRANI" not in pages[2]   # commercial connecté d'abord
    with pytest.raises(ValueError):
        vues.bon_commande("muliparts", "C9999", [{"ar_ref": "F-1", "qte": 1, "remise_pct": 0}], 0, None)
    monkeypatch.setattr(pdf_html, "imprimer", lambda page: (_ for _ in ()).throw(RuntimeError("pas de Chrome")))
    nom, contenu = vues.bon_commande("muliparts", "C0003", [{"ar_ref": "F-1", "qte": 1, "remise_pct": 0}], 0, None)
    assert contenu.startswith(b"%PDF") and b"Skia/PDF" not in contenu              # repli sur l'ancien PDF FPDF


def test_bon_commande_imprime_par_chrome(chrome):
    pdf = pdf_html.imprimer(_bc())
    assert pdf.startswith(b"%PDF") and b"Skia/PDF" in pdf and b"/Type3" not in pdf and b"/StructElem" not in pdf
