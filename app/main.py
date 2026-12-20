"""Point d'entrée FastAPI : API + service des fichiers du front."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import __version__, config
from app.api.routes import router
from app.db import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Daily News", version=__version__, lifespan=lifespan)
app.include_router(router)
# Monté en dernier pour que /api/* reste prioritaire.
app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
