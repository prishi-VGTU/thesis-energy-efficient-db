SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT d.d_year, d.d_moy, COUNT(*) AS sales_lines
FROM store_sales ss
JOIN date_dim d ON ss.ss_sold_date_sk = d.d_date_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
WHERE d.d_year = 2001
  AND s.s_state = 'CA'
GROUP BY d.d_year, d.d_moy
ORDER BY d.d_moy
LIMIT 12;
