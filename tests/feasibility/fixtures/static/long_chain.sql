WITH order_seed AS (
  SELECT order_id, customer_id, amount, region
  FROM ops.orders
)
, order_stage_01 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_seed
)

, order_stage_02 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_01
)

, order_stage_03 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_02
)

, order_stage_04 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_03
)

, order_stage_05 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_04
)

, order_stage_06 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_05
)

, order_stage_07 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_06
)

, order_stage_08 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_07
)

, order_stage_09 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_08
)

, order_stage_10 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_09
)

, order_stage_11 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_10
)

, order_stage_12 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_11
)

, order_stage_13 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_12
)

, order_stage_14 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_13
)

, order_stage_15 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_14
)

, order_stage_16 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_15
)

, order_stage_17 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_16
)

, order_stage_18 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_17
)

, order_stage_19 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_18
)

, order_stage_20 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_19
)

, order_stage_21 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_20
)

, order_stage_22 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_21
)

, order_stage_23 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_22
)

, order_stage_24 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_23
)

, order_stage_25 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_24
)

, order_stage_26 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_25
)

, order_stage_27 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_26
)

, order_stage_28 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_27
)

, order_stage_29 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_28
)

, order_stage_30 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_29
)

, order_stage_31 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_30
)

, order_stage_32 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_31
)

, order_stage_33 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_32
)

, order_stage_34 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_33
)

, order_stage_35 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_34
)

, order_stage_36 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_35
)

, order_stage_37 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_36
)

, order_stage_38 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_37
)

, order_stage_39 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_38
)

, order_stage_40 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_39
)

, order_stage_41 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_40
)

, order_stage_42 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_41
)

, order_stage_43 AS (
  SELECT order_id, customer_id, amount, region
  FROM order_stage_42
)

, a AS (
  SELECT order_id, customer_id, amount, region FROM order_stage_43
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
