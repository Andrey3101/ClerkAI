from fastapi import FastAPI, Request, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
import httpx
import redis.asyncio as redis
import jwt
import time
import json
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import asyncio
from prometheus_client import Counter, Histogram, Gauge
import structlog
from pydantic import BaseModel, Field
import hashlib
import hmac
import base64

# Настройка логирования
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

# Метрики Prometheus
REQUEST_COUNT = Counter('gateway_requests_total', 'Total requests', ['method', 'endpoint', 'status'])
REQUEST_DURATION = Histogram('gateway_request_duration_seconds', 'Request duration')
ACTIVE_CONNECTIONS = Gauge('gateway_active_connections', 'Active connections')
RATE_LIMIT_EXCEEDED = Counter('gateway_rate_limit_exceeded', 'Rate limit exceeded')

# Конфигурация
GATEWAY_CONFIG = {
    "auth_service_url": "http://auth-service:8001",
    "rate_limit_requests": 100,  # запросов в минуту
    "rate_limit_window": 60,     # секунд
    "trusted_hosts": ["msb-platform.ru", "www.msb-platform.ru", "api.msb-platform.ru", "localhost"],
    "cors_origins": [
        "https://msb-platform.ru", 
        "https://www.msb-platform.ru", 
        "https://app.msb-platform.ru",
        "http://localhost:3000",
        "http://localhost:8080"
    ],
    "jwt_secret": os.getenv("JWT_SECRET", "your-super-secret-jwt-key-change-in-production"),
    "jwt_algorithm": "HS256",
    "cache_ttl": 300,            # 5 минут
    "circuit_breaker_threshold": 5,
    "circuit_breaker_timeout": 60,
    "retry_attempts": 3,
    "retry_delay": 1,
    "timeout": 30,
}

# Redis для кэширования и rate limiting
redis_client = redis.Redis.from_url("redis://redis:6379/0", decode_responses=True)

# Circuit breaker для сервисов
class CircuitBreaker:
    def __init__(self, service_name: str):
        self.service_name = service_name
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
    
    async def call(self, func, *args, **kwargs):
        if self.state == "OPEN":
            if time.time() - self.last_failure_time > GATEWAY_CONFIG["circuit_breaker_timeout"]:
                self.state = "HALF_OPEN"
            else:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Service {self.service_name} is temporarily unavailable"
                )
        
        try:
            result = await func(*args, **kwargs)
            if self.state == "HALF_OPEN":
                self.state = "CLOSED"
                self.failure_count = 0
            return result
        except Exception as e:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.failure_count >= GATEWAY_CONFIG["circuit_breaker_threshold"]:
                self.state = "OPEN"
            
            raise e

# Circuit breakers для каждого сервиса
circuit_breakers = {
    "auth": CircuitBreaker("auth-service"),
    "ai": CircuitBreaker("ai-service"),
    "financial": CircuitBreaker("financial-service"),
    "business": CircuitBreaker("ai-business-assistant"),
    "notifications": CircuitBreaker("smart-notifications"),
    "bank": CircuitBreaker("bank-integration"),
    "documents": CircuitBreaker("documents-service"),
    "tasks": CircuitBreaker("task-service"),
}

# Создаем FastAPI приложение с Swagger документацией
app = FastAPI(
    title="MSB API Gateway",
    description="""
    ## API Gateway для микросервисной архитектуры МСБ
    
    ### Основные возможности:
    - 🚪 Единая точка входа для всех API
    - 🔐 Централизованная аутентификация и авторизация
    - ⚡ Кэширование и оптимизация запросов
    - 🛡️ Rate limiting и защита от DDoS
    - 🔄 Circuit breaker для отказоустойчивости
    - 📊 Мониторинг и метрики
    - 🌐 CORS и безопасность
    - 📱 Адаптивная маршрутизация
    
    ### Поддерживаемые сервисы:
    - Auth Service (аутентификация)
    - AI Service (искусственный интеллект)
    - Documents Service (документы)
    - Task Service (задачи)
    - Financial Service (финансы)
    - Notification Service (уведомления)
    - Voice Assistant (голосовой помощник)
    
    ### Безопасность:
    - JWT токены
    - Rate limiting
    - IP фильтрация
    - CORS политики
    - Trusted hosts
    
    ### Мониторинг:
    - Prometheus метрики
    - Структурированное логирование
    - Трассировка запросов
    """,
    version="2.0.0",
    contact={
        "name": "MSB Gateway Team",
        "email": "gateway@msb-platform.ru",
        "url": "https://msb-platform.ru/gateway"
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT"
    },
    servers=[
        {"url": "http://localhost:8000", "description": "Локальная разработка"},
        {"url": "https://api.msb-platform.ru", "description": "Продакшн"}
    ],
    tags=[
        {"name": "gateway", "description": "Основные функции шлюза"},
        {"name": "auth", "description": "Аутентификация и авторизация"},
        {"name": "routing", "description": "Маршрутизация запросов"},
        {"name": "caching", "description": "Кэширование"},
        {"name": "monitoring", "description": "Мониторинг и метрики"},
        {"name": "security", "description": "Безопасность"}
    ]
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=GATEWAY_CONFIG["cors_origins"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With", "Accept", "Origin"],
    expose_headers=["Content-Length"],
    max_age=86400,  # 24 часа
)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=GATEWAY_CONFIG["trusted_hosts"]
)

# Модели данных
class ServiceRequest(BaseModel):
    service: str = Field(..., description="Название сервиса")
    endpoint: str = Field(..., description="Endpoint сервиса")
    method: str = Field(default="GET", description="HTTP метод")
    data: Optional[Dict[str, Any]] = Field(None, description="Данные для отправки")
    headers: Optional[Dict[str, str]] = Field(None, description="Дополнительные заголовки")

class ServiceResponse(BaseModel):
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None
    service: str
    endpoint: str
    timestamp: str
    response_time: float

# Сервис для аутентификации
class AuthService:
    def __init__(self):
        self.http_client = httpx.AsyncClient(timeout=10.0)
    
    async def verify_token(self, token: str) -> Dict[str, Any]:
        """Проверка JWT токена."""
        try:
            # Декодируем JWT
            payload = jwt.decode(
                token, 
                GATEWAY_CONFIG["jwt_secret"], 
                algorithms=[GATEWAY_CONFIG["jwt_algorithm"]]
            )
            
            # Проверяем срок действия
            if payload.get("exp") and payload["exp"] < time.time():
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token expired"
                )
            
            return payload
        except jwt.InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
    
    async def verify_permission(self, token: str, required_role: str) -> bool:
        """Проверка прав доступа."""
        try:
            payload = await self.verify_token(token)
            user_role = payload.get("role", "user")
            
            # Иерархия ролей
            role_hierarchy = {
                "user": 1,
                "manager": 2,
                "admin": 3,
                "super_admin": 4
            }
            
            required_level = role_hierarchy.get(required_role, 0)
            user_level = role_hierarchy.get(user_role, 0)
            
            return user_level >= required_level
        except Exception:
            return False

# Сервис для rate limiting
class RateLimitService:
    def __init__(self):
        self.redis = redis_client
    
    async def check_rate_limit(self, client_id: str) -> bool:
        """Проверка rate limit для клиента."""
        try:
            key = f"rate_limit:{client_id}"
            current_time = int(time.time())
            window_start = current_time - GATEWAY_CONFIG["rate_limit_window"]
            
            # Получаем количество запросов в окне
            requests = await self.redis.zrangebyscore(key, window_start, current_time)
            
            if len(requests) >= GATEWAY_CONFIG["rate_limit_requests"]:
                RATE_LIMIT_EXCEEDED.inc()
                return False
            
            # Добавляем текущий запрос
            await self.redis.zadd(key, {str(current_time): current_time})
            await self.redis.expire(key, GATEWAY_CONFIG["rate_limit_window"])
            
            return True
        except Exception as e:
            logger.error("Rate limit check failed", error=str(e))
            return True  # В случае ошибки пропускаем
    
    async def get_client_id(self, request: Request) -> str:
        """Получение идентификатора клиента."""
        # Приоритет: IP -> User-Agent -> X-Forwarded-For
        client_ip = request.client.host
        user_agent = request.headers.get("user-agent", "")
        forwarded_for = request.headers.get("x-forwarded-for", "")
        
        # Создаем уникальный идентификатор
        client_string = f"{client_ip}:{user_agent}:{forwarded_for}"
        return hashlib.md5(client_string.encode()).hexdigest()

# Сервис для кэширования
class CacheService:
    def __init__(self):
        self.redis = redis_client
    
    async def get(self, key: str) -> Optional[Any]:
        """Получение данных из кэша."""
        try:
            data = await self.redis.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error("Cache get failed", error=str(e))
            return None
    
    async def set(self, key: str, value: Any, ttl: int = None) -> bool:
        """Сохранение данных в кэш."""
        try:
            ttl = ttl or GATEWAY_CONFIG["cache_ttl"]
            await self.redis.setex(key, ttl, json.dumps(value))
            return True
        except Exception as e:
            logger.error("Cache set failed", error=str(e))
            return False
    
    async def delete(self, key: str) -> bool:
        """Удаление данных из кэша."""
        try:
            await self.redis.delete(key)
            return True
        except Exception as e:
            logger.error("Cache delete failed", error=str(e))
            return False
    
    async def invalidate_pattern(self, pattern: str) -> bool:
        """Инвалидация кэша по паттерну."""
        try:
            keys = await self.redis.keys(pattern)
            if keys:
                await self.redis.delete(*keys)
            return True
        except Exception as e:
            logger.error("Cache invalidation failed", error=str(e))
            return False

# Сервис для маршрутизации
class RoutingService:
    def __init__(self):
        self.service_urls = {
            "auth": "http://auth-service:8001",
            "ai": "http://ai-service:8002",
            "bot": "http://bot-service:8003",
            "financial": "http://financial-service:8004",
            "business": "http://ai-business-assistant:8005",
            "notifications": "http://smart-notifications:8006",
            "bank": "http://bank-integration:8007",
            "documents": "http://documents-service:8008",
            "tasks": "http://task-service:8009",
        }
        self.http_client = httpx.AsyncClient(timeout=30.0)
    
    async def route_request(
        self, 
        service: str, 
        endpoint: str, 
        method: str, 
        data: Optional[Dict] = None,
        headers: Optional[Dict] = None,
        token: Optional[str] = None
    ) -> ServiceResponse:
        """Маршрутизация запроса к сервису."""
        start_time = time.time()
        
        if service not in self.service_urls:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown service: {service}"
            )
        
        # Получаем circuit breaker для сервиса
        circuit_breaker = circuit_breakers.get(service)
        if not circuit_breaker:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Circuit breaker not found for service: {service}"
            )
        
        # Формируем URL
        url = f"{self.service_urls[service]}{endpoint}"
        
        # Подготавливаем заголовки
        request_headers = {
            "Content-Type": "application/json",
            "User-Agent": "API-Gateway/1.0"
        }
        
        if token:
            request_headers["Authorization"] = f"Bearer {token}"
        
        if headers:
            request_headers.update(headers)
        
        try:
            # Выполняем запрос через circuit breaker
            response = await circuit_breaker.call(
                self._make_request,
                method,
                url,
                data,
                request_headers
            )
            
            response_time = time.time() - start_time
            
            return ServiceResponse(
                success=True,
                data=response,
                service=service,
                endpoint=endpoint,
                timestamp=datetime.utcnow().isoformat(),
                response_time=response_time
            )
            
        except Exception as e:
            response_time = time.time() - start_time
            logger.error(
                "Request failed",
                service=service,
                endpoint=endpoint,
                error=str(e)
            )
            
            return ServiceResponse(
                success=False,
                error=str(e),
                service=service,
                endpoint=endpoint,
                timestamp=datetime.utcnow().isoformat(),
                response_time=response_time
            )
    
    async def _make_request(
        self, 
        method: str, 
        url: str, 
        data: Optional[Dict], 
        headers: Dict
    ) -> Any:
        """Выполнение HTTP запроса."""
        if method.upper() == "GET":
            response = await self.http_client.get(url, headers=headers)
        elif method.upper() == "POST":
            response = await self.http_client.post(url, json=data, headers=headers)
        elif method.upper() == "PUT":
            response = await self.http_client.put(url, json=data, headers=headers)
        elif method.upper() == "DELETE":
            response = await self.http_client.delete(url, headers=headers)
        else:
            raise ValueError(f"Unsupported method: {method}")
        
        response.raise_for_status()
        return response.json()

# Инициализация сервисов
auth_service = AuthService()
rate_limit_service = RateLimitService()
cache_service = CacheService()
routing_service = RoutingService()

# Middleware для логирования и метрик
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    
    # Увеличиваем счетчик активных соединений
    ACTIVE_CONNECTIONS.inc()
    
    # Логируем запрос
    logger.info(
        "Request started",
        method=request.method,
        url=str(request.url),
        client_ip=request.client.host,
        user_agent=request.headers.get("user-agent")
    )
    
    try:
        response = await call_next(request)
        
        # Логируем успешный ответ
        logger.info(
            "Request completed",
            method=request.method,
            url=str(request.url),
            status_code=response.status_code,
            duration=time.time() - start_time
        )
        
        # Обновляем метрики
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=str(request.url.path),
            status=response.status_code
        ).inc()
        
        REQUEST_DURATION.observe(time.time() - start_time)
        
        return response
        
    except Exception as e:
        # Логируем ошибку
        logger.error(
            "Request failed",
            method=request.method,
            url=str(request.url),
            error=str(e),
            duration=time.time() - start_time
        )
        
        # Обновляем метрики
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=str(request.url.path),
            status=500
        ).inc()
        
        raise
    finally:
        # Уменьшаем счетчик активных соединений
        ACTIVE_CONNECTIONS.dec()

# Middleware для rate limiting
@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    # Получаем идентификатор клиента
    client_id = await rate_limit_service.get_client_id(request)
    
    # Проверяем rate limit
    if not await rate_limit_service.check_rate_limit(client_id):
        logger.warning("Rate limit exceeded", client_id=client_id)
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "error": "Rate limit exceeded",
                "retry_after": GATEWAY_CONFIG["rate_limit_window"]
            }
        )
    
    return await call_next(request)

# Middleware для аутентификации
@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    # Пропускаем публичные endpoints
    public_paths = ["/health", "/metrics", "/docs", "/openapi.json"]
    if any(request.url.path.startswith(path) for path in public_paths):
        return await call_next(request)
    
    # Проверяем токен
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header"
        )
    
    token = auth_header.split(" ")[1]
    
    try:
        # Проверяем токен
        payload = await auth_service.verify_token(token)
        
        # Добавляем информацию о пользователе в request state
        request.state.user = payload
        
        return await call_next(request)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Authentication failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed"
        )

# Основные endpoints
@app.get("/health")
async def health_check():
    """Проверка здоровья API Gateway."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0"
    }

@app.get("/metrics")
async def metrics():
    """Prometheus метрики."""
    from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
    from fastapi.responses import Response
    
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )

@app.post("/api/{service}/{endpoint:path}")
async def proxy_request(
    service: str,
    endpoint: str,
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса к сервису."""
    # Проверяем права доступа для защищенных endpoints
    if service in ["admin", "super_admin"] and user.get("role") not in ["admin", "super_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions"
        )
    
    # Проверяем кэш для GET запросов
    if request.method.upper() == "GET":
        cache_key = f"cache:{service}:{endpoint}:{hash(str(request.data))}"
        cached_response = await cache_service.get(cache_key)
        if cached_response:
            return ServiceResponse(
                success=True,
                data=cached_response,
                service=service,
                endpoint=endpoint,
                timestamp=datetime.utcnow().isoformat(),
                response_time=0.0,
                cached=True
            )
    
    # Маршрутируем запрос
    response = await routing_service.route_request(
        service=service,
        endpoint=f"/{endpoint}",
        method=request.method,
        data=request.data,
        headers=request.headers,
        token=request.headers.get("authorization", "").split(" ")[1] if request.headers.get("authorization") else None
    )
    
    # Кэшируем успешные GET ответы
    if request.method.upper() == "GET" and response.success:
        cache_key = f"cache:{service}:{endpoint}:{hash(str(request.data))}"
        await cache_service.set(cache_key, response.data)
    
    return response

# Специальные маршруты для AI сервисов
@app.post("/ai/analytics/{endpoint:path}")
async def ai_analytics_request(
    endpoint: str,
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса к AI Analytics сервису."""
    response = await routing_service.route_request(
        service="ai-analytics",
        endpoint=f"/ai/analytics/{endpoint}",
        method=request.method,
        data=request.data,
        headers=request.headers,
        token=request.headers.get("authorization", "").split(" ")[1] if request.headers.get("authorization") else None
    )
    return response

@app.post("/ai/business/{endpoint:path}")
async def ai_business_request(
    endpoint: str,
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса к AI Business сервису."""
    response = await routing_service.route_request(
        service="ai-business-assistant",
        endpoint=f"/ai/business/{endpoint}",
        method=request.method,
        data=request.data,
        headers=request.headers,
        token=request.headers.get("authorization", "").split(" ")[1] if request.headers.get("authorization") else None
    )
    return response

@app.get("/ai/analytics/{endpoint:path}")
async def ai_analytics_get_request(
    endpoint: str,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование GET запроса к AI Analytics сервису."""
    response = await routing_service.route_request(
        service="ai-analytics",
        endpoint=f"/ai/analytics/{endpoint}",
        method="GET"
    )
    return response

@app.get("/ai/business/{endpoint:path}")
async def ai_business_get_request(
    endpoint: str,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование GET запроса к AI Business сервису."""
    response = await routing_service.route_request(
        service="ai-business-assistant",
        endpoint=f"/ai/business/{endpoint}",
        method="GET"
    )
    return response

# Специальные маршруты для Document Service
@app.post("/reports")
async def create_report_request(
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на создание отчета."""
    response = await routing_service.route_request(
        service="documents-service",
        endpoint="/reports",
        method="POST",
        data=request.data,
        headers=request.headers,
        token=request.headers.get("authorization", "").split(" ")[1] if request.headers.get("authorization") else None
    )
    return response

# НОВЫЕ СПЕЦИАЛЬНЫЕ МАРШРУТЫ ДЛЯ AUTH-SERVICE
@app.post("/auth/register")
async def auth_register_request(
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на регистрацию."""
    response = await routing_service.route_request(
        service="auth",
        endpoint="/register",
        method="POST",
        data=request.data,
        headers=request.headers
    )
    return response

@app.post("/auth/login")
async def auth_login_request(
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на вход."""
    response = await routing_service.route_request(
        service="auth",
        endpoint="/login",
        method="POST",
        data=request.data,
        headers=request.headers
    )
    return response

@app.post("/auth/bank/connect")
async def auth_bank_connect_request(
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на подключение банковского счета."""
    response = await routing_service.route_request(
        service="auth",
        endpoint="/bank/connect",
        method="POST",
        data=request.data,
        headers=request.headers,
        token=request.headers.get("authorization", "").split(" ")[1] if request.headers.get("authorization") else None
    )
    return response

@app.get("/auth/bank/accounts")
async def auth_bank_accounts_request(
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на получение банковских счетов."""
    response = await routing_service.route_request(
        service="auth",
        endpoint="/bank/accounts",
        method="GET"
    )
    return response

@app.delete("/auth/bank/accounts/{connection_id}")
async def auth_bank_disconnect_request(
    connection_id: str,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на отключение банковского счета."""
    response = await routing_service.route_request(
        service="auth",
        endpoint=f"/bank/accounts/{connection_id}",
        method="DELETE"
    )
    return response

@app.post("/auth/bank/request-connection")
async def auth_bank_request_connection_request(
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на отправку запроса в банк."""
    response = await routing_service.route_request(
        service="auth",
        endpoint="/bank/request-connection",
        method="POST",
        data=request.data,
        headers=request.headers,
        token=request.headers.get("authorization", "").split(" ")[1] if request.headers.get("authorization") else None
    )
    return response

@app.get("/auth/bank/connection-status/{request_id}")
async def auth_bank_connection_status_request(
    request_id: str,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на получение статуса подключения."""
    response = await routing_service.route_request(
        service="auth",
        endpoint=f"/bank/connection-status/{request_id}",
        method="GET"
    )
    return response

@app.get("/reports")
async def get_reports_request(
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на получение отчетов."""
    response = await routing_service.route_request(
        service="documents-service",
        endpoint="/reports",
        method="GET"
    )
    return response

@app.get("/reports/{report_id}")
async def get_report_request(
    report_id: str,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на получение конкретного отчета."""
    response = await routing_service.route_request(
        service="documents-service",
        endpoint=f"/reports/{report_id}",
        method="GET"
    )
    return response

@app.put("/reports/{report_id}")
async def update_report_request(
    report_id: str,
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на обновление отчета."""
    response = await routing_service.route_request(
        service="documents-service",
        endpoint=f"/reports/{report_id}",
        method="PUT",
        data=request.data,
        headers=request.headers,
        token=request.headers.get("authorization", "").split(" ")[1] if request.headers.get("authorization") else None
    )
    return response

@app.post("/acts")
async def create_act_request(
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на создание акта."""
    response = await routing_service.route_request(
        service="documents-service",
        endpoint="/acts",
        method="POST",
        data=request.data,
        headers=request.headers,
        token=request.headers.get("authorization", "").split(" ")[1] if request.headers.get("authorization") else None
    )
    return response

@app.get("/acts")
async def get_acts_request(
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на получение актов."""
    response = await routing_service.route_request(
        service="documents-service",
        endpoint="/acts",
        method="GET"
    )
    return response

@app.get("/acts/{act_id}")
async def get_act_request(
    act_id: str,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на получение конкретного акта."""
    response = await routing_service.route_request(
        service="documents-service",
        endpoint=f"/acts/{act_id}",
        method="GET"
    )
    return response

@app.put("/acts/{act_id}")
async def update_act_request(
    act_id: str,
    request: ServiceRequest,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование запроса на обновление акта."""
    response = await routing_service.route_request(
        service="documents-service",
        endpoint=f"/acts/{act_id}",
        method="PUT",
        data=request.data,
        headers=request.headers,
        token=request.headers.get("authorization", "").split(" ")[1] if request.headers.get("authorization") else None
    )
    return response

@app.get("/api/{service}/{endpoint:path}")
async def proxy_get_request(
    service: str,
    endpoint: str,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Проксирование GET запроса к сервису."""
    # Проверяем кэш
    cache_key = f"cache:{service}:{endpoint}"
    cached_response = await cache_service.get(cache_key)
    if cached_response:
        return ServiceResponse(
            success=True,
            data=cached_response,
            service=service,
            endpoint=endpoint,
            timestamp=datetime.utcnow().isoformat(),
            response_time=0.0,
            cached=True
        )
    
    # Маршрутируем запрос
    response = await routing_service.route_request(
        service=service,
        endpoint=f"/{endpoint}",
        method="GET"
    )
    
    # Кэшируем успешные ответы
    if response.success:
        await cache_service.set(cache_key, response.data)
    
    return response

@app.delete("/cache/{pattern:path}")
async def invalidate_cache(
    pattern: str,
    user: Dict = Depends(lambda req: req.state.user)
):
    """Инвалидация кэша по паттерну."""
    # Только админы могут инвалидировать кэш
    if user.get("role") not in ["admin", "super_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions"
        )
    
    success = await cache_service.invalidate_pattern(pattern)
    
    return {
        "success": success,
        "pattern": pattern,
        "message": "Cache invalidated" if success else "Cache invalidation failed"
    }

@app.get("/services/status")
async def get_services_status():
    """Статус всех сервисов."""
    statuses = {}
    
    for service_name, circuit_breaker in circuit_breakers.items():
        statuses[service_name] = {
            "state": circuit_breaker.state,
            "failure_count": circuit_breaker.failure_count,
            "last_failure": circuit_breaker.last_failure_time,
            "url": routing_service.service_urls.get(service_name)
        }
    
    return statuses

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000) 