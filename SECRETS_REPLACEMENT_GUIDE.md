# Гайд по замене секретов на реальные значения

## ⚠️ КРИТИЧНО: Замените все секреты перед production!

### 📋 Список файлов для замены секретов

## 1. Основной файл конфигурации

### `production.env`
**Замените ВСЕ значения на реальные:**

```bash
# Database
POSTGRES_PASSWORD=your-super-secure-postgres-password-change-in-production
# ↓
POSTGRES_PASSWORD=MySuperSecurePostgresPassword123!

# JWT
JWT_SECRET=your-super-secure-jwt-secret-key-change-in-production
# ↓
JWT_SECRET=MySuperSecureJWTSecretKeyForProduction2024!

# AI Services
OPENAI_API_KEY=your-openai-api-key
# ↓
OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

DEEPSEEK_API_KEY=your-deepseek-api-key
# ↓
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

ANTHROPIC_API_KEY=your-anthropic-api-key
# ↓
ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# Banking APIs
SBERBANK_API_KEY=your-sberbank-api-key
# ↓
SBERBANK_API_KEY=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

TINKOFF_API_KEY=your-tinkoff-api-key
# ↓
TINKOFF_API_KEY=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

ALFABANK_API_KEY=your-alfabank-api-key
# ↓
ALFABANK_API_KEY=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

YOOMONEY_API_KEY=your-yoomoney-api-key
# ↓
YOOMONEY_API_KEY=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

# Tax Service (FNS)
FNS_API_KEY=your-fns-api-key
# ↓
FNS_API_KEY=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

# Email Service
SMTP_USER=your-email@gmail.com
# ↓
SMTP_USER=admin@msb-platform.ru

SMTP_PASS=your-app-password
# ↓
SMTP_PASS=MySuperSecureSMTPPassword123!

# Telegram Bot
TELEGRAM_BOT_TOKEN=your-telegram-bot-token
# ↓
TELEGRAM_BOT_TOKEN=1234567890:xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# Grafana
GRAFANA_PASSWORD=your-grafana-admin-password
# ↓
GRAFANA_PASSWORD=MySuperSecureGrafanaPassword123!

# External Services
SENTRY_DSN=your-sentry-dsn
# ↓
SENTRY_DSN=https://xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx@xxxxx.ingest.sentry.io/xxxxx

LOGGLY_TOKEN=your-loggly-token
# ↓
LOGGLY_TOKEN=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

# Security
ENCRYPTION_KEY=your-32-character-encryption-key
# ↓
ENCRYPTION_KEY=MySuperSecure32CharEncryptionKey2024!

CSRF_SECRET=your-csrf-secret-key
# ↓
CSRF_SECRET=MySuperSecureCSRFSecretKey2024!

# Cache
REDIS_PASSWORD=your-redis-password
# ↓
REDIS_PASSWORD=MySuperSecureRedisPassword123!

MEMCACHED_PASSWORD=your-memcached-password
# ↓
MEMCACHED_PASSWORD=MySuperSecureMemcachedPassword123!
```

## 2. API Gateway

### `api-gateway/main.py`
**Найдите и замените:**
```python
"jwt_secret": os.getenv("JWT_SECRET", "your-super-secret-jwt-key-change-in-production"),
# ↓
"jwt_secret": os.getenv("JWT_SECRET", "MySuperSecureJWTSecretKeyForProduction2024!"),
```

## 3. Auth Service

### `auth-service/config.py`
**Найдите и замените:**
```python
JWT_SECRET = os.getenv("JWT_SECRET", "your-super-secret-jwt-key-change-in-production")
# ↓
JWT_SECRET = os.getenv("JWT_SECRET", "MySuperSecureJWTSecretKeyForProduction2024!")

CSRF_SECRET = os.getenv("CSRF_SECRET", "your-csrf-secret-key")
# ↓
CSRF_SECRET = os.getenv("CSRF_SECRET", "MySuperSecureCSRFSecretKey2024!")
```

### `auth-service/docker-compose.yml`
**Найдите и замените:**
```yaml
- JWT_SECRET=your-super-secret-jwt-key-change-in-production
# ↓
- JWT_SECRET=MySuperSecureJWTSecretKeyForProduction2024!

- CSRF_SECRET=your-csrf-secret-key
# ↓
- CSRF_SECRET=MySuperSecureCSRFSecretKey2024!
```

## 4. AI Service

### `ai-service/config.py`
**Найдите и замените:**
```python
JWT_SECRET: str = "your-secret-key"
# ↓
JWT_SECRET: str = "MySuperSecureJWTSecretKeyForProduction2024!"
```

### `ai-service/docker-compose.yml`
**Найдите и замените:**
```yaml
- JWT_SECRET=your-secret-key
# ↓
- JWT_SECRET=MySuperSecureJWTSecretKeyForProduction2024!
```

## 5. Voice Assistant

### `voice-assistant/main.py`
**Найдите и замените:**
```python
"openai_api_key": "your-openai-api-key",
# ↓
"openai_api_key": "sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
```

### `voice-assistant/docker-compose.yml`
**Найдите и замените:**
```yaml
- OPENAI_API_KEY=your-openai-api-key
# ↓
- OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

## 6. Task Service

### `task-service/docker-compose.yml`
**Найдите и замените:**
```yaml
- JWT_SECRET=your-super-secret-jwt-key-change-in-production
# ↓
- JWT_SECRET=MySuperSecureJWTSecretKeyForProduction2024!

- JWT_ENCRYPTION_KEY=your-encryption-key-32-chars
# ↓
- JWT_ENCRYPTION_KEY=MySuperSecure32CharEncryptionKey2024!
```

## 7. Security Service

### `security-service/docker-compose.yml`
**Найдите и замените:**
```yaml
- JWT_SECRET=your-super-secret-jwt-key-change-in-production
# ↓
- JWT_SECRET=MySuperSecureJWTSecretKeyForProduction2024!
```

## 8. Documents Service

### `documents-service/config.py`
**Найдите и замените:**
```python
DOCUSIGN_CLIENT_ID = os.getenv("DOCUSIGN_CLIENT_ID", "your-integration-key")
# ↓
DOCUSIGN_CLIENT_ID = os.getenv("DOCUSIGN_CLIENT_ID", "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx")

DOCUSIGN_PRIVATE_KEY = os.getenv("DOCUSIGN_PRIVATE_KEY", "your-private-key")
# ↓
DOCUSIGN_PRIVATE_KEY = os.getenv("DOCUSIGN_PRIVATE_KEY", "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----")

JWT_SECRET = os.getenv("JWT_SECRET", "your-secret-key")
# ↓
JWT_SECRET = os.getenv("JWT_SECRET", "MySuperSecureJWTSecretKeyForProduction2024!")
```

### `documents-service/docker-compose.yml`
**Найдите и замените:**
```yaml
- JWT_SECRET=your-secret-key
# ↓
- JWT_SECRET=MySuperSecureJWTSecretKeyForProduction2024!
```

## 9. Enhanced Docker Compose

### `docker-compose.enhanced.yml`
**Найдите и замените:**
```yaml
- JWT_SECRET=your-super-secret-jwt-key-change-in-production
# ↓
- JWT_SECRET=MySuperSecureJWTSecretKeyForProduction2024!

- OPENAI_API_KEY=your-openai-api-key
# ↓
- OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

- ANTHROPIC_API_KEY=your-anthropic-api-key
# ↓
- ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

## 🔐 Генерация безопасных секретов

### Для генерации секретов используйте:

```bash
# JWT Secret (64 символа)
openssl rand -base64 48

# Encryption Key (32 символа)
openssl rand -base64 24

# Database Password (32 символа)
openssl rand -base64 24

# Redis Password (32 символа)
openssl rand -base64 24

# CSRF Secret (32 символа)
openssl rand -base64 24
```

### Примеры безопасных секретов:

```bash
# JWT Secret
JWT_SECRET=MySuperSecureJWTSecretKeyForProduction2024!WithSpecialChars@#$%^&*()

# Encryption Key
ENCRYPTION_KEY=MySuperSecure32CharEncryptionKey2024!

# Database Password
POSTGRES_PASSWORD=MySuperSecurePostgresPassword123!@#$%^&*()

# Redis Password
REDIS_PASSWORD=MySuperSecureRedisPassword123!@#$%^&*()

# CSRF Secret
CSRF_SECRET=MySuperSecureCSRFSecretKey2024!@#$%^&*()
```

## 🚨 Критические требования к секретам

### JWT Secret:
- Минимум 64 символа
- Содержит буквы, цифры, специальные символы
- Уникальный для каждого окружения

### Encryption Key:
- Ровно 32 символа
- Содержит буквы, цифры, специальные символы
- Используется для шифрования токенов

### Database Password:
- Минимум 32 символа
- Содержит буквы, цифры, специальные символы
- Не содержит словарьные слова

### API Keys:
- Получите реальные ключи от провайдеров
- Храните в безопасном месте
- Не коммитьте в git

## 📝 Чек-лист замены

- [ ] `production.env` - все секреты заменены
- [ ] `api-gateway/main.py` - JWT_SECRET заменен
- [ ] `auth-service/config.py` - JWT_SECRET и CSRF_SECRET заменены
- [ ] `auth-service/docker-compose.yml` - секреты заменены
- [ ] `ai-service/config.py` - JWT_SECRET заменен
- [ ] `ai-service/docker-compose.yml` - секреты заменены
- [ ] `voice-assistant/main.py` - OPENAI_API_KEY заменен
- [ ] `voice-assistant/docker-compose.yml` - секреты заменены
- [ ] `task-service/docker-compose.yml` - секреты заменены
- [ ] `security-service/docker-compose.yml` - секреты заменены
- [ ] `documents-service/config.py` - секреты заменены
- [ ] `documents-service/docker-compose.yml` - секреты заменены
- [ ] `docker-compose.enhanced.yml` - секреты заменены

## 🔒 Дополнительная безопасность

### После замены секретов:

1. **Удалите файл `production.env` из git:**
```bash
git rm --cached production.env
echo "production.env" >> .gitignore
```

2. **Используйте Vault для управления секретами:**
```bash
# Запустите Vault
./init-vault.sh

# Интегрируйте с сервисами
./vault-integration.sh
```

3. **Проверьте права доступа:**
```bash
chmod 600 production.env
chmod 600 .env
```

4. **Создайте резервную копию секретов:**
```bash
# В безопасном месте
cp production.env production.env.backup
chmod 400 production.env.backup
```

## ⚠️ ВАЖНО

- **НЕ КОММИТЬТЕ** секреты в git
- **НЕ ДЕЛИТЕСЬ** секретами в чатах/email
- **ИСПОЛЬЗУЙТЕ** разные секреты для разных окружений
- **РЕГУЛЯРНО** обновляйте секреты
- **МОНИТОРЬТЕ** использование секретов

## 🚀 После замены секретов

1. Запустите тесты безопасности
2. Проверьте работу всех сервисов
3. Настройте мониторинг
4. Создайте план ротации секретов

---

**Помните: Безопасность начинается с правильного управления секретами!** 