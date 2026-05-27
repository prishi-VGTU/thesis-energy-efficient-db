SET statement_timeout = '120s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT d.d_dom, COUNT(*) AS returned_lines
FROM web_returns wr
JOIN date_dim d ON wr.wr_returned_date_sk = d.d_date_sk
JOIN reason r ON wr.wr_reason_sk = r.r_reason_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
GROUP BY d.d_dom
ORDER BY returned_lines DESC
LIMIT 10;
