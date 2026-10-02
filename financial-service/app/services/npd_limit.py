"""Годовой лимит дохода самозанятого (НПД, 422-ФЗ): пороги уведомлений (чистые функции)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal

from app.services.tax import NPD_YEAR_LIMIT, fmt_rub

# Пороги в процентах от годового лимита, по возрастанию.
NPD_THRESHOLDS: tuple[int, ...] = (80, 100)


@dataclass(frozen=True)
class LimitNotice:
    threshold: int
    title: str
    message: str


def threshold_amount(threshold: int, limit: Decimal = NPD_YEAR_LIMIT) -> Decimal:
    return limit * threshold / 100


def reached_thresholds(total: Decimal, limit: Decimal = NPD_YEAR_LIMIT) -> list[int]:
    """Пороги (в %), которые достигнуты суммой доходов года: 80% → 1 920 000 ₽, 100% → 2 400 000 ₽."""
    return [t for t in NPD_THRESHOLDS if total >= threshold_amount(t, limit)]


def pick_threshold(newly_reached: Iterable[int]) -> int | None:
    """Из впервые достигнутых порогов уведомляем только о старшем (один доход может перешагнуть оба)."""
    values = list(newly_reached)
    return max(values) if values else None


def build_notice(threshold: int, year: int, total: Decimal, limit: Decimal = NPD_YEAR_LIMIT) -> LimitNotice:
    percent = int((total * 100 / limit).to_integral_value(rounding=ROUND_FLOOR)) if limit > 0 else 0
    if threshold >= 100:
        return LimitNotice(
            threshold=threshold,
            title="Превышен годовой лимит дохода самозанятого",
            message=(
                f"Доход за {year} год — {fmt_rub(total)}: достигнут лимит НПД {fmt_rub(limit)}. "
                "С превышения лимита право на налог на профессиональный доход утрачивается. "
                "Чтобы не перейти на общую систему налогообложения, в течение 20 календарных дней "
                "зарегистрируйтесь как ИП и подайте уведомление о переходе на УСН."
            ),
        )
    return LimitNotice(
        threshold=threshold,
        title=f"Доход приближается к лимиту НПД ({threshold}%)",
        message=(
            f"Доход за {year} год — {fmt_rub(total)}, это {percent}% годового лимита "
            f"{fmt_rub(limit)} для самозанятых. Заранее продумайте переход на другой режим "
            "(ИП на УСН), если доход продолжит расти."
        ),
    )
