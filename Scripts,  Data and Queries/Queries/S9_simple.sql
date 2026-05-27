SET statement_timeout = '60s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT p_promo_sk, p_promo_name, p_cost
FROM promotion
WHERE p_channel_email = 'Y'
  AND p_discount_active = 'Y'
LIMIT 1000;
