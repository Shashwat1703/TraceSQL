SELECT i.bay AS sector, SUM(i.quantity) AS kept
FROM intake AS i WHERE i.flag = 'OK' GROUP BY i.bay
