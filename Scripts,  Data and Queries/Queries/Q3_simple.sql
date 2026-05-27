SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT c.c_customer_sk, c.c_first_name, c.c_last_name, a.ca_city, a.ca_state
FROM customer c
JOIN customer_address a
  ON c.c_current_addr_sk = a.ca_address_sk
WHERE a.ca_state = 'CA'
LIMIT 1000;
