SET statement_timeout = '300s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

WITH cust_state AS (
  SELECT c.c_customer_sk, a.ca_state
  FROM customer c
  JOIN customer_address a ON c.c_current_addr_sk = a.ca_address_sk
  WHERE a.ca_state IN ('CA','TX','NY')
)
SELECT cs.ca_state, i.i_category, SUM(ss.ss_net_paid) AS net_paid
FROM store_sales ss
JOIN date_dim d ON ss.ss_sold_date_sk = d.d_date_sk
JOIN item i ON ss.ss_item_sk = i.i_item_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
JOIN cust_state cs ON ss.ss_customer_sk = cs.c_customer_sk
JOIN promotion p ON ss.ss_promo_sk = p.p_promo_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
GROUP BY cs.ca_state, i.i_category
ORDER BY net_paid DESC
LIMIT 20;
