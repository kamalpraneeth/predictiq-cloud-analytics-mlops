#!/usr/bin/env bash
# EC2 Linux Docker Compose deployment helper
set -euo pipefail

APP_DIR="${1:-/opt/predictiq}"
cd "$APP_DIR"

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from template. Update SECRET_KEY and DB credentials before production traffic."
fi

docker compose up -d --build
docker compose exec -T backend python /app/scripts/init_db.py
docker compose exec -T backend python /app/scripts/seed_demo_data.py
echo "PredictIQ deployed successfully."
