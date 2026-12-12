-- left_filter | Run in a fresh in-memory DuckDB session. No parameters.
-- Business key: booking_id. Comparator: pre-filter join output.
CREATE TABLE bookings (booking_id VARCHAR, lane VARCHAR, code VARCHAR);
INSERT INTO bookings VALUES ('K1','A','X'), ('K2','B','Y'), ('K3','C','Z'), ('K4','D',NULL);
CREATE TABLE fees (code VARCHAR, cost DECIMAL(12,2));
INSERT INTO fees VALUES ('X', NULL), ('Z', 0), (NULL, 12.25);
BEGIN TRANSACTION READ ONLY;
-- Begin observations
-- Original baseline
SELECT b.lane, SUM(f.cost) AS billed
FROM bookings AS b LEFT JOIN fees AS f ON b.code = f.code
WHERE f.code = 'Z'
GROUP BY b.lane ORDER BY b.lane;
-- input
SELECT "b"."booking_id" FROM "bookings" AS "b";
-- right_input
SELECT "f"."code" FROM "fees" AS "f";
-- partners
SELECT "b"."booking_id", "f"."code" IS NOT NULL FROM "bookings" AS "b" LEFT JOIN "fees" AS "f" ON "b"."code" = "f"."code";
-- before_filter
SELECT "b"."booking_id", "b"."lane", "f"."cost", ("f"."code" = 'Z') FROM "bookings" AS "b" LEFT JOIN "fees" AS "f" ON "b"."code" = "f"."code";
-- contributions
SELECT "b"."booking_id", "b"."lane", "f"."cost" FROM "bookings" AS "b" LEFT JOIN "fees" AS "f" ON "b"."code" = "f"."code" WHERE "f"."code" = 'Z';
-- Original baseline again
SELECT b.lane, SUM(f.cost) AS billed
FROM bookings AS b LEFT JOIN fees AS f ON b.code = f.code
WHERE f.code = 'Z'
GROUP BY b.lane ORDER BY b.lane;
