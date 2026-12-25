#!/bin/sh
set -eu
# Migrations run in the separate migrate service, not on every web replica.
if [ "${1:-}" = "gunicorn" ]; then
    python manage.py collectstatic --noinput
fi
exec "$@"
