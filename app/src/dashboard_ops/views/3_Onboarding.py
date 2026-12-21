"""Page 3 — Onboarding client (schéma PostgreSQL, SFTP, utilisateur API, registre)."""
import pandas as pd
import streamlit as st

from components.ui import checklist
from services.onboarding import (
    append_client_to_registry,
    changer_etat,
    changer_mot_de_passe,
    collaborateurs_sage,
    create_client_schema,
    create_db_user,
    enregistrer_compte_csv,
    etat_onboarding,
    is_sftp_provisioned,
    lister_comptes,
    login_invalide,
    mots_de_passe_connus,
    mot_de_passe_invalide,
    next_available_port,
    provision_sftp,
    read_clients_registry,
    sous_domaines,
)

st.title("Clients & onboarding")
registry = read_clients_registry()

# ── Fiche client : où en est son onboarding (maquette « ITBORD Tech ») ────────
st.subheader("Fiche client")
fiche = st.selectbox("Client", [e["key"] for e in registry], index=None, placeholder="Choisir un client…",
                     key="fiche_client")
if fiche:
    entree = next(e for e in registry if e["key"] == fiche)
    etapes = etat_onboarding(entree)
    faites = sum(e["etat"] == "ok" for e in etapes)
    with st.container(border=True, key="carte_fiche"):
        nom, avancement = st.columns([3, 1], vertical_alignment="center")
        sd = sous_domaines().get(entree.get("shema", ""))
        nom.markdown(f"### {fiche.upper()}")
        nom.caption(f"Schéma `{entree.get('shema')}` · " + (f"https://{sd}.itbord.ma" if sd else "pas de sous-domaine")
                    + f" · SFTP `{fiche}`")
        avancement.markdown(f"**Onboarding** · {faites} / {len(etapes)}")
        avancement.progress(faites / len(etapes))
        checklist(etapes)

st.divider()

# ── Section A — Clients existants ────────────────────────────────────────────
st.subheader("Clients existants")

if not registry:
    st.warning("Aucun client trouvé dans data_Client/reference/auth.json.")
else:
    rows = [
        {
            "Client": entry["key"],
            "Login": entry.get("login"),
            "Schema": entry.get("shema"),
            "Rôle": entry.get("role"),
            "Port": entry.get("port"),
            "SFTP provisionné ?": "Oui" if is_sftp_provisioned(entry["key"]) else "Non",
        }
        for entry in registry
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

# ── Section A bis — Comptes de connexion (auth.users) ────────────────────────
st.subheader("Comptes de connexion")
st.caption("Profils qui se connectent à la plateforme, sur l'adresse de leur client. La base ne garde que l'empreinte "
           "des mots de passe : seuls ceux connus ailleurs (auth.json, fichier des comptes) et encore valides s'affichent.")
comptes = pd.DataFrame(lister_comptes())
if comptes.empty:
    st.info("Aucun compte dans auth.users.")
else:
    filtre = st.selectbox("Client", ["Tous"] + sorted(comptes["Client"].unique()), key="comptes_client")
    vue = comptes if filtre == "Tous" else comptes[comptes["Client"] == filtre]
    voir = st.toggle("Afficher les mots de passe", key="comptes_mdp",
                     help="Seulement ceux encore valides, connus par le registre auth.json ou le fichier des comptes.")
    if voir:
        vue = vue.assign(**{"Mot de passe": vue["Identifiant"].map(mots_de_passe_connus()).fillna("inconnu")})
    mdp = ["Mot de passe"] if voir else []
    directeurs = vue[vue["Profil"] != "collaborateur"]   # directeurs (et comptes internes sans co_no)
    collaborateurs = vue[vue["Profil"] == "collaborateur"]
    st.markdown(f"**Directeurs** · {len(directeurs)}")
    st.dataframe(directeurs[["Client", "Adresse", "Identifiant", *mdp, "Actif"]], width="stretch", hide_index=True)
    st.markdown(f"**Collaborateurs** · {len(collaborateurs)}")
    st.dataframe(collaborateurs[["Client", "N° Sage", "Collaborateur Sage", "Identifiant", *mdp, "Actif"]], width="stretch", hide_index=True)

st.divider()

# ── Section B — Créer le schéma d'un client ──────────────────────────────────
st.subheader("Créer le schéma d'un client")
st.caption("Crée le schéma PostgreSQL et ses 11 tables Sage vides (utils/migrations/create_client_schema.sql).")

with st.form("schema_form"):
    new_schema = st.text_input("Nom du schéma", placeholder="ex: nouveauclient")
    schema_submitted = st.form_submit_button("Créer", type="primary")

if schema_submitted:
    with st.spinner(f"Création du schéma '{new_schema.strip().lower()}'..."):
        schema_ok, schema_message = create_client_schema(new_schema)
    (st.success if schema_ok else st.error)(schema_message)

st.divider()

# ── Section C — Ajouter un nouveau client ────────────────────────────────────
st.subheader("Ajouter un nouveau client")

with st.form("onboarding_form"):
    col1, col2 = st.columns(2)
    with col1:
        client_name = st.text_input("Nom du client (identifiant)", placeholder="ex: nouveauclient")
        login = st.text_input("Login", placeholder="pré-rempli à partir du nom si laissé vide")
        schema = st.text_input("Schema DB", placeholder="pré-rempli à partir du nom si laissé vide")
    with col2:
        manual_password = st.text_input("Mot de passe SFTP", type="password")
        default_port = next_available_port(registry)
        port = st.number_input("Port Streamlit dédié", min_value=1024, max_value=65535, value=default_port, step=1)
        profil = st.selectbox(
            "Profil API", ["directeur"], disabled=True,
            help="Compte principal du client. Les collaborateurs se créent dans « Créer un profil ».",
        )

    submitted = st.form_submit_button("Provisionner", type="primary")

if submitted:
    if not client_name.strip():
        st.error("Le nom du client est obligatoire.")
        st.stop()

    key = client_name.strip().upper()
    login = (login or client_name).strip().upper()
    schema = (schema or client_name).strip().lower()
    roles_list = [profil]
    password = manual_password

    if not password:
        st.error("Le mot de passe est obligatoire.")
        st.stop()
    # Avant le SFTP : sftp_onboard.sh réinitialise le mot de passe d'un compte existant
    if key in {entry["key"].upper() for entry in registry}:
        st.error(f"Le client '{key}' existe déjà. Pour lui ajouter un utilisateur, utiliser « Créer un profil ».")
        st.stop()

    # 1. Provisioning SFTP (sudo, script existant)
    with st.spinner(f"Provisioning SFTP pour '{client_name}'..."):
        sftp_ok, sftp_output = provision_sftp(client_name.strip(), password)

    if sftp_ok:
        st.success("Compte SFTP provisionné.")
    else:
        st.error("Échec du provisioning SFTP — voir la sortie ci-dessous.")
    with st.expander("Sortie de sftp_onboard.sh"):
        st.code(sftp_output or "(aucune sortie)")

    # 2. Utilisateur API (auth.users)
    db_ok, db_message = create_db_user(login, password, [schema], roles_list)
    (st.success if db_ok else st.error)(db_message)

    # 3. Registre auth.json
    if sftp_ok and db_ok:
        append_client_to_registry(key, login, schema, roles_list[0], int(port), password)
        enregistrer_compte_csv(login, password)   # ligne du compte dans le fichier des accès (~/comptes_itbord.csv)
        st.success(f"Client '{key}' ajouté à data_Client/reference/auth.json.")
        st.info(
            f"Pour activer son sous-domaine, suivre les étapes 2 à 4 de "
            f"docs/nginx/2st_implementation/README.md avec le port **{int(port)}**."
        )
        st.rerun()
    else:
        st.warning("Le registre auth.json n'a pas été mis à jour car au moins une étape a échoué.")

st.divider()

# ── Section D — Créer un profil ──────────────────────────────────────────────
st.subheader("Créer un profil")
st.caption("Ajoute un utilisateur API (directeur ou collaborateur) à un client existant : "
           "ni compte SFTP, ni modification du registre auth.json.")
if "profil_cree" in st.session_state:   # récapitulatif du profil créé, affiché après le rechargement de la page
    st.success(st.session_state.pop("profil_cree"))

clients_par_nom = {entry["key"]: entry for entry in registry}
nom_client = st.selectbox("Nom du client", list(clients_par_nom), index=None, placeholder="Choisir un client…",
                          key="profil_client")

if nom_client:
    profil_schema = clients_par_nom[nom_client].get("shema", "")
    sd = sous_domaines().get(profil_schema)
    adresse = f"https://{sd}.itbord.ma" if sd else "https://itbord.ma"
    if not sd:
        st.warning(f"Ce client n'a pas d'espace dans src/front/lib/espaces.ts : son sous-domaine renvoie 404 et ses "
                   f"comptes ne peuvent se connecter que sur https://itbord.ma. Ajouter son espace (DOCUMENTATION.md, "
                   f"« Ajouter un nouveau client », étape 4), puis rebuild et redémarrage du front.")
    collaborateurs = collaborateurs_sage(profil_schema)
    libelles = {c["co_no"]: f'{c["co_no"]} — {c["nom"]}' + (f' (déjà : {c["login"]})' if c["login"] else "")
                for c in collaborateurs}

    with st.form("profil_form"):
        col1, col2 = st.columns(2)
        with col1:
            profil_login = st.text_input("Login", placeholder="ex: M.AMANOU")
            profil_password = st.text_input("Mot de passe", type="password",
                                            help="8 caractères minimum, dont une majuscule et un chiffre.")
            profil_confirmation = st.text_input("Confirmer le mot de passe", type="password")
        with col2:
            st.text_input("Schema DB", value=profil_schema, disabled=True, key=f"profil_schema_{nom_client}")
            profil_role = st.selectbox(
                "Profil API", ["directeur", "collaborateur"],
                help="directeur : accès complet. collaborateur : uniquement ses propres chiffres.",
            )
            profil_co_no = st.selectbox(
                "Collaborateur Sage", list(libelles), index=None, format_func=libelles.get,
                placeholder="Choisir un commercial…" if libelles else "Aucun commercial : fichiers pas encore déposés",
                disabled=not libelles, key=f"profil_co_no_{nom_client}",
                help="Obligatoire pour un collaborateur (fiche F_COLLABORATEUR du client). Ignoré pour un directeur.",
            )
        profil_submitted = st.form_submit_button("Créer le profil", type="primary")

    if profil_submitted:
        login = profil_login.strip()
        co_no = profil_co_no if profil_role == "collaborateur" else None
        motif = (login_invalide(login) or mot_de_passe_invalide(profil_password)
                 or ("Les deux mots de passe ne correspondent pas." if profil_password != profil_confirmation else None))
        if not motif and profil_role == "collaborateur":
            deja = next((c["login"] for c in collaborateurs if c["co_no"] == co_no and c["login"]), None)
            if not collaborateurs:
                motif = (f"{profil_schema}.f_collaborateur est vide : le client n'a pas encore déposé ses fichiers. "
                         f"Un collaborateur ne peut être rattaché qu'après le premier dépôt.")
            elif co_no is None:
                motif = "Choisir le collaborateur Sage auquel rattacher ce profil."
            elif deja:
                motif = (f"Le collaborateur {co_no} a déjà un compte : « {deja} ». "
                         f"Pour changer son mot de passe, utiliser « Gérer un compte » ci-dessous.")
        if motif:
            st.error(motif)
        else:
            profil_ok, profil_message = create_db_user(login, profil_password, [profil_schema], [profil_role], co_no)
            if profil_ok:
                enregistrer_compte_csv(login, profil_password)   # fichier des accès tenu à jour
                st.session_state["profil_cree"] = (
                    f"Profil {profil_role} « {login} » créé pour {nom_client}. Connexion : {adresse}, identifiant "
                    f"« {login} » ; mot de passe enregistré dans ~/comptes_itbord.csv (« Afficher les mots de passe »).")
                st.rerun()   # rafraîchit « Comptes de connexion »
            st.error(profil_message)

st.divider()

# ── Section E — Gérer un compte ──────────────────────────────────────────────
st.subheader("Gérer un compte")
st.caption("Changer le mot de passe d'un compte, ou le désactiver / le réactiver. Un compte désactivé ne peut plus se "
           "connecter ; une session déjà ouverte s'arrête au plus tard 30 minutes après (fin du jeton d'accès).")
if "compte_modifie" in st.session_state:
    st.success(st.session_state.pop("compte_modifie"))

etats = {c["Identifiant"]: c for c in lister_comptes()}
identifiant = st.selectbox(
    "Compte", list(etats), index=None, placeholder="Choisir un compte…", key="gerer_compte",
    format_func=lambda u: f'{u} — {etats[u]["Client"]} · {etats[u]["Profil"]}'
                          + ("" if etats[u]["Actif"] == "✅" else " · désactivé"),
)

if identifiant:
    actif = etats[identifiant]["Actif"] == "✅"
    col1, col2 = st.columns(2)
    with col1:
        with st.form("mdp_form", clear_on_submit=True):
            nouveau = st.text_input("Nouveau mot de passe", type="password",
                                    help="8 caractères minimum, dont une majuscule et un chiffre.")
            confirmation = st.text_input("Confirmer le mot de passe", type="password")
            mdp_submitted = st.form_submit_button("Changer le mot de passe", type="primary")
        if mdp_submitted:
            motif = (mot_de_passe_invalide(nouveau)
                     or ("Les deux mots de passe ne correspondent pas." if nouveau != confirmation else None))
            if motif:
                st.error(motif)
            else:
                changer_mot_de_passe(identifiant, nouveau)
                st.session_state["compte_modifie"] = (
                    f"Mot de passe de « {identifiant} » changé et enregistré dans ~/comptes_itbord.csv. "
                    f"Une session déjà ouverte n'est pas coupée.")
                st.rerun()
    with col2:
        st.markdown(f"État : **{'actif' if actif else 'désactivé'}**")
        if st.button("Désactiver le compte" if actif else "Réactiver le compte", key="etat_compte"):
            changer_etat(identifiant, not actif)
            st.session_state["compte_modifie"] = f"Compte « {identifiant} » {'désactivé' if actif else 'réactivé'}."
            st.rerun()
