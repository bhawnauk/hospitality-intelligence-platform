#!/usr/bin/env python3
"""
Weekly cost-control report for The London Table.

Builds an HTML report for one trading week (Monday to Sunday): headline KPIs
against the previous week and against target, labour by day, exceptions that
need attention, and business events. It saves the report to REPORT_OUTPUT_DIR
and, if SMTP is configured, emails it.

    python weekly_report.py                         # latest complete week with data
    python weekly_report.py --week-ending 2025-08-31
    python weekly_report.py --no-email

Connection settings come from the environment (see .env.example):
    REPORT_DB_HOST, REPORT_DB_PORT, POSTGRES_DB,
    READONLY_DB_USER, READONLY_DB_PASSWORD
Email (optional): SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD,
    SMTP_STARTTLS, REPORT_FROM, REPORT_TO (comma-separated)
"""

import argparse
import datetime as dt
import html
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

import psycopg

LABOUR_ALERT_MARGIN = 0.05  # flag days more than 5 points over the labour target


# ----------------------------------------------------------------------
# Data access
# ----------------------------------------------------------------------
def connect():
    return psycopg.connect(
        host=os.environ.get("REPORT_DB_HOST", "localhost"),
        port=int(os.environ.get("REPORT_DB_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "hospitality"),
        user=os.environ.get("READONLY_DB_USER", "hospitality_ro"),
        password=os.environ.get("READONLY_DB_PASSWORD", "hospitality_ro_dev_password"),
        options="-c search_path=hospitality,public",
    )


def rows(conn, sql, params=()):
    with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def one(conn, sql, params=()):
    result = rows(conn, sql, params)
    return result[0] if result else {}


def pick_week(conn, week_ending=None):
    """Return (monday, sunday) of the week to report on."""
    if week_ending:
        sunday = week_ending
    else:
        today = dt.date.today()
        sunday = today - dt.timedelta(days=today.isoweekday())  # last Sunday
        latest = one(conn, "SELECT MAX(date_key) AS d FROM v_daily_pnl")["d"]
        if latest is None:
            raise SystemExit("No trading data found.")
        if sunday > latest:
            # Demo data ends in the past: use the last complete week in the data.
            sunday = latest - dt.timedelta(days=latest.isoweekday() % 7)
    if sunday.isoweekday() != 7:
        raise SystemExit(f"--week-ending must be a Sunday, got {sunday:%A %d %b %Y}")
    return sunday - dt.timedelta(days=6), sunday


def targets(conn, on_date):
    result = rows(
        conn,
        """
        SELECT DISTINCT ON (kpi_name) kpi_name, target_value
        FROM kpi_target
        WHERE effective_from <= %s
        ORDER BY kpi_name, effective_from DESC
        """,
        (on_date,),
    )
    return {r["kpi_name"]: float(r["target_value"]) for r in result}


def week_kpis(conn, start, end):
    r = one(
        conn,
        """
        SELECT SUM(net_revenue)       AS net_sales,
               SUM(labour_cost)       AS labour_cost,
               SUM(labour_hours)      AS labour_hours,
               SUM(purchasing_spend)  AS purchasing,
               SUM(waste_value)       AS waste_value,
               COUNT(*)               AS days
        FROM v_daily_pnl
        WHERE date_key BETWEEN %s AND %s
        """,
        (start, end),
    )
    k = {key: float(v or 0) for key, v in r.items()}
    sales = k["net_sales"] or None
    k["labour_pct"] = k["labour_cost"] / sales if sales else None
    k["purchasing_pct"] = k["purchasing"] / sales if sales else None
    k["prime_cost_pct"] = (k["labour_cost"] + k["purchasing"]) / sales if sales else None
    k["sales_per_hour"] = k["net_sales"] / k["labour_hours"] if k["labour_hours"] else None
    return k


def daily_labour(conn, start, end):
    return rows(
        conn,
        """
        SELECT date_key, day_name, net_revenue, labour_hours, labour_cost,
               labour_cost / NULLIF(net_revenue, 0) AS labour_pct,
               labour_target_pct, rota_phase
        FROM v_labour_vs_target
        WHERE date_key BETWEEN %s AND %s
        ORDER BY date_key
        """,
        (start, end),
    )


def over_purchasing(conn, start, end, limit=3):
    return rows(
        conn,
        """
        SELECT uc.product_name,
               SUM(i.received_stock - i.units_sold - i.waste_units) AS excess_units,
               SUM((i.received_stock - i.units_sold - i.waste_units) * uc.avg_unit_cost)
                   AS excess_value
        FROM fact_inventory i
        JOIN v_product_unit_cost uc ON uc.product_key = i.product_key
        WHERE i.date_key BETWEEN %s AND %s
        GROUP BY uc.product_name
        HAVING SUM(i.received_stock - i.units_sold - i.waste_units) > 0
        ORDER BY excess_value DESC
        LIMIT %s
        """,
        (start, end, limit),
    )


def supplier_premium(conn, start, end):
    r = one(
        conn,
        """
        WITH lines AS (
            SELECT product_key, DATE_TRUNC('month', date_key) AS month,
                   unit_cost, quantity_purchased AS qty
            FROM fact_purchases
            WHERE date_key BETWEEN %s AND %s
        ),
        best AS (
            -- cheapest price for each product across the whole month
            SELECT product_key, DATE_TRUNC('month', date_key) AS month,
                   MIN(unit_cost) AS best_cost
            FROM fact_purchases
            GROUP BY 1, 2
        )
        SELECT SUM(l.qty * (l.unit_cost - b.best_cost)) AS premium
        FROM lines l
        JOIN best b ON b.product_key = l.product_key AND b.month = l.month
        """,
        (start, end),
    )
    return float(r.get("premium") or 0)


def events(conn, start, end):
    return rows(
        conn,
        """
        SELECT event_date, event_name, description
        FROM business_events
        WHERE event_date BETWEEN %s AND %s
        ORDER BY event_date
        """,
        (start, end),
    )


# ----------------------------------------------------------------------
# Formatting
# ----------------------------------------------------------------------
def money(v):
    return "–" if v is None else f"£{v:,.0f}"


def pct(v):
    return "–" if v is None else f"{v * 100:.1f}%"


def change(cur, prev, is_pct=False):
    if cur is None or prev is None or (not is_pct and prev == 0):
        return "–"
    if is_pct:
        d = (cur - prev) * 100
        return f"{d:+.1f} pts"
    return f"{(cur - prev) / prev * 100:+.1f}%"


# House style shared with the demo site: navy ink, brass accents, warm paper.
# Inline styles and Georgia keep it intact in email clients.
GREEN, RED, GREY = "#1e6b45", "#9b2c2c", "#6b655c"
INK, BRASS, RULE, PAPER, CARD = "#14213d", "#a87b2c", "#e2dacb", "#f6f2ea", "#fffdf8"
SERIF = "Georgia,'Times New Roman',serif"
SANS = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"
H2 = (f'style="font-family:{SERIF};font-weight:normal;font-size:19px;color:{INK};'
      f'margin:28px 0 10px;padding-top:12px;border-top:1px solid {INK}"')


def status(value, target):
    if value is None or target is None:
        return f'<span style="color:{GREY}">–</span>'
    if value <= target:
        return f'<span style="color:{GREEN};font-weight:600">On target</span>'
    return f'<span style="color:{RED};font-weight:600">{(value - target) * 100:+.1f} pts over</span>'


TABLE = 'style="border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums"'
TH = (f'style="text-align:left;padding:7px 8px;border-bottom:1px solid {INK};color:{GREY};font-weight:600;'
      'font-size:10.5px;letter-spacing:.1em;text-transform:uppercase"')
THR = TH.replace('text-align:left', 'text-align:right')
TD = 'style="padding:7px 8px;border-bottom:1px solid #eee8dc"'
TDR = 'style="padding:7px 8px;border-bottom:1px solid #eee8dc;text-align:right"'


def bar(value, target, scale=0.6):
    """A small inline bar for labour %, with the target marked."""
    if value is None:
        return ""
    width = min(value / scale, 1) * 100
    mark = min(target / scale, 1) * 100
    colour = GREEN if value <= target else RED
    return (
        '<div style="position:relative;height:8px;background:#ece5d8;width:160px">'
        f'<div style="height:8px;width:{width:.0f}%;background:{colour}"></div>'
        f'<div style="position:absolute;top:-4px;left:{mark:.0f}%;width:2px;height:16px;background:{INK}"></div>'
        "</div>"
    )


def build_report(conn, start, end):
    prev_start, prev_end = start - dt.timedelta(days=7), end - dt.timedelta(days=7)
    t = targets(conn, end)
    cur, prev = week_kpis(conn, start, end), week_kpis(conn, prev_start, prev_end)
    days = daily_labour(conn, start, end)
    excess = over_purchasing(conn, start, end)
    premium = supplier_premium(conn, start, end)
    evts = events(conn, start, end)

    # --- headline KPI table -------------------------------------------------
    kpi_rows = [
        ("Net sales", money(cur["net_sales"]), money(prev["net_sales"]),
         change(cur["net_sales"], prev["net_sales"]), "", ""),
        ("Labour cost", money(cur["labour_cost"]), money(prev["labour_cost"]),
         change(cur["labour_cost"], prev["labour_cost"]), "", ""),
        ("Labour % of sales", pct(cur["labour_pct"]), pct(prev["labour_pct"]),
         change(cur["labour_pct"], prev["labour_pct"], True),
         pct(t.get("labour_pct")), status(cur["labour_pct"], t.get("labour_pct"))),
        ("Purchasing spend", money(cur["purchasing"]), money(prev["purchasing"]),
         change(cur["purchasing"], prev["purchasing"]), "", ""),
        ("Purchasing % of sales", pct(cur["purchasing_pct"]), pct(prev["purchasing_pct"]),
         change(cur["purchasing_pct"], prev["purchasing_pct"], True),
         pct(t.get("purchasing_pct")), status(cur["purchasing_pct"], t.get("purchasing_pct"))),
        ("Prime cost %", pct(cur["prime_cost_pct"]), pct(prev["prime_cost_pct"]),
         change(cur["prime_cost_pct"], prev["prime_cost_pct"], True),
         pct(t.get("prime_cost_pct")), status(cur["prime_cost_pct"], t.get("prime_cost_pct"))),
        ("Waste value", money(cur["waste_value"]), money(prev["waste_value"]),
         change(cur["waste_value"], prev["waste_value"]), "", ""),
        ("Net sales per labour hour",
         "–" if cur["sales_per_hour"] is None else f"£{cur['sales_per_hour']:.2f}",
         "–" if prev["sales_per_hour"] is None else f"£{prev['sales_per_hour']:.2f}",
         change(cur["sales_per_hour"], prev["sales_per_hour"]), "", ""),
    ]
    kpi_html = "".join(
        f"<tr><td {TD}>{n}</td><td {TDR}><b>{c}</b></td><td {TDR}>{p}</td>"
        f"<td {TDR}>{ch}</td><td {TDR}>{tg}</td><td {TD}>{st}</td></tr>"
        for n, c, p, ch, tg, st in kpi_rows
    )

    # --- exceptions -----------------------------------------------------------
    alerts = []
    lt = t.get("labour_pct")
    over_days = [
        d for d in days
        if d["labour_pct"] is not None and lt is not None
        and float(d["labour_pct"]) > lt + LABOUR_ALERT_MARGIN
    ]
    if over_days:
        names = ", ".join(f"{d['day_name'][:3]} {pct(float(d['labour_pct']))}" for d in over_days)
        overspend = sum(float(d["labour_cost"]) - float(d["net_revenue"]) * lt for d in over_days)
        alerts.append(
            f"<b>Labour over target on {len(over_days)} day(s)</b>: {names}. "
            f"Cost above the {pct(lt)} target on those days: <b>{money(overspend)}</b>. "
            "Check the rota against expected trade for those days."
        )
    if excess:
        items = ", ".join(
            f"{html.escape(e['product_name'])} ({float(e['excess_units']):,.0f} units, "
            f"{money(float(e['excess_value']))})" for e in excess
        )
        total = sum(float(e["excess_value"]) for e in excess)
        alerts.append(
            f"<b>Stock bought beyond what was used</b>: {items}. "
            f"<b>{money(total)}</b> tied up in surplus stock. Reduce the next orders."
        )
    if premium > 1:
        alerts.append(
            f"<b>{money(premium)} paid above the cheapest supplier</b> for the same "
            "products this week. Switch volume to the cheapest supplier where quality allows."
        )
    alerts_html = (
        "".join(f'<li style="margin-bottom:8px">{a}</li>' for a in alerts)
        or "<li>No exceptions this week.</li>"
    )

    # --- labour by day --------------------------------------------------------
    day_html = "".join(
        f"<tr><td {TD}>{d['day_name'][:3]} {d['date_key']:%d %b}</td>"
        f"<td {TDR}>{money(float(d['net_revenue']))}</td>"
        f"<td {TDR}>{float(d['labour_hours']):.1f}</td>"
        f"<td {TDR}>{money(float(d['labour_cost']))}</td>"
        f"<td {TDR}>{pct(None if d['labour_pct'] is None else float(d['labour_pct']))}</td>"
        f"<td {TD}>{bar(None if d['labour_pct'] is None else float(d['labour_pct']), float(d['labour_target_pct']))}</td></tr>"
        for d in days
    )
    phase = days[-1]["rota_phase"].split(". ", 1)[-1] if days else "–"

    events_html = (
        "".join(
            f"<li><b>{e['event_date']:%a %d %b}</b>: {html.escape(e['event_name'])}. "
            f"{html.escape(e['description'] or '')}</li>"
            for e in evts
        )
        or "<li>None recorded.</li>"
    )

    generated = dt.datetime.now().strftime("%d %b %Y %H:%M")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Weekly cost report – week ending {end:%d %b %Y}</title></head>
<body style="margin:0;background:{PAPER};font-family:{SANS};color:#2b2b2b">
<div style="max-width:760px;margin:0 auto;padding:28px 20px">
<div style="background:{INK};border-bottom:3px solid {BRASS};padding:18px 28px">
  <div style="font-family:{SERIF};font-size:18px;color:#ffffff">The London Table</div>
  <div style="font-size:10px;letter-spacing:.16em;text-transform:uppercase;color:#c9b993;margin-top:4px">Weekly cost report</div>
</div>
<div style="background:{CARD};border:1px solid {RULE};border-top:0;padding:26px 28px 28px">
  <h1 style="font-family:{SERIF};font-weight:normal;margin:0 0 6px;font-size:28px;color:{INK}">Week of {start:%d %b} – {end:%d %b %Y}</h1>
  <div style="color:{GREY};font-size:13px">
    Compared with the previous week ({prev_start:%d %b} – {prev_end:%d %b}). Rota in force: <b style="color:{INK}">{phase}</b>.
  </div>

  <h2 {H2}>Needs attention</h2>
  <ul style="padding-left:20px;margin:0;font-size:14px;line-height:1.6">{alerts_html}</ul>

  <h2 {H2}>Headline figures</h2>
  <table {TABLE}>
    <tr><th {TH}>Metric</th><th {THR}>This week</th><th {THR}>Last week</th>
        <th {THR}>Change</th><th {THR}>Target</th><th {TH}>Status</th></tr>
    {kpi_html}
  </table>

  <h2 {H2}>Labour by day</h2>
  <table {TABLE}>
    <tr><th {TH}>Day</th><th {THR}>Net sales</th><th {THR}>Hours</th>
        <th {THR}>Labour cost</th><th {THR}>Labour %</th><th {TH}>vs target ({pct(lt)})</th></tr>
    {day_html}
  </table>

  <h2 {H2}>Events this week</h2>
  <ul style="padding-left:20px;margin:0;font-size:14px;line-height:1.6">{events_html}</ul>
</div>
<div style="color:{GREY};font-size:11px;letter-spacing:.06em;text-align:center;margin-top:14px">
  Generated automatically on {generated} by reporting/weekly_report.py · synthetic demo data
</div>
</div></body></html>"""


# ----------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------
def save(report, end):
    out_dir = Path(os.environ.get("REPORT_OUTPUT_DIR", "reports/output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"weekly_report_{end:%Y-%m-%d}.html"
    path.write_text(report, encoding="utf-8")
    return path


def email(report, start, end):
    host = os.environ.get("SMTP_HOST")
    recipients = [r.strip() for r in os.environ.get("REPORT_TO", "").split(",") if r.strip()]
    if not host or not recipients:
        return False
    msg = EmailMessage()
    msg["Subject"] = f"Weekly cost report: {start:%d %b} – {end:%d %b %Y}"
    msg["From"] = os.environ.get("REPORT_FROM", "reports@localhost")
    msg["To"] = ", ".join(recipients)
    msg.set_content("This report is HTML; open it in an HTML-capable mail client.")
    msg.add_alternative(report, subtype="html")
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=30) as smtp:
        if os.environ.get("SMTP_STARTTLS", "true").lower() == "true":
            smtp.starttls()
        if os.environ.get("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
        smtp.send_message(msg)
    return True


def run(week_ending=None, send_email=True):
    with connect() as conn:
        start, end = pick_week(conn, week_ending)
        report = build_report(conn, start, end)
    path = save(report, end)
    print(f"Saved {path}")
    if send_email and email(report, start, end):
        print(f"Emailed to {os.environ.get('REPORT_TO')}")
    return path


def main():
    parser = argparse.ArgumentParser(description="Build the weekly cost-control report.")
    parser.add_argument("--week-ending", type=dt.date.fromisoformat,
                        help="Sunday that ends the week (default: latest complete week)")
    parser.add_argument("--no-email", action="store_true", help="save only, don't email")
    args = parser.parse_args()
    run(args.week_ending, send_email=not args.no_email)


if __name__ == "__main__":
    main()
