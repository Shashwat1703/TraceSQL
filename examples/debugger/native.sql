SELECT CAST(date_trunc('month', t.tx_date) AS DATE) AS sales_month,
       t.product, m.territory, SUM(t.amount) AS total
FROM transactions AS t
JOIN mappings AS m ON m.customer_id = t.customer_id
GROUP BY CAST(date_trunc('month', t.tx_date) AS DATE), t.product, m.territory
