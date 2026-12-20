"""Configuration de l'application, surchargeable par variables d'environnement."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = Path(os.environ.get("DAILY_NEWS_DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("DAILY_NEWS_DB", DATA_DIR / "daily_news.db"))

HOST = os.environ.get("DAILY_NEWS_HOST", "127.0.0.1")
PORT = int(os.environ.get("DAILY_NEWS_PORT", "8000"))
