SELECT b.lane, SUM(f.cost) AS billed
FROM bookings AS b LEFT JOIN fees AS f ON b.code = f.code
WHERE f.code = 'Z'
GROUP BY b.lane ORDER BY b.lane
