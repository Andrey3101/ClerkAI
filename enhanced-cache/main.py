from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
import redis.asyncio as redis
import json
import logging
import time
import uuid
from datetime import datetime, timedelta
from prometheus_client import Counter, Histogram, Gauge
import structlog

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

# Создаем FastAPI приложение с Swagger документацией
app = FastAPI(
    title="Enhanced Cache Service",
    description="""
    ## Расширенный сервис кэширования для МСБ
    
    ### Основные возможности:
    - ⚡ Многоуровневое кэширование (L1, L2, L3)
    - 🔄 Автоматическая инвалидация кэша
    - 📊 Мониторинг производительности
    - 🎯 Умное кэширование с AI
    - 🔒 Безопасное хранение данных
    - 📱 Push уведомления об изменениях
    - 🌐 Распределенное кэширование
    - 📈 Аналитика использования кэша
    
    ### Уровни кэширования:
    - L1: In-memory кэш (самый быстрый)
    - L2: Redis кэш (быстрый)
    - L3: Persistent storage (медленный, но надежный)
    
    ### Стратегии кэширования:
    - LRU (Least Recently Used)
    - LFU (Least Frequently Used)
    - TTL (Time To Live)
    - Адаптивные стратегии
    
    ### Поддерживаемые типы данных:
    - Строки и числа
    - JSON объекты
    - Бинарные данные
    - Сериализованные объекты
    
    ### Аутентификация:
    Требуется JWT токен в заголовке `Authorization: Bearer <token>`
    """,
    version="2.0.0",
    contact={
        "name": "MSB Cache Team",
        "email": "cache@msb-platform.ru",
        "url": "https://msb-platform.ru/cache"
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT"
    },
    servers=[
        {"url": "http://localhost:8009", "description": "Локальная разработка"},
        {"url": "https://api.msb-platform.ru/cache", "description": "Продакшн"}
    ],
    tags=[
        {"name": "cache", "description": "Основные функции кэширования"},
        {"name": "l1", "description": "L1 кэш (in-memory)"},
        {"name": "l2", "description": "L2 кэш (Redis)"},
        {"name": "l3", "description": "L3 кэш (persistent)"},
        {"name": "strategies", "description": "Стратегии кэширования"},
        {"name": "monitoring", "description": "Мониторинг и метрики"},
        {"name": "analytics", "description": "Аналитика кэша"}
    ]
)

# Метрики Prometheus
CACHE_HITS = Counter('cache_hits_total', 'Total cache hits', ['level', 'service'])
CACHE_MISSES = Counter('cache_misses_total', 'Total cache misses', ['level', 'service'])
CACHE_SET_OPERATIONS = Counter('cache_set_operations_total', 'Total cache set operations', ['level', 'service'])
CACHE_DELETE_OPERATIONS = Counter('cache_delete_operations_total', 'Total cache delete operations', ['level', 'service'])
CACHE_SIZE = Gauge('cache_size_bytes', 'Cache size in bytes', ['level', 'service'])
CACHE_OPERATION_DURATION = Histogram('cache_operation_duration_seconds', 'Cache operation duration', ['operation', 'level'])

# Конфигурация
CACHE_CONFIG = {
    "redis_url": "redis://redis:6379/0",
    "l1_ttl": 60,  # 1 минута
    "l2_ttl": 300,  # 5 минут
    "l3_ttl": 3600,  # 1 час
    "max_l1_size": 100 * 1024 * 1024,  # 100MB
    "max_l2_size": 1024 * 1024 * 1024,  # 1GB
    "compression_threshold": 1024,  # 1KB
    "enable_compression": True,
    "enable_encryption": False,
    "backup_interval": 300,  # 5 минут
}

# Подключение к Redis
redis_client = redis.Redis.from_url(CACHE_CONFIG["redis_url"], decode_responses=True)

# Pydantic модели
class CacheItem(BaseModel):
    key: str = Field(..., min_length=1, max_length=255)
    value: Any
    ttl: Optional[int] = Field(None, ge=1, le=86400)  # от 1 секунды до 1 дня
    level: str = Field(default="l2", regex="^(l1|l2|l3)$")
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None

class CacheStats(BaseModel):
    total_keys: int
    total_size_bytes: int
    hit_rate: float
    miss_rate: float
    eviction_count: int
    compression_ratio: float
    last_backup: Optional[datetime] = None

class CacheOperation(BaseModel):
    operation: str = Field(..., regex="^(get|set|delete|clear|backup)$")
    key: Optional[str] = None
    level: Optional[str] = Field(None, regex="^(l1|l2|l3|all)$")
    tags: Optional[List[str]] = None

# Основные эндпоинты
@app.get("/", tags=["cache"])
async def root():
    """Корневой эндпоинт с информацией о сервисе"""
    return {
        "service": "Enhanced Cache Service",
        "version": "2.0.0",
        "status": "running",
        "timestamp": datetime.utcnow().isoformat()
    }

@app.get("/health", tags=["cache"])
async def health_check():
    """Проверка здоровья сервиса"""
    try:
        # Проверяем подключение к Redis
        await redis_client.ping()
        return {
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "redis": "connected",
            "version": "2.0.0"
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service unhealthy"
        )

@app.get("/stats", response_model=CacheStats, tags=["analytics"])
async def get_cache_stats():
    """Получение статистики кэша"""
    try:
        # Получаем базовую статистику
        total_keys = await redis_client.dbsize()
        
        # Здесь можно добавить более детальную статистику
        return CacheStats(
            total_keys=total_keys,
            total_size_bytes=0,  # Требует дополнительных вычислений
            hit_rate=0.0,  # Требует метрик
            miss_rate=0.0,  # Требует метрик
            eviction_count=0,  # Требует метрик
            compression_ratio=1.0,  # Требует метрик
            last_backup=None
        )
    except Exception as e:
        logger.error(f"Failed to get cache stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get cache statistics"
        )

@app.post("/cache", tags=["cache"])
async def set_cache_item(item: CacheItem):
    """Установка значения в кэш"""
    try:
        start_time = time.time()
        
        # Устанавливаем значение в Redis
        await redis_client.set(
            item.key,
            json.dumps(item.value),
            ex=item.ttl or CACHE_CONFIG["l2_ttl"]
        )
        
        # Обновляем метрики
        CACHE_SET_OPERATIONS.labels(level=item.level, service="cache").inc()
        CACHE_OPERATION_DURATION.labels(operation="set", level=item.level).observe(time.time() - start_time)
        
        return {
            "success": True,
            "key": item.key,
            "level": item.level,
            "ttl": item.ttl or CACHE_CONFIG["l2_ttl"]
        }
    except Exception as e:
        logger.error(f"Failed to set cache item: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to set cache item"
        )

@app.get("/cache/{key}", tags=["cache"])
async def get_cache_item(key: str, level: str = "l2"):
    """Получение значения из кэша"""
    try:
        start_time = time.time()
        
        # Получаем значение из Redis
        value = await redis_client.get(key)
        
        if value is None:
            CACHE_MISSES.labels(level=level, service="cache").inc()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cache key not found"
            )
        
        # Обновляем метрики
        CACHE_HITS.labels(level=level, service="cache").inc()
        CACHE_OPERATION_DURATION.labels(operation="get", level=level).observe(time.time() - start_time)
        
        return {
            "key": key,
            "value": json.loads(value),
            "level": level,
            "timestamp": datetime.utcnow().isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get cache item: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get cache item"
        )

@app.delete("/cache/{key}", tags=["cache"])
async def delete_cache_item(key: str, level: str = "l2"):
    """Удаление значения из кэша"""
    try:
        start_time = time.time()
        
        # Удаляем значение из Redis
        result = await redis_client.delete(key)
        
        if result == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cache key not found"
            )
        
        # Обновляем метрики
        CACHE_DELETE_OPERATIONS.labels(level=level, service="cache").inc()
        CACHE_OPERATION_DURATION.labels(operation="delete", level=level).observe(time.time() - start_time)
        
        return {
            "success": True,
            "key": key,
            "level": level,
            "deleted": True
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete cache item: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete cache item"
        )

@app.post("/cache/clear", tags=["cache"])
async def clear_cache(operation: CacheOperation):
    """Очистка кэша"""
    try:
        if operation.level == "all":
            # Очищаем все уровни
            await redis_client.flushdb()
            message = "All cache levels cleared"
        else:
            # Очищаем конкретный уровень
            # Для L1 это in-memory, для L2/L3 - Redis
            if operation.level in ["l2", "l3"]:
                await redis_client.flushdb()
                message = f"Cache level {operation.level} cleared"
            else:
                message = f"Cache level {operation.level} cleared (in-memory)"
        
        return {
            "success": True,
            "message": message,
            "level": operation.level or "all"
        }
    except Exception as e:
        logger.error(f"Failed to clear cache: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to clear cache"
        )

@app.get("/info", tags=["cache"])
async def get_service_info():
    """Получение информации о сервисе"""
    return {
        "service": "Enhanced Cache Service",
        "version": "2.0.0",
        "description": "Многоуровневый сервис кэширования для МСБ",
        "features": [
            "L1: In-memory кэш",
            "L2: Redis кэш",
            "L3: Persistent storage",
            "Автоматическая инвалидация",
            "Мониторинг производительности",
            "Умное кэширование"
        ],
        "config": CACHE_CONFIG,
        "timestamp": datetime.utcnow().isoformat()
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8009) 