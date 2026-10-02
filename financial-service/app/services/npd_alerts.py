"""Проверка годового лимита НПД после изменения доходов (API.md, 12.3)."""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from collections.abc import Iterable
from decimal import Decimal

from fastapi import BackgroundTasks
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import NpdLimitAlert, Transaction
from app.services.notifications import send_notification
from app.services.npd_limit import build_notice, pick_threshold, reached_thresholds
from app.services.tax import ZERO

SELF_EMPLOYED = "self_employed"

logger = logging.getLogger(__name__)


async def _year_income(db: AsyncSession, company_id: uuid.UUID, year: int) -> Decimal:
    total = await db.scalar(
        select(func.sum(Transaction.amount)).where(
            Transaction.company_id == company_id,
            Transaction.type == "income",
            Transaction.date >= dt.date(year, 1, 1),
            Transaction.date <= dt.date(year, 12, 31),
        )
    )
    return total or ZERO


async def _mark_sent(db: AsyncSession, company_id: uuid.UUID, year: int, threshold: int) -> bool:
    """True — порог отмечен сейчас; False — уведомление уже было (unique-ограничение)."""
    try:
        async with db.begin_nested():
            db.add(NpdLimitAlert(company_id=company_id, year=year, threshold=threshold))
            await db.flush()
    except IntegrityError:
        return False
    return True


async def check_npd_limit(
    db: AsyncSession,
    background: BackgroundTasks,
    *,
    company_id: uuid.UUID,
    company_type: str,
    years: Iterable[int],
    notify_user_id: uuid.UUID,
) -> None:
    """Вызывать после commit операции дохода. Уведомление уходит фоном; ошибки — только в лог."""
    if company_type != SELF_EMPLOYED:
        return
    for year in sorted(set(years)):
        try:
            total = await _year_income(db, company_id, year)
            newly: list[int] = []
            for threshold in reached_thresholds(total):
                if await _mark_sent(db, company_id, year, threshold):
                    newly.append(threshold)
            await db.commit()
        except SQLAlchemyError:
            await db.rollback()
            logger.exception("Проверка лимита НПД: ошибка БД (компания %s, год %s)", company_id, year)
            continue
        top = pick_threshold(newly)
        if top is None:
            continue
        notice = build_notice(top, year, total)
        logger.info("Лимит НПД: компания %s, год %s, порог %s%%", company_id, year, top)
        background.add_task(send_notification, notify_user_id, company_id, notice.title, notice.message)
