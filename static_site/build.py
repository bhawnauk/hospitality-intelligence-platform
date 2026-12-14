#!/usr/bin/env python3
"""
Build the static demo site (GitHub Pages) from the warehouse.

The dashboard is not re-implemented: every card in metabase/dashboard_spec.py
is run against Postgres once per period the static filter offers (2025, each
quarter, each month), and the results are written as JSON. A small page
(dashboard.js) draws the same tabs, cards and layout from that JSON.

Also builds every weekly report of 2025 and the recorded assistant answers.

    python static_site/build.py --out _site
Connection: PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD (libpq defaults).
"""

import argparse
import calendar
import datetime as dt
import decimal
import json
import os
import shutil
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "metabase"))
sys.path.insert(0, str(ROOT / "reporting"))

import dashboard_spec  # noqa: E402
import weekly_report  # noqa: E402

YEAR = 2025


def periods():
    out = [("2025", "Full year 2025", dt.date(YEAR, 1, 1), dt.date(YEAR, 12, 31))]
    for q in range(4):
        start = dt.date(YEAR, q * 3 + 1, 1)
        end_month = q * 3 + 3
        end = dt.date(YEAR, end_month, calendar.monthrange(YEAR, end_month)[1])
        out.append((f"Q{q + 1}", f"Q{q + 1} 2025", start, end))
    for m in range(1, 13):
        start = dt.date(YEAR, m, 1)
        end = dt.date(YEAR, m, calendar.monthrange(YEAR, m)[1])
        out.append((f"{YEAR}-{m:02d}", start.strftime("%B %Y"), start, end))
    return out


def plain(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


def spec_json():
    tabs = []
    card_no = 0
    for tab in dashboard_spec.TABS:
        items = []
        for item in tab["items"]:
            entry = {k: item[k] for k in ("type", "row", "col", "w", "h")}
            if item["type"] in ("heading", "text"):
                entry["text"] = item["text"]
            else:
                card_no += 1
                entry.update(
                    id=f"c{card_no}",
                    title=item["title"],
                    display=item["display"],
                    viz=item.get("viz", {}),
                    description=item.get("description"),
                )
            items.append(entry)
        tabs.append({"name": tab["name"], "items": items})
    return tabs


def card_sql():
    """Card id -> SQL, numbered in the same order as spec_json()."""
    out, n = {}, 0
    for tab in dashboard_spec.TABS:
        for item in tab["items"]:
            if item["type"] not in ("heading", "text"):
                n += 1
                out[f"c{n}"] = item["sql"]
    return out


def build_dashboard_data(conn, out):
    data_dir = out / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    sqls = card_sql()
    for key, label, start, end in periods():
        condition = f"dim_date.date_key BETWEEN DATE '{start}' AND DATE '{end}'"
        results = {}
        for cid, sql in sqls.items():
            with conn.cursor() as cur:
                cur.execute(sql.replace("{{period}}", condition))
                results[cid] = {
                    "cols": [c.name for c in cur.description],
                    "rows": [[plain(v) for v in r] for r in cur.fetchall()],
                }
        (data_dir / f"{key}.json").write_text(json.dumps(results, separators=(",", ":")))
    meta = {
        "title": dashboard_spec.DASHBOARD_NAME,
        "description": dashboard_spec.DASHBOARD_DESCRIPTION,
        "periods": [{"key": k, "label": l} for k, l, _, _ in periods()],
        "tabs": spec_json(),
        "built": dt.date.today().isoformat(),
    }
    (data_dir / "dashboard.json").write_text(json.dumps(meta, separators=(",", ":")))
    print(f"Dashboard: {len(sqls)} cards × {len(periods())} periods")


def build_reports(conn, out):
    rep_dir = out / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    first = dt.date(YEAR, 1, 1)
    sunday = first + dt.timedelta(days=(6 - first.weekday()) % 7)
    links = []
    while sunday <= dt.date(YEAR, 12, 31):
        monday = sunday - dt.timedelta(days=6)
        if monday >= first:
            html = weekly_report.build_report(conn, monday, sunday)
            name = f"weekly_report_{sunday:%Y-%m-%d}.html"
            (rep_dir / name).write_text(html, encoding="utf-8")
            k = weekly_report.week_kpis(conn, monday, sunday)
            links.append((sunday, monday, name, k))
        sunday += dt.timedelta(days=7)

    rows = "".join(
        f'<tr><td><a href="{name}">{mon:%d %b} – {sun:%d %b %Y}</a></td>'
        f'<td class="n">£{k["net_sales"]:,.0f}</td>'
        f'<td class="n {"bad" if (k["labour_pct"] or 0) > 0.32 else "good"}">{(k["labour_pct"] or 0) * 100:.1f}%</td>'
        f'<td class="n">{(k["prime_cost_pct"] or 0) * 100:.1f}%</td></tr>'
        for sun, mon, name, k in reversed(links)
    )
    (rep_dir / "index.html").write_text(
        (Path(__file__).parent / "templates" / "reports_index.html")
        .read_text()
        .replace("{{rows}}", rows)
        .replace("{{count}}", str(len(links))),
        encoding="utf-8",
    )
    print(f"Reports: {len(links)} weeks")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default="_site")
    args = parser.parse_args()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(Path(__file__).parent / "public", out)
    shutil.copytree(ROOT / "docs" / "images", out / "images")

    examples = ROOT / "assistant" / "recorded_examples.json"
    live = os.environ.get("LIVE_DEMO_URL", "").rstrip("/")
    links = {
        "live_dashboard": f"{live}/dashboard" if live else "",
        "live_assistant": f"{live}/ask/" if live else "",
        "repo": os.environ.get("REPO_URL", ""),
    }

    with psycopg.connect(options="-c search_path=hospitality,public") as conn:
        build_dashboard_data(conn, out)
        build_reports(conn, out)

    if examples.exists():
        shutil.copy(examples, out / "data" / "assistant_examples.json")
    (out / "data" / "links.json").write_text(json.dumps(links))
    (out / ".nojekyll").write_text("")
    print(f"Site written to {out}/")


if __name__ == "__main__":
    main()
