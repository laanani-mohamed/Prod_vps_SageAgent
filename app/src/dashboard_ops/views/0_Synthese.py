"""Page 0 — Synthèse (poste de pilotage, maquette « ITBORD Tech ») : ce qui est à traiter, indicateurs de la période,
uploads par jour, état des services et du disque, fraîcheur des données de chaque client."""
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.formatting import fmt_taille
from components.ui import COULEUR_ECHEC, COULEUR_SUCCES, cartes_a_traiter, puce
from services.clients_etat import etat_clients, fraicheur
from services.log_reader import list_clients
from services.run_volumes import daily_summary
from services.system_status import (alerte_certificat, certificat_status, disk_usage, list_services, problemes_purge,
                                    purge_status, storage_folders)

maintenant = datetime.now(timezone.utc)
aujourd_hui = date.today()

# --- En-tête et filtres ------------------------------------------------------
col_titre, col_client, col_periode = st.columns([2, 1, 1.4], vertical_alignment="bottom")
with col_titre:
    st.title("Synthèse")
    st.caption(f"{aujourd_hui:%d/%m/%Y} · actualisé à {datetime.now():%H:%M}")
with col_client:
    client = st.selectbox("Client", ["Tous"] + list_clients())
with col_periode:
    periode = st.segmented_control("Période", ["7 jours", "30 jours", "90 jours", "Personnalisée"], default="30 jours")
periode = periode or "30 jours"
if periode == "Personnalisée":
    choix = st.date_input("Du / au", value=(aujourd_hui - timedelta(days=29), aujourd_hui), max_value=aujourd_hui)
    if not isinstance(choix, tuple) or len(choix) != 2:
        st.info("Choisissez une date de début et une date de fin.")
        st.stop()
    date_from, date_to = choix
else:
    date_from, date_to = aujourd_hui - timedelta(days=int(periode.split()[0]) - 1), aujourd_hui


@st.cache_data(ttl=60)
def _uploads(date_from: str, date_to: str, client):
    return daily_summary(date_from, date_to, client)


@st.cache_data(ttl=60)
def _exploitation():
    folders = storage_folders()
    return list_services(), certificat_status(), folders, disk_usage(), problemes_purge(folders, purge_status())


@st.cache_data(ttl=60)
def _clients():
    return etat_clients()


rows = _uploads(date_from.isoformat(), date_to.isoformat(), None if client == "Tous" else client)
services, cert, folders, disk, purge_ko = _exploitation()
clients = _clients()
df = pd.DataFrame(rows, columns=["date", "client", "succes", "echecs", "en_cours", "taille"])
par_client = df.assign(cle=df["client"].str.lower()).groupby("cle")[["succes", "echecs"]].sum()

# --- À traiter ---------------------------------------------------------------
alertes = []
archives = next((f for f in folders if f["dossier"] == "archives"), None)
if purge_ko:
    alertes.append({"ton": "critique", "etiquette": "Critique · stockage", "titre": "La purge des archives ne fonctionne pas",
                    "texte": purge_ko[0].replace("`", "")[:1].upper() + purge_ko[0].replace("`", "")[1:]
                             + (f" (+ {len(purge_ko) - 1} autre{'s' if len(purge_ko) > 2 else ''} problème{'s' if len(purge_ko) > 2 else ''})" if len(purge_ko) > 1 else "")
                             + (f". Archives : {fmt_taille(archives['taille'])}" if archives else "")
                             + ". Détail dans « Services & stockage »."})
if alerte := alerte_certificat(cert):
    alertes.append({"ton": "critique", "etiquette": "Critique · HTTPS", "titre": "Certificat HTTPS", "texte": alerte})
for s in services:
    if not s["actif"]:
        alertes.append({"ton": "critique", "etiquette": "Critique · service", "titre": f"{s['service']} est arrêté",
                        "texte": s["description"] or "Voir « Services & stockage »."})
for cle, ligne in par_client[par_client["echecs"] > 0].iterrows():
    dernier = df[(df["client"].str.lower() == cle) & (df["echecs"] > 0)]["date"].max()
    n = int(ligne["echecs"])
    alertes.append({"ton": "attention", "etiquette": "À suivre · upload", "titre": f"{cle.upper()} : {n} échec{'s' if n > 1 else ''} d'upload",
                    "texte": f"Dernier le {pd.to_datetime(dernier):%d/%m}. Détail dans « Uploads & runs »."})
for c in clients:
    libelle, ton = fraicheur(c["derniere_ingestion"], c["donnees"], maintenant)
    if ton == "attention":
        alertes.append({"ton": "attention", "etiquette": "À suivre · client", "titre": f"{c['client']} : {libelle.lower()}",
                        "texte": "Aucune donnée dans son schéma." if not c["donnees"] else
                                 f"Dernière ingestion réussie le {c['derniere_ingestion']:%d/%m/%Y}."})

st.subheader(f"À traiter · {len(alertes)}" if alertes else "À traiter")
if alertes:
    cartes_a_traiter(alertes)
else:
    st.success("Rien à traiter : services actifs, purge planifiée, aucun échec sur la période.")

# --- Indicateurs -------------------------------------------------------------
succes, echecs = int(df["succes"].sum()), int(df["echecs"].sum())
total = succes + echecs + int(df["en_cours"].sum())
actifs = sum(s["actif"] for s in services)
jours_cert = (cert["expire_le"] - maintenant).days if cert["expire_le"] else None
k1, k2, k3, k4 = st.columns(4)
with k1.container(border=True, key="carte_k1"):
    st.metric(f"Uploads · {periode.lower()}", total)
    st.caption(f"{succes} réussis · {echecs} échecs")
with k2.container(border=True, key="carte_k2"):
    st.metric("Taux de succès", f"{succes / total * 100:.0f} %" if total else "—")
    st.progress(succes / total if total else 0.0)
with k3.container(border=True, key="carte_k3"):
    st.metric("Services", f"{actifs} / {len(services)}")
    st.caption("Tous actifs" if actifs == len(services) else "Au moins un service arrêté")
with k4.container(border=True, key="carte_k4"):
    st.metric("Certificat HTTPS", f"{jours_cert} j" if jours_cert is not None else "—")
    st.caption(f"Expire le {cert['expire_le']:%d/%m/%Y}" if cert["expire_le"] else "Date d'expiration inconnue")

# --- Uploads par jour + services ---------------------------------------------
g_col, s_col = st.columns([2, 1])
with g_col.container(border=True, key="carte_uploads"):
    st.markdown("**Uploads par jour**")
    if df.empty:
        st.info("Aucun upload sur cette période.")
    else:
        jours = pd.date_range(date_from, date_to, freq="D").strftime("%Y-%m-%d")
        par_jour = df.groupby("date")[["succes", "echecs"]].sum().reindex(jours, fill_value=0)
        x = pd.to_datetime(par_jour.index)
        fig = go.Figure()
        fig.add_trace(go.Bar(x=x, y=par_jour["succes"], name="Réussis", marker_color=COULEUR_SUCCES,
                             hovertemplate="%{x|%d/%m/%Y} — Réussis : %{y}<extra></extra>"))
        fig.add_trace(go.Bar(x=x, y=par_jour["echecs"], name="Échecs", marker_color=COULEUR_ECHEC,
                             hovertemplate="%{x|%d/%m/%Y} — Échecs : %{y}<extra></extra>"))
        fig.update_layout(barmode="stack", bargap=0.35, height=300, margin=dict(t=10, b=10, l=10, r=10),
                          legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0), hovermode="closest",
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        fig.update_traces(marker_line_width=0)
        fig.update_xaxes(tickformat="%d/%m", showgrid=False)
        fig.update_yaxes(rangemode="tozero", tickformat="d", gridcolor="rgba(128,128,128,0.15)", zeroline=False)
        st.plotly_chart(fig, width="stretch", theme="streamlit")
        st.caption(f"Volume déposé sur la période : {fmt_taille(int(df['taille'].sum()))}")
with s_col.container(border=True, key="carte_services"):
    st.markdown("**Services**")
    st.html("".join(
        f'<div style="display:flex;align-items:center;gap:10px;font-size:14px;margin:6px 0">'
        f'<span style="width:8px;height:8px;border-radius:999px;background:{COULEUR_SUCCES if s["actif"] else COULEUR_ECHEC}"></span>'
        f'<span style="flex:1">{s["service"].removesuffix(".service")}</span>{puce("Actif" if s["actif"] else "Arrêté", "ok" if s["actif"] else "critique")}</div>'
        for s in services))
    st.markdown(f"**Disque** · {fmt_taille(disk['utilise'])} / {fmt_taille(disk['total'])}")
    st.progress(disk["utilise"] / disk["total"])
    st.caption(" · ".join(f"{f['dossier']} {fmt_taille(f['taille'])}" for f in folders if f["taille"]))

# --- Clients -----------------------------------------------------------------
with st.container(border=True, key="carte_clients"):
    st.markdown("**Clients**")
    tableau = []
    for c in clients:
        libelle, _ = fraicheur(c["derniere_ingestion"], c["donnees"], maintenant)
        p = par_client.loc[c["client"].lower()] if c["client"].lower() in par_client.index else None
        tableau.append({
            "Client": c["client"],
            "Dernière ingestion": c["derniere_ingestion"].strftime("%d/%m/%Y %H:%M") if c["derniere_ingestion"] else "—",
            "Uploads (période)": int(p["succes"] + p["echecs"]) if p is not None else 0,
            "Échecs (période)": int(p["echecs"]) if p is not None else 0,
            "Fraîcheur des données": libelle,
        })
    st.dataframe(pd.DataFrame(tableau), width="stretch", hide_index=True)

if not df.empty:
    with st.expander("Détail par jour" + ("" if client == "Tous" else f" — {client}")):
        detail = df.sort_values(["date", "client"], ascending=[False, True]).rename(columns={
            "date": "Date", "client": "Client", "succes": "Succès", "echecs": "Échecs", "en_cours": "En cours",
        })
        detail["Taille déposée"] = detail.pop("taille").map(fmt_taille)
        st.dataframe(detail, width="stretch", hide_index=True)
