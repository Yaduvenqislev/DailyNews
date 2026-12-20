"""Schémas de données exposés par l'API."""

from pydantic import BaseModel, HttpUrl


class FeedCreate(BaseModel):
    url: HttpUrl
    title: str | None = None
    category: str | None = None


class Feed(BaseModel):
    id: int
    url: str
    title: str | None
    category: str | None
    enabled: bool
    from_config: bool
    last_fetched_at: str | None
    last_error: str | None
    created_at: str


class Article(BaseModel):
    id: int
    feed_id: int
    feed_title: str | None
    feed_category: str | None
    title: str
    link: str | None
    summary: str | None
    image_url: str | None
    published_at: str | None
    has_content: bool = False
    archived: bool = False


class ArchiveState(BaseModel):
    id: int
    archived: bool


class ArticleContent(BaseModel):
    id: int
    content: str | None


class RefreshResult(BaseModel):
    feed_id: int
    title: str
    new_articles: int
    error: str | None
