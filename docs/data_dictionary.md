# Data dictionary

Every object lives in the `hospitality` schema. Money is in **GBP**. Every table is at **day** grain and keyed on `date_key`.

- [Dimensions](#dimensions)
- [Facts](#facts)
- [Targets and events](#targets-and-events)
- [Views](#views)
- [Access](#access)
- [Metric definitions](#metric-definitions)

---

## Dimensions

### `dim_date`
One row per calendar day of 2025 (365 rows).

| Column | Type | Description |
|---|---|---|
| `date_key` | date, **PK** | The calendar date |
| `year` | integer | Calendar year |
| `month` | integer | Month number, 1–12 |
| `month_name` | varchar | `January` … `December` |
| `day_of_month` | integer | 1–31 |
| `day_name` | varchar | `Monday` … `Sunday` |
| `week_number` | integer | ISO week number |
| `is_weekend` | boolean | True for Saturday and Sunday |

### `dim_store`
| Column | Type | Description |
|---|---|---|
| `store_key` | integer, **PK** (identity) | Surrogate key |
| `store_name` | varchar | Venue name (`The London Table`) |
| `city`, `country` | varchar | Location |

### `dim_product`
The menu: 12 items in 5 categories.

| Column | Type | Description |
|---|---|---|
| `product_key` | integer, **PK** (identity) | Surrogate key |
| `product_name` | varchar | Menu item |
| `category` | varchar | `Mains`, `Starters`, `Sides`, `Desserts`, `Drinks` |
| `selling_price` | numeric(10,2) | Menu price, ≥ 0 |

### `dim_employee`
12 staff.

| Column | Type | Description |
|---|---|---|
| `employee_key` | integer, **PK** (identity) | Surrogate key |
| `employee_name` | varchar | Name (fictional) |
| `job_role` | varchar | `Manager`, `Supervisor`, `Head Chef`, `Chef`, `Kitchen Porter`, `Waiter`, `Bartender`, `Host` |
| `employment_type` | varchar | `Full-time` or `Part-time` |
| `hourly_rate` | numeric(10,2) | Pay per hour |

### `dim_supplier`
| Column | Type | Description |
|---|---|---|
| `supplier_key` | integer, **PK** (identity) | Surrogate key |
| `supplier_name` | varchar | Supplier (fictional) |
| `supplier_category` | varchar | `Fruit and Vegetables`, `Meat`, `Seafood`, `Dairy`, `Dry Goods and Beverages` |

---

## Facts

### `fact_sales`
One row per product per day (4,380 rows).

| Column | Type | Description |
|---|---|---|
| `sales_key` | bigint, **PK** | Surrogate key |
| `date_key` | date, FK → `dim_date` | Trading day |
| `store_key` | integer, FK → `dim_store` | Venue |
| `product_key` | integer, FK → `dim_product` | Menu item |
| `quantity_sold` | integer | Units sold |
| `gross_revenue` | numeric(12,2) | `quantity_sold × selling_price` |
| `discount_amount` | numeric(12,2) | Discount given |
| `net_revenue` | numeric(12,2) | `gross_revenue − discount_amount` |

### `fact_labour`
One row per shift per day (3 shifts × 365 days = 1,095 rows).

| Column | Type | Description |
|---|---|---|
| `labour_key` | bigint, **PK** | Surrogate key |
| `date_key`, `store_key` | FK | Day and venue |
| `employee_key` | integer, FK → `dim_employee` | Who worked the shift |
| `shift_name` | varchar | `Breakfast`, `Lunch`, `Dinner` |
| `scheduled_hours` | numeric(6,2) | Hours scheduled |
| `hourly_rate` | numeric(10,2) | Rate at the time of the shift |
| `labour_cost` | numeric(12,2) | `scheduled_hours × hourly_rate` |

### `fact_purchases`
One row per purchase-order line (910 rows).

| Column | Type | Description |
|---|---|---|
| `purchase_key` | bigint, **PK** | Surrogate key |
| `date_key`, `store_key` | FK | Delivery day and venue |
| `supplier_key` | integer, FK → `dim_supplier` | Supplier |
| `product_key` | integer, FK → `dim_product` | Product bought |
| `quantity_purchased` | numeric(12,2) | Units received |
| `unit_cost` | numeric(10,2) | Cost per unit |
| `purchase_value` | numeric(12,2) | `quantity_purchased × unit_cost` |

### `fact_inventory`
One row per product per day (4,380 rows). Each day's opening stock is the previous day's closing stock.

| Column | Type | Description |
|---|---|---|
| `inventory_key` | bigint, **PK** | Surrogate key |
| `date_key`, `store_key`, `product_key` | FK | Day, venue, product |
| `opening_stock` | numeric | Units at start of day (100 on 1 January) |
| `received_stock` | numeric | Units delivered (from `fact_purchases`) |
| `units_sold` | numeric | Units sold (from `fact_sales`) |
| `waste_units` | numeric | Units thrown away |
| `closing_stock` | numeric | `opening + received − sold − waste` (expected stock) |
| `counted_stock` | numeric | Units found in the stock count |
| `stock_variance` | numeric | `counted_stock − closing_stock` (negative = missing stock) |

---

## Targets and events

### `kpi_target`
Targets that apply from a date onwards. A later `effective_from` replaces the earlier target.

| Column | Type | Description |
|---|---|---|
| `kpi_name` | varchar, **PK** | `labour_pct`, `purchasing_pct`, `prime_cost_pct` |
| `effective_from` | date, **PK** | First day the target applies |
| `target_value` | numeric | Target as a fraction (0.32 = 32%) |
| `description` | text | What the KPI measures |

### `business_events`
Dated events that explain changes in the numbers.

| Column | Type | Description |
|---|---|---|
| `event_date` | date, **PK** | When it happened |
| `event_type` | varchar | `labour` or `purchasing` |
| `event_name` | varchar, **PK** | e.g. `Demand-led rota introduced` |
| `description` | text | Detail |

---

## Views

### Operational views (`03_views.sql`, `04_additional_views.sql`)

| View | Grain | Purpose |
|---|---|---|
| `v_daily_kpis` | day × store | Units sold, gross revenue, discounts, net revenue, labour hours, labour cost and `labour_percentage` (labour as a % of net revenue, 0–100) |
| `v_labour_performance` | shift | `fact_labour` with employee name and role, plus `calculated_labour_cost` as a check |
| `v_inventory_variance` | day × product | Stock movement and variance from `fact_inventory` |
| `v_purchase_analysis` | order line | `fact_purchases` with supplier name and category |

### Reporting views (`06_reporting_views.sql`)
These feed the dashboard. They stay at daily grain so the Period filter applies before any totals are calculated.

**`v_product_unit_cost`**: one row per product.

| Column | Description |
|---|---|
| `product_key`, `product_name`, `category`, `selling_price` | From `dim_product` |
| `avg_unit_cost` | Total purchase value ÷ total quantity purchased, across all data. Used to put a £ value on waste and variance. |

**`v_daily_pnl`**: one row per trading day.

| Column | Description |
|---|---|
| `date_key`, `year`, `month`, `month_name`, `day_name`, `is_weekend` | Calendar attributes |
| `day_of_week` | ISO weekday, 1 = Monday … 7 = Sunday (use it to sort weekdays) |
| `units_sold`, `gross_revenue`, `discounts`, `net_revenue` | Sales totals for the day |
| `labour_hours`, `labour_cost` | Labour totals for the day |
| `purchasing_spend` | Value of deliveries received that day |
| `waste_units`, `waste_value` | Units wasted, and their value at `avg_unit_cost` |
| `abs_variance_units`, `abs_variance_value` | Absolute stock-count variance, in units and £ |

**`v_product_daily`**: one row per product per day.

| Column | Description |
|---|---|
| `date_key`, `product_key`, `product_name`, `category` | Keys and attributes |
| `units_sold`, `gross_revenue`, `discounts`, `net_revenue` | Sales for that product and day |
| `closing_stock` | Expected units on hand at end of day |
| `waste_units`, `waste_value` | Waste in units and £ |
| `stock_variance`, `abs_variance_value` | Signed variance (units), and absolute variance in £ |

### Targets view (`07_targets_and_events.sql`)

**`v_labour_vs_target`**: one row per trading day.

| Column | Description |
|---|---|
| `date_key`, `day_name`, `day_of_week` | Calendar attributes |
| `net_revenue`, `labour_hours`, `labour_cost` | From `v_daily_pnl` |
| `labour_target_pct` | Labour target in force that day (fraction) |
| `labour_budget` | `net_revenue × labour_target_pct`: the labour cost the target allows |
| `rota_phase` | `1. Original rota` (to 30 Apr), `2. Rota drift` (May–Aug), `3. Demand-led rota` (from 1 Sep) |

---

## Access

| Role | Used by | Rights |
|---|---|---|
| `hospitality` (`POSTGRES_USER`) | Metabase, SQL scripts | Owner |
| `hospitality_ro` (`READONLY_DB_USER`) | Weekly report, assistant | `SELECT` on schema `hospitality` only; `default_transaction_read_only = on`; `statement_timeout = 10s`. Created by `sql/08_readonly_role.sh` |

---

## Metric definitions

| Metric | Formula |
|---|---|
| Net sales | `Σ net_revenue` |
| Average daily net sales | `Σ net_revenue ÷ trading days` |
| Discount rate | `Σ discounts ÷ Σ gross_revenue` |
| Labour % | `Σ labour_cost ÷ Σ net_revenue` |
| Purchasing % | `Σ purchasing_spend ÷ Σ net_revenue` |
| Prime cost % | `(Σ labour_cost + Σ purchasing_spend) ÷ Σ net_revenue` |
| Average cost per labour hour | `Σ labour_cost ÷ Σ labour_hours` |
| Net sales per labour hour | `Σ net_revenue ÷ Σ labour_hours` |
| Waste value | `Σ waste_units × avg_unit_cost` |
| Waste % of sales | `Σ waste_value ÷ Σ net_revenue` |
| Stock variance value | `Σ ABS(stock_variance) × avg_unit_cost` |
| Total spend | `Σ labour_cost + Σ purchasing_spend` |
| Over-purchasing | `Σ (received_stock − units_sold − waste_units) × avg_unit_cost` |
| Supplier price premium | `Σ quantity × (unit_cost − cheapest unit_cost for that product and month)` |
| Weekday labour gap | `Sun–Thu labour cost − Sun–Thu net sales × (Fri/Sat labour cost ÷ Fri/Sat net sales)`, floored at 0 |
| Labour cost vs target | `Σ labour_cost − Σ labour_budget` (positive = over target) |
| Unit cost index | For each month: the average across order lines of `unit_cost ÷ that product's average unit cost in the first month of data`, × 100 |
| Unit cost change | Last month's index in the period ÷ first month's index − 1 |

Ratios are always a ratio of totals, never an average of daily ratios. This keeps low-sales days from distorting the result.
