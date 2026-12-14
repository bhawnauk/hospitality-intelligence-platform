"""
Declarative definition of the "Hospitality Intelligence – 2025" dashboard.

Layout uses Metabase's 24-column grid: `row`/`col` are the top-left cell,
`w`/`h` the size. Every SQL card ends with `WHERE {{period}}` (plus optional
extra conditions) so the dashboard's Period filter applies to it. The
filter is a Metabase field filter on hospitality.dim_date.date_key, so each
query joins `hospitality.dim_date` without an alias.

Ratios are returned as fractions (0.25) and shown as percentages.
"""

import json

COLLECTION_NAME = "Hospitality Intelligence"
DASHBOARD_NAME = "Hospitality Intelligence – 2025"
DASHBOARD_DESCRIPTION = (
    "Where a restaurant spends its money and how to control it: sales, labour, "
    "purchasing and stock for The London Table, "
    "a fictional London restaurant (synthetic 2025 data). "
    "Built by metabase/provision_dashboard.py; changes made in the UI are "
    "overwritten the next time the script runs."
)
DEFAULT_PERIOD = "2025-01-01~2025-12-31"


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _key(col):
    return json.dumps(["name", col], separators=(",", ":"))


def fmt(money=(), pct=(), number=(), titles=None, decimals=None):
    """Column formatting: GBP currency, percentages, plain numbers, titles."""
    settings = {}
    for c in money:
        settings[_key(c)] = {
            "number_style": "currency",
            "currency": "GBP",
            "currency_style": "symbol",
        }
    for c in pct:
        settings[_key(c)] = {"number_style": "percent", "decimals": 1}
    for c in number:
        settings[_key(c)] = {"number_style": "decimal", "maximumFractionDigits": 0}
    for c, places in (decimals or {}).items():
        settings.setdefault(_key(c), {})["decimals"] = places
    for c, title in (titles or {}).items():
        settings.setdefault(_key(c), {})["column_title"] = title
    return {"column_settings": settings} if settings else {}


def chart(dimensions, metrics, titles=None, **extra):
    viz = {
        "graph.dimensions": dimensions,
        "graph.metrics": metrics,
        "graph.x_axis.title_text": "",
        "graph.y_axis.title_text": "",
    }
    if titles:
        viz["series_settings"] = {m: {"title": t} for m, t in titles.items()}
    viz.update(extra)
    return viz


def merge(*dicts):
    out = {}
    for d in dicts:
        for k, v in d.items():
            if k == "column_settings" and k in out:
                out[k] = {**out[k], **v}
            else:
                out[k] = v
    return out


def frm(view, alias="v"):
    """FROM clause joining dim_date so the Period field filter applies."""
    return (
        f"FROM hospitality.{view} {alias}\n"
        f"JOIN hospitality.dim_date ON dim_date.date_key = {alias}.date_key\n"
        "WHERE {{period}}"
    )


def text(row, text, h=2):
    return {"type": "text", "row": row, "col": 0, "w": 24, "h": h, "text": text}


def card(title, display, sql, row, col, w, h, viz=None, description=None):
    return {
        "type": "card",
        "title": title,
        "display": display,
        "sql": sql,
        "row": row,
        "col": col,
        "w": w,
        "h": h,
        "viz": viz or {},
        "description": description,
    }


def kpi(title, sql, col, row=2, w=6, viz=None, description=None):
    return card(title, "scalar", sql, row, col, w, 3, viz, description)


MONTH = "DATE_TRUNC('month', v.date_key)::date AS month"
MONTH_FMT = {"graph.x_axis.scale": "timeseries"}


# ----------------------------------------------------------------------
# Tab 1 – Overview
# ----------------------------------------------------------------------
OVERVIEW = [
    text(
        0,
        "## The London Table – 2025 at a glance\n"
        "Headline trading results. **Prime cost** = labour + purchasing as a "
        "share of net sales. Use the **Period** filter to focus on any date "
        "range; every tab responds to it.",
    ),
    kpi(
        "Net sales",
        f"SELECT SUM(v.net_revenue) AS net_sales\n{frm('v_daily_pnl')}",
        col=0, w=4, viz=fmt(money=["net_sales"]),
        description="Revenue after discounts.",
    ),
    kpi(
        "Average daily net sales",
        f"SELECT ROUND(AVG(v.net_revenue), 2) AS avg_daily_sales\n{frm('v_daily_pnl')}",
        col=4, w=4, viz=fmt(money=["avg_daily_sales"]),
    ),
    kpi(
        "Labour % of sales",
        "SELECT SUM(v.labour_cost) / NULLIF(SUM(v.net_revenue), 0) AS labour_pct\n"
        f"{frm('v_daily_pnl')}",
        col=8, w=4, viz=fmt(pct=["labour_pct"]),
    ),
    kpi(
        "Purchasing % of sales",
        "SELECT SUM(v.purchasing_spend) / NULLIF(SUM(v.net_revenue), 0) AS purchasing_pct\n"
        f"{frm('v_daily_pnl')}",
        col=12, w=4, viz=fmt(pct=["purchasing_pct"]),
    ),
    kpi(
        "Prime cost %",
        "SELECT (SUM(v.labour_cost) + SUM(v.purchasing_spend))\n"
        "       / NULLIF(SUM(v.net_revenue), 0) AS prime_cost_pct\n"
        f"{frm('v_daily_pnl')}",
        col=16, w=4, viz=fmt(pct=["prime_cost_pct"]),
        description="(Labour cost + purchasing spend) ÷ net sales.",
    ),
    kpi(
        "Waste value",
        f"SELECT SUM(v.waste_value) AS waste_value\n{frm('v_daily_pnl')}",
        col=20, w=4, viz=fmt(money=["waste_value"]),
        description="Wasted units × average purchase cost.",
    ),
    card(
        "Monthly net sales vs costs",
        "bar",
        f"SELECT {MONTH},\n"
        "       SUM(v.net_revenue)      AS net_sales,\n"
        "       SUM(v.labour_cost)      AS labour_cost,\n"
        "       SUM(v.purchasing_spend) AS purchasing_spend\n"
        f"{frm('v_daily_pnl')}\nGROUP BY 1\nORDER BY 1",
        row=5, col=0, w=16, h=7,
        viz=merge(
            chart(
                ["month"],
                ["net_sales", "labour_cost", "purchasing_spend"],
                titles={
                    "net_sales": "Net sales",
                    "labour_cost": "Labour cost",
                    "purchasing_spend": "Purchasing spend",
                },
            ),
            MONTH_FMT,
            fmt(money=["net_sales", "labour_cost", "purchasing_spend"]),
        ),
    ),
    card(
        "Average net sales by weekday",
        "bar",
        "SELECT LEFT(v.day_name, 3) AS weekday,\n"
        "       ROUND(AVG(v.net_revenue), 2) AS avg_net_sales\n"
        f"{frm('v_daily_pnl')}\n"
        "GROUP BY v.day_of_week, v.day_name\nORDER BY v.day_of_week",
        row=5, col=16, w=8, h=7,
        viz=merge(
            chart(["weekday"], ["avg_net_sales"], titles={"avg_net_sales": "Avg net sales"},
                  **{"graph.x_axis.scale": "ordinal", "graph.show_values": True}),
            fmt(money=["avg_net_sales"]),
        ),
    ),
    card(
        "Monthly cost ratios",
        "line",
        f"SELECT {MONTH},\n"
        "       SUM(v.labour_cost) / NULLIF(SUM(v.net_revenue), 0) AS labour_pct,\n"
        "       SUM(v.purchasing_spend) / NULLIF(SUM(v.net_revenue), 0) AS purchasing_pct,\n"
        "       (SUM(v.labour_cost) + SUM(v.purchasing_spend))\n"
        "           / NULLIF(SUM(v.net_revenue), 0) AS prime_cost_pct\n"
        f"{frm('v_daily_pnl')}\nGROUP BY 1\nORDER BY 1",
        row=12, col=0, w=12, h=7,
        viz=merge(
            chart(
                ["month"],
                ["labour_pct", "purchasing_pct", "prime_cost_pct"],
                titles={
                    "labour_pct": "Labour %",
                    "purchasing_pct": "Purchasing %",
                    "prime_cost_pct": "Prime cost %",
                },
            ),
            MONTH_FMT,
            fmt(pct=["labour_pct", "purchasing_pct", "prime_cost_pct"]),
        ),
    ),
    card(
        "Monthly performance summary",
        "table",
        "SELECT TO_CHAR(DATE_TRUNC('month', v.date_key), 'Mon YYYY') AS month,\n"
        "       SUM(v.net_revenue)      AS net_sales,\n"
        "       SUM(v.labour_cost)      AS labour_cost,\n"
        "       SUM(v.purchasing_spend) AS purchasing_spend,\n"
        "       SUM(v.labour_cost) / NULLIF(SUM(v.net_revenue), 0) AS labour_pct,\n"
        "       (SUM(v.labour_cost) + SUM(v.purchasing_spend))\n"
        "           / NULLIF(SUM(v.net_revenue), 0) AS prime_cost_pct\n"
        f"{frm('v_daily_pnl')}\n"
        "GROUP BY DATE_TRUNC('month', v.date_key)\nORDER BY DATE_TRUNC('month', v.date_key)",
        row=12, col=12, w=12, h=7,
        viz=fmt(
            money=["net_sales", "labour_cost", "purchasing_spend"],
            pct=["labour_pct", "prime_cost_pct"],
            titles={
                "month": "Month",
                "net_sales": "Net sales",
                "labour_cost": "Labour",
                "purchasing_spend": "Purchasing",
                "labour_pct": "Labour %",
                "prime_cost_pct": "Prime cost %",
            },
        ),
    ),
]


# ----------------------------------------------------------------------
# Tab 2 – Cost control: where the money goes and where it can be saved
# ----------------------------------------------------------------------
EXCESS_STOCK_FROM = (
    "FROM hospitality.fact_inventory v\n"
    "JOIN hospitality.v_product_unit_cost uc ON uc.product_key = v.product_key\n"
    "JOIN hospitality.dim_date ON dim_date.date_key = v.date_key\n"
    "WHERE {{period}}\n"
)

SUPPLIER_LINES_CTE = (
    "WITH lines AS (\n"
    "    SELECT v.product_key, v.supplier_name,\n"
    "           DATE_TRUNC('month', v.date_key) AS month,\n"
    "           v.unit_cost, v.quantity_purchased AS qty\n"
    "    FROM hospitality.v_purchase_analysis v\n"
    "    JOIN hospitality.dim_date ON dim_date.date_key = v.date_key\n"
    "    WHERE {{period}}\n"
    "),\n"
    "best AS (\n"
    "    -- cheapest price paid for each product in each month\n"
    "    SELECT product_key, month, MIN(unit_cost) AS best_cost\n"
    "    FROM lines GROUP BY product_key, month\n"
    ")\n"
)

WEEKDAY_SPLIT_CTE = (
    "WITH t AS (\n"
    "    SELECT v.day_of_week IN (5, 6) AS peak,\n"
    "           SUM(v.labour_cost) AS cost, SUM(v.net_revenue) AS sales\n"
    f"    {frm('v_daily_pnl').replace(chr(10), chr(10) + '    ')}\n"
    "    GROUP BY 1\n"
    ")\n"
)

COST_CONTROL = [
    text(
        0,
        "## Cost control: where the money goes, and where it can be saved\n"
        "Three levers, each costed for the selected period. **Over-purchasing**: "
        "stock bought but never sold or wasted. **Supplier price premium**: extra "
        "paid compared with the cheapest supplier for the same product in the same "
        "month. **Weekday labour gap**: saving if Sunday–Thursday ran at the same "
        "labour % as Friday and Saturday.",
        h=3,
    ),
    kpi(
        "Total spend (labour + purchasing)",
        "SELECT SUM(v.labour_cost) + SUM(v.purchasing_spend) AS total_spend\n"
        f"{frm('v_daily_pnl')}",
        col=0, row=3, viz=fmt(money=["total_spend"]),
    ),
    kpi(
        "Over-purchasing",
        "SELECT SUM((v.received_stock - v.units_sold - v.waste_units)\n"
        "           * uc.avg_unit_cost) AS excess_stock_value\n"
        + EXCESS_STOCK_FROM,
        col=6, row=3, viz=fmt(money=["excess_stock_value"]),
        description="Value of stock received beyond what was sold or wasted.",
    ),
    kpi(
        "Supplier price premium",
        SUPPLIER_LINES_CTE
        + "SELECT SUM(l.qty * (l.unit_cost - b.best_cost)) AS supplier_premium\n"
        "FROM lines l JOIN best b ON b.product_key = l.product_key AND b.month = l.month",
        col=12, row=3, viz=fmt(money=["supplier_premium"]),
        description="Saving if every line had been bought at that month's cheapest supplier price.",
    ),
    kpi(
        "Weekday labour gap",
        WEEKDAY_SPLIT_CTE
        + "SELECT GREATEST(\n"
        "    (SELECT cost FROM t WHERE NOT peak)\n"
        "  - (SELECT sales FROM t WHERE NOT peak)\n"
        "    * (SELECT cost / NULLIF(sales, 0) FROM t WHERE peak),\n"
        "  0) AS labour_gap",
        col=18, row=3, viz=fmt(money=["labour_gap"]),
        description="Labour saving if Sun–Thu matched the Fri/Sat labour %.",
    ),
    card(
        "Where the money goes",
        "row",
        "SELECT 'Labour: ' || v.job_role AS cost_line, SUM(v.labour_cost) AS spend\n"
        f"{frm('v_labour_performance')}\nGROUP BY 1\n"
        "UNION ALL\n"
        "SELECT 'Purchasing: ' || v.supplier_category, SUM(v.purchase_value)\n"
        f"{frm('v_purchase_analysis')}\nGROUP BY 1\n"
        "ORDER BY spend DESC",
        row=6, col=0, w=12, h=10,
        viz=merge(chart(["cost_line"], ["spend"], titles={"spend": "Spend"},
                        **{"graph.show_values": True}),
                  fmt(money=["spend"])),
    ),
    card(
        "Over-purchasing by product",
        "table",
        "SELECT uc.product_name AS product,\n"
        "       SUM(v.received_stock) AS bought,\n"
        "       SUM(v.units_sold + v.waste_units) AS used,\n"
        "       SUM(v.received_stock - v.units_sold - v.waste_units) AS excess_units,\n"
        "       SUM((v.received_stock - v.units_sold - v.waste_units)\n"
        "           * uc.avg_unit_cost) AS excess_value\n"
        + EXCESS_STOCK_FROM
        + "GROUP BY 1\nORDER BY excess_value DESC",
        row=6, col=12, w=12, h=10,
        viz=fmt(
            money=["excess_value"], number=["bought", "used", "excess_units"],
            titles={
                "product": "Product",
                "bought": "Units bought",
                "used": "Units used",
                "excess_units": "Excess units",
                "excess_value": "Excess value",
            },
        ),
    ),
    card(
        "Supplier price premium vs cheapest option",
        "table",
        SUPPLIER_LINES_CTE
        + "SELECT l.supplier_name AS supplier,\n"
        "       SUM(l.qty * l.unit_cost) AS spend,\n"
        "       SUM(l.qty * (l.unit_cost - b.best_cost)) AS premium,\n"
        "       SUM(l.qty * (l.unit_cost - b.best_cost))\n"
        "           / NULLIF(SUM(l.qty * b.best_cost), 0) AS premium_pct\n"
        "FROM lines l JOIN best b ON b.product_key = l.product_key AND b.month = l.month\n"
        "GROUP BY 1\nORDER BY premium DESC",
        row=16, col=0, w=12, h=6,
        viz=fmt(
            money=["spend", "premium"], pct=["premium_pct"],
            titles={
                "supplier": "Supplier",
                "spend": "Spend",
                "premium": "Paid above cheapest",
                "premium_pct": "Premium %",
            },
        ),
    ),
    card(
        "Net sales per labour hour by weekday",
        "bar",
        "SELECT LEFT(v.day_name, 3) AS weekday,\n"
        "       SUM(v.net_revenue) / NULLIF(SUM(v.labour_hours), 0) AS sales_per_hour\n"
        f"{frm('v_daily_pnl')}\n"
        "GROUP BY v.day_of_week, v.day_name\nORDER BY v.day_of_week",
        row=16, col=12, w=12, h=6,
        viz=merge(chart(["weekday"], ["sales_per_hour"],
                        titles={"sales_per_hour": "Net sales per labour hour"},
                        **{"graph.x_axis.scale": "ordinal", "graph.show_values": True}),
                  fmt(money=["sales_per_hour"])),
    ),
]


# ----------------------------------------------------------------------
# Tab 3 – Sales
# ----------------------------------------------------------------------
DAY_TABLE_SQL = (
    "SELECT v.date_key AS trading_date,\n"
    "       v.day_name AS weekday,\n"
    "       v.net_revenue AS net_sales,\n"
    "       v.labour_cost,\n"
    "       v.labour_cost / NULLIF(v.net_revenue, 0) AS labour_pct\n"
    f"{frm('v_daily_pnl')}\n"
)
DAY_TABLE_FMT = fmt(
    money=["net_sales", "labour_cost"],
    pct=["labour_pct"],
    titles={
        "trading_date": "Date",
        "weekday": "Weekday",
        "net_sales": "Net sales",
        "labour_cost": "Labour cost",
        "labour_pct": "Labour %",
    },
)

SALES = [
    text(0, "## Sales\nWhat sells, when it sells, and how much discounting costs."),
    kpi(
        "Units sold",
        f"SELECT SUM(v.units_sold) AS units_sold\n{frm('v_daily_pnl')}",
        col=0, viz=fmt(number=["units_sold"]),
    ),
    kpi(
        "Gross revenue",
        f"SELECT SUM(v.gross_revenue) AS gross_revenue\n{frm('v_daily_pnl')}",
        col=6, viz=fmt(money=["gross_revenue"]),
    ),
    kpi(
        "Discounts given",
        f"SELECT SUM(v.discounts) AS discounts\n{frm('v_daily_pnl')}",
        col=12, viz=fmt(money=["discounts"]),
    ),
    kpi(
        "Discount rate",
        "SELECT SUM(v.discounts) / NULLIF(SUM(v.gross_revenue), 0) AS discount_rate\n"
        f"{frm('v_daily_pnl')}",
        col=18, viz=fmt(pct=["discount_rate"]),
        description="Discounts ÷ gross revenue.",
    ),
    card(
        "Net sales by product",
        "row",
        "SELECT v.product_name AS product, SUM(v.net_revenue) AS net_sales\n"
        f"{frm('v_product_daily')}\nGROUP BY 1\nORDER BY 2 DESC",
        row=5, col=0, w=12, h=8,
        viz=merge(chart(["product"], ["net_sales"], titles={"net_sales": "Net sales"},
                        **{"graph.show_values": True}),
                  fmt(money=["net_sales"])),
    ),
    card(
        "Sales mix by menu category",
        "pie",
        "SELECT v.category, SUM(v.net_revenue) AS net_sales\n"
        f"{frm('v_product_daily')}\nGROUP BY 1\nORDER BY 2 DESC",
        row=5, col=12, w=12, h=8,
        viz=merge({"pie.dimension": "category", "pie.metric": "net_sales",
                   "pie.show_legend": True, "pie.percent_visibility": "inside"},
                  fmt(money=["net_sales"])),
    ),
    card(
        "Monthly net sales by menu category",
        "bar",
        f"SELECT {MONTH}, v.category, SUM(v.net_revenue) AS net_sales\n"
        f"{frm('v_product_daily')}\nGROUP BY 1, 2\nORDER BY 1, 2",
        row=13, col=0, w=24, h=7,
        viz=merge(chart(["month", "category"], ["net_sales"],
                        **{"stackable.stack_type": "stacked"}),
                  MONTH_FMT, fmt(money=["net_sales"])),
    ),
    card(
        "10 best trading days",
        "table",
        DAY_TABLE_SQL + "ORDER BY v.net_revenue DESC\nLIMIT 10",
        row=20, col=0, w=12, h=8, viz=DAY_TABLE_FMT,
    ),
    card(
        "10 weakest trading days",
        "table",
        DAY_TABLE_SQL + "ORDER BY v.net_revenue ASC\nLIMIT 10",
        row=20, col=12, w=12, h=8, viz=DAY_TABLE_FMT,
    ),
]


# ----------------------------------------------------------------------
# Tab 4 – Labour
# ----------------------------------------------------------------------
LABOUR = [
    text(
        0,
        "## Labour\nStaff cost against trading and the **32% labour target**. "
        "Rota drift from May pushed costs up; the demand-led rota introduced on "
        "1 September brought labour back under target.",
    ),
    kpi(
        "Labour cost",
        f"SELECT SUM(v.labour_cost) AS labour_cost\n{frm('v_daily_pnl')}",
        col=0, viz=fmt(money=["labour_cost"]),
    ),
    kpi(
        "Labour hours",
        f"SELECT SUM(v.labour_hours) AS labour_hours\n{frm('v_daily_pnl')}",
        col=6, viz=fmt(number=["labour_hours"]),
    ),
    kpi(
        "Average cost per labour hour",
        "SELECT SUM(v.labour_cost) / NULLIF(SUM(v.labour_hours), 0) AS cost_per_hour\n"
        f"{frm('v_daily_pnl')}",
        col=12, viz=fmt(money=["cost_per_hour"]),
    ),
    kpi(
        "Net sales per labour hour",
        "SELECT SUM(v.net_revenue) / NULLIF(SUM(v.labour_hours), 0) AS sales_per_hour\n"
        f"{frm('v_daily_pnl')}",
        col=18, viz=fmt(money=["sales_per_hour"]),
        description="Labour productivity: net sales ÷ scheduled hours.",
    ),
    card(
        "Monthly labour cost, labour % and target",
        "combo",
        f"SELECT {MONTH},\n"
        "       SUM(v.labour_cost) AS labour_cost,\n"
        "       SUM(v.labour_cost) / NULLIF(SUM(v.net_revenue), 0) AS labour_pct,\n"
        "       MAX(v.labour_target_pct) AS target_pct\n"
        f"{frm('v_labour_vs_target')}\nGROUP BY 1\nORDER BY 1",
        row=5, col=0, w=24, h=7,
        viz=merge(
            chart(["month"], ["labour_cost", "labour_pct", "target_pct"]),
            {"series_settings": {
                "labour_cost": {"display": "bar", "title": "Labour cost"},
                "labour_pct": {"display": "line", "title": "Labour %", "axis": "right"},
                "target_pct": {"display": "line", "title": "Target", "axis": "right",
                               "line.style": "dashed", "line.marker_enabled": False},
            }},
            MONTH_FMT,
            fmt(money=["labour_cost"], pct=["labour_pct", "target_pct"]),
        ),
        description="Rota drift from May pushed labour cost up; the demand-led "
                    "rota from 1 September brought labour % back under target.",
    ),
    card(
        "Rota phases compared",
        "table",
        "SELECT SUBSTRING(v.rota_phase FROM 4) AS rota,\n"
        "       MIN(v.date_key) AS from_date,\n"
        "       MAX(v.date_key) AS to_date,\n"
        "       AVG(v.labour_hours) AS hours_per_day,\n"
        "       AVG(v.labour_cost) AS labour_cost_per_day,\n"
        "       SUM(v.net_revenue) / NULLIF(SUM(v.labour_hours), 0) AS sales_per_hour,\n"
        "       SUM(v.labour_cost) / NULLIF(SUM(v.net_revenue), 0) AS labour_pct,\n"
        "       MAX(v.labour_target_pct) AS target_pct,\n"
        "       SUM(v.labour_cost) - SUM(v.labour_budget) AS cost_vs_target\n"
        f"{frm('v_labour_vs_target')}\n"
        "GROUP BY v.rota_phase\nORDER BY v.rota_phase",
        row=12, col=0, w=24, h=5,
        viz=fmt(
            money=["labour_cost_per_day", "sales_per_hour", "cost_vs_target"],
            pct=["labour_pct", "target_pct"],
            titles={
                "rota": "Rota",
                "from_date": "From",
                "to_date": "To",
                "hours_per_day": "Hours / day",
                "labour_cost_per_day": "Labour / day",
                "sales_per_hour": "Sales / labour hour",
                "labour_pct": "Labour %",
                "target_pct": "Target",
                "cost_vs_target": "Cost vs target",
            },
            decimals={"hours_per_day": 1},
        ),
        description="Cost vs target: labour cost minus what the 32% target allowed for "
                    "that phase's sales. Positive = overspend.",
    ),
    card(
        "Labour cost by role",
        "row",
        "SELECT v.job_role AS role, SUM(v.labour_cost) AS labour_cost\n"
        f"{frm('v_labour_performance')}\nGROUP BY 1\nORDER BY 2 DESC",
        row=17, col=0, w=12, h=7,
        viz=merge(chart(["role"], ["labour_cost"], titles={"labour_cost": "Labour cost"},
                        **{"graph.show_values": True}),
                  fmt(money=["labour_cost"])),
    ),
    card(
        "Labour hours by shift",
        "bar",
        "SELECT v.shift_name AS shift, SUM(v.scheduled_hours) AS hours\n"
        f"{frm('v_labour_performance')}\n"
        "GROUP BY 1\n"
        "ORDER BY CASE v.shift_name WHEN 'Breakfast' THEN 1 WHEN 'Lunch' THEN 2 ELSE 3 END",
        row=17, col=12, w=12, h=7,
        viz=merge(chart(["shift"], ["hours"], titles={"hours": "Hours"},
                        **{"graph.x_axis.scale": "ordinal", "graph.show_values": True}),
                  fmt(number=["hours"])),
    ),
    card(
        "Labour % by weekday",
        "bar",
        "SELECT LEFT(v.day_name, 3) AS weekday,\n"
        "       SUM(v.labour_cost) / NULLIF(SUM(v.net_revenue), 0) AS labour_pct\n"
        f"{frm('v_daily_pnl')}\n"
        "GROUP BY v.day_of_week, v.day_name\nORDER BY v.day_of_week",
        row=24, col=0, w=12, h=8,
        viz=merge(chart(["weekday"], ["labour_pct"], titles={"labour_pct": "Labour %"},
                        **{"graph.x_axis.scale": "ordinal", "graph.show_values": True}),
                  fmt(pct=["labour_pct"])),
    ),
    card(
        "Days with the highest labour %",
        "table",
        DAY_TABLE_SQL + "ORDER BY labour_pct DESC NULLS LAST\nLIMIT 10",
        row=24, col=12, w=12, h=8, viz=DAY_TABLE_FMT,
    ),
]


# ----------------------------------------------------------------------
# Tab 5 – Purchasing
# ----------------------------------------------------------------------
UNIT_COST_INDEX_CTE = (
    "WITH baseline AS (\n"
    "    -- each product's average unit cost in the first month of data\n"
    "    SELECT product_key, AVG(unit_cost) AS base_cost\n"
    "    FROM hospitality.fact_purchases\n"
    "    WHERE date_key < (SELECT MIN(date_key) + 31 FROM hospitality.fact_purchases)\n"
    "    GROUP BY product_key\n"
    "),\n"
    "monthly AS (\n"
    f"    SELECT {MONTH},\n"
    "           AVG(v.unit_cost / b.base_cost) * 100 AS unit_cost_index\n"
    "    FROM hospitality.fact_purchases v\n"
    "    JOIN baseline b ON b.product_key = v.product_key\n"
    "    JOIN hospitality.dim_date ON dim_date.date_key = v.date_key\n"
    "    WHERE {{period}}\n"
    "    GROUP BY 1\n"
    ")\n"
)

PURCHASING = [
    text(0, "## Purchasing\nSupplier spend and how unit costs moved through the year."),
    kpi(
        "Purchasing spend",
        f"SELECT SUM(v.purchase_value) AS purchasing_spend\n{frm('v_purchase_analysis')}",
        col=0, viz=fmt(money=["purchasing_spend"]),
    ),
    kpi(
        "Purchase order lines",
        f"SELECT COUNT(*) AS purchase_lines\n{frm('v_purchase_analysis')}",
        col=6, viz=fmt(number=["purchase_lines"]),
    ),
    kpi(
        "Average purchase line value",
        f"SELECT AVG(v.purchase_value) AS avg_line_value\n{frm('v_purchase_analysis')}",
        col=12, viz=fmt(money=["avg_line_value"]),
    ),
    kpi(
        "Unit cost change across period",
        UNIT_COST_INDEX_CTE
        + "SELECT (SELECT unit_cost_index FROM monthly ORDER BY month DESC LIMIT 1)\n"
        "     / NULLIF((SELECT unit_cost_index FROM monthly ORDER BY month LIMIT 1), 0)\n"
        "     - 1 AS unit_cost_change",
        col=18, viz=fmt(pct=["unit_cost_change"]),
        description="Supplier price inflation: last month's unit cost index vs the first month's.",
    ),
    card(
        "Spend by supplier",
        "row",
        "SELECT v.supplier_name AS supplier, SUM(v.purchase_value) AS spend\n"
        f"{frm('v_purchase_analysis')}\nGROUP BY 1\nORDER BY 2 DESC",
        row=5, col=0, w=12, h=7,
        viz=merge(chart(["supplier"], ["spend"], titles={"spend": "Spend"},
                        **{"graph.show_values": True}),
                  fmt(money=["spend"])),
    ),
    card(
        "Spend by supplier category",
        "pie",
        "SELECT v.supplier_category AS category, SUM(v.purchase_value) AS spend\n"
        f"{frm('v_purchase_analysis')}\nGROUP BY 1\nORDER BY 2 DESC",
        row=5, col=12, w=12, h=7,
        viz=merge({"pie.dimension": "category", "pie.metric": "spend",
                   "pie.show_legend": True, "pie.percent_visibility": "inside"},
                  fmt(money=["spend"])),
    ),
    card(
        "Monthly purchasing spend",
        "bar",
        f"SELECT {MONTH}, SUM(v.purchase_value) AS spend\n"
        f"{frm('v_purchase_analysis')}\nGROUP BY 1\nORDER BY 1",
        row=12, col=0, w=12, h=7,
        viz=merge(chart(["month"], ["spend"], titles={"spend": "Spend"}),
                  MONTH_FMT, fmt(money=["spend"])),
    ),
    card(
        "Unit cost index (first month = 100)",
        "line",
        UNIT_COST_INDEX_CTE
        + "SELECT month, ROUND(unit_cost_index, 1) AS unit_cost_index\n"
        "FROM monthly\nORDER BY month",
        row=12, col=12, w=12, h=7,
        viz=merge(chart(["month"], ["unit_cost_index"],
                        titles={"unit_cost_index": "Unit cost index"},
                        **{"graph.y_axis.auto_range": False,
                           "graph.y_axis.min": 90, "graph.y_axis.max": 115}),
                  MONTH_FMT),
    ),
    card(
        "Supplier summary",
        "table",
        "SELECT v.supplier_name AS supplier,\n"
        "       v.supplier_category AS category,\n"
        "       COUNT(*) AS order_lines,\n"
        "       SUM(v.quantity_purchased) AS units,\n"
        "       SUM(v.purchase_value) AS spend,\n"
        "       SUM(v.purchase_value) / NULLIF(SUM(SUM(v.purchase_value)) OVER (), 0)\n"
        "           AS share_of_spend\n"
        f"{frm('v_purchase_analysis')}\nGROUP BY 1, 2\nORDER BY spend DESC",
        row=19, col=0, w=24, h=6,
        viz=fmt(
            money=["spend"], pct=["share_of_spend"], number=["units"],
            titles={
                "supplier": "Supplier",
                "category": "Category",
                "order_lines": "Order lines",
                "units": "Units",
                "spend": "Spend",
                "share_of_spend": "Share of spend",
            },
        ),
    ),
]


# ----------------------------------------------------------------------
# Tab 6 – Inventory
# ----------------------------------------------------------------------
INVENTORY = [
    text(
        0,
        "## Inventory\nWaste and stock-count variance, valued at average purchase "
        "cost. Variance is the absolute difference between counted and expected stock.",
    ),
    kpi(
        "Units wasted",
        f"SELECT SUM(v.waste_units) AS waste_units\n{frm('v_daily_pnl')}",
        col=0, viz=fmt(number=["waste_units"]),
    ),
    kpi(
        "Waste value",
        f"SELECT SUM(v.waste_value) AS waste_value\n{frm('v_daily_pnl')}",
        col=6, viz=fmt(money=["waste_value"]),
    ),
    kpi(
        "Waste % of sales",
        "SELECT SUM(v.waste_value) / NULLIF(SUM(v.net_revenue), 0) AS waste_pct\n"
        f"{frm('v_daily_pnl')}",
        col=12, viz=fmt(pct=["waste_pct"]),
    ),
    kpi(
        "Stock variance value",
        f"SELECT SUM(v.abs_variance_value) AS variance_value\n{frm('v_daily_pnl')}",
        col=18, viz=fmt(money=["variance_value"]),
        description="Absolute count variance × average purchase cost.",
    ),
    card(
        "Waste value by product",
        "row",
        "SELECT v.product_name AS product, SUM(v.waste_value) AS waste_value\n"
        f"{frm('v_product_daily')}\nGROUP BY 1\nORDER BY 2 DESC",
        row=5, col=0, w=12, h=8,
        viz=merge(chart(["product"], ["waste_value"], titles={"waste_value": "Waste value"},
                        **{"graph.show_values": True}),
                  fmt(money=["waste_value"])),
    ),
    card(
        "Stock variance value by product",
        "row",
        "SELECT v.product_name AS product, SUM(v.abs_variance_value) AS variance_value\n"
        f"{frm('v_product_daily')}\nGROUP BY 1\nORDER BY 2 DESC",
        row=5, col=12, w=12, h=8,
        viz=merge(chart(["product"], ["variance_value"],
                        titles={"variance_value": "Variance value"},
                        **{"graph.show_values": True}),
                  fmt(money=["variance_value"])),
    ),
    card(
        "Monthly waste value",
        "bar",
        f"SELECT {MONTH}, SUM(v.waste_value) AS waste_value\n"
        f"{frm('v_daily_pnl')}\nGROUP BY 1\nORDER BY 1",
        row=13, col=0, w=12, h=7,
        viz=merge(chart(["month"], ["waste_value"], titles={"waste_value": "Waste value"}),
                  MONTH_FMT, fmt(money=["waste_value"])),
    ),
    card(
        "Month-end stock on hand by category",
        "bar",
        f"SELECT {MONTH}, v.category, SUM(v.closing_stock) AS units_on_hand\n"
        f"{frm('v_product_daily')}\n"
        "  AND v.date_key = (DATE_TRUNC('month', v.date_key)\n"
        "                    + INTERVAL '1 month - 1 day')::date\n"
        "GROUP BY 1, 2\nORDER BY 1, 2",
        row=13, col=12, w=12, h=7,
        viz=merge(chart(["month", "category"], ["units_on_hand"],
                        **{"stackable.stack_type": "stacked"}),
                  MONTH_FMT, fmt(number=["units_on_hand"])),
    ),
]


TABS = [
    {"name": "Overview", "items": OVERVIEW},
    {"name": "Cost control", "items": COST_CONTROL},
    {"name": "Sales", "items": SALES},
    {"name": "Labour", "items": LABOUR},
    {"name": "Purchasing", "items": PURCHASING},
    {"name": "Inventory", "items": INVENTORY},
]
