-- =============================================================
-- 02_seed_data.sql
-- Seeds the dimensions: 2025 calendar, the venue, 12 menu items,
-- 12 employees and 5 suppliers (all fictional). Safe to re-run.
-- =============================================================

SET search_path TO hospitality, public;

-- 1. Calendar: every date in 2025
INSERT INTO dim_date (
    date_key, year, month, month_name,
    day_of_month, day_name, week_number, is_weekend
)
SELECT
    d::date,
    EXTRACT(YEAR FROM d)::integer,
    EXTRACT(MONTH FROM d)::integer,
    TRIM(TO_CHAR(d, 'Month')),
    EXTRACT(DAY FROM d)::integer,
    TRIM(TO_CHAR(d, 'Day')),
    EXTRACT(WEEK FROM d)::integer,
    EXTRACT(ISODOW FROM d)::integer IN (6, 7)
FROM generate_series(
    '2025-01-01'::date,
    '2025-12-31'::date,
    '1 day'::interval
) AS dates(d)
ON CONFLICT (date_key) DO NOTHING;


-- 2. One fictional London venue
INSERT INTO dim_store (store_name, city, country)
SELECT 'The London Table', 'London', 'United Kingdom'
WHERE NOT EXISTS (
    SELECT 1 FROM dim_store
    WHERE store_name = 'The London Table'
);


-- 3. Twelve products
INSERT INTO dim_product (product_name, category, selling_price)
SELECT v.product_name, v.category, v.selling_price
FROM (VALUES
    ('Classic Burger', 'Mains', 15.50),
    ('Grilled Chicken', 'Mains', 17.00),
    ('Fish and Chips', 'Mains', 16.50),
    ('Mushroom Risotto', 'Mains', 14.50),
    ('Caesar Salad', 'Starters', 9.50),
    ('Tomato Soup', 'Starters', 7.00),
    ('Garlic Bread', 'Sides', 5.50),
    ('Skinny Fries', 'Sides', 4.50),
    ('Chocolate Brownie', 'Desserts', 7.50),
    ('Sticky Toffee Pudding', 'Desserts', 8.00),
    ('Fresh Lemonade', 'Drinks', 4.00),
    ('Flat White', 'Drinks', 3.50)
) AS v(product_name, category, selling_price)
WHERE NOT EXISTS (
    SELECT 1 FROM dim_product p
    WHERE p.product_name = v.product_name
);


-- 4. Twelve fictional employees
INSERT INTO dim_employee (
    employee_name, job_role, employment_type, hourly_rate
)
SELECT v.employee_name, v.job_role, v.employment_type, v.hourly_rate
FROM (VALUES
    ('Alex Morgan', 'Manager', 'Full-time', 18.00),
    ('Jamie Taylor', 'Supervisor', 'Full-time', 15.50),
    ('Sam Patel', 'Head Chef', 'Full-time', 17.50),
    ('Jordan Reed', 'Chef', 'Full-time', 14.50),
    ('Casey Brown', 'Chef', 'Part-time', 13.50),
    ('Riley Clarke', 'Kitchen Porter', 'Part-time', 12.50),
    ('Morgan Lee', 'Waiter', 'Full-time', 12.50),
    ('Taylor Green', 'Waiter', 'Part-time', 12.50),
    ('Charlie Wilson', 'Waiter', 'Part-time', 12.50),
    ('Drew Hall', 'Bartender', 'Full-time', 13.50),
    ('Avery King', 'Bartender', 'Part-time', 12.50),
    ('Robin Scott', 'Host', 'Part-time', 12.50)
) AS v(employee_name, job_role, employment_type, hourly_rate)
WHERE NOT EXISTS (
    SELECT 1 FROM dim_employee e
    WHERE e.employee_name = v.employee_name
);


-- 5. Five fictional suppliers
INSERT INTO dim_supplier (supplier_name, supplier_category)
SELECT v.supplier_name, v.supplier_category
FROM (VALUES
    ('Fresh Fields Produce', 'Fruit and Vegetables'),
    ('Prime Meat Co', 'Meat'),
    ('Ocean Catch Seafood', 'Seafood'),
    ('Dairy Best Supplies', 'Dairy'),
    ('Citywide Food Wholesale', 'Dry Goods and Beverages')
) AS v(supplier_name, supplier_category)
WHERE NOT EXISTS (
    SELECT 1 FROM dim_supplier s
    WHERE s.supplier_name = v.supplier_name
);

-- Show the number of records inserted or already present
SELECT 'dim_date' AS table_name, COUNT(*) AS row_count FROM dim_date
UNION ALL
SELECT 'dim_store', COUNT(*) FROM dim_store
UNION ALL
SELECT 'dim_product', COUNT(*) FROM dim_product
UNION ALL
SELECT 'dim_employee', COUNT(*) FROM dim_employee
UNION ALL
SELECT 'dim_supplier', COUNT(*) FROM dim_supplier;