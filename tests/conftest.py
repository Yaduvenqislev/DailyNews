import pytest
from fastapi.testclient import TestClient

from app import config


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Base et feeds.toml temporaires, pas d'accès réseau automatique."""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "FEEDS_FILE", tmp_path / "feeds.toml")
    monkeypatch.setattr(config, "AUTO_REFRESH", False)
    return tmp_path


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c
