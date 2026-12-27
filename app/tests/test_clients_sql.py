"""Chiffres des retours MULIPARTS recoupés sur la vraie base de CHAQUE client, par des requêtes SQL écrites à part
(lecture seule). Un client sans facture sur l'année est sauté. Ignoré si la base n'est pas joignable.
Lancement : .venv/bin/python -m pytest tests/test_clients_sql.py -v"""
import io
from datetime import date

import openpyxl
import psycopg2
import pytest

from config.db_config import DB_CONFIG
from config.objectifs_config import OBJECTIFS_CA, objectif_ca

DU, AU = f"{date.today().year}-01-01", date.today().isoformat()
FACTURES = "do_domaine = 0 AND do_type IN (6, 7) AND do_date::date BETWEEN %(du)s AND %(au)s"
FACTURES_E = "e.do_domaine = 0 AND e.do_type IN (6, 7) AND e.do_date::date BETWEEN %(du)s AND %(au)s"
LIGNES = "{s}.f_docligne l JOIN {s}.f_docentete e ON (e.do_domaine, e.do_type, e.do_piece) = (l.do_domaine, l.do_type, l.do_piece)"
P = {"du": DU, "au": AU}


@pytest.fixture(scope="module")
def sql():
    from api.db import close_db_pool, init_db_pool
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        init_db_pool()
    except Exception as e:
        pytest.skip(f"base injoignable : {e}")
    conn.set_session(readonly=True)

    def lire(q, p=P):
        with conn.cursor() as cur:
            cur.execute(q, p)
            return cur.fetchall()
    yield lire
    conn.close()
    close_db_pool()


@pytest.fixture(scope="module", params=sorted(OBJECTIFS_CA))
def s(request, sql):
    schema = f'"{request.param}"'
    if not sql(f"SELECT 1 FROM {schema}.f_docentete WHERE {FACTURES} LIMIT 1"):
        pytest.skip(f"{request.param} : aucune facture en {date.today().year}")
    return request.param


def q(s):
    return f'"{s}"'


def _ca(s, group_by, **f):
    from api.bi.schemas import RapportCARequest
    from api.bi.use_cases import rapport_ca_uc
    return rapport_ca_uc.execute(RapportCARequest(client_schema=s, group_by=group_by, date_from=DU, date_to=AU, **f)).data


def _ca_lignes(sql, s):
    """CA et nombre de factures vus depuis F_DOCLIGNE (une facture sans ligne dans l'export n'y figure pas)."""
    return sql(f"SELECT SUM(l.dl_montanthtnet)::float, COUNT(DISTINCT l.do_piece) FROM {LIGNES.format(s=q(s))} WHERE {FACTURES_E}")[0]


def test_ca_identique_quel_que_soit_le_regroupement(sql, s):
    ca, nb = sql(f"SELECT SUM(do_totalhtnet)::float, COUNT(*) FROM {q(s)}.f_docentete WHERE {FACTURES}")[0]
    ca_l, nb_l = _ca_lignes(sql, s)
    for g in ("client", "region", "commercial", "mois", "ville", "famille"):
        lignes = _ca(s, g)
        attendu_ca, attendu_nb = (ca_l, nb_l) if g in ("ville", "famille") else (ca, nb)
        assert sum(r["ca_ht"] for r in lignes) == pytest.approx(attendu_ca, abs=0.01), g
        if g != "famille":   # par famille, une facture compte dans chacune de ses familles
            assert sum(r["nb_factures"] for r in lignes) == attendu_nb, g


def test_filtre_ville(sql, s):
    ville = next((r["ct_ville"] for r in _ca(s, "ville") if r["ct_ville"] != "NON RENSEIGNÉE"), None)
    if ville is None:
        pytest.skip("aucune ville renseignée")
    attendu = sql(f"""SELECT COALESCE(SUM(l.dl_montanthtnet), 0)::float FROM {LIGNES.format(s=q(s))}
                      JOIN {q(s)}.f_comptet c ON c.ct_num = e.do_tiers
                      WHERE {FACTURES_E} AND UPPER(TRIM(c.ct_ville)) = %(v)s""", {**P, "v": ville})[0][0]
    assert sum(r["ca_ht"] for r in _ca(s, "client", villes=[ville])) == pytest.approx(attendu, abs=0.01)


def test_filtre_famille(sql, s):
    famille = _ca(s, "famille")[0]["fa_intitule"]
    attendu = sql(f"""SELECT COALESCE(SUM(l.dl_montanthtnet), 0)::float FROM {LIGNES.format(s=q(s))}
                      LEFT JOIN {q(s)}.f_article a ON a.ar_ref = l.ar_ref
                      LEFT JOIN {q(s)}.f_famille f ON f.fa_codefamille = a.fa_codefamille
                      WHERE {FACTURES_E} AND COALESCE(NULLIF(TRIM(f.fa_intitule), ''), NULLIF(TRIM(a.fa_codefamille), ''), 'Sans famille') = %(f)s""",
                  {**P, "f": famille})[0][0]
    assert sum(r["ca_ht"] for r in _ca(s, "client", familles=[famille])) == pytest.approx(attendu, abs=0.01)
    assert sum(r["ca_ht"] for r in _ca(s, "commercial", familles=[famille])) == pytest.approx(attendu, abs=0.01)


def test_clients_actifs_et_objectif(sql, s):
    from api.bi.schemas import DashboardRequest
    from api.bi.use_cases import dashboard_uc
    k = dashboard_uc.execute(DashboardRequest(client_schema=s, date_from=DU, date_to=AU)).kpis
    total = sql(f"SELECT COUNT(*) FROM {q(s)}.f_comptet WHERE ct_type = 0")[0][0]
    actifs, ca = sql(f"SELECT COUNT(DISTINCT do_tiers), SUM(do_totalhtnet)::float FROM {q(s)}.f_docentete WHERE {FACTURES}")[0]
    assert (k.nb_clients_total, k.nb_clients_actifs) == (total, actifs)
    assert k.pct_clients_actifs == (round(actifs / total * 100, 1) if total else None)
    assert k.objectif_ca == objectif_ca(s) and k.pct_objectif_ca == round(ca / objectif_ca(s) * 100, 1)


def test_taux_de_retour(sql, s):
    from api.bi.use_cases import analytique_uc
    a = analytique_uc.execute(s, DU, AU)
    br = sql(f"SELECT COUNT(*) FROM {q(s)}.f_docentete WHERE do_domaine = 0 AND do_type = 4 AND do_date::date BETWEEN %(du)s AND %(au)s")[0][0]
    neg, nb = sql(f"SELECT COUNT(*) FILTER (WHERE do_totalhtnet < 0), COUNT(*) FROM {q(s)}.f_docentete WHERE {FACTURES}")[0]
    assert (a.nb_bon_retour, a.nb_facture_retour, a.nb_fac) == (br, neg, nb)
    assert a.taux_retour == round((br + neg) / nb * 100, 1)


def test_consommation_quantites(sql, s):
    from api.bi.schemas import RapportConsommationRequest
    from api.bi.use_cases import consommation_uc
    articles = consommation_uc.execute(RapportConsommationRequest(client_schema=s)).data[0]["par_article"]
    stock = dict(sql(f"SELECT ar_ref, SUM(as_qtesto)::float FROM {q(s)}.f_artstock GROUP BY 1", {}))
    commande = dict(sql(f"SELECT ar_ref, SUM(dl_qte)::float FROM {q(s)}.f_docligne WHERE do_domaine = 0 AND do_type IN (1, 2) GROUP BY 1", {}))
    assert articles
    for a in articles:
        assert a["Qté Actuelle"] == pytest.approx(stock.get(a["Réf. Article"]) or 0.0), a["Réf. Article"]
        assert a["Qté Commandée"] == pytest.approx(commande.get(a["Réf. Article"]) or 0.0), a["Réf. Article"]


def test_rapport_ca_par_famille_exporte_avec_total(sql, s):
    from reporting.generate import construire
    r, _ = construire("chiffre_affaire", s, {"group_by": "famille", "date_from": DU, "date_to": AU})
    ws = openpyxl.load_workbook(io.BytesIO(r.excel())).active
    entetes = [c.value for c in ws[1]]
    total = [c.value for c in ws[ws.max_row]]
    assert total[0] == "Total" and total[entetes.index("CA HT")] == pytest.approx(_ca_lignes(sql, s)[0], abs=0.01)
    assert r.options["familles"]
    assert r.pdf().startswith(b"%PDF")


RESTE_DU = ("do_domaine = 0 AND do_type IN (6, 7) "
            "AND ROUND(CAST(COALESCE(do_totalttc, 0) - COALESCE(do_montantregle, 0) AS NUMERIC), 2) > 0")


@pytest.mark.parametrize("rapport", ["balance", "balance_agee"])
def test_balances_par_client_puis_par_commercial(sql, s, rapport):
    """Par client : une ligne par client, son reste dû TTC de toutes ses factures ; + Commercial : une ligne par
    (client, commercial de la pièce) ; un commercial choisi : ses factures seulement."""
    from reporting.generate import construire
    reste = "SUM(COALESCE(do_totalttc, 0) - COALESCE(do_montantregle, 0))::float"
    par_client = dict(sql(f"SELECT do_tiers, {reste} FROM {q(s)}.f_docentete WHERE {RESTE_DU} GROUP BY 1", {}))
    paires = sql(f"SELECT do_tiers, COALESCE(co_no, 0), {reste} FROM {q(s)}.f_docentete WHERE {RESTE_DU} GROUP BY 1, 2", {})

    r, f = construire(rapport, s, {})
    df = r.sections[0][1]
    assert f["par_commercial"] is False and "Commercial" not in df.columns
    assert df["Ref Client"].is_unique and len(df) == len(par_client)
    for ref, totale in zip(df["Ref Client"], df["Totale"]):
        assert totale == pytest.approx(par_client[ref], abs=0.01), ref

    r, _ = construire(rapport, s, {"par_commercial": True})
    df = r.sections[0][1]
    assert "Commercial" in df.columns and len(df) == len(paires)
    assert r.totaux["Totale"] == pytest.approx(sum(par_client.values()), abs=0.05)

    code, = max({c for _, c, _ in paires}, key=lambda c: sum(1 for _, x, _ in paires if x == c)),
    r, _ = construire(rapport, s, {"par_commercial": True}, [code])
    df = r.sections[0][1]
    attendu = {t: v for t, c, v in paires if c == code}
    assert len(df) == len(attendu) and r.totaux["Totale"] == pytest.approx(sum(attendu.values()), abs=0.05)
    assert r.pdf("", s).startswith(b"%PDF")
