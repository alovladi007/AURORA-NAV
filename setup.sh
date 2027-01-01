#!/usr/bin/env bash
# Developer setup for running Python and Node directly on the host.
# The simpler container-only entry point is ./start-integrated.sh.
set -euo pipefail
cd "$(dirname "$0")"
for tool in python3 node npm docker; do
  command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
done
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else "Python 3.11 or later required")'
node -e "if (Number(process.versions.node.split('.')[0]) < 20) throw Error('Use Node 20 or later')"
docker compose version >/dev/null
docker compose config --quiet
read -r db_port redis_port api_port ui_port < <(
  docker compose config --format json | python3 -c '
import json, sys
services = json.load(sys.stdin)["services"]
print(*(int(services[name]["ports"][0]["published"]) for name in ("postgres","redis","backend","frontend")))
'
)

if [[ ! -x backend/venv/bin/python ]]; then
  python3 -m venv backend/venv
fi
backend/venv/bin/python -m pip install -e "backend[dev]"
(cd frontend && npm ci)

# Bootstrap only missing local settings. Preserve existing values and credentials.
if [[ ! -e backend/.env ]]; then
  (
    umask 077
    set -o noclobber
    cat > backend/.env <<EOF
DATABASE_URL=postgresql://aurora:aurora_dev@127.0.0.1:$db_port/aurora_nav
REDIS_URL=redis://127.0.0.1:$redis_port/0
SECRET_KEY=$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')
CORS_ORIGINS=http://localhost:$ui_port,http://127.0.0.1:$ui_port
ENVIRONMENT=development
UPLOAD_DIR=./uploads
ML_MODELS_DIR=./uploads/models
EOF
  )
else
  echo "Keeping backend/.env. Check that it points at the local database and Redis."
fi
if [[ ! -e frontend/.env.local ]]; then
  (
    umask 077
    set -o noclobber
    printf 'NEXT_PUBLIC_API_URL=http://localhost:%s\nNEXT_PUBLIC_WS_URL=ws://localhost:%s\n' "$api_port" "$api_port" > frontend/.env.local
  )
else
  echo "Keeping frontend/.env.local. Check the local API origin."
fi

docker compose up -d --wait --wait-timeout 120 postgres redis
# Pin the migration target to this checkout's local development database.
(
  cd backend
  DATABASE_URL="postgresql://aurora:aurora_dev@127.0.0.1:$db_port/aurora_nav" \
    ENVIRONMENT=development venv/bin/alembic upgrade head
)

cat <<EOF
Development services are ready. Start these in separate terminals from the checkout.

  cd backend && venv/bin/uvicorn app.main:app --reload --port $api_port
  cd backend && venv/bin/celery -A app.workers.celery_app worker --concurrency=2
  cd frontend && npx --no-install next dev --port $ui_port

Open http://localhost:$ui_port/geoantilles
EOF
