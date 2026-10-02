"""Применение миграций при старте контейнера: `python -m app.migrate` (API.md, 12.7).

Если таблицы сервиса уже созданы прежним `create_all`, а `alembic_version` нет —
базовая ревизия помечается применённой (stamp), затем выполняется `upgrade head`.
"""

import asyncio
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import get_settings

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
BASE_REVISION = "0001_initial"
SERVICE_TABLES = frozenset({"transactions", "bank_accounts"})

logger = logging.getLogger("financial-service.migrate")
# env.py перенастраивает логирование из alembic.ini (root = WARNING) — свои сообщения оставляем видимыми.
logger.setLevel(logging.INFO)


async def _existing_tables() -> set[str]:
    engine = create_async_engine(get_settings().database_url)
    try:
        async with engine.connect() as conn:
            names = await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names())
    finally:
        await engine.dispose()
    return set(names)


def main() -> None:
    logging.basicConfig(
        level=get_settings().log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cfg = Config(str(ALEMBIC_INI))
    # Проверка — в отдельном event loop; команды alembic синхронны, env.py сам вызывает asyncio.run.
    tables = asyncio.run(_existing_tables())
    if "alembic_version" not in tables and tables & SERVICE_TABLES:
        logger.info("Схема создана без Alembic: помечаю ревизию %s как применённую", BASE_REVISION)
        command.stamp(cfg, BASE_REVISION)
    command.upgrade(cfg, "head")
    logger.info("Миграции применены")


if __name__ == "__main__":
    main()
