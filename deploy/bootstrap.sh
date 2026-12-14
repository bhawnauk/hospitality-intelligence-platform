#!/usr/bin/env bash
# =============================================================
# deploy/bootstrap.sh – deploy the live demo on a fresh Ubuntu/Debian server.
#
# Run as root from the project directory on the server:
#     sudo bash deploy/bootstrap.sh
# Safe to re-run: it keeps the existing .env and data, and updates the rest.
#
# Optional environment variables (first run only):
#     DOMAIN=demo.example.com   base hostname. Point DOMAIN, dashboard.DOMAIN
#                               and ask.DOMAIN at this server. Default:
#                               <server-ip>.sslip.io, which needs no DNS.
#     REPO_URL=https://github.com/you/repo   linked from the landing page
#     OLLAMA_MODEL=qwen2.5-coder:7b          default chosen from RAM
# =============================================================
set -euo pipefail
cd "$(dirname "$0")/.."

COMPOSE=(docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml)
say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

# --- 1. Packages ------------------------------------------------------------
if ! command -v docker >/dev/null 2>&1; then
  say "Installing Docker"
  curl -fsSL https://get.docker.com | sh
fi
if command -v apt-get >/dev/null 2>&1; then
  missing=()
  for p in python3 make openssl curl; do command -v "$p" >/dev/null 2>&1 || missing+=("$p"); done
  if [ ${#missing[@]} -gt 0 ]; then
    apt-get update -qq && apt-get install -y -qq "${missing[@]}"
  fi
fi

# --- 2. Memory: add swap on small servers so model loading can't OOM ---------
mem_gb=$(awk '/MemTotal/ {printf "%d", $2/1024/1024 + 0.5}' /proc/meminfo)
if [ "$(swapon --show | wc -l)" -eq 0 ] && [ "$mem_gb" -lt 16 ]; then
  say "Adding a 4 GB swap file (${mem_gb} GB RAM detected)"
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# --- 3. Configuration (.env with fresh random passwords) ---------------------
if [ ! -f .env ]; then
  say "Creating .env"
  ip=$(curl -fsS --max-time 5 https://api.ipify.org || hostname -I | awk '{print $1}')
  domain=${DOMAIN:-$(echo "$ip" | tr . -).sslip.io}
  if [ -z "${OLLAMA_MODEL:-}" ]; then
    if [ "$mem_gb" -ge 15 ]; then OLLAMA_MODEL=qwen2.5-coder:7b; else OLLAMA_MODEL=qwen2.5-coder:3b; fi
  fi
  rand() { openssl rand -base64 32 | tr -dc 'A-Za-z0-9' | head -c 28; }
  cp .env.example .env
  set_env() {  # replace KEY=... or append it
    if grep -q "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi
  }
  set_env POSTGRES_PASSWORD "$(rand)"
  set_env READONLY_DB_PASSWORD "$(rand)"
  set_env MB_EMAIL "admin@${domain}"
  set_env MB_PASSWORD "$(rand)"
  set_env MB_URL "http://localhost:3000"
  set_env MB_PUBLIC_URL "https://dashboard.${domain}"
  set_env OLLAMA_MODEL "$OLLAMA_MODEL"
  set_env DOMAIN "$domain"
  set_env BIND_HOST "127.0.0.1"
  set_env REPO_URL "${REPO_URL:-}"
  chmod 600 .env
fi
set -a; . ./.env; set +a

# --- 4. Firewall: only SSH and the web ---------------------------------------
if command -v ufw >/dev/null 2>&1; then
  ufw allow OpenSSH >/dev/null; ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
  ufw --force enable >/dev/null
fi

# --- 5. Start everything -----------------------------------------------------
say "Building and starting the services"
mkdir -p reports/output && chmod 777 reports/output
"${COMPOSE[@]}" up -d --build --remove-orphans

# Bring an existing database up to date (new views, targets, read-only role).
say "Applying SQL"
until "${COMPOSE[@]}" exec -T db pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; do sleep 2; done
for f in sql/*.sql; do
  "${COMPOSE[@]}" exec -T -e PGOPTIONS=--client-min-messages=warning db \
    psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" < "$f" >/dev/null
done
"${COMPOSE[@]}" exec -T db bash -s < sql/08_readonly_role.sh >/dev/null

# --- 6. Dashboard + public link ----------------------------------------------
say "Building the Metabase dashboard"
url_file=$(mktemp)
python3 metabase/provision_dashboard.py --verify --public --public-url-file "$url_file"
dashboard_url=$(cat "$url_file"); rm -f "$url_file"

cat > deploy/site/links.json <<EOF
{
  "dashboard": "${dashboard_url}",
  "assistant": "https://ask.${DOMAIN}",
  "repo": "${REPO_URL:-}"
}
EOF

# --- 7. Summary ----------------------------------------------------------------
say "Done"
cat <<EOF

  Landing page   https://${DOMAIN}
  Dashboard      ${dashboard_url}
  Assistant      https://ask.${DOMAIN}   (downloads ${OLLAMA_MODEL} on first start; watch: docker compose logs -f assistant)
  Reports        https://${DOMAIN}/reports/

  Metabase admin https://dashboard.${DOMAIN}  login ${MB_EMAIL}; the password is MB_PASSWORD in $(pwd)/.env

  HTTPS certificates are issued on the first visit to each hostname (a few seconds).
EOF
