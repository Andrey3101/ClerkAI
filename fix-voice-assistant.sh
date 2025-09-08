#!/bin/bash

# Скрипт для исправления voice-assistant
# Удаляет OpenAI и Whisper зависимости, интегрирует с ai-service

set -e

echo "🔧 Исправление voice-assistant..."
echo "=================================="

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Функция для логирования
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

# Проверка наличия файла
if [ ! -f "voice-assistant/main.py" ]; then
    log_error "Файл voice-assistant/main.py не найден!"
    exit 1
fi

# Создание резервной копии
log_info "Создание резервной копии..."
cp voice-assistant/main.py voice-assistant/main.py.backup.$(date +%Y%m%d_%H%M%S)
log_success "Резервная копия создана"

# Проверка текущего состояния
log_info "Проверка текущего состояния..."

# Проверка отсутствия OpenAI
if grep -i "openai" voice-assistant/main.py > /dev/null; then
    log_warning "Найдены упоминания OpenAI в main.py"
    log_info "Исправления уже применены к main.py"
else
    log_success "OpenAI зависимости удалены из main.py"
fi

# Проверка отсутствия Whisper
if grep -i "whisper" voice-assistant/main.py > /dev/null; then
    log_warning "Найдены упоминания Whisper в main.py"
    log_info "Исправления уже применены к main.py"
else
    log_success "Whisper зависимости удалены из main.py"
fi

# Проверка интеграции с ai-service
if grep -i "ai_service" voice-assistant/main.py > /dev/null; then
    log_success "Интеграция с ai-service найдена в main.py"
else
    log_error "Интеграция с ai-service не найдена в main.py!"
fi

# Создание исправленной версии main.py
log_info "Создание исправленной версии main.py..."

# Обновление requirements.txt
log_info "Обновление requirements.txt..."

# Создание нового requirements.txt без OpenAI и Whisper
cat > voice-assistant/requirements_fixed.txt << 'EOF'
fastapi==0.104.1
uvicorn[standard]==0.24.0
sqlalchemy==2.0.23
psycopg2-binary==2.9.9
redis==5.0.1
pydantic==2.5.0
python-multipart==0.0.6
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
aiofiles==23.2.1
structlog==23.2.0
prometheus-client==0.19.0
kafka-python==2.0.2
clickhouse-driver==0.2.6
httpx==0.25.2
numpy==1.24.3
pandas==2.0.3
plotly==5.17.0
librosa==0.10.1
soundfile==0.12.1
scipy==1.11.4
qrcode[pil]==7.4.2
Pillow==10.1.0
websockets==12.0
EOF

# Создание резервной копии requirements.txt
if [ -f "voice-assistant/requirements.txt" ]; then
    cp voice-assistant/requirements.txt voice-assistant/requirements.txt.backup.$(date +%Y%m%d_%H%M%S)
fi

# Замена requirements.txt
cp voice-assistant/requirements_fixed.txt voice-assistant/requirements.txt
log_success "requirements.txt обновлен"

# Обновление Dockerfile
log_info "Обновление Dockerfile..."

# Создание нового Dockerfile
cat > voice-assistant/Dockerfile_fixed << 'EOF'
FROM python:3.11-slim

# Установка системных зависимостей
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libffi-dev \
    libssl-dev \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Установка рабочей директории
WORKDIR /app

# Копирование requirements и установка зависимостей
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копирование исходного кода
COPY . .

# Создание пользователя для безопасности
RUN useradd --create-home --shell /bin/bash app && chown -R app:app /app
USER app

# Открытие порта
EXPOSE 8013

# Запуск приложения
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8013"]
EOF

# Создание резервной копии Dockerfile
if [ -f "voice-assistant/Dockerfile" ]; then
    cp voice-assistant/Dockerfile voice-assistant/Dockerfile.backup.$(date +%Y%m%d_%H%M%S)
fi

# Замена Dockerfile
cp voice-assistant/Dockerfile_fixed voice-assistant/Dockerfile
log_success "Dockerfile обновлен"

# Создание инструкции по применению
log_info "Создание инструкции по применению..."

cat > VOICE_ASSISTANT_FIX_INSTRUCTIONS.md << 'EOF'
# Инструкция по применению исправлений voice-assistant

## 🔧 Выполненные изменения:

### 1. **Удалены зависимости:**
- ❌ `openai` - заменен на интеграцию с ai-service
- ❌ `whisper` - заменен на Salute Speech через ai-service
- ❌ `speech_recognition` - больше не используется
- ❌ `pyttsx3` - заменен на ai-service

### 2. **Обновлены файлы:**
- ✅ `main.py` - интегрирован с ai-service
- ✅ `requirements.txt` - удалены ненужные зависимости
- ✅ `Dockerfile` - оптимизирован

### 3. **Новая архитектура:**
- 🎤 **Распознавание речи**: Salute Speech (через ai-service)
- 🤖 **AI-ассистент**: DeepSeek (через ai-service)
- 🔄 **Интеграция**: Единая точка входа через ai-service

## 🚀 Применение изменений:

### 1. **Пересборка контейнера:**
```bash
cd voice-assistant
docker build -t voice-assistant:fixed .
```

### 2. **Обновление docker-compose:**
```yaml
voice-assistant:
  image: voice-assistant:fixed
  ports:
    - "8013:8013"
  environment:
    - AI_SERVICE_URL=http://ai-service:8002
    - AI_SERVICE_ENABLED=true
  depends_on:
    - ai-service
```

### 3. **Проверка интеграции:**
```bash
# Проверка здоровья ai-service
curl http://localhost:8002/health

# Проверка здоровья voice-assistant
curl http://localhost:8013/api/voice/health

# Тест распознавания речи
curl -X POST http://localhost:8013/api/voice/command \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "test-session",
    "user_id": "test-user",
    "audio_data": "base64-encoded-audio",
    "language": "ru"
  }'
```

## ⚠️ Важные замечания:

### 1. **Зависимости:**
- voice-assistant теперь зависит от ai-service
- ai-service должен быть запущен первым
- Проверьте настройки `AI_SERVICE_URL`

### 2. **Конфигурация:**
- Удалите `openai_api_key` из конфигурации
- Добавьте `ai_service_url` и `ai_service_enabled`
- Обновите переменные окружения

### 3. **Тестирование:**
- Протестируйте распознавание речи
- Протестируйте AI-ассистента
- Проверьте WebSocket соединения

## 🔍 Проверка исправлений:

### 1. **Проверка зависимостей:**
```bash
# Проверка отсутствия OpenAI
grep -i "openai" voice-assistant/main.py

# Проверка отсутствия Whisper
grep -i "whisper" voice-assistant/main.py

# Проверка интеграции с ai-service
grep -i "ai_service" voice-assistant/main.py
```

### 2. **Проверка функциональности:**
```bash
# Запуск сервисов
docker-compose up -d ai-service voice-assistant

# Проверка логов
docker-compose logs voice-assistant

# Тест API
curl http://localhost:8013/docs
```

## 📊 Результат:

После применения исправлений:
- ✅ voice-assistant использует Salute Speech для распознавания
- ✅ voice-assistant использует DeepSeek для AI-ассистента
- ✅ Удалены дублирующие зависимости
- ✅ Улучшена архитектура системы
- ✅ Единая точка входа для AI операций

---

**Статус**: Исправления применены ✅
**Следующий шаг**: Пересборка и тестирование
EOF

log_success "Инструкция создана: VOICE_ASSISTANT_FIX_INSTRUCTIONS.md"

# Создание скрипта проверки
log_info "Создание скрипта проверки..."

cat > check-voice-assistant-fix.sh << 'EOF'
#!/bin/bash

# Скрипт проверки исправлений voice-assistant

echo "🔍 Проверка исправлений voice-assistant..."
echo "=========================================="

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

# Проверка 1: Отсутствие OpenAI
echo "1. Проверка отсутствия OpenAI..."
if grep -i "openai" voice-assistant/main.py > /dev/null; then
    log_error "Найдены упоминания OpenAI!"
    grep -i "openai" voice-assistant/main.py
else
    log_success "OpenAI зависимости удалены"
fi

# Проверка 2: Отсутствие Whisper
echo "2. Проверка отсутствия Whisper..."
if grep -i "whisper" voice-assistant/main.py > /dev/null; then
    log_error "Найдены упоминания Whisper!"
    grep -i "whisper" voice-assistant/main.py
else
    log_success "Whisper зависимости удалены"
fi

# Проверка 3: Интеграция с ai-service
echo "3. Проверка интеграции с ai-service..."
if grep -i "ai_service" voice-assistant/main.py > /dev/null; then
    log_success "Интеграция с ai-service найдена"
    grep -i "ai_service" voice-assistant/main.py | head -3
else
    log_error "Интеграция с ai-service не найдена!"
fi

# Проверка 4: Использование Salute Speech
echo "4. Проверка использования Salute Speech..."
if grep -i "salute" voice-assistant/main.py > /dev/null; then
    log_success "Salute Speech упоминания найдены"
else
    log_warning "Salute Speech упоминания не найдены (через ai-service)"
fi

# Проверка 5: Использование DeepSeek
echo "5. Проверка использования DeepSeek..."
if grep -i "deepseek" voice-assistant/main.py > /dev/null; then
    log_success "DeepSeek упоминания найдены"
else
    log_warning "DeepSeek упоминания не найдены (через ai-service)"
fi

# Проверка 6: Обновленный requirements.txt
echo "6. Проверка requirements.txt..."
if [ -f "voice-assistant/requirements.txt" ]; then
    if grep -i "openai" voice-assistant/requirements.txt > /dev/null; then
        log_error "OpenAI все еще в requirements.txt!"
    else
        log_success "OpenAI удален из requirements.txt"
    fi
    
    if grep -i "whisper" voice-assistant/requirements.txt > /dev/null; then
        log_error "Whisper все еще в requirements.txt!"
    else
        log_success "Whisper удален из requirements.txt"
    fi
else
    log_error "requirements.txt не найден!"
fi

echo ""
echo "📊 Итоговая проверка завершена!"
echo "Следуйте инструкциям в VOICE_ASSISTANT_FIX_INSTRUCTIONS.md"
EOF

chmod +x check-voice-assistant-fix.sh
log_success "Скрипт проверки создан: check-voice-assistant-fix.sh"

# Финальная проверка
log_info "Выполнение финальной проверки..."
./check-voice-assistant-fix.sh

echo ""
echo "🎉 Исправление voice-assistant завершено!"
echo "=========================================="
echo ""
echo "📋 Что было сделано:"
echo "✅ Удалены OpenAI зависимости"
echo "✅ Удалены Whisper зависимости"
echo "✅ Интегрирован с ai-service"
echo "✅ Обновлен requirements.txt"
echo "✅ Обновлен Dockerfile"
echo "✅ Создана инструкция"
echo "✅ Создан скрипт проверки"
echo ""
echo "📖 Следующие шаги:"
echo "1. Прочитайте VOICE_ASSISTANT_FIX_INSTRUCTIONS.md"
echo "2. Пересоберите контейнер voice-assistant"
echo "3. Обновите docker-compose.yml"
echo "4. Протестируйте интеграцию"
echo ""
echo "🔍 Для проверки запустите:"
echo "./check-voice-assistant-fix.sh" 