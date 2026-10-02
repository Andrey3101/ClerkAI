import pytest
from pydantic import ValidationError

from app.schemas import TransactionCreate, TransactionUpdate


def test_receipt_for_income():
    body = TransactionCreate(type="income", amount="1000", npd_receipt="  200abc123d  ")
    assert body.npd_receipt == "200abc123d"


def test_receipt_empty_is_none():
    body = TransactionCreate(type="income", amount="1000", npd_receipt="   ")
    assert body.npd_receipt is None


def test_receipt_for_expense_rejected():
    with pytest.raises(ValidationError, match="только для доходов"):
        TransactionCreate(type="expense", amount="1000", npd_receipt="200abc123d")


def test_expense_without_receipt_ok():
    body = TransactionCreate(type="expense", amount="1000")
    assert body.npd_receipt is None
    body = TransactionCreate(type="expense", amount="1000", npd_receipt="")
    assert body.npd_receipt is None


def test_receipt_too_long():
    with pytest.raises(ValidationError):
        TransactionCreate(type="income", amount="1000", npd_receipt="x" * 65)
    assert TransactionCreate(type="income", amount="1000", npd_receipt="x" * 64).npd_receipt == "x" * 64


def test_update_receipt_with_expense_type_rejected():
    with pytest.raises(ValidationError, match="только для доходов"):
        TransactionUpdate(type="expense", npd_receipt="200abc123d")


def test_update_receipt_without_type_ok():
    # тип не передан — проверка по текущей операции выполняется в роутере
    body = TransactionUpdate(npd_receipt="200abc123d")
    assert body.model_dump(exclude_unset=True) == {"npd_receipt": "200abc123d"}


def test_update_clear_receipt():
    body = TransactionUpdate(type="expense", npd_receipt=None)
    assert body.model_dump(exclude_unset=True) == {"type": "expense", "npd_receipt": None}


def test_public_create_cannot_use_document_source():
    with pytest.raises(ValidationError):
        TransactionCreate(type="income", amount="1000", source="document")
