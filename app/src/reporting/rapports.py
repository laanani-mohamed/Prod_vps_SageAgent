"""
reporting/rapports.py — Mise en forme des rapports : lignes renvoyées par l'API → DataFrame(s) + titres.

Sans Streamlit ni accès base. Reprend la logique des onglets de dashboard_bi/pages/7_Rapports.py
pour que le rapport généré par la tâche planifiée soit identique à celui téléchargé depuis le dashboard.
Utilisé par la tâche planifiée (reporting/generate.py) et par l'API (POST /api/bi/rapports/{nom}).
"""
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

import pandas as pd

from reporting import pdf_html
from reporting.exports import export_df_to_excel, export_df_to_pdf, export_sections_to_excel, export_visite_to_pdf

logger = logging.getLogger("reporting.rapports")


@dataclass
class Rapport:
    nom: str                        # nom des fichiers déposés : <nom>.pdf / <nom>.xlsx / <nom>.json
    titre: str
    sous_titre: str
    sections: list                  # [(libellé, DataFrame)] — une seule pour la plupart des rapports
    pdf_par_section: bool = False   # True → PDF avec un bandeau titre par section (export_visite_to_pdf), comme l'onglet
    totaux: dict = field(default_factory=dict)       # ligne « Total » : {"nombre": n, "<colonne>": total}
    repartition: list = field(default_factory=list)  # données du graphique : [{"libelle", "valeur", "nombre"}]
    options: dict = field(default_factory=dict)      # valeurs possibles des filtres (ex : dépôts et familles en stock)
    totaux_sections: dict = field(default_factory=dict)  # {libellé de section: {colonne: total}} ; à défaut, `totaux` pour la 1re
    filtres: dict = field(default_factory=dict)          # filtres appliqués (reporting.generate.construire) : en-tête du PDF

    @property
    def nb_lignes(self) -> int:
        return sum(len(df) for _, df in self.sections)

    def _sections_avec_total(self) -> list:
        """Sections des exports PDF / Excel, terminées par une ligne « Total » (1re colonne) portant les totaux
        des colonnes connues ; une section sans total à afficher reste telle quelle. Les sections ne sont pas
        modifiées (le rapport est mis en cache par l'API)."""
        sections = []
        for i, (label, df) in enumerate(self.sections):
            t = self.totaux_sections.get(label, self.totaux if i == 0 else {})
            t = {c: v for c, v in t.items() if c in df.columns[1:]}
            if df.empty or not t:
                sections.append((label, df))
                continue
            # Colonnes sans total en objet : la case vide (None) ne change pas le type des autres (entier → réel)
            df = df.astype({c: object for c in df.columns if c not in t})
            ligne = {c: (round(t[c]) if pd.api.types.is_integer_dtype(df[c]) else t[c]) if c in t else None for c in df.columns}
            ligne[df.columns[0]] = "Total"
            sections.append((label, pd.concat([df, pd.DataFrame([ligne], columns=df.columns)], ignore_index=True)))
        return sections

    def pdf(self, derniere_maj: str = "", schema: str = "") -> bytes:
        """PDF mis en page d'après les maquettes (reporting/pdf_html.py, logo du client `schema`) ;
        à défaut de Chrome, l'ancien PDF FPDF. `derniere_maj` = horodatage ISO des données du client."""
        try:
            return pdf_html.pdf(self, schema, derniere_maj)
        except Exception:
            logger.exception("PDF '%s' : mise en page HTML impossible, repli sur l'export FPDF", self.nom)
        texte = f"Derniere mise a jour: {datetime.fromisoformat(derniere_maj).strftime('%d/%m/%Y %H:%M')}" if derniere_maj else ""
        sections = self._sections_avec_total()
        if self.pdf_par_section:
            return export_visite_to_pdf(sections, self.titre, self.sous_titre, derniere_maj=texte)
        return export_df_to_pdf(sections[0][1], self.titre, self.sous_titre, derniere_maj=texte)

    def excel(self) -> bytes:
        sections = self._sections_avec_total()
        if len(sections) == 1 or self.nb_lignes == 0:
            # Plusieurs sections toutes vides : une feuille vide plutôt qu'un classeur sans feuille (invalide)
            return export_df_to_excel(sections[0][1])
        return export_sections_to_excel(sections)


def _somme(df: pd.DataFrame, colonnes) -> dict:
    """{colonne: total} des colonnes présentes."""
    return {c: float(pd.to_numeric(df[c], errors="coerce").sum()) for c in colonnes if c in df.columns}


def _somme_nombres(df: pd.DataFrame, sauf=()) -> dict:
    """Total de chaque colonne numérique (sauf `sauf`) : ligne Total des sections de montants et de quantités."""
    return _somme(df, [c for c in df.select_dtypes("number").columns if c not in sauf])


def _repartition(df: pd.DataFrame, par, valeur: str, trier: bool = True) -> list:
    """[{libelle, valeur, nombre}] : total de `valeur` et nombre de lignes par `par` (du plus gros au plus petit si `trier`)."""
    g = df.groupby(par, observed=False)[valeur].agg(["sum", "size"])
    if trier:
        g = g.sort_values("sum", ascending=False)
    return [{"libelle": str(k), "valeur": float(s), "nombre": int(n)} for k, s, n in zip(g.index, g["sum"], g["size"])]


def evolution_pct(p1: float, p2: float) -> float:
    """Évolution de P1 à P2 en %. Le CA peut être négatif (avoirs Sage) :
    P1 = 0 → +100 % / −100 % / 0 % selon le signe de P2 ; sinon (P2 − P1) ÷ |P1| × 100,
    pour qu'une hausse reste positive même quand P1 est négatif."""
    if p1 == 0:
        return 0.0 if p2 == 0 else (100.0 if p2 > 0 else -100.0)
    return (p2 - p1) / abs(p1) * 100


_GROUP_LABELS = {"client": "Client", "region": "Région", "commercial": "Collaborateur", "ville": "Ville", "famille": "Famille"}


def _filtres_ca(villes: Optional[list], familles: Optional[list]) -> str:
    """Suite du sous-titre des rapports CA : villes et familles retenues (rien si toutes)."""
    return "".join(f"  |  {nom} : {', '.join(v)}" for nom, v in (("Ville", villes), ("Famille", familles)) if v)


def _sous_titre_genere(extra: str = "") -> str:
    return f"Généré le {date.today().isoformat()}{extra}"


# ---------------------------------------------------------------------------
# Onglet 1 : Chiffre d'Affaire
# ---------------------------------------------------------------------------
_CA_RATIO_COLS = {"ca_ht": "CA HT", "nb_factures": "Nb Factures",
                  "moyenne_facture": "Moyenne / Facture", "pct_ca": "% du CA"}
_CA_RENAME = {
    "client":     {"do_tiers": "Code Client", "ct_intitule": "Nom Client"},
    "region":     {"ct_coderegion": "Région"},
    "commercial": {"co_no": "Code Collab.", "co_fullname": "Collaborateur"},
    "ville":      {"ct_ville": "Ville"},
    "famille":    {"fa_intitule": "Famille"},
}


def rapport_ca(rows: list, group_by: str, date_from: str, date_to: str,
               villes: Optional[list] = None, familles: Optional[list] = None) -> Rapport:
    """CA HT groupé par client, région, commercial, ville ou famille (ville / famille : CA des lignes)."""
    df = pd.DataFrame(rows)
    rename_map = {**_CA_RENAME[group_by], **_CA_RATIO_COLS}
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
    # Par famille, une facture compte dans chacune de ses familles : le nombre de factures ne s'additionne pas
    totaux = {"nombre": len(df), **_somme(df, ["CA HT"] if group_by == "famille" else ["CA HT", "Nb Factures"])}
    if totaux.get("Nb Factures"):
        totaux["Moyenne / Facture"] = totaux["CA HT"] / totaux["Nb Factures"]
    return Rapport(
        nom="chiffre_affaire",
        titre=f"Rapport CA par {_GROUP_LABELS[group_by]}",
        sous_titre=f"Période : {date_from} au {date_to}{_filtres_ca(villes, familles)}",
        sections=[("Chiffre d'Affaire", df)],
        totaux=totaux,
    )


# ---------------------------------------------------------------------------
# Onglet 2 : Comparaison CA
# ---------------------------------------------------------------------------
_CMP_JOIN = {
    "client":     (["do_tiers"], {"do_tiers": "Code", "ct_intitule": "Nom Client"}),
    "region":     (["ct_coderegion"], {"ct_coderegion": "Région"}),
    "commercial": (["co_no"], {"co_no": "Code", "co_fullname": "Nom Collaborateur"}),
    "ville":      (["ct_ville"], {"ct_ville": "Ville"}),
    "famille":    (["fa_intitule"], {"fa_intitule": "Famille"}),
}
_CMP_ORDER = {
    "client":     ["Code", "Nom Client", "CA Période 1", "CA Période 2", "Ecart (MAD)", "Evolution (%)"],
    "commercial": ["Code", "Nom Collaborateur", "CA Période 1", "CA Période 2", "Ecart (MAD)", "Evolution (%)"],
    "region":     ["Région", "CA Période 1", "CA Période 2", "Ecart (MAD)", "Evolution (%)"],
    "ville":      ["Ville", "CA Période 1", "CA Période 2", "Ecart (MAD)", "Evolution (%)"],
    "famille":    ["Famille", "CA Période 1", "CA Période 2", "Ecart (MAD)", "Evolution (%)"],
}


def rapport_comparaison_ca(rows_p1: list, rows_p2: list, group_by: str, periode_1: tuple, periode_2: tuple,
                           villes: Optional[list] = None, familles: Optional[list] = None) -> Rapport:
    """CA HT de la période 1 (référence) face à la période 2, avec écart et évolution."""
    df1, df2 = pd.DataFrame(rows_p1), pd.DataFrame(rows_p2)
    join_keys, col_name_mapping = _CMP_JOIN[group_by]
    col_name_mapping = dict(col_name_mapping)

    if not df1.empty and not df2.empty:
        join_keys = [k for k in join_keys if k in df1.columns and k in df2.columns]
    if df1.empty:
        df1 = pd.DataFrame(columns=join_keys + ["ca_ht"])
    if df2.empty:
        df2 = pd.DataFrame(columns=join_keys + ["ca_ht"])

    df_merged = pd.merge(df1, df2, on=join_keys, how="outer", suffixes=('_p1', '_p2'))

    if 'co_fullname_p1' in df_merged.columns and 'co_fullname_p2' in df_merged.columns:
        df_merged['co_fullname'] = df_merged['co_fullname_p2'].fillna(df_merged['co_fullname_p1'])
        df_merged = df_merged.drop(columns=['co_fullname_p1', 'co_fullname_p2'])
        col_name_mapping['co_fullname'] = 'Nom Collaborateur'

    if 'ct_intitule_p1' in df_merged.columns and 'ct_intitule_p2' in df_merged.columns:
        df_merged['ct_intitule'] = df_merged['ct_intitule_p2'].fillna(df_merged['ct_intitule_p1'])
        df_merged = df_merged.drop(columns=['ct_intitule_p1', 'ct_intitule_p2'])
        col_name_mapping['ct_intitule'] = 'Nom Client'

    df_merged = df_merged.fillna(0)
    df_merged['Ecart (MAD)'] = df_merged['ca_ht_p2'] - df_merged['ca_ht_p1']
    df_merged['Evolution (%)'] = [evolution_pct(p1, p2) for p1, p2 in zip(df_merged['ca_ht_p1'], df_merged['ca_ht_p2'])]

    rename_dict = {**col_name_mapping, "ca_ht_p1": "CA Période 1", "ca_ht_p2": "CA Période 2"}
    df_show = df_merged.rename(columns=rename_dict)

    if group_by == "commercial":
        for col in ["Nom Collaborateur", "Code"]:
            if col in df_show.columns:
                df_show[col] = df_show[col].replace({0: "Non identifié", "0": "Non identifié", "": "Non identifié"})

    df_show = df_show[[c for c in _CMP_ORDER[group_by] if c in df_show.columns]].sort_values("CA Période 2", ascending=False)
    p1, p2 = float(df_show["CA Période 1"].sum()), float(df_show["CA Période 2"].sum())

    return Rapport(
        nom="comparaison_ca",
        titre=f"Comparaison CA par {_GROUP_LABELS[group_by]}",
        sous_titre=(
            f"Période 1 : {periode_1[0]} au {periode_1[1]}  |  "
            f"Période 2 : {periode_2[0]} au {periode_2[1]}{_filtres_ca(villes, familles)}"
        ),
        sections=[("Comparaison CA", df_show)],
        totaux={"nombre": len(df_show), "CA Période 1": p1, "CA Période 2": p2,
                "Ecart (MAD)": p2 - p1, "Evolution (%)": evolution_pct(p1, p2)},
    )


# ---------------------------------------------------------------------------
# Onglets 3 et 9 : Balance / Balance Âgée (filtre commercial)
# ---------------------------------------------------------------------------
def _filtre_commercial(df: pd.DataFrame, code: Optional[int]) -> tuple:
    """Garde les lignes du commercial `code` (F_DOCENTETE.co_no, 0 = Non identifié) ;
    retourne (df filtré, libellé du commercial ou "Tout")."""
    if code is None or df.empty or "Code Commercial" not in df.columns:
        return df, "Tout"
    df = df[df["Code Commercial"] == code].copy()
    if df.empty:
        logger.warning("Aucune ligne pour le commercial %s", code)
        return df, str(code)
    return df, str(df["Commercial"].iloc[0])


def _non_identifie(df: pd.DataFrame) -> pd.DataFrame:
    if 'Nom Client' in df.columns:
        df['Nom Client'] = df['Nom Client'].replace({0: "Non Identifier", "0": "Non Identifier", "": "Non Identifier"})
    return df


def _vue_balance(df: pd.DataFrame, par_commercial: bool) -> pd.DataFrame:
    """Lignes des balances (l'API en donne une par client et par commercial de la pièce).
    Par client (défaut) : une ligne par client, montants additionnés sur tous ses commerciaux, sans colonne Commercial.
    Par commercial : une ligne par client et par commercial, les lignes d'un même client côte à côte."""
    montants = [c for c in df.columns if c not in ("Ref Client", "Nom Client", "Commercial", "Code Commercial")]
    if not par_commercial:
        df = df.groupby(["Ref Client", "Nom Client"], as_index=False, sort=False, dropna=False)[montants].sum()
        return df.sort_values("Totale", ascending=False, kind="stable").reset_index(drop=True)
    total_client = df.groupby("Ref Client", dropna=False)["Totale"].transform("sum")
    return (df.assign(_client=total_client)
            .sort_values(["_client", "Ref Client", "Totale"], ascending=[False, True, False], kind="stable")
            .drop(columns="_client").reset_index(drop=True))


def _sous_titre_balance(libelle: str, par_commercial: bool) -> str:
    return _sous_titre_genere(f" - Commercial : {libelle}" if libelle != "Tout" else " - Par commercial" if par_commercial else "")


def _totaux_balance(df: pd.DataFrame) -> dict:
    """Clients distincts (un client peut avoir une ligne par commercial) et total de chaque colonne de montant."""
    if df.empty:
        return {"nombre": 0}
    return {"nombre": int(df["Ref Client"].nunique()),
            **_somme(df, [c for c in df.columns if c not in ("Ref Client", "Nom Client", "Commercial")])}


def rapport_balance(rows: list, commercial: Optional[int] = None, par_commercial: bool = False) -> Rapport:
    """Balance par clients : A Nouveau, un mois par colonne, En Cours, Totale. Une ligne par client ; avec
    `par_commercial` (ou un `commercial` choisi), une ligne par client et par commercial, colonne Commercial."""
    par_commercial = par_commercial or commercial is not None
    df, libelle = _filtre_commercial(pd.DataFrame(rows), commercial)
    if not df.empty:
        df = _vue_balance(_non_identifie(df), par_commercial)
        # Identifiants, puis mois (ordre de l'API, du plus ancien au plus récent), puis totaux.
        # "Code Commercial" ne sert qu'au filtre.
        fixed_debut = ["Ref Client", "Nom Client", "Commercial", "A Nouveau"]
        fixed_fin = ["En Cours", "Totale"]
        mois_cols = [c for c in df.columns if c not in fixed_debut + fixed_fin + ["Code Commercial"]]
        df = df[[c for c in fixed_debut + mois_cols + fixed_fin if c in df.columns]]
    return Rapport(
        nom="balance",
        titre="Balance par Clients",
        sous_titre=_sous_titre_balance(libelle, par_commercial),
        sections=[("Balance par Clients", df)],
        totaux=_totaux_balance(df),
    )


def rapport_balance_agee(rows: list, commercial: Optional[int] = None, par_commercial: bool = False) -> Rapport:
    """Balance âgée par clients : tranches 0-60j / 60-90j / 90-120j / +120j. Une ligne par client ; avec
    `par_commercial` (ou un `commercial` choisi), une ligne par client et par commercial, colonne Commercial."""
    par_commercial = par_commercial or commercial is not None
    df, libelle = _filtre_commercial(pd.DataFrame(rows), commercial)
    if not df.empty:
        df = _vue_balance(_non_identifie(df), par_commercial)
        desired_cols = ["Ref Client", "Nom Client", "Commercial", "0-60j", "60-90j", "90-120j", "+120j", "Totale"]
        df = df[[c for c in desired_cols if c in df.columns]]
    return Rapport(
        nom="balance_agee",
        titre="Rapport Balance Âgée",
        sous_titre=_sous_titre_balance(libelle, par_commercial),
        sections=[("Balance Âgée par Clients", df)],
        pdf_par_section=True,
        totaux=_totaux_balance(df),
    )


# ---------------------------------------------------------------------------
# Onglet 4 : Valeur du Stock (filtres dépôt / famille / article)
# ---------------------------------------------------------------------------
_VALSTOCK_RENAME = {
    "de_intitule": "Dépôt",
    "fa_intitule": "Famille",
    "ar_ref": "Réf. Article",
    "ar_design": "Désignation",
    "qte_stock": "Qté Stock",
    "prix_revient": "Coût moyen achat",
    "valeur_stock": "Valeur Stock",
}


def _filtre_liste(df: pd.DataFrame, col: str, valeurs: Optional[list], libelle: str) -> pd.DataFrame:
    if not valeurs:
        return df
    absentes = set(valeurs) - set(df[col].dropna().astype(str))
    if absentes:
        logger.warning("Valeur stock : %s sans stock dans la sélection : %s", libelle, ", ".join(sorted(absentes)))
    return df[df[col].astype(str).isin(valeurs)]


def rapport_valeur_stock(rows: list, depots: Optional[list] = None, familles: Optional[list] = None,
                         articles: Optional[list] = None) -> Rapport:
    """Valeur du stock par dépôt / famille / article, triée par valeur décroissante.
    Filtres : listes d'intitulés (de_intitule, fa_intitule, ar_design) — absent = tous."""
    df = pd.DataFrame(rows)
    options = {}
    if df.empty:
        df_show = pd.DataFrame(columns=list(_VALSTOCK_RENAME.values()))
    else:
        options = {"depots": sorted(df["de_intitule"].dropna().unique().tolist()),
                   "familles": sorted(df["fa_intitule"].dropna().unique().tolist())}
        for c in ["qte_stock", "prix_revient", "valeur_stock"]:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
        df = _filtre_liste(df, "de_intitule", depots, "dépôt(s)")
        df = _filtre_liste(df, "fa_intitule", familles, "famille(s)")
        df = _filtre_liste(df, "ar_design", articles, "article(s)")
        df_show = df[list(_VALSTOCK_RENAME)].rename(columns=_VALSTOCK_RENAME)
        df_show = df_show.sort_values("Valeur Stock", ascending=False)

    def _libelle(valeurs):
        return ", ".join(valeurs) if valeurs else "Tous"

    return Rapport(
        nom="valeur_stock",
        titre="Valeur du Stock",
        sous_titre=f"Dépôts : {_libelle(depots)} | Familles : {_libelle(familles)} | Articles : {_libelle(articles)}",
        sections=[("Valeur du Stock", df_show)],
        totaux={"nombre": len(df_show), **_somme(df_show, ["Qté Stock", "Valeur Stock"])},
        repartition=_repartition(df_show, "Dépôt", "Valeur Stock"),   # valeur par dépôt
        options=options,
    )


# ---------------------------------------------------------------------------
# Onglet 5 : Avant Visite Client
# ---------------------------------------------------------------------------
_VISITE_SECTIONS = {
    "bc_en_cours":          "1-BCs en cours",
    "factures_non_reglees": "2-Factures non réglées",
    "articles_par_mois":    "3-Articles par mois",
    "familles_actives":     "4-Familles actives",
    "familles_dormantes":   "5-Familles dormantes",
    "familles_mortes":      "6-Familles jamais vendues",
    "comparaison_ca":       "7-Comparaison CA",
}


def rapport_visite_client(data: dict, code_client: str, nom_client: str) -> Rapport:
    """Rapport avant visite d'un client Sage (7 sections)."""
    sections = [
        (label, pd.DataFrame(data.get(key) or []))
        for key, label in _VISITE_SECTIONS.items()
    ]
    factures = sections[1][1]
    return Rapport(
        nom=f"visite_client_{re.sub(r'[^A-Za-z0-9_-]', '_', code_client)}",
        titre=f"Rapport Avant Visite - {code_client} — {nom_client}",
        sous_titre=f"Client : {code_client} — Généré le {date.today().isoformat()}",
        sections=sections,
        pdf_par_section=True,
        totaux={"BC en cours": len(sections[0][1]), "Factures non réglées": len(factures),
                **_somme(factures, ["Reste à Payer"])},
        # Sections 1 à 6 : total des montants et quantités ; la 7 (une ligne par année) n'en a pas
        totaux_sections={label: _somme_nombres(df) for label, df in sections[:6]},
    )


# ---------------------------------------------------------------------------
# Onglet 6 : Produits Dormants
# ---------------------------------------------------------------------------
_DORMANT_RENAME = {
    "ar_ref": "Réf. Article", "ar_design": "Désignation",
    "fa_intitule": "Famille", "de_intitule": "Dépôt",
    "quantite_totale": "Qté Totale",
    "prix_achat": "Prix Achat",
    "valeur_stock": "Valeur Stock",
    "derniere_date_vente": "Dernière Vente",
    "nbr_jours_inactif": "Mois Inactivité",
}


_TRANCHES_DORMANTS = ["Moins d'1 an", "1 à 2 ans", "2 à 5 ans", "Plus de 5 ans", "Jamais vendu"]


def rapport_dormants(rows: list, mois: int) -> Rapport:
    """Produits sans vente depuis plus de `mois` mois."""
    df = pd.DataFrame(rows)
    totaux, repartition = {"nombre": 0}, []
    if not df.empty:
        df = df.rename(columns={k: v for k, v in _DORMANT_RENAME.items() if k in df.columns})
        cols = [v for v in _DORMANT_RENAME.values() if v in df.columns]
        df = df[cols] if cols else df

        for c in ["Prix Achat", "Valeur Stock", "Qté Totale"]:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
        totaux = {"nombre": len(df), **_somme(df, ["Qté Totale", "Valeur Stock"])}
        # Ancienneté de la dernière vente, en jours (999999 ou vide = jamais vendu), avant sa mise en texte
        jours = pd.to_numeric(df["Mois Inactivité"], errors="coerce").fillna(999999)
        tranche = pd.cut(jours, [-1, 365, 730, 1825, 999998, float("inf")], labels=_TRANCHES_DORMANTS)
        repartition = _repartition(df.assign(Tranche=tranche), "Tranche", "Valeur Stock", trier=False)
        if "Dernière Vente" in df.columns:
            df["Dernière Vente"] = pd.to_datetime(df["Dernière Vente"], errors="coerce").dt.strftime("%d/%m/%Y").fillna("-")
        if "Mois Inactivité" in df.columns:
            df["Mois Inactivité"] = df["Mois Inactivité"].apply(
                lambda x: "Jamais vendu" if pd.isna(x) or x == 999999 else f"{round(float(x) / 30)} mois"
            )
    return Rapport(
        nom="produits_dormants",
        titre="Rapport Produits Dormants",
        sous_titre=f"Inactivite > {mois} mois",
        sections=[(f"Produits Dormants (inactifs > {mois} mois)", df)],
        pdf_par_section=True,
        totaux=totaux,
        repartition=repartition,   # valeur et nombre de produits par ancienneté
    )


# ---------------------------------------------------------------------------
# Onglet 7 : Lots en Péremption
# ---------------------------------------------------------------------------
_PEREMPTION_RENAME = {
    "ar_ref": "Réf. Article", "ar_design": "Désignation",
    "fa_intitule": "Famille",
    "ls_noserie": "N° Lot/Série", "ls_qterestant": "Qté Restante",
    "ls_peremption": "Date Péremption", "jours_restants": "Jours Restants",
}


def rapport_peremption(rows: list, expiry_days: int) -> Rapport:
    """Lots expirant dans les `expiry_days` prochains jours."""
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.rename(columns={k: v for k, v in _PEREMPTION_RENAME.items() if k in df.columns})
        cols = [v for v in _PEREMPTION_RENAME.values() if v in df.columns]
        df = df[cols] if cols else df
    return Rapport(
        nom="lots_peremption",
        titre="Rapport Lots en Peremption",
        sous_titre=f"Expiration dans les {expiry_days} prochains jours",
        sections=[(f"Lots en Peremption (< {expiry_days} jours)", df)],
        pdf_par_section=True,
        totaux={"nombre": len(df), **_somme(df, ["Qté Restante"])},
    )


# ---------------------------------------------------------------------------
# Onglet 8 : Consommation par Produit
# ---------------------------------------------------------------------------
def rapport_consommation(data: dict) -> Rapport:
    """Consommation des 6 derniers mois : récapitulatif par famille + détail par article."""
    par_famille = pd.DataFrame(data.get("par_famille") or [])
    sections = [("Recap par Famille", par_famille), ("Detail par Article", pd.DataFrame(data.get("par_article") or []))]
    return Rapport(
        nom="consommation",
        titre="Rapport Consommation par Produit",
        sous_titre=f"6 derniers mois — Généré le {date.today().isoformat()}",
        sections=sections,
        pdf_par_section=True,
        totaux={"familles": len(par_famille), "articles": len(data.get("par_article") or []),
                **_somme(par_famille, ["Qté Totale Consommée"])},
        totaux_sections={label: _somme_nombres(df) for label, df in sections},
    )
