SET statement_timeout = '300s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

WITH sold_items AS (
  SELECT DISTINCT cs.cs_item_sk
  FROM catalog_sales cs
  JOIN date_dim d ON cs.cs_sold_date_sk = d.d_date_sk
  WHERE d.d_year = 2001
    AND d.d_moy = 1
    AND d.d_dom <= 7
)
SELECT w.w_state,
       i.i_category,
       AVG(inv.inv_quantity_on_hand) AS avg_qoh
FROM inventory inv
JOIN date_dim d ON inv.inv_date_sk = d.d_date_sk
JOIN item i ON inv.inv_item_sk = i.i_item_sk
JOIN warehouse w ON inv.inv_warehouse_sk = w.w_warehouse_sk
JOIN sold_items si ON si.cs_item_sk = inv.inv_item_sk
JOIN store_sales ss ON ss.ss_item_sk = inv.inv_item_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
  AND s.s_state = w.w_state
GROUP BY w.w_state, i.i_category
ORDER BY avg_qoh DESC
LIMIT 20;
