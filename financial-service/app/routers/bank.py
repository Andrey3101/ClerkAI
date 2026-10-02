import datetime as dt
import logging
import uuid
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.categories import DEFAULT_CATEGORY
from app.db import get_db
from app.models import BankAccount, Transaction
from app.schemas import (
    BankAccountCreate,
    BankAccountOut,
    BankAccountUpdate,
    ImportResult,
    Page,
)
from app.security import CurrentUser, get_current_user
from app.services.bank_parsers import (
    StatementFormatError,
    make_external_id,
    parse_statement,
)
from app.services.npd_alerts import check_npd_limit

router = APIRouter(prefix="/api/bank", tags=["bank"])
logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_ERRORS = 20
LOOKUP_CHUNK = 1000
DUPLICATE_ACCOUNT = "Счёт с таким номером уже добавлен"


async def _get_account(db: AsyncSession, user: CurrentUser, account_id: uuid.UUID) -> BankAccount:
    account = await db.scalar(
        select(BankAccount).where(BankAccount.id == account_id, BankAccount.company_id == user.company_id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Счёт не найден")
    return account


async def _number_taken(
    db: AsyncSession, user: CurrentUser, number: str, exclude_id: uuid.UUID | None = None
) -> bool:
    query = select(BankAccount.id).where(
        BankAccount.company_id == user.company_id, BankAccount.account_number == number
    )
    if exclude_id is not None:
        query = query.where(BankAccount.id != exclude_id)
    return (await db.scalar(query)) is not None


@router.get("/accounts", response_model=Page[BankAccountOut])
async def list_accounts(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    cond = BankAccount.company_id == user.company_id
    total = await db.scalar(select(func.count()).select_from(BankAccount).where(cond)) or 0
    rows = await db.scalars(
        select(BankAccount)
        .where(cond)
        .order_by(BankAccount.created_at)
        .offset((page - 1) * limit)
        .limit(limit)
    )
    return {
        "items": [BankAccountOut.model_validate(a) for a in rows],
        "total": total,
        "page": page,
        "limit": limit,
    }


@router.post("/accounts", response_model=BankAccountOut, status_code=status.HTTP_201_CREATED)
async def create_account(
    body: BankAccountCreate,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BankAccount:
    if await _number_taken(db, user, body.account_number):
        raise HTTPException(status_code=409, detail=DUPLICATE_ACCOUNT)
    account = BankAccount(
        company_id=user.company_id,
        bank_name=body.bank_name.strip(),
        account_number=body.account_number,
        bik=body.bik,
        currency=body.currency,
    )
    db.add(account)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail=DUPLICATE_ACCOUNT) from exc
    await db.refresh(account)
    return account


@router.get("/accounts/{account_id}", response_model=BankAccountOut)
async def get_account(
    account_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BankAccount:
    return await _get_account(db, user, account_id)


@router.put("/accounts/{account_id}", response_model=BankAccountOut)
async def update_account(
    account_id: uuid.UUID,
    body: BankAccountUpdate,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BankAccount:
    account = await _get_account(db, user, account_id)
    changes = body.model_dump(exclude_unset=True)
    for name in ("bank_name", "account_number", "currency"):
        if name in changes and changes[name] is None:
            raise HTTPException(status_code=422, detail=f"Поле {name} не может быть пустым")
    if "bank_name" in changes:
        changes["bank_name"] = changes["bank_name"].strip()
    new_number = changes.get("account_number")
    if (
        new_number
        and new_number != account.account_number
        and await _number_taken(db, user, new_number, exclude_id=account.id)
    ):
        raise HTTPException(status_code=409, detail=DUPLICATE_ACCOUNT)
    for name, value in changes.items():
        setattr(account, name, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail=DUPLICATE_ACCOUNT) from exc
    await db.refresh(account)
    return account


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    account_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Удаляет счёт; импортированные операции остаются (bank_account_id обнуляется внешним ключом)."""
    account = await _get_account(db, user, account_id)
    await db.delete(account)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _limit_errors(errors: list[str]) -> list[str]:
    if len(errors) <= MAX_ERRORS:
        return errors
    hidden = len(errors) - (MAX_ERRORS - 1)
    return [*errors[: MAX_ERRORS - 1], f"…и ещё ошибок: {hidden}"]


@router.post("/accounts/{account_id}/import", response_model=ImportResult)
async def import_statement(
    account_id: uuid.UUID,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ImportResult:
    account = await _get_account(db, user, account_id)
    data = await file.read(MAX_FILE_SIZE + 1)
    if len(data) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Файл выписки больше 5 МБ")
    try:
        parsed = await run_in_threadpool(parse_statement, data, account.account_number)
    except StatementFormatError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    candidates = [(make_external_id(account.id, op), op) for op in parsed.operations]
    known: set[str] = set()
    ids = [external_id for external_id, _ in candidates]
    for start in range(0, len(ids), LOOKUP_CHUNK):
        chunk = ids[start : start + LOOKUP_CHUNK]
        existing = await db.scalars(
            select(Transaction.external_id).where(
                Transaction.company_id == user.company_id, Transaction.external_id.in_(chunk)
            )
        )
        known.update(e for e in existing if e)

    imported = 0
    skipped = parsed.skipped
    income_years: set[int] = set()
    for external_id, op in candidates:
        if external_id in known:
            skipped += 1
            continue
        known.add(external_id)
        db.add(
            Transaction(
                company_id=user.company_id,
                type=op.type,
                amount=op.amount,
                date=op.date,
                category=DEFAULT_CATEGORY[op.type],
                description=op.description,
                counterparty=op.counterparty,
                counterparty_inn=op.counterparty_inn,
                source="bank_import",
                bank_account_id=account.id,
                payer_type=op.payer_type,
                external_id=external_id,
                created_by=user.id,
            )
        )
        imported += 1
        if op.type == "income":
            income_years.add(op.date.year)

    account.last_import_at = dt.datetime.now(dt.timezone.utc)
    if parsed.closing_balance is not None:
        account.balance = parsed.closing_balance
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Эта выписка сейчас импортируется в другом запросе — повторите попытку позже",
        ) from exc

    logger.info(
        "Импорт выписки: компания %s, счёт %s, формат %s, загружено %d, пропущено %d, ошибок %d",
        user.company_id, account.id, parsed.format, imported, skipped, len(parsed.errors),
    )
    if income_years:
        await check_npd_limit(
            db,
            background,
            company_id=user.company_id,
            company_type=user.company_type,
            years=income_years,
            notify_user_id=user.id,
        )
    return ImportResult(imported=imported, skipped=skipped, errors=_limit_errors(parsed.errors))
