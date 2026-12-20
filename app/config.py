"""Configuration de l'application, surchargeable par variables d'environnement."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = Path(os.environ.get("DAILY_NEWS_DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("DAILY_NEWS_DB", DATA_DIR / "daily_news.db"))

# Fichier de configuration des flux RSS.
FEEDS_FILE = Path(os.environ.get("DAILY_NEWS_FEEDS_FILE", BASE_DIR / "feeds.toml"))
# Mettre à 0 pour couper l'actualisation automatique (au démarrage et périodique).
AUTO_REFRESH = os.environ.get("DAILY_NEWS_AUTO_REFRESH", "1") != "0"
# Délai maximal pour télécharger un flux, en secondes.
FETCH_TIMEOUT = float(os.environ.get("DAILY_NEWS_FETCH_TIMEOUT", "15"))

HOST = os.environ.get("DAILY_NEWS_HOST", "127.0.0.1")
PORT = int(os.environ.get("DAILY_NEWS_PORT", "8000"))
