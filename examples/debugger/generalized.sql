WITH sales AS (
    SELECT tx_id, tx_date, product, customer_id, amount
    FROM transactions
), assigned AS (
    SELECT s.tx_id, s.tx_date, s.product, m.territory, s.amount
    FROM sales s INNER JOIN mappings m ON s.customer_id = m.customer_id
)
SELECT tx_date, product, territory, SUM(amount) AS total
FROM assigned
GROUP BY tx_date, product, territory;
