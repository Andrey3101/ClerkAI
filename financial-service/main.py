from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Float, Text, Boolean
from sqlalchemy.ext.declarative import declarative_base
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import logging
import asyncio
import aio_pika
import json
import uuid
from decimal import Decimal
import redis.asyncio as redis
import requests

# Импорт middleware для аутентификации
from middleware.auth import get_current_user, require_role, require_company

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("enhanced-financial-service")

# Создаем FastAPI приложение с Swagger документацией
app = FastAPI(
    title="Enhanced Financial Service",
    description="""
    ## Расширенный финансовый сервис для МСБ
    
    ### Основные возможности:
    - 💰 Управление доходами и расходами
    - 📊 Бюджетирование и планирование
    - 🏦 Интеграция с банковскими API
    - 📈 Финансовая аналитика и отчеты
    - 🧮 Налоговые расчеты и отчетность
    - 💳 Управление платежами и счетами
    - 📅 Финансовый календарь
    - 🎯 Целевое планирование
    
    ### Финансовые операции:
    - Доходы и расходы
    - Переводы между счетами
    - Платежи и счета
    - Налоговые отчисления
    - Бюджетное планирование
    
    ### Интеграции:
    - Сбербанк API
    - Тинькофф API
    - Альфа-Банк API
    - ЮMoney API
    - ФНС (налоговая)
    
    ### Аутентификация:
    Требуется JWT токен в заголовке `Authorization: Bearer <token>`
    """,
    version="2.0.0",
    contact={
        "name": "MSB Financial Team",
        "email": "finance@msb-platform.ru",
        "url": "https://msb-platform.ru/finance"
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT"
    },
    servers=[
        {"url": "http://localhost:8006", "description": "Локальная разработка"},
        {"url": "https://api.msb-platform.ru/finance", "description": "Продакшн"}
    ],
    tags=[
        {"name": "transactions", "description": "Финансовые операции"},
        {"name": "budgets", "description": "Бюджетирование"},
        {"name": "categories", "description": "Категории доходов/расходов"},
        {"name": "reports", "description": "Финансовые отчеты"},
        {"name": "taxes", "description": "Налоговая отчетность"},
        {"name": "banking", "description": "Банковские интеграции"},
        {"name": "analytics", "description": "Финансовая аналитика"}
    ]
)

# База данных
Base = declarative_base()

class Transaction(Base):
    __tablename__ = "transactions"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    type = Column(String, nullable=False)  # income, expense, transfer
    category = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    currency = Column(String, default="RUB")
    description = Column(Text)
    date = Column(DateTime, default=datetime.utcnow)
    status = Column(String, default="completed")  # pending, completed, cancelled
    payment_method = Column(String)
    invoice_id = Column(String, nullable=True)
    client_id = Column(String, nullable=True)
    tags = Column(Text)  # JSON string
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Category(Base):
    __tablename__ = "categories"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False)  # income, expense
    color = Column(String, default="#1976d2")
    icon = Column(String)
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class Budget(Base):
    __tablename__ = "budgets"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    period = Column(String, nullable=False)  # monthly, quarterly, yearly
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    categories = Column(Text)  # JSON string
    created_at = Column(DateTime, default=datetime.utcnow)

# НОВЫЕ МОДЕЛИ ДЛЯ НАЛОГОВОЙ ИНТЕГРАЦИИ
class TaxReport(Base):
    __tablename__ = "tax_reports"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    report_type = Column(String, nullable=False)  # 3-НДФЛ, 4-НДФЛ, ЕСХН, УСН
    period = Column(String, nullable=False)  # monthly, quarterly, yearly
    year = Column(Integer, nullable=False)
    quarter = Column(Integer, nullable=True)
    month = Column(Integer, nullable=True)
    total_income = Column(Float, default=0)
    total_expenses = Column(Float, default=0)
    taxable_income = Column(Float, default=0)
    tax_rate = Column(Float, default=0.06)  # 6% для самозанятых
    tax_amount = Column(Float, default=0)
    paid_amount = Column(Float, default=0)
    due_date = Column(DateTime)
    status = Column(String, default="draft")  # draft, submitted, accepted, rejected
    fns_response = Column(Text)  # JSON ответ от ФНС
    created_at = Column(DateTime, default=datetime.utcnow)
    submitted_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class TaxCalendar(Base):
    __tablename__ = "tax_calendar"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    event_type = Column(String, nullable=False)  # tax_payment, report_submission, declaration
    event_date = Column(DateTime, nullable=False)
    description = Column(Text)
    amount = Column(Float, nullable=True)
    status = Column(String, default="pending")  # pending, completed, overdue
    reminder_sent = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class TaxOptimization(Base):
    __tablename__ = "tax_optimization"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    optimization_type = Column(String, nullable=False)  # expenses, deductions, timing
    description = Column(Text)
    potential_savings = Column(Float, default=0)
    implementation_cost = Column(Float, default=0)
    roi = Column(Float, default=0)
    risk_level = Column(String, default="low")  # low, medium, high
    status = Column(String, default="suggested")  # suggested, implemented, rejected
    created_at = Column(DateTime, default=datetime.utcnow)

# НОВЫЕ МОДЕЛИ ДЛЯ АНАЛИТИКИ И ОПТИМИЗАЦИИ
class Contractor(Base):
    __tablename__ = "contractors"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    inn = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False)  # supplier, client, partner
    status = Column(String, default="active")  # active, blocked, inactive
    fns_status = Column(String, default="unknown")  # active, liquidated, bankrupt
    fns_last_check = Column(DateTime, nullable=True)
    fns_data = Column(Text)  # JSON данные от ФНС
    risk_score = Column(Float, default=0.0)  # 0-100, где 100 - максимальный риск
    total_transactions = Column(Float, default=0)
    last_transaction_date = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class ClientAnalysis(Base):
    __tablename__ = "client_analysis"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    client_id = Column(String, nullable=False, index=True)
    total_revenue = Column(Float, default=0)
    total_orders = Column(Integer, default=0)
    average_order_value = Column(Float, default=0)
    last_order_date = Column(DateTime, nullable=True)
    customer_lifetime_value = Column(Float, default=0)
    churn_probability = Column(Float, default=0)
    segment = Column(String, default="regular")  # vip, regular, at_risk
    payment_history = Column(Text)  # JSON история платежей
    preferences = Column(Text)  # JSON предпочтения клиента
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class BusinessOptimization(Base):
    __tablename__ = "business_optimization"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    optimization_type = Column(String, nullable=False)  # revenue, costs, efficiency, marketing
    category = Column(String, nullable=False)
    description = Column(Text)
    current_value = Column(Float, default=0)
    target_value = Column(Float, default=0)
    potential_impact = Column(Float, default=0)  # в процентах
    implementation_cost = Column(Float, default=0)
    implementation_time = Column(Integer, default=0)  # в днях
    priority = Column(String, default="medium")  # low, medium, high, critical
    status = Column(String, default="suggested")  # suggested, in_progress, implemented, rejected
    roi_estimate = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class UnprofitableDirection(Base):
    __tablename__ = "unprofitable_directions"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    company_id = Column(String, nullable=False, index=True)
    direction_name = Column(String, nullable=False)
    category = Column(String, nullable=False)
    total_revenue = Column(Float, default=0)
    total_costs = Column(Float, default=0)
    net_profit = Column(Float, default=0)
    profit_margin = Column(Float, default=0)
    monthly_trend = Column(Float, default=0)  # изменение в процентах
    risk_level = Column(String, default="medium")  # low, medium, high, critical
    recommendations = Column(Text)  # JSON рекомендации по улучшению
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# Pydantic модели
class TransactionCreate(BaseModel):
    type: str = Field(..., regex="^(income|expense|transfer)$")
    category: str
    amount: float = Field(..., gt=0)
    currency: str = Field(default="RUB", max_length=3)
    description: Optional[str] = None
    date: Optional[datetime] = None
    payment_method: Optional[str] = None
    invoice_id: Optional[str] = None
    client_id: Optional[str] = None
    tags: Optional[List[str]] = None

class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    type: str = Field(..., regex="^(income|expense)$")
    color: Optional[str] = Field(default="#1976d2", max_length=7)
    icon: Optional[str] = None

class BudgetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    amount: float = Field(..., gt=0)
    period: str = Field(..., regex="^(monthly|quarterly|yearly)$")
    start_date: datetime
    end_date: datetime
    categories: Optional[List[str]] = None

# НОВЫЕ PYDANTIC МОДЕЛИ ДЛЯ НАЛОГОВ
class TaxReportCreate(BaseModel):
    report_type: str = Field(..., regex="^(3-НДФЛ|4-НДФЛ|ЕСХН|УСН|самозанятый)$")
    period: str = Field(..., regex="^(monthly|quarterly|yearly)$")
    year: int = Field(..., ge=2020, le=2030)
    quarter: Optional[int] = Field(None, ge=1, le=4)
    month: Optional[int] = Field(None, ge=1, le=12)

class TaxPaymentCreate(BaseModel):
    amount: float = Field(..., gt=0)
    payment_date: Optional[datetime] = None
    payment_method: str = Field(..., regex="^(bank_transfer|card|cash|advance)$")

class TaxOptimizationRequest(BaseModel):
    income_level: str = Field(..., regex="^(low|medium|high)$")
    business_type: str = Field(..., regex="^(services|trade|production|consulting)$")
    region: str = Field(..., min_length=2, max_length=100)

# НОВЫЕ PYDANTIC МОДЕЛИ ДЛЯ АНАЛИТИКИ
class ContractorCreate(BaseModel):
    inn: str = Field(..., min_length=10, max_length=12)
    name: str = Field(..., min_length=1, max_length=200)
    type: str = Field(..., regex="^(supplier|client|partner)$")

class ContractorUpdate(BaseModel):
    status: Optional[str] = Field(None, regex="^(active|blocked|inactive)$")
    risk_score: Optional[float] = Field(None, ge=0, le=100)

class ClientAnalysisRequest(BaseModel):
    client_id: str
    analysis_period: str = Field(..., regex="^(month|quarter|year|all)$")

class BusinessOptimizationRequest(BaseModel):
    optimization_type: str = Field(..., regex="^(revenue|costs|efficiency|marketing)$")
    category: str
    current_value: float
    target_value: float
    implementation_cost: Optional[float] = None
    implementation_time: Optional[int] = None

class UnprofitableDirectionRequest(BaseModel):
    direction_name: str
    category: str
    total_revenue: float
    total_costs: float

# Конфигурация для ФНС
FNS_API_URL = "https://api.nalog.gov.ru"
FNS_CERT_PATH = "/path/to/certificate.p12"
FNS_CERT_PASSWORD = "password"

class FNSService:
    """Сервис для работы с ФНС API"""
    
    def __init__(self):
        self.session = requests.Session()
        self.cert = self._load_certificate()
    
    def _load_certificate(self):
        """Загрузка сертификата для работы с ФНС"""
        try:
            with open(FNS_CERT_PATH, 'rb') as cert_file:
                # Здесь должна быть логика загрузки сертификата
                return cert_file.read()
        except Exception as e:
            logger.error(f"Ошибка загрузки сертификата ФНС: {e}")
            return None
    
    async def submit_tax_report(self, report_data: Dict) -> Dict:
        """Подача налоговой декларации в ФНС"""
        try:
            # Здесь должна быть реальная интеграция с ФНС API
            logger.info(f"Отправка налоговой декларации: {report_data}")
            
            # Имитация ответа от ФНС
            response = {
                "status": "accepted",
                "report_id": f"FNS_{uuid.uuid4().hex[:8].upper()}",
                "submission_date": datetime.utcnow().isoformat(),
                "processing_time": "1-3 рабочих дня"
            }
            
            return response
        except Exception as e:
            logger.error(f"Ошибка подачи декларации в ФНС: {e}")
            raise HTTPException(status_code=500, detail="Ошибка подачи декларации в ФНС")
    
    async def check_contractor(self, inn: str) -> Dict:
        """Проверка контрагента по базе ФНС"""
        try:
            logger.info(f"Проверка контрагента по ИНН: {inn}")
            
            # Имитация запроса к ФНС API
            # В реальности здесь будет HTTP запрос к api.nalog.gov.ru
            fns_data = {
                "inn": inn,
                "status": "active",  # active, liquidated, bankrupt, unknown
                "company_name": "ООО ТЕСТОВАЯ КОМПАНИЯ",
                "registration_date": "2020-01-01",
                "tax_regime": "ОСН",
                "employees_count": "10-50",
                "annual_revenue": "10000000-50000000",
                "last_check": datetime.utcnow().isoformat(),
                "risk_factors": [],
                "compliance_score": 85
            }
            
            return fns_data
        except Exception as e:
            logger.error(f"Ошибка проверки контрагента: {e}")
            raise HTTPException(status_code=500, detail="Ошибка проверки контрагента")
    
    async def get_tax_calendar(self, user_id: str, company_id: str) -> List[Dict]:
        """Получение налогового календаря"""
        try:
            # Здесь будет логика получения налогового календаря
            # с учетом типа налогообложения и региона
            calendar_events = [
                {
                    "event_type": "tax_payment",
                    "event_date": "2024-04-25",
                    "description": "УСН за 1 квартал 2024",
                    "amount": 15000,
                    "status": "pending"
                },
                {
                    "event_type": "report_submission",
                    "event_date": "2024-04-20",
                    "description": "Декларация УСН за 1 квартал 2024",
                    "amount": None,
                    "status": "pending"
                }
            ]
            
            return calendar_events
        except Exception as e:
            logger.error(f"Ошибка получения налогового календаря: {e}")
            raise HTTPException(status_code=500, detail="Ошибка получения налогового календаря")

class TaxOptimizationService:
    """Сервис налоговой оптимизации"""
    
    async def get_optimization_suggestions(self, request: TaxOptimizationRequest) -> List[Dict]:
        """Получение рекомендаций по налоговой оптимизации"""
        suggestions = []
        
        if request.business_type == "services":
            suggestions.extend([
                {
                    "type": "expenses",
                    "title": "Учет расходов на интернет и связь",
                    "description": "Можно учитывать до 20% расходов на интернет и мобильную связь",
                    "potential_savings": 5000,
                    "implementation_cost": 0,
                    "roi": float('inf'),
                    "risk_level": "low"
                },
                {
                    "type": "deductions",
                    "title": "Стандартный налоговый вычет",
                    "description": "Применение стандартного налогового вычета 400 рублей в месяц",
                    "potential_savings": 4800,
                    "implementation_cost": 0,
                    "roi": float('inf'),
                    "risk_level": "low"
                }
            ])
        
        if request.income_level == "high":
            suggestions.extend([
                {
                    "type": "timing",
                    "title": "Отсрочка получения доходов",
                    "description": "Перенос получения доходов на следующий налоговый период",
                    "potential_savings": 15000,
                    "implementation_cost": 0,
                    "roi": float('inf'),
                    "risk_level": "medium"
                }
            ])
        
        return suggestions

# Основные endpoints для финансов
@app.post("/transactions")
async def create_transaction(
    transaction: TransactionCreate,
    user_data: Dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Создание новой транзакции."""
    try:
        # Используем данные пользователя из аутентификации
        user_id = user_data.get("user_id")
        company_id = user_data.get("company_id")
        
        db_transaction = Transaction(
            id=str(uuid.uuid4()),
            user_id=user_id,
            company_id=company_id,
            type=transaction.type,
            category=transaction.category,
            amount=transaction.amount,
            currency=transaction.currency,
            description=transaction.description,
            date=transaction.date,
            status=transaction.status,
            payment_method=transaction.payment_method,
            invoice_id=transaction.invoice_id,
            client_id=transaction.client_id,
            tags=json.dumps(transaction.tags) if transaction.tags else None
        )
        
        db.add(db_transaction)
        db.commit()
        db.refresh(db_transaction)
        
        return {"message": "Transaction created successfully", "transaction_id": db_transaction.id}
        
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating transaction: {e}")
        raise HTTPException(status_code=500, detail="Failed to create transaction")

@app.get("/transactions")
async def get_transactions(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    type_filter: Optional[str] = Query(None, alias="type"),
    category_filter: Optional[str] = Query(None, alias="category"),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    user_data: Dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Получение списка транзакций с фильтрацией."""
    try:
        # Используем данные пользователя из аутентификации
        user_id = user_data.get("user_id")
        company_id = user_data.get("company_id")
        
        query = db.query(Transaction).filter(
            Transaction.user_id == user_id,
            Transaction.company_id == company_id
        )
        
        # Применяем фильтры
        if type_filter:
            query = query.filter(Transaction.type == type_filter)
        if category_filter:
            query = query.filter(Transaction.category == category_filter)
        if start_date:
            query = query.filter(Transaction.date >= start_date)
        if end_date:
            query = query.filter(Transaction.date <= end_date)
        
        # Пагинация
        total = query.count()
        transactions = query.offset((page - 1) * limit).limit(limit).all()
        
        return {
            "transactions": [
                {
                    "id": t.id,
                    "type": t.type,
                    "category": t.category,
                    "amount": t.amount,
                    "currency": t.currency,
                    "description": t.description,
                    "date": t.date.isoformat(),
                    "status": t.status,
                    "payment_method": t.payment_method
                }
                for t in transactions
            ],
            "total": total,
            "page": page,
            "limit": limit,
            "pages": (total + limit - 1) // limit
        }
        
    except Exception as e:
        logger.error(f"Error getting transactions: {e}")
        raise HTTPException(status_code=500, detail="Failed to get transactions")

@app.get("/categories")
async def get_categories(user_id: str, type_filter: Optional[str] = None):
    """Получение списка категорий"""
    # Логика получения категорий
    categories = [
        {"id": "1", "name": "Услуги", "type": "income", "color": "#1976d2"},
        {"id": "2", "name": "Материалы", "type": "expense", "color": "#f44336"}
    ]
    
    if type_filter:
        categories = [c for c in categories if c["type"] == type_filter]
    
    return {"categories": categories}

@app.post("/categories")
async def create_category(category: CategoryCreate, user_id: str):
    """Создание новой категории"""
    # Логика создания категории
    return {"message": "Категория создана", "category_id": str(uuid.uuid4())}

@app.get("/budgets")
async def get_budgets(user_id: str):
    """Получение списка бюджетов"""
    # Логика получения бюджетов
    budgets = [
        {
            "id": "1",
            "name": "Основной бюджет",
            "amount": 100000.00,
            "period": "monthly",
            "start_date": datetime.now().isoformat(),
            "end_date": (datetime.now() + timedelta(days=30)).isoformat()
        }
    ]
    
    return {"budgets": budgets}

@app.post("/budgets")
async def create_budget(budget: BudgetCreate, user_id: str):
    """Создание нового бюджета"""
    # Логика создания бюджета
    return {"message": "Бюджет создан", "budget_id": str(uuid.uuid4())}

@app.get("/analytics/summary")
async def get_financial_summary(
    user_id: str,
    period: str = "month",
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None
):
    """Получение финансовой сводки"""
    # Логика расчета финансовой сводки
    summary = {
        "total_income": 150000.00,
        "total_expenses": 80000.00,
        "net_profit": 70000.00,
        "income_change": 15.5,
        "expense_change": -8.2,
        "profit_change": 25.7
    }
    
    return summary

@app.get("/analytics/cashflow")
async def get_cashflow_analysis(
    user_id: str,
    period: str = "month",
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None
):
    """Анализ денежных потоков"""
    # Логика анализа денежных потоков
    cashflow = {
        "operating": 70000.00,
        "investing": -15000.00,
        "financing": 5000.00,
        "net_cashflow": 60000.00
    }
    
    return cashflow

# НОВЫЕ ENDPOINTS ДЛЯ НАЛОГОВОЙ ИНТЕГРАЦИИ

@app.post("/tax/reports")
async def create_tax_report(report: TaxReportCreate, user_id: str):
    """Создание налоговой декларации"""
    # Логика создания отчета
    return {"message": "Налоговая декларация создана", "report_id": str(uuid.uuid4())}

@app.post("/tax/reports/{report_id}/submit")
async def submit_tax_report(report_id: str, user_id: str):
    """Подача налоговой декларации в ФНС"""
    fns_service = FNSService()
    result = await fns_service.submit_tax_report({"report_id": report_id})
    return result

@app.get("/tax/calendar/{year}")
async def get_tax_calendar(year: int, user_id: str):
    """Получение налогового календаря"""
    fns_service = FNSService()
    calendar = await fns_service.get_tax_calendar(user_id, year)
    return {"calendar": calendar}

@app.post("/tax/optimization/suggestions")
async def get_tax_optimization(request: TaxOptimizationRequest, user_id: str):
    """Получение рекомендаций по налоговой оптимизации"""
    optimization_service = TaxOptimizationService()
    suggestions = await optimization_service.get_optimization_suggestions(request)
    return {"suggestions": suggestions}

@app.get("/tax/reminders")
async def get_tax_reminders(user_id: str):
    """Получение напоминаний о налоговых обязательствах"""
    # Логика получения напоминаний
    reminders = [
        {
            "type": "payment",
            "date": "2024-01-25",
            "description": "Уплата НДФЛ за декабрь 2023",
            "amount": 5000,
            "days_left": 5
        }
    ]
    return {"reminders": reminders}

@app.get("/tax/calculations")
async def get_tax_calculations(
    user_id: str,
    period: str = "month",
    year: int = 2024
):
    """Получение расчетов налогов"""
    # Логика расчета налогов
    calculations = {
        "total_income": 150000.00,
        "total_expenses": 80000.00,
        "taxable_income": 70000.00,
        "tax_rate": 0.06,
        "tax_amount": 4200.00,
        "paid_amount": 0.00,
        "due_amount": 4200.00
    }
    
    return calculations

@app.post("/tax/payments")
async def create_tax_payment(payment: TaxPaymentCreate, user_id: str):
    """Создание налогового платежа"""
    # Логика создания платежа
    return {"message": "Налоговый платеж создан", "payment_id": str(uuid.uuid4())}

@app.get("/tax/history")
async def get_tax_history(
    user_id: str,
    page: int = 1,
    limit: int = 50
):
    """Получение истории налоговых операций"""
    # Логика получения истории
    history = [
        {
            "id": "1",
            "type": "payment",
            "amount": 5000.00,
            "date": "2024-01-20",
            "status": "completed",
            "description": "Уплата НДФЛ за декабрь 2023"
        }
    ]
    
    return {
        "history": history,
        "total": len(history),
        "page": page,
        "limit": limit
    }

# НОВЫЕ API ЭНДПОИНТЫ ДЛЯ АНАЛИТИКИ И ОПТИМИЗАЦИИ

@app.post("/contractors/check")
async def check_contractor_fns(
    contractor: ContractorCreate,
    current_user: str = Depends(get_current_user)
):
    """Проверка контрагента по базе ФНС"""
    try:
        fns_service = FNSService()
        fns_data = await fns_service.check_contractor(contractor.inn)
        
        # Сохранение данных в БД
        db = SessionLocal()
        contractor_db = Contractor(
            user_id=current_user,
            company_id="default",  # В реальности получать из токена
            inn=contractor.inn,
            name=contractor.name,
            type=contractor.type,
            fns_status=fns_data["status"],
            fns_data=json.dumps(fns_data),
            fns_last_check=datetime.utcnow(),
            risk_score=100 - fns_data.get("compliance_score", 50)
        )
        
        db.add(contractor_db)
        db.commit()
        db.refresh(contractor_db)
        db.close()
        
        return {
            "status": "success",
            "contractor": {
                "id": contractor_db.id,
                "inn": contractor_db.inn,
                "name": contractor_db.name,
                "fns_status": contractor_db.fns_status,
                "risk_score": contractor_db.risk_score,
                "fns_data": fns_data
            }
        }
    except Exception as e:
        logger.error(f"Ошибка проверки контрагента: {e}")
        raise HTTPException(status_code=500, detail="Ошибка проверки контрагента")

@app.get("/contractors/{contractor_id}")
async def get_contractor(
    contractor_id: str,
    current_user: str = Depends(get_current_user)
):
    """Получение информации о контрагенте"""
    try:
        db = SessionLocal()
        contractor = db.query(Contractor).filter(
            Contractor.id == contractor_id,
            Contractor.user_id == current_user
        ).first()
        
        if not contractor:
            raise HTTPException(status_code=404, detail="Контрагент не найден")
        
        db.close()
        
        return {
            "id": contractor.id,
            "inn": contractor.inn,
            "name": contractor.name,
            "type": contractor.type,
            "status": contractor.status,
            "fns_status": contractor.fns_status,
            "risk_score": contractor.risk_score,
            "total_transactions": contractor.total_transactions,
            "last_transaction_date": contractor.last_transaction_date
        }
    except Exception as e:
        logger.error(f"Ошибка получения контрагента: {e}")
        raise HTTPException(status_code=500, detail="Ошибка получения контрагента")

@app.post("/clients/analyze")
async def analyze_client(
    request: ClientAnalysisRequest,
    current_user: str = Depends(get_current_user)
):
    """Анализ клиентской базы"""
    try:
        db = SessionLocal()
        
        # Получение транзакций клиента
        transactions = db.query(Transaction).filter(
            Transaction.user_id == current_user,
            Transaction.client_id == request.client_id
        ).all()
        
        if not transactions:
            raise HTTPException(status_code=404, detail="Клиент не найден")
        
        # Расчет метрик
        total_revenue = sum(t.amount for t in transactions if t.type == "income")
        total_orders = len([t for t in transactions if t.type == "income"])
        average_order_value = total_revenue / total_orders if total_orders > 0 else 0
        
        # Простая логика сегментации
        if total_revenue > 100000:
            segment = "vip"
        elif total_revenue > 10000:
            segment = "regular"
        else:
            segment = "at_risk"
        
        # Расчет вероятности оттока (простая логика)
        last_order = max(t.date for t in transactions)
        days_since_last_order = (datetime.utcnow() - last_order).days
        churn_probability = min(days_since_last_order / 90, 1.0)  # 90 дней = 100% отток
        
        # Сохранение анализа
        analysis = ClientAnalysis(
            user_id=current_user,
            company_id="default",
            client_id=request.client_id,
            total_revenue=total_revenue,
            total_orders=total_orders,
            average_order_value=average_order_value,
            last_order_date=last_order,
            customer_lifetime_value=total_revenue * 0.1,  # Простая оценка
            churn_probability=churn_probability,
            segment=segment
        )
        
        db.add(analysis)
        db.commit()
        db.refresh(analysis)
        db.close()
        
        return {
            "status": "success",
            "analysis": {
                "total_revenue": total_revenue,
                "total_orders": total_orders,
                "average_order_value": average_order_value,
                "segment": segment,
                "churn_probability": churn_probability,
                "customer_lifetime_value": analysis.customer_lifetime_value
            }
        }
    except Exception as e:
        logger.error(f"Ошибка анализа клиента: {e}")
        raise HTTPException(status_code=500, detail="Ошибка анализа клиента")

@app.post("/business/optimize")
async def create_business_optimization(
    request: BusinessOptimizationRequest,
    current_user: str = Depends(get_current_user)
):
    """Создание рекомендации по оптимизации бизнеса"""
    try:
        # Расчет потенциального влияния
        if request.current_value > 0:
            potential_impact = ((request.target_value - request.current_value) / request.current_value) * 100
        else:
            potential_impact = 0
        
        # Расчет ROI
        roi_estimate = 0
        if request.implementation_cost and request.implementation_cost > 0:
            roi_estimate = (potential_impact * request.current_value / 100) / request.implementation_cost
        
        # Определение приоритета
        if potential_impact > 50:
            priority = "critical"
        elif potential_impact > 25:
            priority = "high"
        elif potential_impact > 10:
            priority = "medium"
        else:
            priority = "low"
        
        db = SessionLocal()
        optimization = BusinessOptimization(
            user_id=current_user,
            company_id="default",
            optimization_type=request.optimization_type,
            category=request.category,
            description=request.description,
            current_value=request.current_value,
            target_value=request.target_value,
            potential_impact=potential_impact,
            implementation_cost=request.implementation_cost or 0,
            implementation_time=request.implementation_time or 30,
            priority=priority,
            roi_estimate=roi_estimate
        )
        
        db.add(optimization)
        db.commit()
        db.refresh(optimization)
        db.close()
        
        return {
            "status": "success",
            "optimization": {
                "id": optimization.id,
                "potential_impact": potential_impact,
                "priority": priority,
                "roi_estimate": roi_estimate
            }
        }
    except Exception as e:
        logger.error(f"Ошибка создания оптимизации: {e}")
        raise HTTPException(status_code=500, detail="Ошибка создания оптимизации")

@app.post("/business/unprofitable-directions")
async def identify_unprofitable_directions(
    request: UnprofitableDirectionRequest,
    current_user: str = Depends(get_current_user)
):
    """Выявление убыточных направлений"""
    try:
        # Расчет прибыли и маржи
        net_profit = request.total_revenue - request.total_costs
        profit_margin = (net_profit / request.total_revenue * 100) if request.total_revenue > 0 else 0
        
        # Определение уровня риска
        if profit_margin < -20:
            risk_level = "critical"
        elif profit_margin < 0:
            risk_level = "high"
        elif profit_margin < 10:
            risk_level = "medium"
        else:
            risk_level = "low"
        
        # Генерация рекомендаций
        recommendations = []
        if profit_margin < 0:
            recommendations.append("Рассмотреть возможность повышения цен")
            recommendations.append("Оптимизировать затраты")
            recommendations.append("Анализировать эффективность маркетинга")
        
        db = SessionLocal()
        direction = UnprofitableDirection(
            user_id=current_user,
            company_id="default",
            direction_name=request.direction_name,
            category=request.category,
            total_revenue=request.total_revenue,
            total_costs=request.total_costs,
            net_profit=net_profit,
            profit_margin=profit_margin,
            risk_level=risk_level,
            recommendations=json.dumps(recommendations)
        )
        
        db.add(direction)
        db.commit()
        db.refresh(direction)
        db.close()
        
        return {
            "status": "success",
            "direction": {
                "id": direction.id,
                "net_profit": net_profit,
                "profit_margin": profit_margin,
                "risk_level": risk_level,
                "recommendations": recommendations
            }
        }
    except Exception as e:
        logger.error(f"Ошибка выявления убыточных направлений: {e}")
        raise HTTPException(status_code=500, detail="Ошибка выявления убыточных направлений")

@app.get("/business/optimizations")
async def get_business_optimizations(
    current_user: str = Depends(get_current_user),
    optimization_type: Optional[str] = None,
    priority: Optional[str] = None
):
    """Получение рекомендаций по оптимизации бизнеса"""
    try:
        db = SessionLocal()
        query = db.query(BusinessOptimization).filter(
            BusinessOptimization.user_id == current_user
        )
        
        if optimization_type:
            query = query.filter(BusinessOptimization.optimization_type == optimization_type)
        if priority:
            query = query.filter(BusinessOptimization.priority == priority)
        
        optimizations = query.order_by(BusinessOptimization.priority.desc()).all()
        db.close()
        
        return {
            "status": "success",
            "optimizations": [
                {
                    "id": opt.id,
                    "type": opt.optimization_type,
                    "category": opt.category,
                    "description": opt.description,
                    "potential_impact": opt.potential_impact,
                    "priority": opt.priority,
                    "roi_estimate": opt.roi_estimate,
                    "status": opt.status
                }
                for opt in optimizations
            ]
        }
    except Exception as e:
        logger.error(f"Ошибка получения оптимизаций: {e}")
        raise HTTPException(status_code=500, detail="Ошибка получения оптимизаций")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8004) 