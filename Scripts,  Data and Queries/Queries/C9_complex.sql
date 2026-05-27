SET statement_timeout = '300s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

WITH avg_return_by_reason AS (
  SELECT sr_reason_sk, AVG(sr_return_amt) AS avg_amt
  FROM store_returns
  WHERE sr_return_amt IS NOT NULL
  GROUP BY sr_reason_sk
)
SELECT r.r_reason_desc,
       i.i_category,
       COUNT(*) AS high_returns
FROM store_returns sr
JOIN avg_return_by_reason ar ON ar.sr_reason_sk = sr.sr_reason_sk
JOIN date_dim d ON sr.sr_returned_date_sk = d.d_date_sk
JOIN item i ON sr.sr_item_sk = i.i_item_sk
JOIN reason r ON sr.sr_reason_sk = r.r_reason_sk
JOIN store_sales ss
  ON ss.ss_ticket_number = sr.sr_ticket_number
 AND ss.ss_item_sk = sr.sr_item_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
  AND s.s_state = 'CA'
  AND sr.sr_return_amt > ar.avg_amt
GROUP BY r.r_reason_desc, i.i_category
ORDER BY high_returns DESC
LIMIT 20;
