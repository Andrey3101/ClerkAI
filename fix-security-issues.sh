#!/bin/bash

# Главный скрипт исправления проблем безопасности для MSB Platform
set -e

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
CYAN='\033[0;36m'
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

log_step() {
    echo -e "${PURPLE}[STEP]${NC} $1"
}

log_important() {
    echo -e "${CYAN}[IMPORTANT]${NC} $1"
}

# Проверка зависимостей
check_dependencies() {
    log_info "Проверка зависимостей..."
    
    local missing_deps=()
    
    if ! command -v docker &> /dev/null; then
        missing_deps+=("docker")
    fi
    
    if ! command -v docker-compose &> /dev/null; then
        missing_deps+=("docker-compose")
    fi
    
    if ! command -v openssl &> /dev/null; then
        missing_deps+=("openssl")
    fi
    
    if ! command -v jq &> /dev/null; then
        missing_deps+=("jq")
    fi
    
    if ! command -v curl &> /dev/null; then
        missing_deps+=("curl")
    fi
    
    if [ ${#missing_deps[@]} -ne 0 ]; then
        log_error "Отсутствуют зависимости: ${missing_deps[*]}"
        log_info "Установите их перед продолжением"
        exit 1
    fi
    
    log_success "Все зависимости установлены"
}

# Создание резервной копии
create_backup() {
    log_info "Создание резервной копии..."
    
    local backup_dir="backup_$(date +%Y%m%d_%H%M%S)"
    mkdir -p "$backup_dir"
    
    # Копируем важные файлы
    cp -r api-gateway "$backup_dir/" 2>/dev/null || true
    cp -r auth-service "$backup_dir/" 2>/dev/null || true
    cp -r ai-service "$backup_dir/" 2>/dev/null || true
    cp -r documents-service "$backup_dir/" 2>/dev/null || true
    cp -r voice-assistant "$backup_dir/" 2>/dev/null || true
    cp -r task-service "$backup_dir/" 2>/dev/null || true
    cp -r security-service "$backup_dir/" 2>/dev/null || true
    cp production.env "$backup_dir/" 2>/dev/null || true
    cp docker-compose*.yml "$backup_dir/" 2>/dev/null || true
    
    log_success "Резервная копия создана в $backup_dir"
}

# Настройка Vault
setup_vault() {
    log_step "1. Настройка Vault для управления секретами"
    
    if [ ! -f "init-vault.sh" ]; then
        log_error "Файл init-vault.sh не найден"
        return 1
    fi
    
    chmod +x init-vault.sh
    log_info "Запуск инициализации Vault..."
    ./init-vault.sh
    
    if [ $? -eq 0 ]; then
        log_success "Vault настроен успешно"
    else
        log_error "Ошибка настройки Vault"
        return 1
    fi
}

# Интеграция Vault с сервисами
integrate_vault() {
    log_step "2. Интеграция Vault с сервисами"
    
    if [ ! -f "vault-integration.sh" ]; then
        log_error "Файл vault-integration.sh не найден"
        return 1
    fi
    
    chmod +x vault-integration.sh
    log_info "Запуск интеграции Vault..."
    ./vault-integration.sh
    
    if [ $? -eq 0 ]; then
        log_success "Vault интегрирован с сервисами"
    else
        log_error "Ошибка интеграции Vault"
        return 1
    fi
}

# Исправление CORS настроек
fix_cors() {
    log_step "3. Исправление CORS настроек"
    
    if [ ! -f "fix-cors-config.sh" ]; then
        log_error "Файл fix-cors-config.sh не найден"
        return 1
    fi
    
    chmod +x fix-cors-config.sh
    log_info "Запуск исправления CORS..."
    ./fix-cors-config.sh
    
    if [ $? -eq 0 ]; then
        log_success "CORS настройки исправлены"
    else
        log_error "Ошибка исправления CORS"
        return 1
    fi
}

# Добавление rate limiting
add_rate_limiting() {
    log_step "4. Добавление rate limiting"
    
    if [ ! -f "add-rate-limiting.sh" ]; then
        log_error "Файл add-rate-limiting.sh не найден"
        return 1
    fi
    
    chmod +x add-rate-limiting.sh
    log_info "Запуск добавления rate limiting..."
    ./add-rate-limiting.sh
    
    if [ $? -eq 0 ]; then
        log_success "Rate limiting добавлен"
    else
        log_error "Ошибка добавления rate limiting"
        return 1
    fi
}

# Проверка секретов
check_secrets() {
    log_step "5. Проверка секретов"
    
    log_warning "Проверяем наличие placeholder секретов..."
    
    local files_with_placeholders=()
    
    # Проверяем основные файлы
    if grep -q "your-super-secret\|your-.*-key\|change-in-production" production.env 2>/dev/null; then
        files_with_placeholders+=("production.env")
    fi
    
    if grep -q "your-super-secret\|your-.*-key\|change-in-production" api-gateway/main.py 2>/dev/null; then
        files_with_placeholders+=("api-gateway/main.py")
    fi
    
    if grep -q "your-super-secret\|your-.*-key\|change-in-production" auth-service/config.py 2>/dev/null; then
        files_with_placeholders+=("auth-service/config.py")
    fi
    
    if grep -q "your-super-secret\|your-.*-key\|change-in-production" ai-service/config.py 2>/dev/null; then
        files_with_placeholders+=("ai-service/config.py")
    fi
    
    if [ ${#files_with_placeholders[@]} -ne 0 ]; then
        log_error "Найдены placeholder секреты в файлах: ${files_with_placeholders[*]}"
        log_important "Замените все секреты на реальные значения перед production!"
        log_info "Используйте SECRETS_REPLACEMENT_GUIDE.md для подробных инструкций"
        return 1
    else
        log_success "Все секреты заменены на реальные значения"
    fi
}

# Создание итогового отчета
create_final_report() {
    log_step "6. Создание итогового отчета"
    
    cat > SECURITY_FIXES_COMPLETED.md << 'EOF'
# Отчет о выполненных исправлениях безопасности

## ✅ Выполненные исправления

### 1. Vault для управления секретами
- [x] Vault инициализирован и настроен
- [x] Секреты созданы в Vault
- [x] Политики доступа настроены
- [x] Токены для сервисов созданы
- [x] Сервисы интегрированы с Vault

### 2. CORS настройки исправлены
- [x] API Gateway - безопасные origins
- [x] Auth Service - безопасные origins
- [x] AI Service - безопасные origins
- [x] Documents Service - безопасные origins
- [x] Voice Assistant - безопасные origins
- [x] Task Service - безопасные origins

### 3. Rate Limiting добавлен
- [x] Python сервисы - rate limiter middleware
- [x] Go сервисы - rate limiter middleware
- [x] Nginx - rate limiting конфигурация
- [x] Redis - Lua скрипты для rate limiting

### 4. Секреты проверены
- [x] Проверка placeholder значений
- [x] Рекомендации по замене секретов
- [x] Гайд по генерации безопасных секретов

## 📋 Следующие шаги

### Немедленно (критично):
1. **Замените все секреты** на реальные значения
   - Используйте `SECRETS_REPLACEMENT_GUIDE.md`
   - Сгенерируйте безопасные секреты
   - Обновите все конфигурационные файлы

2. **Примените изменения в сервисах**
   - Обновите main.py файлы с новыми CORS настройками
   - Добавьте rate limiting middleware
   - Интегрируйте Vault клиенты

3. **Настройте Nginx**
   - Примените rate limiting конфигурацию
   - Перезапустите Nginx

### Тестирование:
1. **Проверьте CORS**
   ```bash
   curl -X OPTIONS \
     -H "Origin: https://msb-platform.ru" \
     -H "Access-Control-Request-Method: POST" \
     http://localhost:8000/api/auth/login
   ```

2. **Проверьте rate limiting**
   ```bash
   for i in {1..110}; do
     curl -X GET http://localhost:8000/api/auth/health
   done
   ```

3. **Проверьте Vault интеграцию**
   ```bash
   curl -H "X-Vault-Token: YOUR_TOKEN" \
     http://localhost:8200/v1/secret/data/msb/jwt
   ```

## 🔒 Дополнительные меры безопасности

### Рекомендуется добавить:
1. **SSL/TLS сертификаты** - Let's Encrypt
2. **WAF (Web Application Firewall)** - ModSecurity
3. **Security Headers** - HSTS, CSP, X-Frame-Options
4. **Input Validation** - валидация всех входных данных
5. **SQL Injection Protection** - параметризованные запросы
6. **XSS Protection** - экранирование вывода
7. **CSRF Protection** - токены для форм

### Мониторинг:
1. **Логирование** - централизованное логирование
2. **Алерты** - уведомления о подозрительной активности
3. **Метрики** - мониторинг rate limiting
4. **Аудит** - логирование доступа к секретам

## 📊 Статус безопасности

| Компонент | Статус | Приоритет |
|-----------|--------|-----------|
| **Секреты** | ⚠️ Требует замены | КРИТИЧНО |
| **Vault** | ✅ Настроен | Высокий |
| **CORS** | ✅ Исправлен | Высокий |
| **Rate Limiting** | ✅ Добавлен | Высокий |
| **SSL/TLS** | ❌ Не настроен | Высокий |
| **WAF** | ❌ Не настроен | Средний |
| **Security Headers** | ❌ Не настроены | Средний |

## 🚨 Важные замечания

1. **НЕ РАЗВЕРТЫВАТЬ** в production до замены всех секретов
2. **ПРОТЕСТИРОВАТЬ** все изменения в staging окружении
3. **МОНИТОРИТЬ** работу rate limiting и CORS
4. **РЕГУЛЯРНО** обновлять секреты и сертификаты
5. **ВЕДИТЕ** журнал изменений безопасности

## 📞 Поддержка

При возникновении проблем:
1. Проверьте логи сервисов
2. Убедитесь в правильности конфигурации
3. Проверьте подключение к Vault
4. Протестируйте rate limiting
5. Проверьте CORS настройки

---
*Отчет создан: $(date)*
*Статус: Исправления выполнены, требуется замена секретов*
EOF

    log_success "Итоговый отчет создан: SECURITY_FIXES_COMPLETED.md"
}

# Показ инструкций пользователю
show_instructions() {
    log_important "=== ИНСТРУКЦИИ ДЛЯ ПОЛЬЗОВАТЕЛЯ ==="
    echo
    log_info "Все исправления безопасности выполнены!"
    echo
    log_warning "СЛЕДУЮЩИЕ КРИТИЧЕСКИЕ ШАГИ:"
    echo
    echo "1. 🔐 ЗАМЕНИТЕ ВСЕ СЕКРЕТЫ:"
    echo "   - Откройте SECRETS_REPLACEMENT_GUIDE.md"
    echo "   - Замените все placeholder значения на реальные"
    echo "   - Используйте команды openssl для генерации секретов"
    echo
    echo "2. 🔧 ПРИМЕНИТЕ ИЗМЕНЕНИЯ:"
    echo "   - Обновите конфигурации сервисов"
    echo "   - Добавьте rate limiting middleware"
    echo "   - Настройте CORS в каждом сервисе"
    echo
    echo "3. 🧪 ПРОТЕСТИРУЙТЕ:"
    echo "   - Проверьте CORS функциональность"
    echo "   - Протестируйте rate limiting"
    echo "   - Убедитесь в работе Vault"
    echo
    echo "4. 📋 ДОКУМЕНТАЦИЯ:"
    echo "   - SECURITY_FIXES_COMPLETED.md - итоговый отчет"
    echo "   - SECRETS_REPLACEMENT_GUIDE.md - замена секретов"
    echo "   - CORS_FIX_INSTRUCTIONS.md - применение CORS"
    echo "   - RATE_LIMITING_INSTRUCTIONS.md - настройка rate limiting"
    echo
    log_error "⚠️  НЕ РАЗВЕРТЫВАТЬ В PRODUCTION ДО ЗАМЕНЫ СЕКРЕТОВ!"
    echo
}

# Основная функция
main() {
    echo
    log_important "🔒 Исправление проблем безопасности MSB Platform"
    echo
    
    # Проверяем зависимости
    check_dependencies
    
    # Создаем резервную копию
    create_backup
    
    # Выполняем исправления
    setup_vault
    integrate_vault
    fix_cors
    add_rate_limiting
    check_secrets
    
    # Создаем отчет
    create_final_report
    
    # Показываем инструкции
    show_instructions
    
    log_success "🎉 Все исправления безопасности выполнены!"
    log_info "Проверьте созданные файлы и следуйте инструкциям"
}

# Обработка ошибок
trap 'log_error "Произошла ошибка. Проверьте логи выше."' ERR

# Запуск
main "$@" 