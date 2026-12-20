# Daily News

Application locale qui lit des flux RSS pour construire une page d'actualités du jour,
affichée en maçonnerie avec une image illustrative par article.

## Stack

- **Backend** : Python 3.11+, FastAPI, SQLite (stdlib), feedparser (étape 2)
- **Front** : HTML / CSS / JavaScript vanilla, servi par FastAPI, sans étape de build

## Lancer l'application

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Puis ouvrir http://127.0.0.1:8000. La base `data/daily_news.db` est créée au premier lancement.

Variables d'environnement facultatives : `DAILY_NEWS_PORT`, `DAILY_NEWS_HOST`, `DAILY_NEWS_DB`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Architecture

```
daily-news/
├── run.py                  # Point d'entrée local (uvicorn avec rechargement auto)
├── app/
│   ├── main.py             # App FastAPI : API + fichiers du front
│   ├── config.py           # Chemins, hôte, port
│   ├── db.py               # Connexion SQLite et schéma (feeds, articles)
│   ├── models.py           # Schémas Pydantic de l'API
│   ├── api/routes.py       # Routes /api/*
│   └── services/feeds.py   # Logique flux/articles (collecte RSS à l'étape 2)
├── frontend/
│   ├── index.html
│   ├── css/style.css
│   └── js/{api.js, app.js}
├── data/                   # Base SQLite (ignorée par git)
└── tests/
```

## API

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/health` | État du serveur |
| GET | `/api/feeds` | Liste des flux |
| POST | `/api/feeds` | Ajouter un flux `{ "url": "...", "title": "..." }` |
| DELETE | `/api/feeds/{id}` | Supprimer un flux |
| GET | `/api/articles?limit=50` | Derniers articles |

## Feuille de route

1. ✅ Bases de l'application
2. Collecte des flux RSS (flux par défaut)
3. Premier jet du front (maçonnerie + image illustrative)
4. Fonctionnalités supplémentaires et polissage
