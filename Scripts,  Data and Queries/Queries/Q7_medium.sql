SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT i.i_category, COUNT(*) AS return_lines
FROM store_returns sr
JOIN date_dim d ON sr.sr_returned_date_sk = d.d_date_sk
JOIN item i ON sr.sr_item_sk = i.i_item_sk
JOIN reason r ON sr.sr_reason_sk = r.r_reason_sk
WHERE d.d_year = 2001
  AND r.r_reason_desc IS NOT NULL
GROUP BY i.i_category
ORDER BY return_lines DESC
LIMIT 10;
