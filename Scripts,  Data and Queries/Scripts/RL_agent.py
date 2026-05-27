#!/usr/bin/env python3
"""

"""

import csv
import json
import math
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

# Arms: concurrency levels the bandit can choose from.



ARMS = [32, 64, 96, 128, 192]

# UCB exploration constant.
# Larger C = more exploration (tries arms more evenly).
# Smaller C = more exploitation (sticks to best arm sooner).
# With QpJ rewards in range ~0.03–0.13, C=0.05 gives exploration roughly
# 30–50 % of the reward scale at t=10 — a reasonable starting point.
# If the agent is too slow to converge, reduce C. If it never explores, raise it.
UCB_C = 0.05

REPEATS       = 3    # independent full runs of the agent (for statistical validity)
EPOCH_SECONDS = 120   # must match static_baseline.py; must be a multiple of 5
N_EPOCHS      = 15   # must match static_baseline.py
IDLE_SECONDS  = 60   # idle baseline at the start; must be a multiple of 5

RESULTS_FILE = "/home/priyankesh/rl_agent_results.csv"

RAPL_PATH   = "/sys/class/powercap/intel-rapl:0/energy_uj"
MAX_RAPL_UJ = 2 ** 32

# ─────────────────────────────────────────────────────────────────────────────
# WORKLOAD PHASES
# ─────────────────────────────────────────────────────────────────────────────
# MUST be identical to static_baseline.py — same phases, same timing.
# "weights" order: [simple, medium, complex]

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
    "repeat", "epoch",
    "phase_name", "query_weights",
    "chosen_concurrency", "connected_workers",
    "epoch_queries", "epoch_duration_s",
    "epoch_energy_j", "epoch_throughput_qps", "epoch_qpj",
    "idle_watts", "ucb_c",
    "arm_counts", "arm_values", "ucb_scores",
]


# ─────────────────────────────────────────────────────────────────────────────
# UCB BANDIT
# ─────────────────────────────────────────────────────────────────────────────

class UCBBandit:
    """
    UCB1 multi-armed bandit.

    Arms are concurrency levels (integers).
    Reward is QpJ (queries per joule) from the last epoch.

    select_arm() guarantees each arm is pulled at least once before
    any exploitation, preventing division-by-zero in the UCB formula.

    update() uses an incremental mean — no list of all past rewards needed.
    """

    def __init__(self, arms, c):
        self.arms   = list(arms)
        self.c      = c
        self.counts = {a: 0   for a in arms}   # pulls per arm
        self.values = {a: 0.0 for a in arms}   # mean reward per arm
        self.t      = 0                         # total pulls so far

    def select_arm(self):
        # Exploration phase: try each arm once before comparing UCB scores.
        # This avoids ln(0) in the UCB formula and ensures no arm is permanently ignored.
        for arm in self.arms:
            if self.counts[arm] == 0:
                return arm

        # Exploitation phase: pick arm with highest UCB score.
        best_arm   = None
        best_score = -1.0
        for arm in self.arms:
            exploit = self.values[arm]
            explore = self.c * math.sqrt(math.log(self.t) / self.counts[arm])
            score   = exploit + explore
            if score > best_score:
                best_score = score
                best_arm   = arm
        return best_arm

    def update(self, arm, reward):
        """Update arm statistics with the observed reward."""
        self.counts[arm] += 1
        self.t           += 1
        # Incremental mean update: avoids storing all past rewards
        self.values[arm] += (reward - self.values[arm]) / self.counts[arm]

    def get_ucb_scores(self):
        """
        Return current UCB scores for all arms.
        Arms with zero pulls return None (not yet explored).
        Used for logging only — not for arm selection.
        """
        scores = {}
        for arm in self.arms:
            if self.counts[arm] == 0 or self.t == 0:
                scores[arm] = None
            else:
                exploit = self.values[arm]
                explore = self.c * math.sqrt(math.log(self.t) / self.counts[arm])
                scores[arm] = round(exploit + explore, 6)
        return scores

    def best_arm(self):
        """Return the arm with the highest mean reward (ignoring exploration bonus)."""
        return max(
            (a for a in self.arms if self.counts[a] > 0),
            key=lambda a: self.values[a],
            default=None,
        )


# ─────────────────────────────────────────────────────────────────────────────
# PREFLIGHT
# ─────────────────────────────────────────────────────────────────────────────

def preflight():
    errors = []

    if os.geteuid() != 0:
        errors.append("Must run as root:  sudo python3 rl_agent.py")

    if not os.path.exists(RAPL_PATH):
        errors.append(f"RAPL counter not found at {RAPL_PATH}")

    if not simple_queries or not medium_queries or not complex_queries:
        errors.append("Query lists are empty — paste queries into the QUERIES section")

    if EPOCH_SECONDS % 5 != 0:
        errors.append(f"EPOCH_SECONDS ({EPOCH_SECONDS}) must be a multiple of 5")

    if IDLE_SECONDS % 5 != 0:
        errors.append(f"IDLE_SECONDS ({IDLE_SECONDS}) must be a multiple of 5")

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

    if len(ARMS) < 2:
        errors.append("ARMS must contain at least 2 concurrency levels")

    if errors:
        print("PREFLIGHT FAILED — fix these before running:\n")
        for msg in errors:
            print(f"  ✗  {msg}")
        sys.exit(1)

    run_duration_s = N_EPOCHS * EPOCH_SECONDS
    total_s        = REPEATS * (IDLE_SECONDS + run_duration_s)
    est_h, est_rem = divmod(total_s // 60, 60)

    print("Preflight passed.\n")
    print(f"  Arms (concurrency levels) : {ARMS}")
    print(f"  UCB exploration constant  : {UCB_C}")
    print(f"  Repeats                   : {REPEATS}")
    print(f"  Epochs per repeat         : {N_EPOCHS} × {EPOCH_SECONDS}s = {run_duration_s}s")
    print(f"  Phases                    : {[p['name'] for p in PHASES]}")
    print(f"  Total est. time           : ~{est_h}h {est_rem}m")
    print(f"  Results file              : {RESULTS_FILE}")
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
    duration_s must be a multiple of 5.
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
    Reads current query weights from a shared list under a lock —
    the main thread updates this list at phase boundaries without
    needing to restart workers.

    query_count is cumulative and never reset between epochs.
    """

    def __init__(self, weights_ref, weights_lock):
        super().__init__(daemon=True)
        self._stop_event        = threading.Event()
        self.weights_ref  = weights_ref
        self.weights_lock = weights_lock
        self.query_count  = 0       # cumulative, never reset
        self.connected    = False

    def stop(self):
        self._stop_event.set()

    def run(self):
        try:
            conn = psycopg2.connect(**DB_CONFIG, connect_timeout=10)
            conn.autocommit = True
            self.connected  = True
            cur = conn.cursor()

            while not self._stop_event.is_set():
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
            pass    # connection failure — worker exits quietly


# ─────────────────────────────────────────────────────────────────────────────
# DYNAMIC WORKER POOL
# ─────────────────────────────────────────────────────────────────────────────

class WorkerPool:
    """
    Dynamic pool of Worker threads. The bandit calls adjust_to(n) each epoch
    to change concurrency level.

    When reducing concurrency:
      - The excess workers are removed from self.workers immediately
        (so they are excluded from the next epoch's query count snapshot).
      - Their stop events are set, and they are joined in a background
        thread so the main thread is not blocked waiting for long-running
        queries to finish.

    When increasing concurrency:
      - New workers are started and added to self.workers immediately.
      - They may take ~1s to connect — this is acceptable overhead.

    query_count snapshots use only self.workers, so retired workers'
    remaining queries after stop() are not counted in the next epoch.
    """

    def __init__(self, initial_concurrency, weights_ref, weights_lock):
        self.weights_ref  = weights_ref
        self.weights_lock = weights_lock
        self.workers      = []
        self._epoch_baseline = 0
        self._grow(initial_concurrency)

    # ── Internal ──────────────────────────────────────────────────────────────

    def _grow(self, n):
        for _ in range(n):
            w = Worker(self.weights_ref, self.weights_lock)
            w.start()
            self.workers.append(w)

    def _shrink(self, n):
        # Remove last n workers from the active list immediately
        retiring       = self.workers[-n:]
        self.workers   = self.workers[:-n]

        # Signal them to stop — each will finish its current query then exit
        for w in retiring:
            w.stop()

        # Join them in the background so the main thread is not blocked
        def _join_all(workers):
            for w in workers:
                w.join(timeout=90)

        t = threading.Thread(target=_join_all, args=(retiring,), daemon=True)
        t.start()

    # ── Public ────────────────────────────────────────────────────────────────

    def adjust_to(self, target):
        """
        Adjust pool size to target concurrency.
        Called by the bandit at the start of each epoch, before RAPL measurement.
        """
        current = len(self.workers)
        if target > current:
            self._grow(target - current)
        elif target < current:
            self._shrink(current - target)
        # If target == current: no change needed

    def connected_count(self):
        return sum(1 for w in self.workers if w.connected)

    def _total_queries(self):
        # Only counts active workers — retired workers are excluded
        return sum(w.query_count for w in self.workers)

    def start_epoch(self):
        """Snapshot query count just before the RAPL measurement begins."""
        self._epoch_baseline = self._total_queries()

    def end_epoch(self):
        """Return queries completed by active workers during the last epoch."""
        return self._total_queries() - self._epoch_baseline

    def stop_all(self):
        """Stop all workers and wait for them to finish."""
        for w in self.workers:
            w.stop()
        for w in self.workers:
            w.join(timeout=90)
        self.workers = []


# ─────────────────────────────────────────────────────────────────────────────
# PHASE LOOKUP
# ─────────────────────────────────────────────────────────────────────────────

def get_phase(epoch):
    """Return the phase dict covering this epoch number (0-indexed)."""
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

    # Shared weights — updated by main thread at phase boundaries.
    # Workers read this under weights_lock.
    weights_ref  = list(PHASES[0]["weights"])
    weights_lock = threading.Lock()

    # Idle baseline measured once — constant for the whole experiment.
    idle_watts = measure_idle_power()

    for repeat in range(REPEATS):
        print(f"\n{'═' * 64}")
        print(f"  REPEAT {repeat}")
        print(f"{'═' * 64}")

        # Fresh bandit for each repeat — independent learning run
        bandit = UCBBandit(ARMS, UCB_C)

        # Reset to first phase weights
        with weights_lock:
            weights_ref[:] = PHASES[0]["weights"]

        # Start pool at the smallest arm to avoid connection storm
        pool = WorkerPool(ARMS[0], weights_ref, weights_lock)
        time.sleep(2)   # let initial workers connect
        print(f"  Initial arm: {ARMS[0]}, connected: {pool.connected_count()}/{ARMS[0]}")

        prev_phase_name = None

        for epoch in range(N_EPOCHS):
            phase = get_phase(epoch)

            # ── 1. Agent selects arm ─────────────────────────────────────────
            arm = bandit.select_arm()

            # ── 2. Adjust pool before measurement starts ──────────────────────
            pool.adjust_to(arm)

            # ── 3. Update query mix if phase changed ──────────────────────────
            if phase["name"] != prev_phase_name:
                with weights_lock:
                    weights_ref[:] = phase["weights"]
                print(
                    f"\n  → Phase change: {phase['name']}"
                    f"  weights={phase['weights']}"
                )
                prev_phase_name = phase["name"]

            # ── 4. Measure epoch ──────────────────────────────────────────────
            pool.start_epoch()
            epoch_energy  = measure_energy_joules(EPOCH_SECONDS)
            epoch_queries = pool.end_epoch()

            epoch_qpj  = epoch_queries / epoch_energy  if epoch_energy  > 0 else 0.0
            epoch_tput = epoch_queries / EPOCH_SECONDS

            # ── 5. Update bandit with observed reward ─────────────────────────
            bandit.update(arm, epoch_qpj)

            # ── 6. Log and save ───────────────────────────────────────────────
            ucb_scores = bandit.get_ucb_scores()

            row = {
                "repeat":               repeat,
                "epoch":                epoch,
                "phase_name":           phase["name"],
                "query_weights":        str(phase["weights"]),
                "chosen_concurrency":   arm,
                "connected_workers":    pool.connected_count(),
                "epoch_queries":        epoch_queries,
                "epoch_duration_s":     EPOCH_SECONDS,
                "epoch_energy_j":       round(epoch_energy,  3),
                "epoch_throughput_qps": round(epoch_tput,    6),
                "epoch_qpj":            round(epoch_qpj,     6),
                "idle_watts":           round(idle_watts,    3),
                "ucb_c":                UCB_C,
                "arm_counts":           json.dumps(bandit.counts),
                "arm_values":           json.dumps(
                                            {str(a): round(v, 6)
                                             for a, v in bandit.values.items()}
                                        ),
                "ucb_scores":           json.dumps(
                                            {str(a): s
                                             for a, s in ucb_scores.items()}
                                        ),
            }
            save_row(row)

            print(
                f"    epoch={epoch:02d}  arm={arm:3d}  "
                f"queries={epoch_queries:4d}  "
                f"qps={epoch_tput:.4f}  "
                f"QpJ={epoch_qpj:.5f}  "
                f"best={bandit.best_arm()}"
            )

        pool.stop_all()

        # Print final learned values for this repeat
        print(f"\n  Repeat {repeat} complete.")
        print(f"  Final arm values (mean QpJ per arm):")
        for arm in ARMS:
            print(
                f"    c={arm:3d}  pulls={bandit.counts[arm]:2d}"
                f"  mean_QpJ={bandit.values[arm]:.5f}"
            )
        print(f"  Best arm learned: c={bandit.best_arm()}")

    print(f"\nAll done. Results saved to: {RESULTS_FILE}")
