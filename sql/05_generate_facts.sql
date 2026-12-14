-- =============================================================
-- 05_generate_facts.sql
-- Generates all 2025 fact data (sales, labour, purchases, inventory)
-- from arithmetic patterns, so every build produces the same numbers.
-- Deletes and rebuilds 2025 rows inside one transaction. Safe to re-run.
-- =============================================================

BEGIN;

SET search_path TO hospitality, public;

-- Clear existing 2025 fact data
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


-- 1. SALES: weekday, weekend and seasonal demand

WITH dates AS (
    SELECT
        date_key,
        ROW_NUMBER() OVER (ORDER BY date_key) - 1 AS day_no,
        EXTRACT(ISODOW FROM date_key)::integer AS day_of_week,
        EXTRACT(MONTH FROM date_key)::integer AS month_no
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
    ROUND(q.qty * p.selling_price * discount.discount_rate, 2),
    ROUND(
        q.qty * p.selling_price
        * (1 - discount.discount_rate),
        2
    )
FROM dates d
CROSS JOIN products p
CROSS JOIN venue v
CROSS JOIN LATERAL (
    SELECT GREATEST(
        1,
        2
        + MOD(d.day_no * 3 + p.product_no * 2, 4)
        + CASE WHEN d.day_of_week IN (5, 6) THEN 2 ELSE 0 END
        + CASE
            WHEN d.month_no = 1 THEN -1
            WHEN d.month_no IN (6, 7, 8, 11) THEN 1
            WHEN d.month_no = 12 THEN 2
            ELSE 0
          END
        + CASE
            WHEN MOD(d.day_no + p.product_no, 29) = 0 THEN 2
            ELSE 0
          END
    )::integer AS qty
) q
CROSS JOIN LATERAL (
    SELECT (
        MOD(d.day_no + p.product_no * 2, 5) * 0.01
    )::numeric(5,4) AS discount_rate
) discount;


-- 2. LABOUR: a rota story in three phases (simulated)
--    Jan–Apr  Original rota: the same 12 hours every day, whatever the demand.
--    May–Aug  Rota drift: 1.5 extra hours a day each month, not linked to
--             trade, so labour cost rises month after month.
--    Sep–Dec  Demand-led rota (from 2025-09-01, see business_events):
--             9 hours Sun–Thu, 13.5 on Fri/Sat, more cover in Nov and Dec.
--    Day hours are split 25% / 35% / 40% across breakfast, lunch and
--    dinner, rounded to the half hour, with occasional overtime and
--    short shifts.

WITH dates AS (
    SELECT
        date_key,
        ROW_NUMBER() OVER (ORDER BY date_key) - 1 AS day_no,
        EXTRACT(ISODOW FROM date_key)::integer AS day_of_week,
        EXTRACT(MONTH FROM date_key)::integer AS month_no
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
    SELECT CASE
        -- Original rota: flat hours
        WHEN d.date_key < DATE '2025-05-01' THEN 12.0
        -- Rota drift: +1.5 hours a day per month from May
        WHEN d.date_key < DATE '2025-09-01' THEN 12.0 + 1.5 * (d.month_no - 4)
        -- Demand-led rota
        ELSE CASE WHEN d.day_of_week IN (5, 6) THEN 13.5 ELSE 9.0 END
             + CASE d.month_no WHEN 11 THEN 1.5 WHEN 12 THEN 3.0 ELSE 0 END
    END AS day_hours
) dh
CROSS JOIN LATERAL (
    SELECT GREATEST(
        1.0,
        ROUND(
            dh.day_hours
            * CASE s.shift_no WHEN 0 THEN 0.25 WHEN 1 THEN 0.35 ELSE 0.40 END
            * 2
        ) / 2
        + CASE
            WHEN MOD(d.day_no + s.shift_no * 7, 23) = 0 THEN 1.5
            WHEN MOD(d.day_no + s.shift_no * 5, 19) = 0 THEN -1.0
            ELSE 0
          END
    )::numeric(6,2) AS hours
) h;


-- 3. PURCHASES: 910 lines with supplier price changes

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
),
purchase_details AS (
    SELECT
        pn.n,
        DATE '2025-01-01'
            + FLOOR(pn.n * 365.0 / 910)::integer AS purchase_date,
        v.store_key,
        s.supplier_key,
        s.supplier_no,
        p.product_key,
        p.selling_price,
        (38 + MOD(pn.n * 7, 18))::numeric(12,2) AS quantity
    FROM purchase_numbers pn
    CROSS JOIN venue v
    JOIN products p
        ON p.product_no = MOD(pn.n * 7, 12)
    JOIN suppliers s
        ON s.supplier_no = MOD(pn.n, 5)
)
INSERT INTO fact_purchases (
    date_key, store_key, supplier_key,
    product_key, quantity_purchased,
    unit_cost, purchase_value
)
SELECT
    purchase_date,
    store_key,
    supplier_key,
    product_key,
    quantity,
    ROUND(
        selling_price * 0.30
        * (0.95 + supplier_no * 0.025)
        * CASE
            WHEN purchase_date >= DATE '2025-10-01' THEN 1.10
            WHEN purchase_date >= DATE '2025-07-01' THEN 1.05
            ELSE 1.00
          END,
        2
    ),
    ROUND(
        quantity * selling_price * 0.30
        * (0.95 + supplier_no * 0.025)
        * CASE
            WHEN purchase_date >= DATE '2025-10-01' THEN 1.10
            WHEN purchase_date >= DATE '2025-07-01' THEN 1.05
            ELSE 1.00
          END,
        2
    )
FROM purchase_details;


-- 4. INVENTORY: linked to actual sales and purchases
-- Opening stock carries forward previous closing stock.

WITH dates AS (
    SELECT
        date_key,
        ROW_NUMBER() OVER (ORDER BY date_key) - 1 AS day_no,
        EXTRACT(ISODOW FROM date_key)::integer AS day_of_week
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
        COALESCE(pu.received_stock, 0)::numeric(12,2)
            AS received_stock,
        COALESCE(sa.units_sold, 0)::numeric(12,2)
            AS units_sold,
        CASE
            WHEN MOD(d.day_no, 47) = 0 THEN 1.50
            WHEN d.day_of_week IN (5, 6)
                 AND MOD(d.day_no + p.product_no, 4) = 0
                THEN 0.75
            ELSE MOD(d.day_no + p.product_no, 3) * 0.25
        END::numeric(12,2) AS waste_units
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
                    ROWS BETWEEN UNBOUNDED PRECEDING
                    AND 1 PRECEDING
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
        CASE MOD(c.day_no * 3 + c.product_no * 2, 11)
            WHEN 0 THEN -1.00
            WHEN 1 THEN 1.00
            WHEN 2 THEN -0.50
            WHEN 3 THEN 0.50
            WHEN 4 THEN 0.25
            ELSE 0.00
        END::numeric(12,2) AS amount
) variance;


-- 5. Validate row counts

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
