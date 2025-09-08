#!/bin/bash

# Скрипт добавления rate limiting для MSB Platform
set -e

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Rate limiting для Python сервисов (FastAPI)
create_python_rate_limiter() {
    log_info "Создание rate limiter для Python сервисов..."
    
    cat > rate_limiter.py << 'EOF'
import time
import asyncio
from typing import Dict, List, Optional
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
import redis.asyncio as redis
import logging

logger = logging.getLogger(__name__)

class RateLimiter:
    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        self.redis_client = redis.from_url(redis_url, decode_responses=True)
        self.default_limits = {
            "auth": {"requests": 100, "window": 60},  # 100 запросов в минуту
            "ai": {"requests": 50, "window": 60},     # 50 запросов в минуту
            "documents": {"requests": 200, "window": 60}, # 200 запросов в минуту
            "voice": {"requests": 30, "window": 60},   # 30 запросов в минуту
            "tasks": {"requests": 150, "window": 60},  # 150 запросов в минуту
            "default": {"requests": 100, "window": 60} # 100 запросов в минуту
        }
    
    async def check_rate_limit(self, client_ip: str, service: str = "default", endpoint: str = None) -> bool:
        """Проверка rate limit для клиента"""
        try:
            limit_config = self.default_limits.get(service, self.default_limits["default"])
            requests_limit = limit_config["requests"]
            window_seconds = limit_config["window"]
            
            # Создаем ключ для Redis
            key = f"rate_limit:{service}:{client_ip}"
            if endpoint:
                key += f":{endpoint}"
            
            current_time = time.time()
            window_start = current_time - window_seconds
            
            # Получаем текущие запросы из Redis
            pipeline = self.redis_client.pipeline()
            pipeline.zremrangebyscore(key, 0, window_start)
            pipeline.zadd(key, {str(current_time): current_time})
            pipeline.zcard(key)
            pipeline.expire(key, window_seconds)
            results = await pipeline.execute()
            
            current_requests = results[2]
            
            if current_requests > requests_limit:
                logger.warning(f"Rate limit exceeded for {client_ip} on {service}: {current_requests}/{requests_limit}")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error checking rate limit: {e}")
            # В случае ошибки Redis разрешаем запрос
            return True
    
    async def get_remaining_requests(self, client_ip: str, service: str = "default") -> Dict:
        """Получение информации о оставшихся запросах"""
        try:
            limit_config = self.default_limits.get(service, self.default_limits["default"])
            key = f"rate_limit:{service}:{client_ip}"
            
            current_time = time.time()
            window_start = current_time - limit_config["window"]
            
            # Очищаем старые записи и получаем количество
            await self.redis_client.zremrangebyscore(key, 0, window_start)
            current_requests = await self.redis_client.zcard(key)
            
            remaining = max(0, limit_config["requests"] - current_requests)
            
            return {
                "remaining": remaining,
                "limit": limit_config["requests"],
                "reset_time": current_time + limit_config["window"]
            }
            
        except Exception as e:
            logger.error(f"Error getting remaining requests: {e}")
            return {"remaining": 0, "limit": 0, "reset_time": 0}

# Глобальный экземпляр rate limiter
rate_limiter = RateLimiter()

async def rate_limit_middleware(request: Request, call_next):
    """Middleware для rate limiting"""
    client_ip = request.client.host
    service = request.url.path.split('/')[1] if len(request.url.path.split('/')) > 1 else "default"
    endpoint = request.url.path
    
    # Проверяем rate limit
    if not await rate_limiter.check_rate_limit(client_ip, service, endpoint):
        return JSONResponse(
            status_code=429,
            content={
                "error": "Rate limit exceeded",
                "message": "Too many requests. Please try again later.",
                "retry_after": 60
            },
            headers={
                "Retry-After": "60",
                "X-RateLimit-Limit": str(rate_limiter.default_limits.get(service, {}).get("requests", 100)),
                "X-RateLimit-Remaining": "0"
            }
        )
    
    # Получаем информацию о оставшихся запросах
    remaining_info = await rate_limiter.get_remaining_requests(client_ip, service)
    
    # Добавляем заголовки с информацией о rate limit
    response = await call_next(request)
    response.headers["X-RateLimit-Limit"] = str(remaining_info["limit"])
    response.headers["X-RateLimit-Remaining"] = str(remaining_info["remaining"])
    response.headers["X-RateLimit-Reset"] = str(int(remaining_info["reset_time"]))
    
    return response
EOF

    log_success "Rate limiter для Python сервисов создан"
}

# Rate limiting для Go сервисов
create_go_rate_limiter() {
    log_info "Создание rate limiter для Go сервисов..."
    
    cat > task-service/rate_limiter.go << 'EOF'
package main

import (
    "context"
    "net/http"
    "strconv"
    "time"
    
    "github.com/gin-gonic/gin"
    "github.com/go-redis/redis/v8"
    "golang.org/x/time/rate"
)

type RateLimiter struct {
    redisClient *redis.Client
    limiters    map[string]*rate.Limiter
}

type RateLimitConfig struct {
    Requests int
    Window   time.Duration
}

var defaultLimits = map[string]RateLimitConfig{
    "auth":      {Requests: 100, Window: time.Minute},
    "ai":        {Requests: 50, Window: time.Minute},
    "documents": {Requests: 200, Window: time.Minute},
    "voice":     {Requests: 30, Window: time.Minute},
    "tasks":     {Requests: 150, Window: time.Minute},
    "default":   {Requests: 100, Window: time.Minute},
}

func NewRateLimiter(redisAddr string) *RateLimiter {
    rdb := redis.NewClient(&redis.Options{
        Addr:     redisAddr,
        Password: "", // no password set
        DB:       0,  // use default DB
    })
    
    return &RateLimiter{
        redisClient: rdb,
        limiters:    make(map[string]*rate.Limiter),
    }
}

func (rl *RateLimiter) checkRateLimit(c *gin.Context) bool {
    clientIP := c.ClientIP()
    service := "tasks" // для task-service
    
    config := defaultLimits[service]
    key := "rate_limit:" + service + ":" + clientIP
    
    ctx := context.Background()
    
    // Проверяем количество запросов в Redis
    currentTime := time.Now().Unix()
    windowStart := currentTime - int64(config.Window.Seconds())
    
    // Очищаем старые записи
    rl.redisClient.ZRemRangeByScore(ctx, key, "0", strconv.FormatInt(windowStart, 10))
    
    // Добавляем текущий запрос
    rl.redisClient.ZAdd(ctx, key, &redis.Z{
        Score:  float64(currentTime),
        Member: currentTime,
    })
    
    // Устанавливаем TTL
    rl.redisClient.Expire(ctx, key, config.Window)
    
    // Получаем количество запросов
    count, err := rl.redisClient.ZCard(ctx, key).Result()
    if err != nil {
        // В случае ошибки Redis разрешаем запрос
        return true
    }
    
    if int(count) > config.Requests {
        // Rate limit превышен
        c.JSON(http.StatusTooManyRequests, gin.H{
            "error":       "Rate limit exceeded",
            "message":     "Too many requests. Please try again later.",
            "retry_after": int(config.Window.Seconds()),
        })
        c.Header("Retry-After", strconv.Itoa(int(config.Window.Seconds())))
        c.Header("X-RateLimit-Limit", strconv.Itoa(config.Requests))
        c.Header("X-RateLimit-Remaining", "0")
        return false
    }
    
    // Добавляем заголовки с информацией о rate limit
    remaining := config.Requests - int(count)
    c.Header("X-RateLimit-Limit", strconv.Itoa(config.Requests))
    c.Header("X-RateLimit-Remaining", strconv.Itoa(remaining))
    c.Header("X-RateLimit-Reset", strconv.FormatInt(currentTime+int64(config.Window.Seconds()), 10))
    
    return true
}

func (rl *RateLimiter) RateLimitMiddleware() gin.HandlerFunc {
    return func(c *gin.Context) {
        if !rl.checkRateLimit(c) {
            c.Abort()
            return
        }
        c.Next()
    }
}
EOF

    log_success "Rate limiter для Go сервисов создан"
}

# Rate limiting для Nginx
create_nginx_rate_limiting() {
    log_info "Создание rate limiting конфигурации для Nginx..."
    
    cat > nginx/rate_limiting.conf << 'EOF'
# Rate limiting конфигурация для Nginx

# Определяем зоны для rate limiting
limit_req_zone $binary_remote_addr zone=auth:10m rate=100r/m;
limit_req_zone $binary_remote_addr zone=ai:10m rate=50r/m;
limit_req_zone $binary_remote_addr zone=documents:10m rate=200r/m;
limit_req_zone $binary_remote_addr zone=voice:10m rate=30r/m;
limit_req_zone $binary_remote_addr zone=tasks:10m rate=150r/m;
limit_req_zone $binary_remote_addr zone=api:10m rate=100r/m;

# Определяем зоны для burst (всплески трафика)
limit_req_zone $binary_remote_addr zone=burst:10m rate=10r/s;

# Rate limiting для API Gateway
server {
    listen 80;
    server_name api.msb-platform.ru;
    
    # Rate limiting для разных сервисов
    location /api/auth/ {
        limit_req zone=auth burst=20 nodelay;
        limit_req_status 429;
        proxy_pass http://auth-service:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    location /api/ai/ {
        limit_req zone=ai burst=10 nodelay;
        limit_req_status 429;
        proxy_pass http://ai-service:8002;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    location /api/documents/ {
        limit_req zone=documents burst=30 nodelay;
        limit_req_status 429;
        proxy_pass http://documents-service:8003;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    location /api/voice/ {
        limit_req zone=voice burst=5 nodelay;
        limit_req_status 429;
        proxy_pass http://voice-assistant:8005;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    location /api/tasks/ {
        limit_req zone=tasks burst=25 nodelay;
        limit_req_status 429;
        proxy_pass http://task-service:8009;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    # Общий rate limiting для всех остальных API
    location /api/ {
        limit_req zone=api burst=15 nodelay;
        limit_req_status 429;
        proxy_pass http://api-gateway:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    # Обработка ошибок rate limiting
    error_page 429 /429.html;
    
    location = /429.html {
        root /usr/share/nginx/html;
        internal;
    }
}

# Конфигурация для обработки ошибок rate limiting
map $status $rate_limit_headers {
    429 "X-RateLimit-Limit: 100\r\nX-RateLimit-Remaining: 0\r\nRetry-After: 60";
    default "";
}

# Добавление заголовков rate limiting
add_header X-RateLimit-Limit $rate_limit_headers;
add_header X-RateLimit-Remaining $rate_limit_headers;
add_header Retry-After $rate_limit_headers;
EOF

    log_success "Nginx rate limiting конфигурация создана"
}

# Rate limiting для Redis
create_redis_rate_limiting() {
    log_info "Создание Redis конфигурации для rate limiting..."
    
    cat > redis/rate_limiting.lua << 'EOF'
-- Lua скрипт для rate limiting в Redis
-- Использование: redis-cli --eval rate_limiting.lua key window requests

local key = KEYS[1]
local window = tonumber(ARGV[1])
local max_requests = tonumber(ARGV[2])
local current_time = tonumber(ARGV[3])

-- Очищаем старые записи
redis.call('ZREMRANGEBYSCORE', key, 0, current_time - window)

-- Получаем количество текущих запросов
local current_requests = redis.call('ZCARD', key)

if current_requests >= max_requests then
    return {0, max_requests, current_time + window}
end

-- Добавляем текущий запрос
redis.call('ZADD', key, current_time, current_time)
redis.call('EXPIRE', key, window)

-- Возвращаем информацию о rate limit
return {max_requests - current_requests - 1, max_requests, current_time + window}
EOF

    log_success "Redis rate limiting скрипт создан"
}

# Создание инструкции по применению
create_rate_limiting_instructions() {
    log_info "Создание инструкции по применению rate limiting..."
    
    cat > RATE_LIMITING_INSTRUCTIONS.md << 'EOF'
# Инструкция по применению Rate Limiting

## Обзор

Rate limiting добавлен на нескольких уровнях для защиты от злоупотреблений.

## Уровни Rate Limiting

### 1. API Gateway (Python)
- Файл: `rate_limiter.py`
- Лимиты по сервисам:
  - Auth: 100 запросов/минуту
  - AI: 50 запросов/минуту
  - Documents: 200 запросов/минуту
  - Voice: 30 запросов/минуту
  - Tasks: 150 запросов/минуту
  - Default: 100 запросов/минуту

### 2. Task Service (Go)
- Файл: `task-service/rate_limiter.go`
- Лимит: 150 запросов/минуту
- Использует Redis для хранения состояния

### 3. Nginx (Proxy Level)
- Файл: `nginx/rate_limiting.conf`
- Дополнительная защита на уровне прокси
- Разные зоны для разных сервисов

### 4. Redis (Backend)
- Файл: `redis/rate_limiting.lua`
- Lua скрипт для точного контроля

## Применение

### Python сервисы (FastAPI)
```python
from rate_limiter import rate_limit_middleware

app = FastAPI()
app.middleware("http")(rate_limit_middleware)
```

### Go сервисы (Gin)
```go
import "rate_limiter"

func main() {
    r := gin.Default()
    limiter := rate_limiter.NewRateLimiter("redis:6379")
    r.Use(limiter.RateLimitMiddleware())
    // ... остальной код
}
```

### Nginx
```bash
# Включить конфигурацию
cp nginx/rate_limiting.conf /etc/nginx/conf.d/
nginx -s reload
```

## Настройка лимитов

### Изменение лимитов в Python
```python
# В rate_limiter.py
default_limits = {
    "auth": {"requests": 200, "window": 60},  # Увеличить до 200
    "ai": {"requests": 100, "window": 60},   # Увеличить до 100
    # ...
}
```

### Изменение лимитов в Go
```go
// В rate_limiter.go
var defaultLimits = map[string]RateLimitConfig{
    "tasks": {Requests: 300, Window: time.Minute}, // Увеличить до 300
    // ...
}
```

### Изменение лимитов в Nginx
```nginx
# В nginx/rate_limiting.conf
limit_req_zone $binary_remote_addr zone=auth:10m rate=200r/m; # Увеличить до 200
```

## Мониторинг

### Метрики Prometheus
- `gateway_rate_limit_exceeded` - количество превышений лимитов
- `gateway_requests_total` - общее количество запросов

### Логи
- Rate limit превышения логируются с уровнем WARNING
- Информация о rate limit добавляется в заголовки ответов

## Тестирование

### Проверка rate limiting
```bash
# Быстрые запросы для тестирования
for i in {1..110}; do
  curl -X GET http://localhost:8000/api/auth/health
done

# Ожидаемый результат: 429 после 100 запросов
```

### Проверка заголовков
```bash
curl -I http://localhost:8000/api/auth/health
# Должны быть заголовки:
# X-RateLimit-Limit: 100
# X-RateLimit-Remaining: 99
# X-RateLimit-Reset: 1234567890
```

## Troubleshooting

### Проблема: Слишком строгие лимиты
- Увеличьте лимиты в конфигурации
- Проверьте логи на ложные срабатывания

### Проблема: Redis недоступен
- Rate limiting отключается автоматически
- Запросы разрешаются в случае ошибки Redis

### Проблема: Высокая нагрузка на Redis
- Увеличьте TTL для ключей
- Используйте Redis кластер
- Рассмотрите альтернативные решения (in-memory)

## Безопасность

- Rate limiting защищает от DDoS атак
- Предотвращает злоупотребление API
- Защищает ресурсы сервера
- Обеспечивает справедливое использование API
EOF

    log_success "Инструкция по rate limiting создана"
}

# Основная функция
main() {
    log_info "Начинаем добавление rate limiting..."
    
    create_python_rate_limiter
    create_go_rate_limiter
    create_nginx_rate_limiting
    create_redis_rate_limiting
    create_rate_limiting_instructions
    
    log_success "Rate limiting добавлен!"
    log_info "Следующие шаги:"
    log_info "1. Примените rate limiting в каждом сервисе"
    log_info "2. Настройте Nginx конфигурацию"
    log_info "3. Протестируйте rate limiting"
    log_info "4. Проверьте инструкцию в RATE_LIMITING_INSTRUCTIONS.md"
}

main "$@" 