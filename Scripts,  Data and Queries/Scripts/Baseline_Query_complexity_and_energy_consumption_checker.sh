#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   ./run_energy.sh Q1_simple.sql 10 results.csv
#
# It will append results to results.csv

SQL_FILE="${1:?sql file required}"
RUNS="${2:-10}"
OUTCSV="${3:-results.csv}"

DB="tpcds100"
USER="tpcdsuser"
HOST="localhost"

RAPL="/sys/devices/virtual/powercap/intel-rapl/intel-rapl:0/energy_uj"   # package energy (microjoules)
MAX_ENERGY_FILE="/sys/devices/virtual/powercap/intel-rapl/intel-rapl:0/max_energy_range_uj"

if [[ ! -r "$RAPL" ]]; then
  echo "ERROR: Cannot read $RAPL"
  echo "Check: ls /sys/class/powercap/ and update RAPL path in script."
  exit 1
fi

MAX_ENERGY=$(cat "$MAX_ENERGY_FILE")

# Create CSV header if file doesn't exist
if [[ ! -f "$OUTCSV" ]]; then
  echo "timestamp,query_file,run,energy_j,elapsed_s,avg_power_w" > "$OUTCSV"
fi

# Warm-up run (not recorded) to reduce first-run cache weirdness
psql -h "$HOST" -U "$USER" -d "$DB" -v ON_ERROR_STOP=1 -f "$SQL_FILE" >/dev/null

for i in $(seq 1 "$RUNS"); do
  start=$(cat "$RAPL")
  t0=$(date +%s.%N)

  # Run query, discard output (important to avoid huge prints)
  psql -h "$HOST" -U "$USER" -d "$DB" -v ON_ERROR_STOP=1 -f "$SQL_FILE" >/dev/null

  t1=$(date +%s.%N)
  end=$(cat "$RAPL")

  # elapsed time
  elapsed=$(python3 - <<PY
t0=float("$t0"); t1=float("$t1")
print(t1-t0)
PY
)

  # handle possible wraparound of RAPL counter
  energy_uj=$(python3 - <<PY
start=int("$start"); end=int("$end"); maxe=int("$MAX_ENERGY")
if end >= start:
    print(end-start)
else:
    print((maxe-start)+end)
PY
)

  energy_j=$(python3 - <<PY
print(int("$energy_uj")/1e6)
PY
)

  avg_power=$(python3 - <<PY
e=float("$energy_j"); t=float("$elapsed")
print(e/t if t>0 else 0.0)
PY
)

  ts=$(date -Iseconds)
  echo "$ts,$SQL_FILE,$i,$energy_j,$elapsed,$avg_power" >> "$OUTCSV"
  echo "Run $i/$RUNS done: energy=${energy_j} J, time=${elapsed}s, avg_power=${avg_power} W"
done
