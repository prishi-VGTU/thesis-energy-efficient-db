SET statement_timeout = '60s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT ca_address_sk, ca_city, ca_state, ca_zip
FROM customer_address
WHERE ca_country = 'United States'
  AND ca_state = 'CA'
LIMIT 1000;
