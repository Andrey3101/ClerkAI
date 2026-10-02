#!/usr/bin/env bash
# ClerkAI — резервное копирование баз PostgreSQL (сервис backup в docker-compose.prod.yml).
#
# Каждые BACKUP_INTERVAL_SEC секунд (по умолчанию 86400 — раз в сутки; первый запуск сразу
# после старта) делает `pg_dump -Fc` каждой базы в $BACKUP_DIR/<db>-<YYYYmmdd-HHMMSS>.dump
# и удаляет копии старше BACKUP_KEEP_DAYS дней (по умолчанию 14). Если хотя бы одна база
# не скопировалась, старые копии не удаляются. Журнал — в stdout.
#
#   backup.sh          — бесконечный цикл (режим контейнера)
#   backup.sh --once   — одна копия и выход (ручной запуск:
#       docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backup /scripts/backup.sh --once)
#
# Подключение — стандартные переменные libpq: PGHOST, PGPORT, PGUSER, PGPASSWORD.
set -uo pipefail

export PGHOST="${PGHOST:-postgres}"
export PGPORT="${PGPORT:-5432}"
export PGUSER="${PGUSER:-clerkai}"
BACKUP_DIR="${BACKUP_DIR:-/backups}"
BACKUP_INTERVAL_SEC="${BACKUP_INTERVAL_SEC:-86400}"
BACKUP_KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
BACKUP_DATABASES="${BACKUP_DATABASES:-auth_db tasks_db documents_db finance_db notifications_db}"

log() { printf '%s [backup] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"; }

is_positive_int() { [[ "$1" =~ ^[0-9]+$ ]] && [ "$1" -gt 0 ]; }

if [ -z "${PGPASSWORD:-}" ]; then
    log "ОШИБКА: PGPASSWORD не задан"
    exit 1
fi
if ! is_positive_int "$BACKUP_INTERVAL_SEC"; then
    log "ОШИБКА: BACKUP_INTERVAL_SEC должен быть положительным целым (сейчас: '$BACKUP_INTERVAL_SEC')"
    exit 1
fi
if ! is_positive_int "$BACKUP_KEEP_DAYS"; then
    log "ОШИБКА: BACKUP_KEEP_DAYS должен быть положительным целым (сейчас: '$BACKUP_KEEP_DAYS')"
    exit 1
fi

# Дампы содержат персональные данные — доступ только владельцу.
umask 077
mkdir -p "$BACKUP_DIR" || { log "ОШИБКА: не удалось создать $BACKUP_DIR"; exit 1; }

wait_for_postgres() {
    local i
    for i in $(seq 1 60); do
        if pg_isready -q -d postgres; then
            return 0
        fi
        [ "$i" -eq 1 ] && log "ожидание PostgreSQL на $PGHOST:$PGPORT…"
        sleep 5
    done
    log "ОШИБКА: PostgreSQL недоступен"
    return 1
}

# Удаляет копии старше BACKUP_KEEP_DAYS суток и брошенные недописанные файлы.
cleanup_old() {
    local minutes=$((BACKUP_KEEP_DAYS * 24 * 60)) f
    while IFS= read -r f; do
        [ -n "$f" ] || continue
        if rm -f -- "$f"; then
            log "удалена старая копия $(basename "$f")"
        fi
    done < <(find "$BACKUP_DIR" -maxdepth 1 -type f \( -name '*.dump' -o -name '*.dump.partial' \) -mmin +"$minutes")
}

backup_once() {
    local ts db out tmp size failed=0 ok=0
    wait_for_postgres || return 1
    ts="$(date '+%Y%m%d-%H%M%S')"
    for db in $BACKUP_DATABASES; do
        out="$BACKUP_DIR/$db-$ts.dump"
        tmp="$out.partial"
        if pg_dump -Fc -d "$db" -f "$tmp"; then
            mv -f -- "$tmp" "$out"
            size="$(du -h "$out" | cut -f1)"
            log "OK $db → $(basename "$out") ($size)"
            ok=$((ok + 1))
        else
            rm -f -- "$tmp"
            log "ОШИБКА: не удалось скопировать базу $db"
            failed=$((failed + 1))
        fi
    done
    if [ "$failed" -eq 0 ]; then
        cleanup_old
        log "готово: $ok баз(ы), хранение $BACKUP_KEEP_DAYS дн."
        return 0
    fi
    log "ВНИМАНИЕ: ошибок $failed, успешно $ok; старые копии не удалялись"
    return 1
}

if [ "${1:-}" = "--once" ]; then
    backup_once
    exit $?
fi

trap 'log "остановка"; exit 0' TERM INT
log "старт: базы [$BACKUP_DATABASES], каталог $BACKUP_DIR, период ${BACKUP_INTERVAL_SEC} с, хранение ${BACKUP_KEEP_DAYS} дн."
while true; do
    backup_once || true
    # sleep в фоне + wait: SIGTERM от `docker compose stop` обрабатывается сразу.
    sleep "$BACKUP_INTERVAL_SEC" &
    wait $!
done
