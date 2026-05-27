SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';


SELECT c_customer_sk, c_first_name, c_last_name
FROM customer
WHERE c_preferred_cust_flag = 'Y'
LIMIT 1000;
