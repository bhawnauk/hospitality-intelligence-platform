-- =============================================================
-- 03_views.sql
-- v_daily_kpis: daily sales and labour totals with labour % of sales.
-- =============================================================

CREATE OR REPLACE VIEW hospitality.v_daily_kpis AS
WITH sales AS (
    SELECT
        date_key,
        store_key,
        SUM(quantity_sold) AS units_sold,
        SUM(gross_revenue) AS gross_revenue,
        SUM(discount_amount) AS discounts,
        SUM(net_revenue) AS net_revenue
    FROM hospitality.fact_sales
    GROUP BY date_key, store_key
),
labour AS (
    SELECT
        date_key,
        store_key,
        SUM(scheduled_hours) AS labour_hours,
        SUM(labour_cost) AS labour_cost
    FROM hospitality.fact_labour
    GROUP BY date_key, store_key
)
SELECT
    s.date_key,
    s.store_key,
    s.units_sold,
    s.gross_revenue,
    s.discounts,
    s.net_revenue,
    COALESCE(l.labour_hours, 0) AS labour_hours,
    COALESCE(l.labour_cost, 0) AS labour_cost,
    ROUND(
        COALESCE(l.labour_cost, 0) /
        NULLIF(s.net_revenue, 0) * 100,
        2
    ) AS labour_percentage
FROM sales s
LEFT JOIN labour l
    ON s.date_key = l.date_key
    AND s.store_key = l.store_key;
