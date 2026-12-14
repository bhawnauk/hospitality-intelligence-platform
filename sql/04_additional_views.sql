-- =============================================================
-- 04_additional_views.sql
-- Operational views for labour, inventory variance and purchasing.
-- =============================================================

-- Labour performance by employee and shift
CREATE OR REPLACE VIEW hospitality.v_labour_performance AS
SELECT
    l.date_key,
    l.store_key,
    l.employee_key,
    e.employee_name,
    e.job_role,
    l.shift_name,
    l.scheduled_hours,
    l.hourly_rate,
    l.labour_cost,
    ROUND(l.scheduled_hours * l.hourly_rate, 2)
        AS calculated_labour_cost
FROM hospitality.fact_labour l
LEFT JOIN hospitality.dim_employee e
    ON l.employee_key = e.employee_key;

-- Daily inventory and stock variance
CREATE OR REPLACE VIEW hospitality.v_inventory_variance AS
SELECT
    date_key,
    store_key,
    product_key,
    opening_stock,
    received_stock,
    units_sold,
    waste_units,
    closing_stock,
    counted_stock,
    stock_variance
FROM hospitality.fact_inventory;

-- Supplier purchasing analysis
CREATE OR REPLACE VIEW hospitality.v_purchase_analysis AS
SELECT
    p.date_key,
    p.store_key,
    p.supplier_key,
    s.supplier_name,
    s.supplier_category,
    p.product_key,
    p.quantity_purchased,
    p.unit_cost,
    p.purchase_value
FROM hospitality.fact_purchases p
LEFT JOIN hospitality.dim_supplier s
    ON p.supplier_key = s.supplier_key;
