SET statement_timeout = '60s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT wp.wp_web_page_sk, wp.wp_type, c.c_customer_id, c.c_first_name, c.c_last_name
FROM web_page wp
JOIN customer c
  ON wp.wp_customer_sk = c.c_customer_sk
WHERE wp.wp_autogen_flag = 'Y'
LIMIT 1000;
