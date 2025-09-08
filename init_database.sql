-- ========================================
-- ИНИЦИАЛИЗАЦИЯ БД MSB PLATFORM
-- ========================================
-- Единая миграция для развертывания на пустом сервере
-- Создает полную структуру БД с схемами и таблицами

-- Создание основной базы данных
CREATE DATABASE msb_platform;

-- Подключение к основной базе данных
\c msb_platform;

-- ========================================
-- СОЗДАНИЕ СХЕМ
-- ========================================

CREATE SCHEMA IF NOT EXISTS auth;
CREATE SCHEMA IF NOT EXISTS ai;
CREATE SCHEMA IF NOT EXISTS tasks;
CREATE SCHEMA IF NOT EXISTS documents;
CREATE SCHEMA IF NOT EXISTS financial;
CREATE SCHEMA IF NOT EXISTS notifications;
CREATE SCHEMA IF NOT EXISTS voice;
CREATE SCHEMA IF NOT EXISTS bot;

-- ========================================
-- СОЗДАНИЕ ПОЛЬЗОВАТЕЛЕЙ СЕРВИСОВ
-- ========================================

-- Удаляем пользователей если они существуют
DROP USER IF EXISTS auth_service;
DROP USER IF EXISTS ai_service;
DROP USER IF EXISTS task_service;
DROP USER IF EXISTS document_service;
DROP USER IF EXISTS financial_service;
DROP USER IF EXISTS notification_service;
DROP USER IF EXISTS voice_service;
DROP USER IF EXISTS bot_service;
DROP USER IF EXISTS monitoring_user;

-- Создаем пользователей для каждого сервиса
CREATE USER auth_service WITH PASSWORD 'auth_password';
CREATE USER ai_service WITH PASSWORD 'ai_password';
CREATE USER task_service WITH PASSWORD 'task_password';
CREATE USER document_service WITH PASSWORD 'document_password';
CREATE USER financial_service WITH PASSWORD 'financial_password';
CREATE USER notification_service WITH PASSWORD 'notification_password';
CREATE USER voice_service WITH PASSWORD 'voice_password';
CREATE USER bot_service WITH PASSWORD 'bot_password';
CREATE USER monitoring_user WITH PASSWORD 'monitoring_password';

-- ========================================
-- СХЕМА AUTH (Аутентификация и пользователи)
-- ========================================

-- Таблица компаний
CREATE TABLE IF NOT EXISTS auth.companies (
    company_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    company_type VARCHAR(50) NOT NULL,
    inn VARCHAR(12) UNIQUE,
    ogrn VARCHAR(13) UNIQUE,
    ogrnip VARCHAR(15) UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица пользователей
CREATE TABLE IF NOT EXISTS auth.users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    company_id UUID REFERENCES auth.companies(company_id) ON DELETE CASCADE,
    role VARCHAR(50) DEFAULT 'user',
    is_active BOOLEAN DEFAULT true,
    email_verified BOOLEAN DEFAULT false,
    phone_verified BOOLEAN DEFAULT false,
    two_factor_enabled BOOLEAN DEFAULT false,
    two_factor_secret VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица клиентов
CREATE TABLE IF NOT EXISTS auth.clients (
    client_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID REFERENCES auth.companies(company_id) ON DELETE CASCADE,
    user_id UUID REFERENCES auth.users(user_id),
    name VARCHAR(255) NOT NULL,
    phone VARCHAR(20),
    email VARCHAR(255),
    amount INTEGER,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица подписок
CREATE TABLE IF NOT EXISTS auth.subscriptions (
    subscription_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID REFERENCES auth.companies(company_id) ON DELETE CASCADE,
    status VARCHAR(20) DEFAULT 'trial',
    start_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    end_date TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица карт
CREATE TABLE IF NOT EXISTS auth.cards (
    card_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID REFERENCES auth.companies(company_id) ON DELETE CASCADE,
    user_id UUID REFERENCES auth.users(user_id),
    card_number VARCHAR(20),
    expiry_date VARCHAR(7),
    cvv VARCHAR(4),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица сессий
CREATE TABLE IF NOT EXISTS auth.sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(user_id),
    token_hash VARCHAR(255) NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ========================================
-- СХЕМА AI (Искусственный интеллект)
-- ========================================

-- Таблица транзакций AI
CREATE TABLE IF NOT EXISTS ai.transactions (
    id SERIAL PRIMARY KEY,
    action_type VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица клиентов AI
CREATE TABLE IF NOT EXISTS ai.clients (
    client_id SERIAL PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    name VARCHAR(255) NOT NULL,
    amount INTEGER,
    phone VARCHAR(20)
);

-- Таблица моделей AI
CREATE TABLE IF NOT EXISTS ai.models (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    provider VARCHAR(100) NOT NULL,
    model_type VARCHAR(100) NOT NULL,
    config JSONB,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица запросов AI
CREATE TABLE IF NOT EXISTS ai.requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(user_id),
    model_id UUID REFERENCES ai.models(id),
    input_data JSONB,
    output_data JSONB,
    processing_time FLOAT,
    tokens_used INTEGER,
    cost DECIMAL(10,4),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица голосовых запросов
CREATE TABLE IF NOT EXISTS ai.voice_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(user_id),
    audio_file_path VARCHAR(500),
    transcription TEXT,
    language VARCHAR(10),
    confidence DECIMAL(3,2),
    processing_time_ms INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ========================================
-- СХЕМА TASKS (Задачи и проекты)
-- ========================================

-- Таблица задач
CREATE TABLE IF NOT EXISTS tasks.tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title VARCHAR(255) NOT NULL,
    description TEXT,
    status VARCHAR(50) DEFAULT 'pending',
    due_date TIMESTAMP,
    created_by VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    priority INTEGER DEFAULT 1,
    cost DECIMAL(10,2),
    stage VARCHAR(50) DEFAULT 'lead',
    channel VARCHAR(100),
    company_id UUID REFERENCES auth.companies(company_id)
);

-- Таблица исполнителей задач
CREATE TABLE IF NOT EXISTS tasks.assignees (
    user_id VARCHAR(255) PRIMARY KEY,
    task_id UUID REFERENCES tasks.tasks(id) ON DELETE CASCADE,
    assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица комментариев к задачам
CREATE TABLE IF NOT EXISTS tasks.comments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID REFERENCES tasks.tasks(id) ON DELETE CASCADE,
    user_id VARCHAR(255) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица финансовых событий
CREATE TABLE IF NOT EXISTS tasks.financial_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    title VARCHAR(255) NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    due_date TIMESTAMP NOT NULL,
    status VARCHAR(50) DEFAULT 'pending',
    category VARCHAR(100) DEFAULT 'other',
    company_id UUID REFERENCES auth.companies(company_id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица временных записей
CREATE TABLE IF NOT EXISTS tasks.time_entries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    task_id UUID REFERENCES tasks.tasks(id),
    start_time TIMESTAMP,
    end_time TIMESTAMP,
    duration INTEGER -- В минутах
);

-- ========================================
-- СХЕМА DOCUMENTS (Документы)
-- ========================================

-- Таблица документов
CREATE TABLE IF NOT EXISTS documents.documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    type VARCHAR(100) NOT NULL,
    file_url VARCHAR(500) NOT NULL,
    company_id UUID REFERENCES auth.companies(company_id),
    title VARCHAR(255),
    status VARCHAR(50),
    responsible VARCHAR(255),
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица версий документов
CREATE TABLE IF NOT EXISTS documents.document_versions (
    version_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID REFERENCES documents.documents(id) ON DELETE CASCADE,
    file_url VARCHAR(500) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица финансовых транзакций документов
CREATE TABLE IF NOT EXISTS documents.financial_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID REFERENCES documents.documents(id),
    user_id UUID REFERENCES auth.users(user_id),
    type VARCHAR(50) NOT NULL, -- "income" или "expense"
    amount DECIMAL(10,2) NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица подписок документов
CREATE TABLE IF NOT EXISTS documents.subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID REFERENCES auth.companies(company_id),
    plan_name VARCHAR(100) NOT NULL,
    status VARCHAR(50) DEFAULT 'active',
    start_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    end_date TIMESTAMP
);

-- ========================================
-- СХЕМА FINANCIAL (Финансы)
-- ========================================

-- Таблица счетов
CREATE TABLE IF NOT EXISTS financial.accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(user_id),
    account_name VARCHAR(255) NOT NULL,
    account_type VARCHAR(100),
    balance DECIMAL(15,2) DEFAULT 0,
    currency VARCHAR(3) DEFAULT 'RUB',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица транзакций
CREATE TABLE IF NOT EXISTS financial.transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID REFERENCES financial.accounts(id),
    amount DECIMAL(15,2) NOT NULL,
    transaction_type VARCHAR(50) NOT NULL,
    description TEXT,
    category VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ========================================
-- СХЕМА NOTIFICATIONS (Уведомления)
-- ========================================

-- Таблица уведомлений
CREATE TABLE IF NOT EXISTS notifications.notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(user_id),
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    type VARCHAR(50) DEFAULT 'info',
    is_read BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица настроек уведомлений
CREATE TABLE IF NOT EXISTS notifications.preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(user_id),
    notification_type VARCHAR(50),
    email_enabled BOOLEAN DEFAULT true,
    push_enabled BOOLEAN DEFAULT true,
    sms_enabled BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ========================================
-- СХЕМА VOICE (Голосовой помощник)
-- ========================================

-- Таблица сессий голосового помощника
CREATE TABLE IF NOT EXISTS voice.sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(user_id),
    session_token VARCHAR(255) UNIQUE NOT NULL,
    language VARCHAR(10) DEFAULT 'ru',
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица голосовых команд
CREATE TABLE IF NOT EXISTS voice.commands (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID REFERENCES voice.sessions(id),
    user_id UUID REFERENCES auth.users(user_id),
    recognized_text TEXT,
    command_type VARCHAR(100),
    ai_response TEXT,
    processing_time FLOAT,
    confidence_score FLOAT,
    language VARCHAR(10) DEFAULT 'ru',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица настроек голоса
CREATE TABLE IF NOT EXISTS voice.settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(user_id) UNIQUE,
    preferred_language VARCHAR(10) DEFAULT 'ru',
    voice_speed DECIMAL(3,2) DEFAULT 1.0,
    voice_pitch DECIMAL(3,2) DEFAULT 1.0,
    voice_volume DECIMAL(3,2) DEFAULT 1.0,
    auto_translate BOOLEAN DEFAULT false,
    noise_reduction BOOLEAN DEFAULT true,
    echo_cancellation BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица аналитики голоса
CREATE TABLE IF NOT EXISTS voice.analytics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(user_id),
    session_id UUID REFERENCES voice.sessions(id),
    command_type VARCHAR(100),
    language VARCHAR(10) NOT NULL,
    processing_time FLOAT DEFAULT 0.0,
    confidence_score FLOAT DEFAULT 0.0,
    success BOOLEAN DEFAULT true,
    error_message TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ========================================
-- СХЕМА BOT (Боты)
-- ========================================

-- Таблица ботов
CREATE TABLE IF NOT EXISTS bot.bots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    bot_type VARCHAR(100) NOT NULL,
    config JSONB,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица сообщений ботов
CREATE TABLE IF NOT EXISTS bot.messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bot_id UUID REFERENCES bot.bots(id),
    user_id UUID REFERENCES auth.users(user_id),
    message_text TEXT NOT NULL,
    response_text TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ========================================
-- ПРЕДОСТАВЛЕНИЕ ПРАВ ДОСТУПА
-- ========================================

-- Права для auth_service
GRANT USAGE ON SCHEMA auth TO auth_service;
GRANT CREATE ON SCHEMA auth TO auth_service;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA auth TO auth_service;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA auth TO auth_service;

-- Права для ai_service
GRANT USAGE ON SCHEMA ai TO ai_service;
GRANT CREATE ON SCHEMA ai TO ai_service;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA ai TO ai_service;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA ai TO ai_service;

-- Права для task_service
GRANT USAGE ON SCHEMA tasks TO task_service;
GRANT CREATE ON SCHEMA tasks TO task_service;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA tasks TO task_service;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA tasks TO task_service;

-- Права для document_service
GRANT USAGE ON SCHEMA documents TO document_service;
GRANT CREATE ON SCHEMA documents TO document_service;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA documents TO document_service;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA documents TO document_service;

-- Права для financial_service
GRANT USAGE ON SCHEMA financial TO financial_service;
GRANT CREATE ON SCHEMA financial TO financial_service;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA financial TO financial_service;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA financial TO financial_service;

-- Права для notification_service
GRANT USAGE ON SCHEMA notifications TO notification_service;
GRANT CREATE ON SCHEMA notifications TO notification_service;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA notifications TO notification_service;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA notifications TO notification_service;

-- Права для voice_service
GRANT USAGE ON SCHEMA voice TO voice_service;
GRANT CREATE ON SCHEMA voice TO voice_service;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA voice TO voice_service;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA voice TO voice_service;

-- Права для bot_service
GRANT USAGE ON SCHEMA bot TO bot_service;
GRANT CREATE ON SCHEMA bot TO bot_service;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA bot TO bot_service;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA bot TO bot_service;

-- Права для monitoring_user (только чтение)
GRANT CONNECT ON DATABASE msb_platform TO monitoring_user;
GRANT USAGE ON SCHEMA auth, ai, tasks, documents, financial, notifications, voice, bot TO monitoring_user;
GRANT SELECT ON ALL TABLES IN SCHEMA auth, ai, tasks, documents, financial, notifications, voice, bot TO monitoring_user;

-- ========================================
-- СОЗДАНИЕ ИНДЕКСОВ ДЛЯ ОПТИМИЗАЦИИ
-- ========================================

-- Индексы для auth схемы
CREATE INDEX IF NOT EXISTS idx_users_email ON auth.users(email);
CREATE INDEX IF NOT EXISTS idx_users_company ON auth.users(company_id);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON auth.sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_token ON auth.sessions(token_hash);
CREATE INDEX IF NOT EXISTS idx_clients_company ON auth.clients(company_id);

-- Индексы для ai схемы
CREATE INDEX IF NOT EXISTS idx_requests_user ON ai.requests(user_id);
CREATE INDEX IF NOT EXISTS idx_requests_model ON ai.requests(model_id);
CREATE INDEX IF NOT EXISTS idx_voice_requests_user ON ai.voice_requests(user_id);

-- Индексы для tasks схемы
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks.tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_created_by ON tasks.tasks(created_by);
CREATE INDEX IF NOT EXISTS idx_tasks_company ON tasks.tasks(company_id);
CREATE INDEX IF NOT EXISTS idx_comments_task ON tasks.comments(task_id);
CREATE INDEX IF NOT EXISTS idx_financial_events_user ON tasks.financial_events(user_id);

-- Индексы для documents схемы
CREATE INDEX IF NOT EXISTS idx_documents_company ON documents.documents(company_id);
CREATE INDEX IF NOT EXISTS idx_documents_type ON documents.documents(type);
CREATE INDEX IF NOT EXISTS idx_document_versions_doc ON documents.document_versions(document_id);

-- Индексы для financial схемы
CREATE INDEX IF NOT EXISTS idx_transactions_account ON financial.transactions(account_id);
CREATE INDEX IF NOT EXISTS idx_transactions_type ON financial.transactions(transaction_type);

-- Индексы для notifications схемы
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications.notifications(user_id);
CREATE INDEX IF NOT EXISTS idx_notifications_read ON notifications.notifications(is_read);

-- Индексы для voice схемы
CREATE INDEX IF NOT EXISTS idx_voice_commands_user ON voice.commands(user_id);
CREATE INDEX IF NOT EXISTS idx_voice_commands_session ON voice.commands(session_id);
CREATE INDEX IF NOT EXISTS idx_voice_analytics_user ON voice.analytics(user_id);

-- Индексы для bot схемы
CREATE INDEX IF NOT EXISTS idx_bot_messages_user ON bot.messages(user_id);
CREATE INDEX IF NOT EXISTS idx_bot_messages_bot ON bot.messages(bot_id);

-- ========================================
-- СОЗДАНИЕ ПРЕДСТАВЛЕНИЙ ДЛЯ АНАЛИТИКИ
-- ========================================

-- Представление активности пользователей
CREATE VIEW IF NOT EXISTS analytics.user_activity AS
SELECT 
    u.user_id,
    u.email,
    c.name as company_name,
    COUNT(DISTINCT t.id) as tasks_count,
    COUNT(DISTINCT d.id) as documents_count,
    COUNT(DISTINCT n.id) as notifications_count,
    COUNT(DISTINCT vc.id) as voice_commands_count
FROM auth.users u
LEFT JOIN auth.companies c ON u.company_id = c.company_id
LEFT JOIN tasks.tasks t ON u.user_id::text = t.created_by
LEFT JOIN documents.documents d ON u.company_id = d.company_id
LEFT JOIN notifications.notifications n ON u.user_id = n.user_id
LEFT JOIN voice.commands vc ON u.user_id = vc.user_id
GROUP BY u.user_id, u.email, c.name;

-- Представление статистики по компаниям
CREATE VIEW IF NOT EXISTS analytics.company_stats AS
SELECT 
    c.company_id,
    c.name as company_name,
    c.company_type,
    COUNT(DISTINCT u.user_id) as users_count,
    COUNT(DISTINCT t.id) as tasks_count,
    COUNT(DISTINCT d.id) as documents_count,
    COUNT(DISTINCT cl.client_id) as clients_count
FROM auth.companies c
LEFT JOIN auth.users u ON c.company_id = u.company_id
LEFT JOIN tasks.tasks t ON c.company_id = t.company_id
LEFT JOIN documents.documents d ON c.company_id = d.company_id
LEFT JOIN auth.clients cl ON c.company_id = cl.company_id
GROUP BY c.company_id, c.name, c.company_type;

-- ========================================
-- СОЗДАНИЕ ФУНКЦИЙ ДЛЯ ОЧИСТКИ ДАННЫХ
-- ========================================

-- Функция очистки старых данных
CREATE OR REPLACE FUNCTION cleanup_old_data()
RETURNS void AS $$
BEGIN
    -- Очистка старых сессий (старше 30 дней)
    DELETE FROM auth.sessions WHERE expires_at < NOW() - INTERVAL '30 days';
    
    -- Очистка старых уведомлений (старше 90 дней)
    DELETE FROM notifications.notifications WHERE created_at < NOW() - INTERVAL '90 days';
    
    -- Очистка старых голосовых команд (старше 1 года)
    DELETE FROM voice.commands WHERE created_at < NOW() - INTERVAL '1 year';
    
    -- Очистка старых AI запросов (старше 6 месяцев)
    DELETE FROM ai.requests WHERE created_at < NOW() - INTERVAL '6 months';
    
    RAISE NOTICE 'Old data cleanup completed';
END;
$$ LANGUAGE plpgsql;

-- ========================================
-- СОЗДАНИЕ ТРИГГЕРОВ ДЛЯ АВТОМАТИЧЕСКОГО ОБНОВЛЕНИЯ
-- ========================================

-- Функция для автоматического обновления updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Применение триггера к таблицам
CREATE TRIGGER update_users_updated_at 
    BEFORE UPDATE ON auth.users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_companies_updated_at 
    BEFORE UPDATE ON auth.companies
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_voice_settings_updated_at 
    BEFORE UPDATE ON voice.settings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ========================================
-- КОММЕНТАРИИ К СХЕМАМ И ТАБЛИЦАМ
-- ========================================

COMMENT ON SCHEMA auth IS 'Схема для аутентификации и авторизации';
COMMENT ON SCHEMA ai IS 'Схема для AI сервисов и моделей';
COMMENT ON SCHEMA tasks IS 'Схема для управления задачами';
COMMENT ON SCHEMA documents IS 'Схема для управления документами';
COMMENT ON SCHEMA financial IS 'Схема для финансовых операций';
COMMENT ON SCHEMA notifications IS 'Схема для уведомлений';
COMMENT ON SCHEMA voice IS 'Схема для голосового помощника';
COMMENT ON SCHEMA bot IS 'Схема для ботов';

-- ========================================
-- ЗАВЕРШЕНИЕ ИНИЦИАЛИЗАЦИИ
-- ========================================

-- Создание задачи для автоматической очистки (если используется pg_cron)
-- SELECT cron.schedule('cleanup-old-data', '0 2 * * *', 'SELECT cleanup_old_data();');

-- Завершение
SELECT 'MSB Platform database initialization completed successfully!' as status;
