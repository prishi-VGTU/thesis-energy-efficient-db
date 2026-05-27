SET statement_timeout = '60s';
SET temp_file_limit = '4GB';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT i_item_sk, i_item_id, i_category, i_class, i_current_price
FROM item
WHERE i_category = 'Books'
  AND i_current_price < 20.00
LIMIT 1000;
