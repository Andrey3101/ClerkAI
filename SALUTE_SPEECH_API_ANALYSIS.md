# Анализ соответствия Salute Speech API документации

## 🔍 Сравнение с документацией

### **1. Получение токена доступа (Access Token)**

#### **Документация:**
```python
import requests

url = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"

payload = {
    'scope': 'SALUTE_SPEECH_PERS'
}
headers = {
    'Content-Type': 'application/x-www-form-urlencoded',
    'Accept': 'application/json',
    'RqUID': '91ea929d-566c-4b21-b23d-713349c79bca',  # ❌ ОТСУТСТВУЕТ
    'Authorization': 'Basic <Authorization key>'  # ❌ ОТСУТСТВУЕТ
}

response = requests.request("POST", url, headers=headers, data=payload)
```

#### **Текущая реализация в ai-service:**
```python
# ai-service/services/speech.py
headers = {
    "Content-Type": "application/x-www-form-urlencoded",
    "Accept": "application/json",
    # ❌ ОТСУТСТВУЕТ: 'RqUID'
    # ❌ ОТСУТСТВУЕТ: 'Authorization'
}
payload = {
    "grant_type": "client_credentials",
    "client_id": self.client_id,
    "client_secret": self.client_secret,
    "scope": "SALUTE_SPEECH_PERS",
}
```

#### **Текущая реализация в config.py:**
```python
# ai-service/config.py
url = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
payload = {
    "client_id": config.SALUTE_CLIENT_ID,
    "client_secret": config.SALUTE_CLIENT_SECRET,
    "grant_type": "client_credentials",
    "scope": "SALUTE_SPEECH",  # ❌ НЕПРАВИЛЬНЫЙ SCOPE
}
# ❌ ОТСУТСТВУЕТ: headers с RqUID и Authorization
```

### **2. Отправка запроса к SaluteSpeech API**

#### **Документация:**
```python
import requests

url = "https://smartspeech.sber.ru/rest/v1/text:synthesize"

payload = {}
headers = {
    'Accept': 'application/json',
    'Authorization': 'Bearer <Access token>'
}

response = requests.request("GET", url, headers=headers, data=payload)
```

#### **Текущая реализация:**
```python
# ai-service/services/speech.py
headers = {
    "Content-Type": "audio/mpeg",
    "Accept": "application/json",
    "Authorization": f"Bearer {token}",
}
# ✅ ПРАВИЛЬНО: Authorization header
```

## 🚨 Найденные проблемы

### **1. Критические несоответствия:**

#### **❌ Отсутствует RqUID заголовок:**
- **Документация**: Требует `RqUID` - уникальный идентификатор запроса в формате uuid4
- **Реализация**: Заголовок отсутствует
- **Влияние**: API может отклонять запросы

#### **❌ Отсутствует Authorization заголовок:**
- **Документация**: Требует `Authorization: Basic <Authorization key>`
- **Реализация**: Использует `client_id` и `client_secret` в payload
- **Влияние**: Неправильная аутентификация

#### **❌ Неправильный scope:**
- **Документация**: `SALUTE_SPEECH_PERS`
- **config.py**: `SALUTE_SPEECH`
- **Влияние**: Неправильные права доступа

### **2. Несоответствия в методах:**

#### **❌ Неправильный endpoint для синтеза:**
- **Документация**: `/text:synthesize` (GET)
- **Реализация**: `/speech:async_recognize` (POST)
- **Влияние**: Разные операции (синтез vs распознавание)

## 🔧 План исправления

### **1. Исправление получения токена:**

#### **Обновить ai-service/services/speech.py:**
```python
import uuid

async def _get_access_token(self) -> str:
    """Получение токена доступа через OAuth."""
    current_time = asyncio.get_event_loop().time()
    if self.token and self.token_expiry > current_time + 60:
        return self.token

    # Генерация RqUID
    rquid = str(uuid.uuid4())
    
    # Создание Basic Authorization
    import base64
    auth_string = f"{self.client_id}:{self.client_secret}"
    auth_b64 = base64.b64encode(auth_string.encode()).decode()
    
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "RqUID": rquid,  # ✅ ДОБАВЛЕНО
        "Authorization": f"Basic {auth_b64}"  # ✅ ДОБАВЛЕНО
    }
    
    payload = {
        "scope": "SALUTE_SPEECH_PERS",  # ✅ ИСПРАВЛЕНО
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(self.oauth_url, headers=headers, data=payload) as response:
            # ... остальной код
```

#### **Обновить ai-service/config.py:**
```python
import uuid
import base64

@staticmethod
def refresh_salute_token() -> None:
    """Обновление SALUTE_SPEECH_TOKEN."""
    url = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    
    # Генерация RqUID
    rquid = str(uuid.uuid4())
    
    # Создание Basic Authorization
    auth_string = f"{config.SALUTE_CLIENT_ID}:{config.SALUTE_CLIENT_SECRET}"
    auth_b64 = base64.b64encode(auth_string.encode()).decode()
    
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "RqUID": rquid,  # ✅ ДОБАВЛЕНО
        "Authorization": f"Basic {auth_b64}"  # ✅ ДОБАВЛЕНО
    }
    
    payload = {
        "scope": "SALUTE_SPEECH_PERS",  # ✅ ИСПРАВЛЕНО
    }
    
    try:
        response = requests.post(url, headers=headers, data=payload, verify=False, timeout=10)
        # ... остальной код
```

### **2. Исправление API вызовов:**

#### **Обновить endpoints:**
```python
# Для распознавания речи
url = f"{self.salute_base_url}/speech:async_recognize"

# Для синтеза речи (если нужно)
url = f"{self.salute_base_url}/text:synthesize"
```

## 📋 Чек-лист исправлений

### **Критические исправления:**
- [ ] Добавить `RqUID` заголовок в OAuth запросы
- [ ] Добавить `Authorization: Basic` заголовок
- [ ] Исправить scope на `SALUTE_SPEECH_PERS`
- [ ] Убрать `client_id` и `client_secret` из payload

### **Дополнительные исправления:**
- [ ] Проверить правильность endpoints
- [ ] Добавить обработку ошибок для новых заголовков
- [ ] Обновить тесты
- [ ] Обновить документацию

## 🎯 Рекомендации

### **1. Немедленные действия:**
1. Исправить OAuth запросы согласно документации
2. Добавить генерацию RqUID
3. Исправить scope
4. Протестировать с реальными учетными данными

### **2. Долгосрочные улучшения:**
1. Создать отдельный модуль для Salute Speech API
2. Добавить retry механизмы
3. Улучшить обработку ошибок
4. Добавить мониторинг API вызовов

---

## ⚠️ Важно

**Текущая реализация НЕ соответствует документации Salute Speech API!**

### **Критические проблемы:**
- ❌ Отсутствует RqUID заголовок
- ❌ Неправильная аутентификация
- ❌ Неправильный scope
- ❌ Неправильные endpoints

**Требуется немедленное исправление для корректной работы с API!** 