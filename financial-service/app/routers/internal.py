"""Внутренние эндпоинты (X-Service-Token): доход из документов (12.1) и очистка данных компании (12.5)."""

import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import BankAccount, NpdLimitAlert, Transaction
from app.schemas import DocumentIncomeIn, PurgeIn, PurgeOut, TransactionOut
from app.security import require_service
from app.services.document_income import (
    document_description,
    document_external_id,
    document_income_fields,
    document_income_new_fields,
    is_auto_description,
)
from app.services.npd_alerts import check_npd_limit

router = APIRouter(prefix="/api/internal/finance", tags=["internal"], dependencies=[Depends(require_service)])
logger = logging.getLogger(__name__)


async def _find_document_income(db: AsyncSession, company_id: uuid.UUID, external_id: str) -> Transaction | None:
    return await db.scalar(
        select(Transaction).where(Transaction.company_id == company_id, Transaction.external_id == external_id)
    )


def _apply_document(tx: Transaction, body: DocumentIncomeIn) -> None:
    """Обновляет существующую операцию: поля документа перезаписываются, правки пользователя сохраняются
    (категория, номер чека; описание — если пользователь его менял)."""
    for name, value in document_income_fields(body).items():
        setattr(tx, name, value)
    if is_auto_description(tx.description):
        tx.description = document_description(body.kind, body.number)


@router.put("/document-income", response_model=TransactionOut)
async def upsert_document_income(
    body: DocumentIncomeIn,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> Transaction:
    external_id = document_external_id(body.document_id)
    tx = await _find_document_income(db, body.company_id, external_id)
    if tx is None:
        tx = Transaction(**document_income_new_fields(body))
        db.add(tx)
        try:
            await db.commit()
        except IntegrityError:
            # Параллельный вызов уже создал операцию (unique company_id + external_id) — обновляем её.
            await db.rollback()
            tx = await _find_document_income(db, body.company_id, external_id)
            if tx is None:
                raise HTTPException(status_code=409, detail="Конфликт при сохранении дохода, повторите") from None
            _apply_document(tx, body)
            await db.commit()
    else:
        _apply_document(tx, body)
        await db.commit()
    await db.refresh(tx)
    await check_npd_limit(
        db,
        background,
        company_id=body.company_id,
        company_type=body.company_type,
        years=[tx.date.year],
        notify_user_id=tx.created_by,
    )
    return tx


@router.delete("/document-income/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document_income(
    document_id: uuid.UUID,
    company_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Идемпотентно: нет операции — тоже 204."""
    await db.execute(
        delete(Transaction).where(
            Transaction.company_id == company_id,
            Transaction.external_id == document_external_id(document_id),
        )
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/purge", response_model=PurgeOut)
async def purge_company(body: PurgeIn, db: AsyncSession = Depends(get_db)) -> PurgeOut:
    """Удаляет все данные компании (152-ФЗ). Все данные сервиса привязаны к company_id; user_ids не нужны."""
    deleted = 0
    for model in (Transaction, BankAccount, NpdLimitAlert):
        result = await db.execute(delete(model).where(model.company_id == body.company_id))
        deleted += max(result.rowcount or 0, 0)  # type: ignore[attr-defined]
    await db.commit()
    logger.info("Очистка данных компании %s: удалено записей %d", body.company_id, deleted)
    return PurgeOut(deleted=deleted)
