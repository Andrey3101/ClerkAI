import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import case, func, literal_column, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.categories import DEFAULT_CATEGORY, EXPENSE_CATEGORIES, INCOME_CATEGORIES
from app.db import get_db
from app.models import Transaction
from app.schemas import (
    CategoriesOut,
    CategoryAmount,
    MonthAmount,
    Page,
    SummaryOut,
    TransactionCreate,
    TransactionOut,
    TransactionType,
    TransactionUpdate,
)
from app.security import CurrentUser, get_current_user
from app.utils import money, today_msk

router = APIRouter(prefix="/api/finance", tags=["finance"])

NOT_NULL_FIELDS = ("type", "amount", "date", "category", "description")


def _like_pattern(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _check_range(date_from: dt.date | None, date_to: dt.date | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=400, detail="Дата начала периода позже даты окончания")


async def _get_transaction(db: AsyncSession, user: CurrentUser, transaction_id: uuid.UUID) -> Transaction:
    tx = await db.scalar(
        select(Transaction).where(
            Transaction.id == transaction_id, Transaction.company_id == user.company_id
        )
    )
    if tx is None:
        raise HTTPException(status_code=404, detail="Операция не найдена")
    return tx


@router.get("/transactions", response_model=Page[TransactionOut])
async def list_transactions(
    type_: TransactionType | None = Query(None, alias="type"),
    category: str | None = Query(None, max_length=100),
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    search: str | None = Query(None, max_length=200),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _check_range(date_from, date_to)
    conds: list[Any] = [Transaction.company_id == user.company_id]
    if type_:
        conds.append(Transaction.type == type_)
    if category:
        conds.append(Transaction.category == category)
    if date_from:
        conds.append(Transaction.date >= date_from)
    if date_to:
        conds.append(Transaction.date <= date_to)
    if search and search.strip():
        pattern = _like_pattern(search.strip())
        conds.append(
            or_(
                Transaction.description.ilike(pattern, escape="\\"),
                Transaction.counterparty.ilike(pattern, escape="\\"),
                Transaction.counterparty_inn.ilike(pattern, escape="\\"),
                Transaction.category.ilike(pattern, escape="\\"),
            )
        )

    total = await db.scalar(select(func.count()).select_from(Transaction).where(*conds)) or 0
    rows = await db.scalars(
        select(Transaction)
        .where(*conds)
        .order_by(Transaction.date.desc(), Transaction.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )
    return {
        "items": [TransactionOut.model_validate(tx) for tx in rows],
        "total": total,
        "page": page,
        "limit": limit,
    }


@router.post("/transactions", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    body: TransactionCreate,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Transaction:
    category = (body.category or "").strip() or DEFAULT_CATEGORY[body.type]
    tx = Transaction(
        company_id=user.company_id,
        type=body.type,
        amount=body.amount,
        date=body.date or today_msk(),
        category=category,
        description=body.description.strip(),
        counterparty=(body.counterparty or "").strip() or None,
        counterparty_inn=body.counterparty_inn,
        client_id=body.client_id,
        source=body.source,
        payer_type=body.payer_type if body.type == "income" else None,
        created_by=user.id,
    )
    db.add(tx)
    await db.commit()
    await db.refresh(tx)
    return tx


@router.get("/transactions/{transaction_id}", response_model=TransactionOut)
async def get_transaction(
    transaction_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Transaction:
    return await _get_transaction(db, user, transaction_id)


@router.put("/transactions/{transaction_id}", response_model=TransactionOut)
async def update_transaction(
    transaction_id: uuid.UUID,
    body: TransactionUpdate,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Transaction:
    tx = await _get_transaction(db, user, transaction_id)
    changes = body.model_dump(exclude_unset=True)
    for name in NOT_NULL_FIELDS:
        if name in changes and changes[name] is None:
            raise HTTPException(status_code=422, detail=f"Поле {name} не может быть пустым")
    if "category" in changes:
        changes["category"] = changes["category"].strip() or DEFAULT_CATEGORY[changes.get("type", tx.type)]
    if "description" in changes:
        changes["description"] = changes["description"].strip()
    if "counterparty" in changes:
        changes["counterparty"] = (changes["counterparty"] or "").strip() or None
    for name, value in changes.items():
        setattr(tx, name, value)
    if tx.type != "income":
        tx.payer_type = None
    await db.commit()
    await db.refresh(tx)
    return tx


@router.delete("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    transaction_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    tx = await _get_transaction(db, user, transaction_id)
    await db.delete(tx)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/summary", response_model=SummaryOut)
async def summary(
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SummaryOut:
    _check_range(date_from, date_to)
    conds: list[Any] = [Transaction.company_id == user.company_id]
    if date_from:
        conds.append(Transaction.date >= date_from)
    if date_to:
        conds.append(Transaction.date <= date_to)

    totals = {
        row.type: row.total
        for row in await db.execute(
            select(Transaction.type, func.sum(Transaction.amount).label("total"))
            .where(*conds)
            .group_by(Transaction.type)
        )
    }
    income = totals.get("income") or Decimal("0")
    expense = totals.get("expense") or Decimal("0")

    cat_total = func.sum(Transaction.amount).label("total")
    by_category = [
        CategoryAmount(category=row.category, type=row.type, amount=money(row.total))
        for row in await db.execute(
            select(Transaction.category, Transaction.type, cat_total)
            .where(*conds)
            .group_by(Transaction.category, Transaction.type)
            .order_by(Transaction.type, cat_total.desc())
        )
    ]

    # Формат передаётся литералом, чтобы выражение в SELECT и GROUP BY совпадало текстуально
    # (с двумя bind-параметрами PostgreSQL не считает их одинаковыми).
    month = func.to_char(Transaction.date, literal_column("'YYYY-MM'"))
    month_income = func.sum(case((Transaction.type == "income", Transaction.amount), else_=0))
    month_expense = func.sum(case((Transaction.type == "expense", Transaction.amount), else_=0))
    by_month = [
        MonthAmount(month=row.month, income=money(row.income), expense=money(row.expense))
        for row in await db.execute(
            select(
                month.label("month"),
                month_income.label("income"),
                month_expense.label("expense"),
            )
            .where(*conds)
            .group_by(month)
            .order_by(month)
        )
    ]

    return SummaryOut(
        income=money(income),
        expense=money(expense),
        profit=money(income - expense),
        by_category=by_category,
        by_month=by_month,
    )


@router.get("/categories", response_model=CategoriesOut, dependencies=[Depends(get_current_user)])
async def categories() -> CategoriesOut:
    return CategoriesOut(income=list(INCOME_CATEGORIES), expense=list(EXPENSE_CATEGORIES))
