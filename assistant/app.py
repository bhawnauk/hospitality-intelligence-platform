"""
Plain-English data assistant for the hospitality warehouse.

POST /api/ask {"question": "..."} returns
    {"answer", "sql", "columns", "rows", "row_count", "seconds"}

A self-hosted model served by Ollama writes the SQL and the answer; no data
leaves the machine. Queries run as the read-only database role.
"""

import asyncio
import datetime as dt
import decimal
import os
import time
from collections import defaultdict, deque
from pathlib import Path

import httpx
import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import answer_check
import prompts
import sql_guard

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://ollama:11434")
MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:3b")
RATE_LIMIT = int(os.environ.get("ASSISTANT_RATE_LIMIT", "20"))  # questions per IP per hour
NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "4096"))  # context window; bounds memory use
DB = dict(
    host=os.environ.get("ASSISTANT_DB_HOST", "db"),
    port=int(os.environ.get("ASSISTANT_DB_PORT", "5432")),
    dbname=os.environ.get("POSTGRES_DB", "hospitality"),
    user=os.environ.get("READONLY_DB_USER", "hospitality_ro"),
    password=os.environ.get("READONLY_DB_PASSWORD", "hospitality_ro_dev_password"),
    options="-c search_path=hospitality,public -c statement_timeout=10000",
)

app = FastAPI(title="Hospitality data assistant")
model_lock = asyncio.Semaphore(1)  # one generation at a time on a small CPU box
recent = defaultdict(deque)
state = {"model_ready": False, "pull_status": "starting"}


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)


# ----------------------------------------------------------------------
# Model
# ----------------------------------------------------------------------
async def chat(messages, max_tokens=400):
    async with httpx.AsyncClient(timeout=180) as client:
        r = await client.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": MODEL,
                "messages": messages,
                "stream": False,
                "keep_alive": "30m",
                "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": NUM_CTX},
            },
        )
        r.raise_for_status()
        return r.json()["message"]["content"]


async def ensure_model():
    """Pull the model on first start (a few GB, so this can take minutes)."""
    async with httpx.AsyncClient(timeout=None) as client:
        for _ in range(60):
            try:
                tags = (await client.get(f"{OLLAMA_URL}/api/tags")).json()
                break
            except httpx.HTTPError:
                state["pull_status"] = "waiting for Ollama"
                await asyncio.sleep(5)
        else:
            state["pull_status"] = "Ollama unreachable"
            return
        names = {m["name"] for m in tags.get("models", [])}
        if MODEL not in names:
            state["pull_status"] = f"downloading {MODEL}"
            async with client.stream("POST", f"{OLLAMA_URL}/api/pull", json={"name": MODEL}) as r:
                async for _ in r.aiter_lines():
                    pass
        state["pull_status"] = "warming up"
        try:
            await chat([{"role": "user", "content": "Reply with OK."}], max_tokens=3)
        except httpx.HTTPError:
            pass
        state["model_ready"] = True
        state["pull_status"] = "ready"


@app.on_event("startup")
async def startup():
    asyncio.create_task(ensure_model())


# ----------------------------------------------------------------------
# Database
# ----------------------------------------------------------------------
def to_json(value):
    if isinstance(value, (decimal.Decimal, float)):
        return round(float(value), 2)
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return value


def run_query(sql):
    with psycopg.connect(**DB) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(sql)
            columns = [c.name for c in cur.description]
            rows = [[to_json(v) for v in row] for row in cur.fetchall()]
    return columns, rows


# ----------------------------------------------------------------------
# API
# ----------------------------------------------------------------------
def check_rate(ip):
    now = time.time()
    q = recent[ip]
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(429, "Question limit reached for this hour. Please try later.")
    q.append(now)


@app.get("/api/health")
async def health():
    return {"model": MODEL, "ready": state["model_ready"], "status": state["pull_status"]}


@app.post("/api/ask")
async def ask(body: Question, request: Request):
    if not state["model_ready"]:
        raise HTTPException(503, f"The model is not ready yet ({state['pull_status']}).")
    ip = request.headers.get("x-forwarded-for", request.client.host).split(",")[0].strip()
    check_rate(ip)
    question = body.question.strip()
    started = time.time()

    async with model_lock:
        sql, error = None, None
        for attempt in range(2):  # one retry with the database error fed back
            reply = await chat(prompts.sql_messages(question, error, sql))
            sql = sql_guard.extract_sql(reply)
            try:
                safe_sql = sql_guard.check(sql)
            except sql_guard.UnsafeSQL as exc:
                raise HTTPException(400, f"Refused to run that query: {exc}")
            try:
                columns, rows = await asyncio.to_thread(run_query, safe_sql)
                break
            except psycopg.Error as exc:
                error = str(exc).split("\n")[0]
                if attempt == 1:
                    raise HTTPException(
                        422, "Sorry, I couldn't turn that into a working query. Try rephrasing."
                    )

        grounded = True
        if columns == ["status"] and rows and rows[0][0] == "unanswerable":
            answer = "That question can't be answered from the sales, labour, purchasing and stock data."
            rows = []
        elif answer_check.empty(rows):
            answer = "No matching data was found."
        else:
            answer = (await chat(prompts.answer_messages(question, columns, rows, len(rows)), 200)).strip()
            if not answer_check.is_grounded(answer, question, columns, rows):
                grounded = False
                answer = answer_check.fallback(columns, rows)

    return {
        "answer": answer,
        "sql": sql,
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "answer_checked": grounded,
        "seconds": round(time.time() - started, 1),
    }


@app.get("/")
async def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")
