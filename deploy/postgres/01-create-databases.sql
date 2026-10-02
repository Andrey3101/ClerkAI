-- Выполняется один раз при первой инициализации тома postgres_data.
-- Каждый сервис владеет своей базой; таблицы сервисы создают сами при старте.
CREATE DATABASE auth_db;
CREATE DATABASE tasks_db;
CREATE DATABASE documents_db;
CREATE DATABASE finance_db;
CREATE DATABASE notifications_db;
