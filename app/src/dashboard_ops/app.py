"""
dashboard_ops/app.py — Point d'entrée de l'app Streamlit d'observabilité ETL.
App séparée de dashboard_bi (ITBORD) : outil interne de debug, pas destiné aux clients.

Service systemd SageAgent_dashops (service/SageAgent_dashops) : écoute sur 127.0.0.1:8585, chemin /tech,
en ligne sur https://itbord.ma/tech (nginx/itbord_ma.conf).
Après une modification du code : sudo systemctl restart SageAgent_dashops
"""
import sys
import os

_DASHBOARD_DIR = os.path.dirname(os.path.abspath(__file__))          # .../src/dashboard_ops
_SRC_DIR = os.path.dirname(_DASHBOARD_DIR)                            # .../src
_APP_ROOT = os.path.dirname(_SRC_DIR)                                 # .../app

# Ordre important : DASHBOARD_DIR en dernier inséré donc en tête de sys.path,
# pour que les imports locaux (ops_config, auth, services.*) priment sur tout
# module de même nom éventuellement présent plus haut dans l'arborescence.
for path in (_APP_ROOT, _SRC_DIR, _DASHBOARD_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

import streamlit as st

from ops_config import PAGE_TITLE
from auth import require_auth, logout_button
from components.ui import appliquer_style
from services.system_status import certificat_status, alerte_certificat

st.set_page_config(page_title=PAGE_TITLE, layout="wide", initial_sidebar_state="expanded")
st.logo(os.path.join(_DASHBOARD_DIR, "assets", "logo_tech.svg"), size="large")
appliquer_style()

require_auth()
logout_button()


@st.cache_data(ttl=3600)
def _alerte_certificat():
    return alerte_certificat(certificat_status())


if alerte := _alerte_certificat():   # visible sur toutes les pages ; détail dans « Services & stockage »
    st.sidebar.error(alerte, icon=":material/lock:")

pages = {   # menu de la maquette « ITBORD Tech » : Pilotage, Exploitation, Clients
    "Pilotage": [
        st.Page("views/0_Synthese.py", title="Synthèse", icon=":material/dashboard:", default=True),
        st.Page("views/1_Runs.py", title="Uploads & runs", icon=":material/timeline:"),
        st.Page("views/2_Investigation.py", title="Investigation", icon=":material/search:"),
    ],
    "Exploitation": [
        st.Page("views/4_Services.py", title="Services & stockage", icon=":material/dns:"),
        st.Page("views/5_Acces_API.py", title="Accès API", icon=":material/shield:"),
    ],
    "Clients": [
        st.Page("views/3_Onboarding.py", title="Clients & onboarding", icon=":material/apartment:"),
    ],
}

pg = st.navigation(pages)
pg.run()
