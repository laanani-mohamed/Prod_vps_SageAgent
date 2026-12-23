"""
objectifs_config.py
Objectif annuel de chiffre d'affaires HT de chaque client (tableau de bord : jauge « % de l'objectif »,
« Requis par jour », progression du CA, objectifs de l'agent).

Clé    = schéma PostgreSQL du client (champ "shema" de data_Client/reference/auth.json, ex : "muliparts").
Valeur = objectif annuel en MAD HT. Un client absent prend OBJECTIF_CA_DEFAUT.
Prise en compte au redémarrage de l'API (service SageAgent_api).
"""

OBJECTIF_CA_DEFAUT = 10_000_000.0   # MAD HT

OBJECTIFS_CA = {
    "cross":     10_000_000.0,
    "client_01": 10_000_000.0,
    "health":    10_000_000.0,
    "mms":       10_000_000.0,
    "muliparts": 10_000_000.0,
    "muliteq":   10_000_000.0,
    "rousseau":  10_000_000.0,
}


def objectif_ca(schema: str) -> float:
    """Objectif annuel de CA HT du client `schema` (MAD)."""
    return OBJECTIFS_CA.get((schema or "").lower(), OBJECTIF_CA_DEFAUT)
