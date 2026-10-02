"""Преобразование ответа DaData findById/party в формат API (чистые функции)."""

from __future__ import annotations

import datetime as dt
from typing import Any

STATUS_RU = {
    "ACTIVE": "Действующая",
    "LIQUIDATING": "Ликвидируется",
    "LIQUIDATED": "Ликвидирована",
    "BANKRUPT": "Банкротство",
    "REORGANIZING": "В процессе реорганизации",
}
NEW_COMPANY_MONTHS = 6


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def subtract_months(day: dt.date, months: int) -> dt.date:
    total = day.year * 12 + (day.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    # последний день целевого месяца, если исходного числа в нём нет
    for d in (day.day, 30, 29, 28):
        try:
            return dt.date(year, month, d)
        except ValueError:
            continue
    return dt.date(year, month, 28)


def ms_to_date(value: Any) -> dt.date | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        return dt.datetime.fromtimestamp(value / 1000, tz=dt.timezone.utc).date()
    except (OverflowError, OSError, ValueError):
        return None


def map_party(suggestion: dict[str, Any], today: dt.date) -> dict[str, Any]:
    data = _dict(suggestion.get("data"))
    name = _dict(data.get("name"))
    state = _dict(data.get("state"))
    address = _dict(data.get("address"))
    management_raw = _dict(data.get("management"))

    status_code = state.get("status")
    status_ru = STATUS_RU.get(status_code, status_code) if isinstance(status_code, str) else None
    registration_date = ms_to_date(state.get("registration_date"))

    management = None
    if management_raw.get("name"):
        management = {"name": management_raw.get("name"), "post": management_raw.get("post")}

    risk_flags: list[str] = []
    if isinstance(status_code, str) and status_code != "ACTIVE":
        risk_flags.append(f"Организация не действует в обычном режиме: {status_ru}")
    if registration_date is not None and registration_date > subtract_months(today, NEW_COMPANY_MONTHS):
        risk_flags.append(
            f"Зарегистрирована менее {NEW_COMPANY_MONTHS} месяцев назад ({registration_date.strftime('%d.%m.%Y')})"
        )

    return {
        "inn": data.get("inn"),
        "kpp": data.get("kpp"),
        "ogrn": data.get("ogrn"),
        "name": name.get("short_with_opf") or suggestion.get("value"),
        "status": status_ru,
        "address": address.get("value"),
        "registration_date": registration_date,
        "management": management,
        "okved": data.get("okved"),
        "risk_flags": risk_flags,
    }
