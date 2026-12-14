-- =============================================================
-- 01_schema.sql
-- Star schema for the hospitality warehouse: five dimension tables,
-- four daily-grain fact tables and date indexes. Safe to re-run.
-- =============================================================

CREATE SCHEMA IF NOT EXISTS hospitality;
SET search_path TO hospitality, public;

-- DIMENSION TABLES

CREATE TABLE IF NOT EXISTS dim_date (
    date_key DATE PRIMARY KEY,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL,
    month_name VARCHAR(20) NOT NULL,
    day_of_month INTEGER NOT NULL,
    day_name VARCHAR(20) NOT NULL,
    week_number INTEGER NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_store (
    store_key INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_name VARCHAR(100) NOT NULL,
    city VARCHAR(100) NOT NULL,
    country VARCHAR(100) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_product (
    product_key INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_name VARCHAR(100) NOT NULL,
    category VARCHAR(50) NOT NULL,
    selling_price NUMERIC(10,2) NOT NULL CHECK (selling_price >= 0)
);

CREATE TABLE IF NOT EXISTS dim_employee (
    employee_key INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    employee_name VARCHAR(100) NOT NULL,
    job_role VARCHAR(50) NOT NULL,
    employment_type VARCHAR(30) NOT NULL,
    hourly_rate NUMERIC(10,2) NOT NULL CHECK (hourly_rate >= 0)
);

CREATE TABLE IF NOT EXISTS dim_supplier (
    supplier_key INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    supplier_name VARCHAR(100) NOT NULL,
    supplier_category VARCHAR(50) NOT NULL
);

-- FACT TABLES

CREATE TABLE IF NOT EXISTS fact_sales (
    sales_key BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date_key DATE NOT NULL REFERENCES dim_date(date_key),
    store_key INTEGER NOT NULL REFERENCES dim_store(store_key),
    product_key INTEGER NOT NULL REFERENCES dim_product(product_key),
    quantity_sold INTEGER NOT NULL CHECK (quantity_sold >= 0),
    gross_revenue NUMERIC(12,2) NOT NULL CHECK (gross_revenue >= 0),
    discount_amount NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    net_revenue NUMERIC(12,2) NOT NULL CHECK (net_revenue >= 0)
);

CREATE TABLE IF NOT EXISTS fact_labour (
    labour_key BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date_key DATE NOT NULL REFERENCES dim_date(date_key),
    store_key INTEGER NOT NULL REFERENCES dim_store(store_key),
    employee_key INTEGER NOT NULL REFERENCES dim_employee(employee_key),
    shift_name VARCHAR(30) NOT NULL,
    scheduled_hours NUMERIC(6,2) NOT NULL CHECK (scheduled_hours >= 0),
    hourly_rate NUMERIC(10,2) NOT NULL CHECK (hourly_rate >= 0),
    labour_cost NUMERIC(12,2) NOT NULL CHECK (labour_cost >= 0)
);

CREATE TABLE IF NOT EXISTS fact_purchases (
    purchase_key BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date_key DATE NOT NULL REFERENCES dim_date(date_key),
    store_key INTEGER NOT NULL REFERENCES dim_store(store_key),
    supplier_key INTEGER NOT NULL REFERENCES dim_supplier(supplier_key),
    product_key INTEGER NOT NULL REFERENCES dim_product(product_key),
    quantity_purchased NUMERIC(12,2) NOT NULL CHECK (quantity_purchased >= 0),
    unit_cost NUMERIC(10,2) NOT NULL CHECK (unit_cost >= 0),
    purchase_value NUMERIC(12,2) NOT NULL CHECK (purchase_value >= 0)
);

CREATE TABLE IF NOT EXISTS fact_inventory (
    inventory_key BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date_key DATE NOT NULL REFERENCES dim_date(date_key),
    store_key INTEGER NOT NULL REFERENCES dim_store(store_key),
    product_key INTEGER NOT NULL REFERENCES dim_product(product_key),
    opening_stock NUMERIC(12,2) NOT NULL DEFAULT 0,
    received_stock NUMERIC(12,2) NOT NULL DEFAULT 0,
    units_sold NUMERIC(12,2) NOT NULL DEFAULT 0,
    waste_units NUMERIC(12,2) NOT NULL DEFAULT 0,
    closing_stock NUMERIC(12,2) NOT NULL DEFAULT 0,
    counted_stock NUMERIC(12,2),
    stock_variance NUMERIC(12,2)
);

-- INDEXES

CREATE INDEX IF NOT EXISTS idx_sales_date
    ON fact_sales(date_key);

CREATE INDEX IF NOT EXISTS idx_labour_date
    ON fact_labour(date_key);

CREATE INDEX IF NOT EXISTS idx_purchases_date
    ON fact_purchases(date_key);

CREATE INDEX IF NOT EXISTS idx_inventory_date
    ON fact_inventory(date_key);
