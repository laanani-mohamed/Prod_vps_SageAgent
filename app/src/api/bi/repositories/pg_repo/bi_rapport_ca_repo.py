"""
api/bi/repositories/pg_repo/bi_rapport_ca_repo.py

Repository PostgreSQL pour le rapport CA.
fetch : F_DOCENTETE avec jointures tiers et collaborateur (groupement par mois/client/commercial/région).
fetch_lignes : F_DOCLIGNE (dl_montanthtnet) avec ville du client et famille de l'article, pour le groupement
et les filtres par ville / famille ; date, client et commercial pris sur l'entête, comme fetch.
"""
from typing import Tuple, List, Dict, Any

from api.bi.repositories.base_bi_repo import BaseBIRepository
from api.bi.repositories.pg_repo._executor import execute_query
from api.bi.repositories.pg_repo.sql_helpers import validate_schema, add_date_range, add_in, montant_ht


# Ville du client et famille de l'article, normalisées comme la région (vide → libellé explicite)
VILLE = "COALESCE(NULLIF(UPPER(TRIM(ct.ct_ville)), ''), 'NON RENSEIGNÉE')"
FAMILLE = "COALESCE(NULLIF(TRIM(fa.fa_intitule), ''), NULLIF(TRIM(a.fa_codefamille), ''), 'Sans famille')"
_COMMERCIAL = """CASE
        WHEN COALESCE(e.co_no, 0) = 0 THEN 'Non identifié'
        ELSE COALESCE(
            NULLIF(CONCAT_WS(' ', NULLIF(TRIM(col.co_nom), ''), NULLIF(TRIM(col.co_prenom), '')), ''),
            'Commercial ' || e.co_no
        )
    END"""


class PgBIRapportCARepository(BaseBIRepository):
    """
    Repository pour le rapport CA (POST /api/bi/rapport/ca).
    Retourne les données enrichies avec intitulé tiers et nom commercial.
    """

    def fetch(self, req) -> List[Dict[str, Any]]:
        schema = validate_schema(req.client_schema)
        data, _ = execute_query(self._build_query, req, schema)
        return data

    def _build_query(self, req, schema: str) -> Tuple[str, List[Any], List[str]]:
        params: list = []

        col_aliases = [
            "do_domaine", "do_type", "do_date",
            "do_totalht", "do_piece",
            "do_tiers", "ct_intitule",
            "ct_coderegion",
            "co_no", "co_fullname",
        ]

        sql = f"""
SELECT
    e.do_domaine,
    e.do_type,
    CAST(e.do_date AS TEXT) AS do_date,
    {montant_ht()} AS do_totalht,
    e.do_piece,
    e.do_tiers,
    ct.ct_intitule,
    COALESCE(NULLIF(UPPER(TRIM(ct.ct_coderegion)), ''), 'NON RENSEIGNÉE') AS ct_coderegion,
    e.co_no,
    {_COMMERCIAL} AS co_fullname
FROM {schema}.f_docentete e
LEFT JOIN {schema}.f_comptet ct ON ct.ct_num = e.do_tiers
LEFT JOIN {schema}.f_collaborateur col ON col.co_no = e.co_no
WHERE e.do_domaine = 0 AND e.do_type IN (6, 7)""".strip()

        sql = add_date_range(sql, "e.do_date", req.date_from, req.date_to, params)
        sql = add_in(sql, "COALESCE(e.co_no, 0)", getattr(req, "co_no", []), params)

        return sql, params, col_aliases

    def fetch_lignes(self, req) -> List[Dict[str, Any]]:
        """Lignes des factures de vente (6, 7), montant dl_montanthtnet, filtrées par villes / familles."""
        schema = validate_schema(req.client_schema)
        data, _ = execute_query(self._build_lignes_query, req, schema)
        return data

    def fetch_options(self, req) -> Dict[str, List[str]]:
        """Valeurs possibles des filtres : villes des comptes clients et familles d'articles."""
        schema = validate_schema(req.client_schema)
        villes, _ = execute_query(lambda _r, s: (
            f"SELECT DISTINCT {VILLE} FROM {s}.f_comptet ct WHERE ct.ct_type = 0 ORDER BY 1", [], ["v"]), req, schema)
        familles, _ = execute_query(lambda _r, s: (
            f"SELECT DISTINCT COALESCE(NULLIF(TRIM(fa.fa_intitule), ''), fa.fa_codefamille) FROM {s}.f_famille fa ORDER BY 1",
            [], ["v"]), req, schema)
        return {"villes": [r["v"] for r in villes], "familles": [r["v"] for r in familles if r["v"]]}

    def _build_lignes_query(self, req, schema: str) -> Tuple[str, List[Any], List[str]]:
        params: list = []
        col_aliases = [
            "do_domaine", "do_type", "do_date", "do_totalht", "do_piece",
            "do_tiers", "ct_intitule", "ct_coderegion", "ct_ville", "fa_intitule",
            "co_no", "co_fullname",
        ]
        sql = f"""
SELECT
    e.do_domaine,
    e.do_type,
    CAST(e.do_date AS TEXT) AS do_date,
    COALESCE(l.dl_montanthtnet, 0) AS do_totalht,
    e.do_piece,
    e.do_tiers,
    ct.ct_intitule,
    COALESCE(NULLIF(UPPER(TRIM(ct.ct_coderegion)), ''), 'NON RENSEIGNÉE') AS ct_coderegion,
    {VILLE} AS ct_ville,
    {FAMILLE} AS fa_intitule,
    e.co_no,
    {_COMMERCIAL} AS co_fullname
FROM {schema}.f_docligne l
JOIN {schema}.f_docentete e ON e.do_domaine = l.do_domaine AND e.do_type = l.do_type AND e.do_piece = l.do_piece
LEFT JOIN {schema}.f_comptet ct ON ct.ct_num = e.do_tiers
LEFT JOIN {schema}.f_article a ON a.ar_ref = l.ar_ref
LEFT JOIN {schema}.f_famille fa ON fa.fa_codefamille = a.fa_codefamille
LEFT JOIN {schema}.f_collaborateur col ON col.co_no = e.co_no
WHERE e.do_domaine = 0 AND e.do_type IN (6, 7)""".strip()

        sql = add_date_range(sql, "e.do_date", req.date_from, req.date_to, params)
        sql = add_in(sql, "COALESCE(e.co_no, 0)", getattr(req, "co_no", []), params)
        sql = add_in(sql, VILLE, req.villes, params)
        sql = add_in(sql, FAMILLE, req.familles, params)
        return sql, params, col_aliases
