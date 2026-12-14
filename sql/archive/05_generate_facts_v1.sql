-- ARCHIVED: first version of the fact generator, replaced by
-- sql/05_generate_facts.sql (adds weekday, seasonal and price patterns).
-- Kept for reference; it does not run on startup.

BEGIN;

SET search_path TO hospitality, public;

-- Clear existing 2025 fact data in dependency-safe order.
DELETE FROM fact_inventory
WHERE date_key >= DATE '2025-01-01'
  AND date_key < DATE '2026-01-01';

DELETE FROM fact_purchases
WHERE date_key >= DATE '2025-01-01'
  AND date_key < DATE '2026-01-01';

DELETE FROM fact_labour
WHERE date_key >= DATE '2025-01-01'
  AND date_key < DATE '2026-01-01';

DELETE FROM fact_sales
WHERE date_key >= DATE '2025-01-01'
  AND date_key < DATE '2026-01-01';


-- 1. SALES: 365 days x 12 products = 4,380 rows

WITH dates AS (
    SELECT
        date_key,
        ROW_NUMBER() OVER (ORDER BY date_key) - 1 AS day_no
    FROM dim_date
    WHERE date_key >= DATE '2025-01-01'
      AND date_key < DATE '2026-01-01'
),
products AS (
    SELECT
        product_key,
        selling_price,
        ROW_NUMBER() OVER (ORDER BY product_key) - 1 AS product_no
    FROM dim_product
),
venue AS (
    SELECT store_key
    FROM dim_store
    WHERE store_name = 'The London Table'
)
INSERT INTO fact_sales (
    date_key, store_key, product_key,
    quantity_sold, gross_revenue,
    discount_amount, net_revenue
)
SELECT
    d.date_key,
    v.store_key,
    p.product_key,
    q.qty,
    ROUND(q.qty * p.selling_price, 2),
    ROUND(q.qty * p.selling_price
          * (MOD(d.day_no + p.product_no, 5) * 0.01), 2),
    ROUND(
        q.qty * p.selling_price
        - q.qty * p.selling_price
          * (MOD(d.day_no + p.product_no, 5) * 0.01),
        2
    )
FROM dates d
CROSS JOIN products p
CROSS JOIN venue v
CROSS JOIN LATERAL (
    SELECT (2 + MOD(d.day_no * 3 + p.product_no * 2, 5))::integer AS qty
) q;


-- 2. LABOUR: 365 days x 3 shifts = 1,095 rows

WITH dates AS (
    SELECT
        date_key,
        ROW_NUMBER() OVER (ORDER BY date_key) - 1 AS day_no
    FROM dim_date
    WHERE date_key >= DATE '2025-01-01'
      AND date_key < DATE '2026-01-01'
),
venue AS (
    SELECT store_key
    FROM dim_store
    WHERE store_name = 'The London Table'
),
shifts AS (
    SELECT generate_series(0, 2) AS shift_no
),
employee_count AS (
    SELECT COUNT(*) AS total
    FROM dim_employee
)
INSERT INTO fact_labour (
    date_key, store_key, employee_key,
    shift_name, scheduled_hours, hourly_rate, labour_cost
)
SELECT
    d.date_key,
    v.store_key,
    e.employee_key,
    CASE s.shift_no
        WHEN 0 THEN 'Breakfast'
        WHEN 1 THEN 'Lunch'
        ELSE 'Dinner'
    END,
    h.hours,
    e.hourly_rate,
    ROUND(h.hours * e.hourly_rate, 2)
FROM dates d
CROSS JOIN shifts s
CROSS JOIN venue v
CROSS JOIN employee_count ec
CROSS JOIN LATERAL (
    SELECT employee_key, hourly_rate
    FROM dim_employee
    ORDER BY employee_key
    OFFSET MOD(d.day_no * 3 + s.shift_no, ec.total)
    LIMIT 1
) e
CROSS JOIN LATERAL (
    SELECT (4.0 + MOD(d.day_no + s.shift_no, 5) * 0.5)::numeric(6,2) AS hours
) h;


-- 3. PURCHASES: exactly 910 purchase lines

WITH purchase_numbers AS (
    SELECT generate_series(0, 909) AS n
),
products AS (
    SELECT
        product_key,
        selling_price,
        ROW_NUMBER() OVER (ORDER BY product_key) - 1 AS product_no
    FROM dim_product
),
suppliers AS (
    SELECT
        supplier_key,
        ROW_NUMBER() OVER (ORDER BY supplier_key) - 1 AS supplier_no
    FROM dim_supplier
),
venue AS (
    SELECT store_key
    FROM dim_store
    WHERE store_name = 'The London Table'
)
INSERT INTO fact_purchases (
    date_key, store_key, supplier_key,
    product_key, quantity_purchased,
    unit_cost, purchase_value
)
SELECT
    DATE '2025-01-01'
        + FLOOR(pn.n * 365.0 / 910)::integer,
    v.store_key,
    s.supplier_key,
    p.product_key,
    q.quantity,
    ROUND(p.selling_price * 0.30, 2),
    ROUND(q.quantity * p.selling_price * 0.30, 2)
FROM purchase_numbers pn
CROSS JOIN venue v
JOIN products p
    ON p.product_no = MOD(pn.n * 7, 12)
JOIN suppliers s
    ON s.supplier_no = MOD(pn.n, 5)
CROSS JOIN LATERAL (
    SELECT (20 + MOD(pn.n * 7, 31))::numeric(12,2) AS quantity
) q;


-- 4. INVENTORY: 365 days x 12 products = 4,380 rows
-- Opening stock carries forward the previous day's closing stock.
-- Receipts are linked to the actual purchase records.

WITH dates AS (
    SELECT
        date_key,
        ROW_NUMBER() OVER (ORDER BY date_key) - 1 AS day_no
    FROM dim_date
    WHERE date_key >= DATE '2025-01-01'
      AND date_key < DATE '2026-01-01'
),
products AS (
    SELECT
        product_key,
        ROW_NUMBER() OVER (ORDER BY product_key) - 1 AS product_no
    FROM dim_product
),
venue AS (
    SELECT store_key
    FROM dim_store
    WHERE store_name = 'The London Table'
),
sales AS (
    SELECT
        date_key,
        product_key,
        SUM(quantity_sold)::numeric(12,2) AS units_sold
    FROM fact_sales
    GROUP BY date_key, product_key
),
purchases AS (
    SELECT
        date_key,
        product_key,
        SUM(quantity_purchased)::numeric(12,2) AS received_stock
    FROM fact_purchases
    GROUP BY date_key, product_key
),
movements AS (
    SELECT
        d.date_key,
        d.day_no,
        p.product_key,
        p.product_no,
        COALESCE(pu.received_stock, 0)::numeric(12,2) AS received_stock,
        COALESCE(sa.units_sold, 0)::numeric(12,2) AS units_sold,
        (MOD(d.day_no + p.product_no, 3) * 0.25)::numeric(12,2) AS waste_units
    FROM dates d
    CROSS JOIN products p
    CROSS JOIN venue v
    LEFT JOIN sales sa
        ON sa.date_key = d.date_key
       AND sa.product_key = p.product_key
    LEFT JOIN purchases pu
        ON pu.date_key = d.date_key
       AND pu.product_key = p.product_key
),
balances AS (
    SELECT
        *,
        (
            100
            + COALESCE(
                SUM(received_stock - units_sold - waste_units)
                OVER (
                    PARTITION BY product_key
                    ORDER BY date_key
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                ),
                0
            )
        )::numeric(12,2) AS opening_stock
    FROM movements
),
closing AS (
    SELECT
        *,
        (
            opening_stock + received_stock
            - units_sold - waste_units
        )::numeric(12,2) AS closing_stock
    FROM balances
),
venue_key AS (
    SELECT store_key
    FROM dim_store
    WHERE store_name = 'The London Table'
)
INSERT INTO fact_inventory (
    date_key, store_key, product_key,
    opening_stock, received_stock,
    units_sold, waste_units, closing_stock,
    counted_stock, stock_variance
)
SELECT
    c.date_key,
    v.store_key,
    c.product_key,
    c.opening_stock,
    c.received_stock,
    c.units_sold,
    c.waste_units,
    c.closing_stock,
    ROUND(c.closing_stock + variance.amount, 2),
    variance.amount
FROM closing c
CROSS JOIN venue_key v
CROSS JOIN LATERAL (
    SELECT
        CASE MOD(c.day_no + c.product_no, 5)
            WHEN 0 THEN -0.50
            WHEN 1 THEN  0.50
            ELSE 0.00
        END::numeric(12,2) AS amount
) variance;


-- 5. Validate generated row counts

SELECT 'fact_sales' AS table_name, COUNT(*) AS row_count
FROM fact_sales
WHERE date_key >= DATE '2025-01-01'
  AND date_key < DATE '2026-01-01'

UNION ALL

SELECT 'fact_labour', COUNT(*)
FROM fact_labour
WHERE date_key >= DATE '2025-01-01'
  AND date_key < DATE '2026-01-01'

UNION ALL

SELECT 'fact_purchases', COUNT(*)
FROM fact_purchases
WHERE date_key >= DATE '2025-01-01'
  AND date_key < DATE '2026-01-01'

UNION ALL

SELECT 'fact_inventory', COUNT(*)
FROM fact_inventory
WHERE date_key >= DATE '2025-01-01'
  AND date_key < DATE '2026-01-01';

COMMIT;
