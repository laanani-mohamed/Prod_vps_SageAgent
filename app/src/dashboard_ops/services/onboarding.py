"""
onboarding.py — Lecture/écriture du registre clients (auth.json) et provisioning SFTP.
Logique métier pure (pas de Streamlit) : la page appelante gère l'affichage.
"""

import csv
import json
import os
import re
import subprocess
import sys
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

import psycopg2
from passlib.context import CryptContext
from psycopg2 import sql

_SERVICES_DIR = os.path.dirname(os.path.abspath(__file__))            # .../src/dashboard_ops/services
_DASHBOARD_DIR = os.path.dirname(_SERVICES_DIR)                       # .../src/dashboard_ops
_SRC_DIR = os.path.dirname(_DASHBOARD_DIR)                            # .../src
_APP_ROOT = os.path.dirname(_SRC_DIR)                                 # .../app
_REPO_ROOT = os.path.dirname(_APP_ROOT)                               # racine du dépôt

if _APP_ROOT not in sys.path:
    sys.path.insert(0, _APP_ROOT)

from utils.auth.create_user import create_api_user  # noqa: E402  (import après ajustement de sys.path)
from config.db_config import DB_CONFIG  # noqa: E402

AUTH_JSON_PATH = os.path.join(_REPO_ROOT, "data_Client", "reference", "auth.json")
SFTP_ONBOARD_SCRIPT = os.path.join(_APP_ROOT, "utils", "client_sftp", "sftp_onboard.sh")
SFTP_UPLOAD_ROOT = "/var/sftp/upload"
CREATE_SCHEMA_SQL = os.path.join(_APP_ROOT, "utils", "migrations", "create_client_schema.sql")
SCHEMA_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")   # nom PostgreSQL sans guillemets, en minuscules
ESPACES_TS = os.path.join(_SRC_DIR, "front", "lib", "espaces.ts")   # sous-domaines des clients (source : le front)
COMPTES_CSV = os.path.expanduser("~/comptes_itbord.csv")   # liste remise des comptes collaborateurs (hors git, droits 600)


def read_clients_registry() -> List[Dict]:
    """Lit auth.json et retourne une liste de dicts (une entrée par client, clé incluse)."""
    if not os.path.isfile(AUTH_JSON_PATH):
        return []
    with open(AUTH_JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [{"key": key, **infos} for key, infos in data.items()]


def is_sftp_provisioned(name: str) -> bool:
    """Teste l'existence du dossier SFTP du client, en essayant plusieurs casses
    (des incohérences MAJ/min existent déjà sur ce serveur — voir docs)."""
    for candidate in {name, name.upper(), name.lower()}:
        if os.path.isdir(os.path.join(SFTP_UPLOAD_ROOT, candidate)):
            return True
    return False


def next_available_port(registry: List[Dict], base: int = 8506) -> int:
    """Propose le prochain port libre après le plus grand port déjà attribué dans le registre."""
    used = [int(entry["port"]) for entry in registry if str(entry.get("port", "")).isdigit()]
    return max(used) + 1 if used else base


def provision_sftp(client_name: str, password: str) -> Tuple[bool, str]:
    """
    Exécute sftp_onboard.sh via sudo (règle sudoers restreinte à ce script, voir
    service/sudoers-sftp-onboard). Retourne (succès, sortie combinée stdout+stderr).
    """
    result = subprocess.run(
        ["sudo", f"SFTP_PASSWORD={password}", SFTP_ONBOARD_SCRIPT, client_name],
        capture_output=True,
        text=True,
        timeout=60,
    )
    output = (result.stdout or "") + (result.stderr or "")
    return result.returncode == 0, output


def create_db_user(username: str, password: str, allowed_schemas: List[str], roles: List[str],
                   co_no: Optional[int] = None) -> Tuple[bool, str]:
    """Enveloppe create_api_user() : retourne (succès, message) au lieu de laisser
    remonter l'exception, pour un affichage Streamlit direct."""
    try:
        create_api_user(username, password, allowed_schemas, roles, co_no)
        return True, f"Utilisateur '{username}' créé dans auth.users."
    except psycopg2.errors.UniqueViolation:
        return False, f"L'utilisateur '{username}' existe déjà dans auth.users."
    except Exception as e:
        return False, f"Erreur lors de l'insertion dans auth.users : {e}"


def sous_domaines() -> Dict[str, str]:
    """Schéma → sous-domaine, lus dans ESPACES de front/lib/espaces.ts (ex. {"client_01": "client01"})."""
    with open(ESPACES_TS, "r", encoding="utf-8") as f:
        return {schema: sd for sd, schema in re.findall(r"(\w+): \{[^}]*?schema: '(\w+)'", f.read())}


def lister_comptes() -> List[Dict]:
    """Comptes de connexion (auth.users), avec l'adresse de leur espace et, pour un collaborateur, son nom
    Sage (<schéma>.f_collaborateur). Les mots de passe ne sont stockés que hachés : ils ne sont pas lisibles."""
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT username, roles, allowed_schemas, co_no, is_active FROM auth.users "
                        "ORDER BY allowed_schemas[1], roles[1] DESC, username")
            comptes = cur.fetchall()
            noms = {}
            for schema in {s[0] for _, _, s, co, _ in comptes if co and s}:
                try:
                    cur.execute(sql.SQL("SELECT co_no, CONCAT(co_prenom, ' ', co_nom) FROM {}.f_collaborateur")
                                .format(sql.Identifier(schema)))
                    noms.update({(schema, c): " ".join(n.split()) for c, n in cur.fetchall()})
                except psycopg2.Error:
                    conn.rollback()   # schéma sans table f_collaborateur : nom laissé vide
    finally:
        conn.close()
    sd = sous_domaines()
    return [{
        "Client": (s[0] if s else "").upper(),
        "Adresse": f"https://{sd[s[0]]}.itbord.ma" if s and s[0] in sd else "https://itbord.ma",   # sans espace : connexion générique
        "Identifiant": u,
        "Profil": ", ".join(r or []),
        "N° Sage": str(co) if co else "",
        "Collaborateur Sage": noms.get((s[0], co), "") if co and s else "",
        "Schémas": ", ".join(s or []),
        "Actif": "✅" if actif else "❌",
    } for u, r, s, co, actif in comptes]


CSV_COLONNES = ["client", "adresse", "profil", "co_no", "collaborateur", "identifiant", "mot_de_passe"]


def _lire_csv() -> Dict[str, Dict]:
    """Lignes de COMPTES_CSV indexées par identifiant (vide si le fichier n'existe pas)."""
    if not os.path.isfile(COMPTES_CSV):
        return {}
    with open(COMPTES_CSV, encoding="utf-8-sig") as f:
        return {l["identifiant"]: l for l in csv.DictReader(f, delimiter=";")}


def enregistrer_compte_csv(identifiant: str, mot_de_passe: str) -> None:
    """Ajoute ou met à jour la ligne de `identifiant` dans COMPTES_CSV avec son mot de passe en clair et ses infos
    (client, adresse, profil, n° Sage, nom Sage) relues depuis auth.users. Fichier hors git, droits 600.
    Appelé après chaque création de client ou de profil, et par la mise à jour d'un mot de passe."""
    compte = next((c for c in lister_comptes() if c["Identifiant"] == identifiant), None)
    if compte is None:
        return
    rows = _lire_csv()
    rows[identifiant] = {
        "client": compte["Client"], "adresse": compte["Adresse"], "profil": compte["Profil"],
        "co_no": compte["N° Sage"], "collaborateur": compte["Collaborateur Sage"],
        "identifiant": identifiant, "mot_de_passe": mot_de_passe,
    }
    os.umask(0o077)
    with open(COMPTES_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLONNES, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows.values(), key=lambda r: (r["client"], r["profil"] != "directeur", r["identifiant"])))
    os.chmod(COMPTES_CSV, 0o600)


@lru_cache(maxsize=512)
def _valide(mot_de_passe: str, empreinte: str) -> bool:
    return CryptContext(schemes=["bcrypt"]).verify(mot_de_passe, empreinte)


def mots_de_passe_connus() -> Dict[str, str]:
    """Identifiant → mot de passe en clair, quand il est connu ET encore valide : fichier COMPTES_CSV (source
    principale, tenue à jour à chaque création ou changement) et registre auth.json (mots de passe historiques des
    directeurs), vérifiés contre l'empreinte bcrypt de auth.users. Un mot de passe changé depuis n'est pas renvoyé."""
    candidats = {v.get("login"): v.get("pswd") for v in (json.load(open(AUTH_JSON_PATH, encoding="utf-8")) if os.path.isfile(AUTH_JSON_PATH) else {}).values()}
    candidats.update({u: l["mot_de_passe"] for u, l in _lire_csv().items()})
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT username, hashed_password FROM auth.users")
            empreintes = dict(cur.fetchall())
    finally:
        conn.close()
    return {u: m for u, m in candidats.items() if u in empreintes and m and _valide(m, empreintes[u])}


def mot_de_passe_invalide(password: str) -> Optional[str]:
    """Motif de refus du mot de passe d'un profil API (même règle que UserCreate dans l'API), sinon None."""
    if len(password) < 8 or not re.search(r"[A-Z]", password) or not re.search(r"[0-9]", password):
        return "Le mot de passe doit faire au moins 8 caractères, dont une majuscule et un chiffre."
    return None


def login_invalide(login: str) -> Optional[str]:
    """Motif de refus d'un login (même longueur que UserCreate dans l'API, sans espace, pas de doublon à la casse
    près : la connexion distingue les majuscules, deux comptes « health » et « HEALTH » prêteraient à confusion)."""
    if not 3 <= len(login) <= 50:
        return "Le login doit faire entre 3 et 50 caractères."
    if re.search(r"\s", login):
        return "Le login ne doit pas contenir d'espace."
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT username FROM auth.users WHERE lower(username) = lower(%s)", (login,))
            existant = cur.fetchone()
    finally:
        conn.close()
    return f"Le login existe déjà : « {existant[0]} »." if existant else None


def collaborateurs_sage(schema: str) -> List[Dict]:
    """Commerciaux de <schema>.f_collaborateur (co_no, nom Sage) et, s'il y en a un, le login qui leur est déjà
    rattaché dans auth.users. Liste vide si le client n'a pas encore déposé ses fichiers."""
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("SELECT co_no, CONCAT(co_prenom, ' ', co_nom) FROM {}.f_collaborateur "
                                "WHERE co_no > 0 ORDER BY co_no").format(sql.Identifier(schema)))
            collaborateurs = cur.fetchall()
            cur.execute("SELECT co_no, username FROM auth.users WHERE co_no IS NOT NULL AND %s = ANY(allowed_schemas)",
                        (schema,))
            logins = dict(cur.fetchall())
    finally:
        conn.close()
    return [{"co_no": co, "nom": " ".join(nom.split()), "login": logins.get(co)} for co, nom in collaborateurs]


def changer_mot_de_passe(username: str, password: str) -> None:
    """Nouveau mot de passe (haché bcrypt, comme create_api_user) pour `username`, reporté dans COMPTES_CSV et,
    pour le directeur principal d'un client, dans auth.json (sinon son « pswd » y redevient faux)."""
    empreinte = CryptContext(schemes=["bcrypt"], deprecated="auto").hash(password)
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("UPDATE auth.users SET hashed_password = %s WHERE username = %s", (empreinte, username))
    finally:
        conn.close()
    enregistrer_compte_csv(username, password)
    with open(AUTH_JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    entrees = [e for e in data.values() if e.get("login") == username]
    if entrees:
        for e in entrees:
            e["pswd"] = password
        with open(AUTH_JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
            f.write("\n")


def changer_etat(username: str, actif: bool) -> None:
    """Active ou désactive `username`. Désactivé : connexion refusée, et la session ouverte n'est plus renouvelée
    (/api/auth/refresh vérifie is_active), donc coupée au plus tard à l'expiration du jeton d'accès (30 min)."""
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("UPDATE auth.users SET is_active = %s WHERE username = %s", (actif, username))
    finally:
        conn.close()


def create_client_schema(schema: str) -> Tuple[bool, str]:
    """Crée le schéma `schema` et ses 11 tables (utils/migrations/create_client_schema.sql) en une
    seule transaction : en cas d'erreur, rien n'est créé. Retourne (succès, message ou cause de l'erreur)."""
    schema = schema.strip().lower()
    if not SCHEMA_NAME_RE.match(schema):
        return False, ("Nom de schéma invalide : lettres minuscules, chiffres et _ uniquement, "
                       "commençant par une lettre (63 caractères max).")
    with open(CREATE_SCHEMA_SQL, "r", encoding="utf-8") as f:
        ddl = f.read()

    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn, conn.cursor() as cur:   # commit si tout passe, rollback sinon
            cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            cur.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(schema)))
            cur.execute(ddl)
    except psycopg2.Error as e:
        return False, f"Schéma '{schema}' non créé : {(e.pgerror or str(e)).strip()}"
    finally:
        conn.close()
    return True, f"Schéma '{schema}' créé avec ses 11 tables."


def append_client_to_registry(key: str, login: str, schema: str, role: str, port: int, password: str) -> None:
    """Ajoute (ou remplace) une entrée dans auth.json, même format que les entrées existantes."""
    data = {}
    if os.path.isfile(AUTH_JSON_PATH):
        with open(AUTH_JSON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

    data[key] = {
        "shema": schema,
        "login": login,
        "pswd": password,
        "role": role,
        "port": port,
    }

    with open(AUTH_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        f.write("\n")


FRONT_DIR = os.path.join(_SRC_DIR, "front")


def _bloc_espace(sd: str) -> str:
    """Texte de l'entrée `sd` dans ESPACES (front/lib/espaces.ts), vide si absente."""
    with open(ESPACES_TS, "r", encoding="utf-8") as f:
        blocs = re.split(r"\n  (?=\w+: \{)", f.read())
    return next((b for b in blocs if b.startswith(f"{sd}: {{")), "")


def etat_onboarding(entry: Dict) -> List[Dict]:
    """Les 7 étapes d'onboarding d'un client du registre, chacune {titre, detail, etat}, etat ∈ ok | attention |
    neutre, lues sur le serveur : schéma, SFTP, compte directeur, espace (et front rebuildé depuis), page de
    connexion, premier dépôt, collaborateurs."""
    schema, cle = entry.get("shema", ""), entry["key"]
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = %s", (schema,))
            nb_tables = cur.fetchone()[0]
            cur.execute("SELECT username, roles[1], is_active FROM auth.users WHERE %s = ANY(allowed_schemas)", (schema,))
            comptes = cur.fetchall()
            cur.execute("SELECT MAX(created_at) FROM etl_events.pipeline_events WHERE event_type = 'PipelineCompleted' "
                        "AND lower(client) IN (lower(%s), lower(%s))", (cle, schema))
            derniere = cur.fetchone()[0]
            donnees = nb_collab = 0
            if nb_tables:
                cur.execute(sql.SQL("SELECT (SELECT count(*) FROM {s}.f_docentete), (SELECT count(*) FROM {s}.f_collaborateur)")
                            .format(s=sql.Identifier(schema)))
                donnees, nb_collab = cur.fetchone()
    finally:
        conn.close()

    directeurs = [u for u, r, actif in comptes if r == "directeur" and actif]
    collabs = [u for u, r, actif in comptes if r == "collaborateur" and actif]
    inactifs = [u for u, _, actif in comptes if not actif]
    sd = sous_domaines().get(schema)
    bloc = _bloc_espace(sd) if sd else ""
    logo = sd and next((e for e in ("svg", "png", "webp") if os.path.isfile(os.path.join(FRONT_DIR, "public", "logos", f"{sd}.{e}"))), None)
    build = os.path.join(FRONT_DIR, ".next", "BUILD_ID")
    a_rebuilder = sd and (not os.path.isfile(build) or os.path.getmtime(ESPACES_TS) > os.path.getmtime(build))

    def etape(titre, ok, detail_ok, detail_ko, ko="attention"):
        return {"titre": titre, "etat": "ok" if ok else ko, "detail": detail_ok if ok else detail_ko}

    return [
        etape("Schéma PostgreSQL", nb_tables >= 11, f"{schema}, {nb_tables} tables", f"{schema} : {nb_tables} table(s) sur 11"),
        etape("Compte SFTP", is_sftp_provisioned(cle), f"Dossier d'upload de {cle} prêt", "Aucun dossier d'upload SFTP"),
        etape("Compte directeur", bool(directeurs), ", ".join(directeurs) + " actif"
              + (f" · désactivé : {', '.join(inactifs)}" if inactifs else ""), "Aucun directeur actif"),
        {"titre": f"Espace {sd}.itbord.ma" if sd else "Espace (sous-domaine)",
         "etat": "ok" if sd and not a_rebuilder else "attention",
         "detail": "Déclaré et en ligne" if sd and not a_rebuilder else
                   "Déclaré, en attente du rebuild du front" if sd else "Absent de front/lib/espaces.ts : 404"},
        etape("Page de connexion", bool(logo) and "vitrine" in bloc,
              f"Logo ({logo}) et vitrine aux couleurs du client",
              "Logo présent, sans vitrine" if logo else "Ni logo ni vitrine : page ITBORD générique", ko="neutre" if logo else "attention"),
        etape("Premier dépôt de fichiers", bool(donnees),
              f"{donnees} entêtes · dernière ingestion le {derniere:%d/%m/%Y}" if donnees and derniere else f"{donnees} entêtes",
              "Aucune donnée dans le schéma"),
        etape("Collaborateurs", bool(collabs), f"{len(collabs)} profil(s) sur {nb_collab} commercial(aux) Sage",
              f"{nb_collab} commercial(aux) Sage, aucun profil" if nb_collab else "Après le premier dépôt (F_COLLABORATEUR)",
              ko="neutre"),
    ]
