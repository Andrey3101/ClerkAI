#!/bin/bash

# Скрипт инициализации Vault для MSB Platform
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

# Ждем запуска Vault
wait_for_vault() {
    log_info "Ожидание запуска Vault..."
    for i in {1..30}; do
        if curl -s http://localhost:8200/v1/sys/health > /dev/null 2>&1; then
            log_success "Vault доступен"
            return 0
        fi
        sleep 2
    done
    log_error "Vault не запустился"
    return 1
}

# Инициализация Vault
init_vault() {
    log_info "Инициализация Vault..."
    
    # Проверяем, не инициализирован ли уже Vault
    if curl -s http://localhost:8200/v1/sys/init | grep -q '"initialized":true'; then
        log_warning "Vault уже инициализирован"
        return 0
    fi
    
    # Инициализируем Vault
    response=$(curl -s -X POST http://localhost:8200/v1/sys/init \
        -H "Content-Type: application/json" \
        -d '{
            "secret_shares": 5,
            "secret_threshold": 3,
            "recovery_shares": 5,
            "recovery_threshold": 3
        }')
    
    if [ $? -eq 0 ]; then
        log_success "Vault инициализирован"
        echo "$response" > vault-keys.json
        log_warning "Ключи сохранены в vault-keys.json. Сохраните их в безопасном месте!"
    else
        log_error "Ошибка инициализации Vault"
        return 1
    fi
}

# Раскомментирование Vault
unseal_vault() {
    log_info "Раскомментирование Vault..."
    
    # Читаем ключи из файла
    if [ ! -f "vault-keys.json" ]; then
        log_error "Файл vault-keys.json не найден"
        return 1
    fi
    
    # Извлекаем ключи (в продакшене использовать более безопасный способ)
    keys=$(jq -r '.keys[]' vault-keys.json)
    root_token=$(jq -r '.root_token' vault-keys.json)
    
    # Раскомментируем Vault
    for key in $keys; do
        curl -s -X POST http://localhost:8200/v1/sys/unseal \
            -H "Content-Type: application/json" \
            -d "{\"key\":\"$key\"}" > /dev/null
    done
    
    # Сохраняем root token
    echo "$root_token" > vault-token.txt
    log_success "Vault раскомментирован"
}

# Настройка секретов
setup_secrets() {
    log_info "Настройка секретов в Vault..."
    
    root_token=$(cat vault-token.txt)
    
    # Создаем секреты для базы данных
    curl -s -X POST http://localhost:8200/v1/secret/data/msb/database \
        -H "X-Vault-Token: $root_token" \
        -H "Content-Type: application/json" \
        -d '{
            "data": {
                "postgres_password": "'$(openssl rand -base64 32)'",
                "redis_password": "'$(openssl rand -base64 32)'",
                "rabbitmq_password": "'$(openssl rand -base64 32)'"
            }
        }'
    
    # Создаем секреты для JWT
    curl -s -X POST http://localhost:8200/v1/secret/data/msb/jwt \
        -H "X-Vault-Token: $root_token" \
        -H "Content-Type: application/json" \
        -d '{
            "data": {
                "jwt_secret": "'$(openssl rand -base64 64)'",
                "jwt_algorithm": "HS256",
                "jwt_expiration": "3600"
            }
        }'
    
    # Создаем секреты для API ключей
    curl -s -X POST http://localhost:8200/v1/secret/data/msb/api \
        -H "X-Vault-Token: $root_token" \
        -H "Content-Type: application/json" \
        -d '{
            "data": {
                "openai_api_key": "'${OPENAI_API_KEY:-"your-openai-api-key"}'",
                "deepseek_api_key": "'${DEEPSEEK_API_KEY:-"your-deepseek-api-key"}'",
                "sberbank_api_key": "'${SBERBANK_API_KEY:-"your-sberbank-api-key"}'",
                "tinkoff_api_key": "'${TINKOFF_API_KEY:-"your-tinkoff-api-key"}'",
                "alfabank_api_key": "'${ALFABANK_API_KEY:-"your-alfabank-api-key"}'",
                "yoomoney_api_key": "'${YOOMONEY_API_KEY:-"your-yoomoney-api-key"}'"
            }
        }'
    
    # Создаем секреты для SMTP
    curl -s -X POST http://localhost:8200/v1/secret/data/msb/smtp \
        -H "X-Vault-Token: $root_token" \
        -H "Content-Type: application/json" \
        -d '{
            "data": {
                "smtp_host": "'${SMTP_HOST:-"smtp.gmail.com"}'",
                "smtp_port": "'${SMTP_PORT:-"587"}'",
                "smtp_user": "'${SMTP_USER:-"your-email@gmail.com"}'",
                "smtp_pass": "'${SMTP_PASS:-"your-app-password"}'"
            }
        }'
    
    log_success "Секреты настроены в Vault"
}

# Создание политик доступа
setup_policies() {
    log_info "Настройка политик доступа..."
    
    root_token=$(cat vault-token.txt)
    
    # Политика для API Gateway
    curl -s -X POST http://localhost:8200/v1/sys/policies/acl/api-gateway \
        -H "X-Vault-Token: $root_token" \
        -H "Content-Type: application/json" \
        -d '{
            "policy": "path \"secret/data/msb/*\" { capabilities = [\"read\"] }"
        }'
    
    # Политика для сервисов
    curl -s -X POST http://localhost:8200/v1/sys/policies/acl/services \
        -H "X-Vault-Token: $root_token" \
        -H "Content-Type: application/json" \
        -d '{
            "policy": "path \"secret/data/msb/*\" { capabilities = [\"read\"] }"
        }'
    
    log_success "Политики доступа настроены"
}

# Создание токенов для сервисов
create_service_tokens() {
    log_info "Создание токенов для сервисов..."
    
    root_token=$(cat vault-token.txt)
    
    # Токен для API Gateway
    api_gateway_token=$(curl -s -X POST http://localhost:8200/v1/auth/token/create \
        -H "X-Vault-Token: $root_token" \
        -H "Content-Type: application/json" \
        -d '{
            "policies": ["api-gateway"],
            "ttl": "8760h"
        }' | jq -r '.auth.client_token')
    
    echo "VAULT_API_GATEWAY_TOKEN=$api_gateway_token" >> .env
    
    # Токен для сервисов
    services_token=$(curl -s -X POST http://localhost:8200/v1/auth/token/create \
        -H "X-Vault-Token: $root_token" \
        -H "Content-Type: application/json" \
        -d '{
            "policies": ["services"],
            "ttl": "8760h"
        }' | jq -r '.auth.client_token')
    
    echo "VAULT_SERVICES_TOKEN=$services_token" >> .env
    
    log_success "Токены для сервисов созданы"
}

# Основная функция
main() {
    log_info "Начинаем инициализацию Vault..."
    
    wait_for_vault
    init_vault
    unseal_vault
    setup_secrets
    setup_policies
    create_service_tokens
    
    log_success "Инициализация Vault завершена!"
    log_info "Vault UI доступен по адресу: http://localhost:8200"
    log_warning "Сохраните файлы vault-keys.json и vault-token.txt в безопасном месте!"
}

main "$@" 