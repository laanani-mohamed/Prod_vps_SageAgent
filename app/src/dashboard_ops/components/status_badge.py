"""status_badge.py — Puce de statut d'un run (couleurs de components/ui.py, libellé en français)."""
import streamlit as st

from components.ui import puce

_STYLES = {"SUCCESS": ("Réussi", "ok"), "FAILED": ("Échec", "critique"), "RUNNING": ("En cours", "info"),
           "UNKNOWN": ("Inconnu", "neutre")}
LIBELLES = {k: v[0] for k, v in _STYLES.items()}


def status_html(status: str) -> str:
    libelle, ton = _STYLES.get(status, _STYLES["UNKNOWN"])
    return puce(libelle, ton)


def render_status_badge(status: str) -> None:
    st.html(status_html(status))
