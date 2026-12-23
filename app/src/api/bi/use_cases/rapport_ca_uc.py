"""
api/bi/use_cases/rapport_ca_uc.py

Use Case : POST /api/bi/rapport/ca
Orchestre : factory_repo (db_latest ou archive) → business_logic rapport → réponse Pydantic.
"""
from __future__ import annotations
import logging

import polars as pl

from api.bi.schemas import RapportCARequest, RapportResponse
from api.bi.repositories.factory_repo import get_bi_repo
from api.bi.repositories.archive_repo.base_bi_archive import safe_float_col
from api.bi.business_logic.rapport_calculations import group_ca

logger = logging.getLogger("api.bi.use_cases.rapport_ca")


def options(client_schema: str) -> dict:
    """Villes et familles proposées par les filtres des rapports CA (PostgreSQL)."""
    return get_bi_repo("rapport_ca", "db_latest").fetch_options(RapportCARequest(client_schema=client_schema))


def execute(req: RapportCARequest) -> RapportResponse:
    repo = get_bi_repo("rapport_ca", req.source_type)

    # Ville et famille : CA des lignes de factures (dl_montanthtnet), seul niveau où la famille existe
    lignes = req.group_by in ("ville", "famille") or bool(req.villes or req.familles)
    try:
        rows = repo.fetch_lignes(req) if lignes else repo.fetch(req)
    except FileNotFoundError as exc:
        raise exc
    except Exception as exc:
        logger.error("[BI/rapport_ca] Erreur repository (%s): %s", req.source_type, exc)
        raise

    if not rows:
        return RapportResponse(
            endpoint="/api/bi/rapport/ca",
            client_schema=req.client_schema,
            source=req.source_type,
            total_rows=0,
            data=[],
        )

    # ── Convertir en DataFrame Polars (attendu par business_logic) ───────────
    df = pl.from_dicts(rows, infer_schema_length=500)

    # Ajouter la colonne do_totalht_f (float) attendue par les fonctions de groupement
    df = df.with_columns(
        safe_float_col(df, "do_totalht").alias("do_totalht_f")
    )

    data = group_ca(df, req.group_by)

    return RapportResponse(
        endpoint="/api/bi/rapport/ca",
        client_schema=req.client_schema,
        source=req.source_type,
        total_rows=len(data),
        data=data,
    )
