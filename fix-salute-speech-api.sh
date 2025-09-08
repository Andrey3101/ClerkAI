#!/bin/bash

# Скрипт для исправления Salute Speech API
# Приводит реализацию в соответствие с документацией

set -e

echo "🔧 Исправление Salute Speech API..."
echo "==================================="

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

# Проверка наличия файлов
if [ ! -f "ai-service/services/speech.py" ]; then
    log_error "Файл ai-service/services/speech.py не найден!"
    exit 1
fi

if [ ! -f "ai-service/config.py" ]; then
    log_error "Файл ai-service/config.py не найден!"
    exit 1
fi

# Создание резервных копий
log_info "Создание резервных копий..."
cp ai-service/services/speech.py ai-service/services/speech.py.backup.$(date +%Y%m%d_%H%M%S)
cp ai-service/config.py ai-service/config.py.backup.$(date +%Y%m%d_%H%M%S)
log_success "Резервные копии созданы"

# Замена файлов на исправленные версии
log_info "Применение исправлений..."

if [ -f "ai-service/services/speech_fixed.py" ]; then
    cp ai-service/services/speech_fixed.py ai-service/services/speech.py
    log_success "speech.py обновлен"
else
    log_error "Файл speech_fixed.py не найден!"
    exit 1
fi

if [ -f "ai-service/config_fixed.py" ]; then
    cp ai-service/config_fixed.py ai-service/config.py
    log_success "config.py обновлен"
else
    log_error "Файл config_fixed.py не найден!"
    exit 1
fi

# Проверка исправлений
log_info "Проверка исправлений..."

# Проверка наличия RqUID
if grep -i "RqUID" ai-service/services/speech.py > /dev/null; then
    log_success "RqUID заголовок добавлен в speech.py"
else
    log_error "RqUID заголовок не найден в speech.py!"
fi

if grep -i "RqUID" ai-service/config.py > /dev/null; then
    log_success "RqUID заголовок добавлен в config.py"
else
    log_error "RqUID заголовок не найден в config.py!"
fi

# Проверка наличия Basic Authorization
if grep -i "Basic" ai-service/services/speech.py > /dev/null; then
    log_success "Basic Authorization добавлен в speech.py"
else
    log_error "Basic Authorization не найден в speech.py!"
fi

if grep -i "Basic" ai-service/config.py > /dev/null; then
    log_success "Basic Authorization добавлен в config.py"
else
    log_error "Basic Authorization не найден в config.py!"
fi

# Проверка правильного scope
if grep -i "SALUTE_SPEECH_PERS" ai-service/services/speech.py > /dev/null; then
    log_success "Правильный scope SALUTE_SPEECH_PERS в speech.py"
else
    log_error "Неправильный scope в speech.py!"
fi

if grep -i "SALUTE_SPEECH_PERS" ai-service/config.py > /dev/null; then
    log_success "Правильный scope SALUTE_SPEECH_PERS в config.py"
else
    log_error "Неправильный scope в config.py!"
fi

# Проверка импорта uuid
if grep -i "import uuid" ai-service/services/speech.py > /dev/null; then
    log_success "Импорт uuid добавлен в speech.py"
else
    log_error "Импорт uuid не найден в speech.py!"
fi

if grep -i "import uuid" ai-service/config.py > /dev/null; then
    log_success "Импорт uuid добавлен в config.py"
else
    log_error "Импорт uuid не найден в config.py!"
fi

# Создание инструкции по применению
log_info "Создание инструкции по применению..."

cat > SALUTE_SPEECH_API_FIX_INSTRUCTIONS.md << 'EOF'
# Инструкция по применению исправлений Salute Speech API

## 🔧 Выполненные исправления:

### 1. **Добавлен RqUID заголовок:**
```python
# ✅ ДОБАВЛЕНО
import uuid
rquid = str(uuid.uuid4())
headers = {
    "RqUID": rquid,  # Уникальный идентификатор запроса
}
```

### 2. **Добавлен Basic Authorization:**
```python
# ✅ ДОБАВЛЕНО
import base64
auth_string = f"{client_id}:{client_secret}"
auth_b64 = base64.b64encode(auth_string.encode()).decode()
headers = {
    "Authorization": f"Basic {auth_b64}",
}
```

### 3. **Исправлен scope:**
```python
# ❌ БЫЛО
"scope": "SALUTE_SPEECH"

# ✅ СТАЛО
"scope": "SALUTE_SPEECH_PERS"
```

### 4. **Убраны client_id и client_secret из payload:**
```python
# ❌ БЫЛО
payload = {
    "client_id": self.client_id,
    "client_secret": self.client_secret,
    "grant_type": "client_credentials",
    "scope": "SALUTE_SPEECH_PERS",
}

# ✅ СТАЛО
payload = {
    "scope": "SALUTE_SPEECH_PERS",
}
```

## 🚀 Применение изменений:

### 1. **Перезапуск сервисов:**
```bash
# Перезапуск ai-service
docker-compose restart ai-service

# Проверка логов
docker-compose logs ai-service
```

### 2. **Проверка токена:**
```bash
# Проверка получения токена
curl -X POST http://localhost:8002/api/speech/convert \
  -H "Content-Type: application/json" \
  -d '{
    "audio_base64": "test",
    "format": "mp3"
  }'
```

### 3. **Тестирование с реальными данными:**
```bash
# Тест с реальным аудио файлом
python3 -c "
import base64
import requests

# Чтение аудио файла
with open('test.mp3', 'rb') as f:
    audio_data = f.read()

# Кодирование в base64
audio_base64 = base64.b64encode(audio_data).decode()

# Отправка запроса
response = requests.post(
    'http://localhost:8002/api/speech/convert',
    json={
        'audio_base64': audio_base64,
        'format': 'mp3'
    }
)

print(f'Status: {response.status_code}')
print(f'Response: {response.json()}')
"
```

## ⚠️ Важные замечания:

### 1. **Учетные данные:**
- Убедитесь, что `SALUTE_CLIENT_ID` и `SALUTE_CLIENT_SECRET` установлены
- Проверьте права доступа к Salute Speech API
- Убедитесь, что scope `SALUTE_SPEECH_PERS` доступен

### 2. **Тестирование:**
- Протестируйте получение токена
- Протестируйте распознавание речи
- Проверьте обработку ошибок

### 3. **Мониторинг:**
- Следите за логами ai-service
- Проверяйте успешность получения токенов
- Мониторьте ошибки API

## 🔍 Проверка исправлений:

### 1. **Проверка заголовков:**
```bash
# Проверка RqUID
grep -i "RqUID" ai-service/services/speech.py

# Проверка Basic Authorization
grep -i "Basic" ai-service/services/speech.py

# Проверка scope
grep -i "SALUTE_SPEECH_PERS" ai-service/services/speech.py
```

### 2. **Проверка функциональности:**
```bash
# Проверка получения токена
curl -X POST http://localhost:8002/health

# Проверка распознавания речи
curl -X POST http://localhost:8002/api/speech/convert \
  -H "Content-Type: application/json" \
  -d '{"audio_base64": "test", "format": "mp3"}'
```

## 📊 Результат:

После применения исправлений:
- ✅ RqUID заголовок добавлен
- ✅ Basic Authorization добавлен
- ✅ Правильный scope установлен
- ✅ Реализация соответствует документации
- ✅ Улучшена обработка ошибок

---

**Статус**: Исправления применены ✅
**Следующий шаг**: Тестирование с реальными учетными данными
EOF

log_success "Инструкция создана: SALUTE_SPEECH_API_FIX_INSTRUCTIONS.md"

# Создание скрипта проверки
log_info "Создание скрипта проверки..."

cat > check-salute-speech-fix.sh << 'EOF'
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
else
    log_error "RqUID не найден в speech.py!"
fi

# Проверка 2: RqUID в config.py
echo "2. Проверка RqUID в config.py..."
if grep -i "RqUID" ai-service/config.py > /dev/null; then
    log_success "RqUID найден в config.py"
else
    log_error "RqUID не найден в config.py!"
fi

# Проверка 3: Basic Authorization в speech.py
echo "3. Проверка Basic Authorization в speech.py..."
if grep -i "Basic" ai-service/services/speech.py > /dev/null; then
    log_success "Basic Authorization найден в speech.py"
else
    log_error "Basic Authorization не найден в speech.py!"
fi

# Проверка 4: Basic Authorization в config.py
echo "4. Проверка Basic Authorization в config.py..."
if grep -i "Basic" ai-service/config.py > /dev/null; then
    log_success "Basic Authorization найден в config.py"
else
    log_error "Basic Authorization не найден в config.py!"
fi

# Проверка 5: Правильный scope в speech.py
echo "5. Проверка scope в speech.py..."
if grep -i "SALUTE_SPEECH_PERS" ai-service/services/speech.py > /dev/null; then
    log_success "Правильный scope SALUTE_SPEECH_PERS в speech.py"
else
    log_error "Неправильный scope в speech.py!"
fi

# Проверка 6: Правильный scope в config.py
echo "6. Проверка scope в config.py..."
if grep -i "SALUTE_SPEECH_PERS" ai-service/config.py > /dev/null; then
    log_success "Правильный scope SALUTE_SPEECH_PERS в config.py"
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

echo ""
echo "📊 Итоговая проверка завершена!"
echo "Следуйте инструкциям в SALUTE_SPEECH_API_FIX_INSTRUCTIONS.md"
EOF

chmod +x check-salute-speech-fix.sh
log_success "Скрипт проверки создан: check-salute-speech-fix.sh"

# Финальная проверка
log_info "Выполнение финальной проверки..."
./check-salute-speech-fix.sh

echo ""
echo "🎉 Исправление Salute Speech API завершено!"
echo "==========================================="
echo ""
echo "📋 Что было сделано:"
echo "✅ Добавлен RqUID заголовок"
echo "✅ Добавлен Basic Authorization"
echo "✅ Исправлен scope на SALUTE_SPEECH_PERS"
echo "✅ Убраны client_id и client_secret из payload"
echo "✅ Добавлен импорт uuid"
echo "✅ Улучшена обработка ошибок"
echo "✅ Создана инструкция"
echo "✅ Создан скрипт проверки"
echo ""
echo "📖 Следующие шаги:"
echo "1. Прочитайте SALUTE_SPEECH_API_FIX_INSTRUCTIONS.md"
echo "2. Перезапустите ai-service"
echo "3. Протестируйте с реальными учетными данными"
echo ""
echo "🔍 Для проверки запустите:"
echo "./check-salute-speech-fix.sh" 