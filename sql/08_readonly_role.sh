#!/bin/bash
# =============================================================
# 08_readonly_role.sh
# Creates (or updates) a read-only login for the report job and the
# LLM assistant. It can SELECT from the hospitality schema and nothing else:
# every transaction is read-only and every query times out after 10 s.
#
# Runs automatically on first database start (docker-entrypoint-initdb.d)
# and again on every `make load`. Credentials come from the db container's
# environment: READONLY_DB_USER / READONLY_DB_PASSWORD.
# =============================================================

psql -v ON_ERROR_STOP=1 \
     --username "$POSTGRES_USER" \
     --dbname "$POSTGRES_DB" \
     -v ro_user="${READONLY_DB_USER:-hospitality_ro}" \
     -v ro_pass="${READONLY_DB_PASSWORD:-hospitality_ro_dev_password}" \
     -v db_name="$POSTGRES_DB" <<'EOSQL'
SET client_min_messages = warning;

SELECT format('CREATE ROLE %I LOGIN', :'ro_user')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'ro_user')
\gexec

SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', :'ro_user', :'ro_pass') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'db_name', :'ro_user') \gexec
SELECT format('GRANT USAGE ON SCHEMA hospitality TO %I', :'ro_user') \gexec
SELECT format('GRANT SELECT ON ALL TABLES IN SCHEMA hospitality TO %I', :'ro_user') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES IN SCHEMA hospitality GRANT SELECT ON TABLES TO %I', :'ro_user') \gexec
SELECT format('ALTER ROLE %I SET default_transaction_read_only = on', :'ro_user') \gexec
SELECT format('ALTER ROLE %I SET statement_timeout = %L', :'ro_user', '10s') \gexec
SELECT format('ALTER ROLE %I SET search_path = hospitality, public', :'ro_user') \gexec
EOSQL
