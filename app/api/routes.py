"""Routes de l'API JSON, préfixées par /api."""

from fastapi import APIRouter, HTTPException, Query, status

from app import __version__
from app.models import ArchiveState, Article, ArticleContent, Feed, FeedCreate, RefreshResult
from app.services import feeds as feed_service

router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@router.get("/feeds", response_model=list[Feed])
def get_feeds():
    return feed_service.list_feeds()


@router.post("/feeds", response_model=Feed, status_code=status.HTTP_201_CREATED)
def create_feed(payload: FeedCreate):
    feed = feed_service.add_feed(str(payload.url), payload.title, payload.category)
    if feed is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce flux existe déjà.")
    return feed


@router.delete("/feeds/{feed_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_feed(feed_id: int):
    if not feed_service.delete_feed(feed_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Flux introuvable.")


@router.post("/refresh", response_model=list[RefreshResult])
def refresh():
    """Relit feeds.toml et télécharge tous les flux actifs."""
    return feed_service.refresh_all()


@router.get("/articles", response_model=list[Article])
def get_articles(
    limit: int = Query(50, ge=1, le=500),
    category: str | None = None,
    archived: bool = False,
):
    """Articles des derniers jours (voir retention_days), ou les archives si archived=true."""
    return feed_service.list_articles(limit, category, archived)


@router.put("/articles/{article_id}/archive", response_model=ArchiveState)
def archive_article(article_id: int):
    """Garde l'article indéfiniment (il échappe à la suppression automatique)."""
    if not feed_service.set_archived(article_id, True):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Article introuvable.")
    return {"id": article_id, "archived": True}


@router.delete("/articles/{article_id}/archive", response_model=ArchiveState)
def unarchive_article(article_id: int):
    if not feed_service.set_archived(article_id, False):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Article introuvable.")
    return {"id": article_id, "archived": False}


@router.get("/articles/{article_id}/content", response_model=ArticleContent)
def get_article_content(article_id: int):
    """Texte complet (HTML nettoyé), chargé à l'ouverture de la pop-up."""
    content = feed_service.get_article_content(article_id)
    if content is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Article introuvable.")
    return {"id": article_id, "content": content or None}
