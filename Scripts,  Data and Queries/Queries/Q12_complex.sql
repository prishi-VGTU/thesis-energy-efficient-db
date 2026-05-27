SET statement_timeout = '90s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT a.ca_state,
       i.i_category,
       SUM(ws.ws_ext_sales_price) AS revenue
FROM web_sales ws
JOIN date_dim d ON ws.ws_sold_date_sk = d.d_date_sk
JOIN item i ON ws.ws_item_sk = i.i_item_sk
JOIN customer c ON ws.ws_bill_customer_sk = c.c_customer_sk
JOIN customer_demographics cd ON ws.ws_bill_cdemo_sk = cd.cd_demo_sk
JOIN household_demographics hd ON ws.ws_bill_hdemo_sk = hd.hd_demo_sk
JOIN customer_address a ON ws.ws_bill_addr_sk = a.ca_address_sk
WHERE d.d_year = 2001
  AND cd.cd_marital_status IN ('M','S')
  AND hd.hd_dep_count >= 1
GROUP BY a.ca_state, i.i_category
ORDER BY revenue DESC
LIMIT 20;
