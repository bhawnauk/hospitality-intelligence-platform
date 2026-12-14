# Deploying the live demo

There are two ways to put the project online:

- **[Option A: free](#option-a-free-github-pages--hugging-face-space).** A static site on GitHub Pages plus a live Hugging Face Space. It costs nothing, and GitHub Actions keep both up to date.
- **[Option B: your own server](#option-b-your-own-server).** One VPS runs everything behind Caddy, with the bigger 7B model and no sleeping.

---

# Option A: free (GitHub Pages + Hugging Face Space)

| | What visitors get | Notes |
|---|---|---|
| **GitHub Pages** `https://YOU.github.io/REPO/` | The dashboard with every tab and period, all 51 weekly reports, recorded assistant answers | Always on. The data is computed once per build, so the dashboard isn't live Metabase |
| **Hugging Face Space** `https://YOU-SPACE.hf.space` | The real Metabase dashboard (`/dashboard/`), the assistant answering new questions (`/ask/`), weekly reports | Free CPU tier: sleeps after 48 hours idle and wakes in about three minutes. Answers take up to a minute. Uses `qwen2.5-coder:3b` (17/20) |

The static site links to the Space, so visitors always get the fast version first.

## A1. GitHub Pages

1. Push the repository to GitHub.
2. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
3. Run the **Publish demo site** workflow (Actions tab), or push to `main`.

[`.github/workflows/pages.yml`](../.github/workflows/pages.yml) starts Postgres 16, runs `sql/`, then runs [`static_site/build.py`](../static_site/build.py):

- **Dashboard.** Every card in `metabase/dashboard_spec.py` runs once per period (2025, each quarter, each month) and the results are saved as JSON. `dashboard.js` draws the same tabs, cards and layout with ECharts, so the static and Metabase versions always show the same numbers.
- **Reports.** Every complete week of 2025, plus an index.
- **Assistant.** The answers in [`assistant/recorded_examples.json`](../assistant/recorded_examples.json). These are real model output; refresh them with `make record` while the stack is running.

To preview locally: `make static`, then `python3 -m http.server -d _site 8080`.

## A2. Hugging Face Space

1. Create a free account at [huggingface.co](https://huggingface.co), then **New Space**: SDK **Docker**, template **Blank**, hardware **CPU basic (free)**, visibility **Public**.
2. Create a token with **write** access (Settings → Access Tokens).
3. Push the project to the Space:

   ```bash
   HF_TOKEN=hf_... hf_space/push.sh YOUR-USER/hospitality-intelligence
   ```

   Hugging Face builds the image (about ten minutes the first time). Follow it on the Space's **Logs** tab.
4. Optional, in the Space's **Settings → Variables and secrets**:
   - variable `REPO_URL`: link to your GitHub repo, shown on the landing page;
   - variable `OLLAMA_MODEL`: another model to bake in. `qwen2.5-coder:7b` scores 20/20 but takes about twice as long per answer;
   - secret `MB_ADMIN_PASSWORD`: lets you sign in to Metabase as `admin@example.com`. Without it the admin password is random and unknown, so nobody can change the demo.

**How it works.** [`hf_space/Dockerfile`](../hf_space/Dockerfile) builds one image with Postgres 16, Java 21 and Metabase, Ollama (CPU libraries only) with the model already downloaded, the Python services and Caddy. On every start, [`hf_space/start.sh`](../hf_space/start.sh):

1. Serves the landing page straight away.
2. Creates the database from `sql/`, with random passwords.
3. Starts Ollama, the assistant and Metabase.
4. Builds the weekly reports and the dashboard, and points `/dashboard/` at the new public link.
5. Asks the assistant one question, so its instructions are already cached when the first visitor arrives.

Storage on the free tier is temporary, which is fine here: everything is rebuilt from the repository. Caddy is the only thing listening on port 7860:

| Path | Goes to |
|---|---|
| `/` | Landing page |
| `/dashboard/` | Redirect to the public Metabase dashboard (a "starting" page until it's ready) |
| `/ask/` | The assistant |
| `/reports/` | Weekly reports |
| everything else | Metabase |

To test the image locally with the free tier's limits:

```bash
docker build -f hf_space/Dockerfile -t hospitality-space .
docker run --rm --cpus=2 --memory=16g -p 7860:7860 hospitality-space
```

## A3. Connect them

1. In the GitHub repo, **Settings → Secrets and variables → Actions**:
   - **Variables:** `LIVE_DEMO_URL` = `https://YOU-SPACE.hf.space` (adds "Open the live Metabase version" links to the static site), and `HF_SPACE` = `YOUR-USER/hospitality-intelligence`;
   - **Secrets:** `HF_TOKEN` = your write token.
2. Re-run **Publish demo site**. From now on every push to `main` rebuilds the static site, and [`space.yml`](../.github/workflows/space.yml) re-publishes the Space when the code it uses changes.
3. Replace the `YOUR-USER` links at the top of the README.

---

# Option B: your own server

One server runs everything: Postgres, Metabase, the weekly report, the language model and the assistant, behind **Caddy** with automatic HTTPS.

![Landing page](images/landing.png)

## What visitors get

| URL | What |
|---|---|
| `https://DOMAIN` | Landing page linking to everything below |
| `https://dashboard.DOMAIN/public/dashboard/…` | The dashboard as a **public, read-only** link; no login needed |
| `https://ask.DOMAIN` | The plain-English assistant (20 questions per visitor per hour) |
| `https://DOMAIN/reports/` | Archive of weekly reports |

Only ports 22, 80 and 443 are open. Postgres, Metabase and the assistant listen on `127.0.0.1` and are reached only through Caddy; Ollama isn't published at all. The Metabase admin pages are at `https://dashboard.DOMAIN` behind the admin login.

## 1. Get a server

Any Ubuntu 22.04/24.04 (or Debian 12) VPS with **4+ vCPUs** works. Memory decides the model:

| RAM | Model chosen | Assistant accuracy (`make eval`) |
|---|---|---|
| 16 GB | `qwen2.5-coder:7b` | 20/20 |
| 8 GB | `qwen2.5-coder:3b` (a 4 GB swap file is added) | 17/20 |

Hetzner, DigitalOcean, Linode/Akamai, OVH and Vultr all offer suitable servers; check current prices. Add your SSH key when you create the server.

## 2. Deploy

From your machine, in the project folder:

```bash
make deploy HOST=root@203.0.113.5
```

This copies the project to `/opt/hospitality` (your local `.env` and backups are not copied) and runs [`deploy/bootstrap.sh`](../deploy/bootstrap.sh) on the server. The script:

1. Installs Docker, and adds swap on servers with less than 16 GB.
2. Creates `.env` with **random passwords** and picks the model for the server's memory.
3. Opens only SSH, HTTP and HTTPS in the firewall (`ufw`).
4. Starts everything, including Caddy.
5. Brings the database up to date and creates the read-only role.
6. Creates the Metabase admin account, builds the dashboard and checks all 54 cards.
7. Creates the public dashboard link and writes it into the landing page.

When it finishes it prints the URLs. The model downloads in the background on first start (2–5 GB, a few minutes); the assistant page shows its progress.

**Hostnames.** With no domain, the script uses `203-0-113-5.sslip.io`, a free service that resolves to the IP inside the name, so HTTPS works with no DNS setup. To use your own domain, create three DNS **A records** pointing at the server (`demo.example.com`, `dashboard.demo.example.com`, `ask.demo.example.com`) and deploy with:

```bash
make deploy HOST=root@203.0.113.5 DOMAIN=demo.example.com REPO_URL=https://github.com/you/hospitality-intelligence-platform
```

`DOMAIN` and `REPO_URL` apply on the first deploy. To change them later, edit `/opt/hospitality/.env` on the server and run the script again.

## Updating

Run `make deploy HOST=…` again. It keeps the server's `.env`, data and Metabase settings, rebuilds what changed, re-applies the SQL and rebuilds the dashboard at the same public link.

## Running it on the server

```bash
ssh root@203.0.113.5
cd /opt/hospitality
alias dc='docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml'
dc ps                          # status
dc logs -f assistant           # watch the model download / questions
dc exec assistant python evaluate.py      # accuracy check
dc run --rm reporter python weekly_report.py --week-ending 2025-08-31
```

Admin credentials are in `/opt/hospitality/.env` (`MB_EMAIL`, `MB_PASSWORD`), readable only by root.

## Email delivery of reports (optional)

Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `REPORT_FROM` and `REPORT_TO` in the server's `.env`, then run `dc up -d reporter`. Without SMTP, reports are only published at `/reports/`.

## Costs and safety notes

- **Public LLM endpoint:** the assistant is rate-limited per IP (`ASSISTANT_RATE_LIMIT`) and answers one question at a time, so a burst of traffic queues rather than overloading the server. Its database login is read-only with a 10 s timeout.
- **Public dashboard:** the public link is read-only and shows only this dashboard. To revoke it, turn off public sharing in Metabase admin settings.
- **Backups:** everything can be rebuilt from the repo, because the data is generated. Only the Metabase settings volume (`metabase_data`) holds state you might want to back up.
