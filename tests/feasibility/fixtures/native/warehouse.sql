SELECT zone, SUM(units) AS units FROM scans WHERE status = 'OK' GROUP BY zone
