import datetime as dt
from decimal import Decimal

from app.services.tax import (
    IncomeItem,
    calc_npd,
    calc_usn_income,
    calc_usn_income_expense,
    period_bounds,
    shift_weekend,
    tax_calendar,
)

D = Decimal


def _inc(day: str, amount: str, payer: str | None) -> IncomeItem:
    return IncomeItem(dt.date.fromisoformat(day), D(amount), payer)


# ---------------------------------------------------------------- НПД


def test_npd_without_deduction_left():
    result = calc_npd(
        [_inc("2026-01-10", "100000", "individual"), _inc("2026-02-10", "100000", "legal")],
        expenses=D("5000"),
        deduction_used=D("10000"),
    )
    # 4% * 100 000 + 6% * 100 000
    assert result.tax == D("10000")
    assert result.income == D("200000.00")
    assert result.income_individuals == D("100000.00")
    assert result.income_legal == D("100000.00")
    assert result.tax_base == D("200000.00")
    assert result.expenses == D("5000.00")
    assert result.regime == "npd"


def test_npd_full_deduction_applied_partially():
    # 100 000 от физлиц: вычет 1% = 1 000 -> ставка 3%
    result = calc_npd([_inc("2026-03-01", "100000", "individual")], D("0"))
    assert result.tax == D("3000")
    # 100 000 от юрлиц: вычет 2% = 2 000 -> ставка 4%
    result = calc_npd([_inc("2026-03-01", "100000", "legal")], D("0"))
    assert result.tax == D("4000")


def test_npd_deduction_exhausted_by_date_order():
    incomes = [
        # подаём в обратном порядке — расчёт должен отсортировать по дате
        _inc("2026-06-01", "100000", "individual"),
        _inc("2026-01-15", "450000", "legal"),
    ]
    result = calc_npd(incomes, D("0"))
    # 15.01: 450 000 * 2% = 9 000 вычета (остаток 1 000); налог 450 000 * 6% - 9 000 = 18 000
    # 01.06: вычет min(1 000, 1 000) = 1 000; налог 4 000 - 1 000 = 3 000
    assert result.tax == D("21000")
    assert any("остаток вычета: 0,00 ₽" in n for n in result.notes)


def test_npd_deduction_used_in_previous_years():
    result = calc_npd([_inc("2026-01-15", "100000", "individual")], D("0"), deduction_used=D("9500"))
    # доступно 500: 4 000 - 500
    assert result.tax == D("3500")


def test_npd_unknown_payer_counted_as_individual_with_note():
    result = calc_npd([_inc("2026-01-15", "1000", None)], D("0"), deduction_used=D("10000"))
    assert result.tax == D("40")
    assert result.income_individuals == D("1000.00")
    assert any("без указания типа плательщика" in n for n in result.notes)


def test_npd_limit_warning():
    result = calc_npd([_inc("2026-05-05", "2400000.01", "individual")], D("0"))
    assert any("2 400 000" in n for n in result.notes)
    result = calc_npd([_inc("2026-05-05", "2400000", "individual")], D("0"))
    assert not any("лимит НПД" in n for n in result.notes)


def test_npd_rounding_half_up():
    # 12.5 * 4% = 0.5 -> 1 рубль (ROUND_HALF_UP)
    result = calc_npd([_inc("2026-01-01", "12.50", "individual")], D("0"), deduction_used=D("10000"))
    assert result.tax == D("1")


# ---------------------------------------------------------------- УСН


def test_usn_income_6_percent():
    result = calc_usn_income(D("700000"), D("300000"), D("900000"), "ip", annual=True)
    assert result.tax == D("60000")
    assert result.tax_base == D("1000000.00")
    assert result.regime == "usn_income"
    assert any("страховые взносы" in n for n in result.notes)


def test_usn_income_expense_regular():
    result = calc_usn_income_expense(D("1000000"), D("0"), D("600000"), "ooo", annual=True)
    # 15% * 400 000 = 60 000 > 1% * 1 000 000 = 10 000
    assert result.tax == D("60000")
    assert result.tax_base == D("400000.00")


def test_usn_minimal_tax_applied_for_year():
    result = calc_usn_income_expense(D("1000000"), D("0"), D("980000"), "ooo", annual=True)
    # 15% * 20 000 = 3 000 < 1% * 1 000 000 = 10 000
    assert result.tax == D("10000")
    assert any("минимальный налог" in n.lower() for n in result.notes)


def test_usn_minimal_tax_on_loss():
    result = calc_usn_income_expense(D("500000"), D("0"), D("800000"), "ip", annual=True)
    assert result.tax_base == D("0.00")
    assert result.tax == D("5000")
    assert any("убыток" in n for n in result.notes)


def test_usn_minimal_tax_not_applied_for_quarter():
    result = calc_usn_income_expense(D("1000000"), D("0"), D("980000"), "ooo", annual=False)
    assert result.tax == D("3000")


# ---------------------------------------------------------------- период


def test_period_bounds_quarter_is_cumulative():
    period = period_bounds(2026, 2)
    assert period.date_from == dt.date(2026, 1, 1)
    assert period.date_to == dt.date(2026, 6, 30)
    assert not period.annual
    assert period_bounds(2026, 1).date_to == dt.date(2026, 3, 31)
    assert period_bounds(2026, 4).annual
    year = period_bounds(2026, None)
    assert (year.date_from, year.date_to, year.annual) == (dt.date(2026, 1, 1), dt.date(2026, 12, 31), True)


# ---------------------------------------------------------------- календарь


def test_shift_weekend():
    assert shift_weekend(dt.date(2026, 3, 28)) == dt.date(2026, 3, 30)  # суббота -> понедельник
    assert shift_weekend(dt.date(2025, 12, 28)) == dt.date(2025, 12, 29)  # воскресенье -> понедельник
    assert shift_weekend(dt.date(2026, 4, 28)) == dt.date(2026, 4, 28)  # вторник — без переноса


def test_npd_calendar_has_12_items():
    items = tax_calendar(2026, "self_employed")
    assert len(items) == 12
    assert all(i.regime == "npd" for i in items)
    assert items[0].date == dt.date(2026, 3, 2)  # 28.02.2026 — суббота
    assert items[-1].date == dt.date(2027, 1, 28)
    assert all("праздн" in i.description for i in items)


def test_usn_calendar_ooo():
    items = tax_calendar(2026, "ooo")
    dates = {i.title: i.date for i in items}
    declaration = next(d for t, d in dates.items() if t.startswith("Декларация"))
    annual_tax = next(d for t, d in dates.items() if t.startswith("Налог по УСН"))
    assert declaration == dt.date(2027, 3, 25)
    assert annual_tax == dt.date(2027, 3, 29)  # 28.03.2027 — воскресенье
    assert not any(i.regime == "contributions" for i in items)
    assert len(items) == 8


def test_usn_calendar_ip():
    items = tax_calendar(2026, "ip")
    assert len(items) == 10
    contributions = [i for i in items if i.regime == "contributions"]
    assert {i.date for i in contributions} == {dt.date(2026, 12, 28), dt.date(2027, 7, 1)}
    declaration = next(i for i in items if i.title.startswith("Декларация"))
    assert declaration.date == dt.date(2027, 4, 26)  # 25.04.2027 — воскресенье
    assert [i.date for i in items] == sorted(i.date for i in items)
    assert "перенесён" in declaration.description
