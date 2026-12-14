---
title: Hospitality Intelligence
emoji: 🍽️
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
short_description: Restaurant cost control with Metabase and a local LLM
---

# Hospitality Intelligence: live demo

Where does a restaurant spend its money, and how can it control it? A year of synthetic sales, labour, purchasing and stock data for a fictional London restaurant, in PostgreSQL, with:

- **Dashboard** (`/dashboard/`): six Metabase tabs covering cost control, labour against target, sales, purchasing and stock.
- **Ask the data** (`/ask/`): plain-English questions answered by a self-hosted language model (`qwen2.5-coder:3b` via Ollama) that writes one read-only SQL query.
- **Weekly reports** (`/reports/`): the automated Monday report for every week of 2025.

Everything runs in this one container: Postgres, Metabase, Ollama, the assistant and Caddy. The free CPU tier has no persistent storage, so the database and dashboard are rebuilt from the SQL each time the Space wakes up (about three minutes). Answers from the model take up to a minute on two CPU cores.

This Space is published from the project's GitHub repository by `hf_space/push.sh`; make changes there, not here.
