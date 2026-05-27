SET statement_timeout = '90s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT cp.cp_department,
       COUNT(*) AS sold_lines
FROM catalog_sales cs
JOIN date_dim d ON cs.cs_sold_date_sk = d.d_date_sk
JOIN item i ON cs.cs_item_sk = i.i_item_sk
JOIN catalog_page cp ON cs.cs_catalog_page_sk = cp.cp_catalog_page_sk
JOIN ship_mode sm ON cs.cs_ship_mode_sk = sm.sm_ship_mode_sk
JOIN customer c ON cs.cs_bill_customer_sk = c.c_customer_sk
JOIN customer_address a ON cs.cs_bill_addr_sk = a.ca_address_sk
WHERE d.d_year = 2001
  AND a.ca_state IN ('CA','TX')
  AND i.i_current_price <
      (SELECT AVG(i2.i_current_price) FROM item i2 WHERE i2.i_category = i.i_category)
GROUP BY cp.cp_department
ORDER BY sold_lines DESC
LIMIT 20;
