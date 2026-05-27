import psycopg2
import threading
import time
import random
import csv
import os

# -------------------------
# CONFIG
# -------------------------
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "database": "tpcds100",
    "user": "tpcdsuser",
    "password": "tpcds123"
}

CONCURRENCY_LEVELS = [1, 2, 4, 8, 16, 32, 48, 64, 96, 128, 160, 192, 224, 256]
RUN_TIME_SECONDS = 300
WARMUP_SECONDS = 30
REPEATS = 3
RESULTS_FILE = "/home/priyankesh/results.csv"

# RAPL register max (32-bit on most Intel laptops)
MAX_RAPL_UJ = 2 ** 32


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
# -------------------------------------

# -------------------------
# RAPL
# -------------------------
RAPL_PATH = "/sys/class/powercap/intel-rapl:0/energy_uj"

def read_rapl_energy():
    with open(RAPL_PATH, "r") as f:
        return int(f.read().strip())

def rapl_delta(start_uj, end_uj):
    """Handle counter wraparound."""
    delta = end_uj - start_uj
    if delta < 0:
        delta += MAX_RAPL_UJ
    return delta

# -------------------------
# IDLE BASELINE
# -------------------------
def measure_idle_power(duration=60):
    """
    Measure average system idle power with no queries running.
    Call once before the experiment loop.
    Returns idle power in Watts.
    """
    print(f"Measuring idle baseline for {duration}s (no queries) ...")
    start = read_rapl_energy()
    time.sleep(duration)
    end = read_rapl_energy()
    idle_joules = rapl_delta(start, end) / 1e6
    idle_watts = idle_joules / duration
    print(f"  Idle power: {idle_watts:.2f} W  ({idle_joules:.1f} J over {duration}s)")
    return idle_watts

# -------------------------
# WORKER THREAD
# -------------------------
class Worker(threading.Thread):
    def __init__(self, stop_event):
        super().__init__(daemon=True)
        self.stop_event = stop_event
        self.query_count = 0
        self.latencies = []          # per-query latency in seconds

    def run(self):
        try:
            conn = psycopg2.connect(**DB_CONFIG)
            conn.autocommit = True
            cur = conn.cursor()

            while not self.stop_event.is_set():
                qtype = random.choices(
                    ["simple", "medium", "complex"],
                    weights=[0.3, 0.4, 0.3]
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
                    latency = time.perf_counter() - t0
                    self.query_count += 1
                    self.latencies.append(latency)
                except Exception:
                    pass                 # timeout or error — skip, keep running

            cur.close()
            conn.close()
        except Exception as e:
            print(f"  [Worker] Connection error: {e}")

# -------------------------
# EXPERIMENT
# -------------------------
def run_experiment(concurrency, run_id, idle_watts):
    print(f"  concurrency={concurrency}, run={run_id}  |  warmup {WARMUP_SECONDS}s ...")

    stop_event = threading.Event()
    workers = [Worker(stop_event) for _ in range(concurrency)]

    # --- start workers ---
    for w in workers:
        w.start()

    # --- warmup (not measured) ---
    time.sleep(WARMUP_SECONDS)

    # --- start measurement window ---
    start_energy = read_rapl_energy()
    start_time   = time.perf_counter()

    time.sleep(RUN_TIME_SECONDS)

    # --- end measurement window BEFORE joining ---
    end_time   = time.perf_counter()
    end_energy = read_rapl_energy()

    # --- signal workers to stop ---
    stop_event.set()
    for w in workers:
        w.join(timeout=60)           # cap join wait so hung queries don't block forever

    # --- aggregate ---
    total_queries = sum(w.query_count for w in workers)
    all_latencies = [l for w in workers for l in w.latencies]

    total_time    = end_time - start_time          # ≈ RUN_TIME_SECONDS always
    energy_joules = rapl_delta(start_energy, end_energy) / 1e6

    throughput        = total_queries / total_time if total_time > 0 else 0
    energy_per_query  = energy_joules / total_queries if total_queries > 0 else 0
    qpj               = total_queries / energy_joules if energy_joules > 0 else 0

    # idle-subtracted energy (useful-work energy only)
    idle_energy       = idle_watts * total_time
    active_energy     = max(energy_joules - idle_energy, 0)
    active_epq        = active_energy / total_queries if total_queries > 0 else 0
    active_qpj        = total_queries / active_energy if active_energy > 0 else 0

    # latency stats
    avg_latency = sum(all_latencies) / len(all_latencies) if all_latencies else 0
    p95_latency = sorted(all_latencies)[int(len(all_latencies) * 0.95)] if all_latencies else 0
    p99_latency = sorted(all_latencies)[int(len(all_latencies) * 0.99)] if all_latencies else 0

    return {
        "concurrency":       concurrency,
        "run":               run_id,
        "total_queries":     total_queries,
        "total_time_s":      round(total_time, 3),
        "energy_joules":     round(energy_joules, 3),
        "idle_watts":        round(idle_watts, 3),
        "active_energy_j":   round(active_energy, 3),
        "throughput_qps":    round(throughput, 6),
        "energy_per_query":  round(energy_per_query, 4),
        "queries_per_joule": round(qpj, 6),
        "active_epq":        round(active_epq, 4),
        "active_qpj":        round(active_qpj, 6),
        "avg_latency_s":     round(avg_latency, 4),
        "p95_latency_s":     round(p95_latency, 4),
        "p99_latency_s":     round(p99_latency, 4),
    }

# -------------------------
# SAVE
# -------------------------
def save_results(filename, results):
    file_exists = os.path.isfile(filename)
    with open(filename, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        if not file_exists:
            writer.writeheader()
        writer.writerows(results)

# -------------------------
# MAIN
# -------------------------
if __name__ == "__main__":
    # Sanity check — abort early if query lists are empty
    assert simple_queries  and medium_queries and complex_queries, \
        "Fill in simple_queries, medium_queries, complex_queries before running."

    idle_watts = measure_idle_power(duration=60)

    all_results = []

    for concurrency in CONCURRENCY_LEVELS:
        print(f"\n=== Concurrency {concurrency} ===")
        for run in range(REPEATS):
            result = run_experiment(concurrency, run, idle_watts)
            all_results.append(result)
            print(
                f"    done | queries={result['total_queries']}  "
                f"qps={result['throughput_qps']:.4f}  "
                f"QpJ={result['queries_per_joule']:.5f}  "
                f"active_QpJ={result['active_qpj']:.5f}  "
                f"p95={result['p95_latency_s']:.2f}s"
            )

    save_results(RESULTS_FILE, all_results)
    print(f"\nDone. Results saved to {RESULTS_FILE}")