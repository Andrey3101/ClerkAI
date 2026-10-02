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

Сервисы — отдельные git-репозитории, подключённые сабмодулями (`.gitmodules`): клонируйте с `git clone --recurse-submodules …` или выполните `git submodule update --init --recursive`.

### Лимиты запросов

Шлюз nginx ограничивает частоту запросов с одного IP: `POST /api/auth/login`, `/api/auth/register`, `/api/auth/password-reset*` — 10 в минуту (всплеск до 5 сверх лимита), остальное `/api/*` — 20 в секунду (всплеск 40). При превышении — `429 {"detail":"Слишком много запросов, повторите позже"}`. За реверс-прокси из частной сети (Caddy, балансировщик) IP клиента берётся из `X-Forwarded-For`. Лимиты задаются в `frontend-service/nginx.conf` (`limit_req_zone`). Дополнительно auth-service ограничивает попытки входа по e-mail.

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
| caddy, backup | только в `docker-compose.prod.yml` | 80/443 (caddy) | HTTPS и резервные копии |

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

`tests/e2e/e2e.py` — 26 сценариев основной функциональности через шлюз: регистрация и вход, refresh/logout, роли и изоляция компаний, задачи (комментарии, таймер, серии, налоговые напоминания), встречи, клиенты, акты/счета с PDF, склад, финансы и налог, импорт выписок 1С/CSV, отчёты, уведомления, ИИ, подписка, привязка Telegram.

```bash
pip install httpx
docker compose up -d --build
BASE=http://localhost python tests/e2e/e2e.py
```

Тест создаёт новые компании с уникальными email, поэтому его можно запускать повторно. Сценарий бота проверяет внутренние эндпоинты напрямую (`AUTH_DIRECT`, `TASK_DIRECT`, `FIN_DIRECT`, `SERVICE_TOKEN`) и пропускается, если сервисы не опубликованы наружу. `tests/e2e/smtpsink.py` — локальный SMTP-приёмник (порт 2525, письма в `tests/e2e/mail/`): с ним и `MAIL_DIR=tests/e2e/mail` тест проверяет и вложение PDF в письме клиенту. `tests/e2e/mockllm.py` — мок OpenAI-совместимого API для проверки ИИ без внешнего провайдера (`AI_PROVIDER=openai_compatible`, `AI_BASE_URL=http://<хост>:9999/v1`, запуск с `AI_MOCK=1`).

## Продакшен (HTTPS, бэкапы)

`docker-compose.prod.yml` — надстройка над основным файлом:

- **caddy** (`caddy:2-alpine`) на портах 80/443: сертификат Let's Encrypt для `DOMAIN` выпускается и продлевается автоматически, HTTP → HTTPS, HSTS, gzip; конфиг — `deploy/caddy/Caddyfile`, сертификаты — в томе `caddy_data` (не удаляйте). `frontend` наружу не публикуется.
- auth- и notification-service получают `APP_URL=https://${DOMAIN}`, auth — `COOKIE_SECURE=true`.
- **backup** (`postgres:16-alpine`, скрипт `deploy/backup/backup.sh`): сразу после старта и далее раз в `BACKUP_INTERVAL_SEC` (по умолчанию сутки) — `pg_dump -Fc` всех пяти баз в `./backups/<db>-<YYYYmmdd-HHMMSS>.dump` (время UTC), копии старше `BACKUP_KEEP_DAYS` (14) удаляются, если текущий прогон прошёл без ошибок. Журнал — `docker compose … logs backup`.

```bash
# В .env дополнительно: DOMAIN=clerkai.example.ru, ACME_EMAIL=admin@example.ru
# DNS: A-запись DOMAIN → IP сервера; открыты порты 80 и 443. Нужен Docker Compose ≥ 2.24.
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# Внеплановая копия
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backup /scripts/backup.sh --once

# Восстановление одной базы (спросит подтверждение; перед этим сделает страховую копию текущей базы)
docker compose -f docker-compose.yml -f docker-compose.prod.yml stop auth-service
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backup \
  /scripts/restore.sh auth_db /backups/auth_db-20261003-030000.dump
docker compose -f docker-compose.yml -f docker-compose.prod.yml start auth-service
```

Каталог `./backups` лежит на том же сервере — регулярно копируйте его во внешнее хранилище (дампы содержат персональные данные: храните зашифрованными, доступ ограничьте).

### Чек-лист перед выкладкой

1. Lock-файлы зафиксированы (`frontend-service/package-lock.json`, `task-service/go.sum`) — обновляйте их вместе с зависимостями.
2. Схема БД: Python-сервисы применяют миграции Alembic при старте контейнера (`python -m app.migrate`), task-service — `AutoMigrate`.
3. Бэкапы: после первого запуска проверьте, что в `./backups` появились дампы, и один раз проверьте восстановление на тестовом стенде.
4. Оплата: проверьте сценарий на тестовом терминале T-Bank; при необходимости добавьте чек 54-ФЗ (`Receipt`) в `auth-service/app/tbank.py`.

## CI

GitHub Actions, `.github/workflows/ci.yml` в каждом репозитории:

| Репозиторий | Проверки |
|---|---|
| auth, documents, financial, notification | `ruff check --select F,E9,B --ignore B008`, `pytest -q`; отдельная job на PostgreSQL 16: `python -m app.migrate` на пустой базе, `alembic check`, повторный запуск миграций |
| ai, bot | ruff, `pytest -q` |
| task-service | gofmt, `go vet`, `go test`, `go build` |
| frontend-service | `npm ci`, `npm run lint`, `npm run build`, `nginx -t` |
| корневой | `docker compose config` (основной, prod, CI), `nginx -t`, `caddy validate`, `shellcheck` скриптов бэкапа; затем `docker compose up --build --wait` с тестовыми секретами, `tests/e2e/e2e.py`, проверка `429` на штатном nginx.conf, логи при падении, `down -v` |

Корневой CI клонирует сабмодули; если репозитории сервисов приватные, добавьте секрет `SUBMODULES_TOKEN` (PAT с правом чтения). Для e2e используется `docker-compose.ci.yml`: ослабленный лимит входа (тест делает много входов/регистраций подряд) и публикация auth/task/financial на `127.0.0.1` для сценария бота.
