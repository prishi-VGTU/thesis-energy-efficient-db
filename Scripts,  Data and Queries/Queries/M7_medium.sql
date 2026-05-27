SET statement_timeout = '120s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT a.ca_state, COUNT(*) AS cust_count
FROM customer c
JOIN customer_address a ON c.c_current_addr_sk = a.ca_address_sk
JOIN household_demographics hd ON c.c_current_hdemo_sk = hd.hd_demo_sk
JOIN income_band ib ON hd.hd_income_band_sk = ib.ib_income_band_sk
WHERE a.ca_country = 'United States'
  AND ib.ib_lower_bound >= 50000
GROUP BY a.ca_state
ORDER BY cust_count DESC
LIMIT 20;
