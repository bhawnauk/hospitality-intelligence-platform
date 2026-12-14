-- =============================================================
-- 07_reporting_views.sql
-- Daily-grain reporting views that feed the Metabase dashboard.
--
-- Every view keeps date_key so dashboard filters (period, month)
-- can be applied before aggregation. Monetary values are GBP.
-- =============================================================

SET search_path TO hospitality, public;


-- -------------------------------------------------------------
-- Average purchase cost per product unit.
-- Used to put a £ value on waste and stock variance.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW hospitality.v_product_unit_cost AS
SELECT
    p.product_key,
    p.product_name,
    p.category,
    p.selling_price,
    ROUND(
        SUM(fp.purchase_value) / NULLIF(SUM(fp.quantity_purchased), 0),
        2
    ) AS avg_unit_cost
FROM hospitality.dim_product p
LEFT JOIN hospitality.fact_purchases fp
    ON fp.product_key = p.product_key
GROUP BY p.product_key, p.product_name, p.category, p.selling_price;


-- -------------------------------------------------------------
-- One row per trading day: sales, labour, purchasing and waste.
-- The single source for headline KPIs and P&L-style trends.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW hospitality.v_daily_pnl AS
WITH sales AS (
    SELECT
        date_key,
        SUM(quantity_sold)   AS units_sold,
        SUM(gross_revenue)   AS gross_revenue,
        SUM(discount_amount) AS discounts,
        SUM(net_revenue)     AS net_revenue
    FROM hospitality.fact_sales
    GROUP BY date_key
),
labour AS (
    SELECT
        date_key,
        SUM(scheduled_hours) AS labour_hours,
        SUM(labour_cost)     AS labour_cost
    FROM hospitality.fact_labour
    GROUP BY date_key
),
purchases AS (
    SELECT
        date_key,
        SUM(purchase_value) AS purchasing_spend
    FROM hospitality.fact_purchases
    GROUP BY date_key
),
stock AS (
    SELECT
        i.date_key,
        SUM(i.waste_units)                          AS waste_units,
        SUM(i.waste_units * uc.avg_unit_cost)       AS waste_value,
        SUM(ABS(i.stock_variance))                  AS abs_variance_units,
        SUM(ABS(i.stock_variance) * uc.avg_unit_cost) AS abs_variance_value
    FROM hospitality.fact_inventory i
    JOIN hospitality.v_product_unit_cost uc
        ON uc.product_key = i.product_key
    GROUP BY i.date_key
)
SELECT
    d.date_key,
    d.year,
    d.month,
    d.month_name,
    d.day_name,
    EXTRACT(ISODOW FROM d.date_key)::integer      AS day_of_week,
    d.is_weekend,
    COALESCE(s.units_sold, 0)                    AS units_sold,
    COALESCE(s.gross_revenue, 0)                 AS gross_revenue,
    COALESCE(s.discounts, 0)                     AS discounts,
    COALESCE(s.net_revenue, 0)                   AS net_revenue,
    COALESCE(l.labour_hours, 0)                  AS labour_hours,
    COALESCE(l.labour_cost, 0)                   AS labour_cost,
    COALESCE(p.purchasing_spend, 0)              AS purchasing_spend,
    COALESCE(st.waste_units, 0)                  AS waste_units,
    COALESCE(st.waste_value, 0)                  AS waste_value,
    COALESCE(st.abs_variance_units, 0)           AS abs_variance_units,
    COALESCE(st.abs_variance_value, 0)           AS abs_variance_value
FROM hospitality.dim_date d
LEFT JOIN sales s      ON s.date_key  = d.date_key
LEFT JOIN labour l     ON l.date_key  = d.date_key
LEFT JOIN purchases p  ON p.date_key  = d.date_key
LEFT JOIN stock st     ON st.date_key = d.date_key
WHERE s.date_key IS NOT NULL
   OR l.date_key IS NOT NULL
   OR p.date_key IS NOT NULL
   OR st.date_key IS NOT NULL;


-- -------------------------------------------------------------
-- One row per product per day: demand, discounting and stock loss.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW hospitality.v_product_daily AS
SELECT
    i.date_key,
    uc.product_key,
    uc.product_name,
    uc.category,
    COALESCE(s.quantity_sold, 0)                         AS units_sold,
    COALESCE(s.gross_revenue, 0)                         AS gross_revenue,
    COALESCE(s.discount_amount, 0)                       AS discounts,
    COALESCE(s.net_revenue, 0)                           AS net_revenue,
    i.closing_stock,
    i.waste_units,
    i.waste_units * uc.avg_unit_cost                     AS waste_value,
    i.stock_variance,
    ABS(i.stock_variance) * uc.avg_unit_cost             AS abs_variance_value
FROM hospitality.fact_inventory i
JOIN hospitality.v_product_unit_cost uc
    ON uc.product_key = i.product_key
LEFT JOIN (
    SELECT
        date_key,
        product_key,
        SUM(quantity_sold)   AS quantity_sold,
        SUM(gross_revenue)   AS gross_revenue,
        SUM(discount_amount) AS discount_amount,
        SUM(net_revenue)     AS net_revenue
    FROM hospitality.fact_sales
    GROUP BY date_key, product_key
) s
    ON s.date_key = i.date_key
   AND s.product_key = i.product_key;
