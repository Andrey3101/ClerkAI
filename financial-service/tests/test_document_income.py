import datetime as dt
import uuid
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas import DocumentIncomeIn
from app.services.document_income import (
    DOCUMENT_CATEGORY,
    document_description,
    document_external_id,
    document_income_fields,
    document_income_new_fields,
    document_locked_fields,
    is_auto_description,
)

COMPANY = uuid.UUID("11111111-1111-1111-1111-111111111111")
DOC = uuid.UUID("22222222-2222-2222-2222-222222222222")
USER = uuid.UUID("33333333-3333-3333-3333-333333333333")


def _body(**overrides):
    data = {
        "company_id": str(COMPANY),
        "company_type": "self_employed",
        "document_id": str(DOC),
        "kind": "act",
        "number": "2026-001",
        "date": "2026-10-01",
        "amount": 15000.5,
        "client_name": "ООО «Ромашка»",
        "client_inn": "7707083893",
        "payer_type": "legal",
        "created_by": str(USER),
    }
    data.update(overrides)
    return DocumentIncomeIn.model_validate(data)


def test_new_fields_mapping():
    fields = document_income_new_fields(_body())
    assert fields == {
        "company_id": COMPANY,
        "type": "income",
        "amount": Decimal("15000.50"),
        "date": dt.date(2026, 10, 1),
        "counterparty": "ООО «Ромашка»",
        "counterparty_inn": "7707083893",
        "payer_type": "legal",
        "source": "document",
        "document_id": DOC,
        "external_id": f"doc:{DOC}",
        "bank_account_id": None,
        "category": DOCUMENT_CATEGORY,
        "description": "Оплата по акту № 2026-001",
        "created_by": USER,
    }
    assert DOCUMENT_CATEGORY == "Оказание услуг"


def test_invoice_description():
    fields = document_income_new_fields(_body(kind="invoice", number="17"))
    assert fields["description"] == "Оплата по счёту № 17"


def test_description_without_number():
    assert document_description("act", "") == "Оплата по акту"
    assert document_description("invoice", None) == "Оплата по счёту"
    assert document_description("act", "  12\n ") == "Оплата по акту № 12"


def test_inn_not_checksum_validated_and_truncated():
    # контрольная сумма неверна — для внутреннего вызова не проверяется
    assert document_income_fields(_body(client_inn="7707083894"))["counterparty_inn"] == "7707083894"
    assert document_income_fields(_body(client_inn="1234567890123456"))["counterparty_inn"] == "123456789012"
    assert document_income_fields(_body(client_inn=""))["counterparty_inn"] is None
    assert document_income_fields(_body(client_inn=None))["counterparty_inn"] is None
    assert document_income_fields(_body(client_inn="   "))["counterparty_inn"] is None


def test_empty_client_name():
    assert document_income_fields(_body(client_name=""))["counterparty"] is None
    assert document_income_fields(_body(client_name="x" * 300))["counterparty"] == "x" * 255


def test_updatable_fields_do_not_touch_user_edits():
    fields = document_income_fields(_body())
    for name in ("category", "description", "npd_receipt", "created_by"):
        assert name not in fields


def test_external_id():
    assert document_external_id(DOC) == "doc:22222222-2222-2222-2222-222222222222"
    assert len(document_external_id(DOC)) <= 64


def test_amount_must_be_positive():
    with pytest.raises(ValidationError):
        _body(amount=0)


def test_is_auto_description():
    assert is_auto_description("")
    assert is_auto_description("Оплата по акту № 1")
    assert is_auto_description("Оплата по счёту № 5")
    assert not is_auto_description("Разработка сайта")


def test_document_locked_fields():
    current = {
        "amount": Decimal("1000.00"),
        "date": dt.date(2026, 10, 1),
        "category": "Оказание услуг",
        "description": "Оплата по акту № 1",
        "npd_receipt": None,
        "counterparty": "ООО «Ромашка»",
    }
    # разрешённые поля
    assert document_locked_fields(current, {"npd_receipt": "200abc", "category": "Прочие доходы"}) == []
    assert document_locked_fields(current, {"description": "Сайт"}) == []
    # неизменённые значения (форма отправлена целиком) — допустимо
    assert document_locked_fields(current, {"amount": Decimal("1000.00"), "date": dt.date(2026, 10, 1)}) == []
    # изменение суммы/даты/контрагента — запрещено
    assert document_locked_fields(current, {"amount": Decimal("999.00")}) == ["amount"]
    assert document_locked_fields(
        current, {"date": dt.date(2026, 10, 2), "counterparty": "ИП Иванов", "npd_receipt": "1"}
    ) == ["counterparty", "date"]
