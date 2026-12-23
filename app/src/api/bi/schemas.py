"""
api/bi/schemas.py — Modèles Pydantic pour le module BI (Dashboard, Rapports).
"""
from __future__ import annotations
from typing import Any, List, Optional
from pydantic import BaseModel, Field, field_validator
import re


# ---------------------------------------------------------------------------
# Requête commune
# ---------------------------------------------------------------------------

CO_NO_DESC = ("Filtre commercial (F_DOCENTETE.co_no) — 0 = Non identifié ; vide = tous. "
              "Pour un collaborateur, imposé par le jeton (la valeur envoyée est ignorée).")


class BaseBIRequest(BaseModel):
    client_schema: str = Field(..., description="Schéma PostgreSQL du client")
    source_type: str = Field("db_latest", description="'db_latest' ou 'archive'")
    snapshot_datetime: Optional[str] = Field(
        None,
        description="Pour source_type='archive' : datetime ISO du snapshot (ex: '2026-01-15T08:00:00')"
    )

    @field_validator("client_schema")
    @classmethod
    def validate_client_schema(cls, v):
        if not re.match(r"^[a-zA-Z0-9_]+$", str(v)):
            raise ValueError("Nom de schéma invalide (risque d'injection SQL).")
        return str(v)


# ---------------------------------------------------------------------------
# Dashboard KPI
# ---------------------------------------------------------------------------

class DashboardRequest(BaseBIRequest):
    date_from: Optional[str] = Field(None, description="Date début YYYY-MM-DD")
    date_to: Optional[str] = Field(None, description="Date fin YYYY-MM-DD")
    co_no: List[int] = Field(default_factory=list, description=CO_NO_DESC)


class LastUpdateResponse(BaseModel):
    client_schema: str
    last_update: Optional[str] = Field(
        None, description="Horodatage ISO de la dernière ingestion réussie (PipelineCompleted), ou None si aucune"
    )


class KPIData(BaseModel):
    chiffre_affaires: float = 0.0
    ca_n_minus_1: float = 0.0
    ca_evolution_pct: Optional[float] = None   # None si CA N-1 ≤ 0 (évolution non calculable)
    # None quand la vue est limitée à un commercial (co_no) : achats et stock n'ont pas de commercial
    total_achats: Optional[float] = 0.0
    valeur_stock: Optional[float] = 0.0
    encours_clients: float = 0.0
    dettes_fournisseurs: Optional[float] = 0.0
    nb_clients_actifs: int = 0
    nb_clients_total: Optional[int] = None    # comptes clients (F_COMPTET, ct_type 0) ; None pour un commercial
    ca_evolution_monthly: List[dict] = Field(default_factory=list)
    # % de l'objectif / des limites de objectifs_uc (None si le montant n'est pas renvoyé)
    objectif_ca: Optional[float] = None       # objectif annuel du client (config/objectifs_config.py)
    pct_objectif_ca: Optional[float] = None
    pct_clients_actifs: Optional[float] = None
    pct_limite_encours: Optional[float] = None
    pct_limite_dettes: Optional[float] = None


class DashboardResponse(BaseModel):
    client_schema: str
    source: str
    date_from: Optional[str]
    date_to: Optional[str]
    kpis: KPIData
    message: Optional[str] = None


# ---------------------------------------------------------------------------
# Objectifs stratégiques (statique + calculé)
# ---------------------------------------------------------------------------

class ObjectifItem(BaseModel):
    axe: str
    objectif: str
    realise: str
    pct_atteinte: Optional[float] = None
    seuil_alerte: str
    statut: str  # "ok" | "warning" | "danger"


class ObjectifsResponse(BaseModel):
    client_schema: str
    objectifs: List[ObjectifItem]


# ---------------------------------------------------------------------------
# Rapports BI
# ---------------------------------------------------------------------------

class RapportCARequest(BaseBIRequest):
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    group_by: str = Field(
        "mois", description="'mois' | 'client' | 'commercial' | 'region' | 'ville' | 'famille' "
                            "(ville et famille : CA des lignes, F_DOCLIGNE.dl_montanthtnet)")
    villes: List[str] = Field(default_factory=list, description="Villes du client (majuscules, comme renvoyées) ; vide = toutes")
    familles: List[str] = Field(default_factory=list, description="Intitulés de famille d'article ; vide = toutes")
    limit: int = Field(100000000, ge=1)
    co_no: List[int] = Field(default_factory=list, description=CO_NO_DESC)


class BalanceClientRequest(BaseBIRequest):
    # Pas de date spécifique car le filtre de date est géré automatiquement (jusqu'à la date du jour)
    co_no: List[int] = Field(
        default_factory=list,
        description="Filtre commercial (F_DOCENTETE.co_no) — 0 = Non identifié ; vide = tous",
    )


class RapportVisiteClientRequest(BaseBIRequest):
    do_tiers: str = Field(..., description="Code client (do_tiers / ct_num)")
    date_from: Optional[str] = Field(None, description="Date début (YYYY-MM-DD) — défaut : J-180")
    date_to:   Optional[str] = Field(None, description="Date fin (YYYY-MM-DD) — défaut : aujourd'hui")
    co_no: List[int] = Field(default_factory=list, description=CO_NO_DESC)


class StatsTiersRequest(BaseBIRequest):
    """Statistiques d'un client (ct_type=0) ou d'un fournisseur (ct_type=1) sur une période."""
    ct_num: str = Field(..., description="Code du tiers (do_tiers / ct_num)")
    ct_type: int = Field(..., description="0 = client, 1 = fournisseur")
    date_from: str = Field(..., description="Date début YYYY-MM-DD")
    date_to: str = Field(..., description="Date fin YYYY-MM-DD")
    co_no: List[int] = Field(default_factory=list, description=CO_NO_DESC)

    @field_validator("ct_type")
    @classmethod
    def validate_ct_type(cls, v):
        if v not in (0, 1):
            raise ValueError("ct_type doit valoir 0 (client) ou 1 (fournisseur)")
        return v


class ValeurStockRequest(BaseBIRequest):
    """Rapport Valeur du Stock (Σ AS_MontSto de f_artstock)."""
    pass


class RapportConsommationRequest(BaseBIRequest):
    """Consommation des articles par famille/produit — fenêtre 6 mois glissants."""
    date_from: Optional[str] = Field(None, description="Calculé automatiquement (J-180) si absent")
    date_to:   Optional[str] = Field(None, description="Calculé automatiquement (aujourd'hui) si absent")


class RapportRequest(BaseBIRequest):
    """Rapport de l'onglet Rapports, mis en forme comme dans le dashboard (POST /api/bi/rapports/{nom})."""
    filtres: dict[str, Any] = Field(
        default_factory=dict,
        description="Filtres du rapport, mêmes clés que config/rapports_config.py — "
                    "ex : {\"group_by\": \"client\", \"date_from\": \"2026-01-01\", \"date_to\": \"2026-11-16\"}",
    )
    co_no: List[int] = Field(default_factory=list, description=CO_NO_DESC)


class VueRequest(RapportRequest):
    """Données d'une page du front (POST /api/bi/vues/{nom}) : filtres propres à la vue, `page` pour la pagination."""


class LigneBonCommande(BaseModel):
    ar_ref: str = Field(..., min_length=1, description="Référence article (prix, désignation et famille relus dans Sage)")
    qte: float = Field(..., gt=0, le=1_000_000, description="Quantité commandée")
    remise_pct: float = Field(0, ge=0, le=100, description="Remise de la ligne, en %")


class BonCommandeRequest(BaseBIRequest):
    """Bon de commande client à imprimer (POST /api/bi/bon-commande) : rien n'est écrit en base."""
    ct_num: str = Field(..., min_length=1, description="Code du client (F_COMPTET, type 0)")
    lignes: List[LigneBonCommande] = Field(..., min_length=1, max_length=500)
    remise_globale: float = Field(0, ge=0, le=100, description="Remise sur le total HT, en %")


class TopClientsRequest(BaseBIRequest):
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: int = Field(100000000, ge=1)
    co_no: List[int] = Field(default_factory=list, description=CO_NO_DESC)


class TopArticlesRequest(BaseBIRequest):
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    limit: int = Field(100000000, ge=1)
    fa_codefamille: List[str] = Field(default_factory=list)
    co_no: List[int] = Field(default_factory=list, description=CO_NO_DESC)


class RapportResponse(BaseModel):
    endpoint: str
    client_schema: str
    source: str
    total_rows: int
    data: List[dict]
    message: Optional[str] = None


# ---------------------------------------------------------------------------
# KPIs Analytiques (DSO, Taux Litige, Taux Retour, Taux Conversion)
# ---------------------------------------------------------------------------

class KpiAnalytiqueResponse(BaseModel):
    client_schema: str
    periode_from: str
    periode_to: str
    # Marge
    marge_brute: float = 0.0
    taux_marge: float = 0.0          # %
    # DSO
    dso_jours: float = 0.0           # Nombre de jours moyen de paiement
    ca_ttc_ytd: float = 0.0          # CA TTC base du DSO
    encours_ttc: float = 0.0         # Encours TTC base du DSO
    nb_jours_periode: int = 0
    # Taux de litige
    nb_factures_total: int = 0
    nb_factures_impayees: int = 0
    taux_impayes: float = 0.0         # %
    # Taux de retour
    nb_bon_livraison: int = 0
    nb_bon_retour: int = 0
    nb_facture_retour: int = 0       # factures de vente à HT négatif (retours et avoirs : pas de DO_Provenance)
    taux_retour: float = 0.0         # % = (bons de retour + factures de retour) ÷ nb_fac
    # Nombre de factures YTD (do_type=6)
    nb_fac: int = 0
    # Taux de conversion Devis → BC
    nb_devis: int = 0
    nb_bc_issus_devis: int = 0
    taux_conversion: float = 0.0     # %
    # Top 10 clients / fournisseurs
    top_clients: List[dict] = Field(default_factory=list)
    top_fournisseurs: List[dict] = Field(default_factory=list)
    # Top Familles (CA HT, toutes familles avec CA > 0)
    top_familles: List[dict] = Field(default_factory=list)
    # Top Articles par famille {fa_codefamille: [list of articles]}
    top_articles_par_famille: dict = Field(default_factory=dict)
