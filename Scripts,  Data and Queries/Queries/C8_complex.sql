SET statement_timeout = '300s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

WITH avg_cost_by_cat AS (
  SELECT i_category, AVG(i_wholesale_cost) AS avg_cost
  FROM item
  GROUP BY i_category
)
SELECT a.ca_state,
       i.i_category,
       SUM(ws.ws_ext_sales_price) AS revenue
FROM web_sales ws
JOIN date_dim d ON ws.ws_sold_date_sk = d.d_date_sk
JOIN item i ON ws.ws_item_sk = i.i_item_sk
JOIN avg_cost_by_cat ac ON ac.i_category = i.i_category
JOIN customer c ON ws.ws_bill_customer_sk = c.c_customer_sk
JOIN customer_demographics cd ON ws.ws_bill_cdemo_sk = cd.cd_demo_sk
JOIN customer_address a ON ws.ws_bill_addr_sk = a.ca_address_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
  AND a.ca_state IN ('CA','TX')
  AND i.i_wholesale_cost > ac.avg_cost
GROUP BY a.ca_state, i.i_category
ORDER BY revenue DESC
LIMIT 20;
