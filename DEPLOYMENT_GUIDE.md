# 🚀 Руководство по развертыванию MSB Platform

## 📋 Предварительные требования

- PostgreSQL 15+
- Docker & Docker Compose
- Python 3.11+ (для сервисов)
- Go 1.23+ (для task-service)

## 🗄️ Инициализация базы данных

### 1. Создание БД на пустом сервере

```bash
# Подключение к PostgreSQL как суперпользователь
psql -U postgres

# Применение инициализации БД
\i init_database.sql
```

### 2. Проверка создания БД

```bash
# Проверка схем
psql -U postgres -d msb_platform -c "\dn"

# Проверка таблиц
psql -U postgres -d msb_platform -c "\dt auth.*"
psql -U postgres -d msb_platform -c "\dt ai.*"
psql -U postgres -d msb_platform -c "\dt tasks.*"
```

## 🐳 Развертывание сервисов

### 1. Запуск всех сервисов

```bash
# Запуск в production режиме
docker-compose -f docker-compose.production.yml up -d

# Или в development режиме
docker-compose -f docker-compose.enhanced.yml up -d
```

### 2. Проверка статуса сервисов

```bash
# Статус всех контейнеров
docker-compose ps

# Логи сервисов
docker-compose logs -f postgres-main
docker-compose logs -f api-gateway
docker-compose logs -f auth-service
```

## 🔧 Конфигурация сервисов

### URL подключения к БД для каждого сервиса:

- **auth-service**: `postgresql://auth_service:auth_password@postgres-main:5432/msb_platform`
- **ai-service**: `postgresql://ai_service:ai_password@postgres-main:5432/msb_platform`
- **task-service**: `postgresql://task_service:task_password@postgres-main:5432/msb_platform`
- **documents-service**: `postgresql://document_service:document_password@postgres-main:5432/msb_platform`
- **financial-service**: `postgresql://financial_service:financial_password@postgres-main:5432/msb_platform`
- **notification-service**: `postgresql://notification_service:notification_password@postgres-main:5432/msb_platform`
- **voice-assistant**: `postgresql://voice_service:voice_password@postgres-main:5432/msb_platform`
- **bot-service**: `postgresql://bot_service:bot_password@postgres-main:5432/msb_platform`

## 📊 Мониторинг

### Prometheus + Grafana

```bash
# Доступ к мониторингу
# Prometheus: http://localhost:9090
# Grafana: http://localhost:3000 (admin/admin)
```

## 🔐 Безопасность

### CORS настройки
- Разрешены домены: `msb-platform.ru`, `app.msb-platform.ru`
- Локальная разработка: `localhost:3000`, `localhost:8080`

### Пользователи БД
- Каждый сервис имеет отдельного пользователя
- Права доступа ограничены только своей схемой
- Мониторинг имеет только права чтения

## 🧪 Тестирование

### 1. Проверка API Gateway

```bash
curl http://localhost:8000/health
```

### 2. Проверка сервисов

```bash
# Auth Service
curl http://localhost:8001/health

# AI Service  
curl http://localhost:8002/health

# Task Service
curl http://localhost:8009/health
```

### 3. Проверка БД

```bash
# Подключение к БД
psql -U postgres -d msb_platform

# Проверка таблиц
SELECT schemaname, tablename FROM pg_tables WHERE schemaname IN ('auth', 'ai', 'tasks', 'documents', 'financial', 'notifications', 'voice', 'bot');
```

## 🚨 Устранение неполадок

### Проблемы с БД

```bash
# Проверка подключений
docker-compose logs postgres-main

# Проверка пользователей
psql -U postgres -d msb_platform -c "\du"

# Проверка схем
psql -U postgres -d msb_platform -c "\dn"
```

### Проблемы с сервисами

```bash
# Перезапуск сервиса
docker-compose restart auth-service

# Проверка логов
docker-compose logs -f auth-service
```

## 📈 Масштабирование

### Горизонтальное масштабирование

```bash
# Увеличение количества реплик
docker-compose up -d --scale auth-service=3
docker-compose up -d --scale ai-service=2
```

### Вертикальное масштабирование

```yaml
# В docker-compose.yml
services:
  postgres-main:
    deploy:
      resources:
        limits:
          memory: 4G
          cpus: '2.0'
```

## 🔄 Обновление

### Обновление сервисов

```bash
# Остановка сервисов
docker-compose down

# Обновление образов
docker-compose pull

# Запуск с новыми образами
docker-compose up -d
```

### Обновление БД

```bash
# Создание резервной копии
pg_dump -U postgres msb_platform > backup_$(date +%Y%m%d_%H%M%S).sql

# Применение новых миграций
psql -U postgres -d msb_platform -f new_migration.sql
```

## 📞 Поддержка

При возникновении проблем:
1. Проверьте логи сервисов
2. Проверьте статус БД
3. Проверьте сетевые подключения
4. Обратитесь к документации сервисов

