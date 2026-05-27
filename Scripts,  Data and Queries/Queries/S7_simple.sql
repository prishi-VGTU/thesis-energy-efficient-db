SET statement_timeout = '60s';
SET work_mem = '64MB';
SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT sm_ship_mode_sk, sm_type, sm_carrier
FROM ship_mode
WHERE sm_type = 'AIR'
LIMIT 1000;
