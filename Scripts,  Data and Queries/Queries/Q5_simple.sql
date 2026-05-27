SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT s.s_store_sk, s.s_store_name, a.ca_city, a.ca_state
FROM store s
JOIN customer_address a
  ON s.s_zip = a.ca_zip
WHERE a.ca_state = 'TX'
LIMIT 1000;
