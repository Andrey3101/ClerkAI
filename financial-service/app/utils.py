import datetime as dt
from decimal import ROUND_HALF_UP, Decimal

# Москва — UTC+3 без перехода на летнее время (с 2014 г.); tzdata в образе не требуется.
MSK = dt.timezone(dt.timedelta(hours=3))


def today_msk() -> dt.date:
    return dt.datetime.now(MSK).date()


def money(value: Decimal | None) -> float:
    """Decimal из БД -> float с 2 знаками для ответа API."""
    if value is None:
        return 0.0
    return float(Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
