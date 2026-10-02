import datetime as dt
import uuid
from decimal import Decimal

import pytest

from app.services.bank_parsers import (
    StatementFormatError,
    decode_bytes,
    detect_format,
    make_external_id,
    parse_amount,
    parse_statement,
)

ACC = "40802810900000000001"
OTHER = "40702810100000000777"

ONE_C = f"""1CClientBankExchange
ВерсияФормата=1.03
Кодировка=Windows
Отправитель=Бухгалтерия
ДатаНачала=01.03.2026
ДатаКонца=31.03.2026
РасчСчет={ACC}
СекцияРасчСчет
ДатаНачала=01.03.2026
ДатаКонца=31.03.2026
РасчСчет={ACC}
НачальныйОстаток=1000.00
ВсегоПоступило=15000.50
ВсегоСписано=2500
КонечныйОстаток=13500.50
КонецРасчСчет
СекцияДокумент=Платежное поручение
Номер=15
Дата=03.03.2026
Сумма=15000,50
ПлательщикСчет={OTHER}
Плательщик=ИНН 7707083893 ПАО СБЕРБАНК
ПлательщикИНН=7707083893
Плательщик1=ПАО СБЕРБАНК
ПолучательСчет={ACC}
ДатаПоступило=04.03.2026
Получатель1=ИП Иванов
ПолучательИНН=500100732259
НазначениеПлатежа=Оплата по счёту 7 за услуги. Без НДС
КонецДокумента
СекцияДокумент=Платежное поручение
Номер=3
Дата=05.03.2026
Сумма=2500.00
ПлательщикСчет={ACC}
Плательщик1=ИП Иванов
ПлательщикИНН=500100732259
ПолучательСчет={OTHER}
Получатель=ООО Ромашка
ПолучательИНН=0
НазначениеПлатежа=Аренда за март
КонецДокумента
СекцияДокумент=Платежное поручение
Номер=99
Дата=06.03.2026
Сумма=100.00
ПлательщикСчет=40702810000000000002
ПолучательСчет={OTHER}
КонецДокумента
СекцияДокумент=Платежное поручение
Номер=100
Дата=31.02.2026
Сумма=10.00
ПолучательСчет={ACC}
КонецДокумента
КонецФайла
"""


def test_detect_format():
    assert detect_format(ONE_C) == "1c"
    assert detect_format("﻿date;amount;description\n") == "csv"
    with pytest.raises(StatementFormatError):
        detect_format("hello world")


def test_parse_1c_cp1251():
    result = parse_statement(ONE_C.encode("cp1251"), ACC)
    assert result.format == "1c"
    assert len(result.operations) == 2
    assert result.skipped == 1  # документ по чужому счёту
    assert len(result.errors) == 1 and "31.02.2026" in result.errors[0] and "№100" in result.errors[0]
    assert result.closing_balance == Decimal("13500.50")

    income, expense = result.operations
    assert income.type == "income"
    assert income.amount == Decimal("15000.50")
    assert income.date == dt.date(2026, 3, 4)  # ДатаПоступило приоритетнее даты документа
    assert income.counterparty == "ПАО СБЕРБАНК"
    assert income.counterparty_inn == "7707083893"
    assert income.payer_type == "legal"  # ИНН из 10 цифр
    assert income.number == "15"
    assert income.description.startswith("Оплата по счёту 7")

    assert expense.type == "expense"
    assert expense.amount == Decimal("2500.00")
    assert expense.date == dt.date(2026, 3, 5)
    assert expense.counterparty == "ООО Ромашка"
    assert expense.counterparty_inn is None  # «0» отбрасывается
    assert expense.payer_type is None


def test_parse_1c_utf8_same_result():
    a = parse_statement(ONE_C.encode("utf-8"), ACC)
    b = parse_statement(ONE_C.encode("cp1251"), ACC)
    assert a.operations == b.operations


def test_parse_1c_dos_encoding():
    text = ONE_C.replace("Кодировка=Windows", "Кодировка=DOS")
    result = parse_statement(text.encode("cp866"), ACC)
    assert result.operations[0].counterparty == "ПАО СБЕРБАНК"


def test_parse_1c_foreign_statement_reports_error():
    result = parse_statement(ONE_C.encode("utf-8"), "40817810000000000000")
    assert result.operations == []
    assert result.skipped == 4
    assert result.closing_balance is None
    assert any("не относится к счёту" in e for e in result.errors)


def test_decode_bytes_fallback():
    assert decode_bytes("Привет".encode("cp1251")) == "Привет"
    assert decode_bytes("﻿Привет".encode()) == "Привет"


def test_parse_amount():
    assert parse_amount("1 234,56") == Decimal("1234.56")
    assert parse_amount("-500") == Decimal("-500.00")
    assert parse_amount("10.005") == Decimal("10.01")
    for bad in ("", "abc", "NaN", "Infinity", "1e20", "1e40"):
        with pytest.raises(ValueError):
            parse_amount(bad)


def test_parse_csv_semicolon():
    data = (
        "date;amount;description;counterparty;inn\n"
        "2026-03-01;1500,50;Оплата заказа;Петров П.П.;500100732259\n"
        "02.03.2026;-300;Комиссия банка;Банк;7707083893\n"
        "2026-03-03;abc;Битая строка;;\n"
        "\n"
        "2026-13-01;100;Плохая дата;;\n"
        "2026-03-04;0;Ноль;;\n"
    ).encode("cp1251")
    result = parse_statement(data, ACC)
    assert result.format == "csv"
    assert len(result.operations) == 2
    first, second = result.operations
    assert (first.type, first.amount, first.date) == ("income", Decimal("1500.50"), dt.date(2026, 3, 1))
    assert first.counterparty_inn == "500100732259"
    assert first.payer_type is None  # 12 цифр: ИП или физлицо — не определить
    assert (second.type, second.amount, second.date) == ("expense", Decimal("300.00"), dt.date(2026, 3, 2))
    assert len(result.errors) == 3
    assert result.errors[0].startswith("Строка 4")


def test_parse_csv_comma_and_column_order():
    data = b'amount,date,description\n"1200.00",2026-04-01,"Services, April"\n-50.5,2026-04-02,Fee\n'
    # первая колонка — не date: формат определяется по заголовку
    with pytest.raises(StatementFormatError):
        parse_statement(data, ACC)
    data = b'date,amount,description\n2026-04-01,"1200.00","Services, April"\n2026-04-02,-50.5,Fee\n'
    result = parse_statement(data, ACC)
    assert [op.amount for op in result.operations] == [Decimal("1200.00"), Decimal("50.50")]
    assert result.operations[0].description == "Services, April"
    assert result.errors == []


def test_empty_file():
    with pytest.raises(StatementFormatError):
        parse_statement(b"   \n", ACC)


def test_external_id_stable_and_distinct():
    account_id = uuid.UUID("11111111-1111-1111-1111-111111111111")
    ops = parse_statement(ONE_C.encode("utf-8"), ACC).operations
    again = parse_statement(ONE_C.encode("cp1251"), ACC).operations
    ids = [make_external_id(account_id, op) for op in ops]
    assert ids == [make_external_id(account_id, op) for op in again]
    assert len(set(ids)) == len(ids)
    assert all(len(i) == 64 for i in ids)
    other = uuid.UUID("22222222-2222-2222-2222-222222222222")
    assert make_external_id(other, ops[0]) != ids[0]
