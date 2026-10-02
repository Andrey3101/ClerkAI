import datetime as dt

from app.services.inn import inn_error, is_valid_inn
from app.services.party import map_party, subtract_months


def test_inn_valid():
    assert is_valid_inn("7707083893")  # ПАО Сбербанк
    assert is_valid_inn("7736207543")  # ООО «Яндекс»
    assert is_valid_inn("500100732259")  # 12-значный ИНН


def test_inn_invalid():
    assert inn_error("7707083894") == "Неверная контрольная сумма ИНН"
    assert inn_error("500100732258") == "Неверная контрольная сумма ИНН"
    assert inn_error("12345") is not None
    assert inn_error("77070838a3") is not None
    assert inn_error("0000000000") is not None
    assert inn_error("７７０７０８３８９３") is not None  # полноширинные цифры


def test_subtract_months():
    assert subtract_months(dt.date(2026, 10, 2), 6) == dt.date(2026, 4, 2)
    assert subtract_months(dt.date(2026, 8, 31), 6) == dt.date(2026, 2, 28)
    assert subtract_months(dt.date(2026, 3, 15), 6) == dt.date(2025, 9, 15)


def _ms(day: dt.date) -> int:
    return int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp() * 1000)


def test_map_party_active_old_company():
    suggestion = {
        "value": "ПАО СБЕРБАНК",
        "data": {
            "inn": "7707083893",
            "kpp": "773601001",
            "ogrn": "1027700132195",
            "okved": "64.19",
            "name": {"short_with_opf": "ПАО СБЕРБАНК"},
            "state": {"status": "ACTIVE", "registration_date": _ms(dt.date(1991, 6, 20))},
            "address": {"value": "г Москва, ул Вавилова, д 19"},
            "management": {"name": "Иванов Иван Иванович", "post": "ПРЕЗИДЕНТ"},
        },
    }
    result = map_party(suggestion, dt.date(2026, 10, 2))
    assert result["name"] == "ПАО СБЕРБАНК"
    assert result["status"] == "Действующая"
    assert result["registration_date"] == dt.date(1991, 6, 20)
    assert result["management"] == {"name": "Иванов Иван Иванович", "post": "ПРЕЗИДЕНТ"}
    assert result["risk_flags"] == []


def test_map_party_risky_company():
    suggestion = {
        "value": "ООО РОГА",
        "data": {
            "inn": "7736207543",
            "name": {},
            "state": {"status": "LIQUIDATING", "registration_date": _ms(dt.date(2026, 7, 1))},
            "address": None,
            "management": None,
        },
    }
    result = map_party(suggestion, dt.date(2026, 10, 2))
    assert result["name"] == "ООО РОГА"
    assert result["status"] == "Ликвидируется"
    assert result["address"] is None
    assert result["management"] is None
    assert len(result["risk_flags"]) == 2
