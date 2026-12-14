# Hospitality Intelligence Platform – common tasks.
# Settings come from .env when present (see .env.example).

-include .env
export

POSTGRES_DB   ?= hospitality
POSTGRES_USER ?= hospitality
PSQL = docker compose exec -T -e PGOPTIONS=--client-min-messages=warning db psql -v ON_ERROR_STOP=1 -U $(POSTGRES_USER) -d $(POSTGRES_DB)

SQL_FILES = $(sort $(wildcard sql/*.sql))

.PHONY: help up down load dashboard report eval record static logs psql reset deploy

help: ## List available commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

up: ## Start everything (first start builds the database and downloads the model)
	docker compose up -d --build
	@echo "Metabase:  http://localhost:$${METABASE_PORT:-3000}"
	@echo "Assistant: http://localhost:$${ASSISTANT_PORT:-8000}  (first start downloads the model, ~5 GB)"

down: ## Stop the containers (data is kept)
	docker compose down

load: ## Re-run every sql/ script against the running database (safe to repeat)
	@for f in $(SQL_FILES); do echo "-> $$f"; $(PSQL) -q < $$f > /dev/null || exit 1; done
	@echo "-> sql/08_readonly_role.sh"
	@docker compose exec -T db bash -s < sql/08_readonly_role.sh > /dev/null
	@echo "Database rebuilt."

dashboard: load ## Build or rebuild the Metabase dashboard (needs MB_EMAIL / MB_PASSWORD)
	python3 metabase/provision_dashboard.py --verify

report: ## Build the weekly report now (add WEEK=2025-08-31 for a specific week)
	docker compose run --rm reporter python weekly_report.py $(if $(WEEK),--week-ending $(WEEK))

eval: ## Score the assistant against questions with known answers
	docker compose exec assistant python evaluate.py

record: ## Record assistant answers for the static site (assistant/recorded_examples.json)
	docker compose exec -T assistant python record_examples.py > assistant/recorded_examples.json.tmp
	mv assistant/recorded_examples.json.tmp assistant/recorded_examples.json

static: ## Build the static GitHub Pages site into _site/ (view: python3 -m http.server -d _site)
	docker compose run --rm --no-deps --user "$$(id -u)" -v "$(CURDIR):/src" -w /src \
		-e PGHOST=db -e PGDATABASE=$(POSTGRES_DB) -e PGUSER=$${READONLY_DB_USER:-hospitality_ro} \
		-e PGPASSWORD=$${READONLY_DB_PASSWORD:-hospitality_ro_dev_password} -e LIVE_DEMO_URL -e REPO_URL \
		reporter python static_site/build.py --out _site

logs: ## Follow logs from all services
	docker compose logs -f --tail=50

psql: ## Open a psql shell on the hospitality database
	docker compose exec db psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)

reset: ## Wipe ALL database, Metabase and model data, then start fresh (asks first)
	@read -p "This wipes the database, Metabase settings and downloaded models. Type 'yes' to continue: " ok && [ "$$ok" = yes ]
	docker compose down --volumes
	docker compose up -d --build

deploy: ## Copy the project to a server and deploy it: make deploy HOST=root@203.0.113.5
	@test -n "$(HOST)" || (echo "Usage: make deploy HOST=root@<server-ip> [DOMAIN=demo.example.com] [REPO_URL=...]"; exit 1)
	rsync -az --exclude .git --exclude .env --exclude backups/ --exclude 'reports/output/*.html' \
		--exclude deploy/site/links.json --exclude __pycache__ ./ $(HOST):/opt/hospitality/
	ssh $(HOST) 'cd /opt/hospitality && DOMAIN="$(DOMAIN)" REPO_URL="$(REPO_URL)" bash deploy/bootstrap.sh'
