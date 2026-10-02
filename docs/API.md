# ClerkAI — API-контракт (единый источник правды)

Этот документ — контракт между фронтендом, сервисами и ботом. Любой эндпоинт, которого здесь нет, считается несуществующим.

## 1. Общие соглашения

- **Вход один:** браузер ходит только на nginx (контейнер `frontend`, порт 80). Пути **не переписываются**: каждый сервис сам обслуживает свои префиксы целиком, включая `/api`.
- **Формат:** JSON, ключи в `snake_case`. ID — UUID-строки. Даты-время — ISO 8601 UTC (`2026-10-02T12:00:00Z`), даты — `YYYY-MM-DD`. Деньги — число с 2 знаками (в БД `NUMERIC(14,2)`).
- **Списки:** `{"items": [...], "total": 42, "page": 1, "limit": 20}`. Параметры `page` (с 1) и `limit` (по умолчанию 20, максимум 100).
- **Ошибки:** HTTP-код + `{"detail": "Человекочитаемое сообщение на русском"}`. Ошибки валидации FastAPI (422) — стандартный формат FastAPI. Go-сервис возвращает тот же формат `{"detail": "..."}`.
- **Аутентификация:** `Authorization: Bearer <access_token>`. Без валидного токена — `401 {"detail":"Не авторизован"}`. Нет прав — `403`.
- **Мультиарендность:** каждый запрос ограничен `company_id` из токена. Чужой объект → `404` (не `403`, чтобы не раскрывать существование).
- **Внутренние вызовы** сервис→сервис идут на `/api/internal/...` с заголовком `X-Service-Token: <SERVICE_TOKEN>`. nginx отдаёт `404` на любые `/api/internal/` снаружи.
- **Health:** каждый сервис отдаёт `GET /health` → `{"status":"ok"}` (используется healthcheck в compose, наружу не публикуется).

## 2. Сервисы, порты, владение путями

| Сервис | Порт (внутри сети compose) | Префиксы путей | БД |
|---|---|---|---|
| auth-service (FastAPI) | 8001 | `/api/auth/`, `/api/users`, `/api/company`, `/api/subscription`, `/api/internal/auth/` | `auth_db` + Redis db 0 |
| ai-service (FastAPI) | 8002 | `/api/ai/` | нет (stateless) |
| documents-service (FastAPI) | 8003 | `/api/clients`, `/api/acts`, `/api/invoices`, `/api/reports`, `/api/products`, `/api/inventory/` | `documents_db` + volume `/data/documents` |
| notification-service (FastAPI) | 8004 | `/api/notifications`, `/api/internal/notifications` | `notifications_db` |
| financial-service (FastAPI) | 8005 | `/api/finance/`, `/api/tax/`, `/api/bank/`, `/api/contractors/` | `finance_db` |
| task-service (Go/Gin) | 8009 | `/api/tasks`, `/api/time/`, `/api/meetings`, `/api/important-dates` | `tasks_db` |
| bot-service (python-telegram-bot 21) | — (long polling) | — | нет |
| frontend (nginx + Vue SPA) | 80 → хост `${HTTP_PORT:-80}` | `/` и прокси `/api/*` | — |
| postgres:16 | 5432 (не публикуется) | | |
| redis:7 | 6379 (не публикуется, с паролем) | | |

Внутренние DNS-имена = имена сервисов compose: `auth-service`, `ai-service`, `documents-service`, `notification-service`, `financial-service`, `task-service`, `postgres`, `redis`.

## 3. JWT

- Алгоритм **HS256**, секрет `JWT_SECRET` (обязателен, ≥ 32 символов; при отсутствии сервис не стартует). Один секрет у всех сервисов.
- **Access token** (TTL `ACCESS_TOKEN_TTL_MIN`, по умолчанию 30 мин), claims:

```json
{
  "sub": "<user_id uuid>",
  "company_id": "<uuid>",
  "company_type": "self_employed | ip | ooo",
  "role": "owner | admin | user",
  "email": "user@example.com",
  "name": "Иван Петров",
  "typ": "access",
  "iss": "clerkai-auth",
  "iat": 1790000000,
  "exp": 1790001800,
  "jti": "<uuid>"
}
```

- **Refresh token** — тот же формат с `typ: "refresh"`, TTL `REFRESH_TOKEN_TTL_DAYS` (30 дней). Хранится в httpOnly-cookie `refresh_token` (`Path=/api/auth`, `SameSite=Strict`, `Secure` если `COOKIE_SECURE=true`). `jti` хранится в Redis (`refresh:<jti>` → user_id); при refresh старый jti удаляется, выдаётся новый (ротация). Logout удаляет jti.
- Проверка во всех сервисах: подпись HS256 (явно `algorithms=["HS256"]`), `typ == "access"`, `iss == "clerkai-auth"`, наличие `exp`, `sub`, `company_id`.
- Роли: `owner` — создатель компании (всё), `admin` — управление пользователями и данными компании, `user` — свои задачи и данные компании на чтение/запись по сущностям, кроме управления пользователями/компанией/подпиской.

## 4. auth-service

### Типы

```text
Company  { id, name, type: "self_employed"|"ip"|"ooo", inn: str|null, created_at }
User     { id, email, full_name, phone: str|null, position: str|null, role, is_active: bool,
           company: Company, telegram_linked: bool, created_at }
TokenResponse { access_token, token_type: "bearer", expires_in: int (сек), user: User }
Subscription { status: "trial"|"active"|"expired", plan: "standard", price: number,
               trial_ends_at: datetime|null, paid_until: datetime|null, days_left: int,
               auto_renew: bool, payments_enabled: bool }
```

### Эндпоинты

| Метод | Путь | Доступ | Тело / параметры | Ответ |
|---|---|---|---|---|
| POST | `/api/auth/register` | публичный | `{email, password (≥8), full_name, phone?, company_name, company_type, inn?}` | `201 TokenResponse` + cookie. Создаёт компанию, пользователя `owner`, триал `TRIAL_DAYS` дней. Дубль email → `409` |
| POST | `/api/auth/login` | публичный | `{email, password}` | `TokenResponse` + cookie. Неверно → `401 {"detail":"Неверный email или пароль"}`. Лимит: 10 попыток / 15 мин на email (Redis) → `429` |
| POST | `/api/auth/refresh` | cookie `refresh_token` или тело `{refresh_token}` | — | `TokenResponse` + новая cookie. Невалидный → `401` |
| POST | `/api/auth/logout` | cookie/тело | — | `204`, cookie очищается |
| GET | `/api/auth/me` | auth | — | `User` |
| PUT | `/api/auth/me` | auth | `{full_name?, phone?, position?}` | `User` |
| PUT | `/api/auth/me/password` | auth | `{current_password, new_password}` | `204` |
| POST | `/api/auth/password-reset` | публичный | `{email}` | `202 {"detail":"..."}` всегда (без перечисления email). Ссылка `${APP_URL}/reset-password?token=...` уходит письмом, если настроен SMTP |
| POST | `/api/auth/password-reset/confirm` | публичный | `{token, new_password}` | `204`; неверный/просроченный токен → `400` |
| POST | `/api/auth/telegram/link-code` | auth | — | `{code: "6 цифр", expires_in: 600, bot_username: str|null}` |
| DELETE | `/api/auth/telegram/link` | auth | — | `204` (отвязать) |
| GET | `/api/company` | auth | — | `Company` |
| PUT | `/api/company` | owner/admin | `{name?, inn?, type?}` | `Company` |
| DELETE | `/api/company` | owner | — | `204` (удаляет компанию и всех её пользователей) |
| GET | `/api/users` | owner/admin | `page, limit, role?, search?` | список `User` |
| POST | `/api/users` | owner/admin | `{email, full_name, password, role: "admin"|"user", phone?, position?}` | `201 User` |
| GET | `/api/users/{id}` | auth (своя компания) | — | `User` |
| PUT | `/api/users/{id}` | owner/admin | `{full_name?, phone?, position?, role?, is_active?}` (нельзя менять роль owner) | `User` |
| DELETE | `/api/users/{id}` | owner/admin | нельзя удалить себя и owner | `204` |
| GET | `/api/subscription` | auth | — | `Subscription` |
| POST | `/api/subscription/pay` | owner/admin | — | `{payment_url}` (T-Bank Init). Не настроено → `503 {"detail":"Онлайн-оплата не настроена"}` |
| POST | `/api/subscription/cancel-auto-renew` | owner/admin | — | `Subscription` |
| POST | `/api/auth/payments/tbank/notify` | T-Bank | JSON-уведомление T-Bank, проверка `Token` (SHA-256) | текст `OK` |

### Внутренние (X-Service-Token)

| Метод | Путь | Тело | Ответ |
|---|---|---|---|
| GET | `/api/internal/auth/users/{id}` | — | `{id, email, full_name, company_id, telegram_chat_id: int|null, is_active}` |
| POST | `/api/internal/auth/telegram/link` | `{code, chat_id}` | `{user_id, full_name}`; неверный код → `400` |
| POST | `/api/internal/auth/telegram/token` | `{chat_id}` | `{access_token, expires_in}` для привязанного пользователя; нет привязки → `404` |

## 5. task-service

### Типы

```text
Task { id, title, description: str, status: "todo"|"in_progress"|"done"|"cancelled",
       priority: "low"|"medium"|"high"|"urgent", due_date: datetime|null,
       assignee_id: uuid|null, assignee_name: str|null, created_by: uuid, created_by_name: str,
       tags: [str], company_id, created_at, updated_at, completed_at: datetime|null,
       comments_count: int, total_minutes: int }
Comment { id, task_id, author_id, author_name, text, created_at, updated_at }
TimeEntry { id, task_id, task_title, user_id, started_at, ended_at: datetime|null, duration_minutes: int }
Meeting { id, title, description, start_at, end_at, location, participants: [str],
          client_id: uuid|null, created_by, created_at, updated_at }
ImportantDate { id, title, date: "YYYY-MM-DD", type: "deadline"|"birthday"|"holiday"|"payment"|"other",
                remind_days_before: int, description, created_at }
```

`assignee_name` / `created_by_name` — денормализованные из токена создателя (`name`) и из тела запроса (`assignee_name`) — task-service не ходит в auth за именами.

### Эндпоинты

| Метод | Путь | Описание |
|---|---|---|
| GET | `/api/tasks` | фильтры `status, priority, assignee_id, search, mine=true` (назначены мне или созданы мной), `due_from, due_to`, `sort` (`created_at`, `-created_at`, `due_date`, `-due_date`, `priority`, `-updated_at`), `page, limit` → список `Task` |
| POST | `/api/tasks` | `{title, description?, status?, priority?, due_date?, assignee_id?, assignee_name?, tags?}` → `201 Task` |
| GET/PUT/DELETE | `/api/tasks/{id}` | PUT — частичное обновление теми же полями. Переход в `done` выставляет `completed_at`. `user` может изменять/удалять только задачи, где он автор или исполнитель; `owner/admin` — любые в компании |
| GET | `/api/tasks/stats` | `{total, by_status:{todo,in_progress,done,cancelled}, by_priority:{low,medium,high,urgent}, overdue, due_today, completed_this_week}` |
| GET | `/api/tasks/activity?days=30` | `{items:[{date:"YYYY-MM-DD", created:int, completed:int}]}` за последние N дней |
| GET | `/api/tasks/suggestions` | `{items:[{task_id, title, reason}]}` — просроченные, срок ≤ 2 дней, `urgent/high` в `todo` |
| POST | `/api/tasks/bulk-assign` | `{task_ids:[uuid], assignee_id, assignee_name?}` → `{updated:int}` |
| POST | `/api/tasks/recurring` | поля задачи + `{recurrence:"daily"|"weekly"|"monthly", count:1..52, start_date}` → `201 {items:[Task]}` |
| POST | `/api/tasks/tax-reminders` | `{year}` → создаёт задачи-напоминания по срокам уплаты для `company_type` из токена → `201 {items:[Task]}` |
| GET/POST | `/api/tasks/{id}/comments` | POST `{text}` → `201 Comment` |
| PUT/DELETE | `/api/tasks/{id}/comments/{comment_id}` | только автор или owner/admin |
| POST | `/api/tasks/{id}/time/start` | запускает таймер (если у пользователя был активный — он останавливается) → `201 TimeEntry` |
| POST | `/api/time/stop` | `{task_id?}` → останавливает активный таймер пользователя → `TimeEntry`; нет активного → `404` |
| GET | `/api/time/active` | `{items:[TimeEntry]}` активные таймеры текущего пользователя |
| GET | `/api/time/report` | `from, to, user_id?` (owner/admin могут смотреть любого) → `{total_minutes, by_task:[{task_id, title, minutes}], entries:[TimeEntry]}` |
| GET/POST | `/api/meetings` | GET: `from, to, page, limit`; POST `{title, description?, start_at, end_at, location?, participants?, client_id?}` |
| GET/PUT/DELETE | `/api/meetings/{id}` | |
| GET/POST | `/api/important-dates` | GET: `from, to` |
| GET/PUT/DELETE | `/api/important-dates/{id}` | |

Уточнения реализации (совместимые расширения):
- `due_from`/`due_to` (`/api/tasks`), `from`/`to` (`/api/time/report`, `/api/meetings`) принимают `YYYY-MM-DD` или ISO 8601; фильтр — полуинтервал `[from, to)`, для даты без времени `to` включает весь день. `due_date`/`start_date` в теле — ISO 8601 или `YYYY-MM-DD` (тогда 12:00 UTC).
- `status` и `priority` в `GET /api/tasks` — один или несколько через запятую (`status=todo,in_progress`).
- `GET /api/tasks/{id}/comments` и `GET /api/important-dates` — со стандартной пагинацией `page, limit` (ответ — список `{items,total,page,limit}`).
- `GET /api/time/report`: по умолчанию последние 30 дней; период не длиннее 366 дней (иначе `422`); `user` без `user_id` видит только свои записи, `owner/admin` без `user_id` — всю компанию.

Фоновая задача (раз в час): задачи со сроком в ближайшие 24 ч, по которым ещё не было напоминания, → `POST notification-service /api/internal/notifications` исполнителю (или автору).
При назначении задачи на другого пользователя — уведомление исполнителю.

## 6. documents-service

### Типы

```text
Client { id, name, type: "individual"|"ip"|"company", inn, kpp, ogrn, email, phone, address,
         contact_person, notes, created_at, updated_at }
DocItem { name, quantity: number, unit: str ("шт", "усл", "час"), price: number, amount: number }
Act / Invoice { id, number: str, date: "YYYY-MM-DD", client_id, client_name, items:[DocItem],
                total: number, vat_rate: number|null, status: "draft"|"sent"|"signed"|"paid"|"cancelled",
                notes, due_date: "YYYY-MM-DD"|null (только invoice), created_by, created_at, updated_at }
Report { id, title, type: "tasks"|"finance"|"time"|"clients"|"inventory", period_from, period_to,
         content: str (markdown), data: object, created_by, created_at, updated_at }
Product { id, name, sku, unit, price, cost, quantity, min_quantity, category, created_at, updated_at }
InventoryTransaction { id, product_id, product_name, type: "in"|"out"|"adjust", quantity, note, created_by, created_at }
```

### Эндпоинты

| Метод | Путь | Описание |
|---|---|---|
| GET/POST | `/api/clients` | GET: `search, type, page, limit` |
| GET/PUT/DELETE | `/api/clients/{id}` | |
| GET | `/api/clients/{id}/stats` | `{acts_count, invoices_count, revenue_total, paid_total, last_document_date, average_check}` |
| GET/POST | `/api/acts` | GET: `status, client_id, search, date_from, date_to, page, limit`. POST `{client_id, date?, items, status?, notes?, vat_rate?, number?}`; номер по умолчанию — автоинкремент в рамках компании и года (`2026-001`) |
| GET/PUT/DELETE | `/api/acts/{id}` | total пересчитывается сервером |
| GET | `/api/acts/{id}/pdf` | `application/pdf` (кириллица — шрифт DejaVu) |
| GET/POST | `/api/invoices` | как acts (+ `due_date`) |
| GET/PUT/DELETE | `/api/invoices/{id}` | |
| GET | `/api/invoices/{id}/pdf` | |
| GET | `/api/reports` | `type, page, limit` |
| POST | `/api/reports/generate` | `{type, period_from, period_to, title?}` → `201 Report`. Данные для `tasks`/`time` берутся из task-service, для `finance` — из financial-service (запрос с тем же Bearer-токеном пользователя), для `clients`/`inventory` — локально |
| GET/PUT/DELETE | `/api/reports/{id}` | PUT `{title?, content?}` |
| GET | `/api/reports/{id}/pdf` | |
| GET/POST | `/api/products` | GET: `search, category, low_stock=true, page, limit` |
| GET/PUT/DELETE | `/api/products/{id}` | |
| GET/POST | `/api/inventory/transactions` | GET: `product_id, page, limit`; POST `{product_id, type, quantity, note?}` (меняет остаток; `out` больше остатка → `400`) |
| GET | `/api/inventory/analytics` | `{total_products, total_quantity, stock_value, low_stock:[Product], top_moving:[{product_id, name, out_quantity}]}` (за 30 дней) |
| GET | `/api/inventory/forecast` | `product_id, days=30` → `{product_id, name, current_quantity, avg_daily_out, forecast_out, days_until_stockout: number|null, recommended_order: number}` |

Расширения: в `Act/Invoice` (тело POST/PUT и ответ) есть поля `seller_name: str` (≤ 255) и `seller_inn: str` (≤ 12) — реквизиты исполнителя для PDF (по умолчанию `""`). `POST /api/reports/generate` для `type=time` принимает период не длиннее 366 дней (`422`). В task-service за данными отчётов documents-service передаёт границы периода как `YYYY-MM-DD`.

## 7. financial-service

### Типы

```text
Transaction { id, type: "income"|"expense", amount, date: "YYYY-MM-DD", category, description,
              counterparty, counterparty_inn, client_id: uuid|null, source: "manual"|"bank_import"|"bot",
              bank_account_id: uuid|null, payer_type: "individual"|"legal"|null, created_by, created_at }
BankAccount { id, bank_name, account_number, bik, currency: "RUB", balance: number|null,
              last_import_at: datetime|null, created_at }
```

`payer_type` нужен для НПД: доход от физлиц облагается 4%, от юрлиц/ИП — 6%.

### Эндпоинты

| Метод | Путь | Описание |
|---|---|---|
| GET/POST | `/api/finance/transactions` | GET: `type, category, date_from, date_to, search, page, limit` |
| GET/PUT/DELETE | `/api/finance/transactions/{id}` | |
| GET | `/api/finance/summary` | `date_from, date_to` → `{income, expense, profit, by_category:[{category, type, amount}], by_month:[{month:"YYYY-MM", income, expense}]}` |
| GET | `/api/finance/categories` | `{income:[str], expense:[str]}` |
| GET | `/api/tax/estimate` | `year, quarter?` → `{regime, period, income, income_individuals, income_legal, expenses, tax_base, tax, rate_description, notes:[str]}` по `company_type` из токена (`self_employed` → НПД 4%/6% с налоговым вычетом 10 000 ₽; `ip`/`ooo` → УСН «доходы» 6% по умолчанию) |
| GET | `/api/tax/calendar` | `year` → `{items:[{date, title, description, regime}]}` |
| GET/POST | `/api/bank/accounts` | POST `{bank_name, account_number, bik?, currency?}` |
| GET/PUT/DELETE | `/api/bank/accounts/{id}` | |
| POST | `/api/bank/accounts/{id}/import` | multipart `file` — выписка в формате 1С `ClientBankExchange` (cp1251/utf-8) или CSV (`date;amount;description;counterparty;inn`) → `{imported, skipped, errors:[str]}`; дубликаты пропускаются |
| GET | `/api/contractors/check` | `inn` → данные из DaData (`DADATA_API_KEY`) `{inn, kpp, ogrn, name, status, address, registration_date, management, okved, risk_flags:[str]}`; ключ не задан → `503 {"detail":"Проверка контрагентов не настроена"}` |

Расширения `GET /api/tax/estimate` (необязательные): `regime=usn_income|usn_income_expense` (объект УСН для `ip/ooo`, по умолчанию `usn_income`) и `deduction_used` (0..10000 — израсходованный ранее вычет НПД, ₽). `POST /api/finance/transactions` принимает `source: "manual"|"bot"` (по умолчанию `manual`); `date` и `category` необязательны (сегодня по МСК / «Прочие доходы|расходы»).

## 8. ai-service

Провайдер задаётся env: `AI_PROVIDER=gigachat | openai_compatible`. Для `openai_compatible` — `AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL` (подходит DeepSeek, YandexGPT через OpenAI-совместимый API, OpenAI, локальная модель). Для `gigachat` — `GIGACHAT_AUTH_KEY`, `GIGACHAT_SCOPE`, `GIGACHAT_MODEL`, `GIGACHAT_CA_BUNDLE`. Распознавание речи — SaluteSpeech (`SALUTE_SPEECH_AUTH_KEY`). Если провайдер не настроен — `503 {"detail":"ИИ-провайдер не настроен"}`.

| Метод | Путь | Тело | Ответ |
|---|---|---|---|
| GET | `/api/ai/status` | — | `{llm_configured, provider, model, stt_configured}` |
| POST | `/api/ai/chat` | `{message, history?:[{role:"user"|"assistant", content}]}` (history ≤ 20) | `{reply, provider}` |
| POST | `/api/ai/voice` | multipart `file` (ogg/opus, webm, wav, mp3; ≤ 10 МБ) | `{text, reply, intent}` |
| POST | `/api/ai/intent` | `{text}` | `{intent}` |
| POST | `/api/ai/competitors` | `{business, city?, competitors?:[str], notes?}` | `{analysis}` (markdown) |
| POST | `/api/ai/promotion` | `{business, audience?, budget?, goals?}` | `{recommendations}` (markdown) |
| POST | `/api/ai/client-analysis` | `{client: object, stats: object}` | `{summary}` (markdown) |

Ограничение распознавания (SaluteSpeech): `webm` принимается, но отвечает `415` (браузер должен прислать WAV PCM16 моно, ogg/opus или mp3); остальные форматы — не более 2 МБ (~1 мин, иначе `413`). Речь не распознана → `422 {"detail":"Не удалось распознать речь"}`.

`intent`: `{"type": "create_task"|"add_income"|"add_expense"|"none", "title"?: str, "amount"?: number, "description"?: str, "due_date"?: "YYYY-MM-DD"}` — фронтенд/бот сами выполняют действие через соответствующий сервис.

## 9. notification-service

```text
Notification { id, user_id, title, message, type: "info"|"task"|"finance"|"system", link: str|null,
               is_read: bool, created_at }
Settings { email_enabled: bool, telegram_enabled: bool }
```

| Метод | Путь | Описание |
|---|---|---|
| GET | `/api/notifications` | `unread_only, page, limit` → список + поле `unread_count` |
| GET | `/api/notifications/unread-count` | `{unread_count}` |
| POST | `/api/notifications/{id}/read` | `Notification` |
| POST | `/api/notifications/read-all` | `{updated}` |
| DELETE | `/api/notifications/{id}` | `204` |
| GET/PUT | `/api/notifications/settings` | `Settings` |
| POST | `/api/internal/notifications` | (X-Service-Token) `{user_id, company_id?, title, message, type?, link?}` → `201 Notification`; дополнительно email (SMTP) и Telegram (Bot API) по настройкам пользователя, адресаты берутся из `GET auth-service /api/internal/auth/users/{id}` |

## 10. bot-service (Telegram)

Команды: `/start`, `/help`, `/link <код>` (код из профиля на сайте), `/unlink`, `/tasks`, `/task <текст>`, `/done <номер из /tasks>`, `/income <сумма> <описание>`, `/expense <сумма> <описание>`, `/summary` (текущий месяц). Свободный текст → `/api/ai/chat`, голосовое → `/api/ai/voice` и выполнение `intent`. Бот получает access-токен пользователя через `/api/internal/auth/telegram/token` и ходит в сервисы по внутренним адресам.

## 11. Переменные окружения (см. `.env.example`)

Обязательные: `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `JWT_SECRET`, `SERVICE_TOKEN`. Остальные — опциональные интеграции (ИИ, SaluteSpeech, T-Bank, SMTP, Telegram, DaData).

## 12. Сквозные бизнес-процессы (v2.1)

### 12.1. Оплата документа → доход в финансах

- В актах и счетах появляются поля ответа `paid_at: "YYYY-MM-DD" | null` и `income_synced: bool`. В запросе PUT можно передать `paid_at` (по умолчанию — сегодня по Москве при переводе в `paid`).
- Когда документ переходит в статус `paid` (или у оплаченного документа меняются `paid_at`/позиции), documents-service вызывает financial-service:
  `PUT /api/internal/finance/document-income` (X-Service-Token), тело
  `{company_id, company_type, document_id, kind: "act"|"invoice", number, date: paid_at, amount: total, client_name, client_inn, payer_type: "individual"|"legal", created_by}`.
  financial-service создаёт или обновляет одну операцию дохода с `external_id = "doc:<document_id>"`, `source = "document"`, `document_id`, категория «Оказание услуг» → `200 Transaction`.
- Когда документ уходит из статуса `paid` или удаляется — `DELETE /api/internal/finance/document-income/{document_id}?company_id=<uuid>` → `204` (идемпотентно).
- Если financial-service недоступен, документ всё равно сохраняется с `income_synced=false`; фоновая задача documents-service раз в 5 минут повторяет синхронизацию.
- `payer_type`: клиент `individual` → `individual`, иначе `legal`.
- В `Transaction` добавляются `source: "document"` и поле `document_id: uuid | null`.
- Уточнения documents-service: `paid_at` принимается и в POST; у неоплаченного документа `paid_at` всегда `null` (переданное значение игнорируется). Повторная синхронизация — при изменении у оплаченного документа `total`, `paid_at`, номера или клиента. Документ с суммой 0 доход не создаёт. Документы, оплаченные до v2.1 (без `paid_at`), автоматически в финансы не выгружаются — только после явной передачи `paid_at`. `income_synced=true` у неоплаченного документа означает, что удаление дохода в financial-service не удалось и будет повторено фоновой задачей (`INCOME_SYNC_INTERVAL_SEC`, по умолчанию 300 с).
- Уточнения financial-service: `amount` должен быть > 0 (иначе `422`); `client_inn` не проверяется по контрольной сумме (обрезается до 12 символов); описание операции — «Оплата по акту № …» / «Оплата по счёту № …». Повторный PUT обновляет сумму, дату, контрагента и `payer_type`, но сохраняет изменённые пользователем `category`, `npd_receipt` и собственное описание. `source: "document"` нельзя задать через публичный `POST /api/finance/transactions`.
- Публичные `PUT /api/finance/transactions/{id}` для операции с `source: "document"` меняют только `category`, `description`, `npd_receipt` (повторная отправка прочих полей без изменений допустима); попытка изменить другое поле или `DELETE` → `409 {"detail":"Операция создана из документа — измените документ"}`.

### 12.2. Отправка документа клиенту по e-mail

- `POST /api/acts/{id}/send`, `POST /api/invoices/{id}/send`, тело `{to?: email, message?: str (≤ 2000)}` → `202 {sent_to}`. По умолчанию `to` — email клиента; нет адреса → `422`. PDF прикладывается вложением. Документ в статусе `draft` переводится в `sent`.
- Доставку выполняет notification-service: `POST /api/internal/notifications/email` (X-Service-Token), тело `{to, subject, text, attachments?: [{filename, content_type, content_base64}]}` (`subject` ≤ 300, `text` ≤ 20000, `filename` ≤ 200; вложения ≤ 10 МБ суммарно, иначе `413`; некорректный base64 → `422`) → `202 {sent: true}`; письмо отправляется синхронно в рамках запроса; SMTP не настроен → `503 {"detail":"Отправка писем не настроена"}`; ошибка SMTP/сети → `502`. documents-service пробрасывает 503/502 пользователю с понятным текстом.
- Ответы documents-service: нет адреса — `422 {"detail":"У клиента не указан email — укажите адрес получателя"}`, email клиента некорректен — `422` с аналогичным текстом; `503 {"detail":"Отправка писем не настроена администратором"}`; `502 {"detail":"Не удалось отправить письмо"}`. Тема — «Акт № N от ДД.ММ.ГГГГ» / «Счёт № N от ДД.ММ.ГГГГ», вложение `Акт_N.pdf` / `Счёт_N.pdf`.

### 12.3. Напоминания

- task-service (фоновая задача раз в час): важные даты — уведомление автору, когда до даты осталось не больше `remind_days_before` дней (для `birthday`/`holiday` — ежегодно по годовщине); не чаще одного раза на дату. В `ImportantDate` добавляется `created_by`.
- documents-service (раз в час): просроченные счета (`due_date < сегодня`, статус `sent`) — уведомление автору счёта «Счёт № … просрочен», один раз на счёт.
- financial-service: для `company_type = self_employed` при пересечении 80% (1 920 000 ₽) и 100% (2 400 000 ₽) годового лимита НПД по сумме доходов года — уведомление пользователю, создавшему операцию; один раз на компанию, год и порог.
  Проверка выполняется после создания/изменения дохода (публичный API и бот, импорт выписки, `document-income`) по календарному году операции; если одна операция перешагнула оба порога — одно уведомление (о 100%), оба порога отмечаются. Уведомление: `type: "finance"`, `link: "/finance"`.

### 12.4. Чеки НПД («Мой налог»)

- У операций дохода появляется `npd_receipt: str | null` (номер чека из приложения «Мой налог», ≤ 64 символа); задаётся при создании/изменении операции. Для расхода непустой `npd_receipt` → `422`; пустая строка = `null`; при смене типа на `expense` чек сбрасывается.
- `GET /api/finance/summary` дополнительно возвращает `incomes_without_receipt: int` — количество доходов за период без номера чека (имеет смысл для самозанятых; для остальных всегда 0).
- Прямой интеграции с «Мой налог» нет: партнёрский API ФНС требует статуса партнёра.

### 12.5. Удаление компании (152-ФЗ)

- `DELETE /api/company` (owner) сначала вызывает очистку во всех сервисах, затем удаляет компанию и пользователей в auth:
  `POST /api/internal/tasks/purge`, `POST /api/internal/documents/purge`, `POST /api/internal/finance/purge`, `POST /api/internal/notifications/purge` (X-Service-Token), тело `{company_id, user_ids: [uuid]}` → `200 {deleted: int}`.
- Сервисы вызываются по очереди (tasks → documents → finance → notifications), таймаут 30 с; после очистки отзываются refresh-сессии пользователей компании.
- Если хотя бы один сервис не ответил успехом (не 2xx или ошибка сети; следующие сервисы уже не вызываются) — `502 {"detail":"Не удалось удалить данные во всех сервисах, повторите попытку"}`, данные в auth не удаляются (повтор безопасен: очистка идемпотентна).

### 12.6. Согласие на обработку персональных данных

- `POST /api/auth/register` требует `pd_consent: true` (иначе `422`). Сохраняются `pd_consent_at` и `pd_consent_version` (env `PD_CONSENT_VERSION`, по умолчанию `2026-10`). `User` в ответах содержит `pd_consent_at: datetime | null`.

### 12.7. Миграции схемы

- Python-сервисы с БД (auth, documents, financial, notification) управляют схемой через Alembic (`alembic/`); при старте контейнера выполняется `alembic upgrade head`. Если таблицы уже созданы прежним `create_all`, а таблицы `alembic_version` нет — базовая ревизия помечается как применённая (`stamp`) и применяются последующие. task-service использует `AutoMigrate` (GORM добавляет новые колонки и индексы).
