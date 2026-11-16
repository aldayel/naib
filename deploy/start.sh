#!/bin/sh
# Start PostgreSQL inside the container, bring the schema up to date, then serve the API.
set -e

if [ -z "$LAWYER_ACCESS_CODE" ]; then
  echo "LAWYER_ACCESS_CODE is not set: refusing to start an open API on the internet." >&2
  exit 1
fi

pg_ctl -w -o "-c listen_addresses=127.0.0.1 -c unix_socket_directories=/tmp -c shared_buffers=512MB" start
alembic upgrade head
exec uvicorn naib.api.main:app --host 0.0.0.0 --port 7860
