WITH posted AS (
    SELECT id, quarter, entity, product, amount FROM ledger WHERE state = 'posted'
), catalog AS (
    SELECT sku, flag FROM product_map
), mapped AS (
    SELECT s.id, s.quarter, s.entity, s.product, s.amount, c.flag
    FROM posted s LEFT JOIN catalog c ON s.product = c.sku
), eligible AS (
    SELECT entity FROM approvals WHERE decision = 'yes'
), permitted AS (
    SELECT m.id, m.quarter, m.entity, m.product, m.amount, m.flag
    FROM mapped m INNER JOIN eligible e ON m.entity = e.entity
), filtered AS (
    SELECT id, quarter, entity, product, amount FROM permitted WHERE flag = 'Y'
)
SELECT quarter, entity, product, SUM(amount) AS total
FROM filtered GROUP BY quarter, entity, product
