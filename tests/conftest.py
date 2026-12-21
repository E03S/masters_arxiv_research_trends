from pathlib import Path
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from app.main import create_app
from app.database import get_engine


@pytest.fixture
def client(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("JWT_SECRET", "test-only-key-" + "x" * 40)
    monkeypatch.setenv("APP_USERNAME", "test-user")
    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TOKEN_MINUTES", "60")
    monkeypatch.setenv("DATASET_VERSION", "test-fixture")
    (tmp_path / "papers_meta.csv").write_text(
        "id,published,primary_category,citation_count,source\n"
        "001,2020-01-01,cs.CV,4,core\n"
        "002,2021-01-01,cs.CV,8,core\n"
        "003,2021-01-01,cs.LG,2,core\n"
        "004,2019-01-01,cs.CV,100,snowball\n", encoding="utf-8")
    (tmp_path / "edges.csv").write_text("src,dst\n002,001\n003,001\n001,004\n002,001\n", encoding="utf-8")
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    with TestClient(create_app()) as c:
        yield c
    get_engine(url).dispose()
