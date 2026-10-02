import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.db import engine
from app.routers import bank, contractors, finance, internal, tax

settings = get_settings()
logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("financial-service")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Схема БД управляется Alembic: миграции применяются до старта (`python -m app.migrate`).
    if not settings.dadata_api_key:
        logger.warning("DADATA_API_KEY не задан: /api/contractors/check будет отвечать 503")
    logger.info("financial-service запущен")
    yield
    await engine.dispose()


app = FastAPI(title="ClerkAI financial-service", version="2.1.0", lifespan=lifespan)
app.include_router(finance.router)
app.include_router(tax.router)
app.include_router(bank.router)
app.include_router(contractors.router)
app.include_router(internal.router)


@app.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}
