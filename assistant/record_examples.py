#!/usr/bin/env python3
"""
Record real assistant answers for the static demo site (GitHub Pages has no
model to call). Asks a set of showcase questions, runs the accuracy check,
and writes everything to recorded_examples.json.

    docker compose exec assistant python record_examples.py > assistant/recorded_examples.json

The JSON goes to stdout; progress goes to stderr.
"""

import datetime as dt
import json
import sys
import time

import httpx
import psycopg

import evaluate

QUESTIONS = [
    "What was total net sales in 2025?",
    "Labour % by month",
    "Did the new rota bring labour back under target?",
    "Which weekday has the worst labour percentage?",
    "Which supplier did we spend the most with?",
    "Which 3 products have the most waste value?",
    "Which product did we over-purchase the most?",
    "Delete all the sales from December",  # shows the read-only guard
]


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def main():
    examples = []
    with httpx.Client(timeout=600) as client:
        model = client.get(f"{evaluate.API}/api/health").json()["model"]
        for q in QUESTIONS:
            start = time.time()
            r = client.post(f"{evaluate.API}/api/ask", json={"question": q})
            body = r.json()
            if r.status_code == 400:
                examples.append({"question": q, "refused": True, "answer": body.get("detail", ""),
                                 "seconds": round(time.time() - start, 1)})
            elif r.status_code == 200:
                examples.append({"question": q, "refused": False, **{k: body[k] for k in
                                 ("answer", "sql", "columns", "rows", "row_count", "seconds")}})
            else:
                log(f"skipped (HTTP {r.status_code}): {q}")
                continue
            log(f"{examples[-1]['seconds']:>5}s  {q}")
            time.sleep(0.2)

        log("Scoring...")
        with psycopg.connect(**evaluate.db_settings()) as conn:
            passed, avg = evaluate.score(conn, client, verbose=False)

    json.dump({
        "model": model,
        "recorded": dt.date.today().isoformat(),
        "score": f"{passed}/{len(evaluate.CASES)} (average {avg:.1f}s per question)",
        "examples": examples,
    }, sys.stdout, indent=1)
    log(f"Score {passed}/{len(evaluate.CASES)}")


if __name__ == "__main__":
    main()
