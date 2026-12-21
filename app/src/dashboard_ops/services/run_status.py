"""
run_status.py — Regroupement des lignes de log par run_id et déduction du statut.
Logique métier pure (pas de Streamlit), opère sur les dicts déjà parsés par log_reader.
"""

from collections import OrderedDict
from typing import Dict, List, Optional

_STANDARD_KEYS = {"timestamp", "level", "logger", "message", "taskName"}


def group_by_run(lines: List[dict]) -> "OrderedDict[str, List[dict]]":
    """Regroupe les lignes par run_id, dans l'ordre de première apparition. Ignore les lignes sans run_id."""
    grouped: "OrderedDict[str, List[dict]]" = OrderedDict()
    for line in lines:
        run_id = line.get("run_id")
        if not run_id:
            continue
        grouped.setdefault(run_id, []).append(line)
    return grouped


def summarize_run(run_id: str, lines: List[dict]) -> dict:
    """
    Déduit le statut d'un run à partir de ses lignes de log :
      1. Ligne "archivage_success" : le champ "path" contient "/archives/" (SUCCESS)
         ou "/error/" (FAILED) — le nom du step est trompeur (utilisé pour les deux cas).
      2. À défaut, présence d'au moins une ligne ERROR -> FAILED.
      3. À défaut -> RUNNING (probablement encore en cours, ou log tronqué).
    """
    client = next((l.get("client") for l in lines if l.get("client")), None)
    started_at = lines[0].get("timestamp") if lines else None
    finished_at = lines[-1].get("timestamp") if lines else None

    archive_line = next(
        (l for l in reversed(lines) if l.get("step") == "archivage_success" and l.get("path")),
        None,
    )
    error_lines = [l for l in lines if l.get("level") == "ERROR"]

    status = "RUNNING"
    if archive_line:
        path = archive_line["path"]
        if "/archives/" in path:
            status = "SUCCESS"
        elif "/error/" in path:
            status = "FAILED"
        elif error_lines:
            status = "FAILED"
    elif error_lines:
        status = "FAILED"

    triggering_error = error_lines[0] if error_lines else None
    detail = {}
    if triggering_error:
        detail = {
            k: v for k, v in triggering_error.items()
            if k not in _STANDARD_KEYS and k not in ("run_id", "client")
        }

    archived_files = archive_line.get("fichiers_archives") if archive_line else None

    return {
        "run_id": run_id,
        "client": client,
        "status": status,
        "started_at": started_at,
        "finished_at": finished_at,
        "error_code": detail.get("error_code"),
        "table": detail.get("table"),
        "fichier": detail.get("fichier"),
        "col_position": detail.get("col_position"),
        "detail": detail,
        "archive_path": archive_line.get("path") if archive_line else None,
        "archived_files": archived_files,
        "raw_lines": lines,
    }


def list_runs_for_day(client: str, date_str: str, log_lines: Optional[List[dict]] = None) -> List[dict]:
    """
    `log_lines` : lignes déjà lues via log_reader.read_log_lines(client, date_str).
    Retourne la liste des RunSummary, triée du plus récent au plus ancien (par started_at).
    """
    if log_lines is None:
        log_lines = []
    grouped = group_by_run(log_lines)
    summaries = [summarize_run(run_id, lines) for run_id, lines in grouped.items()]
    summaries.sort(key=lambda s: s.get("started_at") or "", reverse=True)
    return summaries


# Étapes affichées dans la frise d'un run (page « Uploads & runs ») : nom → test sur une ligne de log
_ETAPES = [
    ("Noms", lambda l: l.get("logger") == "etl.validator.files_names"),
    ("Taille", lambda l: l.get("logger") == "etl.validator.files_sizes"),
    ("Schéma", lambda l: l.get("logger") in ("etl.validation.schema_quality", "etl.sage_cleaner")),
    ("Ingestion", lambda l: (l.get("logger") or "").startswith("etl.ingestor")),
]


def etapes_run(run: dict) -> List[tuple]:
    """[(étape, état)] d'un run, état ∈ ok | echec | non_atteinte | archive_erreur. Un run réussi a toutes ses
    étapes à ok (des logs anciens n'ont pas toutes les lignes) ; sinon chaque étape est ok si elle a des lignes sans
    ERROR, echec si elle en a une, non_atteinte si elle n'a aucune ligne."""
    if run["status"] == "SUCCESS":
        return [("Réception", "ok")] + [(nom, "ok") for nom, _ in _ETAPES] + [("Archivé", "ok")]
    lignes = run.get("raw_lines") or []
    etapes = [("Réception", "ok")]  # un run n'existe que si des fichiers ont été reçus
    for nom, test in _ETAPES:
        siennes = [l for l in lignes if test(l)]
        etapes.append((nom, "echec" if any(l.get("level") == "ERROR" for l in siennes) else "ok" if siennes else "non_atteinte"))
    archive = run.get("archive_path") or ""
    etapes.append(("Archivé (erreur)", "archive_erreur") if "/error/" in archive else ("Archivage", "ok" if archive else "non_atteinte"))
    return etapes


def message_erreur(run: dict) -> Optional[str]:
    """Message de la première ligne ERROR du run (la cause), sans le préfixe « [Phase n] »."""
    ligne = next((l for l in run.get("raw_lines") or [] if l.get("level") == "ERROR"), None)
    if not ligne:
        return None
    message = ligne.get("message", "").split("] ", 1)[-1]
    return message.removeprefix("ÉCHEC — ").removeprefix("ÉCHEC - ")
