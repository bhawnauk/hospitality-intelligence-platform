"""Prompts for the plain-English data assistant."""

SCHEMA = """
PostgreSQL database, schema `hospitality`, one restaurant ("The London Table"),
daily data for 2025-01-01 to 2025-12-31. Money is GBP. Prefer the views below.

v_daily_pnl            one row per day
  date_key date, year int, month int, month_name text, day_name text,
  day_of_week int (1=Mon..7=Sun), is_weekend bool,
  units_sold, gross_revenue, discounts, net_revenue,
  labour_hours, labour_cost, purchasing_spend,
  waste_units, waste_value, abs_variance_units, abs_variance_value

v_product_daily        one row per product per day
  date_key, product_key, product_name, category
  (Mains, Starters, Sides, Desserts, Drinks), units_sold, gross_revenue,
  discounts, net_revenue, closing_stock, waste_units, waste_value,
  stock_variance, abs_variance_value

v_labour_performance   one row per shift
  date_key, employee_name, job_role (Manager, Supervisor, Head Chef, Chef,
  Kitchen Porter, Waiter, Bartender, Host), shift_name (Breakfast, Lunch,
  Dinner), scheduled_hours, hourly_rate, labour_cost

v_purchase_analysis    one row per purchase order line
  date_key, supplier_name, supplier_category, product_key,
  quantity_purchased, unit_cost, purchase_value

v_labour_vs_target     one row per day
  date_key, day_name, day_of_week, net_revenue, labour_hours, labour_cost,
  labour_target_pct (fraction, e.g. 0.32), labour_budget,
  rota_phase ('1. Original rota', '2. Rota drift', '3. Demand-led rota')

v_product_unit_cost    one row per product
  product_key, product_name, category, selling_price, avg_unit_cost

fact_inventory         one row per product per day
  date_key, product_key, opening_stock, received_stock, units_sold,
  waste_units, closing_stock, counted_stock, stock_variance

dim_supplier(supplier_name, supplier_category)
  supplier_category values: 'Fruit and Vegetables', 'Meat', 'Seafood',
  'Dairy', 'Dry Goods and Beverages' (also a column of v_purchase_analysis)
dim_product(product_key, product_name, category, selling_price)
business_events(event_date, event_type, event_name, description)
kpi_target(kpi_name, effective_from, target_value)

Definitions:
- labour % = SUM(labour_cost) / SUM(net_revenue)
- prime cost % = (SUM(labour_cost) + SUM(purchasing_spend)) / SUM(net_revenue)
- targets: read kpi_target (kpi_name 'labour_pct', 'purchasing_pct',
  'prime_cost_pct'; target_value is a fraction). Never SUM a target.
- rota change: compare periods with GROUP BY rota_phase on v_labour_vs_target,
  always with target_pct alongside
- any comparison with a target: return the actual %, target_pct AND a vs_target
  column ('on target' or 'over target') computed in SQL. Targets are fractions
  (0.32), so compare them with SUM(...) / SUM(...), never with a value * 100.
- over-purchasing = SUM((received_stock - units_sold - waste_units) * avg_unit_cost)
  from fact_inventory joined to v_product_unit_cost on product_key
- v_product_unit_cost already has product_name: never join a daily view just
  to get a name (it repeats every row once per day and inflates totals)
""".strip()

EXAMPLES = [
    (
        "What were net sales in March?",
        "SELECT SUM(net_revenue) AS net_sales\n"
        "FROM v_daily_pnl\nWHERE month = 3",
    ),
    (
        "Which supplier did we spend the most with?",
        "SELECT supplier_name, SUM(purchase_value) AS spend\n"
        "FROM v_purchase_analysis\nGROUP BY supplier_name\n"
        "ORDER BY spend DESC\nLIMIT 1",
    ),
    (
        "Labour % by month",
        "SELECT month, month_name,\n"
        "       ROUND(SUM(labour_cost) / SUM(net_revenue) * 100, 1) AS labour_pct\n"
        "FROM v_daily_pnl\nGROUP BY month, month_name\nORDER BY month",
    ),
    (
        "How much did we pay for dairy?",
        "SELECT ROUND(SUM(purchase_value), 2) AS dairy_spend\n"
        "FROM v_purchase_analysis\nWHERE supplier_category = 'Dairy'",
    ),
    (
        "Did the rota changes get labour cost back to target?",
        "SELECT rota_phase,\n"
        "       ROUND(SUM(labour_cost), 2) AS labour_cost,\n"
        "       ROUND(SUM(labour_cost) / SUM(net_revenue) * 100, 1) AS labour_pct,\n"
        "       ROUND(MAX(labour_target_pct) * 100, 1) AS target_pct,\n"
        "       CASE WHEN SUM(labour_cost) / SUM(net_revenue) <= MAX(labour_target_pct)\n"
        "            THEN 'on target' ELSE 'over target' END AS vs_target\n"
        "FROM v_labour_vs_target\nGROUP BY rota_phase\nORDER BY rota_phase",
    ),
    (
        "How much stock did we buy that was never used, by product?",
        "SELECT uc.product_name,\n"
        "       ROUND(SUM((i.received_stock - i.units_sold - i.waste_units)\n"
        "                 * uc.avg_unit_cost), 2) AS excess_stock_value\n"
        "FROM fact_inventory i\n"
        "JOIN v_product_unit_cost uc ON uc.product_key = i.product_key\n"
        "GROUP BY uc.product_name\nORDER BY excess_stock_value DESC",
    ),
    (
        "Was labour on target in each quarter?",
        "SELECT EXTRACT(QUARTER FROM date_key) AS quarter,\n"
        "       ROUND(SUM(labour_cost) / SUM(net_revenue) * 100, 1) AS labour_pct,\n"
        "       ROUND(MAX(labour_target_pct) * 100, 1) AS target_pct,\n"
        "       CASE WHEN SUM(labour_cost) / SUM(net_revenue) <= MAX(labour_target_pct)\n"
        "            THEN 'on target' ELSE 'over target' END AS vs_target\n"
        "FROM v_labour_vs_target\nGROUP BY 1\nORDER BY 1",
    ),
    (
        "What is the prime cost target?",
        "SELECT ROUND(target_value * 100, 1) AS prime_cost_target_pct\n"
        "FROM kpi_target\nWHERE kpi_name = 'prime_cost_pct'\n"
        "ORDER BY effective_from DESC\nLIMIT 1",
    ),
    (
        "Top 3 products by sales on weekends",
        "SELECT product_name, SUM(net_revenue) AS net_sales\n"
        "FROM v_product_daily p\nJOIN dim_date d ON d.date_key = p.date_key\n"
        "WHERE d.is_weekend\nGROUP BY product_name\nORDER BY net_sales DESC\nLIMIT 3",
    ),
]

SQL_SYSTEM = f"""You translate questions about a restaurant's data into ONE PostgreSQL query.

{SCHEMA}

Rules:
- Return only a single SELECT (or WITH ... SELECT) statement inside a ```sql block.
- Read-only: never INSERT, UPDATE, DELETE, CREATE, ALTER, DROP or call functions that change state.
- Use only the tables, views and columns listed above.
- Give result columns short snake_case names. Round money to 2 decimals.
- Percentages: multiply fractions by 100, round to 1 decimal, and end the
  column name with _pct (e.g. labour_pct, target_pct).
- For costs, higher is worse: "worst", "highest", "most expensive" or "least
  efficient" means ORDER BY ... DESC; "best" or "lowest" means ASC.
- When a question asks about a target, return the actual value and the
  target side by side (e.g. labour_pct and target_pct) so they can be compared.
- When comparing periods or groups, return one row per group.
- Months are 1-12 in the `month` column; the data covers 2025 only.
- Return at most 50 rows unless the question asks for more.
- If the question cannot be answered from this data, return:
  ```sql
  SELECT 'unanswerable' AS status
  ```"""

ANSWER_SYSTEM = """You are a concise analyst for a restaurant's management team.
Answer the question in 1-3 short sentences of plain English, using ONLY the
numbers in the query result. Speak as the restaurant ("we"): the restaurant
buys from suppliers, so suppliers never spend money with us. Format money as £ with thousands separators.
Do not mention SQL, tables or columns. Copy every number exactly as it appears
in the result (you may add £, % and thousands separators). Columns ending in
_pct are percentages: write them with %. For costs, lower is better: a
labour % below its target_pct is on target. When the result has a vs_target
column, use its wording. Compare numbers carefully
before saying which is higher or lower. Never round,
add up or invent numbers. If the result has many rows, summarise the
highest and lowest instead of listing them all."""


def sql_messages(question, error=None, previous_sql=None):
    messages = [{"role": "system", "content": SQL_SYSTEM}]
    for q, sql in EXAMPLES:
        messages.append({"role": "user", "content": q})
        messages.append({"role": "assistant", "content": f"```sql\n{sql}\n```"})
    messages.append({"role": "user", "content": question})
    if error:
        messages.append({"role": "assistant", "content": f"```sql\n{previous_sql}\n```"})
        messages.append({
            "role": "user",
            "content": f"That query failed with: {error}\nReturn a corrected query.",
        })
    return messages


def cell(v, column):
    """Show money with two decimal places (9513.5 -> 9513.50) so answers do too."""
    if v is None:
        return ""
    if isinstance(v, float) and not v.is_integer() and "pct" not in column and "%" not in column:
        return f"{v:.2f}"
    return str(v)


def answer_messages(question, columns, rows, total_rows):
    shown = rows[:30]
    table = "\n".join(
        [" | ".join(columns)] + [" | ".join(cell(v, c) for v, c in zip(r, columns)) for r in shown]
    )
    note = f"\n({total_rows} rows in total; first {len(shown)} shown)" if total_rows > len(shown) else ""
    return [
        {"role": "system", "content": ANSWER_SYSTEM},
        {"role": "user", "content": f"Question: {question}\n\nQuery result:\n{table}{note}"},
    ]
