-- renamed | Run in a fresh in-memory DuckDB session. No parameters.
-- Business key: event_id. Comparator: pre-filter population.
CREATE TABLE intake (
    event_id VARCHAR, bay VARCHAR, flag VARCHAR, quantity DECIMAL(12,2)
);
INSERT INTO intake VALUES ('S1', 'A', 'OK', 7), ('S2', 'A', 'BAD', 5),
    ('S3', 'B', NULL, 11), ('S4', 'A', 'OK', 3);
BEGIN TRANSACTION READ ONLY;
-- Begin observations
-- Original baseline
SELECT i.bay AS sector, SUM(i.quantity) AS kept
FROM intake AS i WHERE i.flag = 'OK' GROUP BY i.bay;
-- input
SELECT "i"."event_id" FROM "intake" AS "i";
-- before_filter
SELECT "i"."event_id", "i"."bay", "i"."quantity", ("i"."flag" = 'OK') FROM "intake" AS "i";
-- contributions
SELECT "i"."event_id", "i"."bay", "i"."quantity" FROM "intake" AS "i" WHERE "i"."flag" = 'OK';
-- Original baseline again
SELECT i.bay AS sector, SUM(i.quantity) AS kept
FROM intake AS i WHERE i.flag = 'OK' GROUP BY i.bay;
