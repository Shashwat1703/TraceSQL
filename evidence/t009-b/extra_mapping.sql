-- extra_mapping | Run in a fresh in-memory DuckDB session. No parameters.
-- Business key: tx_id. Comparator: A07 fixture policy.
CREATE TABLE transactions (
    tx_id VARCHAR, tx_date DATE, product VARCHAR, customer_id VARCHAR, amount DECIMAL(12,2)
);
INSERT INTO transactions VALUES
    ('T001', '2026-11-05', 'P001', 'C001', 10000),
    ('T002', '2026-11-12', 'P001', 'C002', 20000),
    ('T003', '2026-11-20', 'P001', 'C003', 5000);
CREATE TABLE mappings (customer_id VARCHAR, territory VARCHAR);
INSERT INTO mappings VALUES ('C001', 'North'), ('C001', 'North'), ('C003', 'North');
INSERT INTO mappings VALUES ('C003', 'North');
BEGIN TRANSACTION READ ONLY;
-- Begin observations
-- Original baseline
SELECT CAST(date_trunc('month', t.tx_date) AS DATE) AS sales_month,
       t.product, m.territory, SUM(t.amount) AS total
FROM transactions AS t
JOIN mappings AS m ON m.customer_id = t.customer_id
GROUP BY CAST(date_trunc('month', t.tx_date) AS DATE), t.product, m.territory;
-- input
SELECT "t"."tx_id" FROM "transactions" AS "t";
-- right_input
SELECT "m"."customer_id" FROM "mappings" AS "m";
-- partners
SELECT "t"."tx_id", "m"."customer_id" IS NOT NULL FROM "transactions" AS "t" LEFT JOIN "mappings" AS "m" ON "m"."customer_id" = "t"."customer_id";
-- before_filter
SELECT "t"."tx_id", CAST(DATE_TRUNC('MONTH', "t"."tx_date") AS DATE), "t"."product", "m"."territory", "t"."amount", (TRUE) FROM "transactions" AS "t" JOIN "mappings" AS "m" ON "m"."customer_id" = "t"."customer_id";
-- contributions
SELECT "t"."tx_id", CAST(DATE_TRUNC('MONTH', "t"."tx_date") AS DATE), "t"."product", "m"."territory", "t"."amount" FROM "transactions" AS "t" JOIN "mappings" AS "m" ON "m"."customer_id" = "t"."customer_id";
-- Original baseline again
SELECT CAST(date_trunc('month', t.tx_date) AS DATE) AS sales_month,
       t.product, m.territory, SUM(t.amount) AS total
FROM transactions AS t
JOIN mappings AS m ON m.customer_id = t.customer_id
GROUP BY CAST(date_trunc('month', t.tx_date) AS DATE), t.product, m.territory;
