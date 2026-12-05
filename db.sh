#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PGDATA="$PWD/.postgres"
export PGHOST="$PGDATA"
export PGPORT=5432
db=olist_delay

case "${1:-start}" in
    start)
        if [ ! -f "$PGDATA/PG_VERSION" ]; then
            initdb --encoding=UTF8 --locale=C --auth-local=peer --auth-host=scram-sha-256 \
                -c listen_addresses='' -c unix_socket_directories=. -D "$PGDATA"
        fi
        if ! pg_ctl status >/dev/null; then
            pg_ctl -l "$PGDATA/server.log" -w start
        fi
        if [ "$(psql -XAt -d postgres -c "SELECT 1 FROM pg_database WHERE datname='olist_delay'")" != 1 ]; then
            createdb "$db"
        fi
        ;;
    stop) pg_ctl -w stop ;;
    status) pg_ctl status ;;
    shell) exec psql -X -d "$db" ;;
    *) echo "Usage: sh db.sh {start|stop|status|shell}" >&2; exit 2 ;;
esac
