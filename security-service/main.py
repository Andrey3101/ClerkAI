from fastapi import FastAPI, Depends, HTTPException, status, Request, Response, Query
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy import create_engine, Column, String, DateTime, Text, Boolean, Integer, JSON
from sqlalchemy.ext.declarative import declarative_base
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import logging
import asyncio
import jwt
import bcrypt
import hashlib
import hmac
import secrets
import time
import json
import redis.asyncio as redis
from enum import Enum
import structlog
from prometheus_client import Counter, Histogram, Gauge
import re
import ipaddress
from dataclasses import dataclass
import aiohttp
import aiomcache
import aiocache
from aiocache import cached, Cache
from aiocache.serializers import PickleSerializer
import pickle
import zlib

# Импорт middleware для аутентификации
from middleware.auth import get_current_user, require_role, require_company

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
    title="Enhanced Security Service",
    description="""
    ## Расширенный сервис безопасности для МСБ
    
    ### Основные возможности:
    - 🔐 Расширенная аутентификация и авторизация
    - 🛡️ Защита от атак и угроз
    - 🔒 Управление сессиями и токенами
    - 📊 Аудит безопасности и логирование
    - 🚫 Rate limiting и блокировка подозрительных IP
    - 🔍 Мониторинг безопасности в реальном времени
    - 🎯 Адаптивная безопасность с AI
    - 📱 Двухфакторная аутентификация
    
    ### Безопасность:
    - JWT токены с refresh механизмом
    - Хеширование паролей (bcrypt)
    - Защита от брутфорс атак
    - Фильтрация подозрительных запросов
    - CORS политики
    - Trusted hosts
    
    ### Мониторинг:
    - Prometheus метрики
    - Структурированное логирование
    - Алерты безопасности
    - Анализ поведения пользователей
    
    ### Аутентификация:
    Требуется JWT токен в заголовке `Authorization: Bearer <token>`
    """,
    version="2.0.0",
    contact={
        "name": "MSB Security Team",
        "email": "security@msb-platform.ru",
        "url": "https://msb-platform.ru/security"
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT"
    },
    servers=[
        {"url": "http://localhost:8007", "description": "Локальная разработка"},
        {"url": "https://api.msb-platform.ru/security", "description": "Продакшн"}
    ],
    tags=[
        {"name": "security", "description": "Основные функции безопасности"},
        {"name": "auth", "description": "Аутентификация и авторизация"},
        {"name": "sessions", "description": "Управление сессиями"},
        {"name": "monitoring", "description": "Мониторинг безопасности"},
        {"name": "audit", "description": "Аудит и логирование"},
        {"name": "threats", "description": "Защита от угроз"},
        {"name": "cache", "description": "Кэширование безопасности"}
    ]
)

# Подключения к базе данных
engine = create_engine("postgresql://postgres:password@localhost:5432/security_db")
SessionLocal = sessionmaker(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Многоуровневый кэш
class MultiLevelCache:
    """Многоуровневый кэш с оптимизацией производительности."""
    
    def __init__(self):
        self.l1_cache = {}  # In-memory кэш (самый быстрый)
        self.l2_redis = None  # Redis кэш (быстрый)
        self.l3_redis = None  # Redis кэш (медленный, но с большим TTL)
        self.l4_memcached = None  # Memcached кэш (самый медленный, но с большим объемом)
        self.stats = {
            "l1": {"hits": 0, "misses": 0, "size_bytes": 0, "keys_count": 0},
            "l2": {"hits": 0, "misses": 0, "size_bytes": 0, "keys_count": 0},
            "l3": {"hits": 0, "misses": 0, "size_bytes": 0, "keys_count": 0},
            "l4": {"hits": 0, "misses": 0, "size_bytes": 0, "keys_count": 0}
        }
    
    async def startup(self):
        """Инициализация кэш-слоев."""
        try:
            # Подключение к Redis
            self.l2_redis = redis.Redis.from_url(CACHE_CONFIG["redis_url"], decode_responses=False)
            self.l3_redis = redis.Redis.from_url(CACHE_CONFIG["redis_url"], decode_responses=False)
            
            # Подключение к Memcached
            self.l4_memcached = aiomcache.Client(CACHE_CONFIG["memcached_url"].split(":")[0], 
                                                int(CACHE_CONFIG["memcached_url"].split(":")[1]))
            
            logger.info("Multi-level cache initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize cache layers: {e}")
    
    async def shutdown(self):
        """Завершение работы кэш-слоев."""
        try:
            if self.l2_redis:
                await self.l2_redis.close()
            if self.l3_redis:
                await self.l3_redis.close()
            if self.l4_memcached:
                await self.l4_memcached.close()
            
            logger.info("Multi-level cache shut down successfully")
            
        except Exception as e:
            logger.error(f"Error during cache shutdown: {e}")
    
    async def get(self, key: str, service: str = "default") -> Optional[Any]:
        """Получение значения из кэша."""
        cache_key = f"{service}:{key}"
        
        # L1 - In-memory кэш
        if cache_key in self.l1_cache:
            self.stats["l1"]["hits"] += 1
            CACHE_HITS.labels(level="l1", service=service).inc()
            return self.l1_cache[cache_key]["data"]
        
        self.stats["l1"]["misses"] += 1
        CACHE_MISSES.labels(level="l1", service=service).inc()
        
        # L2 - Redis кэш
        try:
            value = await self.l2_redis.get(cache_key)
            if value:
                # Декомпрессия если необходимо
                if value.startswith(b"compressed:"):
                    compressed_data = value[11:]
                    decompressed_data = zlib.decompress(compressed_data)
                    data = pickle.loads(decompressed_data)
                else:
                    data = pickle.loads(value)
                
                # Кэширование в L1
                self.l1_cache[cache_key] = {
                    "data": data,
                    "expires_at": time.time() + CACHE_CONFIG["l1_ttl"]
                }
                
                self.stats["l2"]["hits"] += 1
                CACHE_HITS.labels(level="l2", service=service).inc()
                return data
            
            self.stats["l2"]["misses"] += 1
            CACHE_MISSES.labels(level="l2", service=service).inc()
            
        except Exception as e:
            logger.error(f"L2 cache error: {e}")
        
        # L3 - Redis кэш с большим TTL
        try:
            value = await self.l3_redis.get(cache_key)
            if value:
                if value.startswith(b"compressed:"):
                    compressed_data = value[11:]
                    decompressed_data = zlib.decompress(compressed_data)
                    data = pickle.loads(decompressed_data)
                else:
                    data = pickle.loads(value)
                
                # Кэширование в L1 и L2
                self.l1_cache[cache_key] = {
                    "data": data,
                    "expires_at": time.time() + CACHE_CONFIG["l1_ttl"]
                }
                
                await self.l2_redis.setex(cache_key, CACHE_CONFIG["l2_redis_ttl"], value)
                
                self.stats["l3"]["hits"] += 1
                CACHE_HITS.labels(level="l3", service=service).inc()
                return data
            
            self.stats["l3"]["misses"] += 1
            CACHE_MISSES.labels(level="l3", service=service).inc()
            
        except Exception as e:
            logger.error(f"L3 cache error: {e}")
        
        # L4 - Memcached кэш
        try:
            value = await self.l4_memcached.get(cache_key.encode())
            if value:
                data = pickle.loads(value)
                
                # Кэширование в верхних слоях
                self.l1_cache[cache_key] = {
                    "data": data,
                    "expires_at": time.time() + CACHE_CONFIG["l1_ttl"]
                }
                
                serialized_data = pickle.dumps(data)
                if len(serialized_data) > CACHE_CONFIG["compression_threshold"]:
                    compressed_data = zlib.compress(serialized_data)
                    await self.l2_redis.setex(cache_key, CACHE_CONFIG["l2_redis_ttl"], 
                                            b"compressed:" + compressed_data)
                else:
                    await self.l2_redis.setex(cache_key, CACHE_CONFIG["l2_redis_ttl"], serialized_data)
                
                self.stats["l4"]["hits"] += 1
                CACHE_HITS.labels(level="l4", service=service).inc()
                return data
            
            self.stats["l4"]["misses"] += 1
            CACHE_MISSES.labels(level="l4", service=service).inc()
            
        except Exception as e:
            logger.error(f"L4 cache error: {e}")
        
        return None
    
    async def set(self, key: str, value: Any, service: str = "default", ttl: Optional[int] = None) -> bool:
        """Установка значения в кэш."""
        cache_key = f"{service}:{key}"
        serialized_data = pickle.dumps(value)
        
        try:
            # L1 - In-memory кэш
            self.l1_cache[cache_key] = {
                "data": value,
                "expires_at": time.time() + (ttl or CACHE_CONFIG["l1_ttl"])
            }
            
            # L2 - Redis кэш
            if len(serialized_data) > CACHE_CONFIG["compression_threshold"]:
                compressed_data = zlib.compress(serialized_data)
                await self.l2_redis.setex(cache_key, ttl or CACHE_CONFIG["l2_redis_ttl"], 
                                        b"compressed:" + compressed_data)
            else:
                await self.l2_redis.setex(cache_key, ttl or CACHE_CONFIG["l2_redis_ttl"], serialized_data)
            
            # L3 - Redis кэш с большим TTL
            if len(serialized_data) > CACHE_CONFIG["compression_threshold"]:
                compressed_data = zlib.compress(serialized_data)
                await self.l3_redis.setex(cache_key, ttl or CACHE_CONFIG["l3_redis_ttl"], 
                                        b"compressed:" + compressed_data)
            else:
                await self.l3_redis.setex(cache_key, ttl or CACHE_CONFIG["l3_redis_ttl"], serialized_data)
            
            # L4 - Memcached кэш
            await self.l4_memcached.set(cache_key.encode(), serialized_data, 
                                       ttl or CACHE_CONFIG["l4_memcached_ttl"])
            
            CACHE_SET_OPERATIONS.labels(level="all", service=service).inc()
            return True
            
        except Exception as e:
            logger.error(f"Cache set error: {e}")
            return False
    
    async def delete(self, key: str, service: str = "default") -> bool:
        """Удаление значения из кэша."""
        cache_key = f"{service}:{key}"
        
        try:
            # Удаление из всех слоев
            if cache_key in self.l1_cache:
                del self.l1_cache[cache_key]
            
            await self.l2_redis.delete(cache_key)
            await self.l3_redis.delete(cache_key)
            await self.l4_memcached.delete(cache_key.encode())
            
            CACHE_DELETE_OPERATIONS.labels(level="all", service=service).inc()
            return True
            
        except Exception as e:
            logger.error(f"Cache delete error: {e}")
            return False
    
    async def invalidate_pattern(self, pattern: str, service: str = "default") -> int:
        """Инвалидация кэша по паттерну."""
        deleted_count = 0
        
        try:
            # Инвалидация L1
            keys_to_delete = [k for k in self.l1_cache.keys() if pattern in k]
            for key in keys_to_delete:
                del self.l1_cache[key]
                deleted_count += 1
            
            # Инвалидация Redis (L2, L3)
            async for key in self.l2_redis.scan_iter(match=f"{service}:*{pattern}*"):
                await self.l2_redis.delete(key)
                deleted_count += 1
            
            async for key in self.l3_redis.scan_iter(match=f"{service}:*{pattern}*"):
                await self.l3_redis.delete(key)
                deleted_count += 1
            
            # Инвалидация Memcached (L4)
            # Memcached не поддерживает поиск по паттерну, поэтому очищаем весь кэш
            await self.l4_memcached.flush_all()
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")
            return deleted_count
    
    def get_stats(self) -> Dict[str, CacheStats]:
        """Получение статистики кэша."""
        stats = {}
        
        for level, data in self.stats.items():
            total_requests = data["hits"] + data["misses"]
            hit_rate = data["hits"] / total_requests if total_requests > 0 else 0.0
            
            stats[level] = CacheStats(
                level=level,
                hits=data["hits"],
                misses=data["misses"],
                size_bytes=data["size_bytes"],
                keys_count=data["keys_count"],
                hit_rate=hit_rate
            )
        
        return stats

# Инициализация кэша
cache_service = MultiLevelCache()

# Сервис безопасности
class SecurityService:
    """Сервис безопасности с интеграцией кэширования."""
    
    def __init__(self):
        self.redis_client = None
        self.blocked_ips = set()
        self.rate_limits = {}
    
    async def startup(self):
        """Инициализация сервиса безопасности."""
        try:
            self.redis_client = redis.Redis.from_url(CACHE_CONFIG["redis_url"], decode_responses=True)
            
            # Загрузка заблокированных IP
            blocked_ips = await self.redis_client.smembers("blocked_ips")
            self.blocked_ips = set(blocked_ips)
            
            logger.info("Security service initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize security service: {e}")
    
    async def shutdown(self):
        """Завершение работы сервиса безопасности."""
        if self.redis_client:
            await self.redis_client.close()
    
    async def check_ip_security(self, ip_address: str) -> Dict[str, Any]:
        """Проверка безопасности IP адреса."""
        try:
            # Проверка кэша
            cache_key = f"ip_security:{ip_address}"
            cached_result = await cache_service.get(cache_key, "security")
            
            if cached_result:
                return cached_result
            
            # Проверка заблокированных IP
            is_blocked = ip_address in self.blocked_ips
            
            # Проверка подозрительной активности
            suspicious_activity = await self.check_suspicious_activity(ip_address)
            
            # Проверка rate limit
            rate_limit_status = await self.check_rate_limit(ip_address)
            
            result = {
                "ip_address": ip_address,
                "is_blocked": is_blocked,
                "suspicious_activity": suspicious_activity,
                "rate_limit_status": rate_limit_status,
                "risk_score": self.calculate_risk_score(is_blocked, suspicious_activity, rate_limit_status)
            }
            
            # Кэширование результата
            await cache_service.set(cache_key, result, "security", 300)  # 5 минут
            
            return result
            
        except Exception as e:
            logger.error(f"IP security check error: {e}")
            return {
                "ip_address": ip_address,
                "is_blocked": False,
                "suspicious_activity": False,
                "rate_limit_status": "normal",
                "risk_score": 0
            }
    
    async def check_suspicious_activity(self, ip_address: str) -> bool:
        """Проверка подозрительной активности."""
        try:
            # Проверка количества неудачных попыток входа
            failed_attempts = await self.redis_client.get(f"failed_login_attempts:{ip_address}")
            if failed_attempts and int(failed_attempts) > SECURITY_CONFIG["max_login_attempts"]:
                return True
            
            # Проверка подозрительных паттернов
            suspicious_patterns = await self.redis_client.get(f"suspicious_patterns:{ip_address}")
            if suspicious_patterns and int(suspicious_patterns) > 10:
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Suspicious activity check error: {e}")
            return False
    
    async def check_rate_limit(self, ip_address: str) -> str:
        """Проверка rate limit."""
        try:
            current_time = time.time()
            window_key = f"rate_limit:{ip_address}:{int(current_time / 60)}"
            
            request_count = await self.redis_client.get(window_key)
            if request_count and int(request_count) > 100:  # 100 запросов в минуту
                return "exceeded"
            
            return "normal"
            
        except Exception as e:
            logger.error(f"Rate limit check error: {e}")
            return "normal"
    
    def calculate_risk_score(self, is_blocked: bool, suspicious_activity: bool, rate_limit_status: str) -> int:
        """Расчет оценки риска."""
        score = 0
        
        if is_blocked:
            score += 100
        if suspicious_activity:
            score += 50
        if rate_limit_status == "exceeded":
            score += 25
        
        return min(score, 100)
    
    async def block_ip(self, ip_address: str, reason: str, duration: int = 3600) -> bool:
        """Блокировка IP адреса."""
        try:
            # Добавление в заблокированные IP
            self.blocked_ips.add(ip_address)
            await self.redis_client.sadd("blocked_ips", ip_address)
            
            # Установка TTL для блокировки
            await self.redis_client.expire(f"blocked_ip:{ip_address}", duration)
            
            # Логирование события
            await self.log_security_event("ip_blocked", "high", None, ip_address, 
                                        {"reason": reason, "duration": duration})
            
            # Инвалидация кэша
            await cache_service.invalidate_pattern(ip_address, "security")
            
            return True
            
        except Exception as e:
            logger.error(f"IP blocking error: {e}")
            return False
    
    async def log_security_event(self, event_type: str, severity: str, user_id: Optional[str], 
                                ip_address: str, details: Optional[Dict[str, Any]] = None):
        """Логирование события безопасности."""
        try:
            event = SecurityEvent(
                event_type=event_type,
                severity=severity,
                user_id=user_id,
                ip_address=ip_address,
                details=details
            )
            
            # Сохранение в базу данных
            db = SessionLocal()
            db.add(event)
            db.commit()
            db.close()
            
            # Обновление метрик
            SECURITY_VIOLATIONS.labels(type=event_type, severity=severity).inc()
            
        except Exception as e:
            logger.error(f"Security event logging error: {e}")

# Инициализация сервиса безопасности
security_service = SecurityService()

@app.on_event("startup")
async def startup_event():
    """Запуск сервиса."""
    await cache_service.startup()
    await security_service.startup()
    logger.info("Enhanced Security & Cache Service started")

@app.on_event("shutdown")
async def shutdown_event():
    """Завершение работы сервиса."""
    await cache_service.shutdown()
    await security_service.shutdown()
    logger.info("Enhanced Security & Cache Service shut down")

# Endpoints для кэширования
@app.post("/cache/set")
async def set_cache_value(
    request: CacheSetRequest,
    user_data: Dict = Depends(get_current_user)
):
    """Установка значения в кэш."""
    try:
        # Используем данные пользователя из аутентификации
        user_id = user_data.get("user_id")
        company_id = user_data.get("company_id")
        
        # Логируем операцию
        logger.info("Cache set operation", 
                   user_id=user_id, 
                   company_id=company_id, 
                   key=request.key, 
                   level=request.level)
        
        # Устанавливаем значение в соответствующий уровень кэша
        if request.level == "l1":
            result = await cache_service.set_l1(request.key, request.value, request.ttl)
        elif request.level == "l2":
            result = await cache_service.set_l2(request.key, request.value, request.ttl)
        elif request.level == "l3":
            result = await cache_service.set_l3(request.key, request.value, request.ttl)
        elif request.level == "l4":
            result = await cache_service.set_l4(request.key, request.value, request.ttl)
        else:
            raise HTTPException(status_code=400, detail="Invalid cache level")
        
        CACHE_SET_OPERATIONS.labels(level=request.level, service="security").inc()
        
        return {"message": "Value cached successfully", "level": request.level, "key": request.key}
        
    except Exception as e:
        logger.error("Cache set error", error=str(e), user_id=user_data.get("user_id"))
        raise HTTPException(status_code=500, detail=f"Failed to set cache: {str(e)}")

@app.get("/cache/get/{key}")
async def get_cache_value(
    key: str,
    level: str = Query("l1", regex="^(l1|l2|l3|l4)$"),
    user_data: Dict = Depends(get_current_user)
):
    """Получение значения из кэша."""
    try:
        # Используем данные пользователя из аутентификации
        user_id = user_data.get("user_id")
        company_id = user_data.get("company_id")
        
        # Логируем операцию
        logger.info("Cache get operation", 
                   user_id=user_id, 
                   company_id=company_id, 
                   key=key, 
                   level=level)
        
        # Получаем значение из соответствующего уровня кэша
        if level == "l1":
            value = await cache_service.get_l1(key)
        elif level == "l2":
            value = await cache_service.get_l2(key)
        elif level == "l3":
            value = await cache_service.get_l3(key)
        elif level == "l4":
            value = await cache_service.get_l4(key)
        else:
            raise HTTPException(status_code=400, detail="Invalid cache level")
        
        if value is None:
            CACHE_MISSES.labels(level=level, service="security").inc()
            raise HTTPException(status_code=404, detail="Key not found in cache")
        
        CACHE_HITS.labels(level=level, service="security").inc()
        
        return {"key": key, "value": value, "level": level}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Cache get error", error=str(e), user_id=user_data.get("user_id"))
        raise HTTPException(status_code=500, detail=f"Failed to get from cache: {str(e)}")

@app.delete("/cache/delete/{key}")
async def delete_cache_value(
    key: str,
    service: str = Query("default"),
    _=Depends(require_role("admin"))
):
    """Удаление значения из кэша."""
    try:
        success = await cache_service.delete(key, service)
        
        if success:
            return {"message": "Value deleted successfully", "key": key}
        else:
            raise HTTPException(status_code=500, detail="Failed to delete value")
            
    except Exception as e:
        logger.error(f"Cache delete error: {e}")
        raise HTTPException(status_code=500, detail="Cache operation failed")

@app.post("/cache/invalidate")
async def invalidate_cache(
    request: CacheInvalidationRequest,
    _=Depends(require_role("admin"))
):
    """Инвалидация кэша по паттерну."""
    try:
        deleted_count = await cache_service.invalidate_pattern(request.pattern, request.service)
        
        return {
            "message": "Cache invalidated successfully",
            "pattern": request.pattern,
            "deleted_count": deleted_count
        }
        
    except Exception as e:
        logger.error(f"Cache invalidation error: {e}")
        raise HTTPException(status_code=500, detail="Cache invalidation failed")

@app.get("/cache/stats")
async def get_cache_stats(_=Depends(require_role("admin"))):
    """Получение статистики кэша."""
    try:
        stats = cache_service.get_stats()
        
        return {
            "cache_stats": stats,
            "total_hits": sum(s.hits for s in stats.values()),
            "total_misses": sum(s.misses for s in stats.values()),
            "overall_hit_rate": sum(s.hit_rate for s in stats.values()) / len(stats) if stats else 0
        }
        
    except Exception as e:
        logger.error(f"Cache stats error: {e}")
        raise HTTPException(status_code=500, detail="Failed to get cache stats")

# Endpoints для безопасности
@app.post("/security/events")
async def create_security_event(
    event: SecurityEventCreate,
    _=Depends(require_role("admin"))
):
    """Создание события безопасности."""
    try:
        await security_service.log_security_event(
            event.event_type,
            event.severity,
            event.user_id,
            event.ip_address,
            event.details
        )
        
        return {"message": "Security event logged successfully"}
        
    except Exception as e:
        logger.error(f"Security event creation error: {e}")
        raise HTTPException(status_code=500, detail="Failed to log security event")

@app.get("/security/ip/{ip_address}")
async def check_ip_security(
    ip_address: str,
    _=Depends(require_role("admin"))
):
    """Проверка безопасности IP адреса."""
    try:
        result = await security_service.check_ip_security(ip_address)
        return result
        
    except Exception as e:
        logger.error(f"IP security check error: {e}")
        raise HTTPException(status_code=500, detail="IP security check failed")

@app.post("/security/block-ip")
async def block_ip_address(
    ip_address: str = Query(...),
    reason: str = Query(...),
    duration: int = Query(3600, ge=60, le=86400),
    _=Depends(require_role("admin"))
):
    """Блокировка IP адреса."""
    try:
        success = await security_service.block_ip(ip_address, reason, duration)
        
        if success:
            return {"message": "IP blocked successfully", "ip_address": ip_address}
        else:
            raise HTTPException(status_code=500, detail="Failed to block IP")
            
    except Exception as e:
        logger.error(f"IP blocking error: {e}")
        raise HTTPException(status_code=500, detail="IP blocking failed")

@app.get("/security/events")
async def get_security_events(
    event_type: Optional[str] = None,
    severity: Optional[str] = None,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    _=Depends(require_role("admin"))
):
    """Получение событий безопасности."""
    try:
        db = SessionLocal()
        
        query = db.query(SecurityEvent)
        
        if event_type:
            query = query.filter(SecurityEvent.event_type == event_type)
        if severity:
            query = query.filter(SecurityEvent.severity == severity)
        
        total = query.count()
        events = query.order_by(SecurityEvent.timestamp.desc()).offset((page - 1) * limit).limit(limit).all()
        
        db.close()
        
        return {
            "events": [
                {
                    "id": e.id,
                    "event_type": e.event_type,
                    "severity": e.severity,
                    "user_id": e.user_id,
                    "ip_address": e.ip_address,
                    "timestamp": e.timestamp.isoformat(),
                    "details": e.details
                }
                for e in events
            ],
            "total": total,
            "page": page,
            "limit": limit
        }
        
    except Exception as e:
        logger.error(f"Security events retrieval error: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve security events")

@app.get("/security/policies")
async def get_security_policies(_=Depends(require_role("admin"))):
    """Получение политик безопасности."""
    try:
        db = SessionLocal()
        policies = db.query(SecurityPolicy).filter(SecurityPolicy.is_active == True).all()
        db.close()
        
        return {
            "policies": [
                {
                    "id": p.id,
                    "name": p.name,
                    "policy_type": p.policy_type,
                    "rules": p.rules,
                    "priority": p.priority
                }
                for p in policies
            ]
        }
        
    except Exception as e:
        logger.error(f"Security policies retrieval error: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve security policies")

@app.post("/security/policies")
async def create_security_policy(
    policy: SecurityPolicyCreate,
    _=Depends(require_role("admin"))
):
    """Создание политики безопасности."""
    try:
        db = SessionLocal()
        
        db_policy = SecurityPolicy(**policy.dict())
        db.add(db_policy)
        db.commit()
        db.refresh(db_policy)
        db.close()
        
        return {"id": db_policy.id, "message": "Security policy created successfully"}
        
    except Exception as e:
        logger.error(f"Security policy creation error: {e}")
        raise HTTPException(status_code=500, detail="Failed to create security policy")

@app.get("/health")
async def health_check():
    """Проверка состояния сервиса."""
    return {
        "status": "healthy",
        "service": "enhanced-security-cache-service",
        "timestamp": datetime.now().isoformat()
    }

# Middleware для CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8017) 