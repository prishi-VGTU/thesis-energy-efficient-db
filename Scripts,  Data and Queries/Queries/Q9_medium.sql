SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT d.d_year, i.i_brand, SUM(cs.cs_quantity) AS qty
FROM catalog_sales cs
JOIN date_dim d ON cs.cs_sold_date_sk = d.d_date_sk
JOIN item i ON cs.cs_item_sk = i.i_item_sk
WHERE d.d_year = 2001
  AND i.i_category = 'Electronics'
GROUP BY d.d_year, i.i_brand
ORDER BY qty DESC
LIMIT 15;
