"""
reporting/pdf_html.py — PDF des 9 rapports (A4 paysage) et du bon de commande client (A4 portrait), mis en page en HTML
d'après les maquettes « Rapports PDF ITBORD », puis imprimés par Chrome headless.

Rapport.pdf() s'en sert, et revient à l'export FPDF de reporting/exports.py si Chrome manque ou échoue.
Chrome : $ITBORD_CHROME, sinon le plus récent des navigateurs installés par Playwright (~/.cache/ms-playwright),
sinon chrome-headless-shell / chromium / google-chrome du PATH.
Polices Inter (400, 600, 700) et Manrope (700, 800), licence SIL OFL, dans reporting/polices : instances statiques
des polices variables du front (fontTools varLib.instancer), en jeux latin et latin-ext.
Logo du client : front/public/logos/<schéma>.png.
"""
import base64
import glob
import html
import os
import re
import shutil
import subprocess
import tempfile
from datetime import date, datetime

import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
POLICES = os.path.join(ICI, "polices")
LOGOS = os.path.join(os.path.dirname(ICI), "front", "public", "logos")
NB = "\u00a0"   # séparateur des milliers : espace insécable (Inter et Manrope n'ont pas l'espace fine U+202F)

# nom du rapport → (numéro, couleur du rapport dans le front (lib/rapports.ts), couleur des barres)
RAPPORTS = {
    "chiffre_affaire": (1, "#00a5cf", "#0083a6"), "comparaison_ca": (2, "#25a18e", "#25a18e"),
    "balance": (3, "#f35b04", "#f35b04"), "valeur_stock": (4, "#f7b801", "#b98700"),
    "visite_client": (5, "#bcc72f", "#8a9400"), "produits_dormants": (6, "#fe6d73", "#fe6d73"),
    "lots_peremption": (7, "#266967", "#266967"), "consommation": (8, "#7678ed", "#5457d6"),
    "balance_agee": (9, "#467599", "#467599"),
}
TRANCHES = [("0-60j", "0–60 j", "#9ed8db"), ("60-90j", "60–90 j", "#467599"),
            ("90-120j", "90–120 j", "#1d3354"), ("+120j", "+120 j", "#d64045")]
GROUPES = {"client": ("client", "clients"), "region": ("région", "régions"), "commercial": ("collaborateur", "collaborateurs"),
           "ville": ("ville", "villes"), "famille": ("famille", "familles")}
MOIS = {"janvier": "Janv.", "février": "Févr.", "mars": "Mars", "avril": "Avr.", "mai": "Mai", "juin": "Juin",
        "juillet": "Juil.", "août": "Août", "septembre": "Sept.", "octobre": "Oct.", "novembre": "Nov.", "décembre": "Déc."}
IDENTIFIANT = re.compile(r"^(Code|Réf|Ref|N°|Référence|Période)")          # nombres affichés comme du texte
MONTANT = re.compile(r"^(CA|Montant|Valeur|Prix|Coût|Reste|Ecart|Moyenne / Facture|A Nouveau|Totale|0-60j|60-90j|90-120j|\+120j)")
GRIS = '<span class="gris">—</span>'
# En-têtes des colonnes de l'API, à la casse des maquettes (chaque rapport peut les changer)
TITRES = {"Code Client": "Code client", "Nom Client": "Nom client", "Nb Factures": "Nb factures", "Moyenne / Facture": "Moyenne / facture",
          "Code Collab.": "Code", "Ref Client": "Réf.", "Réf. Article": "Réf. article", "Qté Stock": "Qté stock", "N° Facture": "N° facture",
          "Date Facture": "Date facture", "Reste à Payer": "Reste à payer", "Code Famille": "Code famille", "Nom Famille": "Famille",
          "Date BC": "Date BC", "Total Qté Vendue": "Total vendu", "En Cours": "En cours", "Totale": "Total"}


# ---------------------------------------------------------------------------
# Impression par Chrome
# ---------------------------------------------------------------------------
def chrome() -> str | None:
    if os.environ.get("ITBORD_CHROME"):
        return os.environ["ITBORD_CHROME"]
    version = lambda p: int(re.search(r"-(\d+)/", p).group(1))
    for motif in ("chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell", "chromium-*/chrome-linux64/chrome"):
        trouves = glob.glob(os.path.expanduser(f"~/.cache/ms-playwright/{motif}"))
        if trouves:
            return max(trouves, key=version)
    return next(filter(None, map(shutil.which, ("chrome-headless-shell", "chromium", "chromium-browser", "google-chrome"))), None)


def imprimer(page: str, delai: int = 300) -> bytes:
    """PDF de la page HTML `page`. RuntimeError si Chrome est introuvable ou échoue."""
    exe = chrome()
    if not exe:
        raise RuntimeError("Chrome headless introuvable (variable ITBORD_CHROME)")
    with tempfile.TemporaryDirectory(prefix="itbord_pdf_") as tmp:
        source, sortie = os.path.join(tmp, "rapport.html"), os.path.join(tmp, "rapport.pdf")
        with open(source, "w", encoding="utf-8") as fh:
            fh.write(page)
        # Sans bac à sable Chrome (il exige des espaces de noms utilisateur, souvent refusés au service) : la page est
        # la nôtre, sans script ni ressource réseau, et les valeurs de la base y sont échappées.
        # Sans balisage d'accessibilité : un objet par cellule, le PDF serait 10 fois plus lourd (l'export FPDF n'en a pas).
        commande = [exe, "--headless", "--no-sandbox", "--disable-gpu", "--no-first-run", "--disable-extensions",
                    "--no-pdf-header-footer", "--disable-pdf-tagging", f"--user-data-dir={tmp}/profil",
                    f"--print-to-pdf={sortie}", f"file://{source}"]
        fin = subprocess.run(commande, capture_output=True, timeout=delai)
        if not os.path.exists(sortie):
            raise RuntimeError(f"Chrome n'a pas produit le PDF (code {fin.returncode}) : {fin.stderr.decode(errors='replace')[-300:]}")
        with open(sortie, "rb") as fh:
            return fh.read()


# ---------------------------------------------------------------------------
# Mise en forme des valeurs
# ---------------------------------------------------------------------------
def E(v) -> str:
    return html.escape(str(v), quote=True)


def est_nombre(v) -> bool:
    return pd.api.types.is_number(v) and not isinstance(v, bool) and not pd.isna(v)


def fr(v, d: int = 2) -> str:
    """1234567.891 → « 1 234 567,89 » ; pas de « -0,00 »."""
    if not est_nombre(v):
        return ""
    s = f"{abs(v):,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", NB)
    return ("-" if v < 0 and s.strip("0,") else "") + s


def court(v) -> str:
    a = abs(v)
    return f"{fr(v / 1e6)} MMAD" if a >= 1e6 else f"{fr(v / 1e3, 1)} KMAD" if a >= 1e3 else f"{fr(v)} MAD"


def nb(n, mot: str, pluriel: str = None) -> str:
    """« 1 lot », « 0 lot », « 12 lots »."""
    return f"{fr(n, 0)} {mot if abs(n) < 2 else pluriel or mot + 's'}"


def signe(v, texte: str) -> str:
    return ("+" if v > 0 else "") + texte


def jour(v) -> str:
    """Date ISO (AAAA-MM-JJ…), date ou datetime → JJ/MM/AAAA ; autre valeur inchangée."""
    if isinstance(v, (date, datetime)):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}", v):
        return f"{v[8:10]}/{v[5:7]}/{v[:4]}"
    return v


def vide_ou_nan(v) -> bool:
    return v is None or (not isinstance(v, str) and pd.isna(v))


def brut(v) -> str:
    """Valeur d'une cellule de texte : vide pour None / NaN, 2.0 → « 2 », date ISO → JJ/MM/AAAA."""
    if vide_ou_nan(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(jour(v))


def texte(v) -> str:
    return E(brut(v))


def mois_court(colonne: str) -> str:
    """« Juin 2026 » / « Juin » → « Juin » ; « Septembre 2026 » → « Sept. »."""
    return MOIS.get(colonne.split(" ")[0].lower(), colonne)


def lum(c: str) -> float:
    f = lambda x: x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def teinte(c: str, p: float = 0.12) -> str:
    return "#%02x%02x%02x" % tuple(round(int(c[i:i + 2], 16) * p + 255 * (1 - p)) for i in (1, 3, 5))


def liste(v, defaut: str) -> str:
    return ", ".join(v) if v else defaut


def pastille(t: str, fond: str, couleur: str) -> str:
    return f'<span class="pastille" style="background:{fond};color:{couleur}">{E(t)}</span>'


def barre_pct(p: float, couleur: str, echelle: float, largeur: int = 70) -> str:
    w = max(3, min(100, p * 100 / echelle)) if echelle > 0 and p > 0 else 0
    return (f'<span class="pct"><span>{fr(p, 1)} %</span><span class="piste" style="width:{largeur}px">'
            f'<span style="width:{w:.0f}%;background:{couleur}"></span></span></span>')


def pile(valeurs: list, couleurs: list, hauteur: int = 8) -> str:
    """Barre empilée des valeurs positives (la répartition d'un solde)."""
    pos = [max(0.0, float(v or 0)) for v in valeurs]
    s = sum(pos)
    if s <= 0:
        return ""
    segs = "".join(f'<span style="width:{v / s * 100:.2f}%;background:{c}"></span>' for v, c in zip(pos, couleurs) if v)
    return f'<span class="pile" style="height:{hauteur}px">{segs}</span>'


# ---------------------------------------------------------------------------
# Tableaux
# ---------------------------------------------------------------------------
def decimales(s: pd.Series):
    """None : colonne de texte ; sinon nombre de décimales (2 pour un montant, 0 pour des nombres entiers)."""
    if IDENTIFIANT.match(str(s.name)):
        return None
    v = pd.to_numeric(s, errors="coerce")
    if v.notna().sum() != s.notna().sum() or (s.notna().sum() == 0 and not pd.api.types.is_numeric_dtype(s)):
        return None
    if MONTANT.match(str(s.name)):
        return 2
    return 0 if (v.dropna() % 1 == 0).all() else 2


def colonnes(df: pd.DataFrame, titres: dict = None, dec: dict = None, rendus: dict = None, pieds: dict = None, droite=(),
             largeurs: dict = None) -> list:
    """[{nom, titre, dec, droite, largeur, rendu(v, ligne), pied(v)}] des colonnes de df : nombres à droite ; `dec` (décimales),
    `rendus` (cellule), `pieds` (ligne Total), `largeurs` (en %) par colonne ; `droite` : colonnes de texte alignées à droite."""
    titres, dec, rendus, pieds, largeurs = {**TITRES, **(titres or {})}, dec or {}, rendus or {}, pieds or {}, largeurs or {}
    out = []
    for c in df.columns:
        d = dec.get(c, decimales(df[c]))
        out.append({"nom": c, "titre": titres.get(c, c), "dec": d, "droite": d is not None or c in droite,
                    "id": d is None and bool(IDENTIFIANT.match(str(c))) and c not in rendus,
                    "largeur": largeurs.get(c), "rendu": rendus.get(c), "pied": pieds.get(c)})
    return out


def cellule(col: dict, v, ligne=None, pied: bool = False) -> str:
    v = None if vide_ou_nan(v) else v
    if pied:
        if v is None:
            return ""
        if col["pied"]:
            return col["pied"](v)
    elif col["rendu"]:
        return col["rendu"](v, ligne)
    if col["dec"] is not None and est_nombre(v):
        return fr(float(v), col["dec"])
    return texte(v)


def table(cols: list, df: pd.DataFrame, total=None, libelle: str = "Total général", compte: str = "",
          accent: str = "#000000", classe: str = "") -> str:
    """Tableau : en-tête et ligne de total répétés sur chaque page. `total` : ligne Total de Rapport._sections_avec_total
    (sa 1re colonne reçoit `libelle`, et `compte` — « 133 clients » — va dans la 2e si elle est vide)."""
    al = lambda c: ' class="n"' if c["droite"] else ' class="id"' if c["id"] else ""
    larg = lambda c: f' style="width:{c["largeur"]}%"' if c["largeur"] else ""
    entete = "".join(f'<th scope="col"{al(c)}{larg(c)}>{E(c["titre"])}</th>' for c in cols)
    corps = "".join("<tr>" + "".join(f"<td{al(c)}>{cellule(c, ligne[c['nom']], ligne)}</td>" for c in cols) + "</tr>"
                    for ligne in df.to_dict("records"))
    pied = ""
    if total is not None:
        cases = [cellule(c, total.get(c["nom"]), pied=True) if i else "" for i, c in enumerate(cols)]
        if compte and len(cols) > 1 and not cases[1] and cols[1]["dec"] is None:
            cases[0], cases[1] = E(libelle), E(compte)
        else:
            cases[0] = E(f"{libelle} · {compte}" if compte else libelle)
        pied = "<tfoot><tr>" + "".join(f'<td{al(c)} style="background:{teinte(accent)}">{v}</td>' for c, v in zip(cols, cases)) + "</tr></tfoot>"
    return f'<table class="t {classe}"><thead><tr>{entete}</tr></thead><tbody>{corps}</tbody>{pied}</table>'


# ---------------------------------------------------------------------------
# Blocs de la page
# ---------------------------------------------------------------------------
def kpis(items: list, en_plus: str = "") -> str:
    """Tuiles [(libellé, valeur, détail[, taille de la valeur en px, largeur relative])], puis `en_plus` (HTML) dans la même rangée."""
    taille = lambda i: f' style="font-size:{i[3]}px"' if len(i) > 3 else ""
    largeur = lambda i: f' style="flex-grow:{i[4]}"' if len(i) > 4 else ""
    tuiles = "".join(f'<div class="kpi"{largeur(i)}><span class="l">{E(i[0])}</span><span class="v"{taille(i)}>{E(i[1])}</span>'
                     f'<span class="l">{E(i[2])}</span></div>' for i in items)
    return f'<div class="kpis">{tuiles}{en_plus}</div>'


def legende(items: list) -> str:
    return "".join(f'<span class="leg"><span style="background:{c}"></span>{E(t)}</span>' for t, c in items)


def titre_section(t: str, note: str = "", leg: list = None) -> str:
    n = f'<span class="note">{E(note)}{legende(leg) if leg else ""}</span>' if note or leg else ""
    return f'<div class="titre-section"><h2>{E(t)}</h2>{n}</div>'


def section(titre: str, contenu: str, note: str = "", leg: list = None, nouvelle_page: bool = False) -> str:
    """Titre de section collé à son contenu (pas de titre seul en bas de page)."""
    classe = ' class="saut"' if nouvelle_page else ""
    return f"<section{classe}>{titre_section(titre, note, leg)}{contenu}</section>"


def vide(message: str) -> str:
    return f'<p class="vide">{E(message)}</p>'


def deux(nom, code) -> str:
    nom, code = texte(nom), texte(code)
    if not code or code == nom:
        return f'<span class="fort">{nom}</span>'
    return f'<span class="deux"><span class="fort">{nom}</span><span class="gris">{code}</span></span>'


def barres(items: list, couleur: str, largeur_libelle: int = 118, echelle: float = None) -> str:
    """Barres horizontales [(libellé, valeur, texte de la valeur)]."""
    m = echelle or max([v for _, v, _ in items] + [0])
    return "".join(
        f'<div class="barre"><span class="lib" style="width:{largeur_libelle}px">{E(l)}</span>'
        f'<span class="piste"><span style="width:{(max(0, v) / m * 100) if m > 0 else 0:.1f}%;background:{couleur}"></span></span>'
        f'<span class="val">{E(t)}</span></div>' for l, v, t in items)


def _logo(schema: str) -> str:
    for nom in dict.fromkeys((schema, schema.replace("_", ""))):   # client_01 → logos/client01.png (nom du sous-domaine)
        for ext, mime in (("png", "image/png"), ("webp", "image/webp"), ("svg", "image/svg+xml")):
            chemin = os.path.join(LOGOS, f"{nom}.{ext}")
            if os.path.exists(chemin):
                with open(chemin, "rb") as fh:
                    return f'<img class="logo" alt="{E(nom_client(schema))}" src="data:{mime};base64,{base64.b64encode(fh.read()).decode()}">'
    return f'<span class="logo-texte">{E(nom_client(schema))}</span>' if schema else ""


def nom_client(schema: str) -> str:
    return schema.replace("_", " ").upper()


def _polices() -> str:
    """Instances statiques des polices variables du front (une police variable est embarquée en Type 3 : PDF 3 fois plus lourd)."""
    faces = []
    for famille, poids in (("Inter", 400), ("Inter", 600), ("Inter", 700), ("Manrope", 700), ("Manrope", 800)):
        for jeu, plage in (("latin", "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,"
                                     "U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"),
                           ("latin-ext", "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+1E00-1E9F,U+1EF2-1EFF,"
                                         "U+2020,U+20A0-20AB,U+20AD-20C4,U+2113,U+2C60-2C7F,U+A720-A7FF")):
            chemin = os.path.join(POLICES, f"{famille.lower()}-{poids}-{jeu}.woff2")
            faces.append(f'@font-face{{font-family:{famille};font-weight:{poids};src:url("file://{chemin}") format("woff2");'
                         f'unicode-range:{plage}}}')
    return "\n".join(faces)


CSS = """
html{print-color-adjust:exact;-webkit-print-color-adjust:exact}
body{margin:0;font:12px Inter,"DejaVu Sans",sans-serif;color:#18181b}
.doc>*+*{margin-top:14px}
h1,h2{margin:0}
.entete{display:flex;justify-content:space-between;align-items:flex-start;gap:24px}
.entete .titre{display:flex;gap:14px;align-items:center}
.num{flex:none;width:44px;height:44px;border-radius:12px;display:flex;align-items:center;justify-content:center;font:800 18px Manrope,sans-serif}
h1{font:800 24px/1.15 Manrope,sans-serif;letter-spacing:-.02em}
.entete p{margin:3px 0 0;font-size:13px;color:#52525b}
.marques{display:flex;flex-direction:column;align-items:flex-end;gap:4px;text-align:right;flex:none}
.logo{display:block;max-width:140px;max-height:40px;object-fit:contain}
.logo-texte{min-width:140px;height:40px;padding:0 10px;box-sizing:border-box;border-radius:8px;background:#f4f4f5;display:flex;align-items:center;justify-content:center;font:700 13px Manrope,sans-serif;color:#3f3f46}
.itbord{display:flex;align-items:center;gap:4px}
.itbord b{background:#2f4fd8;color:#fff;border-radius:6px;padding:2px 6px;font:800 13px Manrope,sans-serif}
.itbord span{font:800 15px Manrope,sans-serif;letter-spacing:.02em}
.gen{color:#52525b}
.puces{display:flex;flex-wrap:wrap;gap:8px}
.puce{display:inline-flex;gap:6px;align-items:center;padding:4px 10px;border:1px solid #e4e4e7;border-radius:999px;color:#3f3f46}
.puce span{color:#71717a}.puce b{font-weight:600}
.kpis{display:flex;gap:12px;break-inside:avoid}
.kpi{flex:1 1 0;min-width:0;padding:12px 16px;border-radius:14px;background:#f6f6f7;display:flex;flex-direction:column;gap:3px}
.kpi .l{color:#52525b}
.kpi .v{font:800 21px/1.2 Manrope,sans-serif;letter-spacing:-.01em;overflow-wrap:break-word}
.kpi.grand{flex:1.5 1 0;gap:7px}
.titre-section{display:flex;justify-content:space-between;align-items:baseline;gap:16px;margin-bottom:10px;break-after:avoid}
h2{font:700 15px Manrope,sans-serif}
.note{display:flex;align-items:center;flex-wrap:wrap;justify-content:flex-end;color:#52525b}
.leg{display:inline-flex;align-items:center;gap:5px;margin-left:10px}
.leg span{width:10px;height:10px;border-radius:3px;display:block}
section.saut{break-before:page}
.t{width:100%;border-collapse:separate;border-spacing:0;font-variant-numeric:tabular-nums}
.t th{padding:7px 8px;font-weight:600;color:#3f3f46;background:#f4f4f5;border-bottom:1px solid #d4d4d8;text-align:left;white-space:nowrap;vertical-align:bottom}
.t td{padding:6px 8px;border-bottom:1px solid #e4e4e7;color:#27272a;vertical-align:middle;overflow-wrap:break-word}
.t .n{text-align:right;white-space:nowrap}
.t .id{white-space:nowrap}
.t th:first-child{border-radius:8px 0 0 0}.t th:last-child{border-radius:0 8px 0 0}
.t tr{break-inside:avoid}
.t tfoot td{border-bottom:0;border-top:1.5px solid #18181b;font-weight:700;color:#18181b}
.t tfoot td:first-child{white-space:nowrap}
.t.serre th,.t.serre td{padding-left:5px;padding-right:5px}
.t.serre th{white-space:normal;line-height:1.25}
.gris{color:#a1a1aa}.fort{font-weight:600}
.deux{display:flex;flex-direction:column}.deux .gris{color:#71717a;font-weight:400}
.pastille{display:inline-block;padding:2px 9px;border-radius:999px;font-weight:700;white-space:nowrap}
.pct{display:flex;align-items:center;justify-content:flex-end;gap:8px}
.piste{display:block;height:6px;border-radius:3px;background:#ececee;overflow:hidden;flex:none}
.piste>span{display:block;height:100%}
.pile{display:flex;border-radius:4px;overflow:hidden;background:#ececee;min-width:60px}
.pile span{display:block;height:100%}
.barre{display:flex;align-items:center;gap:8px;break-inside:avoid}
.barre .lib{color:#3f3f46;flex:none}
.barre .piste{flex:1;height:8px;border-radius:4px}
.barre .val{width:80px;text-align:right;font-weight:600;flex:none}
.recap{padding:12px 16px;border-radius:14px;background:#f6f6f7}
.recap .grille{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:32px;row-gap:7px}
.vide{margin:0;padding:18px;border-radius:14px;background:#f6f6f7;color:#52525b;text-align:center}
.grille2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.colonne{display:flex;flex-direction:column;gap:12px;min-width:0}
.carte{padding:14px 16px;border:1px solid #e4e4e7;border-radius:14px;display:flex;flex-direction:column;gap:10px;min-width:0;break-inside:avoid}
.carte .titre-section{margin-bottom:0}
.carte .t td{padding:5px 6px}.carte .t th{padding:7px 6px}
.histo{display:flex;gap:6px;align-items:flex-end}
.histo .m{flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;color:#52525b}
.histo .b{height:56px;display:flex;align-items:flex-end;gap:3px}
.histo .b span{display:block;width:12px;border-radius:3px 3px 0 0}
.cumuls{display:flex;justify-content:space-between;gap:8px;color:#3f3f46}
.puces-fam{display:flex;flex-wrap:wrap;gap:6px}
.puces-fam span{padding:3px 10px;border-radius:999px;background:#f4f4f5;color:#3f3f46}
.puces-fam .dormante{background:#fdeee4;color:#9a3412}
.remarque{margin:0;color:#52525b}
.hausse{color:#0f6e9e;font-weight:600}.baisse{color:#c2410c;font-weight:600}
"""


def _page_css(accent: str, pied_gauche: str, pied_centre: str, format_page: str = "A4 landscape") -> str:
    bande = f'content:"";background:linear-gradient({accent},{accent}) top/100% 6px no-repeat'
    chaine = lambda t: '"' + t.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'
    pied = "font:12px Inter,sans-serif;color:#52525b;border-top:1px solid #e4e4e7;vertical-align:top;padding-top:10px"
    return (f"@page{{size:{format_page};margin:40px 48px 60px;"
            + "".join(f"@{b}{{{bande}}}" for b in ("top-left-corner", "top-left", "top-center", "top-right", "top-right-corner"))
            + f"@bottom-left{{content:{chaine(pied_gauche)};{pied};text-align:left}}"
            + f"@bottom-center{{content:{chaine(pied_centre)};{pied};text-align:center}}"
            + f'@bottom-right{{content:"Page " counter(page) " / " counter(pages);{pied};font-weight:600;color:#27272a;text-align:right}}}}')


def document(cle: str, titre: str, sous_titre: str, puces: list, corps: str, schema: str, derniere_maj: str) -> str:
    numero, accent, _ = RAPPORTS[cle]
    maj = f" · données Sage du {datetime.fromisoformat(derniere_maj).strftime('%d/%m/%Y %H:%M')}" if derniere_maj else ""
    puces_html = "".join(f'<span class="puce"><span>{E(k)}</span><b>{E(v)}</b></span>' for k, v in puces)
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>{E(titre)}</title>
<style>{_polices()}
{_page_css(accent, f"ITBORD · Rapport {numero} — {titre}", nom_client(schema))}
{CSS}</style></head>
<body><div class="doc">
<header class="entete">
<div class="titre"><div class="num" style="background:{accent};color:{'#111111' if lum(accent) > 0.18 else '#ffffff'}">{numero:02d}</div>
<div><h1>{E(titre)}</h1><p>{E(sous_titre)}</p></div></div>
<div class="marques">{_logo(schema)}<div class="itbord"><b>IT</b><span>BORD</span></div>
<div class="gen">Généré le {datetime.now().strftime('%d/%m/%Y %H:%M')}{E(maj)}</div></div>
</header>
<div class="puces">{puces_html}</div>
{corps}
</div></body></html>"""


# ---------------------------------------------------------------------------
# Les 9 rapports : (rapport, sections [(libellé, df, ligne Total ou None)], date des données) → titre, sous-titre, puces, corps
# ---------------------------------------------------------------------------
def _d(v) -> str:
    return jour(v) if v else ""


def _ca(r, sections, au):
    f = r.filtres
    gb = f.get("group_by", "client")
    un, des = GROUPES[gb]
    _, df, total = sections[0]
    t, accent, fonce = r.totaux, RAPPORTS["chiffre_affaire"][1], RAPPORTS["chiffre_affaire"][2]
    ca = t.get("CA HT", 0.0)
    items = [(f"Nombre de {des}", fr(t.get("nombre", 0), 0), "avec du CA sur la période"), ("CA HT total", court(ca), f"{fr(ca)} MAD HT")]
    if "Nb Factures" in t:
        items += [("Nombre de factures", fr(t["Nb Factures"], 0), "factures et avoirs"),
                  ("Moyenne / facture", f"{fr(t.get('Moyenne / Facture', 0))} MAD", "CA HT ÷ factures")]
    elif len(df) and "% du CA" in df.columns:
        tete = df.loc[df["CA HT"].idxmax()]
        items += [(f"Première {un}", brut(tete.iloc[0]), f"{fr(tete['% du CA'], 1)} % du CA")]
    echelle = float(df["% du CA"].max()) if len(df) and "% du CA" in df.columns else 0
    cols = colonnes(df, titres={"Code Collab.": "Code"},
                    rendus={"% du CA": lambda v, l: barre_pct(float(v or 0), fonce, echelle)},
                    pieds={"% du CA": lambda v: f"{fr(v, 1)} %"})
    if total is not None and "% du CA" in df.columns:
        total = total.copy()
        total["% du CA"] = 100.0 if ca else None
    note = "trié par CA HT décroissant" if len(df) > 1 and df["CA HT"].is_monotonic_decreasing else ""
    contenu = table(cols, df, total, compte=nb(len(df), un, des), accent=accent) if len(df) else vide("Aucun chiffre d'affaires pour ces filtres.")
    d1, d2 = _d(f.get("date_from")), _d(f.get("date_to"))
    return (f"Chiffre d'affaires par {un}", f"Période du {d1} au {d2} · montants HT nets (avoirs déduits)",
            [("Regroupement", un.capitalize()), ("Période", f"{d1} – {d2}"), ("Ville", liste(f.get("villes"), "Toutes")),
             ("Famille", liste(f.get("familles"), "Toutes"))],
            kpis(items) + section(f"Détail par {un}", contenu, note))


def _evolution(v) -> str:
    v = float(v or 0)
    hausse = v >= 0
    return pastille(f"{'▲' if hausse else '▼'} {fr(abs(v), 1)} %", "#e0f0f8" if hausse else "#fdeee4", "#0f6e9e" if hausse else "#c2410c")


def _comparaison(r, sections, au):
    f = r.filtres
    gb = f.get("group_by", "client")
    un, des = GROUPES[gb]
    _, df, total = sections[0]
    t, accent = r.totaux, RAPPORTS["comparaison_ca"][1]
    p1, p2 = (_d(f.get("date_from_1")), _d(f.get("date_to_1"))), (_d(f.get("date_from_2")), _d(f.get("date_to_2")))
    an = lambda p: f" ({p[0][-4:]})" if p[0] and p[0][-4:] == p[1][-4:] else ""
    nom = next((c for c in ("Nom Client", "Nom Collaborateur") if c in df.columns), None)
    if nom and "Code" in df.columns:   # nom et code dans une seule colonne
        df = df.assign(Code=[deux(n, c) for n, c in zip(df[nom], df["Code"])]).drop(columns=[nom])
    ecart = lambda v, l=None: f'<span class="{"hausse" if v >= 0 else "baisse"}">{signe(v, fr(v))}</span>'
    cols = colonnes(df, titres={"Code": un.capitalize(), "CA Période 1": f"CA période 1{an(p1)}", "CA Période 2": f"CA période 2{an(p2)}",
                                "Ecart (MAD)": "Écart (MAD)", "Evolution (%)": "Évolution"},
                    rendus={"Code": lambda v, l: v, "Ecart (MAD)": lambda v, l: ecart(float(v)), "Evolution (%)": lambda v, l: _evolution(v)},
                    pieds={"Ecart (MAD)": lambda v: signe(v, fr(v)),
                           "Evolution (%)": lambda v: f"{'▲' if v >= 0 else '▼'} {fr(abs(v), 1)} %"})
    e, ev = t.get("Ecart (MAD)", 0.0), t.get("Evolution (%)", 0.0)
    items = [(f"CA période 1{an(p1)}", court(t.get("CA Période 1", 0.0)), f"{p1[0]} – {p1[1]}"),
             (f"CA période 2{an(p2)}", court(t.get("CA Période 2", 0.0)), f"{p2[0]} – {p2[1]}"),
             ("Écart", signe(e, court(e)), f"{signe(e, fr(e))} MAD"),
             ("Évolution", f"{signe(ev, fr(ev, 1))} %", f"{nb(t.get('nombre', 0), un, des)} comparé{'s' if t.get('nombre', 0) >= 2 else ''}")]
    contenu = table(cols, df, total, compte=nb(len(df), un, des), accent=accent) if len(df) else vide("Aucun chiffre d'affaires sur les deux périodes.")
    return ("Comparaison du chiffre d'affaires", f"Période 1 : {p1[0]} – {p1[1]} · Période 2 : {p2[0]} – {p2[1]} · montants HT",
            [("Regroupement", un.capitalize()), ("Période 1", f"{p1[0]} – {p1[1]}"), ("Période 2", f"{p2[0]} – {p2[1]}"),
             ("Ville", liste(f.get("villes"), "Toutes")), ("Famille", liste(f.get("familles"), "Toutes"))],
            kpis(items) + section(f"Comparaison par {un}", contenu, "▲ hausse · ▼ baisse, en % du CA de la période 1"))


def _vue(r, df) -> list:
    """Pastilles des balances : une ligne par client, ou par client et par commercial (tous, ou celui choisi)."""
    if "Commercial" not in df.columns:
        return [("Vue", "Par client")]
    choisi = r.filtres.get("commercial") is not None and len(df)
    return [("Vue", "Client × commercial"), ("Commercial", brut(df["Commercial"].iloc[0]) if choisi else "Tous")]


def _balance(r, sections, au):
    _, df, total = sections[0]
    t, accent = r.totaux, RAPPORTS["balance"][1]
    fixes = ["Ref Client", "Nom Client", "Commercial"]
    montants = [c for c in df.columns if c not in fixes]
    zero_gris = lambda v, l: fr(float(v), 0) if est_nombre(v) and round(float(v)) else GRIS
    cols = colonnes(df, titres={"Ref Client": "Réf.", "Nom Client": "Nom client", "A Nouveau": "À-nouveau", "En Cours": "En cours",
                                "Totale": "Total", **{m: mois_court(m) for m in montants if m not in ("A Nouveau", "En Cours", "Totale")}},
                    dec={c: 0 for c in montants},
                    rendus={**{c: zero_gris for c in montants}, "Totale": lambda v, l: f"<b>{fr(float(v), 0)}</b>"},
                    largeurs={**{c: 7 for c in montants}, "Totale": 8.5, "Commercial": 12})   # nom du commercial sur une ligne
    n = t.get("nombre", 0)
    items = [("Clients avec un solde", fr(n, 0), f"{fr(len(df), 0)} lignes client × commercial" if len(df) != n else "clients distincts"),
             ("Solde total TTC", court(t.get("Totale", 0.0)), f"{fr(t.get('Totale', 0.0))} MAD"),
             ("Dont à-nouveau", court(t.get("A Nouveau", 0.0)), "factures de plus de 6 mois"),
             ("Dont mois en cours", court(t.get("En Cours", 0.0)), "factures du mois")]
    contenu = table(cols, df, total, libelle="Total", compte=nb(n, "client"), accent=accent, classe="serre") if len(df) else vide("Aucun solde client.")
    return ("Balance par client", f"Soldes clients au {au} · 6 derniers mois détaillés, antérieur en à-nouveau",
            _vue(r, df) + [("Arrêtée au", au), ("Montants", "TTC")],
            kpis(items) + section("Balance par client", contenu, "soldes TTC restant dus, par mois de facturation, arrondis au dirham · — = rien à régler"))


def _balance_agee(r, sections, au):
    _, df, total = sections[0]
    t, accent = r.totaux, RAPPORTS["balance_agee"][1]
    tr = [x for x in TRANCHES if x[0] in df.columns]
    gs = t.get("Totale", 0.0)
    tuiles = "".join(
        f'<div class="kpi"><span class="l"><span class="leg" style="margin:0"><span style="background:{c}"></span>{E(lib)}</span></span>'
        f'<span class="v">{court(t.get(k, 0.0))}</span><span class="l">{fr(t.get(k, 0.0) / gs * 100 if gs else 0, 1)} % de l\'encours</span></div>'
        for k, lib, c in tr)
    tuiles += (f'<div class="kpi grand"><span class="l">Encours total TTC</span><span class="v">{court(gs)}</span>'
               f'{pile([t.get(k, 0.0) for k, _, _ in tr], [c for _, _, c in tr], 12)}</div>')
    zero_gris = lambda v, l: fr(float(v)) if est_nombre(v) and round(float(v), 2) else GRIS
    df = df.assign(**{"Répartition": [None] * len(df)})
    cols = colonnes(df, titres={"Ref Client": "Réf.", "Nom Client": "Nom client", "Totale": "Total", **{k: lib for k, lib, _ in tr}},
                    rendus={**{k: zero_gris for k, _, _ in tr}, "Totale": lambda v, l: f"<b>{fr(float(v))}</b>",
                            "Répartition": lambda v, l: pile([l[k] for k, _, _ in tr], [c for _, _, c in tr])},
                    largeurs={**{k: 9.5 for k, _, _ in tr}, "Totale": 10.5, "Répartition": 11, "Commercial": 13})
    if total is not None:
        total = pd.concat([total, pd.Series({"Répartition": None})])
    contenu = table(cols, df, total, libelle="Total", compte=nb(t.get('nombre', 0), "client"), accent=accent) if len(df) else vide("Aucun encours client.")
    return ("Balance âgée par client", f"Encours clients au {au} par tranche d'ancienneté",
            _vue(r, df) + [("Arrêtée au", au), ("Montants", "TTC")],
            f'<div class="kpis">{tuiles}</div>'
            + section("Balance âgée par client", contenu, "ancienneté des factures non réglées, en jours depuis la date de facture · TTC"))


def _valeur_stock(r, sections, au):
    f = r.filtres
    _, df, total = sections[0]
    t, (_, accent, fonce) = r.totaux, RAPPORTS["valeur_stock"]
    vt = t.get("Valeur Stock", 0.0)
    rep = r.repartition
    if len(rep) > 4:   # 3 premiers dépôts, puis les autres ensemble
        rep = rep[:3] + [{"libelle": f"Autres ({len(rep) - 3} dépôts)", "valeur": sum(x["valeur"] for x in rep[3:])}]
    depots = barres([(x["libelle"], x["valeur"], court(x["valeur"])) for x in rep], fonce, echelle=vt if vt > 0 else None)
    items = kpis([("Lignes article × dépôt", fr(t.get("nombre", 0), 0), "articles en stock"),
                  ("Quantité en stock", fr(t.get("Qté Stock", 0.0), 0), "toutes unités"), ("Valeur du stock", court(vt), f"{fr(vt)} MAD")],
                 f'<div class="kpi grand"><span class="l">Valeur par dépôt</span>{depots}</div>')
    cols = colonnes(df, titres={"Coût moyen achat": "Coût moyen", "Valeur Stock": "Valeur", "Réf. Article": "Réf. article", "Qté Stock": "Qté stock"},
                    rendus={"Valeur Stock": lambda v, l: f"<b>{fr(float(v))}</b>"})
    note = "trié par valeur décroissante · valeur = quantité × coût moyen d'achat" if len(df) > 1 and df["Valeur Stock"].is_monotonic_decreasing else "valeur = quantité × coût moyen d'achat"
    contenu = table(cols, df, total, compte=nb(len(df), "ligne"), accent=accent) if len(df) else vide("Aucun article en stock pour ces filtres.")
    return ("Valeur du stock", f"Stock au {au} · valorisé au coût moyen d'achat",
            [("Dépôts", liste(f.get("depots"), "Tous")), ("Familles", liste(f.get("familles"), "Toutes")), ("Articles", liste(f.get("articles"), "Tous"))],
            items + section("Détail du stock", contenu, note))


def _mois_inactivite(v):
    m = re.match(r"^(\d+)", str(v))
    return int(m.group(1)) if m else None


def _dormants(r, sections, au):
    mois = r.filtres.get("mois", 6)
    _, df, total = sections[0]
    t, accent = r.totaux, RAPPORTS["produits_dormants"][1]

    def inactivite(v, l=None):
        m = _mois_inactivite(v)
        fond, coul = ("#fde2e2", "#9f1239") if m is None or m >= 18 else ("#fdeee4", "#9a3412") if m >= 12 else ("#f4f4f5", "#3f3f46")
        return pastille(brut(v), fond, coul)
    connus = sorted(m for m in map(_mois_inactivite, df.get("Mois Inactivité", [])) if m is not None)
    mediane = f"{connus[len(connus) // 2]} mois" if connus else ("Jamais vendu" if len(df) else "—")
    items = [("Articles dormants", fr(t.get("nombre", 0), 0), f"aucune vente depuis plus de {mois} mois"),
             ("Quantité immobilisée", fr(t.get("Qté Totale", 0.0), 0), "unités en stock"),
             ("Valeur immobilisée", court(t.get("Valeur Stock", 0.0)), f"{fr(t.get('Valeur Stock', 0.0))} MAD"),
             ("Inactivité médiane", mediane, "depuis la dernière vente")]
    cols = colonnes(df, titres={"Réf. Article": "Réf. article", "Qté Totale": "Qté", "Prix Achat": "Prix d'achat", "Valeur Stock": "Valeur stock",
                                "Dernière Vente": "Dernière vente", "Mois Inactivité": "Inactivité"},
                    rendus={"Valeur Stock": lambda v, l: f"<b>{fr(float(v))}</b>", "Mois Inactivité": inactivite}, droite=("Mois Inactivité",))
    note = "trié par valeur décroissante ·" if len(df) > 1 and df["Valeur Stock"].is_monotonic_decreasing else ""
    contenu = table(cols, df, total, compte=nb(len(df), "article"), accent=accent) if len(df) else vide(f"Aucun article sans vente depuis plus de {mois} mois.")
    return ("Produits dormants", f"Articles en stock sans vente depuis plus de {mois} mois · au {au}",
            [("Inactivité", f"plus de {mois} mois")],
            kpis(items) + section(f"Articles sans vente depuis plus de {mois} mois", contenu, note,
                                  [("moins de 12 mois", "#d4d4d8"), ("12–17 mois", "#f5b58a"), ("18 mois et plus, jamais vendu", "#e98a9c")]))


def _peremption(r, sections, au):
    jours = r.filtres.get("jours", 60)
    _, df, total = sections[0]
    t, accent = r.totaux, RAPPORTS["lots_peremption"][1]

    def restants(v, l=None):
        if v is None:
            return ""
        j = int(v)
        fond, coul = ("#fde2e2", "#9f1239") if j <= 15 else ("#fdeee4", "#9a3412") if j <= 30 else ("#e3efee", "#1f5553")
        return pastille(f"{j} j" if j >= 0 else f"expiré ({-j} j)", fond, coul)
    j = pd.to_numeric(df["Jours Restants"], errors="coerce") if "Jours Restants" in df.columns else pd.Series(dtype=float)
    proche = df.loc[j.idxmin()] if j.notna().any() else None
    items = [("Lots concernés", fr(len(df), 0), f"expirent dans les {jours} jours"),
             ("Quantité restante", fr(t.get("Qté Restante", 0.0), 0), "unités à écouler"),
             ("15 jours ou moins", nb(int((j <= 15).sum()), "lot"), "à traiter en priorité"),
             ("Échéance la plus proche", brut(proche["Date Péremption"]) if proche is not None else "—",
              f"dans {int(proche['Jours Restants'])} jours" if proche is not None else "")]
    cols = colonnes(df, titres={"Réf. Article": "Réf. article", "N° Lot/Série": "N° lot / série", "Qté Restante": "Qté restante",
                                "Date Péremption": "Péremption", "Jours Restants": "Jours restants"},
                    rendus={"Jours Restants": restants})
    note = "trié par date de péremption ·" if len(df) > 1 and j.is_monotonic_increasing else ""
    contenu = table(cols, df, total, libelle="Total", compte=nb(len(df), "lot"), accent=accent) if len(df) else vide(f"Aucun lot n'expire dans les {jours} prochains jours.")
    return ("Lots en péremption", f"Lots et séries dont la date de péremption tombe dans les {jours} prochains jours",
            [("Horizon", f"{jours} jours")],
            kpis(items) + section(f"Lots qui expirent dans les {jours} prochains jours", contenu, note,
                                  [("15 j ou moins", "#e98a9c"), ("16–30 j", "#f5b58a"), (f"31–{jours} j", "#9cc7c4")]))


def _consommation(r, sections, au):
    (_, fam, _), (_, df, total) = sections[0], sections[1]
    t, (_, accent, fonce) = r.totaux, RAPPORTS["consommation"]
    fixes = ("Famille", "Réf. Article", "Article", "Mois en cours", "Total Consommation", "Moyenne / Mois", "Qté Actuelle", "Qté Commandée")
    mois = [c for c in df.columns if c not in fixes]
    cmd = float(pd.to_numeric(df.get("Qté Commandée", pd.Series(dtype=float)), errors="coerce").sum())
    items = [("Familles consommées", fr(t.get("familles", 0), 0), "6 derniers mois"), ("Articles consommés", fr(t.get("articles", 0), 0), "au moins une vente"),
             ("Quantité consommée", fr(t.get("Qté Totale Consommée", 0.0), 0), "factures de vente"),
             ("Quantité commandée", fr(cmd, 0), "commandes clients non livrées")]
    recap = ""
    if len(fam):
        q = fam.columns[-1]
        recap = (f'<div class="recap"><div class="titre-section"><h2>Récapitulatif par famille</h2><span class="note">{fr(len(fam), 0)} familles, en quantité</span></div>'
                 f'<div class="grille">{barres([(brut(a), float(b), fr(float(b), 0)) for a, b in zip(fam.iloc[:, 0], fam[q])], fonce, 200)}</div></div>')
    cols = colonnes(df, titres={"Réf. Article": "Réf.", "Mois en cours": "En cours", "Total Consommation": "Total", "Moyenne / Mois": "Moy./mois",
                                "Qté Actuelle": "Qté actuelle", "Qté Commandée": "Qté commandée", **{m: mois_court(m) for m in mois}},
                    dec={"Moyenne / Mois": 1}, rendus={"Total Consommation": lambda v, l: f"<b>{fr(float(v), 0)}</b>"})
    periode = f"{mois[0].split(' ')[0].lower()} à {mois[-1].lower()}" if mois else ""
    contenu = table(cols, df, total, compte=nb(len(df), "article"), accent=accent, classe="serre") if len(df) else vide("Aucune consommation sur les 6 derniers mois.")
    return ("Consommation des articles", f"6 derniers mois ({periode}) et mois en cours · quantités facturées" if periode else "6 derniers mois et mois en cours · quantités facturées",
            [("Période", "6 derniers mois et mois en cours")],
            kpis(items) + recap + section("Détail par article", contenu, "quantités · Qté actuelle = tous dépôts · Qté commandée = commandes clients",
                                          nouvelle_page=len(fam) > 8))


def _visite(r, sections, au):
    t, (_, accent, fonce) = r.totaux, RAPPORTS["visite_client"]
    (l1, bc, tbc), (l2, fac, tfac), (l3, art, tart), (l4, act, tact), (l5, dor, tdor), (l6, mor, _), (_, cmp, _) = sections
    code, nom = r.filtres.get("client", ""), r.titre.split(" — ", 1)[-1]
    montant_bc = float(pd.to_numeric(bc.get("Montant HT", pd.Series(dtype=float)), errors="coerce").sum())
    dates = pd.to_datetime(fac["Date Facture"], errors="coerce") if "Date Facture" in fac.columns else pd.Series(dtype="datetime64[ns]")
    vieilles = int(((pd.Timestamp(date.today()) - dates).dt.days > 90).sum())
    ident = [("Client", f"{code} · {nom}", "fiche de préparation de visite"),
             ("BC en cours", nb(len(bc), "commande"), f"{fr(montant_bc)} MAD HT à livrer"),
             ("Factures non réglées", nb(len(fac), "facture"), f"dont {vieilles} à plus de 90 jours"),
             ("Reste à payer", court(t.get("Reste à Payer", 0.0)), f"{fr(t.get('Reste à Payer', 0.0))} MAD TTC")]
    ident[0] += (17, 1.7)
    tuiles = kpis(ident)

    # 7 · CA mensuel comparé (une ligne par année : mois…, En Cours, Total, Évolution)
    histo = ""
    if len(cmp):
        mois = [c for c in cmp.columns if c not in ("Période", "Total", "Évolution (%)")]
        annees = cmp.sort_values("Période")
        couleurs = ["#c9ccd3"] * (len(annees) - 1) + [fonce]
        vals = annees[mois].apply(pd.to_numeric, errors="coerce").fillna(0).clip(lower=0)
        mx = float(vals.max().max()) or 1
        colonnes_h = "".join(
            '<div class="m"><div class="b">' + "".join(
                f'<span style="height:{v / mx * 54:.0f}px;background:{c}"></span>' for v, c in zip(vals[m], couleurs))
            + f'</div><span>{E("En cours" if m == "En Cours" else mois_court(m))}</span></div>' for m in mois)
        dern = annees.iloc[-1]
        ev = dern.get("Évolution (%)")
        cumuls = "".join(f'<span>Cumul {E(a["Période"])} : <b>{court(float(a["Total"] or 0))}</b></span>' for _, a in annees.iterrows())
        if est_nombre(ev):
            cumuls += f'<span class="{"hausse" if ev >= 0 else "baisse"}">{"▲" if ev >= 0 else "▼"} {fr(abs(ev), 1)} %</span>'
        histo = (f'<div class="carte">{titre_section("7 · CA mensuel comparé", "en MAD HT", [(brut(a["Période"]), c) for (_, a), c in zip(annees.iterrows(), couleurs)])}'
                 f'<div class="histo">{colonnes_h}</div><div class="cumuls">{cumuls}</div></div>')

    N, NF = 5, 5   # factures et familles actives montrées en page 1 (les listes complètes suivent si elles sont plus longues)
    def carte_table(titre, df, n, total, note, compte, **kw):
        cols = colonnes(df, **kw)
        return f'<div class="carte">{titre_section(titre, note)}{table(cols, df.head(n), total, libelle="Total", compte=compte, accent=accent)}</div>'

    gauche = histo
    if len(act):
        sf = float(act["CA HT"].sum()) if "CA HT" in act.columns else 0
        act_p = act.drop(columns=[c for c in ("Code Famille",) if c in act.columns])
        act_p = act_p.assign(Part=[float(v) / sf * 100 if sf else 0 for v in act_p["CA HT"]])
        ech = float(act_p["Part"].head(NF).max()) if len(act_p) else 0
        tot = None if tact is None else pd.Series({"Nom Famille": None, "CA HT": tact.get("CA HT"), "Part": 100.0})
        gauche += carte_table("4 · Familles actives", act_p, NF, tot, nb(len(act), "famille") + (f" · {NF} premières" if len(act) > NF else ""),
                              nb(len(act), "famille"), titres={"Nom Famille": "Famille"},
                              rendus={"Part": lambda v, l: barre_pct(float(v), fonce, ech, 60)}, pieds={"Part": lambda v: f"{fr(v, 1)} %"})
    droite = ""
    if len(fac):
        fac_p = fac.assign(_d=dates).sort_values("_d", kind="stable").drop(columns="_d")
        droite += carte_table("2 · Factures non réglées", fac_p, N, tfac, nb(len(fac), "facture") + (f" · {N} plus anciennes" if len(fac) > N else ""),
                              nb(len(fac), "facture"), titres={"N° Facture": "N° facture", "Date Facture": "Date", "Montant HT": "Montant HT",
                                                              "Montant TTC": "Montant TTC", "Reste à Payer": "Reste à payer"},
                              rendus={"Reste à Payer": lambda v, l: f"<b>{fr(float(v))}</b>"})
    else:
        droite += f'<div class="carte">{titre_section("2 · Factures non réglées")}{vide("Aucune facture non réglée.")}</div>'
    P = 5   # pastilles de chaque sorte en page 1
    ca_dor = dor["CA HT"] if "CA HT" in dor.columns else [None] * len(dor)
    puces_d = "".join(f'<span class="dormante">{texte(n)}{f" · {court(float(v))}" if est_nombre(v) else ""}</span>'
                      for n, v in list(zip(dor.get("Nom Famille", []), ca_dor))[:P])
    puces_m = "".join(f"<span>{texte(n)}</span>" for n in list(mor.get("Nom Famille", []))[:P])
    reste = len(dor) > P or len(mor) > P
    droite += (f'<div class="carte">{titre_section("5 · Familles dormantes · 6 · jamais vendues", "pistes pour la visite")}'
               + (f'<div class="puces-fam">{puces_d}{puces_m}</div>' if len(dor) or len(mor) else vide("Aucune famille dormante ou jamais vendue."))
               + f'<p class="remarque">{nb(len(dor), "dormante")} (CA HT passé) · {nb(len(mor), "jamais vendue", "jamais vendues")}'
               + (" · listes complètes plus loin" if reste else "") + "</p></div>")
    corps = tuiles + f'<div class="grille2"><div class="colonne">{gauche}</div><div class="colonne">{droite}</div></div>'

    # Suite : sections 1 et 3, puis les listes coupées en page 1
    suite = [(l1, bc, tbc, "Aucun bon de commande en cours.", "BC"), (l3, art, tart, "Aucun article vendu sur la période.", "article")]
    suite += [(f"{l2} — liste complète", fac, tfac, "", "facture")] if len(fac) > N else []
    suite += [(f"{l4} — liste complète", act, tact, "", "famille")] if len(act) > NF else []
    suite += [(l5, dor, tdor, "", "famille")] if len(dor) > P else []
    suite += [(l6, mor, None, "", "famille")] if len(mor) > P else []
    for lib, df, tot, msg, unite in suite:
        lib = re.sub(r"^(\d)-", r"\1 · ", lib)
        cols = colonnes(df, titres={m: mois_court(m) for m in df.columns if m.split(" ")[0].lower() in MOIS} | {"En Cours": "En cours"})
        contenu = table(cols, df, tot, libelle="Total", compte=nb(len(df), unite), accent=accent, classe="serre" if len(df.columns) > 7 else "") if len(df) else vide(msg)
        corps += section(lib, contenu)
    return ("Avant visite client", f"Fiche de préparation de visite · situation au {au}",
            [("Client", f"{code} — {nom}"), ("Comparaison", " / ".join(brut(p) for p in sorted(cmp["Période"])) if len(cmp) else "—")], corps)


CONSTRUCTEURS = {"chiffre_affaire": _ca, "comparaison_ca": _comparaison, "balance": _balance, "balance_agee": _balance_agee,
                 "valeur_stock": _valeur_stock, "visite_client": _visite, "produits_dormants": _dormants,
                 "lots_peremption": _peremption, "consommation": _consommation}


def page_html(rapport, schema: str = "", derniere_maj: str = "") -> str:
    """Page HTML (A4 paysage) du rapport, prête à imprimer."""
    cle = "visite_client" if rapport.nom.startswith("visite_client") else rapport.nom
    sections = [(lab, df, dft.iloc[-1] if len(dft) > len(df) else None)
                for (lab, df), (_, dft) in zip(rapport.sections, rapport._sections_avec_total())]
    au = (datetime.fromisoformat(derniere_maj) if derniere_maj else datetime.now()).strftime("%d/%m/%Y")
    titre, sous_titre, puces, corps = CONSTRUCTEURS[cle](rapport, sections, au)
    return document(cle, titre, sous_titre, puces, corps, schema, derniere_maj)


def pdf(rapport, schema: str = "", derniere_maj: str = "") -> bytes:
    return imprimer(page_html(rapport, schema, derniere_maj))


# ---------------------------------------------------------------------------
# Bon de commande client (A4 portrait), d'après la maquette « Bon de commande » : client, commercial, date et heure,
# articles en stock insuffisant, lignes (réf. et désignation jamais tronquées), totaux HT / TVA / TTC.
# ---------------------------------------------------------------------------
BLEU = "#2f4fd8"
ATTENTION = ('<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#c2410c" stroke-width="2" '
             'stroke-linecap="round" stroke-linejoin="round"><path d="M12 9v4M12 17h.01M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 '
             '1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/></svg>')
# Réf. : 25 % de la largeur tient les 18 caractères d'une référence Sage sur une ligne
COLONNES_BC = [("Réf. article", 25, ""), ("Désignation", 32, ""), ("Qté", 8, "n"), ("PU HT", 11, "n"), ("Remise", 9, "n"), ("Total HT", 15, "n")]
CSS_BC = """
.tuiles .kpi .v{font-size:16px;line-height:1.25}
.tuiles .kpi .l b{font-weight:600;color:#18181b}
.alerte{display:flex;gap:10px;align-items:flex-start;padding:10px 14px;border-radius:12px;background:#fdeee4;color:#9a3412;line-height:1.45;break-inside:avoid}
.alerte svg{flex:none;margin-top:1px}
.alerte>div{display:flex;flex-direction:column}
.alerte b{font-weight:600}.alerte .titre-alerte{font-weight:700}
.t.bc{table-layout:fixed}
.t.bc td{vertical-align:top}
.t.bc .ref{font-weight:600;overflow-wrap:anywhere}
.totaux{margin-left:auto;width:290px;box-sizing:border-box;padding:14px 16px;border-radius:14px;background:#f6f6f7;display:flex;flex-direction:column;gap:8px;font-variant-numeric:tabular-nums;break-inside:avoid}
.totaux>div{display:flex;justify-content:space-between;gap:12px}
.totaux>div>span:first-child{color:#52525b}
.totaux .ht{padding-top:8px;border-top:1px solid #d4d4d8}
.totaux .ht span{font-weight:600;color:#18181b!important}
.totaux .ttc{margin-top:4px;padding:10px 12px;border-radius:10px;color:#ffffff;align-items:baseline}
.totaux .ttc span:first-child{color:#ffffff;font-weight:600}
.totaux .ttc span:last-child{font:800 20px Manrope,sans-serif;letter-spacing:-.01em}
"""


def quantite(v) -> str:
    """20.0 → « 20 », 2.5 → « 2,5 » (quantités et pourcentages saisis)."""
    v = float(v)
    return fr(v, 0) if v.is_integer() else fr(v, 3).rstrip("0").rstrip(",")


def reference(v) -> str:
    """Référence article échappée, coupable seulement après « _ », « / » ou « - » (jamais au milieu d'un code)."""
    return re.sub(r"([_/-])", r"\1<wbr>", texte(v))


def _tuile(libelle: str, valeur, detail: str = "", detail_valeur="") -> str:
    d = f'<span class="l">{E(detail)} <b>{E(detail_valeur)}</b></span>' if detail else ""
    return f'<div class="kpi"><span class="l">{E(libelle)}</span><span class="v">{E(valeur)}</span>{d}</div>'


def bon_commande(schema: str, client: dict, commercial: dict, lignes: list, remise_globale: float, taux_tva: float,
                 totaux: dict, quand: datetime, derniere_maj: str = "") -> str:
    """Page HTML (A4 portrait) d'un bon de commande client, prête à imprimer.
    client {code, nom} ; commercial {code (0 : non identifié), nom} ; lignes [{ref, design, qte, pu, remise, total, stock}]
    (total HT après remise de ligne ; stock tous dépôts) ; totaux {lignes, ht, tva, ttc} ; quand : date et heure du bon."""
    tuiles = (_tuile("Client", client["nom"], "Code", client["code"])
              + _tuile("Commercial", commercial["nom"], *(("Code", commercial["code"]) if commercial["code"] else ()))
              + _tuile("Date", quand.strftime("%d/%m/%Y"), "Heure", quand.strftime("%H:%M")))

    manque = [l for l in lignes if l["stock"] < l["qte"]]
    alerte = ""
    if manque:
        details = "".join(f'<span><b>{texte(l["ref"])}</b> ({quantite(l["qte"])} commandé{"s" if l["qte"] >= 2 else ""} '
                          f'sur {quantite(l["stock"])} en stock)</span>' for l in manque)
        alerte = (f'<div class="alerte">{ATTENTION}<div><span class="titre-alerte">{E(nb(len(manque), "article"))} en stock insuffisant :</span>'
                  f'{details}</div></div>')

    entete = "".join(f'<th scope="col" class="{c}" style="width:{w}%">{E(t)}</th>' for t, w, c in COLONNES_BC)
    remise = lambda v: f"{quantite(v)} %" if v else GRIS
    corps = "".join(f'<tr><td class="ref">{reference(l["ref"])}</td><td>{texte(l["design"])}</td><td class="n">{quantite(l["qte"])}</td>'
                    f'<td class="n">{fr(l["pu"])}</td><td class="n">{remise(l["remise"])}</td><td class="n fort">{fr(l["total"])}</td></tr>'
                    for l in lignes)
    fond = f' style="background:{teinte(BLEU)}"'
    pied = (f'<tfoot><tr><td{fond}>Total</td><td{fond}>{E(nb(len(lignes), "article"))}</td>'
            f'<td class="n"{fond}>{quantite(sum(l["qte"] for l in lignes))}</td><td{fond}></td><td{fond}></td>'
            f'<td class="n"{fond}>{fr(totaux["lignes"])}</td></tr></tfoot>')
    tableau = f'<table class="t bc"><thead><tr>{entete}</tr></thead><tbody>{corps}</tbody>{pied}</table>'

    recap = ""
    if remise_globale:
        recap = (f'<div><span>Total lignes HT</span><span>{fr(totaux["lignes"])}</span></div>'
                 f'<div><span>Remise globale {quantite(remise_globale)} %</span><span>{fr(totaux["ht"] - totaux["lignes"])}</span></div>')
    classe_ht = ' class="ht"' if remise_globale else ""
    recap += (f'<div{classe_ht}><span>Total HT</span><span>{fr(totaux["ht"])}</span></div>'
              f'<div><span>TVA {quantite(taux_tva)} %</span><span>{fr(totaux["tva"])}</span></div>'
              f'<div class="ttc" style="background:{BLEU}"><span>Total TTC</span><span>{fr(totaux["ttc"])} MAD</span></div>')

    maj = f'<div class="gen">données Sage du {datetime.fromisoformat(derniere_maj).strftime("%d/%m/%Y %H:%M")}</div>' if derniere_maj else ""
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>Bon de commande {texte(client["code"])}</title>
<style>{_polices()}
{_page_css(BLEU, f"ITBORD · Bon de commande — {brut(client['code'])}", nom_client(schema), "A4 portrait")}
{CSS}
{CSS_BC}</style></head>
<body><div class="doc">
<header class="entete">
<div class="titre"><div class="num" style="background:{BLEU};color:#ffffff;font-size:16px">BC</div>
<div><h1>Bon de commande</h1><p>Prix de vente Sage · montants en MAD</p></div></div>
<div class="marques">{_logo(schema)}<div class="itbord"><b>IT</b><span>BORD</span></div>{maj}</div>
</header>
<div class="kpis tuiles">{tuiles}</div>
{alerte}
{section("Articles commandés", tableau, "Total HT après remise de ligne")}
<div class="totaux">{recap}</div>
</div></body></html>"""
