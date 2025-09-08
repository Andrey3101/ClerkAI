#!/bin/bash

# Скрипт проверки исправлений Salute Speech API

echo "🔍 Проверка исправлений Salute Speech API..."
echo "============================================"

# Цвета
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
log_warning() { echo -e "${YELLOW}[WARNING]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Проверка 1: RqUID в speech.py
echo "1. Проверка RqUID в speech.py..."
if grep -i "RqUID" ai-service/services/speech.py > /dev/null; then
    log_success "RqUID найден в speech.py"
    grep -i "RqUID" ai-service/services/speech.py | head -1
else
    log_error "RqUID не найден в speech.py!"
fi

# Проверка 2: RqUID в config.py
echo "2. Проверка RqUID в config.py..."
if grep -i "RqUID" ai-service/config.py > /dev/null; then
    log_success "RqUID найден в config.py"
    grep -i "RqUID" ai-service/config.py | head -1
else
    log_error "RqUID не найден в config.py!"
fi

# Проверка 3: Basic Authorization в speech.py
echo "3. Проверка Basic Authorization в speech.py..."
if grep -i "Basic" ai-service/services/speech.py > /dev/null; then
    log_success "Basic Authorization найден в speech.py"
    grep -i "Basic" ai-service/services/speech.py | head -1
else
    log_error "Basic Authorization не найден в speech.py!"
fi

# Проверка 4: Basic Authorization в config.py
echo "4. Проверка Basic Authorization в config.py..."
if grep -i "Basic" ai-service/config.py > /dev/null; then
    log_success "Basic Authorization найден в config.py"
    grep -i "Basic" ai-service/config.py | head -1
else
    log_error "Basic Authorization не найден в config.py!"
fi

# Проверка 5: Правильный scope в speech.py
echo "5. Проверка scope в speech.py..."
if grep -i "SALUTE_SPEECH_PERS" ai-service/services/speech.py > /dev/null; then
    log_success "Правильный scope SALUTE_SPEECH_PERS в speech.py"
    grep -i "SALUTE_SPEECH_PERS" ai-service/services/speech.py | head -1
else
    log_error "Неправильный scope в speech.py!"
fi

# Проверка 6: Правильный scope в config.py
echo "6. Проверка scope в config.py..."
if grep -i "SALUTE_SPEECH_PERS" ai-service/config.py > /dev/null; then
    log_success "Правильный scope SALUTE_SPEECH_PERS в config.py"
    grep -i "SALUTE_SPEECH_PERS" ai-service/config.py | head -1
else
    log_error "Неправильный scope в config.py!"
fi

# Проверка 7: Импорт uuid в speech.py
echo "7. Проверка импорта uuid в speech.py..."
if grep -i "import uuid" ai-service/services/speech.py > /dev/null; then
    log_success "Импорт uuid найден в speech.py"
else
    log_error "Импорт uuid не найден в speech.py!"
fi

# Проверка 8: Импорт uuid в config.py
echo "8. Проверка импорта uuid в config.py..."
if grep -i "import uuid" ai-service/config.py > /dev/null; then
    log_success "Импорт uuid найден в config.py"
else
    log_error "Импорт uuid не найден в config.py!"
fi

# Проверка 9: Отсутствие client_id в payload
echo "9. Проверка отсутствия client_id в payload speech.py..."
if grep -i "client_id.*payload" ai-service/services/speech.py > /dev/null; then
    log_error "client_id все еще в payload в speech.py!"
else
    log_success "client_id убран из payload в speech.py"
fi

# Проверка 10: Отсутствие client_secret в payload
echo "10. Проверка отсутствия client_secret в payload speech.py..."
if grep -i "client_secret.*payload" ai-service/services/speech.py > /dev/null; then
    log_error "client_secret все еще в payload в speech.py!"
else
    log_success "client_secret убран из payload в speech.py"
fi

# Проверка 11: Отсутствие client_id в payload config.py
echo "11. Проверка отсутствия client_id в payload config.py..."
if grep -i "client_id.*payload" ai-service/config.py > /dev/null; then
    log_error "client_id все еще в payload в config.py!"
else
    log_success "client_id убран из payload в config.py"
fi

# Проверка 12: Отсутствие client_secret в payload config.py
echo "12. Проверка отсутствия client_secret в payload config.py..."
if grep -i "client_secret.*payload" ai-service/config.py > /dev/null; then
    log_error "client_secret все еще в payload в config.py!"
else
    log_success "client_secret убран из payload в config.py"
fi

echo ""
echo "📊 Итоговая проверка завершена!"
echo "=================================="

# Подсчет результатов
total_checks=12
passed_checks=0

if grep -i "RqUID" ai-service/services/speech.py > /dev/null; then ((passed_checks++)); fi
if grep -i "RqUID" ai-service/config.py > /dev/null; then ((passed_checks++)); fi
if grep -i "Basic" ai-service/services/speech.py > /dev/null; then ((passed_checks++)); fi
if grep -i "Basic" ai-service/config.py > /dev/null; then ((passed_checks++)); fi
if grep -i "SALUTE_SPEECH_PERS" ai-service/services/speech.py > /dev/null; then ((passed_checks++)); fi
if grep -i "SALUTE_SPEECH_PERS" ai-service/config.py > /dev/null; then ((passed_checks++)); fi
if grep -i "import uuid" ai-service/services/speech.py > /dev/null; then ((passed_checks++)); fi
if grep -i "import uuid" ai-service/config.py > /dev/null; then ((passed_checks++)); fi
if ! grep -i "client_id.*payload" ai-service/services/speech.py > /dev/null; then ((passed_checks++)); fi
if ! grep -i "client_secret.*payload" ai-service/services/speech.py > /dev/null; then ((passed_checks++)); fi
if ! grep -i "client_id.*payload" ai-service/config.py > /dev/null; then ((passed_checks++)); fi
if ! grep -i "client_secret.*payload" ai-service/config.py > /dev/null; then ((passed_checks++)); fi

echo ""
echo "📈 Результаты проверки:"
echo "✅ Пройдено: $passed_checks из $total_checks проверок"

if [ $passed_checks -eq $total_checks ]; then
    echo "🎉 Все исправления применены успешно!"
    echo "Salute Speech API теперь соответствует документации!"
else
    echo "⚠️  Некоторые исправления требуют внимания!"
    echo "Проверьте результаты выше и исправьте проблемы."
fi

echo ""
echo "📖 Следующие шаги:"
echo "1. Протестируйте с реальными учетными данными"
echo "2. Проверьте логи ai-service"
echo "3. Убедитесь, что API работает корректно" 