"""Налоговые расчёты и налоговый календарь (чистые функции, только stdlib).

Все суммы — Decimal. Налог округляется до рубля (ROUND_HALF_UP),
прочие суммы — до копеек.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
KOPECK = Decimal("0.01")
RUBLE = Decimal("1")

# НПД (422-ФЗ)
NPD_RATE_INDIVIDUAL = Decimal("0.04")
NPD_RATE_LEGAL = Decimal("0.06")
NPD_DEDUCTION_TOTAL = Decimal("10000")
NPD_DEDUCTION_RATE_INDIVIDUAL = Decimal("0.01")  # 4% -> 3%
NPD_DEDUCTION_RATE_LEGAL = Decimal("0.02")  # 6% -> 4%
NPD_YEAR_LIMIT = Decimal("2400000")

# УСН
USN_INCOME_RATE = Decimal("0.06")
USN_IE_RATE = Decimal("0.15")
USN_MIN_TAX_RATE = Decimal("0.01")

REGIME_NPD = "npd"
REGIME_USN_INCOME = "usn_income"
REGIME_USN_INCOME_EXPENSE = "usn_income_expense"

MONTHS_NOMINATIVE = (
    "январь", "февраль", "март", "апрель", "май", "июнь",
    "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
)
HOLIDAYS_NOTE = "Перенос сроков с праздничных дней не учитывается — сверьтесь с производственным календарём."


def q2(value: Decimal) -> Decimal:
    return value.quantize(KOPECK, rounding=ROUND_HALF_UP)


def round_rub(value: Decimal) -> Decimal:
    return value.quantize(RUBLE, rounding=ROUND_HALF_UP)


def fmt_rub(value: Decimal) -> str:
    """12345.6 -> '12 345,60 ₽'."""
    return f"{q2(value):,.2f}".replace(",", " ").replace(".", ",") + " ₽"


def fmt_date(value: dt.date) -> str:
    return value.strftime("%d.%m.%Y")


# ---------------------------------------------------------------- период


@dataclass(frozen=True)
class Period:
    date_from: dt.date
    date_to: dt.date
    label: str
    annual: bool


def quarter_end(year: int, quarter: int) -> dt.date:
    month = quarter * 3
    if month == 12:
        return dt.date(year, 12, 31)
    return dt.date(year, month + 1, 1) - dt.timedelta(days=1)


def period_bounds(year: int, quarter: int | None) -> Period:
    """Квартал — нарастающим итогом с начала года по конец квартала; без квартала — год."""
    start = dt.date(year, 1, 1)
    if quarter is None:
        return Period(start, dt.date(year, 12, 31), f"{year} год", True)
    if quarter not in (1, 2, 3, 4):
        raise ValueError("Квартал должен быть от 1 до 4")
    end = quarter_end(year, quarter)
    label = f"{quarter} квартал {year} г. (нарастающим итогом с {fmt_date(start)} по {fmt_date(end)})"
    return Period(start, end, label, quarter == 4)


# ---------------------------------------------------------------- расчёт


@dataclass(frozen=True)
class IncomeItem:
    date: dt.date
    amount: Decimal
    payer_type: str | None  # "individual" | "legal" | None


@dataclass
class TaxResult:
    regime: str
    income: Decimal
    income_individuals: Decimal
    income_legal: Decimal
    expenses: Decimal
    tax_base: Decimal
    tax: Decimal  # округлён до рубля
    rate_description: str
    notes: list[str] = field(default_factory=list)


def calc_npd(
    incomes: Iterable[IncomeItem],
    expenses: Decimal,
    deduction_used: Decimal = ZERO,
) -> TaxResult:
    """НПД: 4% с доходов от физлиц, 6% от юрлиц/ИП.

    Налоговый вычет 10 000 ₽ (ст. 12 422-ФЗ) уменьшает ставку на 1 п.п. (4% -> 3%)
    и на 2 п.п. (6% -> 4%) до его исчерпания. Вычет расходуется нарастающим итогом
    по поступлениям в порядке дат. Доход без payer_type считается доходом от физлица.
    """
    used_before = min(max(deduction_used, ZERO), NPD_DEDUCTION_TOTAL)
    remaining = NPD_DEDUCTION_TOTAL - used_before
    start_remaining = remaining

    tax = ZERO
    income_ind = ZERO
    income_leg = ZERO
    unknown_count = 0
    unknown_sum = ZERO

    for item in sorted(incomes, key=lambda i: i.date):
        amount = item.amount
        if item.payer_type == "legal":
            rate, deduction_rate = NPD_RATE_LEGAL, NPD_DEDUCTION_RATE_LEGAL
            income_leg += amount
        else:
            rate, deduction_rate = NPD_RATE_INDIVIDUAL, NPD_DEDUCTION_RATE_INDIVIDUAL
            income_ind += amount
            if item.payer_type is None:
                unknown_count += 1
                unknown_sum += amount
        deduction = min(amount * deduction_rate, remaining)
        remaining -= deduction
        tax += amount * rate - deduction

    income = income_ind + income_leg
    applied = start_remaining - remaining
    notes: list[str] = []
    if unknown_count:
        notes.append(
            f"{unknown_count} поступл. без указания типа плательщика на сумму {fmt_rub(unknown_sum)} "
            "учтены как доходы от физических лиц (ставка 4%). Укажите payer_type = legal "
            "для поступлений от организаций и ИП — для них ставка 6%."
        )
    notes.append(
        "Налоговый вычет 10 000 ₽ (ст. 12 422-ФЗ) предоставляется однократно; сервис не знает, "
        "использовался ли он ранее — если вычет уже расходовался, укажите израсходованную сумму в налоговом калькуляторе (блок «По моим данным»). "
        f"Ранее израсходовано: {fmt_rub(used_before)}, применено в расчёте: {fmt_rub(applied)}, "
        f"остаток вычета: {fmt_rub(remaining)}."
    )
    if income > NPD_YEAR_LIMIT:
        notes.append(
            f"Доход с начала года ({fmt_rub(income)}) превышает лимит НПД 2 400 000 ₽: "
            "право на применение НПД утрачивается, доходы сверх лимита НПД не облагаются — "
            "проверьте необходимость перехода на другой режим налогообложения."
        )
    notes.append(
        "Налог по НПД начисляется ежемесячно в приложении «Мой налог»; расчёт оценочный и строится "
        "по операциям, внесённым в сервис. Расходы на налог не влияют."
    )
    return TaxResult(
        regime=REGIME_NPD,
        income=q2(income),
        income_individuals=q2(income_ind),
        income_legal=q2(income_leg),
        expenses=q2(expenses),
        tax_base=q2(income),
        tax=round_rub(tax),
        rate_description=(
            "НПД: 4% с доходов от физлиц, 6% — от организаций и ИП; налоговый вычет 10 000 ₽ "
            "снижает ставки до 3% и 4% до его исчерпания"
        ),
        notes=notes,
    )


def _usn_common_notes(annual: bool) -> list[str]:
    notes: list[str] = []
    if not annual:
        notes.append(
            "Сумма рассчитана нарастающим итогом с начала года; к уплате за отчётный период — "
            "разница с авансовыми платежами за предыдущие периоды."
        )
    notes.append("Пониженные региональные ставки УСН не учитываются.")
    return notes


def calc_usn_income(
    income_individuals: Decimal,
    income_legal: Decimal,
    expenses: Decimal,
    company_type: str,
    annual: bool,
) -> TaxResult:
    """УСН «Доходы»: 6% от доходов, без уменьшения на страховые взносы."""
    income = income_individuals + income_legal
    tax = income * USN_INCOME_RATE
    notes = _usn_common_notes(annual)
    if company_type == "ip":
        notes.append(
            "ИП вправе уменьшить налог на уплаченные страховые взносы (без работников — до 100%, "
            "с работниками — не более чем на 50%); сервис этого не учитывает."
        )
    else:
        notes.append(
            "Налог можно уменьшить на страховые взносы и пособия по временной нетрудоспособности "
            "за работников (не более чем на 50%); сервис этого не учитывает."
        )
    notes.append("На УСН «Доходы» расходы налоговую базу не уменьшают.")
    return TaxResult(
        regime=REGIME_USN_INCOME,
        income=q2(income),
        income_individuals=q2(income_individuals),
        income_legal=q2(income_legal),
        expenses=q2(expenses),
        tax_base=q2(income),
        tax=round_rub(tax),
        rate_description="УСН «Доходы»: 6% от суммы доходов",
        notes=notes,
    )


def calc_usn_income_expense(
    income_individuals: Decimal,
    income_legal: Decimal,
    expenses: Decimal,
    company_type: str,
    annual: bool,
) -> TaxResult:
    """УСН «Доходы минус расходы»: 15% от разницы, по итогам года — не меньше 1% от доходов."""
    income = income_individuals + income_legal
    difference = income - expenses
    base = max(difference, ZERO)
    regular_tax = base * USN_IE_RATE
    notes = _usn_common_notes(annual)
    tax = regular_tax
    if annual:
        min_tax = income * USN_MIN_TAX_RATE
        if min_tax > regular_tax:
            tax = min_tax
            notes.append(
                f"Применён минимальный налог 1% от доходов ({fmt_rub(round_rub(min_tax))}), так как он "
                f"больше налога по ставке 15% ({fmt_rub(round_rub(regular_tax))})."
            )
    else:
        notes.append("Минимальный налог (1% от доходов) рассчитывается только по итогам года.")
    if difference < ZERO:
        notes.append(f"Расходы превышают доходы: убыток за период {fmt_rub(-difference)}.")
    if company_type == "ip":
        notes.append(
            "Страховые взносы ИП «за себя» на этом объекте включаются в расходы — "
            "внесите их в сервис как расход, чтобы они учитывались."
        )
    notes.append(
        "Учтены все расходы, внесённые в сервис; на УСН принимаются только оплаченные и подтверждённые "
        "расходы из перечня ст. 346.16 НК РФ — проверьте их состав."
    )
    return TaxResult(
        regime=REGIME_USN_INCOME_EXPENSE,
        income=q2(income),
        income_individuals=q2(income_individuals),
        income_legal=q2(income_legal),
        expenses=q2(expenses),
        tax_base=q2(base),
        tax=round_rub(tax),
        rate_description=(
            "УСН «Доходы минус расходы»: 15% от разницы доходов и расходов, "
            "по итогам года — не меньше минимального налога 1% от доходов"
        ),
        notes=notes,
    )


# ---------------------------------------------------------------- календарь


@dataclass(frozen=True)
class CalendarItem:
    date: dt.date
    title: str
    description: str
    regime: str


def shift_weekend(day: dt.date) -> dt.date:
    """Срок, выпавший на субботу/воскресенье, переносится на понедельник (праздники не учитываются)."""
    weekday = day.weekday()
    if weekday == 5:
        return day + dt.timedelta(days=2)
    if weekday == 6:
        return day + dt.timedelta(days=1)
    return day


def _item(day: dt.date, title: str, description: str, regime: str) -> CalendarItem:
    actual = shift_weekend(day)
    parts = [description]
    if actual != day:
        parts.append(f"Срок перенесён с {fmt_date(day)} (выходной день).")
    parts.append(HOLIDAYS_NOTE)
    return CalendarItem(actual, title, " ".join(parts), regime)


def _npd_calendar(year: int) -> list[CalendarItem]:
    items: list[CalendarItem] = []
    for month in range(1, 13):
        due = dt.date(year + 1, 1, 28) if month == 12 else dt.date(year, month + 1, 28)
        items.append(
            _item(
                due,
                f"Уплата НПД за {MONTHS_NOMINATIVE[month - 1]} {year} г.",
                "Сумма налога начисляется в приложении «Мой налог» не позднее 12-го числа следующего месяца; "
                "если она меньше 100 ₽, переносится на следующий месяц.",
                "npd",
            )
        )
    return items


def _usn_calendar(year: int, company_type: str) -> list[CalendarItem]:
    is_ip = company_type == "ip"
    items: list[CalendarItem] = []
    periods = ((4, "1 квартал"), (7, "полугодие"), (10, "9 месяцев"))
    for month, name in periods:
        items.append(
            _item(
                dt.date(year, month, 25),
                f"Уведомление об исчисленных авансовых платежах по УСН за {name} {year} г.",
                "Подаётся в налоговую, чтобы распределить единый налоговый платёж.",
                "usn",
            )
        )
        items.append(
            _item(
                dt.date(year, month, 28),
                f"Авансовый платёж по УСН за {name} {year} г.",
                "Уплачивается единым налоговым платежом (ЕНП).",
                "usn",
            )
        )
    declaration_day = dt.date(year + 1, 4, 25) if is_ip else dt.date(year + 1, 3, 25)
    items.append(
        _item(
            declaration_day,
            f"Декларация по УСН за {year} г.",
            "Срок для ИП — 25 апреля, для организаций — 25 марта следующего года.",
            "usn",
        )
    )
    tax_day = dt.date(year + 1, 4, 28) if is_ip else dt.date(year + 1, 3, 28)
    items.append(
        _item(
            tax_day,
            f"Налог по УСН за {year} г.",
            "Срок для ИП — 28 апреля, для организаций — 28 марта следующего года.",
            "usn",
        )
    )
    if is_ip:
        items.append(
            _item(
                dt.date(year, 12, 28),
                f"Фиксированные страховые взносы ИП за {year} г.",
                "Взносы «за себя» в фиксированном размере.",
                "contributions",
            )
        )
        items.append(
            _item(
                dt.date(year + 1, 7, 1),
                f"Страховые взносы ИП 1% с дохода свыше 300 000 ₽ за {year} г.",
                "Дополнительный взнос с дохода, превышающего 300 000 ₽ за год.",
                "contributions",
            )
        )
    return items


def tax_calendar(year: int, company_type: str) -> list[CalendarItem]:
    if company_type == "self_employed":
        items = _npd_calendar(year)
    elif company_type in ("ip", "ooo"):
        items = _usn_calendar(year, company_type)
    else:
        raise ValueError(f"Неизвестный тип компании: {company_type}")
    return sorted(items, key=lambda i: i.date)
