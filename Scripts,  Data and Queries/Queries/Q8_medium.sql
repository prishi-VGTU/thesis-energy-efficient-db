SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT c.c_customer_sk, c.c_first_name, c.c_last_name, a.ca_state, COUNT(*) AS web_lines
FROM web_sales ws
JOIN date_dim d ON ws.ws_sold_date_sk = d.d_date_sk
JOIN customer c ON ws.ws_bill_customer_sk = c.c_customer_sk
JOIN customer_address a ON ws.ws_bill_addr_sk = a.ca_address_sk
JOIN web_site w ON ws.ws_web_site_sk = w.web_site_sk
WHERE d.d_year = 2001
  AND a.ca_state IN ('CA','TX','NY')
GROUP BY c.c_customer_sk, c.c_first_name, c.c_last_name, a.ca_state
ORDER BY web_lines DESC
LIMIT 20;
