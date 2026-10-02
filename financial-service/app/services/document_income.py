"""Доход из оплаченного акта/счёта documents-service (API.md, 12.1): маппинг в поля операции."""

from __future__ import annotations

import uuid
from typing import Any

from app.schemas import DocumentIncomeIn

DOCUMENT_CATEGORY = "Оказание услуг"
DOCUMENT_SOURCE = "document"
DESCRIPTION_PREFIXES = ("Оплата по акту", "Оплата по счёту")
# У операций из документов пользователь меняет только эти поля; остальным управляет документ.
DOCUMENT_EDITABLE_FIELDS = frozenset({"npd_receipt", "category", "description"})


def document_external_id(document_id: uuid.UUID) -> str:
    return f"doc:{document_id}"


def _clean(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    # NUL недопустим в text/varchar PostgreSQL.
    value = " ".join(value.replace("\x00", " ").split())
    return value[:limit] or None


def document_description(kind: str, number: str | None) -> str:
    prefix = "Оплата по акту" if kind == "act" else "Оплата по счёту"
    number = _clean(number, 100)
    return f"{prefix} № {number}" if number else prefix


def is_auto_description(description: str) -> bool:
    """Описание сгенерировано синхронизацией (а не изменено пользователем)."""
    return not description or description.startswith(DESCRIPTION_PREFIXES)


def document_income_fields(body: DocumentIncomeIn) -> dict[str, Any]:
    """Поля операции, которыми управляет документ (перезаписываются при каждой синхронизации).

    ИНН клиента не проверяется по контрольной сумме (внутренний вызов): только обрезается до 12 символов.
    """
    return {
        "company_id": body.company_id,
        "type": "income",
        "amount": body.amount,
        "date": body.date,
        "counterparty": _clean(body.client_name, 255),
        "counterparty_inn": _clean(body.client_inn, 12),
        "payer_type": body.payer_type,
        "source": DOCUMENT_SOURCE,
        "document_id": body.document_id,
        "external_id": document_external_id(body.document_id),
        "bank_account_id": None,
    }


def document_income_new_fields(body: DocumentIncomeIn) -> dict[str, Any]:
    """Поля новой операции: управляемые документом + редактируемые пользователем значения по умолчанию."""
    return {
        **document_income_fields(body),
        "category": DOCUMENT_CATEGORY,
        "description": document_description(body.kind, body.number),
        "created_by": body.created_by,
    }


def document_locked_fields(current: dict[str, Any], changes: dict[str, Any]) -> list[str]:
    """Поля вне DOCUMENT_EDITABLE_FIELDS, значение которых реально меняется (публичный PUT → 409).

    Повторная отправка неизменённых значений (форма целиком) допустима.
    """
    return sorted(
        name
        for name, value in changes.items()
        if name not in DOCUMENT_EDITABLE_FIELDS and current.get(name) != value
    )
