SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT d_date_sk, d_date, d_year, d_moy
FROM date_dim
WHERE d_year = 2001
  AND d_moy = 1
LIMIT 1000;
