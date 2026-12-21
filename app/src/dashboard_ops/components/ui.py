"""ui.py — Éléments d'interface partagés du Dashboard Ops (maquette « ITBORD Tech ») : styles, puces de statut,
cartes « À traiter », frise des étapes d'un run, checklist d'onboarding. Les couleurs de base viennent du thème
(app/.streamlit/config.toml) ; ici, seulement ce que le thème ne couvre pas."""
from html import escape

import streamlit as st

# ton → (fond, texte, bordure de carte) ; chaque couleur est toujours accompagnée d'un libellé
TONS = {
    "ok": ("#dcfce7", "#166534", "#bbf7d0"),
    "critique": ("#fee2e2", "#991b1b", "#fecaca"),
    "attention": ("#fef3c7", "#854d0e", "#fde68a"),
    "info": ("#dbeafe", "#1e40af", "#bfdbfe"),
    "neutre": ("#f4f4f5", "#52525b", "#e4e4e7"),
}
COULEUR_SUCCES, COULEUR_ECHEC = "#22c55e", "#991b1b"   # graphiques : clair / foncé, lisibles sans la couleur

_CSS = """
<style>
h1 { letter-spacing: -0.5px; }
div[class*="st-key-carte"] { background: #fff; }   /* conteneurs st.container(border=True, key="carte_…") */
.it-puce { display: inline-block; font-size: 12px; font-weight: 600; padding: 3px 9px; border-radius: 999px; white-space: nowrap; }
.it-cartes { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; margin-bottom: 8px; }
.it-carte { padding: 16px 18px; border-radius: 14px; background: #fff; display: flex; flex-direction: column; gap: 8px; }
.it-carte strong { font-size: 15px; color: #09090b; }
.it-carte span.texte { font-size: 13px; color: #52525b; line-height: 1.5; }
.it-etapes { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px; margin: 4px 0 12px; padding: 0; list-style: none; }
.it-etapes li { display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: #52525b; }
.it-etapes li span { height: 6px; border-radius: 3px; }
.it-check { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 10px; padding: 0; margin: 0; list-style: none; }
.it-check li { display: flex; gap: 12px; padding: 12px 14px; border-radius: 12px; background: #fafafa; border: 1px solid #e4e4e7; }
.it-check .signe { width: 24px; height: 24px; flex-shrink: 0; border-radius: 999px; font-size: 12px; font-weight: 700; display: grid; place-items: center; }
.it-check strong { display: block; font-size: 14px; color: #09090b; }
.it-check small { display: block; font-size: 12px; color: #52525b; line-height: 1.5; margin-top: 2px; }
</style>
"""


def appliquer_style() -> None:
    """À appeler une fois par page (app.py)."""
    st.html(_CSS)


def puce(texte: str, ton: str = "neutre") -> str:
    fond, encre, _ = TONS[ton]
    return f'<span class="it-puce" style="background:{fond};color:{encre}">{escape(texte)}</span>'


def cartes_a_traiter(alertes: list) -> None:
    """Alertes {ton, etiquette, titre, texte} en cartes ; rien si la liste est vide."""
    cartes = "".join(
        f'<article class="it-carte" style="border:1px solid {TONS[a["ton"]][2]}">'
        f'<span>{puce(a["etiquette"], a["ton"])}</span><strong>{escape(a["titre"])}</strong>'
        f'<span class="texte">{escape(a["texte"])}</span></article>'
        for a in alertes
    )
    st.html(f'<div class="it-cartes">{cartes}</div>')


def frise_etapes(etapes: list) -> None:
    """Étapes [(nom, etat)] d'un run, etat ∈ ok | echec | non_atteinte | archive_erreur."""
    couleurs = {"ok": COULEUR_SUCCES, "echec": COULEUR_ECHEC, "non_atteinte": "#e4e4e7", "archive_erreur": "#a1a1aa"}
    items = "".join(
        f'<li style="{"color:#991b1b;font-weight:700" if etat == "echec" else ""}">'
        f'<span style="background:{couleurs[etat]}"></span>{escape(nom)}{" ✕" if etat == "echec" else ""}</li>'
        for nom, etat in etapes
    )
    st.html(f'<ol class="it-etapes" aria-label="Étapes du run">{items}</ol>')


def checklist(etapes: list) -> None:
    """Étapes {titre, detail, etat} d'onboarding, etat ∈ ok | attention | neutre."""
    signes = {"ok": "✓", "attention": "!", "neutre": "—"}
    items = "".join(
        f'<li><span class="signe" aria-hidden="true" style="background:{TONS[e["etat"]][0]};color:{TONS[e["etat"]][1]}">'
        f'{signes[e["etat"]]}</span><span><strong>{escape(e["titre"])}</strong><small>{escape(e["detail"])}</small></span></li>'
        for e in etapes
    )
    st.html(f'<ol class="it-check" aria-label="Étapes d\'onboarding">{items}</ol>')
