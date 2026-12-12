WITH a AS (
  SELECT order_id, customer_id, amount, region FROM ops.orders
)
SELECT a.region, SUM(a.amount) AS total
FROM a
JOIN (
  WITH a AS (SELECT customer_id FROM ops.members)
  SELECT customer_id FROM a AS m
  WHERE EXISTS (
    SELECT 1 FROM ops.events AS e WHERE e.customer_id = m.customer_id
  )
) AS active ON active.customer_id = a.customer_id
WHERE a.amount > :min_amount
GROUP BY a.region;
SELECT * FROM {{ relation }};
SELECT i.*, 'café;literal' AS label FROM ops.independent AS i; -- ; in comment
