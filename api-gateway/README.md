# API Gateway для системы самозанятых

## Описание

API Gateway - это единая точка входа для всех микросервисов системы самозанятых. Он обеспечивает аутентификацию, авторизацию, rate limiting, кэширование и маршрутизацию запросов.

## Возможности

- 🔐 **Единая аутентификация** - JWT токены для всех сервисов
- 🚦 **Rate Limiting** - защита от DDoS атак
- 💾 **Кэширование** - Redis для быстрого доступа к данным
- 🔄 **Маршрутизация** - автоматическое направление запросов к нужным сервисам
- 🛡️ **Безопасность** - проверка прав доступа и валидация запросов
- 📊 **Мониторинг** - Prometheus метрики и структурированное логирование
- ⚡ **Circuit Breaker** - защита от сбоев сервисов

## Архитектура

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Клиент        │    │   API Gateway   │    │   Микросервисы  │
│                 │───▶│                 │───▶│                 │
│                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                              │
                              ▼
                       ┌─────────────────┐
                       │     Redis       │
                       │   (кэш, сессии) │
                       └─────────────────┘
```

## API Endpoints

### Основные

- `GET /health` - проверка здоровья сервиса
- `GET /metrics` - Prometheus метрики
- `GET /services/status` - статус всех сервисов

### Проксирование

- `POST /api/{service}/{endpoint}` - проксирование POST запросов
- `GET /api/{service}/{endpoint}` - проксирование GET запросов

### Кэширование

- `DELETE /cache/{pattern}` - инвалидация кэша по паттерну

## Конфигурация

### Переменные окружения

```bash
# Основные настройки
GATEWAY_CONFIG = {
    "auth_service_url": "http://auth-service:8001",
    "rate_limit_requests": 100,  # запросов в минуту
    "rate_limit_window": 60,     # секунд
    "jwt_secret": "your-super-secret-jwt-key",
    "cache_ttl": 300,            # 5 минут
    "circuit_breaker_threshold": 5,
    "circuit_breaker_timeout": 60,
}
```

### Поддерживаемые сервисы

- `auth` - сервис аутентификации (порт 8001)
- `ai` - AI сервис (порт 8002)
- `financial` - финансовый сервис (порт 8004)
- `business` - AI бизнес-ассистент (порт 8005)
- `notifications` - умные уведомления (порт 8006)
- `bank` - банковская интеграция (порт 8007)
- `documents` - сервис документов (порт 8008)
- `tasks` - сервис задач (порт 8009)

## Установка и запуск

### Локальная разработка

```bash
# Клонирование репозитория
git clone <repository-url>
cd api-gateway

# Установка зависимостей
pip install -r requirements.txt

# Настройка переменных окружения
cp .env.example .env
# Отредактируйте .env файл

# Запуск
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Docker

```bash
# Сборка образа
docker build -t api-gateway .

# Запуск контейнера
docker run -d \
  --name api-gateway \
  -p 8000:8000 \
  -e REDIS_URL=redis://localhost:6379/0 \
  api-gateway
```

### Docker Compose

```bash
# Запуск всех сервисов
docker-compose up -d

# Просмотр логов
docker-compose logs -f api-gateway
```

## Безопасность

### Аутентификация

Все запросы (кроме `/health`, `/metrics`) требуют JWT токен в заголовке:

```bash
Authorization: Bearer <jwt-token>
```

### Rate Limiting

- **По IP адресу**: 100 запросов в минуту
- **По пользователю**: настраивается индивидуально
- **Блокировка**: автоматическая при превышении лимитов

### Circuit Breaker

- **Порог ошибок**: 5 последовательных ошибок
- **Время блокировки**: 60 секунд
- **Автоматическое восстановление**: после таймаута

## Мониторинг

### Prometheus метрики

- `gateway_requests_total` - общее количество запросов
- `gateway_request_duration_seconds` - время обработки запросов
- `gateway_active_connections` - активные соединения
- `gateway_rate_limit_exceeded` - превышения rate limit

### Логирование

Структурированные логи в формате JSON:

```json
{
  "timestamp": "2024-01-15T10:30:00Z",
  "level": "info",
  "message": "Request completed",
  "method": "GET",
  "url": "/api/financial/transactions",
  "status_code": 200,
  "duration": 0.15
}
```

## Разработка

### Структура проекта

```
api-gateway/
├── main.py              # Основной файл приложения
├── requirements.txt     # Python зависимости
├── Dockerfile          # Docker образ
├── docker-compose.yml  # Docker Compose конфигурация
└── README.md           # Документация
```

### Добавление нового сервиса

1. Добавьте сервис в `GATEWAY_CONFIG`
2. Обновите `routing_service.service_urls`
3. Добавьте circuit breaker в `circuit_breakers`
4. Обновите документацию

### Тестирование

```bash
# Запуск тестов
pytest

# Проверка кода
black .
isort .
flake8 .
mypy .
```

## Производительность

### Кэширование

- **L1**: In-memory кэш (самый быстрый)
- **L2**: Redis кэш (быстрый)
- **TTL**: настраивается для каждого типа данных

### Оптимизация

- **Connection pooling**: для HTTP клиентов
- **Async/await**: неблокирующая обработка
- **Batch processing**: группировка операций

## Масштабирование

### Горизонтальное масштабирование

```bash
# Запуск нескольких экземпляров
docker-compose up --scale api-gateway=3
```

### Load Balancing

Используйте nginx или HAProxy для балансировки нагрузки:

```nginx
upstream api_gateway {
    server api-gateway-1:8000;
    server api-gateway-2:8000;
    server api-gateway-3:8000;
}
```

## Troubleshooting

### Частые проблемы

1. **Ошибка подключения к Redis**
   - Проверьте `REDIS_URL`
   - Убедитесь, что Redis запущен

2. **Ошибки аутентификации**
   - Проверьте `JWT_SECRET`
   - Убедитесь, что auth-service доступен

3. **Rate limiting**
   - Проверьте настройки лимитов
   - Увеличьте лимиты при необходимости

### Логи

```bash
# Просмотр логов
docker-compose logs -f api-gateway

# Фильтрация по уровню
docker-compose logs -f api-gateway | grep "ERROR"
```

## Лицензия

MIT License

## Поддержка

- **Issues**: GitHub Issues
- **Документация**: README.md
- **Контакты**: team@self-employed.com 