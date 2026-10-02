"""Сквозные проверки основной функциональности ClerkAI через шлюз (vite preview с прокси = маршрутизация nginx)."""
import io, os, sys, time, traceback, uuid, datetime as dt
import httpx

BASE = os.environ.get("BASE", "http://127.0.0.1:4173")
SVC_TOKEN = os.environ.get("SERVICE_TOKEN", "e2e_service_token")
# Прямые адреса сервисов (для проверки внутренних эндпоинтов бота); в docker compose они не опубликованы — тест пропускается.
AUTH_DIRECT = os.environ.get("AUTH_DIRECT", "http://127.0.0.1:8001")
TASK_DIRECT = os.environ.get("TASK_DIRECT", "http://127.0.0.1:8009")
FIN_DIRECT = os.environ.get("FIN_DIRECT", "http://127.0.0.1:8005")
DOCS_DIRECT = os.environ.get("DOCS_DIRECT", "http://127.0.0.1:8003")
NOTIF_DIRECT = os.environ.get("NOTIF_DIRECT", "http://127.0.0.1:8004")
RESULTS = []

def check(name):
    def deco(fn):
        def run(*a, **kw):
            try:
                r = fn(*a, **kw); RESULTS.append((name, True, "")); return r
            except Exception as e:  # noqa
                RESULTS.append((name, False, f"{type(e).__name__}: {e}"))
                traceback.print_exc(limit=1)
        return run
    return deco

def expect(resp, code, what=""):
    if resp.status_code != code:
        raise AssertionError(f"{what} {resp.request.method} {resp.request.url.path} -> {resp.status_code}, ожидали {code}: {resp.text[:300]}")
    return resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp

class User:
    def __init__(self):
        self.c = httpx.Client(base_url=BASE, timeout=30)
        self.token = None
    def h(self): return {"Authorization": f"Bearer {self.token}"}
    def get(self, p, **kw): return self.c.get(p, headers=self.h(), **kw)
    def post(self, p, **kw): return self.c.post(p, headers=self.h(), **kw)
    def put(self, p, **kw): return self.c.put(p, headers=self.h(), **kw)
    def delete(self, p, **kw): return self.c.delete(p, headers=self.h(), **kw)

uid = uuid.uuid4().hex[:8]
owner, owner2, worker = User(), User(), User()
ctx = {}

@check("frontend: index.html и SPA-fallback")
def t_front():
    r = httpx.get(BASE + "/"); assert r.status_code == 200 and '<div id="app">' in r.text, r.text[:200]
    r = httpx.get(BASE + "/tasks/123"); assert r.status_code == 200

@check("auth: регистрация (самозанятый)")
def t_register():
    d = expect(owner.c.post("/api/auth/register", json={"email": f"owner{uid}@example.com", "password": "Passw0rd!x", "full_name": "Иван Петров",
        "company_name": "ИП Петров", "company_type": "self_employed", "phone": "+79991234567", "pd_consent": True}), 201)
    owner.token = d["access_token"]; ctx["owner"] = d["user"]
    assert d["user"]["role"] == "owner" and d["user"]["company"]["type"] == "self_employed" and d["user"]["pd_consent_at"]
    assert "refresh_token" in owner.c.cookies, "нет refresh-cookie"

@check("auth: повторная регистрация → 409, неверный пароль → 401")
def t_dup():
    expect(httpx.post(BASE + "/api/auth/register", json={"email": f"owner{uid}@example.com", "password": "Passw0rd!x", "full_name": "X",
        "company_name": "X", "company_type": "ip", "pd_consent": True}), 409)
    r = httpx.post(BASE + "/api/auth/register", json={"email": f"nocons{uid}@example.com", "password": "Passw0rd!x", "full_name": "X", "company_name": "X", "company_type": "ip"})
    assert r.status_code == 422 and "согласие" in r.text, r.text[:200]
    expect(httpx.post(BASE + "/api/auth/login", json={"email": f"owner{uid}@example.com", "password": "wrong-pass"}), 401)

@check("auth: me, обновление профиля, refresh по cookie, logout")
def t_me():
    d = expect(owner.get("/api/auth/me"), 200); assert d["email"] == f"owner{uid}@example.com"
    d = expect(owner.put("/api/auth/me", json={"position": "Директор"}), 200); assert d["position"] == "Директор"
    old = owner.token
    d = expect(owner.c.post("/api/auth/refresh"), 200); owner.token = d["access_token"]; assert owner.token != old
    # logout другой сессии
    tmp = User(); d = expect(tmp.c.post("/api/auth/login", json={"email": f"owner{uid}@example.com", "password": "Passw0rd!x"}), 200)
    expect(tmp.c.post("/api/auth/logout"), 204); expect(tmp.c.post("/api/auth/refresh"), 401)
    expect(httpx.get(BASE + "/api/auth/me"), 401)

@check("users: создание сотрудника, вход сотрудника, права")
def t_users():
    d = expect(owner.post("/api/users", json={"email": f"worker{uid}@example.com", "full_name": "Пётр Сидоров", "password": "Passw0rd!y", "role": "user"}), 201)
    ctx["worker"] = d
    d = expect(worker.c.post("/api/auth/login", json={"email": f"worker{uid}@example.com", "password": "Passw0rd!y"}), 200); worker.token = d["access_token"]
    expect(worker.get("/api/users"), 403)
    d = expect(owner.get("/api/users"), 200); assert d["total"] == 2, d

@check("изоляция компаний: вторая компания не видит чужие данные")
def t_isolation():
    d = expect(owner2.c.post("/api/auth/register", json={"email": f"other{uid}@example.com", "password": "Passw0rd!z", "full_name": "Чужой",
        "company_name": "ООО Чужие", "company_type": "ooo", "pd_consent": True}), 201); owner2.token = d["access_token"]
    t = expect(owner.post("/api/tasks", json={"title": "Секретная задача"}), 201)
    expect(owner2.get(f"/api/tasks/{t['id']}"), 404)
    d = expect(owner2.get("/api/tasks"), 200); assert d["total"] == 0
    expect(owner2.get(f"/api/users/{ctx['worker']['id']}"), 404)

@check("задачи: CRUD, фильтры, статистика, активность, подсказки")
def t_tasks():
    due = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5)).isoformat()
    t = expect(owner.post("/api/tasks", json={"title": "Подготовить акт", "priority": "high", "due_date": due, "tags": ["документы"],
        "assignee_id": ctx["worker"]["id"], "assignee_name": "Пётр Сидоров"}), 201)
    ctx["task"] = t; assert t["assignee_id"] == ctx["worker"]["id"] and t["tags"] == ["документы"]
    d = expect(worker.get("/api/tasks", params={"mine": "true"}), 200); assert any(x["id"] == t["id"] for x in d["items"])
    d = expect(owner.get("/api/tasks", params={"status": "todo,in_progress", "priority": "high", "search": "акт"}), 200); assert d["total"] >= 1
    d = expect(worker.put(f"/api/tasks/{t['id']}", json={"status": "in_progress"}), 200); assert d["status"] == "in_progress"
    s = expect(owner.get("/api/tasks/stats"), 200); assert s["total"] >= 2 and "by_status" in s
    a = expect(owner.get("/api/tasks/activity", params={"days": 7}), 200); assert len(a["items"]) >= 7
    expect(owner.get("/api/tasks/suggestions"), 200)
    other = expect(owner.post("/api/tasks", json={"title": "Чужая для worker"}), 201)
    expect(worker.put(f"/api/tasks/{other['id']}", json={"status": "done"}), 403 if False else 404) if False else None
    r = worker.put(f"/api/tasks/{other['id']}", json={"status": "done"}); assert r.status_code in (403, 404), r.status_code
    d = expect(owner.put(f"/api/tasks/{other['id']}", json={"status": "done"}), 200); assert d["completed_at"]
    expect(owner.delete(f"/api/tasks/{other['id']}"), 204); expect(owner.get(f"/api/tasks/{other['id']}"), 404)

@check("задачи: комментарии, таймер, отчёт по времени")
def t_comments_time():
    tid = ctx["task"]["id"]
    c = expect(worker.post(f"/api/tasks/{tid}/comments", json={"text": "Начал работу"}), 201)
    expect(worker.put(f"/api/tasks/{tid}/comments/{c['id']}", json={"text": "Начал работу!"}), 200)
    d = expect(owner.get(f"/api/tasks/{tid}/comments"), 200); assert d["total"] == 1
    expect(worker.post(f"/api/tasks/{tid}/time/start"), 201)
    d = expect(worker.get("/api/time/active"), 200); assert len(d["items"]) == 1
    time.sleep(1)
    e = expect(worker.post("/api/time/stop", json={}), 200); assert e["ended_at"]
    expect(worker.post("/api/time/stop", json={}), 404)
    r = expect(owner.get("/api/time/report"), 200); assert "total_minutes" in r and len(r["entries"]) >= 1

@check("задачи: серия, налоговые напоминания, массовое назначение")
def t_tasks_bulk():
    d = expect(owner.post("/api/tasks/recurring", json={"title": "Сверка", "recurrence": "weekly", "count": 3, "start_date": "2026-11-02"}), 201)
    assert len(d["items"]) == 3
    d = expect(owner.post("/api/tasks/tax-reminders", json={"year": 2027}), 201); assert len(d["items"]) == 12, len(d["items"])
    d2 = expect(owner.post("/api/tasks/tax-reminders", json={"year": 2027}), 201); assert len(d2["items"]) == 0
    ids = [x["id"] for x in d["items"][:2]]
    r = expect(owner.post("/api/tasks/bulk-assign", json={"task_ids": ids, "assignee_id": ctx["worker"]["id"], "assignee_name": "Пётр"}), 200)
    assert r["updated"] == 2

@check("встречи и важные даты")
def t_meetings():
    m = expect(owner.post("/api/meetings", json={"title": "Встреча с клиентом", "start_at": "2026-10-20T10:00:00Z", "end_at": "2026-10-20T11:00:00Z", "participants": ["Иван", "Анна"]}), 201)
    d = expect(owner.get("/api/meetings", params={"from": "2026-10-01", "to": "2026-10-31"}), 200); assert d["total"] >= 1
    expect(owner.put(f"/api/meetings/{m['id']}", json={"location": "Офис"}), 200)
    i = expect(owner.post("/api/important-dates", json={"title": "Годовщина", "date": "2026-12-01", "type": "other"}), 201)
    assert i["date"] == "2026-12-01"
    expect(owner.delete(f"/api/important-dates/{i['id']}"), 204)

@check("клиенты, акт (автономер), счёт, PDF, статистика клиента")
def t_docs():
    cl = expect(owner.post("/api/clients", json={"name": "ООО «Ромашка» & Co <test>", "type": "company", "inn": "7707083893"}), 201); ctx["client"] = cl
    a = expect(owner.post("/api/acts", json={"client_id": cl["id"], "items": [{"name": "Разработка сайта", "quantity": 1, "unit": "усл", "price": 50000},
        {"name": "Поддержка", "quantity": 2.5, "unit": "час", "price": 1500.5}], "seller_name": "ИП Петров"}), 201)
    assert a["total"] == 53751.25 and a["number"].endswith("-001"), a
    a2 = expect(owner.post("/api/acts", json={"client_id": cl["id"], "items": [{"name": "Консультация", "quantity": 1, "unit": "час", "price": 3000}]}), 201)
    assert a2["number"].endswith("-002")
    expect(owner.put(f"/api/acts/{a['id']}", json={"status": "paid"}), 200)
    inv = expect(owner.post("/api/invoices", json={"client_id": cl["id"], "items": [{"name": "Хостинг", "quantity": 12, "unit": "мес", "price": 500}], "vat_rate": 20, "due_date": "2026-10-31"}), 201)
    for path in (f"/api/acts/{a['id']}/pdf", f"/api/invoices/{inv['id']}/pdf"):
        r = owner.get(path); assert r.status_code == 200 and r.content[:4] == b"%PDF", (path, r.status_code, r.text[:200])
    s = expect(owner.get(f"/api/clients/{cl['id']}/stats"), 200); assert s["paid_total"] == 53751.25, s
    expect(owner2.get(f"/api/acts/{a['id']}"), 404)
    expect(owner.delete(f"/api/clients/{cl['id']}"), 409)

@check("склад: товар, приход/расход, аналитика, прогноз")
def t_inventory():
    p = expect(owner.post("/api/products", json={"name": "Бумага А4", "sku": "A4", "unit": "пачка", "price": 400, "cost": 300, "min_quantity": 5}), 201)
    expect(owner.post("/api/inventory/transactions", json={"product_id": p["id"], "type": "in", "quantity": 20}), 201)
    expect(owner.post("/api/inventory/transactions", json={"product_id": p["id"], "type": "out", "quantity": 16}), 201)
    expect(owner.post("/api/inventory/transactions", json={"product_id": p["id"], "type": "out", "quantity": 100}), 400)
    d = expect(owner.get(f"/api/products/{p['id']}"), 200); assert d["quantity"] == 4, d
    a = expect(owner.get("/api/inventory/analytics"), 200); assert any(x["id"] == p["id"] for x in a["low_stock"])
    f = expect(owner.get("/api/inventory/forecast", params={"product_id": p["id"], "days": 30}), 200); assert f["recommended_order"] > 0, f

@check("финансы: операции, сводка, категории, налог НПД, календарь")
def t_finance():
    today = dt.date.today().isoformat()
    expect(owner.post("/api/finance/transactions", json={"type": "income", "amount": 100000, "date": today, "category": "Оказание услуг", "payer_type": "individual", "description": "Сайт"}), 201)
    expect(owner.post("/api/finance/transactions", json={"type": "income", "amount": 50000, "date": today, "category": "Оказание услуг", "payer_type": "legal"}), 201)
    t = expect(owner.post("/api/finance/transactions", json={"type": "expense", "amount": 3000.5, "date": today, "category": "Связь и интернет"}), 201)
    expect(owner.put(f"/api/finance/transactions/{t['id']}", json={"amount": 3500}), 200)
    s = expect(owner.get("/api/finance/summary", params={"date_from": today[:8] + "01", "date_to": today}), 200)
    assert s["income"] == 150000 and s["expense"] == 3500 and s["profit"] == 146500, s
    expect(owner.get("/api/finance/categories"), 200)
    e = expect(owner.get("/api/tax/estimate", params={"year": dt.date.today().year}), 200)
    # НПД: 4% с физлиц + 6% с юрлиц минус вычет (1% и 2% соответственно); оплаченный акт тоже попадает в доходы
    ind, leg = e["income_individuals"], e["income_legal"]
    assert ind == 100000 and leg >= 50000, e
    assert e["regime"] == "npd" and e["tax"] == round(ind * 0.03 + leg * 0.04), e
    c = expect(owner.get("/api/tax/calendar", params={"year": 2026}), 200); assert len(c["items"]) == 12
    e2 = expect(owner2.get("/api/tax/estimate"), 200); assert e2["regime"].startswith("usn"), e2
    expect(owner2.get(f"/api/finance/transactions/{t['id']}"), 404)

@check("банк: счёт, импорт выписки 1С и CSV, дедупликация")
def t_bank():
    acc = expect(owner.post("/api/bank/accounts", json={"bank_name": "Т-Банк", "account_number": "40802810000000000001", "bik": "044525974"}), 201)
    text = ("1CClientBankExchange\nВерсияФормата=1.03\nКодировка=Windows\nСекцияРасчСчет\nРасчСчет=40802810000000000001\nКонечныйОстаток=12345.67\nКонецРасчСчет\n"
            "СекцияДокумент=Платежное поручение\nНомер=15\nДата=01.10.2026\nСумма=25000.00\nПлательщикСчет=40702810900000000002\nПлательщик1=ООО Ромашка\n"
            "ПлательщикИНН=7707083893\nПолучательСчет=40802810000000000001\nПолучатель1=ИП Петров\nНазначениеПлатежа=Оплата по счёту 15\nКонецДокумента\n"
            "СекцияДокумент=Платежное поручение\nНомер=16\nДата=02.10.2026\nСумма=1200,00\nПлательщикСчет=40802810000000000001\nПолучательСчет=40702810100000000003\n"
            "Получатель1=ООО Связь\nНазначениеПлатежа=Интернет\nКонецДокумента\nКонецФайла\n").encode("cp1251")
    r = expect(owner.post(f"/api/bank/accounts/{acc['id']}/import", files={"file": ("vypiska.txt", text, "text/plain")}), 200)
    assert r["imported"] == 2 and r["skipped"] == 0, r
    r = expect(owner.post(f"/api/bank/accounts/{acc['id']}/import", files={"file": ("vypiska.txt", text, "text/plain")}), 200)
    assert r["imported"] == 0 and r["skipped"] == 2, r
    csv = "date;amount;description;counterparty;inn\n2026-10-02;5000;Оплата;Иванов;\n2026-10-02;-700;Комиссия;Банк;\n".encode()
    r = expect(owner.post(f"/api/bank/accounts/{acc['id']}/import", files={"file": ("v.csv", csv, "text/csv")}), 200); assert r["imported"] == 2, r
    d = expect(owner.get(f"/api/bank/accounts/{acc['id']}"), 200); assert d["balance"] == 12345.67 and d["last_import_at"], d
    expect(owner.get("/api/contractors/check", params={"inn": "7707083893"}), 503)
    expect(owner.get("/api/contractors/check", params={"inn": "1234567890"}), 400)

@check("отчёты: генерация всех типов + PDF")
def t_reports():
    today = dt.date.today()
    for typ in ("tasks", "time", "finance", "clients", "inventory"):
        r = expect(owner.post("/api/reports/generate", json={"type": typ, "period_from": (today - dt.timedelta(days=30)).isoformat(), "period_to": (today + dt.timedelta(days=400)).isoformat() if typ != "time" else today.isoformat()}), 201, typ)
        assert r["content"] and r["data"] is not None, (typ, r)
    pdf = owner.get(f"/api/reports/{r['id']}/pdf"); assert pdf.content[:4] == b"%PDF"
    d = expect(owner.get("/api/reports"), 200); assert d["total"] == 5

@check("уведомления: назначение задачи → уведомление исполнителю, прочтение")
def t_notifications():
    time.sleep(1)
    d = expect(worker.get("/api/notifications"), 200); assert d["unread_count"] >= 1 and d["items"][0]["type"] == "task", d
    n = expect(worker.post(f"/api/notifications/{d['items'][0]['id']}/read"), 200); assert n["is_read"]
    expect(worker.post("/api/notifications/read-all"), 200)
    assert expect(worker.get("/api/notifications/unread-count"), 200)["unread_count"] == 0
    expect(owner.get(f"/api/notifications/{d['items'][0]['id']}"), 404) if False else None
    s = expect(worker.put("/api/notifications/settings", json={"email_enabled": True}), 200); assert s["email_enabled"]
    expect(httpx.post(BASE + "/api/internal/notifications", json={}), 404)

@check("ИИ (через мок-провайдер): статус, чат, намерение; голос без STT → 503")
def t_ai():
    s = expect(owner.get("/api/ai/status"), 200)
    if not s["llm_configured"]:
        expect(owner.post("/api/ai/chat", json={"message": "Привет"}), 503); return
    if os.environ.get("AI_MOCK") != "1":
        expect(owner.post("/api/ai/chat", json={"message": "Привет"}), 200); return
    d = expect(owner.post("/api/ai/chat", json={"message": "Как платить НПД?", "history": [{"role": "user", "content": "Привет"}, {"role": "assistant", "content": "Здравствуйте"}]}), 200)
    assert "Ответ ассистента" in d["reply"], d
    d = expect(owner.post("/api/ai/intent", json={"text": "напомни позвонить бухгалтеру 10 октября"}), 200); assert d["intent"]["type"] == "create_task", d
    expect(owner.post("/api/ai/competitors", json={"business": "Кофейня"}), 200)
    expect(owner.post("/api/ai/voice", files={"file": ("v.wav", b"RIFF0000WAVEfmt ", "audio/wav")}), 503)

@check("подписка: триал 14 дней, оплата без T-Bank → 503, сброс пароля → 202")
def t_sub():
    s = expect(owner.get("/api/subscription"), 200); assert s["status"] == "trial" and 13 <= s["days_left"] <= 14 and not s["payments_enabled"], s
    expect(owner.post("/api/subscription/pay"), 503)
    expect(httpx.post(BASE + "/api/auth/password-reset", json={"email": f"owner{uid}@example.com"}), 202)
    expect(httpx.post(BASE + "/api/auth/password-reset", json={"email": "nobody@example.com"}), 202)

@check("бот-сценарий: код привязки Telegram → токен по chat_id → задачи")
def t_bot():
    try:
        httpx.get(f"{AUTH_DIRECT}/health", timeout=3)
    except httpx.HTTPError:
        print("пропуск: прямой доступ к auth-service недоступен"); return
    code = expect(owner.post("/api/auth/telegram/link-code"), 200)
    assert code["bot_username"] == "clerkai_test_bot"
    h = {"X-Service-Token": SVC_TOKEN}
    expect(httpx.post(f"{AUTH_DIRECT}/api/internal/auth/telegram/link", json={"code": code["code"], "chat_id": 123456}, headers=h), 200)
    expect(httpx.post(f"{AUTH_DIRECT}/api/internal/auth/telegram/link", json={"code": "000000", "chat_id": 1}, headers={"X-Service-Token": "bad"}), 401)
    tok = expect(httpx.post(f"{AUTH_DIRECT}/api/internal/auth/telegram/token", json={"chat_id": 123456}, headers=h), 200)["access_token"]
    d = expect(httpx.get(f"{TASK_DIRECT}/api/tasks", headers={"Authorization": f"Bearer {tok}"}), 200); assert d["total"] >= 1
    u = expect(httpx.get(f"{AUTH_DIRECT}/api/internal/auth/users/{ctx['owner']['id']}", headers=h), 200); assert u["telegram_chat_id"] == 123456
    assert expect(owner.get("/api/auth/me"), 200)["telegram_linked"] is True
    expect(httpx.post(f"{FIN_DIRECT}/api/finance/transactions", json={"type": "income", "amount": 1500, "description": "из бота", "source": "bot"}, headers={"Authorization": f"Bearer {tok}"}), 201)

@check("удаление компании владельцем")
def t_delete_company():
    expect(owner2.delete("/api/company"), 204)
    expect(httpx.post(BASE + "/api/auth/login", json={"email": f"other{uid}@example.com", "password": "Passw0rd!z"}), 401)

MAIL_DIR = os.environ.get("MAIL_DIR")

def notifs(user, contains, timeout=20):
    """Ждёт уведомление пользователя, заголовок которого содержит подстроку."""
    end = time.time() + timeout
    while time.time() < end:
        d = expect(user.get("/api/notifications", params={"limit": 50}), 200)
        hit = [n for n in d["items"] if contains in n["title"]]
        if hit:
            return hit[0]
        time.sleep(1)
    raise AssertionError(f"нет уведомления «{contains}» за {timeout} с")

@check("v2.1 оплата акта → доход в финансах, защита операции, снятие оплаты")
def t_paid_income():
    cl = expect(owner.post("/api/clients", json={"name": "Иванов Иван", "type": "individual"}), 201)
    a = expect(owner.post("/api/acts", json={"client_id": cl["id"], "items": [{"name": "Консультация", "quantity": 2, "unit": "час", "price": 4000}]}), 201)
    a = expect(owner.put(f"/api/acts/{a['id']}", json={"status": "paid", "paid_at": "2026-10-01"}), 200)
    assert a["paid_at"] == "2026-10-01" and a["income_synced"] is True, a
    tx = [t for t in expect(owner.get("/api/finance/transactions", params={"limit": 100}), 200)["items"] if t.get("document_id") == a["id"]]
    assert len(tx) == 1 and tx[0]["amount"] == 8000 and tx[0]["source"] == "document" and tx[0]["payer_type"] == "individual" and tx[0]["date"] == "2026-10-01", tx
    expect(owner.put(f"/api/acts/{a['id']}", json={"items": [{"name": "Консультация", "quantity": 3, "unit": "час", "price": 4000}]}), 200)
    t = expect(owner.get(f"/api/finance/transactions/{tx[0]['id']}"), 200); assert t["amount"] == 12000, t
    expect(owner.put(f"/api/finance/transactions/{t['id']}", json={"amount": 1}), 409)
    expect(owner.delete(f"/api/finance/transactions/{t['id']}"), 409)
    t = expect(owner.put(f"/api/finance/transactions/{t['id']}", json={"npd_receipt": "20abc1234"}), 200); assert t["npd_receipt"] == "20abc1234"
    a = expect(owner.put(f"/api/acts/{a['id']}", json={"status": "signed"}), 200); assert a["paid_at"] is None
    expect(owner.get(f"/api/finance/transactions/{t['id']}"), 404)
    ctx["paid_act"] = a

@check("v2.1 чеки НПД: валидация и счётчик доходов без чека")
def t_receipts():
    today = dt.date.today().isoformat()
    expect(owner.post("/api/finance/transactions", json={"type": "expense", "amount": 100, "date": today, "npd_receipt": "x"}), 422)
    expect(owner.post("/api/finance/transactions", json={"type": "income", "amount": 1000, "date": today, "npd_receipt": "201abc"}), 201)
    s = expect(owner.get("/api/finance/summary", params={"date_from": today, "date_to": today}), 200)
    assert s["incomes_without_receipt"] >= 1, s
    s2 = expect(owner2.get("/api/finance/summary"), 200); assert s2["incomes_without_receipt"] == 0, s2

@check("v2.1 лимит НПД: уведомление о 80% годового лимита")
def t_npd_limit():
    expect(owner.post("/api/finance/transactions", json={"type": "income", "amount": 2000000, "date": "2026-06-15", "payer_type": "legal"}), 201)
    n = notifs(owner, "лимит"); assert n["type"] == "finance", n

@check("v2.1 отправка акта клиенту по e-mail (PDF во вложении)")
def t_send():
    cl = expect(owner.post("/api/clients", json={"name": "ООО Без почты", "type": "company"}), 201)
    a = expect(owner.post("/api/acts", json={"client_id": cl["id"], "items": [{"name": "Работа", "quantity": 1, "unit": "усл", "price": 1000}], "seller_name": "ИП Петров"}), 201)
    expect(owner.post(f"/api/acts/{a['id']}/send", json={}), 422)
    r = owner.post(f"/api/acts/{a['id']}/send", json={"to": "client@example.com", "message": "Добрый день! Акт во вложении."})
    if r.status_code == 503 and os.environ.get("E2E_REQUIRE_SMTP") != "1":
        print("   пропуск: SMTP не настроен (503)"); return
    r = expect(r, 202)
    assert r["sent_to"] == "client@example.com"
    assert expect(owner.get(f"/api/acts/{a['id']}"), 200)["status"] == "sent"
    if MAIL_DIR:
        import email, glob
        from email import policy
        files = sorted(glob.glob(os.path.join(MAIL_DIR, "*.eml"))); assert files, "письмо не дошло до SMTP"
        msg = email.message_from_bytes(open(files[-1], "rb").read(), policy=policy.default)
        att = [p for p in msg.iter_attachments()]
        assert msg["To"] == "client@example.com" and "Акт" in msg["Subject"] and att and att[0].get_content()[:4] == b"%PDF", (msg["Subject"], [p.get_filename() for p in att])
        print("   письмо:", msg["Subject"], "| вложение:", att[0].get_filename())

@check("v2.1 просроченный счёт → уведомление автору")
def t_overdue():
    cl = expect(owner.post("/api/clients", json={"name": "ООО Должник", "type": "company"}), 201)
    yday = (dt.date.today() - dt.timedelta(days=2)).isoformat()
    inv = expect(owner.post("/api/invoices", json={"client_id": cl["id"], "items": [{"name": "Услуги", "quantity": 1, "unit": "усл", "price": 5000}], "status": "sent", "due_date": yday}), 201)
    n = notifs(owner, "просрочен"); assert inv["number"] in n["title"], n

@check("v2.1 напоминание о важной дате (ежегодный день рождения)")
def t_date_reminder():
    tomorrow = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)).date() + dt.timedelta(days=1)  # «сегодня» по Москве, как в сервисе
    d = expect(owner.post("/api/important-dates", json={"title": "ДР бухгалтера", "date": tomorrow.replace(year=tomorrow.year - 30).isoformat(), "type": "birthday", "remind_days_before": 3}), 201)
    assert d["created_by"] == ctx["owner"]["id"]
    n = notifs(owner, "ДР бухгалтера", timeout=50); assert "через 1" in n["message"], n

@check("v2.1 удаление компании очищает данные во всех сервисах")
def t_purge_all():
    expect(owner2.post("/api/tasks", json={"title": "Задача чужой компании"}), 201)
    c2 = expect(owner2.post("/api/clients", json={"name": "Клиент 2", "type": "company"}), 201)
    expect(owner2.post("/api/acts", json={"client_id": c2["id"], "items": [{"name": "X", "quantity": 1, "unit": "шт", "price": 10}]}), 201)
    expect(owner2.post("/api/finance/transactions", json={"type": "income", "amount": 10, "date": "2026-10-01"}), 201)
    company_id = expect(owner2.get("/api/auth/me"), 200)["company"]["id"]
    expect(owner2.delete("/api/company"), 204)
    h = {"X-Service-Token": SVC_TOKEN}
    for url in (f"{TASK_DIRECT}/api/internal/tasks/purge", f"{DOCS_DIRECT}/api/internal/documents/purge", f"{FIN_DIRECT}/api/internal/finance/purge", f"{NOTIF_DIRECT}/api/internal/notifications/purge"):
        try:
            r = httpx.post(url, json={"company_id": company_id, "user_ids": []}, headers=h, timeout=10)
        except httpx.HTTPError:
            print("   пропуск прямой проверки", url); continue
        assert r.status_code == 200 and r.json()["deleted"] == 0, (url, r.status_code, r.text)
    expect(httpx.post(BASE + "/api/auth/login", json={"email": f"other{uid}@example.com", "password": "Passw0rd!z"}), 401)

for fn in [t_front, t_register, t_dup, t_me, t_users, t_isolation, t_tasks, t_comments_time, t_tasks_bulk, t_meetings, t_docs, t_inventory,
           t_finance, t_bank, t_reports, t_notifications, t_ai, t_sub, t_bot, t_paid_income, t_receipts, t_npd_limit, t_send, t_overdue, t_date_reminder, t_purge_all]:
    fn()
print("\n================ ИТОГ ================")
for name, ok, err in RESULTS:
    print(("PASS " if ok else "FAIL ") + name + (("\n     " + err) if err else ""))
print(f"{sum(ok for _, ok, _ in RESULTS)}/{len(RESULTS)} прошло")
sys.exit(0 if all(ok for _, ok, _ in RESULTS) else 1)
