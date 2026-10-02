import datetime as dt
import uuid
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class BankAccount(Base):
    __tablename__ = "bank_accounts"
    __table_args__ = (
        UniqueConstraint("company_id", "account_number", name="uq_bank_accounts_company_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    bank_name: Mapped[str] = mapped_column(String(255))
    account_number: Mapped[str] = mapped_column(String(20))
    bik: Mapped[str | None] = mapped_column(String(9), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    balance: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    last_import_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_company_date", "company_id", "date"),
        UniqueConstraint("company_id", "external_id", name="uq_transactions_company_external"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    type: Mapped[str] = mapped_column(String(10))  # income | expense
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    date: Mapped[dt.date] = mapped_column(Date)
    category: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    counterparty: Mapped[str | None] = mapped_column(String(255), nullable=True)
    counterparty_inn: Mapped[str | None] = mapped_column(String(12), nullable=True)
    client_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="manual")  # manual | bank_import | bot | document
    bank_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("bank_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    payer_type: Mapped[str | None] = mapped_column(String(10), nullable=True)  # individual | legal
    # Ключ идемпотентности: хеш операции из выписки или «doc:<document_id>» (NULL у ручных).
    external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Акт/счёт documents-service, из оплаты которого создан доход (source = document).
    document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    # Номер чека из приложения «Мой налог» (только для доходов).
    npd_receipt: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class NpdLimitAlert(Base):
    """Отметка об отправленном уведомлении о лимите НПД: одно на компанию, год и порог (%)."""

    __tablename__ = "npd_limit_alerts"
    __table_args__ = (
        UniqueConstraint("company_id", "year", "threshold", name="uq_npd_limit_alerts_company_year_threshold"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    year: Mapped[int] = mapped_column(Integer)
    threshold: Mapped[int] = mapped_column(Integer)  # 80 | 100
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
