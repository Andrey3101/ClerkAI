# Инструкция по использованию скриптов безопасности

## 📋 Обзор скриптов

Созданы следующие скрипты для исправления проблем безопасности:

1. **`fix-security-issues.sh`** - Главный скрипт (автоматизирует все)
2. **`init-vault.sh`** - Инициализация Vault
3. **`vault-integration.sh`** - Интеграция Vault с сервисами
4. **`fix-cors-config.sh`** - Исправление CORS настроек
5. **`add-rate-limiting.sh`** - Добавление rate limiting

## 🚀 Быстрый старт

### Вариант 1: Автоматический (рекомендуется)
```bash
# 1. Сделать скрипты исполняемыми
chmod +x *.sh

# 2. Запустить главный скрипт
./fix-security-issues.sh

# 3. Следовать инструкциям на экране
```

### Вариант 2: Пошаговый
```bash
# 1. Настройка Vault
./init-vault.sh

# 2. Интеграция с сервисами
./vault-integration.sh

# 3. Исправление CORS
./fix-cors-config.sh

# 4. Добавление rate limiting
./add-rate-limiting.sh
```

## 📝 Подробное описание скриптов

### 1. `fix-security-issues.sh` - Главный скрипт

**Назначение**: Автоматизирует все исправления безопасности

**Что делает**:
- ✅ Проверяет зависимости (Docker, OpenSSL, jq, curl)
- ✅ Создает резервную копию проекта
- ✅ Настраивает Vault
- ✅ Интегрирует Vault с сервисами
- ✅ Исправляет CORS настройки
- ✅ Добавляет rate limiting
- ✅ Проверяет секреты
- ✅ Создает итоговый отчет

**Использование**:
```bash
./fix-security-issues.sh
```

**Результат**:
- Создаются все необходимые файлы
- Настраивается Vault
- Обновляются конфигурации сервисов
- Создается документация

### 2. `init-vault.sh` - Инициализация Vault

**Назначение**: Настраивает HashiCorp Vault для управления секретами

**Что делает**:
- ✅ Ждет запуска Vault
- ✅ Инициализирует Vault (если не инициализирован)
- ✅ Раскомментирует Vault
- ✅ Создает секреты для всех сервисов
- ✅ Настраивает политики доступа
- ✅ Создает токены для сервисов

**Использование**:
```bash
# Убедитесь, что Vault запущен
docker-compose up -d vault

# Запустите инициализацию
./init-vault.sh
```

**Результат**:
- `vault-keys.json` - ключи для раскомментирования
- `vault-token.txt` - root токен
- `.env` - переменные окружения с токенами

### 3. `vault-integration.sh` - Интеграция Vault

**Назначение**: Интегрирует Vault с сервисами

**Что делает**:
- ✅ Проверяет наличие Vault токена
- ✅ Создает `docker-compose.vault.yml`
- ✅ Создает `.env` файл
- ✅ Обновляет конфигурации сервисов
- ✅ Создает Vault клиенты для Python/Go

**Использование**:
```bash
# Убедитесь, что Vault инициализирован
./vault-integration.sh
```

**Результат**:
- `docker-compose.vault.yml` - Docker Compose с Vault
- `api-gateway/vault_config.py` - Vault клиент для API Gateway
- `auth-service/vault_integration.py` - Vault клиент для Auth Service
- `ai-service/vault_helper.py` - Vault клиент для AI Service
- `requirements-vault.txt` - зависимости для Vault

### 4. `fix-cors-config.sh` - Исправление CORS

**Назначение**: Исправляет CORS настройки во всех сервисах

**Что делает**:
- ✅ Создает безопасные CORS конфигурации
- ✅ Обновляет API Gateway с rate limiting
- ✅ Создает CORS файлы для всех сервисов
- ✅ Создает инструкцию по применению

**Использование**:
```bash
./fix-cors-config.sh
```

**Результат**:
- `api-gateway/main_cors_fixed.py` - обновленный API Gateway
- `auth-service/cors_config.py` - CORS для Auth Service
- `ai-service/cors_setup.py` - CORS для AI Service
- `documents-service/cors_config.py` - CORS для Documents Service
- `voice-assistant/cors_setup.py` - CORS для Voice Assistant
- `task-service/cors_config.go` - CORS для Task Service
- `CORS_FIX_INSTRUCTIONS.md` - инструкция по применению

### 5. `add-rate-limiting.sh` - Rate Limiting

**Назначение**: Добавляет rate limiting во все сервисы

**Что делает**:
- ✅ Создает Python rate limiter для FastAPI сервисов
- ✅ Создает Go rate limiter для Task Service
- ✅ Создает Nginx rate limiting конфигурацию
- ✅ Создает Redis Lua скрипты
- ✅ Создает инструкцию по применению

**Использование**:
```bash
./add-rate-limiting.sh
```

**Результат**:
- `rate_limiter.py` - Python rate limiter
- `task-service/rate_limiter.go` - Go rate limiter
- `nginx/rate_limiting.conf` - Nginx конфигурация
- `redis/rate_limiting.lua` - Redis Lua скрипт
- `RATE_LIMITING_INSTRUCTIONS.md` - инструкция по применению

## 🔧 Применение изменений

### После запуска скриптов:

#### 1. Замена секретов (КРИТИЧНО)
```bash
# Откройте гайд
cat SECRETS_REPLACEMENT_GUIDE.md

# Замените все секреты на реальные значения
# Используйте команды openssl для генерации
```

#### 2. Применение CORS исправлений
```bash
# Следуйте инструкции
cat CORS_FIX_INSTRUCTIONS.md

# Замените main.py на main_cors_fixed.py
cp api-gateway/main_cors_fixed.py api-gateway/main.py

# Добавьте CORS в каждый сервис
# Импортируйте и используйте созданные функции
```

#### 3. Применение rate limiting
```bash
# Следуйте инструкции
cat RATE_LIMITING_INSTRUCTIONS.md

# Добавьте rate limiting middleware в каждый сервис
# Настройте Nginx конфигурацию
```

#### 4. Интеграция Vault
```bash
# Установите зависимости
pip install -r requirements-vault.txt

# Используйте созданные Vault клиенты
# Импортируйте и используйте в сервисах
```

## 🧪 Тестирование

### Проверка Vault:
```bash
# Проверка доступности
curl http://localhost:8200/v1/sys/health

# Проверка секретов
curl -H "X-Vault-Token: $(cat vault-token.txt)" \
  http://localhost:8200/v1/secret/data/msb/jwt
```

### Проверка CORS:
```bash
# Проверка preflight запроса
curl -X OPTIONS \
  -H "Origin: https://msb-platform.ru" \
  -H "Access-Control-Request-Method: POST" \
  http://localhost:8000/api/auth/login
```

### Проверка rate limiting:
```bash
# Быстрые запросы для тестирования
for i in {1..110}; do
  curl -X GET http://localhost:8000/api/auth/health
done
```

## 🚨 Важные замечания

### Порядок выполнения:
1. **Сначала** запустите `fix-security-issues.sh`
2. **Затем** замените секреты
3. **Потом** примените изменения в сервисах
4. **Наконец** протестируйте

### Безопасность:
- ✅ **НЕ КОММИТЬТЕ** секреты в git
- ✅ **СОХРАНИТЕ** ключи Vault в безопасном месте
- ✅ **ПРОТЕСТИРУЙТЕ** все изменения в staging
- ✅ **НЕ РАЗВЕРТЫВАЙТЕ** в production до замены секретов

### Резервные копии:
```bash
# Создание резервной копии
cp -r /opt/msb-platform /opt/msb-platform-backup-$(date +%Y%m%d)

# Восстановление (если нужно)
cp -r /opt/msb-platform-backup-YYYYMMDD /opt/msb-platform
```

## 📞 Поддержка

### Логи скриптов:
```bash
# Просмотр логов
./fix-security-issues.sh 2>&1 | tee security-fix.log

# Проверка ошибок
grep -i error security-fix.log
```

### Проблемы с Vault:
```bash
# Проверка статуса
docker-compose ps vault

# Просмотр логов
docker-compose logs vault

# Перезапуск
docker-compose restart vault
```

### Проблемы с сервисами:
```bash
# Проверка статуса
docker-compose ps

# Просмотр логов
docker-compose logs

# Перезапуск всех сервисов
docker-compose restart
```

---

**Все скрипты готовы к использованию! Следуйте инструкциям и не забудьте заменить секреты!** 🚀 