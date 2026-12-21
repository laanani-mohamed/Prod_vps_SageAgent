"""Page 1 — Uploads & runs (maquette « ITBORD Tech ») : liste des runs d'un client pour un jour, à gauche ; détail du
run sélectionné à droite (étapes, cause, message au client, fichiers) ; investigation d'un échec en pleine largeur."""
import pandas as pd
import streamlit as st

from components.formatting import fmt_entier, fmt_taille
from components.investigation_view import render_client_message, render_investigation
from components.status_badge import LIBELLES, status_html
from components.ui import frise_etapes, puce
from services.client_message import enrich_with_client_message
from services.log_reader import list_clients, list_dates, read_log_lines
from services.run_status import etapes_run, list_runs_for_day, message_erreur
from services.run_volumes import run_files

st.title("Uploads & runs")

clients = list_clients()
if not clients:
    st.warning("Aucun client trouvé dans les logs (app/logs/etl.log/).")
    st.stop()

col1, col2, col3 = st.columns([1, 1, 2], vertical_alignment="bottom")
with col1:
    client = st.selectbox("Client", clients)
dates = list_dates(client)
with col2:
    date_str = st.selectbox("Date", dates) if dates else None
if not date_str:
    st.info("Aucun log disponible pour ce client.")
    st.stop()


@st.cache_data(ttl=30)
def _load_runs(client: str, date_str: str):
    lines = read_log_lines(client, date_str)
    return enrich_with_client_message(client, list_runs_for_day(client, date_str, lines))


tous = _load_runs(client, date_str)
compte = {s: sum(r["status"] == s for r in tous) for s in ("SUCCESS", "FAILED", "RUNNING")}
options = {f"Tous · {len(tous)}": None, f"Réussis · {compte['SUCCESS']}": "SUCCESS",
           f"Échecs · {compte['FAILED']}": "FAILED", f"En cours · {compte['RUNNING']}": "RUNNING"}
with col3:
    choix = st.segmented_control("Statut", list(options), default=next(iter(options)))
filtre = options.get(choix)
runs = [r for r in tous if filtre is None or r["status"] == filtre]

if not runs:
    st.info("Aucun run pour ces filtres.")
    st.stop()

liste, detail = st.columns([1, 1.3], gap="medium")
with liste.container(border=True, key="carte_liste"):
    st.markdown(f"**{pd.to_datetime(date_str):%d/%m/%Y}** · {len(runs)} run{'s' if len(runs) > 1 else ''}")
    event = st.dataframe(
        pd.DataFrame([{
            "Heure": r["started_at"],
            "Statut": LIBELLES.get(r["status"], r["status"]),
            "Fichier": r.get("fichier") or r.get("table") or "—",
            "Code": r.get("error_code") or "—",
        } for r in runs]),
        width="stretch", hide_index=True, on_select="rerun", selection_mode="single-row",
    )
    st.caption("Sélectionnez un run pour voir son détail (par défaut : le premier échec).")

selection = event.selection.rows if event and event.selection else []
# Sans sélection, on affiche le premier échec (ou le premier run) plutôt qu'un panneau vide.
indice = selection[0] if selection else next((i for i, r in enumerate(runs) if r["status"] == "FAILED"), 0)
with detail.container(border=True, key="carte_detail"):
    run = runs[indice]
    st.caption(f"Run du {pd.to_datetime(date_str):%d/%m/%Y} à {run['started_at']} · {client}")
    cause = message_erreur(run)
    titre = (cause if run["status"] == "FAILED" and cause else
             ("Fichiers ingérés" if run["status"] == "SUCCESS" else "Run en cours ou interrompu"))
    st.markdown(f"#### {titre}")
    st.html(status_html(run["status"]) + f' <code style="font-size:12px;color:#52525b">{run["run_id"]}</code>')
    frise_etapes(etapes_run(run))

    if run["status"] == "FAILED":
        with st.container(border=True, key="carte_diagnostic"):
            st.markdown("**Diagnostic**")
            faits = [("Fichier", run.get("fichier")), ("Table", run.get("table")), ("Code", run.get("error_code"))]
            st.html(" ".join(puce(f"{k} : {v}", "neutre") for k, v in faits if v))
            if st.button("Investiguer ce run", type="primary", icon=":material/search:"):
                st.session_state.inline_investigation = {"client": client, "date_str": date_str, "run": run}

    render_client_message(run)

    fichiers = run_files(run)
    if fichiers:
        st.markdown(f"**Fichiers du run** · {len(fichiers)} · {fmt_taille(sum(f['taille'] or 0 for f in fichiers))}")
        st.dataframe(pd.DataFrame([{
            "Fichier": f["fichier"],
            "Lignes": fmt_entier(f["lignes"]),
            "Colonnes": fmt_entier(f["colonnes"]),
            "Taille": fmt_taille(f["taille"]) if f["disponible"] else "fichier purgé",
        } for f in sorted(fichiers, key=lambda f: f["fichier"])]), width="stretch", hide_index=True)

    with st.expander("Log brut de ce run"):
        st.json(run["raw_lines"])

inv = st.session_state.get("inline_investigation")
if inv:
    st.divider()
    titre, fermer = st.columns([4, 1], vertical_alignment="center")
    titre.subheader("Investigation")
    if fermer.button("Fermer l'investigation", icon=":material/close:"):
        del st.session_state["inline_investigation"]
        st.rerun()
    render_investigation(inv["client"], inv["date_str"], inv["run"])
