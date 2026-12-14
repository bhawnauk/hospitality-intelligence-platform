# Dashboard: Hospitality Intelligence – 2025

The dashboard is generated from code:

- [`metabase/dashboard_spec.py`](../metabase/dashboard_spec.py) holds every card's SQL, chart type, formatting and grid position.
- [`metabase/provision_dashboard.py`](../metabase/provision_dashboard.py) sends that definition to Metabase through its REST API.

Build or rebuild it with:

```bash
make dashboard          # or: python3 metabase/provision_dashboard.py --verify
```

The script:

1. Logs in with `MB_EMAIL` / `MB_PASSWORD`.
2. Finds the Postgres connection to the `hospitality` database. If there isn't one, it registers it, using `POSTGRES_HOST=db`, the Docker Compose service name.
3. Waits for Metabase to sync the schema.
4. Creates the collection **Hospitality Intelligence** and puts the dashboard in it.
5. On later runs, rebuilds the same dashboard (same URL) and archives the previous run's cards.

With `--verify`, it then runs all 54 cards and fails if any returns an error or no rows.

> **The "Hospitality Intelligence" collection is managed by the script.** Each run archives every card saved in it, so keep hand-made questions in a different collection.

## Filter

**Period** (date, default `2025-01-01 ~ 2025-12-31`) is a Metabase *field filter* on `hospitality.dim_date.date_key`. Every card's SQL ends with `WHERE {{period}}`, so the whole dashboard, every tab included, responds to it. Ranges, relative dates ("last 30 days") and single months all work.

## Tabs and cards

### Overview
| Card | Type | Shows |
|---|---|---|
| Net sales | KPI | Revenue after discounts |
| Average daily net sales | KPI | Net sales ÷ trading days |
| Labour % of sales | KPI | Labour cost ÷ net sales |
| Purchasing % of sales | KPI | Purchasing spend ÷ net sales |
| Prime cost % | KPI | (Labour + purchasing) ÷ net sales |
| Waste value | KPI | Wasted units at average purchase cost |
| Monthly net sales vs costs | Grouped bar | Net sales, labour and purchasing per month |
| Average net sales by weekday | Bar | Average day, Monday to Sunday |
| Monthly cost ratios | Line | Labour %, purchasing % and prime cost % per month |
| Monthly performance summary | Table | The month-by-month P&L view |

### Cost control
| Card | Type | Shows |
|---|---|---|
| Total spend (labour + purchasing) | KPI | Everything the venue spent in the period |
| Over-purchasing | KPI | Value of stock received but never sold or wasted: `(received − sold − waste) × average unit cost` |
| Supplier price premium | KPI | Extra paid compared with the cheapest supplier price for the same product in the same month |
| Weekday labour gap | KPI | Labour saving if Sunday–Thursday ran at the Friday/Saturday labour % |
| Where the money goes | Horizontal bar | Every cost line (labour by role, purchasing by category), ranked |
| Over-purchasing by product | Table | Units bought vs used, and excess value, per product |
| Supplier price premium vs cheapest option | Table | What each supplier charged above the cheapest option, in £ and % |
| Net sales per labour hour by weekday | Bar | Labour productivity; low bars mark overstaffed days |

### Sales
| Card | Type | Shows |
|---|---|---|
| Units sold · Gross revenue · Discounts given · Discount rate | KPIs | Sales volume and discounting |
| Net sales by product | Horizontal bar | Product ranking |
| Sales mix by menu category | Donut | Share of net sales by category |
| Monthly net sales by menu category | Stacked bar | Category mix over time |
| 10 best / 10 weakest trading days | Tables | Date, weekday, net sales, labour cost, labour % |

### Labour
| Card | Type | Shows |
|---|---|---|
| Labour cost · Labour hours · Average cost per labour hour · Net sales per labour hour | KPIs | Cost and productivity |
| Monthly labour cost, labour % and target | Combo (bars + lines, two axes) | Labour cost rising through the rota drift, then labour % dropping below the dashed 32% target after the rota change |
| Rota phases compared | Table | Each rota phase: hours a day, labour cost a day, sales per labour hour, labour % vs target, and £ over or under target |
| Labour cost by role | Horizontal bar | Where the wage bill goes |
| Labour hours by shift | Bar | Breakfast, lunch, dinner |
| Labour % by weekday | Bar | Which days are over- or under-staffed |
| Days with the highest labour % | Table | The 10 least efficient days |

### Purchasing
| Card | Type | Shows |
|---|---|---|
| Purchasing spend · Purchase order lines · Average purchase line value | KPIs | Spend volume |
| Unit cost change across period | KPI | Supplier price inflation |
| Spend by supplier | Horizontal bar | Supplier ranking |
| Spend by supplier category | Donut | Spend mix |
| Monthly purchasing spend | Bar | Spend over time |
| Unit cost index (first month = 100) | Line | Price movement, with mix effects removed |
| Supplier summary | Table | Order lines, units, spend and share for each supplier |

### Inventory
| Card | Type | Shows |
|---|---|---|
| Units wasted · Waste value · Waste % of sales · Stock variance value | KPIs | Stock loss |
| Waste value by product | Horizontal bar | Biggest waste lines |
| Stock variance value by product | Horizontal bar | Biggest count discrepancies |
| Monthly waste value | Bar | Waste over time |
| Month-end stock on hand by category | Stacked bar | Stock build-up (shows the over-purchasing in the generated data) |

## Changing the dashboard

1. Edit `metabase/dashboard_spec.py`. Use the `card()` and `kpi()` helpers; layout is a 24-column grid.
2. Keep `{{period}}` in each query, and join `hospitality.dim_date` **without an alias** (the `frm()` helper does both), so the filter keeps working.
3. Run `make dashboard`.

Formatting is set in the spec: `fmt(money=[…])` shows GBP, and `fmt(pct=[…])` shows percentages for columns that return fractions (0.25 → 25%).

## Earlier dashboards

This dashboard replaces the two dashboards built by hand earlier, *Hospitality Performance Overview* and *Hospitality Management Insights – 2025*. It covers what they showed and removes duplicate cards. The script never changes or deletes those dashboards. Archive them in Metabase once you no longer need them.
