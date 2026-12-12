-- changed | Run in a fresh in-memory DuckDB session. No parameters.
-- Business key: scan_id. Comparator: pre-filter population.
CREATE TABLE scans (
    scan_id VARCHAR, zone VARCHAR, status VARCHAR, units DECIMAL(12,2)
);
INSERT INTO scans VALUES ('S1', 'A', 'OK', 7), ('S2', 'A', 'BAD', 5),
    ('S3', 'B', NULL, 11), ('S4', 'A', 'OK', 3);
UPDATE scans SET status = 'OK', units = 11.25 WHERE scan_id = 'S3';
BEGIN TRANSACTION READ ONLY;
-- Begin observations
-- Original baseline
SELECT zone, SUM(units) AS units FROM scans WHERE status = 'OK' GROUP BY zone;
-- input
SELECT "scans"."scan_id" FROM "scans";
-- before_filter
SELECT "scans"."scan_id", "zone", "units", ("status" = 'OK') FROM "scans";
-- contributions
SELECT "scans"."scan_id", "zone", "units" FROM "scans" WHERE "status" = 'OK';
-- Original baseline again
SELECT zone, SUM(units) AS units FROM scans WHERE status = 'OK' GROUP BY zone;
