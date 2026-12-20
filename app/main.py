"""Point d'entrée FastAPI : API + service des fichiers du front."""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

from app import __version__, config
from app.api.routes import router
from app.db import init_db
from app.services import feeds as feed_service

logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
log = logging.getLogger("daily_news")


async def _auto_refresh(minutes: int) -> None:
    """Actualise les flux au démarrage puis toutes les `minutes` minutes."""
    while True:
        try:
            await asyncio.to_thread(feed_service.refresh_all)
        except Exception:
            log.exception("Échec de l'actualisation automatique")
        if minutes <= 0:
            return
        await asyncio.sleep(minutes * 60)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    # Une erreur dans feeds.toml au démarrage est signalée tout de suite.
    settings = feed_service.sync_feeds_from_config()
    task = None
    if config.AUTO_REFRESH:
        task = asyncio.create_task(_auto_refresh(settings.refresh_minutes))
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


class FrontendFiles(StaticFiles):
    """Fichiers du front, revalidés à chaque chargement.

    Sans en-tête Cache-Control, le navigateur peut garder une ancienne version
    de app.js ou style.css après une mise à jour. Avec « no-cache », il
    redemande le fichier à chaque fois et reçoit un 304 s'il n'a pas changé.
    """

    async def get_response(self, path: str, scope: Scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


app = FastAPI(title="Daily News", version=__version__, lifespan=lifespan)
app.include_router(router)
# Monté en dernier pour que /api/* reste prioritaire.
app.mount("/", FrontendFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
