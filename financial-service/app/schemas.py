import datetime as dt
import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.services.inn import inn_error

T = TypeVar("T")

TransactionType = Literal["income", "expense"]
TransactionSource = Literal["manual", "bank_import", "bot", "document"]
PayerType = Literal["individual", "legal"]
MAX_AMOUNT = Decimal("999999999999.99")
NPD_RECEIPT_EXPENSE_ERROR = "Номер чека НПД указывается только для доходов"


def _to_money_float(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    if isinstance(value, float):
        return round(value, 2)
    return value


def _quantize_amount(value: Decimal) -> Decimal:
    # Проверка величины до quantize: иначе на огромных числах — InvalidOperation (500).
    if value > MAX_AMOUNT:
        raise ValueError("Сумма слишком велика")
    value = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value <= 0:
        raise ValueError("Сумма должна быть больше нуля")
    return value


def _check_inn(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    error = inn_error(value)
    if error:
        raise ValueError(error)
    return value


def _clean_receipt(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if "\x00" in value:
        raise ValueError("Недопустимые символы в номере чека")
    return value or None


Amount = Annotated[Decimal, Field(gt=0), AfterValidator(_quantize_amount)]
Inn = Annotated[str | None, AfterValidator(_check_inn)]
# Номер чека «Мой налог» (≤ 64 символов); пустая строка — «чека нет».
NpdReceipt = Annotated[str | None, Field(max_length=64), AfterValidator(_clean_receipt)]
MoneyOut = Annotated[float, BeforeValidator(_to_money_float)]
OptMoneyOut = Annotated[float | None, BeforeValidator(_to_money_float)]


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    limit: int


# ---------------------------------------------------------------- транзакции


class TransactionCreate(BaseModel):
    type: TransactionType
    amount: Amount
    date: dt.date | None = None  # по умолчанию — сегодня (МСК)
    category: str | None = Field(None, max_length=100)  # по умолчанию «Прочие доходы/расходы»
    description: str = Field("", max_length=1000)
    counterparty: str | None = Field(None, max_length=255)
    counterparty_inn: Inn = None
    client_id: uuid.UUID | None = None
    source: Literal["manual", "bot"] = "manual"
    payer_type: PayerType | None = None
    npd_receipt: NpdReceipt = None

    @model_validator(mode="after")
    def _receipt_only_for_income(self) -> "TransactionCreate":
        if self.type == "expense" and self.npd_receipt is not None:
            raise ValueError(NPD_RECEIPT_EXPENSE_ERROR)
        return self


class TransactionUpdate(BaseModel):
    type: TransactionType | None = None
    amount: Amount | None = None
    date: dt.date | None = None
    category: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=1000)
    counterparty: str | None = Field(None, max_length=255)
    counterparty_inn: Inn = None
    client_id: uuid.UUID | None = None
    payer_type: PayerType | None = None
    npd_receipt: NpdReceipt = None

    @model_validator(mode="after")
    def _receipt_only_for_income(self) -> "TransactionUpdate":
        # Если type не передан, проверка по текущему типу операции — в роутере.
        if self.type == "expense" and self.npd_receipt is not None:
            raise ValueError(NPD_RECEIPT_EXPENSE_ERROR)
        return self


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    amount: MoneyOut
    date: dt.date
    category: str
    description: str
    counterparty: str | None
    counterparty_inn: str | None
    client_id: uuid.UUID | None
    source: TransactionSource
    bank_account_id: uuid.UUID | None
    payer_type: str | None
    document_id: uuid.UUID | None
    npd_receipt: str | None
    created_by: uuid.UUID
    created_at: dt.datetime


# ---------------------------------------------------------------- внутренние (сервис → сервис)


class DocumentIncomeIn(BaseModel):
    """PUT /api/internal/finance/document-income (API.md, 12.1)."""

    company_id: uuid.UUID
    company_type: str = Field("", max_length=32)
    document_id: uuid.UUID
    kind: Literal["act", "invoice"]
    number: str | None = None
    date: dt.date
    amount: Amount
    client_name: str | None = None
    client_inn: str | None = None
    payer_type: PayerType | None = None
    created_by: uuid.UUID


class PurgeIn(BaseModel):
    company_id: uuid.UUID
    user_ids: list[uuid.UUID] = Field(default_factory=list)


class PurgeOut(BaseModel):
    deleted: int


# ---------------------------------------------------------------- сводка


class CategoryAmount(BaseModel):
    category: str
    type: str
    amount: float


class MonthAmount(BaseModel):
    month: str
    income: float
    expense: float


class SummaryOut(BaseModel):
    income: float
    expense: float
    profit: float
    by_category: list[CategoryAmount]
    by_month: list[MonthAmount]
    incomes_without_receipt: int = 0


class CategoriesOut(BaseModel):
    income: list[str]
    expense: list[str]


# ---------------------------------------------------------------- налоги


class TaxEstimateOut(BaseModel):
    regime: str
    period: str
    income: float
    income_individuals: float
    income_legal: float
    expenses: float
    tax_base: float
    tax: float
    rate_description: str
    notes: list[str]


class TaxCalendarItem(BaseModel):
    date: dt.date
    title: str
    description: str
    regime: str


class TaxCalendarOut(BaseModel):
    items: list[TaxCalendarItem]


# ---------------------------------------------------------------- банковские счета


def _check_account_number(value: str) -> str:
    value = value.strip().replace(" ", "")
    if len(value) != 20 or not value.isascii() or not value.isdigit():
        raise ValueError("Номер счёта должен состоять из 20 цифр")
    return value


def _check_bik(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) != 9 or not value.isascii() or not value.isdigit():
        raise ValueError("БИК должен состоять из 9 цифр")
    return value


AccountNumber = Annotated[str, AfterValidator(_check_account_number)]
Bik = Annotated[str | None, AfterValidator(_check_bik)]


class BankAccountCreate(BaseModel):
    bank_name: str = Field(min_length=1, max_length=255)
    account_number: AccountNumber
    bik: Bik = None
    currency: Literal["RUB"] = "RUB"


class BankAccountUpdate(BaseModel):
    bank_name: str | None = Field(None, min_length=1, max_length=255)
    account_number: AccountNumber | None = None
    bik: Bik = None
    currency: Literal["RUB"] | None = None
    balance: Decimal | None = Field(None, ge=-MAX_AMOUNT, le=MAX_AMOUNT, decimal_places=2)


class BankAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bank_name: str
    account_number: str
    bik: str | None
    currency: str
    balance: OptMoneyOut
    last_import_at: dt.datetime | None
    created_at: dt.datetime


class ImportResult(BaseModel):
    imported: int
    skipped: int
    errors: list[str]


# ---------------------------------------------------------------- контрагенты


class Management(BaseModel):
    name: str | None
    post: str | None


class ContractorCheckOut(BaseModel):
    inn: str | None
    kpp: str | None
    ogrn: str | None
    name: str | None
    status: str | None
    address: str | None
    registration_date: dt.date | None
    management: Management | None
    okved: str | None
    risk_flags: list[str]
