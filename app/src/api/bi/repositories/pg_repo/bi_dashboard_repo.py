"""
api/bi/repositories/pg_repo/bi_dashboard_repo.py

Repository PostgreSQL pour le Dashboard BI.
Retourne les données brutes de F_DOCENTETE, F_ARTSTOCK, F_ARTICLE
nécessaires au calcul des KPIs du tableau de bord.
"""
from typing import Tuple, List, Dict, Any

from api.bi.repositories.base_bi_repo import BaseBIRepository
from api.bi.repositories.pg_repo._executor import execute_query
from api.bi.repositories.pg_repo.sql_helpers import validate_schema, add_date_range, add_in, montant_ht


class PgBIDashboardRepository(BaseBIRepository):
    """
    Récupère F_DOCENTETE en temps réel depuis PostgreSQL pour le dashboard.
    Les colonnes retournées correspondent exactement à ce qu'attend
    business_logic/kpi_calculations.py.
    """

    def fetch(self, req) -> List[Dict[str, Any]]:
        schema = validate_schema(req.client_schema)
        data, _ = execute_query(self._build_docentete_query, req, schema)
        return data

    def fetch_stock(self, req) -> List[Dict[str, Any]]:
        """Récupère F_ARTSTOCK × F_ARTICLE pour la valorisation du stock."""
        schema = validate_schema(req.client_schema)
        data, _ = execute_query(self._build_stock_query, req, schema)
        return data

    def fetch_nb_clients(self, req) -> int:
        """Nombre de comptes clients (F_COMPTET, ct_type 0), mis en sommeil compris."""
        schema = validate_schema(req.client_schema)
        data, _ = execute_query(lambda _req, s: (f"SELECT COUNT(*) FROM {s}.f_comptet WHERE ct_type = 0", [], ["nb"]), req, schema)
        return int(data[0]["nb"]) if data else 0

    def _build_docentete_query(self, req, schema: str) -> Tuple[str, List[Any], List[str]]:
        params: list = []

        col_aliases = [
            "do_domaine", "do_type", "do_date",
            "do_totalht", "do_totalttc", "do_montantregle",
            "do_tiers", "do_piece",
        ]

        sql = f"""
SELECT
    e.do_domaine,
    e.do_type,
    CAST(e.do_date AS TEXT) AS do_date,
    {montant_ht()} AS do_totalht,
    e.do_totalttc,
    e.do_montantregle,
    e.do_tiers,
    e.do_piece
FROM {schema}.f_docentete e
WHERE 1=1""".strip()
        sql = add_in(sql, "COALESCE(e.co_no, 0)", getattr(req, "co_no", []), params)

        return sql, params, col_aliases

    def _build_stock_query(self, req, schema: str) -> Tuple[str, List[Any], List[str]]:
        params: list = []

        # Valeur du stock = montant du stock Sage (AS_MontSto) par article × dépôt
        col_aliases = ["ar_ref", "as_qtesto", "as_montsto"]

        sql = f"""
SELECT
    s.ar_ref,
    s.as_qtesto,
    s.as_montsto
FROM {schema}.f_artstock s
WHERE 1=1""".strip()

        return sql, params, col_aliases
