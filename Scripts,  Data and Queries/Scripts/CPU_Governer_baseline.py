#!/usr/bin/env python3
"""
Governor Sweep Experiment

"""

import csv
import glob
import os
import random
import subprocess
import sys
import time
import threading

import psycopg2


# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────

DB_CONFIG = {
    "host":     "localhost",
    "port":     5432,
    "database": "tpcds100",
    "user":     "tpcdsuser",
    "password": "tpcds123",
}

# Verify with:  systemctl list-units | grep postgres
# Common values: "postgresql", "postgresql@16-main", "postgresql@15-main"
PG_SERVICE = "postgresql@16-main"

GOVERNORS          = ["performance", "powersave", "schedutil"]
CONCURRENCY_LEVELS = [32, 96, 192]
REPEATS            = 3
RUN_TIME_SECONDS   = 300          # measurement window (must be a multiple of 5)
WARMUP_SECONDS     = 30           # workers run but nothing is measured
IDLE_SECONDS       = 60           # idle baseline per governor (must be a multiple of 5)

RESULTS_FILE = "/home/priyankesh/governor_results.csv"

RAPL_PATH   = "/sys/class/powercap/intel-rapl:0/energy_uj"
MAX_RAPL_UJ = 2 ** 32             # 32-bit counter on most Intel laptops

QUERY_WEIGHTS = [0.3, 0.4, 0.3]  # simple : medium : complex


# ─────────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────

simple_queries  = ['''SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';


SELECT c_customer_sk, c_first_name, c_last_name
FROM customer
WHERE c_preferred_cust_flag = 'Y'
LIMIT 1000;
''',
'''SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT i_item_sk, i_item_id, i_category, i_class, i_current_price
FROM item
WHERE i_category = 'Books'
  AND i_current_price < 20.00
LIMIT 1000;
 ''',
 ''' SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT c.c_customer_sk, c.c_first_name, c.c_last_name, a.ca_city, a.ca_state
FROM customer c
JOIN customer_address a
  ON c.c_current_addr_sk = a.ca_address_sk
WHERE a.ca_state = 'CA'
LIMIT 1000;
''', 
''' SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT d_date_sk, d_date, d_year, d_moy
FROM date_dim
WHERE d_year = 2001
  AND d_moy = 1
LIMIT 1000;
''', ''' SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT s.s_store_sk, s.s_store_name, a.ca_city, a.ca_state
FROM store s
JOIN customer_address a
  ON s.s_zip = a.ca_zip
WHERE a.ca_state = 'TX'
LIMIT 1000;
''', '''SET statement_timeout = '60s';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT ca_address_sk, ca_city, ca_state, ca_zip
FROM customer_address
WHERE ca_country = 'United States'
  AND ca_state = 'CA'
LIMIT 1000;
 ''' , ''' SET statement_timeout = '60s';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT sm_ship_mode_sk, sm_type, sm_carrier
FROM ship_mode
WHERE sm_type = 'AIR'
LIMIT 1000;
''', ''' SET statement_timeout = '60s';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT w.w_warehouse_sk, w.w_warehouse_name, a.ca_city, a.ca_state
FROM warehouse w
JOIN customer_address a
  ON w.w_zip = a.ca_zip
WHERE a.ca_state = 'NY'
LIMIT 1000;
''', '''SET statement_timeout = '60s';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT p_promo_sk, p_promo_name, p_cost
FROM promotion
WHERE p_channel_email = 'Y'
  AND p_discount_active = 'Y'
LIMIT 1000;
 ''', ''' SET statement_timeout = '60s';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT wp.wp_web_page_sk, wp.wp_type, c.c_customer_id, c.c_first_name, c.c_last_name
FROM web_page wp
JOIN customer c
  ON wp.wp_customer_sk = c.c_customer_sk
WHERE wp.wp_autogen_flag = 'Y'
LIMIT 1000;
''']  
medium_queries  = ['''SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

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
 ''', '''SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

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
 ''', ''' SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT c.c_customer_sk, c.c_first_name, c.c_last_name, a.ca_state, COUNT(*) AS web_lines
FROM web_sales ws
JOIN date_dim d ON ws.ws_sold_date_sk = d.d_date_sk
JOIN customer c ON ws.ws_bill_customer_sk = c.c_customer_sk
JOIN customer_address a ON ws.ws_bill_addr_sk = a.ca_address_sk
JOIN web_site w ON ws.ws_web_site_sk = w.web_site_sk
WHERE d.d_year = 2001
  AND a.ca_state IN ('CA','TX','NY')
GROUP BY c.c_customer_sk, c.c_first_name, c.c_last_name, a.ca_state
ORDER BY web_lines DESC
LIMIT 20;
''' , ''' SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT d.d_year, i.i_brand, SUM(cs.cs_quantity) AS qty
FROM catalog_sales cs
JOIN date_dim d ON cs.cs_sold_date_sk = d.d_date_sk
JOIN item i ON cs.cs_item_sk = i.i_item_sk
WHERE d.d_year = 2001
  AND i.i_category = 'Electronics'
GROUP BY d.d_year, i.i_brand
ORDER BY qty DESC
LIMIT 15;
''', '''SET statement_timeout = '60s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT sm.sm_type, COUNT(*) AS orders
FROM catalog_returns cr
JOIN date_dim d ON cr.cr_returned_date_sk = d.d_date_sk
JOIN ship_mode sm ON cr.cr_ship_mode_sk = sm.sm_ship_mode_sk
JOIN warehouse w ON cr.cr_warehouse_sk = w.w_warehouse_sk
WHERE d.d_year = 2001
  AND w.w_state = 'CA'
GROUP BY sm.sm_type
ORDER BY orders DESC
LIMIT 10;
 ''', ''' SET statement_timeout = '120s';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT d.d_dom, SUM(ss.ss_ext_sales_price) AS revenue
FROM store_sales ss
JOIN date_dim d ON ss.ss_sold_date_sk = d.d_date_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
GROUP BY d.d_dom
ORDER BY d.d_dom;
''' , ''' SET statement_timeout = '120s';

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
''', '''SET statement_timeout = '150s';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT i.i_category, sm.sm_type, SUM(ws.ws_net_paid) AS net_paid
FROM web_sales ws
JOIN date_dim d ON ws.ws_sold_date_sk = d.d_date_sk
JOIN item i ON ws.ws_item_sk = i.i_item_sk
JOIN ship_mode sm ON ws.ws_ship_mode_sk = sm.sm_ship_mode_sk
JOIN web_site w ON ws.ws_web_site_sk = w.web_site_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
GROUP BY i.i_category, sm.sm_type
ORDER BY net_paid DESC
LIMIT 20;
''', '''SET statement_timeout = '120s';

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
''', '''SET statement_timeout = '150s';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT cp.cp_department, SUM(cs.cs_ext_sales_price) AS revenue
FROM catalog_sales cs
JOIN date_dim d ON cs.cs_sold_date_sk = d.d_date_sk
JOIN catalog_page cp ON cs.cs_catalog_page_sk = cp.cp_catalog_page_sk
JOIN ship_mode sm ON cs.cs_ship_mode_sk = sm.sm_ship_mode_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
GROUP BY cp.cp_department
ORDER BY revenue DESC
LIMIT 20;
''']   
complex_queries = ['''SET statement_timeout = '90s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT i.i_category,
       COUNT(*) AS sales_lines
FROM store_sales ss
JOIN date_dim d ON ss.ss_sold_date_sk = d.d_date_sk
JOIN item i ON ss.ss_item_sk = i.i_item_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
JOIN customer c ON ss.ss_customer_sk = c.c_customer_sk
JOIN customer_address a ON c.c_current_addr_sk = a.ca_address_sk
WHERE d.d_year = 2001
  AND s.s_state = 'CA'
  AND i.i_current_price >
      (SELECT AVG(i2.i_current_price) FROM item i2 WHERE i2.i_category = i.i_category)
GROUP BY i.i_category
ORDER BY sales_lines DESC
LIMIT 10;
''', ''' SET statement_timeout = '90s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT a.ca_state,
       i.i_category,
       SUM(ws.ws_ext_sales_price) AS revenue
FROM web_sales ws
JOIN date_dim d ON ws.ws_sold_date_sk = d.d_date_sk
JOIN item i ON ws.ws_item_sk = i.i_item_sk
JOIN customer c ON ws.ws_bill_customer_sk = c.c_customer_sk
JOIN customer_demographics cd ON ws.ws_bill_cdemo_sk = cd.cd_demo_sk
JOIN household_demographics hd ON ws.ws_bill_hdemo_sk = hd.hd_demo_sk
JOIN customer_address a ON ws.ws_bill_addr_sk = a.ca_address_sk
WHERE d.d_year = 2001
  AND cd.cd_marital_status IN ('M','S')
  AND hd.hd_dep_count >= 1
GROUP BY a.ca_state, i.i_category
ORDER BY revenue DESC
LIMIT 20;
''', ''' SET statement_timeout = '90s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT r.r_reason_desc,
       COUNT(*) AS return_lines
FROM store_returns sr
JOIN date_dim d ON sr.sr_returned_date_sk = d.d_date_sk
JOIN item i ON sr.sr_item_sk = i.i_item_sk
JOIN reason r ON sr.sr_reason_sk = r.r_reason_sk
JOIN store_sales ss
  ON ss.ss_ticket_number = sr.sr_ticket_number
 AND ss.ss_item_sk = sr.sr_item_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
WHERE d.d_year = 2001
  AND i.i_category IN ('Books','Electronics')
  AND s.s_state = 'CA'
  AND sr.sr_return_amt >
      (SELECT AVG(sr2.sr_return_amt) FROM store_returns sr2 WHERE sr2.sr_return_amt IS NOT NULL)
GROUP BY r.r_reason_desc
ORDER BY return_lines DESC
LIMIT 15;
''' , '''SET statement_timeout = '90s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT w.w_state,
       i.i_category,
       AVG(inv.inv_quantity_on_hand) AS avg_qoh
FROM inventory inv
JOIN date_dim d ON inv.inv_date_sk = d.d_date_sk
JOIN item i ON inv.inv_item_sk = i.i_item_sk
JOIN warehouse w ON inv.inv_warehouse_sk = w.w_warehouse_sk
JOIN store_sales ss ON ss.ss_item_sk = i.i_item_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
WHERE d.d_year = 2001
  AND s.s_state = w.w_state
GROUP BY w.w_state, i.i_category
ORDER BY avg_qoh DESC
LIMIT 20;
''', ''' SET statement_timeout = '90s';
SET temp_file_limit = '4GB';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT cp.cp_department,
       COUNT(*) AS sold_lines
FROM catalog_sales cs
JOIN date_dim d ON cs.cs_sold_date_sk = d.d_date_sk
JOIN item i ON cs.cs_item_sk = i.i_item_sk
JOIN catalog_page cp ON cs.cs_catalog_page_sk = cp.cp_catalog_page_sk
JOIN ship_mode sm ON cs.cs_ship_mode_sk = sm.sm_ship_mode_sk
JOIN customer c ON cs.cs_bill_customer_sk = c.c_customer_sk
JOIN customer_address a ON cs.cs_bill_addr_sk = a.ca_address_sk
WHERE d.d_year = 2001
  AND a.ca_state IN ('CA','TX')
  AND i.i_current_price <
      (SELECT AVG(i2.i_current_price) FROM item i2 WHERE i2.i_category = i.i_category)
GROUP BY cp.cp_department
ORDER BY sold_lines DESC
LIMIT 20;
''', ''' SET statement_timeout = '30s';

SET jit = off;
SET maintenance_work_mem = '64MB';

WITH cust_state AS (
  SELECT c.c_customer_sk, a.ca_state
  FROM customer c
  JOIN customer_address a ON c.c_current_addr_sk = a.ca_address_sk
  WHERE a.ca_state IN ('CA','TX','NY')
)
SELECT cs.ca_state, i.i_category, SUM(ss.ss_net_paid) AS net_paid
FROM store_sales ss
JOIN date_dim d ON ss.ss_sold_date_sk = d.d_date_sk
JOIN item i ON ss.ss_item_sk = i.i_item_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
JOIN cust_state cs ON ss.ss_customer_sk = cs.c_customer_sk
JOIN promotion p ON ss.ss_promo_sk = p.p_promo_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
GROUP BY cs.ca_state, i.i_category
ORDER BY net_paid DESC
LIMIT 20;
''', ''' SET statement_timeout = '30s';

SET jit = off;
SET maintenance_work_mem = '64MB';

SELECT i.i_category,
       COUNT(DISTINCT ss.ss_ticket_number) AS sales_tickets,
       COUNT(DISTINCT sr.sr_ticket_number) AS return_tickets
FROM store_sales ss
JOIN date_dim d ON ss.ss_sold_date_sk = d.d_date_sk
JOIN store s ON ss.ss_store_sk = s.s_store_sk
JOIN item i ON ss.ss_item_sk = i.i_item_sk
LEFT JOIN store_returns sr
  ON sr.sr_ticket_number = ss.ss_ticket_number
 AND sr.sr_item_sk = ss.ss_item_sk
JOIN customer c ON ss.ss_customer_sk = c.c_customer_sk
JOIN customer_address a ON c.c_current_addr_sk = a.ca_address_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
  AND s.s_state = 'CA'
GROUP BY i.i_category
ORDER BY sales_tickets DESC
LIMIT 20;
''', ''' SET statement_timeout = '30s';

SET jit = off;
SET maintenance_work_mem = '64MB';

WITH avg_cost_by_cat AS (
  SELECT i_category, AVG(i_wholesale_cost) AS avg_cost
  FROM item
  GROUP BY i_category
)
SELECT a.ca_state,
       i.i_category,
       SUM(ws.ws_ext_sales_price) AS revenue
FROM web_sales ws
JOIN date_dim d ON ws.ws_sold_date_sk = d.d_date_sk
JOIN item i ON ws.ws_item_sk = i.i_item_sk
JOIN avg_cost_by_cat ac ON ac.i_category = i.i_category
JOIN customer c ON ws.ws_bill_customer_sk = c.c_customer_sk
JOIN customer_demographics cd ON ws.ws_bill_cdemo_sk = cd.cd_demo_sk
JOIN customer_address a ON ws.ws_bill_addr_sk = a.ca_address_sk
WHERE d.d_year = 2001
  AND d.d_moy = 1
  AND d.d_dom <= 7
  AND a.ca_state IN ('CA','TX')
  AND i.i_wholesale_cost > ac.avg_cost
GROUP BY a.ca_state, i.i_category
ORDER BY revenue DESC
LIMIT 20;
''', ''' SET statement_timeout = '30s';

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
''' , '''SET statement_timeout = '30s';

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
''']   


# ─────────────────────────────────────────────────────────────────────────────
# CSV COLUMNS  (defined once, used by both save_row and the header check)
# ─────────────────────────────────────────────────────────────────────────────

FIELDNAMES = [
    "governor", "concurrency", "run", "actual_connected",
    "total_queries", "total_time_s", "energy_joules", "idle_watts",
    "active_energy_j", "throughput_qps", "energy_per_query",
    "queries_per_joule", "active_epq", "active_qpj",
    "avg_latency_s", "p95_latency_s", "p99_latency_s",
]


# ─────────────────────────────────────────────────────────────────────────────
# PREFLIGHT CHECKS  — abort early on anything that would corrupt results
# ─────────────────────────────────────────────────────────────────────────────

def preflight():
    errors = []

    if os.geteuid() != 0:
        errors.append("Must run as root:  sudo python3 gov_experiment.py")

    if not os.path.exists(RAPL_PATH):
        errors.append(f"RAPL counter not found at {RAPL_PATH}")

    if not simple_queries or not medium_queries or not complex_queries:
        errors.append("Query lists are empty — paste queries into the QUERIES section")

    if RUN_TIME_SECONDS % 5 != 0:
        errors.append(f"RUN_TIME_SECONDS ({RUN_TIME_SECONDS}) must be a multiple of 5")

    if IDLE_SECONDS % 5 != 0:
        errors.append(f"IDLE_SECONDS ({IDLE_SECONDS}) must be a multiple of 5")

    gov_list_path = "/sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors"
    if not os.path.exists(gov_list_path):
        errors.append("cpufreq scaling not available — is frequency scaling enabled in BIOS?")
    else:
        with open(gov_list_path) as f:
            available = f.read().strip().split()
        missing = [g for g in GOVERNORS if g not in available]
        if missing:
            errors.append(
                f"Governors not available on this kernel: {missing}\n"
                f"         Available: {available}"
            )

    pg_check = subprocess.run(
        ["systemctl", "is-active", "--quiet", PG_SERVICE]
    )
    if pg_check.returncode != 0:
        errors.append(
            f"PostgreSQL service '{PG_SERVICE}' is not active.\n"
            f"         Check name with:  systemctl list-units | grep postgres"
        )

    if errors:
        print("PREFLIGHT FAILED — fix these before running:\n")
        for msg in errors:
            print(f"  ✗  {msg}")
        sys.exit(1)

    # Estimate total run time so the user can plan
    # Per run: cache_clear(~8s) + workers_start+connect(~2s) + warmup(30s) + measure(300s) + join(≤60s)
    secs_per_run   = 8 + WARMUP_SECONDS + RUN_TIME_SECONDS + 60
    total_runs     = len(GOVERNORS) * len(CONCURRENCY_LEVELS) * REPEATS
    total_secs     = len(GOVERNORS) * (5 + IDLE_SECONDS) + total_runs * secs_per_run
    est_h, est_rem = divmod(total_secs // 60, 60)

    print("Preflight passed.\n")
    print(f"  Governors      : {GOVERNORS}")
    print(f"  Concurrency    : {CONCURRENCY_LEVELS}")
    print(f"  Repeats        : {REPEATS}")
    print(f"  Window         : {RUN_TIME_SECONDS}s measurement + {WARMUP_SECONDS}s warmup")
    print(f"  Cache          : cold (cleared before every run)")
    print(f"  Total runs     : {total_runs}")
    print(f"  Est. run time  : ~{est_h}h {est_rem}m")
    print(f"  Results file   : {RESULTS_FILE}")
    print()


# ─────────────────────────────────────────────────────────────────────────────
# CPU GOVERNOR CONTROL
# ─────────────────────────────────────────────────────────────────────────────

def set_governor(governor):
    """
    Write governor to every online CPU core, then verify every core
    accepted it.  Raises RuntimeError if any core disagrees.
    """
    gov_files = sorted(glob.glob(
        "/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_governor"
    ))
    if not gov_files:
        raise RuntimeError("No cpufreq governor files found")

    for path in gov_files:
        with open(path, "w") as f:
            f.write(governor)

    # Verify — read back every file
    wrong = []
    for path in gov_files:
        with open(path) as f:
            actual = f.read().strip()
        if actual != governor:
            wrong.append(f"{path}: got '{actual}'")

    if wrong:
        raise RuntimeError(
            f"Governor verification failed on {len(wrong)} CPUs:\n  "
            + "\n  ".join(wrong)
        )

    print(f"  Governor '{governor}' active on {len(gov_files)} CPUs.")


def get_governor():
    """Read the governor on cpu0 (all cores are set together, so cpu0 is representative)."""
    with open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor") as f:
        return f.read().strip()


# ─────────────────────────────────────────────────────────────────────────────
# CACHE CLEARING
# ─────────────────────────────────────────────────────────────────────────────

def clear_cache():
    """
    1. CHECKPOINT  — flush PostgreSQL dirty pages to disk.
    2. sync        — flush kernel write buffers to disk.
    3. drop_caches — evict Linux page cache, dentries, and inodes.
    4. 5-second settle pause.

    Note: PostgreSQL shared_buffers is NOT cleared (that would need a
    restart).  With a 100 GB database and default shared_buffers of 128 MB,
    shared_buffers holds < 0.2 % of the data — effectively cold in practice.
    """
    print("    [cache] clearing ...", end=" ", flush=True)

    try:
        conn = psycopg2.connect(**DB_CONFIG, connect_timeout=10)
        conn.autocommit = True
        conn.cursor().execute("CHECKPOINT;")
        conn.close()
    except Exception as e:
        print(f"\n    [cache] WARNING: CHECKPOINT failed: {e}")

    subprocess.run(["sync"], check=True)

    with open("/proc/sys/vm/drop_caches", "w") as f:
        f.write("3")

    time.sleep(5)
    print("done")


# ─────────────────────────────────────────────────────────────────────────────
# RAPL ENERGY MEASUREMENT
# ─────────────────────────────────────────────────────────────────────────────

def read_rapl():
    with open(RAPL_PATH) as f:
        return int(f.read().strip())


def measure_energy_joules(duration_s):
    """
    Sample RAPL every 5 seconds for exactly `duration_s` seconds.

    Why sample instead of a single start/end read:
    The 32-bit counter wraps around every ~55 seconds at 80 W draw.
    Sampling every 5 s guarantees we catch the wraparound in each interval
    rather than accumulating the error over the full window.

    `duration_s` must be a multiple of 5 (enforced by preflight).
    Returns total energy in joules.
    """
    interval = 5
    steps    = duration_s // interval
    total_uj = 0
    prev     = read_rapl()

    for _ in range(steps):
        time.sleep(interval)
        curr  = read_rapl()
        delta = curr - prev
        if delta < 0:
            delta += MAX_RAPL_UJ
        total_uj += delta
        prev = curr

    return total_uj / 1_000_000


# ─────────────────────────────────────────────────────────────────────────────
# IDLE POWER BASELINE
# ─────────────────────────────────────────────────────────────────────────────

def measure_idle_power(governor_name):
    """
    Measure system idle power under the current governor with no queries
    running.  Called once per governor after set_governor() + 5-second settle.

    Each governor has its own idle power level (powersave idles lower than
    performance), so this must be re-measured for each governor.
    """
    print(f"  Measuring idle power for {IDLE_SECONDS}s "
          f"(governor={governor_name}) ...")
    joules = measure_energy_joules(IDLE_SECONDS)
    watts  = joules / IDLE_SECONDS
    print(f"  Idle: {watts:.3f} W  ({joules:.1f} J over {IDLE_SECONDS}s)")
    return watts


# ─────────────────────────────────────────────────────────────────────────────
# WORKER THREAD
# ─────────────────────────────────────────────────────────────────────────────

class Worker(threading.Thread):
    def __init__(self, stop_event):
        super().__init__(daemon=True)
        self.stop_event  = stop_event
        self.connected   = False   # set to True only after successful connect
        self.query_count = 0
        self.latencies   = []      # per-completed-query latency in seconds

    def run(self):
        try:
            conn = psycopg2.connect(**DB_CONFIG, connect_timeout=10)
            conn.autocommit = True
            self.connected  = True
            cur = conn.cursor()

            while not self.stop_event.is_set():
                qtype = random.choices(
                    ["simple", "medium", "complex"],
                    weights=QUERY_WEIGHTS,
                )[0]

                if qtype == "simple":
                    query = random.choice(simple_queries)
                elif qtype == "medium":
                    query = random.choice(medium_queries)
                else:
                    query = random.choice(complex_queries)

                t0 = time.perf_counter()
                try:
                    cur.execute(query)
                    cur.fetchall()
                    self.latencies.append(time.perf_counter() - t0)
                    self.query_count += 1
                except Exception:
                    pass    # statement_timeout or other error — skip and continue

            cur.close()
            conn.close()

        except Exception:
            pass            # connection-level failure — worker exits, contributes 0


# ─────────────────────────────────────────────────────────────────────────────
# SINGLE EXPERIMENT RUN
# ─────────────────────────────────────────────────────────────────────────────

def run_experiment(governor, concurrency, run_id, idle_watts):
    print(f"\n    [run] governor={governor}  concurrency={concurrency}  run={run_id}")

    # Cold cache before every run
    clear_cache()

    # Start workers
    stop_event = threading.Event()
    workers    = [Worker(stop_event) for _ in range(concurrency)]
    for w in workers:
        w.start()

    # Wait 2 s then snapshot how many actually connected
    time.sleep(2)
    actual_connected = sum(1 for w in workers if w.connected)
    if actual_connected < concurrency:
        print(f"    WARNING: only {actual_connected}/{concurrency} workers connected")

    # Warmup — workers run queries, nothing measured yet.
    # Subtract the 2 s already elapsed so total pre-measurement time
    # is exactly WARMUP_SECONDS.
    remaining_warmup = WARMUP_SECONDS - 2
    print(f"    Warmup {WARMUP_SECONDS}s ...")
    time.sleep(remaining_warmup)

    # Measurement window
    # measure_energy_joules() blocks for exactly RUN_TIME_SECONDS.
    # Record wall time around it for throughput calculation.
    start_time    = time.perf_counter()
    energy_joules = measure_energy_joules(RUN_TIME_SECONDS)
    end_time      = time.perf_counter()

    # Signal workers to stop, wait for them to finish current queries
    stop_event.set()
    for w in workers:
        w.join(timeout=60)

    # ── Aggregate ────────────────────────────────────────────────────────────

    total_queries = sum(w.query_count for w in workers)
    all_latencies = sorted(l for w in workers for l in w.latencies)
    total_time    = end_time - start_time   # actual elapsed ≈ RUN_TIME_SECONDS

    # Raw (total) metrics
    throughput       = total_queries / total_time    if total_time    > 0 else 0.0
    energy_per_query = energy_joules / total_queries if total_queries > 0 else 0.0
    qpj              = total_queries / energy_joules if energy_joules > 0 else 0.0

    # Active (idle-subtracted) metrics — energy attributable to query work only
    idle_energy   = idle_watts * total_time
    active_energy = max(energy_joules - idle_energy, 0.0)
    active_epq    = active_energy / total_queries if total_queries > 0 else 0.0
    active_qpj    = total_queries / active_energy if active_energy > 0 else 0.0

    # Latency statistics
    n           = len(all_latencies)
    avg_latency = sum(all_latencies) / n         if n > 0 else 0.0
    p95_latency = all_latencies[int(n * 0.95)]   if n > 0 else 0.0
    p99_latency = all_latencies[int(n * 0.99)]   if n > 0 else 0.0

    result = {
        "governor":          governor,
        "concurrency":       concurrency,
        "run":               run_id,
        "actual_connected":  actual_connected,
        "total_queries":     total_queries,
        "total_time_s":      round(total_time,        3),
        "energy_joules":     round(energy_joules,     3),
        "idle_watts":        round(idle_watts,         3),
        "active_energy_j":   round(active_energy,     3),
        "throughput_qps":    round(throughput,         6),
        "energy_per_query":  round(energy_per_query,  4),
        "queries_per_joule": round(qpj,               6),
        "active_epq":        round(active_epq,         4),
        "active_qpj":        round(active_qpj,         6),
        "avg_latency_s":     round(avg_latency,        4),
        "p95_latency_s":     round(p95_latency,        4),
        "p99_latency_s":     round(p99_latency,        4),
    }

    print(
        f"    done | connected={actual_connected}/{concurrency}  "
        f"queries={total_queries}  "
        f"qps={throughput:.4f}  "
        f"QpJ={qpj:.5f}  "
        f"active_QpJ={active_qpj:.5f}  "
        f"p95={p95_latency:.2f}s"
    )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# CSV PERSISTENCE  — one row written per run so a crash loses nothing
# ─────────────────────────────────────────────────────────────────────────────

def save_row(filepath, row):
    """
    Append one result row.  Writes the header on first call (file absent).
    The FIELDNAMES list is the single source of truth for column order;
    the dict keys in `row` must exactly match it.
    """
    # Sanity check: make sure the row contains exactly the expected keys
    if set(row.keys()) != set(FIELDNAMES):
        extra   = set(row.keys()) - set(FIELDNAMES)
        missing = set(FIELDNAMES) - set(row.keys())
        raise ValueError(
            f"Result dict mismatch — extra: {extra}, missing: {missing}"
        )

    write_header = not os.path.isfile(filepath)
    with open(filepath, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    preflight()

    original_governor = get_governor()
    print(f"Current governor before experiment: '{original_governor}'")
    print("(will be restored automatically on exit, even on crash)\n")

    try:
        for governor in GOVERNORS:
            print(f"\n{'═' * 64}")
            print(f"  GOVERNOR: {governor.upper()}")
            print(f"{'═' * 64}")

            set_governor(governor)
            time.sleep(5)      # let CPU frequency settle at new governor's policy

            idle_watts = measure_idle_power(governor)

            for concurrency in CONCURRENCY_LEVELS:
                print(f"\n  ── concurrency = {concurrency} ──────────────────────────────")
                for run_id in range(REPEATS):
                    row = run_experiment(governor, concurrency, run_id, idle_watts)
                    save_row(RESULTS_FILE, row)

    finally:
        # Restore the governor the system was using before we started.
        # `finally` runs even if the script is killed by Ctrl-C or an exception.
        print(f"\nRestoring governor to '{original_governor}' ...")
        try:
            set_governor(original_governor)
            print("Governor restored successfully.")
        except Exception as e:
            print(f"WARNING: could not restore governor: {e}")
            print(f"Fix manually with:  sudo cpupower frequency-set -g {original_governor}")

    print(f"\nAll done. Results saved to: {RESULTS_FILE}")