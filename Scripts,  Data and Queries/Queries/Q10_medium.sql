SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT sm.sm_type, COUNT(*) AS orders
FROM catalog_returns cr
JOIN date_dim d ON cr.cr_returned_date_sk = d.d_date_sk
JOIN ship_mode sm ON cr.cr_ship_mode_sk = sm.sm_ship_mode_sk
JOIN warehouse w ON cr.cr_warehouse_sk = w.w_warehouse_sk
WHERE d.d_year = 2001
  AND w.w_state = 'CA'
GROUP BY sm.sm_type
ORDER BY orders DESC
LIMIT 10;
