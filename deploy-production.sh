#!/bin/bash

# Скрипт развертывания MSB Platform в продакшн
# Использование: ./deploy-production.sh [environment]

set -e

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Функции логирования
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

# Проверка зависимостей
check_dependencies() {
    log_info "Проверка зависимостей..."
    
    if ! command -v docker &> /dev/null; then
        log_error "Docker не установлен"
        exit 1
    fi
    
    if ! command -v docker-compose &> /dev/null; then
        log_error "Docker Compose не установлен"
        exit 1
    fi
    
    if ! command -v openssl &> /dev/null; then
        log_error "OpenSSL не установлен"
        exit 1
    fi
    
    log_success "Все зависимости установлены"
}

# Проверка переменных окружения
check_environment() {
    log_info "Проверка переменных окружения..."
    
    if [ ! -f "production.env" ]; then
        log_error "Файл production.env не найден"
        exit 1
    fi
    
    # Загружаем переменные
    export $(cat production.env | xargs)
    
    # Проверяем обязательные переменные
    required_vars=(
        "POSTGRES_PASSWORD"
        "JWT_SECRET"
        "OPENAI_API_KEY"
        "SMTP_HOST"
        "SMTP_USER"
        "SMTP_PASS"
    )
    
    for var in "${required_vars[@]}"; do
        if [ -z "${!var}" ] || [ "${!var}" = "your-*" ]; then
            log_error "Переменная $var не настроена или имеет значение по умолчанию"
            exit 1
        fi
    done
    
    log_success "Переменные окружения проверены"
}

# Создание SSL сертификатов
create_ssl_certificates() {
    log_info "Создание SSL сертификатов..."
    
    mkdir -p nginx/ssl
    
    if [ ! -f "nginx/ssl/msb-platform.ru.crt" ] || [ ! -f "nginx/ssl/msb-platform.ru.key" ]; then
        log_warning "SSL сертификаты не найдены, создаем самоподписанные..."
        
        openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
            -keyout nginx/ssl/msb-platform.ru.key \
            -out nginx/ssl/msb-platform.ru.crt \
            -subj "/C=RU/ST=Moscow/L=Moscow/O=MSB Platform/OU=IT/CN=msb-platform.ru"
        
        log_success "Самоподписанные SSL сертификаты созданы"
    else
        log_success "SSL сертификаты уже существуют"
    fi
}

# Создание сетей Docker
create_docker_networks() {
    log_info "Создание Docker сетей..."
    
    if ! docker network ls | grep -q "production-network"; then
        docker network create production-network
        log_success "Сеть production-network создана"
    else
        log_success "Сеть production-network уже существует"
    fi
}

# Создание volumes
create_volumes() {
    log_info "Создание Docker volumes..."
    
    volumes=(
        "auth-data" "ai-data" "documents-data" "notification-data"
        "voice-data" "financial-data" "security-data" "bank-data"
        "task-data" "cache-data" "redis-gateway-data" "redis-auth-data"
        "redis-ai-data" "redis-documents-data" "redis-notification-data"
        "redis-voice-data" "redis-financial-data" "redis-security-data"
        "redis-bank-data" "redis-task-data" "redis-cache-data"
        "rabbitmq-data" "prometheus-data" "grafana-data" "documents-storage"
    )
    
    for volume in "${volumes[@]}"; do
        if ! docker volume ls | grep -q "$volume"; then
            docker volume create "$volume"
            log_success "Volume $volume создан"
        else
            log_success "Volume $volume уже существует"
        fi
    done
}

# Сборка образов
build_images() {
    log_info "Сборка Docker образов..."
    
    services=(
        "api-gateway" "auth-service" "ai-service" "documents-service"
        "notification-service" "voice-assistant" "financial-service"
        "security-service" "bank-integration" "task-service" "enhanced-cache"
        "frontend-service"
    )
    
    for service in "${services[@]}"; do
        if [ -d "$service" ]; then
            log_info "Сборка $service..."
            docker-compose -f docker-compose.production.yml build "$service"
            log_success "$service собран"
        else
            log_warning "Директория $service не найдена, пропускаем"
        fi
    done
}

# Запуск сервисов
start_services() {
    log_info "Запуск сервисов..."
    
    # Запускаем базы данных и инфраструктуру
    docker-compose -f docker-compose.production.yml up -d \
        auth-db ai-db documents-db notification-db voice-db \
        financial-db security-db bank-db task-db cache-db \
        redis-gateway redis-auth redis-ai redis-documents \
        redis-notification redis-voice redis-financial redis-security \
        redis-bank redis-task redis-cache rabbitmq memcached
    
    log_success "Инфраструктурные сервисы запущены"
    
    # Ждем готовности баз данных
    log_info "Ожидание готовности баз данных..."
    sleep 30
    
    # Запускаем основные сервисы
    docker-compose -f docker-compose.production.yml up -d \
        api-gateway auth-service ai-service documents-service \
        notification-service voice-assistant financial-service \
        security-service bank-integration task-service enhanced-cache
    
    log_success "Основные сервисы запущены"
    
    # Ждем готовности сервисов
    log_info "Ожидание готовности сервисов..."
    sleep 30
    
    # Запускаем frontend и nginx
    docker-compose -f docker-compose.production.yml up -d \
        frontend-service nginx prometheus grafana
    
    log_success "Frontend и мониторинг запущены"
}

# Проверка здоровья сервисов
health_check() {
    log_info "Проверка здоровья сервисов..."
    
    services=(
        "http://localhost:8000/health"  # API Gateway
        "http://localhost:8001/health"  # Auth Service
        "http://localhost:8002/health"  # AI Service
        "http://localhost:8003/health"  # Documents Service
        "http://localhost:8004/health"  # Notification Service
        "http://localhost:8005/health"  # Voice Assistant
        "http://localhost:8006/health"  # Financial Service
        "http://localhost:8007/health"  # Security Service
        "http://localhost:8008/health"  # Bank Integration
        "http://localhost:8009/health"  # Task Service
        "http://localhost:8010/health"  # Enhanced Cache
    )
    
    for service in "${services[@]}"; do
        if curl -f -s "$service" > /dev/null; then
            log_success "$service - OK"
        else
            log_error "$service - FAILED"
        fi
    done
}

# Настройка мониторинга
setup_monitoring() {
    log_info "Настройка мониторинга..."
    
    # Ждем запуска Prometheus
    sleep 10
    
    # Проверяем доступность Prometheus
    if curl -f -s "http://localhost:9090/-/healthy" > /dev/null; then
        log_success "Prometheus доступен"
    else
        log_warning "Prometheus недоступен"
    fi
    
    # Проверяем доступность Grafana
    if curl -f -s "http://localhost:3000/api/health" > /dev/null; then
        log_success "Grafana доступен"
    else
        log_warning "Grafana недоступен"
    fi
}

# Основная функция
main() {
    log_info "Начинаем развертывание MSB Platform в продакшн..."
    
    check_dependencies
    check_environment
    create_ssl_certificates
    create_docker_networks
    create_volumes
    build_images
    start_services
    health_check
    setup_monitoring
    
    log_success "Развертывание завершено успешно!"
    log_info "Доступные сервисы:"
    log_info "- Frontend: https://msb-platform.ru"
    log_info "- API Gateway: https://api.msb-platform.ru"
    log_info "- Swagger UI: https://api.msb-platform.ru/docs"
    log_info "- Prometheus: http://localhost:9090"
    log_info "- Grafana: http://localhost:3000"
    log_info "- Nginx Status: http://localhost:8080/nginx_status"
}

# Обработка ошибок
trap 'log_error "Произошла ошибка. Проверьте логи выше."' ERR

# Запуск
main "$@" 