"""Разбор банковских выписок (чистые функции, только stdlib).

Поддерживаются:
* формат обмена 1С ClientBankExchange (кодировки utf-8 / windows-1251 / DOS cp866);
* CSV с заголовком ``date;amount;description;counterparty;inn`` (разделитель ``;`` или ``,``),
  сумма со знаком: > 0 — поступление, < 0 — списание.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

HEADER_1C = "1CClientBankExchange"
MAX_AMOUNT = Decimal("999999999999.99")
CSV_COLUMNS = ("date", "amount", "description", "counterparty", "inn")


class StatementFormatError(ValueError):
    """Файл не является выпиской поддерживаемого формата."""


@dataclass(frozen=True)
class ParsedOperation:
    date: dt.date
    type: str  # income | expense
    amount: Decimal  # всегда > 0, 2 знака
    description: str
    counterparty: str | None
    counterparty_inn: str | None
    number: str | None = None

    @property
    def payer_type(self) -> str | None:
        """Для поступлений: ИНН из 10 цифр — организация (legal); 12 цифр — ИП или физлицо, не определить."""
        if self.type == "income" and self.counterparty_inn and len(self.counterparty_inn) == 10:
            return "legal"
        return None


@dataclass
class ParseResult:
    format: str  # "1c" | "csv"
    operations: list[ParsedOperation] = field(default_factory=list)
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    closing_balance: Decimal | None = None


# ---------------------------------------------------------------- общие помощники


def decode_bytes(data: bytes) -> str:
    """utf-8 (с BOM или без) -> DOS (cp866, если 1С-файл явно это указывает) -> cp1251."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    if "Кодировка=DOS".encode("cp866") in data[:4096]:
        return data.decode("cp866", errors="replace")
    return data.decode("cp1251", errors="replace")


def parse_date(value: str) -> dt.date:
    value = value.strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"некорректная дата «{value}»")


def parse_amount(value: str) -> Decimal:
    """'1 234,56' / '1234.56' / '-500' -> Decimal с 2 знаками."""
    cleaned = value.strip().replace(" ", "").replace(" ", "").replace(",", ".")
    if not cleaned:
        raise ValueError("пустая сумма")
    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"некорректная сумма «{value.strip()}»") from exc
    if not amount.is_finite():
        raise ValueError(f"некорректная сумма «{value.strip()}»")
    # Проверка величины до quantize: иначе на огромных числах — InvalidOperation.
    if abs(amount) > MAX_AMOUNT:
        raise ValueError("сумма слишком велика")
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def clean_inn(value: str | None) -> str | None:
    """Оставляет ИНН только если это 10 или 12 цифр (в выписках часто встречается «0»)."""
    if not value:
        return None
    value = value.strip()
    if value.isascii() and value.isdigit() and len(value) in (10, 12) and value.strip("0"):
        return value
    return None


def _clean_text(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    # NUL недопустим в text/varchar PostgreSQL (asyncpg: CharacterNotInRepertoireError → 500)
    value = " ".join(value.replace("\x00", " ").split())
    return value[:limit] or None


def make_external_id(account_id: uuid.UUID, op: ParsedOperation) -> str:
    """Хеш для дедупликации: (счёт, дата, сумма со знаком, номер/назначение, ИНН контрагента)."""
    signed = op.amount if op.type == "income" else -op.amount
    key = "|".join(
        (
            str(account_id),
            op.date.isoformat(),
            f"{signed:.2f}",
            op.number or op.description,
            op.counterparty_inn or "",
        )
    )
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def detect_format(text: str) -> str:
    first_line = text.lstrip("﻿ \t\r\n").split("\n", 1)[0].strip()
    if first_line == HEADER_1C:
        return "1c"
    header = first_line.lower().replace('"', "")
    if header.startswith("date;") or header.startswith("date,"):
        return "csv"
    raise StatementFormatError(
        "Не удалось распознать формат выписки: ожидается файл 1С (первая строка "
        "«1CClientBankExchange») или CSV с заголовком date;amount;description;counterparty;inn"
    )


# ---------------------------------------------------------------- 1С ClientBankExchange


def _parse_kv(line: str) -> tuple[str, str] | None:
    if "=" not in line:
        return None
    key, value = line.split("=", 1)
    return key.strip(), value.strip()


def parse_1c(text: str, account_number: str) -> ParseResult:
    result = ParseResult(format="1c")
    account_number = account_number.strip()
    doc: dict[str, str] | None = None
    doc_line = 0
    acc_section: dict[str, str] | None = None
    best_balance: tuple[dt.date, Decimal] | None = None
    documents_total = 0

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if doc is not None:
            if line == "КонецДокумента":
                documents_total += 1
                _handle_1c_document(doc, doc_line, account_number, result)
                doc = None
                continue
            kv = _parse_kv(line)
            if kv:
                doc[kv[0]] = kv[1]
            continue
        if acc_section is not None:
            if line == "КонецРасчСчет":
                best_balance = _pick_balance(acc_section, account_number, best_balance)
                acc_section = None
                continue
            kv = _parse_kv(line)
            if kv:
                acc_section[kv[0]] = kv[1]
            continue
        if line.startswith("СекцияДокумент"):
            doc = {}
            doc_line = line_no
        elif line == "СекцияРасчСчет":
            acc_section = {}

    if doc is not None:
        result.errors.append(f"Строка {doc_line}: документ не завершён (нет «КонецДокумента»)")
    if documents_total == 0:
        result.errors.append("В файле не найдено ни одного документа (СекцияДокумент)")
    elif not result.operations and result.skipped == documents_total:
        result.errors.append(f"Ни один документ выписки не относится к счёту {account_number}")
    if best_balance is not None:
        result.closing_balance = best_balance[1]
    return result


def _pick_balance(
    section: dict[str, str],
    account_number: str,
    current: tuple[dt.date, Decimal] | None,
) -> tuple[dt.date, Decimal] | None:
    """Конечный остаток из СекцияРасчСчет нашего счёта с самой поздней ДатаКонца."""
    if section.get("РасчСчет", "").strip() != account_number:
        return current
    try:
        balance = parse_amount(section.get("КонечныйОстаток", ""))
    except ValueError:
        return current
    try:
        end = parse_date(section.get("ДатаКонца", ""))
    except ValueError:
        end = dt.date.min  # ДатаКонца отсутствует или некорректна — остаток всё равно учитываем

    if current is None or end >= current[0]:
        return end, balance
    return current


def _handle_1c_document(doc: dict[str, str], line_no: int, account_number: str, result: ParseResult) -> None:
    number = (doc.get("Номер") or "").strip() or None
    label = f"Документ №{number}" if number else "Документ"
    label = f"{label} (строка {line_no})"

    if doc.get("ПолучательСчет", "").strip() == account_number:
        op_type = "income"
        party_name = doc.get("Плательщик1") or doc.get("Плательщик")
        party_inn = doc.get("ПлательщикИНН")
        actual_date = doc.get("ДатаПоступило")
    elif doc.get("ПлательщикСчет", "").strip() == account_number:
        op_type = "expense"
        party_name = doc.get("Получатель1") or doc.get("Получатель")
        party_inn = doc.get("ПолучательИНН")
        actual_date = doc.get("ДатаСписано")
    else:
        result.skipped += 1
        return

    try:
        # Фактическая дата зачисления/списания точнее даты документа; если её нет — «Дата».
        try:
            op_date = parse_date(actual_date) if actual_date else parse_date(doc.get("Дата", ""))
        except ValueError:
            op_date = parse_date(doc.get("Дата", ""))
        amount = parse_amount(doc.get("Сумма", ""))
    except ValueError as exc:
        result.errors.append(f"{label}: {exc}")
        return
    if amount <= 0:
        result.errors.append(f"{label}: сумма должна быть больше нуля")
        return

    result.operations.append(
        ParsedOperation(
            date=op_date,
            type=op_type,
            amount=amount,
            description=_clean_text(doc.get("НазначениеПлатежа"), 1000) or "",
            counterparty=_clean_text(party_name, 255),
            counterparty_inn=clean_inn(party_inn),
            number=number,
        )
    )


# ---------------------------------------------------------------- CSV


def parse_csv(text: str) -> ParseResult:
    result = ParseResult(format="csv")
    lines = text.lstrip("﻿").splitlines()
    if not lines:
        raise StatementFormatError("Пустой CSV-файл")
    delimiter = ";" if ";" in lines[0] else ","
    reader = csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter)
    try:
        return _parse_csv_rows(reader, result)
    except csv.Error as exc:  # например, «field larger than field limit» — иначе 500
        raise StatementFormatError(f"Некорректный CSV: {exc}") from exc


def _parse_csv_rows(reader: Iterator[list[str]], result: ParseResult) -> ParseResult:
    header = [h.strip().lower() for h in next(reader)]
    if "date" not in header or "amount" not in header:
        raise StatementFormatError("В CSV нет обязательных колонок date и amount")
    index = {name: header.index(name) for name in CSV_COLUMNS if name in header}

    def cell(row: list[str], name: str) -> str:
        pos = index.get(name)
        if pos is None or pos >= len(row):
            return ""
        return row[pos].strip()

    for row_no, row in enumerate(reader, start=2):
        if not any(c.strip() for c in row):
            continue
        try:
            op_date = parse_date(cell(row, "date"))
            signed = parse_amount(cell(row, "amount"))
        except ValueError as exc:
            result.errors.append(f"Строка {row_no}: {exc}")
            continue
        if signed == 0:
            result.errors.append(f"Строка {row_no}: нулевая сумма")
            continue
        result.operations.append(
            ParsedOperation(
                date=op_date,
                type="income" if signed > 0 else "expense",
                amount=abs(signed),
                description=_clean_text(cell(row, "description"), 1000) or "",
                counterparty=_clean_text(cell(row, "counterparty"), 255),
                counterparty_inn=clean_inn(cell(row, "inn")),
            )
        )
    return result


# ---------------------------------------------------------------- вход


def parse_statement(data: bytes, account_number: str) -> ParseResult:
    if not data.strip():
        raise StatementFormatError("Файл пуст")
    text = decode_bytes(data)
    fmt = detect_format(text)
    if fmt == "1c":
        return parse_1c(text, account_number)
    return parse_csv(text)
