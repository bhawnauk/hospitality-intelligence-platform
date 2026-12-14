# Hospitality Intelligence Platform

**Where does a restaurant spend its money, and how can it bring those costs under control?**

This project answers that for a year of trading at *The London Table*, a fictional London restaurant. It brings sales, labour, purchasing and stock into one **PostgreSQL warehouse**. On top of that sit three ways to use the data:

| | What it does |
|---|---|
| 📊 **Metabase dashboard** | Six tabs of KPIs, defined as code, that put a £ value on every cost-saving opportunity |
| 📬 **Automated weekly report** | Every Monday: KPIs against target, labour by day and exceptions to act on, saved and optionally emailed |
| 💬 **Plain-English assistant** | A self-hosted LLM turns questions like *"Which supplier did we spend the most with?"* into read-only SQL and answers them |

Everything runs with Docker Compose, and no data leaves the machine. Every product, employee and supplier is invented.

**Live demo:** [dashboard, reports and recorded answers](https://YOUR-USER.github.io/hospitality-intelligence-platform/) (GitHub Pages, always on) · [live Metabase and assistant](https://YOUR-USER-hospitality-intelligence.hf.space) (Hugging Face Space, wakes in about three minutes)

![Cost control tab of the dashboard](docs/images/cost_control.png)

---

## Contents

- [Key findings](#key-findings)
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [The dashboard](#the-dashboard)
- [Weekly report](#weekly-report)
- [Plain-English assistant](#plain-english-assistant)
- [Deploying a live demo](#deploying-a-live-demo)
- [Data model](#data-model)
- [How the data is generated](#how-the-data-is-generated)
- [Project structure](#project-structure)
- [Limitations](#limitations)
- [Roadmap](#roadmap)

---

## Key findings

In 2025 the venue spent **£191,585** on purchasing and labour against **£184,075** of net sales, so costs exceeded sales.

| Cost | 2025 | Share of spend | Share of sales | Target |
|---|---:|---:|---:|---:|
| Purchasing (5 suppliers) | £124,534 | 65% | 67.7% | 32% |
| Labour (12 staff) | £67,051 | 35% | 36.4% | 32% |
| **Prime cost** (both) | £191,585 | | **104.1%** | 65% |

### Labour: rising costs traced to the rota, and fixed

Monthly labour cost rose from **£5,047 in April to £7,850 in August**, and labour climbed to **44.1% of sales**. Sales didn't explain it: hours were being added to the rota each month regardless of trade, which the dashboard shows as falling sales per labour hour. During this *rota drift* (May–August), labour ran **£6,081 above the 32% target**.

A **demand-led rota** from 1 September (short shifts Sunday to Thursday, longer Fridays and Saturdays, more cover in November and December) brought labour back to **29.4%, under target**, and raised sales per labour hour from £34 to £47.

| Rota phase | Hours / day | Labour % | Sales per labour hour | Cost vs 32% target |
|---|---:|---:|---:|---:|
| Original rota (Jan–Apr) | 12.1 | 39.3% | £35.59 | +£3,770 |
| Rota drift (May–Aug) | 15.9 | 41.1% | £34.04 | +£6,081 |
| Demand-led rota (Sep–Dec) | 11.4 | **29.4%** | **£47.49** | **−£1,703** |

### Where else the money can be saved

| # | Lever | What the data shows | 2025 value |
|---|---|---|---:|
| 1 | **Order to demand** | 42,311 units bought but only 21,314 used (sold or wasted). Mains are the worst: Grilled Chicken, Classic Burger, Fish and Chips and Mushroom Risotto each have £8k–9.5k of excess stock. | **£62,030** |
| 2 | **Staff to trading** | Over the year, Fridays and Saturdays ran at 30.3% labour and the other days at 40.1%. Before September, Sunday to Thursday ran at about 46%; after the rota change both sit at about 29.5%. | **£11,326** |
| 3 | **Buy from the cheapest supplier** | The same product, in the same month, cost up to 10.5% more from some suppliers (Fresh Fields Produce +10.5%, Ocean Catch Seafood +7.9%). | **£6,235** |
| 4 | **Lock in supplier prices** | Unit costs rose 10.2% through the year (+5% in July, +10% in October). | Watch |

The **Cost control** tab recalculates each lever for whatever period you select.

> All figures come from the synthetic data in this repo (see [How the data is generated](#how-the-data-is-generated)). They show the method; they are not a forecast for any real business.

---

## Architecture

```mermaid
flowchart LR
    S[sql/*<br/>schema · seed · generator<br/>views · targets · roles] -->|first start| DB

    subgraph DB["PostgreSQL 16 · schema hospitality"]
        F[Dimensions + facts]
        V[Reporting views<br/>v_daily_pnl · v_product_daily<br/>v_labour_vs_target · …]
        F --> V
    end

    V -->|owner connection| M[Metabase<br/>dashboard as code]
    V -->|read-only role| R[reporter<br/>weekly HTML report<br/>+ optional email]
    V -->|read-only role| A[assistant<br/>FastAPI + web page]
    A <-->|text → SQL, result → answer| O[Ollama<br/>qwen2.5-coder, local]
    P[metabase/provision_dashboard.py] -->|REST API| M
```

| Service | Port | Purpose |
|---|---|---|
| `db` | 5432 | PostgreSQL warehouse; builds itself from `sql/` on first start |
| `metabase` | 3000 | Dashboard |
| `reporter` | none | Builds the weekly report on a schedule (default Monday 07:00 UK time) |
| `ollama` | internal | Runs the language model locally |
| `assistant` | 8000 | Plain-English question page and API |

The report and the assistant connect as **`hospitality_ro`**, a database role that can only `SELECT`: every transaction is read-only and every query times out after 10 seconds.

---

## Quick start

**You need:** Docker with Compose (give Docker **at least 8 GB of memory** for the 7B model), `make`, and Python 3.9+ (standard library only) for the dashboard script.

```bash
cp .env.example .env    # defaults work locally; change passwords before deploying
make up                 # builds and starts everything; first run downloads the model (~5 GB)
```

| Open | What |
|---|---|
| http://localhost:3000 | Metabase: set `MB_EMAIL` and `MB_PASSWORD` in `.env` and run `make dashboard`. On a new Metabase it creates that admin account, then builds the dashboard |
| http://localhost:8000 | The assistant (ready once the model has downloaded) |
| `reports/output/` | Weekly reports (the first is built on start-up) |

| Command | What it does |
|---|---|
| `make dashboard` | Reloads the SQL and builds or rebuilds the dashboard, then checks that all 54 cards return data |
| `make report` | Builds a weekly report now (`make report WEEK=2025-08-31` for a given week) |
| `make eval` | Scores the assistant against 20 questions with known answers |
| `make record` | Records the assistant's answers to the showcase questions for the static site |
| `make static` | Builds the static demo site into `_site/` |
| `make load` | Re-runs every `sql/` script (safe to repeat) |
| `make logs` · `make psql` · `make down` | Logs, SQL shell, stop |
| `make reset` | Wipes **all** data and models and starts fresh (asks first) |

---

## The dashboard

**Hospitality Intelligence – 2025** has six tabs and one **Period** filter that every card responds to. [`metabase/dashboard_spec.py`](metabase/dashboard_spec.py) defines every card, chart and position, and `make dashboard` builds it through the Metabase API, so anyone who clones the repo gets the same dashboard. Each card is described in [docs/dashboard.md](docs/dashboard.md).

| Overview | Cost control |
|---|---|
| ![Overview](docs/images/overview.png) | ![Cost control](docs/images/cost_control.png) |
| **Labour** (rota phases vs target) | **Sales** |
| ![Labour](docs/images/labour.png) | ![Sales](docs/images/sales.png) |
| **Purchasing** | **Inventory** |
| ![Purchasing](docs/images/purchasing.png) | ![Inventory](docs/images/inventory.png) |

---

## Weekly report

[`reporting/weekly_report.py`](reporting/weekly_report.py) builds an HTML report for one trading week, and the `reporter` service runs it on a schedule (`REPORT_SCHEDULE`, default `MON 07:00`). Each report has:

- **Needs attention:** days over the labour target and what they cost, products bought beyond what was used, and money paid above the cheapest supplier.
- **Headline figures** for this week vs last week vs target, flagged on or over target.
- **Labour by day**, with a bar against the target.
- **Business events** that week, such as the rota change.

Reports are saved to `reports/output/` and emailed when `SMTP_HOST` and `REPORT_TO` are set. Because the demo data ends in 2025, the report covers the latest complete week *in the data*.

<img src="docs/images/weekly_report.png" alt="Weekly report for the week ending 31 August 2025" width="560">

---

## Plain-English assistant

Managers can ask questions in plain English, without writing SQL or opening Metabase.

<img src="docs/images/assistant.png" alt="Assistant answering whether the new rota brought labour under target" width="720">

**How it works** ([`assistant/`](assistant/)):

1. **Question → SQL.** A local model (default `qwen2.5-coder:7b` via Ollama) gets a description of the views, definitions of the business metrics and nine worked examples, and returns one query.
2. **Guard.** [`sql_guard.py`](assistant/sql_guard.py) accepts only a single `SELECT`/`WITH` statement, blocks write and admin keywords, and caps results at 200 rows.
3. **Run read-only.** The query runs as `hospitality_ro` inside a read-only transaction with a 10-second timeout. If it fails, the error goes back to the model once so it can correct the query.
4. **Answer.** The model summarises the result. [`answer_check.py`](assistant/answer_check.py) then checks **every number in the answer against the query result**; if any doesn't match, a plain answer built directly from the result replaces it.
5. **Show the working.** The page shows the result table and the SQL behind every answer.

It handles one question at a time and allows 20 questions per visitor per hour (`ASSISTANT_RATE_LIMIT`), so it's safe to share as a public demo.

**Accuracy** (`make eval`): 20 questions whose correct answers are computed straight from the database, including two attempts to delete data.

| Model | RAM | Score | Average time* |
|---|---:|---:|---:|
| `qwen2.5-coder:7b` (default) | ~5 GB | **20/20** | 9.8 s |
| `qwen2.5-coder:3b` (used by the free live demo) | ~2 GB | 17/20 | 5.4 s |

\*CPU only, Apple M4 under Docker with 2 CPUs for the 3B run. About half the questions were used while tuning the prompt; the rest were new. Questions about totals are checked against the £ value, not just the name, so a query that double-counts fails. A small model can still misread a question, which is why the SQL is always shown.

For comparisons with a target, the prompt asks the model to compute the verdict in SQL (a `vs_target` column) instead of comparing numbers itself, which small models get wrong.

---

## Deploying a live demo

**Free (recommended):** two free hosts, both kept up to date by GitHub Actions.

| | Where | What visitors get |
|---|---|---|
| Static site | **GitHub Pages** | The full dashboard (every tab, every period), all 51 weekly reports and recorded assistant answers. Always on, loads instantly |
| Live demo | **Hugging Face Space** (free CPU) | The real Metabase dashboard and the assistant answering new questions with `qwen2.5-coder:3b`. Sleeps when idle and takes about three minutes to wake |

The static site is built by [`static_site/build.py`](static_site/build.py), which runs every card in `dashboard_spec.py` for each period and draws the same layout with ECharts. The Space is a single container ([`hf_space/`](hf_space/)) running Postgres, Metabase, Ollama, the assistant and Caddy on one port.

**Your own server:** `make deploy HOST=root@<server-ip>` sets up everything on an Ubuntu VPS behind Caddy with automatic HTTPS, picking the 7B or 3B model to fit its memory.

Step-by-step guide for both: **[docs/deploy.md](docs/deploy.md)**.

---

## Data model

A star schema in the `hospitality` schema, at **day** grain, plus targets and events:

```mermaid
erDiagram
    dim_date     ||--o{ fact_sales     : date_key
    dim_date     ||--o{ fact_labour    : date_key
    dim_date     ||--o{ fact_purchases : date_key
    dim_date     ||--o{ fact_inventory : date_key
    dim_product  ||--o{ fact_sales     : product_key
    dim_product  ||--o{ fact_purchases : product_key
    dim_product  ||--o{ fact_inventory : product_key
    dim_employee ||--o{ fact_labour    : employee_key
    dim_supplier ||--o{ fact_purchases : supplier_key
    dim_store    ||--o{ fact_sales     : store_key

    fact_sales {
        date date_key
        int product_key
        int quantity_sold
        numeric net_revenue
    }
    fact_labour {
        date date_key
        int employee_key
        varchar shift_name
        numeric scheduled_hours
        numeric labour_cost
    }
    fact_purchases {
        date date_key
        int supplier_key
        int product_key
        numeric quantity_purchased
        numeric unit_cost
    }
    fact_inventory {
        date date_key
        int product_key
        numeric received_stock
        numeric waste_units
        numeric closing_stock
    }
    kpi_target {
        varchar kpi_name
        date effective_from
        numeric target_value
    }
    business_events {
        date event_date
        varchar event_name
        text description
    }
```

| Table | Rows | Contents |
|---|---:|---|
| `dim_date` / `dim_store` / `dim_product` / `dim_employee` / `dim_supplier` | 365 / 1 / 12 / 12 / 5 | Calendar, venue, menu, staff, suppliers |
| `fact_sales` | 4,380 | Units, gross and net revenue, and discount per product per day |
| `fact_labour` | 1,095 | Breakfast, lunch and dinner shifts: hours and cost |
| `fact_purchases` | 910 | Purchase-order lines: quantity, unit cost, value |
| `fact_inventory` | 4,380 | Daily stock movement per product, including waste and count variance |
| `kpi_target` | 3 | Labour 32%, purchasing 32%, prime cost 65% |
| `business_events` | 4 | The rota changes and supplier price rises |

Every column, view and metric formula is in **[docs/data_dictionary.md](docs/data_dictionary.md)**.

---

## How the data is generated

[`sql/05_generate_facts.sql`](sql/05_generate_facts.sql) builds all 2025 facts in one transaction. It uses arithmetic patterns, not `random()`, so **every build produces exactly the same numbers**, and the figures in this README match the dashboard.

- **Sales:** base demand per product, a Friday and Saturday uplift, seasonality (quiet January; busy summer, November and December), occasional spike days, and 0–4% discounts.
- **Labour, in three simulated phases:** a flat 12-hour rota (Jan–Apr), *rota drift* adding 1.5 hours a day each month regardless of trade (May–Aug), and a *demand-led rota* from 1 September.
- **Purchasing:** 910 order lines; supplier prices step up 5% in July and 10% in October, and each supplier has its own price level.
- **Inventory:** each day's opening stock is the previous day's closing stock. Closing = opening + received − sold − waste, and the stock count adds a small, recurring variance.

The first, simpler generator is kept in [`sql/archive/`](sql/archive/) for reference; it doesn't run.

---

## Project structure

```
.
├── docker-compose.yml           # db, metabase, reporter, ollama, assistant
├── .env.example                 # every setting, with safe local defaults
├── Makefile                     # up / dashboard / report / eval / load / reset …
├── sql/                         # runs in name order on first database start
│   ├── 01_schema.sql … 04_additional_views.sql
│   ├── 05_generate_facts.sql    # 2025 facts, including the rota phases
│   ├── 06_reporting_views.sql   # v_daily_pnl, v_product_daily, v_product_unit_cost
│   ├── 07_targets_and_events.sql# kpi_target, business_events, v_labour_vs_target
│   ├── 08_readonly_role.sh      # hospitality_ro: SELECT-only, 10 s timeout
│   └── archive/                 # first version of the generator (not run)
├── metabase/
│   ├── dashboard_spec.py        # dashboard as code: 6 tabs, 54 cards
│   └── provision_dashboard.py   # builds it through the Metabase API
├── reporting/                   # weekly report + scheduler (reporter service)
├── assistant/                   # LLM assistant: API, SQL guard, answer check, eval, web page
├── reports/output/              # generated weekly reports (git-ignored)
├── static_site/                 # GitHub Pages build: precomputed dashboard, reports, recorded answers
├── hf_space/                    # Hugging Face Space: one-container live demo + push script
├── .github/workflows/           # publish to GitHub Pages; sync the Space
├── deploy/                      # own server: Caddy, compose override, bootstrap script, landing page
└── docs/                        # data dictionary, dashboard and deploy guides, screenshots
```

---

## Limitations

- **The data is synthetic.** The rota phases, over-ordering and supplier price gaps come from the generator's rules, not from a real venue. With purchasing at about twice the units sold, prime cost is above 100%; a healthy restaurant runs at about 55–65%.
- **One employee is recorded per shift**, and **sales aren't recorded by shift**, so the breakfast shift (£16.7k of labour) can't be judged on its own sales.
- **The assistant uses a small local model.** It's accurate on the evaluation set, but it can misread an unusual question. The SQL is always shown so answers can be checked.

## Roadmap

- Generate purchase orders from demand and target stock levels, and compare prime cost before and after.
- Record sales by shift and generate multi-person rotas.
- Add more venues and a store filter.
- Run the data-quality checks and `make eval` in CI.

---

*Built with PostgreSQL 16, Metabase, FastAPI and Ollama. All data is synthetic.*
