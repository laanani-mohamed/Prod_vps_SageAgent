"""clients_etat.py — État de chaque client du registre (auth.json) pour la Synthèse : dernière ingestion réussie
(etl_events.pipeline_events, PipelineCompleted) et présence de données (<schéma>.f_docentete non vide)."""
from datetime import datetime
from typing import Dict, List, Optional

import psycopg2
from psycopg2 import sql

from config.db_config import DB_CONFIG
from services.onboarding import read_clients_registry

JOURS_SANS_DEPOT = 7   # au-delà, un client est signalé « sans dépôt »


def etat_clients() -> List[Dict]:
    """Une ligne par client : client, schema, derniere_ingestion (datetime UTC ou None), donnees (bool)."""
    registre = read_clients_registry()
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT lower(client), MAX(created_at) FROM etl_events.pipeline_events "
                        "WHERE event_type = 'PipelineCompleted' GROUP BY 1")
            dernieres = dict(cur.fetchall())
            lignes = []
            for e in registre:
                schema = e.get("shema", "")
                try:
                    cur.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM {}.f_docentete)").format(sql.Identifier(schema)))
                    donnees = cur.fetchone()[0]
                except psycopg2.Error:
                    conn.rollback()   # schéma absent : pas de données
                    donnees = False
                lignes.append({"client": e["key"].upper(), "schema": schema, "donnees": donnees,
                               "derniere_ingestion": dernieres.get(e["key"].lower()) or dernieres.get(schema)})
    finally:
        conn.close()
    return lignes


def fraicheur(derniere: Optional[datetime], donnees: bool, maintenant: datetime) -> tuple:
    """(libellé, ton) de la fraîcheur des données d'un client."""
    if not donnees:
        return "En attente du 1er dépôt", "attention"
    if derniere is None:
        return "Jamais ingéré", "attention"
    jours = (maintenant.date() - derniere.date()).days
    if jours == 0:
        return "À jour · aujourd'hui", "ok"
    if jours == 1:
        return "À jour · hier", "ok"
    return (f"{jours} jours sans dépôt", "attention") if jours > JOURS_SANS_DEPOT else (f"{jours} jours", "neutre")
