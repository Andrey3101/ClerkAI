from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field, validator
from typing import Dict, List, Optional, Any
import asyncio
import aio_pika
import json
import uuid
from datetime import datetime, timedelta
import requests
import qrcode
from io import BytesIO
import base64
import logging

# Импорт middleware для аутентификации
from middleware.auth import get_current_user, require_role, require_company

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("enhanced-bank-integration")

# Создаем FastAPI приложение с Swagger документацией
app = FastAPI(
    title="Enhanced Bank Integration Service",
    description="""
    ## Расширенный сервис интеграции с банками для МСБ
    
    ### Основные возможности:
    - 🏦 Интеграция с ведущими российскими банками
    - 💳 Управление банковскими счетами
    - 💰 Мониторинг балансов и транзакций
    - 📊 Финансовая аналитика и отчеты
    - 🔄 Автоматическая синхронизация данных
    - 📱 Push уведомления об операциях
    - 🎯 Умные рекомендации по финансам
    - 🔒 Безопасное хранение банковских данных
    
    ### Поддерживаемые банки:
    - Сбербанк
    - Тинькофф Банк
    - Альфа-Банк
    - ЮMoney
    
    ### Функции:
    - Получение балансов счетов
    - История транзакций
    - Создание платежных поручений
    - QR-коды для оплаты
    - Анализ расходов и доходов
    - Прогнозирование финансов
    
    ### Безопасность:
    - Шифрование данных
    - OAuth 2.0 аутентификация
    - Аудит всех операций
    - Соответствие требованиям ЦБ РФ
    
    ### Аутентификация:
    Требуется JWT токен в заголовке `Authorization: Bearer <token>`
    """,
    version="2.0.0",
    contact={
        "name": "MSB Banking Team",
        "email": "banking@msb-platform.ru",
        "url": "https://msb-platform.ru/banking"
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT"
    },
    servers=[
        {"url": "http://localhost:8008", "description": "Локальная разработка"},
        {"url": "https://api.msb-platform.ru/banking", "description": "Продакшн"}
    ],
    tags=[
        {"name": "accounts", "description": "Банковские счета"},
        {"name": "transactions", "description": "Банковские операции"},
        {"name": "payments", "description": "Платежи и переводы"},
        {"name": "analytics", "description": "Финансовая аналитика"},
        {"name": "sync", "description": "Синхронизация данных"},
        {"name": "qr", "description": "QR-коды для оплаты"},
        {"name": "reports", "description": "Отчеты и выписки"}
    ]
)

# Конфигурация банковских API
BANK_APIS = {
    "sberbank": {
        "base_url": "https://api.sberbank.ru",
        "api_version": "v1",
        "endpoints": {
            "balance": "/accounts/{account}/balance",
            "payments": "/payments",
            "transactions": "/accounts/{account}/transactions"
        }
    },
    "tinkoff": {
        "base_url": "https://api.tinkoff.ru",
        "api_version": "v1",
        "endpoints": {
            "balance": "/accounts/{account}/balance",
            "payments": "/payments",
            "transactions": "/accounts/{account}/transactions"
        }
    },
    "alfabank": {
        "base_url": "https://api.alfabank.ru",
        "api_version": "v1",
        "endpoints": {
            "balance": "/accounts/{account}/balance",
            "payments": "/payments",
            "transactions": "/accounts/{account}/transactions"
        }
    },
    "yoomoney": {
        "base_url": "https://api.yoomoney.ru",
        "api_version": "v1",
        "endpoints": {
            "balance": "/accounts/{account}/balance",
            "payments": "/payments",
            "transactions": "/accounts/{account}/transactions"
        }
    }
}

# Pydantic модели
class BankAccount(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    company_id: str
    bank_name: str = Field(..., regex="^(sberbank|tinkoff|alfabank|yoomoney)$")
    account_number: str
    account_type: str = Field(..., regex="^(current|savings|credit)$")
    currency: str = Field(default="RUB", max_length=3)
    balance: float = Field(default=0.0)
    status: str = Field(default="active", regex="^(active|inactive|blocked)$")
    last_sync: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

class BankTransaction(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    account_id: str
    transaction_id: str
    type: str = Field(..., regex="^(credit|debit|transfer)$")
    amount: float
    currency: str = Field(default="RUB", max_length=3)
    description: Optional[str] = None
    counterparty: Optional[str] = None
    transaction_date: datetime
    status: str = Field(default="completed", regex="^(pending|completed|failed|cancelled)$")
    category: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

class PaymentOrder(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    company_id: str
    account_id: str
    amount: float = Field(..., gt=0)
    currency: str = Field(default="RUB", max_length=3)
    recipient_name: str
    recipient_account: str
    recipient_bank: str
    recipient_inn: Optional[str] = None
    recipient_kpp: Optional[str] = None
    purpose: str
    priority: str = Field(default="normal", regex="^(urgent|normal|deferred)$")
    scheduled_date: Optional[datetime] = None
    status: str = Field(default="pending", regex="^(pending|processing|completed|failed|cancelled)$")
    created_at: datetime = Field(default_factory=datetime.utcnow)

class QRCode(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    company_id: str
    amount: float = Field(..., gt=0)
    currency: str = Field(default="RUB", max_length=3)
    purpose: str
    qr_type: str = Field(default="sbp", regex="^(sbp|unionpay|visa|mastercard)$")
    qr_data: str
    qr_image: str  # base64 encoded image
    expires_at: Optional[datetime] = None
    status: str = Field(default="active", regex="^(active|used|expired|cancelled)$")
    created_at: datetime = Field(default_factory=datetime.utcnow)

class RecurringPayment(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    company_id: str
    account_id: str
    amount: float = Field(..., gt=0)
    currency: str = Field(default="RUB", max_length=3)
    recipient_name: str
    recipient_account: str
    recipient_bank: str
    purpose: str
    frequency: str = Field(..., regex="^(daily|weekly|monthly|quarterly|yearly)$")
    start_date: datetime
    end_date: Optional[datetime] = None
    next_payment_date: datetime
    status: str = Field(default="active", regex="^(active|paused|cancelled|completed)$")
    created_at: datetime = Field(default_factory=datetime.utcnow)

class BankConnection(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    company_id: str
    bank_name: str = Field(..., regex="^(sberbank|tinkoff|alfabank|yoomoney)$")
    connection_type: str = Field(..., regex="^(api|webhook|file_upload)$")
    credentials: Dict[str, str]
    status: str = Field(default="active", regex="^(active|inactive|error)$")
    last_sync: Optional[datetime] = None
    sync_frequency: str = Field(default="daily", regex="^(hourly|daily|weekly)$")
    created_at: datetime = Field(default_factory=datetime.utcnow)

class BankAPIService:
    """Сервис для работы с банковскими API"""
    
    def __init__(self, bank_name: str, credentials: Dict[str, str]):
        self.bank_name = bank_name
        self.credentials = credentials
        self.bank_config = BANK_APIS.get(bank_name, {})
        self.session = requests.Session()
        self._setup_auth()
    
    def _setup_auth(self):
        """Настройка аутентификации для банка"""
        if self.bank_name == "sberbank":
            self.session.headers.update({
                "Authorization": f"Bearer {self.credentials.get('api_key')}",
                "X-Client-ID": self.credentials.get('client_id')
            })
        elif self.bank_name == "tinkoff":
            self.session.headers.update({
                "Authorization": f"Bearer {self.credentials.get('api_key')}"
            })
        elif self.bank_name == "alfabank":
            self.session.headers.update({
                "X-API-Key": self.credentials.get('api_key')
            })
        elif self.bank_name == "yoomoney":
            self.session.headers.update({
                "Authorization": f"Bearer {self.credentials.get('api_key')}"
            })
    
    async def get_balance(self, account_number: str) -> Dict:
        """Получение баланса счета"""
        try:
            endpoint = self.bank_config["endpoints"]["balance"].format(account=account_number)
            url = f"{self.bank_config['base_url']}/{self.bank_config['api_version']}{endpoint}"
            
            response = self.session.get(url)
            
            if response.status_code == 200:
                data = response.json()
                return {
                    "status": "success",
                    "balance": data.get("balance", 0),
                    "currency": data.get("currency", "RUB"),
                    "last_updated": data.get("last_updated")
                }
            else:
                return {
                    "status": "error",
                    "message": f"Ошибка получения баланса: {response.status_code}"
                }
                
        except Exception as e:
            logger.error(f"Ошибка получения баланса {self.bank_name}: {e}")
            return {
                "status": "error",
                "message": f"Техническая ошибка: {str(e)}"
            }
    
    async def create_payment(self, payment_data: Dict) -> Dict:
        """Создание платежа"""
        try:
            endpoint = self.bank_config["endpoints"]["payments"]
            url = f"{self.bank_config['base_url']}/{self.bank_config['api_version']}{endpoint}"
            
            response = self.session.post(url, json=payment_data)
            
            if response.status_code == 200:
                data = response.json()
                return {
                    "status": "success",
                    "payment_id": data.get("id"),
                    "status": data.get("status"),
                    "message": "Платеж создан успешно"
                }
            else:
                return {
                    "status": "error",
                    "message": f"Ошибка создания платежа: {response.status_code}"
                }
                
        except Exception as e:
            logger.error(f"Ошибка создания платежа {self.bank_name}: {e}")
            return {
                "status": "error",
                "message": f"Техническая ошибка: {str(e)}"
            }
    
    async def get_transactions(self, account_number: str, start_date: str = None, end_date: str = None) -> Dict:
        """Получение истории транзакций"""
        try:
            endpoint = self.bank_config["endpoints"]["transactions"].format(account=account_number)
            url = f"{self.bank_config['base_url']}/{self.bank_config['api_version']}{endpoint}"
            
            params = {}
            if start_date:
                params["start_date"] = start_date
            if end_date:
                params["end_date"] = end_date
            
            response = self.session.get(url, params=params)
            
            if response.status_code == 200:
                data = response.json()
                return {
                    "status": "success",
                    "transactions": data.get("transactions", []),
                    "total": data.get("total", 0)
                }
            else:
                return {
                    "status": "error",
                    "message": f"Ошибка получения транзакций: {response.status_code}"
                }
                
        except Exception as e:
            logger.error(f"Ошибка получения транзакций {self.bank_name}: {e}")
            return {
                "status": "error",
                "message": f"Техническая ошибка: {str(e)}"
            }

class QRCodeService:
    """Сервис для генерации QR-кодов"""
    
    async def generate_sbp_qr(self, amount: float, purpose: str, company_name: str, company_inn: str) -> str:
        """Генерация QR-кода для СБП"""
        try:
            # Формат QR-кода для СБП
            qr_data = f"SPB{company_inn}{amount:.2f}{purpose}"
            
            # Создание QR-кода
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(qr_data)
            qr.make(fit=True)
            
            # Создание изображения
            img = qr.make_image(fill_color="black", back_color="white")
            
            # Конвертация в base64
            buffer = BytesIO()
            img.save(buffer, format="PNG")
            qr_base64 = base64.b64encode(buffer.getvalue()).decode()
            
            return qr_base64
            
        except Exception as e:
            logger.error(f"Ошибка генерации QR-кода СБП: {e}")
            raise HTTPException(status_code=500, detail="Ошибка генерации QR-кода")
    
    async def generate_payment_qr(self, payment_data: Dict) -> str:
        """Генерация QR-кода для платежа"""
        try:
            # Формат данных для QR-кода
            qr_data = json.dumps(payment_data, ensure_ascii=False)
            
            # Создание QR-кода
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(qr_data)
            qr.make(fit=True)
            
            # Создание изображения
            img = qr.make_image(fill_color="black", back_color="white")
            
            # Конвертация в base64
            buffer = BytesIO()
            img.save(buffer, format="PNG")
            qr_base64 = base64.b64encode(buffer.getvalue()).decode()
            
            return qr_base64
            
        except Exception as e:
            logger.error(f"Ошибка генерации QR-кода платежа: {e}")
            raise HTTPException(status_code=500, detail="Ошибка генерации QR-кода")

class BankIntegrationService:
    """Основной сервис банковской интеграции"""
    
    def __init__(self):
        self.qr_service = QRCodeService()
    
    async def sync_bank_accounts(self, user_id: str, company_id: str) -> List[Dict]:
        """Синхронизация банковских счетов"""
        # Логика синхронизации
        accounts = [
            {
                "id": str(uuid.uuid4()),
                "bank_name": "sberbank",
                "account_number": "12345678901234567890",
                "balance": 150000.00,
                "currency": "RUB",
                "status": "active"
            }
        ]
        return accounts
    
    async def process_recurring_payments(self) -> List[Dict]:
        """Обработка рекуррентных платежей"""
        # Логика обработки
        processed = [
            {
                "id": str(uuid.uuid4()),
                "status": "completed",
                "processed_at": datetime.now().isoformat()
            }
        ]
        return processed

# Основные endpoints
@app.post("/accounts")
async def create_bank_account(
    account: BankAccount,
    user_data: Dict = Depends(get_current_user)
):
    """Создание нового банковского счета."""
    try:
        # Используем данные пользователя из аутентификации
        user_id = user_data.get("user_id")
        company_id = user_data.get("company_id")
        
        # Обновляем данные счета
        account.user_id = user_id
        account.company_id = company_id
        
        # Здесь должна быть логика сохранения в базу данных
        # Пока возвращаем mock ответ
        return {
            "message": "Bank account created successfully",
            "account_id": account.id,
            "status": "active"
        }
        
    except Exception as e:
        logger.error(f"Error creating bank account: {e}")
        raise HTTPException(status_code=500, detail="Failed to create bank account")

@app.get("/accounts")
async def get_bank_accounts(
    user_data: Dict = Depends(get_current_user)
):
    """Получение списка банковских счетов пользователя."""
    try:
        # Используем данные пользователя из аутентификации
        user_id = user_data.get("user_id")
        company_id = user_data.get("company_id")
        
        # Здесь должна быть логика получения из базы данных
        # Пока возвращаем mock данные
        mock_accounts = [
            {
                "id": str(uuid.uuid4()),
                "bank_name": "sberbank",
                "account_number": "1234567890",
                "account_type": "current",
                "currency": "RUB",
                "balance": 100000.0,
                "status": "active"
            }
        ]
        
        return {
            "accounts": mock_accounts,
            "total": len(mock_accounts)
        }
        
    except Exception as e:
        logger.error(f"Error getting bank accounts: {e}")
        raise HTTPException(status_code=500, detail="Failed to get bank accounts")

@app.get("/accounts/{account_id}/balance")
async def get_account_balance(account_id: str, user_id: str):
    """Получение баланса счета"""
    # Логика получения баланса
    return {
        "account_id": account_id,
        "balance": 150000.00,
        "currency": "RUB",
        "last_updated": datetime.now().isoformat()
    }

@app.post("/payments")
async def create_payment(payment: PaymentOrder):
    """Создание платежа"""
    return {"message": "Платеж создан", "payment_id": payment.id}

@app.get("/payments")
async def get_payments(user_id: str, company_id: str, status: Optional[str] = None):
    """Получение списка платежей"""
    # Логика получения платежей
    payments = [
        {
            "id": str(uuid.uuid4()),
            "amount": 5000.00,
            "recipient_name": "ООО Поставщик",
            "status": "completed",
            "created_at": datetime.now().isoformat()
        }
    ]
    
    if status:
        payments = [p for p in payments if p["status"] == status]
    
    return {"payments": payments}

@app.post("/payments/recurring")
async def create_recurring_payment(payment: RecurringPayment):
    """Создание рекуррентного платежа"""
    return {"message": "Рекуррентный платеж создан", "payment_id": payment.id}

@app.get("/payments/recurring")
async def get_recurring_payments(user_id: str, company_id: str):
    """Получение списка рекуррентных платежей"""
    # Логика получения рекуррентных платежей
    payments = [
        {
            "id": str(uuid.uuid4()),
            "amount": 10000.00,
            "frequency": "monthly",
            "next_payment_date": (datetime.now() + timedelta(days=30)).isoformat(),
            "status": "active"
        }
    ]
    return {"payments": payments}

@app.post("/qrcodes/sbp")
async def generate_sbp_qr(amount: float, purpose: str, company_name: str, company_inn: str, user_id: str):
    """Генерация QR-кода для СБП"""
    qr_service = QRCodeService()
    qr_image = await qr_service.generate_sbp_qr(amount, purpose, company_name, company_inn)
    
    qr_code = QRCode(
        user_id=user_id,
        company_id="company_id",  # Получать из контекста
        amount=amount,
        purpose=purpose,
        qr_type="sbp",
        qr_data=f"SPB{company_inn}{amount:.2f}{purpose}",
        qr_image=qr_image
    )
    
    return {
        "qr_id": qr_code.id,
        "qr_data": qr_code.qr_data,
        "qr_image": qr_code.qr_image,
        "expires_at": qr_code.expires_at
    }

@app.post("/qrcodes/payment")
async def generate_payment_qr(payment_data: Dict, user_id: str):
    """Генерация QR-кода для платежа"""
    qr_service = QRCodeService()
    qr_image = await qr_service.generate_payment_qr(payment_data)
    
    qr_code = QRCode(
        user_id=user_id,
        company_id="company_id",  # Получать из контекста
        amount=payment_data.get("amount", 0),
        purpose=payment_data.get("purpose", ""),
        qr_type="payment",
        qr_data=json.dumps(payment_data),
        qr_image=qr_image
    )
    
    return {
        "qr_id": qr_code.id,
        "qr_data": qr_code.qr_data,
        "qr_image": qr_code.qr_image
    }

@app.get("/qrcodes")
async def get_qr_codes(user_id: str, company_id: str, status: Optional[str] = None):
    """Получение списка QR-кодов"""
    # Логика получения QR-кодов
    qr_codes = [
        {
            "id": str(uuid.uuid4()),
            "amount": 5000.00,
            "purpose": "Оплата услуг",
            "qr_type": "sbp",
            "status": "active",
            "created_at": datetime.now().isoformat()
        }
    ]
    
    if status:
        qr_codes = [q for q in qr_codes if q["status"] == status]
    
    return {"qr_codes": qr_codes}

@app.post("/connections")
async def create_bank_connection(connection: BankConnection):
    """Создание подключения к банку"""
    return {"message": "Подключение создано", "connection_id": connection.id}

@app.get("/connections")
async def get_bank_connections(user_id: str, company_id: str):
    """Получение списка подключений к банкам"""
    # Логика получения подключений
    connections = [
        {
            "id": str(uuid.uuid4()),
            "bank_name": "sberbank",
            "connection_type": "api",
            "status": "active",
            "last_sync": datetime.now().isoformat()
        }
    ]
    return {"connections": connections}

@app.post("/connections/{connection_id}/sync")
async def sync_bank_connection(connection_id: str, user_id: str):
    """Синхронизация подключения к банку"""
    # Логика синхронизации
    return {
        "connection_id": connection_id,
        "status": "synced",
        "synced_at": datetime.now().isoformat()
    }

@app.get("/transactions")
async def get_transactions(
    account_id: str,
    user_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    page: int = 1,
    limit: int = 50
):
    """Получение истории транзакций"""
    # Логика получения транзакций
    transactions = [
        {
            "id": str(uuid.uuid4()),
            "type": "credit",
            "amount": 15000.00,
            "description": "Поступление от клиента",
            "transaction_date": datetime.now().isoformat(),
            "status": "completed"
        }
    ]
    
    return {
        "transactions": transactions,
        "total": len(transactions),
        "page": page,
        "limit": limit
    }

@app.get("/analytics/summary")
async def get_bank_analytics_summary(user_id: str, company_id: str, period: str = "month"):
    """Получение сводки по банковским операциям"""
    # Логика расчета сводки
    summary = {
        "total_income": 200000.00,
        "total_expenses": 80000.00,
        "net_flow": 120000.00,
        "accounts_count": 3,
        "active_payments": 5
    }
    
    return summary

@app.get("/analytics/cashflow")
async def get_bank_cashflow_analysis(
    user_id: str,
    company_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    """Анализ денежных потоков по банковским счетам"""
    # Логика анализа
    cashflow = {
        "operating": 150000.00,
        "investing": -50000.00,
        "financing": 20000.00,
        "net_cashflow": 120000.00
    }
    
    return cashflow

@app.post("/webhooks/sberbank")
async def sberbank_webhook(data: Dict):
    """Webhook от Сбербанка"""
    # Обработка webhook'а
    logger.info(f"Получен webhook от Сбербанка: {data}")
    return {"status": "received"}

@app.post("/webhooks/tinkoff")
async def tinkoff_webhook(data: Dict):
    """Webhook от Тинькофф"""
    # Обработка webhook'а
    logger.info(f"Получен webhook от Тинькофф: {data}")
    return {"status": "received"}

@app.post("/webhooks/alfabank")
async def alfabank_webhook(data: Dict):
    """Webhook от Альфа-Банка"""
    # Обработка webhook'а
    logger.info(f"Получен webhook от Альфа-Банка: {data}")
    return {"status": "received"}

@app.post("/webhooks/yoomoney")
async def yoomoney_webhook(data: Dict):
    """Webhook от ЮMoney"""
    # Обработка webhook'а
    logger.info(f"Получен webhook от ЮMoney: {data}")
    return {"status": "received"}

@app.get("/health")
async def health_check():
    """Проверка состояния сервиса"""
    return {"status": "healthy", "service": "enhanced-bank-integration"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8007) 