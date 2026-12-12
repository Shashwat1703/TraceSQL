WITH pending AS (
    SELECT t.amount, t.member_id
    FROM {{ unresolved_orders }} AS t
)
SELECT SUM(p.amount)
FROM pending AS p
JOIN ops.members AS m ON m.member_id = p.member_id;

SELECT i.* FROM ops.independent AS i;
