-- =============================================================
-- 07_targets_and_events.sql
-- KPI targets, dated business events (e.g. the rota change) and
-- v_labour_vs_target, which tracks labour % against target by rota phase.
-- Safe to re-run.
-- =============================================================

SET search_path TO hospitality, public;

-- KPI targets, effective from a date. A new row with a later
-- effective_from replaces the previous target from that day on.
CREATE TABLE IF NOT EXISTS kpi_target (
    kpi_name       VARCHAR(50)  NOT NULL,
    effective_from DATE         NOT NULL,
    target_value   NUMERIC(8,4) NOT NULL,
    description    TEXT,
    PRIMARY KEY (kpi_name, effective_from)
);

INSERT INTO kpi_target (kpi_name, effective_from, target_value, description)
VALUES
    ('labour_pct',     DATE '2025-01-01', 0.3200,
     'Labour cost as a share of net sales'),
    ('purchasing_pct', DATE '2025-01-01', 0.3200,
     'Purchasing spend as a share of net sales'),
    ('prime_cost_pct', DATE '2025-01-01', 0.6500,
     'Labour plus purchasing as a share of net sales')
ON CONFLICT (kpi_name, effective_from) DO UPDATE
SET target_value = EXCLUDED.target_value,
    description  = EXCLUDED.description;


-- Things that happened, so dashboards and reports can explain changes.
CREATE TABLE IF NOT EXISTS business_events (
    event_date  DATE        NOT NULL,
    event_type  VARCHAR(30) NOT NULL,
    event_name  VARCHAR(100) NOT NULL,
    description TEXT,
    PRIMARY KEY (event_date, event_name)
);

INSERT INTO business_events (event_date, event_type, event_name, description)
VALUES
    (DATE '2025-05-01', 'labour', 'Rota drift begins',
     'Extra hours added to the rota each month without reference to sales.'),
    (DATE '2025-09-01', 'labour', 'Demand-led rota introduced',
     'Hours set by expected trade: shorter Sun–Thu shifts, longer Fri/Sat, more cover in Nov–Dec.'),
    (DATE '2025-07-01', 'purchasing', 'Supplier price rise (+5%)',
     'Suppliers raised unit costs by about 5%.'),
    (DATE '2025-10-01', 'purchasing', 'Supplier price rise (+10% vs Jan)',
     'Second supplier increase, about 10% above January prices.')
ON CONFLICT (event_date, event_name) DO UPDATE
SET event_type  = EXCLUDED.event_type,
    description = EXCLUDED.description;


-- Daily labour against target, labelled with the rota phase in force.
CREATE OR REPLACE VIEW hospitality.v_labour_vs_target AS
SELECT
    p.date_key,
    p.day_name,
    p.day_of_week,
    p.net_revenue,
    p.labour_hours,
    p.labour_cost,
    t.target_value AS labour_target_pct,
    ROUND(p.net_revenue * t.target_value, 2) AS labour_budget,
    CASE
        WHEN p.date_key < DATE '2025-05-01' THEN '1. Original rota'
        WHEN p.date_key < DATE '2025-09-01' THEN '2. Rota drift'
        ELSE '3. Demand-led rota'
    END AS rota_phase
FROM hospitality.v_daily_pnl p
JOIN LATERAL (
    SELECT target_value
    FROM hospitality.kpi_target
    WHERE kpi_name = 'labour_pct'
      AND effective_from <= p.date_key
    ORDER BY effective_from DESC
    LIMIT 1
) t ON TRUE;
