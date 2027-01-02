"""Krishimitra Crop Health Agent API (skeleton)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI

from app.api import answer, diagnose, errors, followup, plan, stub
from app.config import get_settings
from app.ml.classifier import get_classifier
from app.plans.provider import get_plan_provider

# Without this, Python hides our INFO messages (such as the classifier's energy score).
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Code before "yield" runs once, when the server starts."""
    get_classifier()
    get_plan_provider()  # a wrong PLAN_PROVIDER stops the server now, not at the first plan
    yield


app = FastAPI(title="Krishimitra Crop Health Agent", lifespan=lifespan)
# The contract's endpoints. For now they return openapi.yaml's examples (see app/api/stub.py).
app.include_router(diagnose.router)  # real (A6)
app.include_router(answer.router)  # real (Day 11): answer + get case; must come BEFORE the stub
app.include_router(plan.router)  # real; PLAN_PROVIDER picks stub or generator
app.include_router(followup.router)  # real (Day 14): follow-up check-in
app.include_router(stub.router)
errors.install(app)


def database_is_up() -> bool:
    try:
        with psycopg.connect(get_settings().database_url, connect_timeout=2) as conn:
            conn.execute("SELECT 1")
    except psycopg.Error:
        logger.warning("Database check failed", exc_info=True)
        return False
    return True


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "db": "ok" if database_is_up() else "down"}
