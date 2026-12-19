"""Shared fixtures for the tests that need a SEEDED knowledge base (real PostgreSQL).

``seeded_engine``: its own database "krishimitra_test_diagnose" on the DATABASE_URL server,
dropped, recreated, migrated and filled with B's sheets (knowledge/seed.py) once per run.
Start the server first: docker compose up -d
"""

import importlib.util
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import REPO_ROOT, get_settings
from app.db.models import Farmer, Field
from app.db.session import sqlalchemy_url

BACKEND = Path(__file__).resolve().parents[1]
SEEDED_DB = "krishimitra_test_diagnose"


def load_seed_module():
    spec = importlib.util.spec_from_file_location("krishimitra_seed", REPO_ROOT / "knowledge" / "seed.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def seeded_engine() -> Iterator[Engine]:
    admin_url = get_settings().database_url
    server, _, dbname = admin_url.rpartition("/")
    assert dbname != SEEDED_DB, "DATABASE_URL must not point at the test database"
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {SEEDED_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {SEEDED_DB}")
    url = sqlalchemy_url(f"{server}/{SEEDED_DB}")
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "head")

    seed = load_seed_module()
    result = seed.load_and_check()
    assert not result.errors, result.errors
    eng = create_engine(url)
    with Session(eng) as s:
        seed.write(s, result.tables)
        s.commit()
    yield eng
    eng.dispose()


@pytest.fixture
def scope(seeded_engine: Engine):
    """``with scope() as session:`` like app.db.session.get_session, on the test database."""
    factory = sessionmaker(bind=seeded_engine, expire_on_commit=False)

    @contextmanager
    def _scope() -> Iterator[Session]:
        s = factory()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    return _scope


def new_field(
    scope,
    *,
    days_after_sowing: int | None = 40,
    season: str | None = "mundakan",
    variety: str | None = "Uma",
) -> uuid.UUID:
    """A farmer and a field of its own, committed. Each test uses its own field, so tests
    cannot disturb each other's "one open case per field" rule."""
    with scope() as s:
        farmer = Farmer(phone=f"+91{uuid.uuid4().int % 10**10:010d}", district="Palakkad")
        s.add(farmer)
        s.flush()
        sowing = None if days_after_sowing is None else date.today() - timedelta(days=days_after_sowing)
        field = Field(farmer_id=farmer.id, lat=10.5, lon=76.2, area_ha=0.4, variety=variety,
                      sowing_date=sowing, season=season)
        s.add(field)
        s.flush()
        return field.id
