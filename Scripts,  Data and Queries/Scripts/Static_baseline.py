#!/usr/bin/env python3
"""
"""

import csv
import os
import random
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


FIXED_CONCURRENCY_LEVELS = [32, 96, 192]

REPEATS       = 3    # how many times to repeat the full experiment per concurrency
EPOCH_SECONDS = 120   # length of each measurement window; must be a multiple of 5
N_EPOCHS      = 15   # total epochs per run;  N_EPOCHS × EPOCH_SECONDS = total duration
                     # 30 × 60 = 1800 s = 30 minutes per run
IDLE_SECONDS  = 60   # idle baseline measurement at the start; must be a multiple of 5

RESULTS_FILE = "/home/priyankesh/static_baseline_results.csv"

RAPL_PATH   = "/sys/class/powercap/intel-rapl:0/energy_uj"
MAX_RAPL_UJ = 2 ** 32

# ─────────────────────────────────────────────────────────────────────────────
# WORKLOAD PHASES
# ─────────────────────────────────────────────────────────────────────────────
#
# Phases define how the query mix changes over time.
# "end_epoch" is exclusive — epoch 0..9 → phase 0, epoch 10..19 → phase 1, etc.
# The phases must exactly cover [0, N_EPOCHS) with no gaps or overlaps.
# "weights" order: [simple, medium, complex]
#
PHASES = [
    {"name": "balanced",      "end_epoch": 5, "weights": [0.3, 0.4, 0.3]},
    {"name": "complex_heavy", "end_epoch": 10, "weights": [0.1, 0.2, 0.7]},
    {"name": "simple_heavy",  "end_epoch": 15, "weights": [0.6, 0.3, 0.1]},
]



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
''']   # TODO: paste your simple query strings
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
LIMIT 40;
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
LIMIT 40;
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
LIMIT 40;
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
LIMIT 40;
''']   # TODO: paste your medium query strings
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
LIMIT 40;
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
LIMIT 40;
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
LIMIT 40;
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
LIMIT 40;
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
LIMIT 40;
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
LIMIT 40;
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
LIMIT 40;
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
LIMIT 40;
''']  


# ─────────────────────────────────────────────────────────────────────────────
# CSV COLUMNS
# ─────────────────────────────────────────────────────────────────────────────

FIELDNAMES = [
    "fixed_concurrency", "repeat", "epoch",
    "phase_name", "query_weights",
    "connected_workers",
    "epoch_queries", "epoch_duration_s",
    "epoch_energy_j", "epoch_throughput_qps", "epoch_qpj",
    "idle_watts",
]


# ─────────────────────────────────────────────────────────────────────────────
# PREFLIGHT
# ─────────────────────────────────────────────────────────────────────────────

def preflight():
    errors = []

    if os.geteuid() != 0:
        errors.append("Must run as root:  sudo python3 static_baseline.py")

    if not os.path.exists(RAPL_PATH):
        errors.append(f"RAPL counter not found at {RAPL_PATH}")

    if not simple_queries or not medium_queries or not complex_queries:
        errors.append("Query lists are empty — paste queries into the QUERIES section")

    if EPOCH_SECONDS % 5 != 0:
        errors.append(f"EPOCH_SECONDS ({EPOCH_SECONDS}) must be a multiple of 5")

    if IDLE_SECONDS % 5 != 0:
        errors.append(f"IDLE_SECONDS ({IDLE_SECONDS}) must be a multiple of 5")

    # Validate phases cover exactly [0, N_EPOCHS) with no gaps
    if PHASES[-1]["end_epoch"] != N_EPOCHS:
        errors.append(
            f"Last phase end_epoch ({PHASES[-1]['end_epoch']}) must equal "
            f"N_EPOCHS ({N_EPOCHS})"
        )
    prev_end = 0
    for p in PHASES:
        if p["end_epoch"] <= prev_end:
            errors.append(
                f"Phase '{p['name']}': end_epoch ({p['end_epoch']}) must be "
                f"> previous end_epoch ({prev_end})"
            )
        prev_end = p["end_epoch"]

    if errors:
        print("PREFLIGHT FAILED — fix these before running:\n")
        for msg in errors:
            print(f"  ✗  {msg}")
        sys.exit(1)

    run_duration_s  = N_EPOCHS * EPOCH_SECONDS
    total_s         = len(FIXED_CONCURRENCY_LEVELS) * REPEATS * (IDLE_SECONDS + run_duration_s)
    est_h, est_rem  = divmod(total_s // 60, 60)

    print("Preflight passed.\n")
    print(f"  Fixed concurrency levels : {FIXED_CONCURRENCY_LEVELS}")
    print(f"  Repeats                  : {REPEATS}")
    print(f"  Epochs per run           : {N_EPOCHS} × {EPOCH_SECONDS}s = {run_duration_s}s")
    print(f"  Phases                   : {[p['name'] for p in PHASES]}")
    print(f"  Cache                    : warm (consistent across all runs)")
    print(f"  Total est. time          : ~{est_h}h {est_rem}m")
    print(f"  Results file             : {RESULTS_FILE}")
    print()


# ─────────────────────────────────────────────────────────────────────────────
# RAPL ENERGY MEASUREMENT
# ─────────────────────────────────────────────────────────────────────────────

def read_rapl():
    with open(RAPL_PATH) as f:
        return int(f.read().strip())


def measure_energy_joules(duration_s):
    """
    Sample RAPL every 5 seconds for exactly duration_s seconds.
    Handles 32-bit counter wraparound in each 5-second interval.
    duration_s must be a multiple of 5 (enforced by preflight).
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


def measure_idle_power():
    """Measure system idle power with no workers running."""
    print(f"  Measuring idle baseline for {IDLE_SECONDS}s ...")
    joules = measure_energy_joules(IDLE_SECONDS)
    watts  = joules / IDLE_SECONDS
    print(f"  Idle: {watts:.3f} W  ({joules:.1f} J over {IDLE_SECONDS}s)\n")
    return watts


# ─────────────────────────────────────────────────────────────────────────────
# WORKER THREAD
# ─────────────────────────────────────────────────────────────────────────────

class Worker(threading.Thread):
    """
    Runs queries continuously until stop() is called.
    Reads the current query weights from a shared list (weights_ref)
    protected by weights_lock so the main thread can change the mix
    between phases without restarting workers.

    query_count is cumulative and never reset.
    The pool uses snapshots of query_count to compute per-epoch counts.
    """

    def __init__(self, weights_ref, weights_lock):
        super().__init__(daemon=True)
        self._stop_event       = threading.Event()
        self.weights_ref = weights_ref   # shared list: [w_simple, w_medium, w_complex]
        self.weights_lock = weights_lock
        self.query_count = 0             # cumulative, never reset
        self.connected   = False

    def stop(self):
        self._stop_event.set()

    def run(self):
        try:
            conn = psycopg2.connect(**DB_CONFIG, connect_timeout=10)
            conn.autocommit = True
            self.connected  = True
            cur = conn.cursor()

            while not self._stop_event.is_set():
                # Read current weights under lock — main thread may update them
                with self.weights_lock:
                    w = list(self.weights_ref)

                qtype = random.choices(["simple", "medium", "complex"], weights=w)[0]
                if qtype == "simple":
                    query = random.choice(simple_queries)
                elif qtype == "medium":
                    query = random.choice(medium_queries)
                else:
                    query = random.choice(complex_queries)

                try:
                    cur.execute(query)
                    cur.fetchall()
                    self.query_count += 1
                except Exception:
                    pass    # statement_timeout or transient error — skip and continue

            cur.close()
            conn.close()

        except Exception:
            pass    # connection failure — worker exits, contributes 0 queries


# ─────────────────────────────────────────────────────────────────────────────
# WORKER POOL  (fixed size for static baseline)
# ─────────────────────────────────────────────────────────────────────────────

class WorkerPool:
    """
    Fixed-size pool of Worker threads.
    Uses query_count snapshots to compute per-epoch query counts
    without resetting any worker state.
    """

    def __init__(self, concurrency, weights_ref, weights_lock):
        self.weights_ref  = weights_ref
        self.weights_lock = weights_lock
        self.workers      = []
        self._epoch_baseline = 0   # query count snapshot at start of current epoch

        for _ in range(concurrency):
            w = Worker(weights_ref, weights_lock)
            w.start()
            self.workers.append(w)

    def connected_count(self):
        return sum(1 for w in self.workers if w.connected)

    def _total_queries(self):
        return sum(w.query_count for w in self.workers)

    def start_epoch(self):
        """Snapshot query count just before the RAPL measurement begins."""
        self._epoch_baseline = self._total_queries()

    def end_epoch(self):
        """Return queries completed during the last epoch."""
        return self._total_queries() - self._epoch_baseline

    def stop_all(self):
        for w in self.workers:
            w.stop()
        for w in self.workers:
            w.join(timeout=60)
        self.workers = []


# ─────────────────────────────────────────────────────────────────────────────
# PHASE LOOKUP
# ─────────────────────────────────────────────────────────────────────────────

def get_phase(epoch):
    """Return the phase dict that covers this epoch number (0-indexed)."""
    for phase in PHASES:
        if epoch < phase["end_epoch"]:
            return phase
    return PHASES[-1]


# ─────────────────────────────────────────────────────────────────────────────
# CSV PERSISTENCE  — one row per epoch, written immediately
# ─────────────────────────────────────────────────────────────────────────────

def save_row(row):
    if set(row.keys()) != set(FIELDNAMES):
        extra   = set(row.keys()) - set(FIELDNAMES)
        missing = set(FIELDNAMES) - set(row.keys())
        raise ValueError(f"Row mismatch — extra: {extra}, missing: {missing}")
    write_header = not os.path.isfile(RESULTS_FILE)
    with open(RESULTS_FILE, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    preflight()

    # Shared query weights — main thread updates this list in place.
    # Workers read it under weights_lock each time they pick a query.
    weights_ref  = list(PHASES[0]["weights"])
    weights_lock = threading.Lock()

    # Idle baseline measured once — same for all concurrency levels.
    idle_watts = measure_idle_power()

    for concurrency in FIXED_CONCURRENCY_LEVELS:
        print(f"\n{'═' * 64}")
        print(f"  FIXED CONCURRENCY: {concurrency}")
        print(f"{'═' * 64}")

        for repeat in range(REPEATS):
            print(f"\n  ── Repeat {repeat} ──────────────────────────────────────────")

            # Reset to first phase weights before each repeat
            with weights_lock:
                weights_ref[:] = PHASES[0]["weights"]

            pool = WorkerPool(concurrency, weights_ref, weights_lock)

            # Brief pause to let workers establish connections
            time.sleep(2)
            print(f"  Workers connected: {pool.connected_count()}/{concurrency}")

            prev_phase_name = None

            for epoch in range(N_EPOCHS):
                phase = get_phase(epoch)

                # Update query mix when phase changes
                if phase["name"] != prev_phase_name:
                    with weights_lock:
                        weights_ref[:] = phase["weights"]
                    print(
                        f"\n  → Phase change: {phase['name']}"
                        f"  weights={phase['weights']}"
                    )
                    prev_phase_name = phase["name"]

                # ── Measure this epoch ───────────────────────────────────────
                pool.start_epoch()
                epoch_energy  = measure_energy_joules(EPOCH_SECONDS)
                epoch_queries = pool.end_epoch()

                epoch_qpj  = epoch_queries / epoch_energy  if epoch_energy  > 0 else 0.0
                epoch_tput = epoch_queries / EPOCH_SECONDS

                row = {
                    "fixed_concurrency":    concurrency,
                    "repeat":               repeat,
                    "epoch":                epoch,
                    "phase_name":           phase["name"],
                    "query_weights":        str(phase["weights"]),
                    "connected_workers":    pool.connected_count(),
                    "epoch_queries":        epoch_queries,
                    "epoch_duration_s":     EPOCH_SECONDS,
                    "epoch_energy_j":       round(epoch_energy,  3),
                    "epoch_throughput_qps": round(epoch_tput,    6),
                    "epoch_qpj":            round(epoch_qpj,     6),
                    "idle_watts":           round(idle_watts,    3),
                }
                save_row(row)

                print(
                    f"    epoch={epoch:02d}  phase={phase['name']:<13}  "
                    f"queries={epoch_queries:4d}  "
                    f"qps={epoch_tput:.4f}  "
                    f"QpJ={epoch_qpj:.5f}"
                )

            pool.stop_all()
            print(f"\n  Repeat {repeat} complete.")

    print(f"\nAll done. Results saved to: {RESULTS_FILE}")
