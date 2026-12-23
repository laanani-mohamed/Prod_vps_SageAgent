import sys
from pathlib import Path

# Mêmes chemins d'import que l'API (uvicorn --app-dir src) et la config (app/config)
APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP / "src"), str(APP)]
