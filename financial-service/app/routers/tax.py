from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import Transaction
from app.schemas import TaxCalendarItem, TaxCalendarOut, TaxEstimateOut
from app.security import CurrentUser, get_current_user
from app.services.tax import (
    ZERO,
    IncomeItem,
    calc_npd,
    calc_usn_income,
    calc_usn_income_expense,
    period_bounds,
    tax_calendar,
)
from app.utils import money, today_msk

router = APIRouter(prefix="/api/tax", tags=["tax"])

SUPPORTED_COMPANY_TYPES = ("self_employed", "ip", "ooo")


def _check_company_type(user: CurrentUser) -> None:
    if user.company_type not in SUPPORTED_COMPANY_TYPES:
        raise HTTPException(status_code=400, detail="Неизвестный тип компании в токене")


@router.get("/estimate", response_model=TaxEstimateOut)
async def estimate(
    year: int | None = Query(None, ge=2019, le=2100),
    quarter: int | None = Query(None, ge=1, le=4),
    # Расширения контракта:
    regime: Literal["usn_income", "usn_income_expense"] = Query(
        "usn_income", description="Объект УСН (для ip/ooo); для самозанятых игнорируется"
    ),
    deduction_used: float = Query(
        0, ge=0, le=10000, description="НПД: сколько налогового вычета израсходовано в прошлые годы, ₽"
    ),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaxEstimateOut:
    _check_company_type(user)
    period = period_bounds(year or today_msk().year, quarter)
    conds: list[Any] = [
        Transaction.company_id == user.company_id,
        Transaction.date >= period.date_from,
        Transaction.date <= period.date_to,
    ]

    expenses = (
        await db.scalar(select(func.sum(Transaction.amount)).where(*conds, Transaction.type == "expense"))
        or ZERO
    )

    if user.company_type == "self_employed":
        rows = await db.execute(
            select(Transaction.date, Transaction.amount, Transaction.payer_type)
            .where(*conds, Transaction.type == "income")
            .order_by(Transaction.date, Transaction.created_at)
        )
        incomes = [IncomeItem(row.date, row.amount, row.payer_type) for row in rows]
        result = calc_npd(incomes, expenses, Decimal(str(deduction_used)))
    else:
        income_ind = ZERO
        income_leg = ZERO
        rows = await db.execute(
            select(Transaction.payer_type, func.sum(Transaction.amount).label("total"))
            .where(*conds, Transaction.type == "income")
            .group_by(Transaction.payer_type)
        )
        for row in rows:
            if row.payer_type == "legal":
                income_leg += row.total or ZERO
            else:
                income_ind += row.total or ZERO
        calc = calc_usn_income_expense if regime == "usn_income_expense" else calc_usn_income
        result = calc(income_ind, income_leg, expenses, user.company_type, period.annual)

    return TaxEstimateOut(
        regime=result.regime,
        period=period.label,
        income=money(result.income),
        income_individuals=money(result.income_individuals),
        income_legal=money(result.income_legal),
        expenses=money(result.expenses),
        tax_base=money(result.tax_base),
        tax=money(result.tax),
        rate_description=result.rate_description,
        notes=result.notes,
    )


@router.get("/calendar", response_model=TaxCalendarOut)
async def calendar(
    year: int | None = Query(None, ge=2019, le=2100),
    user: CurrentUser = Depends(get_current_user),
) -> TaxCalendarOut:
    _check_company_type(user)
    items = tax_calendar(year or today_msk().year, user.company_type)
    return TaxCalendarOut(
        items=[
            TaxCalendarItem(date=i.date, title=i.title, description=i.description, regime=i.regime)
            for i in items
        ]
    )
