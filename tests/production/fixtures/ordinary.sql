SELECT o.order_id, o.amount
FROM ops.orders AS o
WHERE o.amount > 0;
