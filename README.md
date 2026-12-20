# Daily News

Application locale qui lit des flux RSS pour construire une page d'actualités du jour,
affichée en maçonnerie avec une image illustrative par article.

## Stack

- **Backend** : Python 3.11+, FastAPI, SQLite (stdlib), feedparser + httpx pour la collecte
- **Front** : HTML / CSS / JavaScript vanilla, servi par FastAPI, sans étape de build

## Lancer l'application

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Puis ouvrir http://127.0.0.1:8000. La base `data/daily_news.db` est créée au premier lancement.

Variables d'environnement facultatives : `DAILY_NEWS_PORT`, `DAILY_NEWS_HOST`, `DAILY_NEWS_DB`,
`DAILY_NEWS_FEEDS_FILE` (autre fichier de flux), `DAILY_NEWS_AUTO_REFRESH=0` (coupe l'actualisation
automatique), `DAILY_NEWS_FETCH_TIMEOUT` (secondes, 15 par défaut).

## Déploiement (Proxmox + Tailscale)

Pour faire tourner l'app en service sur un serveur (LXC Debian) et l'ouvrir depuis le téléphone ou
le laptop via Tailscale : voir [docs/deploiement-proxmox.md](docs/deploiement-proxmox.md). Le script
[`deploy/install.sh`](deploy/install.sh) installe et met à jour l'app. Sur mobile, l'app peut être
ajoutée à l'écran d'accueil (manifest + icône).

## Flux RSS

Les flux se configurent dans [`feeds.toml`](feeds.toml) : titre, URL, thème (`category`) et
`enabled` facultatif. Le fichier est relu au démarrage et à chaque actualisation, sans redémarrage.
Retirer un flux du fichier le supprime de l'application avec ses articles.

Flux par défaut :

| Thème | Sources |
|---|---|
| CyberSécurité | Le Monde Informatique, ZATAZ, IT-Connect, CERT Santé (CVE), BleepingComputer, The Hacker News, CVEFeed (en pause) |
| IA | ActuIA, Journal du Geek – IA, LeBigData |
| Tech | Korben, Siècle Digital |
| Jeux-Vidéos | Gameblog, ActuGaming |
| Ferroviaire | La Vie du Rail, Ville Rail & Transports, Railway-News |
| Musique | Metalorgie, Blabbermouth, Metal Injection |
| Anime | Catsuka, Manga-News, Adala News, Animotaku |

Chaque thème par défaut a sa couleur fixe (`THEME_COLORS` dans `frontend/js/app.js`) ; un thème
ajouté à la main prend une des couleurs restantes.

L'actualisation se fait au démarrage, puis toutes les `refresh_minutes` minutes, ou à la demande
(bouton « Actualiser les flux » ou `POST /api/refresh`). L'image de chaque article est prise, dans
l'ordre, dans `<media:content>`, `<media:thumbnail>`, une `<enclosure>` image, puis la première
`<img>` du contenu.

## Conservation et archives

Les articles de plus de `retention_days` jours (7 par défaut, dans `feeds.toml` ; 0 pour tout
garder) sont supprimés à chaque actualisation, et ne sont pas réimportés s'ils sont encore dans le
flux. Le marque-page d'une carte ou de la pop-up archive un article : il est gardé indéfiniment et
reste visible dans le filtre « Archives ». Retirer une source supprime aussi ses articles archivés.

Sur chaque carte, une petite icône indique si l'article complet se lit dans l'application
(page) ou s'il faut aller sur le site (flèche sortante).

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Architecture

```
daily-news/
├── run.py                  # Point d'entrée local (uvicorn avec rechargement auto)
├── feeds.toml              # Flux RSS configurés
├── app/
│   ├── main.py             # App FastAPI : API + fichiers du front
│   ├── config.py           # Chemins, hôte, port
│   ├── feeds_config.py     # Lecture de feeds.toml
│   ├── db.py               # Connexion SQLite et schéma (feeds, articles)
│   ├── models.py           # Schémas Pydantic de l'API
│   ├── api/routes.py       # Routes /api/*
│   └── services/
│       ├── collector.py    # Téléchargement + parsing d'un flux (image, résumé, date)
│       └── feeds.py        # Flux/articles en base, synchro feeds.toml, actualisation
├── frontend/
│   ├── index.html
│   ├── manifest.json       # Installation sur l'écran d'accueil (PWA)
│   ├── icons/
│   ├── css/style.css
│   └── js/{api.js, app.js}
├── deploy/                 # Service systemd, script d'installation, config d'exemple
├── docs/                   # Guide de déploiement
├── data/                   # Base SQLite (ignorée par git)
└── tests/
```

## API

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/health` | État du serveur |
| GET | `/api/feeds` | Liste des flux |
| POST | `/api/feeds` | Ajouter un flux à la main `{ "url": "...", "title": "...", "category": "..." }` |
| DELETE | `/api/feeds/{id}` | Supprimer un flux |
| POST | `/api/refresh` | Relire `feeds.toml` et télécharger les flux (bilan par flux) |
| GET | `/api/articles?limit=50&category=IA` | Derniers articles, filtrables par thème |
| GET | `/api/articles?archived=true` | Articles archivés |
| PUT / DELETE | `/api/articles/{id}/archive` | Archiver / désarchiver un article |

## Feuille de route

1. ✅ Bases de l'application
2. ✅ Collecte des flux RSS (flux par défaut)
3. Premier jet du front (maçonnerie + image illustrative)
4. Fonctionnalités supplémentaires et polissage
