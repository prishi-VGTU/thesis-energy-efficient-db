SET statement_timeout = '300s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT i.i_category,
       COUNT(DISTINCT ss.ss_ticket_number) AS sales_tickets,
       COUNT(DISTINCT sr.sr_ticket_number) AS return_tickets
FROM store_sales ss
JOIN date_dim d ON ss.ss_sold_date_sk = d.d_date_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
JOIN item i ON ss.ss_item_sk = i.i_item_sk
LEFT JOIN store_returns sr
  ON sr.sr_ticket_number = ss.ss_ticket_number
 AND sr.sr_item_sk = ss.ss_item_sk
JOIN customer c ON ss.ss_customer_sk = c.c_customer_sk
JOIN customer_address a ON c.c_current_addr_sk = a.ca_address_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
  AND s.s_state = 'CA'
GROUP BY i.i_category
ORDER BY sales_tickets DESC
LIMIT 20;
