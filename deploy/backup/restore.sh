#!/usr/bin/env bash
# ClerkAI — восстановление одной базы из копии backup.sh.
#
#   restore.sh <db> <file> [--yes]
#
# Запуск внутри контейнера backup (там есть pg_restore и доступ к /backups):
#   docker compose -f docker-compose.yml -f docker-compose.prod.yml stop auth-service
#   docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backup \
#       /scripts/restore.sh auth_db /backups/auth_db-20261003-030000.dump
#   docker compose -f docker-compose.yml -f docker-compose.prod.yml start auth-service
#
# Порядок: проверка файла → страховая копия текущей базы (<db>-pre-restore-<ts>.dump) →
# DROP DATABASE (с закрытием подключений) → CREATE DATABASE → pg_restore.
# Без --yes требуется ввести имя базы для подтверждения.
set -euo pipefail

export PGHOST="${PGHOST:-postgres}"
export PGPORT="${PGPORT:-5432}"
export PGUSER="${PGUSER:-clerkai}"
BACKUP_DIR="${BACKUP_DIR:-/backups}"

log() { printf '%s [restore] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"; }
die() { log "ОШИБКА: $*" >&2; exit 1; }

usage() {
    echo "Использование: $0 <db> <file> [--yes]" >&2
    echo "  db: auth_db | tasks_db | documents_db | finance_db | notifications_db" >&2
    exit 2
}

if [ $# -lt 2 ] || [ $# -gt 3 ]; then
    usage
fi
db="$1"
file="$2"
assume_yes=0
if [ $# -eq 3 ]; then
    [ "$3" = "--yes" ] || usage
    assume_yes=1
fi

case "$db" in
    auth_db) service="auth-service" ;;
    tasks_db) service="task-service" ;;
    documents_db) service="documents-service" ;;
    finance_db) service="financial-service" ;;
    notifications_db) service="notification-service" ;;
    *) usage ;;
esac

[ -n "${PGPASSWORD:-}" ] || die "PGPASSWORD не задан"
[ -f "$file" ] || die "файл не найден: $file"
pg_restore --list "$file" >/dev/null 2>&1 || die "файл не похож на дамп pg_dump -Fc: $file"
pg_isready -q -d postgres || die "PostgreSQL недоступен на $PGHOST:$PGPORT"

echo "ВНИМАНИЕ: база $db будет УДАЛЕНА и создана заново из файла $file."
echo "Перед восстановлением остановите сервис: docker compose ... stop $service"
if [ "$assume_yes" -ne 1 ]; then
    [ -t 0 ] || die "нет терминала для подтверждения — запустите с -it или добавьте --yes"
    printf 'Для подтверждения введите имя базы (%s): ' "$db"
    read -r answer
    [ "$answer" = "$db" ] || die "отменено"
fi

umask 077
safety=""
# Имя базы проверено по белому списку выше — подстановка в SQL безопасна.
if [ "$(psql -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$db'")" = "1" ]; then
    safety="$BACKUP_DIR/$db-pre-restore-$(date '+%Y%m%d-%H%M%S').dump"
    log "страховая копия текущей базы → $safety"
    pg_dump -Fc -d "$db" -f "$safety" || die "не удалось сделать страховую копию, восстановление прервано"
fi

log "пересоздание базы $db (активные подключения будут закрыты)"
dropdb --if-exists --force "$db"
createdb -O "$PGUSER" "$db"

log "восстановление из $(basename "$file")"
if ! pg_restore --no-owner --exit-on-error -d "$db" "$file"; then
    die "pg_restore завершился с ошибкой; страховая копия: ${safety:-нет (базы не было)}"
fi
log "готово. Запустите сервис: docker compose ... start $service"
