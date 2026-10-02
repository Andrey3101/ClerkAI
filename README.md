# ClerkAI

ИИ-помощник для самозанятых, ИП и небольших ООО: задачи и встречи, клиенты, акты и счета в PDF, учёт доходов и расходов, расчёт налога (НПД/УСН) и налоговый календарь, импорт банковских выписок, проверка контрагентов, склад, отчёты, ИИ-ассистент (текст и голос) и Telegram-бот.

- Архитектура и потоки данных — [ARCHITECTURE.md](ARCHITECTURE.md)
- API-контракт всех сервисов — [docs/API.md](docs/API.md)

## Быстрый старт

Нужны Docker и Docker Compose v2.

```bash
cp .env.example .env
# Сгенерируйте и впишите обязательные значения:
#   POSTGRES_PASSWORD, REDIS_PASSWORD, JWT_SECRET, SERVICE_TOKEN
#   (например: openssl rand -hex 32 — только буквы и цифры)
docker compose up -d --build
```

Откройте http://localhost (порт меняется переменной `HTTP_PORT`), зарегистрируйтесь — будет создана компания и 14-дневный пробный период.

Проверка состояния: `docker compose ps` (все сервисы должны быть `healthy`), логи — `docker compose logs -f <сервис>`.

## Что включается без внешних ключей

Работает сразу: регистрация и вход, задачи, комментарии, учёт времени, встречи и важные даты, клиенты, акты и счета (PDF), отчёты, склад, финансы, расчёт налога и календарь, импорт выписок (1С/CSV), уведомления в интерфейсе.

Требуют настройки в `.env` (без неё соответствующие функции честно отвечают «не настроено»):

| Функция | Переменные |
|---|---|
| ИИ-ассистент, анализ конкурентов, продвижения, клиентов | `AI_PROVIDER` + `GIGACHAT_*` или `AI_BASE_URL`/`AI_API_KEY`/`AI_MODEL` |
| Голосовой ввод | `SALUTE_SPEECH_AUTH_KEY` (+ сертификат Минцифры в `deploy/certs`) |
| Письма (сброс пароля, уведомления) | `SMTP_*` |
| Telegram-бот и уведомления в Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME` |
| Онлайн-оплата подписки | `TBANK_TERMINAL_KEY`, `TBANK_PASSWORD` |
| Проверка контрагентов по ИНН | `DADATA_API_KEY` |

### GigaChat и SaluteSpeech

API Сбера используют сертификаты НУЦ Минцифры. Скачайте корневой сертификат (`russian_trusted_root_ca.pem`) с портала Госуслуг, положите в `deploy/certs/` и укажите `GIGACHAT_CA_BUNDLE=/certs/russian_trusted_root_ca.pem`. Проверка TLS нигде не отключается.

### Персональные данные (152-ФЗ)

В ИИ-провайдер уходят тексты пользователя и данные клиентов. Для работы в РФ рекомендуем GigaChat или YandexGPT. Использование зарубежного провайдера — трансграничная передача ПДн: нужны уведомление РКН и правовые основания.

## Сервисы

| Сервис | Стек | Порт в сети compose | Назначение |
|---|---|---|---|
| frontend | Vue 3 + Vuetify 3 + Vite, nginx | 80 (единственный внешний) | SPA и шлюз `/api/*` |
| auth-service | FastAPI | 8001 | пользователи, компании, JWT, подписка, T-Bank, привязка Telegram |
| ai-service | FastAPI | 8002 | LLM (GigaChat / OpenAI-совместимые), SaluteSpeech |
| documents-service | FastAPI + ReportLab | 8003 | клиенты, акты, счета, отчёты, склад |
| notification-service | FastAPI | 8004 | уведомления (интерфейс, e-mail, Telegram) |
| financial-service | FastAPI | 8005 | операции, налоги, банковские счета и выписки, контрагенты |
| task-service | Go (gin, gorm) | 8009 | задачи, комментарии, учёт времени, встречи, важные даты |
| bot-service | python-telegram-bot 21 | — | Telegram-бот |
| postgres 16, redis 7 | | не публикуются | |

## Разработка

Бэкенд-сервис локально (пример):

```bash
cd financial-service
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pytest
DATABASE_URL=postgresql+asyncpg://... JWT_SECRET=... SERVICE_TOKEN=... uvicorn app.main:app --reload --port 8005
```

task-service: `cd task-service && go mod tidy && go test ./... && go run .`

Фронтенд: `cd frontend-service && npm install && npm run dev` — dev-сервер Vite проксирует `/api/*` на локальные порты сервисов (см. `vite.config.js`).

### Сквозные тесты

`tests/e2e/e2e.py` — 20 сценариев основной функциональности через шлюз: регистрация и вход, refresh/logout, роли и изоляция компаний, задачи (комментарии, таймер, серии, налоговые напоминания), встречи, клиенты, акты/счета с PDF, склад, финансы и налог, импорт выписок 1С/CSV, отчёты, уведомления, ИИ, подписка, привязка Telegram.

```bash
pip install httpx
docker compose up -d --build
BASE=http://localhost python tests/e2e/e2e.py
```

Тест создаёт новые компании с уникальными email, поэтому его можно запускать повторно. Сценарий бота проверяет внутренние эндпоинты напрямую (`AUTH_DIRECT`, `TASK_DIRECT`, `FIN_DIRECT`, `SERVICE_TOKEN`) и пропускается, если сервисы не опубликованы наружу. `tests/e2e/mockllm.py` — мок OpenAI-совместимого API для проверки ИИ без внешнего провайдера (`AI_PROVIDER=openai_compatible`, `AI_BASE_URL=http://<хост>:9999/v1`, запуск с `AI_MOCK=1`).

## Перед выкладкой в прод

1. Lock-файлы зафиксированы (`frontend-service/package-lock.json`, `task-service/go.sum`) — обновляйте их вместе с зависимостями.
2. Поставьте TLS-терминатор (Caddy/Traefik/nginx) перед `frontend`, задайте `APP_URL=https://…` и `COOKIE_SECURE=true`.
3. Таблицы создаются автоматически при старте сервисов (`create_all` / `AutoMigrate`). Для изменений схемы в будущем подключите миграции (Alembic / golang-migrate).
4. Резервное копирование тома `postgres_data`.
5. Оплата: проверьте сценарий на тестовом терминале T-Bank; при необходимости добавьте чек 54-ФЗ (`Receipt`) в `auth-service/app/tbank.py`.
