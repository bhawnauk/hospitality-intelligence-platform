#!/bin/bash
# Starts the whole demo inside one container (Hugging Face Space).
# Storage is temporary: every start builds the database and the dashboard
# from the SQL in the repo, which takes about three minutes.
set -euo pipefail

DATA=${DATA_DIR:-/tmp/hip}
export SITE_DIR=$DATA/site
mkdir -p "$DATA" "$SITE_DIR/dashboard" "$SITE_DIR/reports"
cd "$DATA"

say() { echo "[start] $*"; }
secret() { head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24; }

# Space URL: Hugging Face sets SPACE_HOST (e.g. you-hospitality.hf.space).
if [ -n "${SPACE_HOST:-}" ]; then PUBLIC_URL="https://${SPACE_HOST}"; else PUBLIC_URL=${PUBLIC_URL:-http://localhost:7860}; fi

export POSTGRES_DB=hospitality POSTGRES_USER=hospitality POSTGRES_PASSWORD=$(secret)
export READONLY_DB_USER=hospitality_ro READONLY_DB_PASSWORD=$(secret)
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=$POSTGRES_USER PGPASSWORD=$POSTGRES_PASSWORD PGDATABASE=$POSTGRES_DB

# --- Landing page first, so the Space shows something straight away -------
cp /app/deploy/site/index.html "$SITE_DIR/index.html"
cp /app/static_site/public/style.css "$SITE_DIR/style.css"
cp /app/hf_space/starting.html "$SITE_DIR/dashboard/index.html"
cp /app/hf_space/starting.html "$SITE_DIR/reports/index.html"
printf '{"dashboard": "dashboard/", "assistant": "ask/", "repo": "%s"}\n' "${REPO_URL:-}" > "$SITE_DIR/links.json"
caddy run --config /app/hf_space/Caddyfile --adapter caddyfile &
SERVICES=($!)

# --- Postgres -----------------------------------------------------------------
say "Creating the database"
initdb -D "$DATA/pg" -U "$POSTGRES_USER" --pwfile=<(printf '%s' "$POSTGRES_PASSWORD") \
       --auth=scram-sha-256 --encoding=UTF8 > /dev/null
postgres -D "$DATA/pg" -c listen_addresses=127.0.0.1 -c unix_socket_directories="$DATA" \
         -c shared_buffers=256MB -c max_connections=40 > "$DATA/postgres.log" 2>&1 &
SERVICES+=($!)
until pg_isready -q; do sleep 1; done
createdb -h 127.0.0.1 "$POSTGRES_DB" 2>/dev/null || true
createdb -h 127.0.0.1 metabase
for f in /app/sql/*.sql; do
  say "  $(basename "$f")"
  PGOPTIONS=--client-min-messages=warning psql -q -v ON_ERROR_STOP=1 -f "$f" > /dev/null
done
bash /app/sql/08_readonly_role.sh > /dev/null

# --- Language model and assistant --------------------------------------------
say "Starting the language model ($OLLAMA_MODEL)"
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NUM_CTX=4096 OLLAMA_KEEP_ALIVE=-1 OLLAMA_NUM_PARALLEL=1 \
  OLLAMA_NOPRUNE=1 ollama serve > "$DATA/ollama.log" 2>&1 &
SERVICES+=($!)
(
  cd /app/assistant
  OLLAMA_URL=http://127.0.0.1:11434 ASSISTANT_DB_HOST=127.0.0.1 \
    exec uvicorn app:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1
) &
SERVICES+=($!)

# --- Metabase -----------------------------------------------------------------
say "Starting Metabase"
MB_DB_TYPE=postgres MB_DB_HOST=127.0.0.1 MB_DB_PORT=5432 MB_DB_DBNAME=metabase \
MB_DB_USER=$POSTGRES_USER MB_DB_PASS=$POSTGRES_PASSWORD \
MB_JETTY_HOST=127.0.0.1 MB_JETTY_PORT=3000 MB_SITE_URL=$PUBLIC_URL \
MB_ANON_TRACKING_ENABLED=false MB_CHECK_FOR_UPDATES=false MB_PLUGINS_DIR=$DATA/plugins \
  java ${METABASE_JAVA_OPTS:--Xmx1536m} -jar /opt/metabase/metabase.jar > "$DATA/metabase.log" 2>&1 &
SERVICES+=($!)

# --- Weekly reports (while Metabase boots) -------------------------------------
say "Building the weekly reports"
python3 - <<EOF
import sys
from pathlib import Path
sys.path.insert(0, "/app/static_site")
import build, psycopg
with psycopg.connect(options="-c search_path=hospitality,public") as conn:
    build.build_reports(conn, Path("$SITE_DIR"))
EOF

# --- Dashboard ------------------------------------------------------------------
# Nobody needs the admin login on the demo; set MB_ADMIN_PASSWORD (a Space
# secret) if you want to sign in.
say "Building the dashboard"
MB_URL=http://127.0.0.1:3000 MB_EMAIL=${MB_ADMIN_EMAIL:-admin@example.com} \
MB_PASSWORD=${MB_ADMIN_PASSWORD:-$(secret)} MB_PUBLIC_URL=$PUBLIC_URL POSTGRES_HOST=127.0.0.1 \
  python3 /app/metabase/provision_dashboard.py --public --public-url-file "$DATA/public_url" > "$DATA/provision.log"
dashboard_url=$(cat "$DATA/public_url")
cat > "$SITE_DIR/dashboard/index.html" <<EOF
<!DOCTYPE html><meta charset="utf-8"><title>Dashboard</title>
<meta http-equiv="refresh" content="0; url=${dashboard_url}">
<a href="${dashboard_url}">Open the dashboard</a>
EOF
say "Ready: ${PUBLIC_URL}  (dashboard: ${dashboard_url})"

# Ask one question now, so the model has already read its long instructions
# (Ollama caches them) and the first visitor gets an answer in seconds.
python3 -c "import httpx; httpx.post('http://127.0.0.1:8000/api/ask', json={'question': 'What was total net sales in 2025?'}, timeout=600)" \
  > /dev/null 2>&1 && say "Assistant warmed up" &

# Stop the container if any service dies, so the Space restarts cleanly.
wait -n "${SERVICES[@]}"
say "A service stopped; exiting"
exit 1
