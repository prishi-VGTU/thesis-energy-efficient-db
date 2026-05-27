SET statement_timeout = '60s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT w.w_warehouse_sk, w.w_warehouse_name, a.ca_city, a.ca_state
FROM warehouse w
JOIN customer_address a
  ON w.w_zip = a.ca_zip
WHERE a.ca_state = 'NY'
LIMIT 1000;
