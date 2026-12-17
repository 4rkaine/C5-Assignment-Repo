#!/usr/bin/env bash
# Run a k6 load test, print the outcome, save the full log, and append the results to a CSV.
#
#   BASE_URL=https://your-public-host ./loadtest/run.sh search|mixed [-- extra k6 args]
#
# Optional env: RUN_LABEL (tag appended to the run id, e.g. after-index) VUS RAMP DURATION THINK SEARCH_ROLES SEEDED_ORDERS SEEDED_PATIENTS P95_READ_MS P95_SEARCH_MS P95_WRITE_MS
#               RESULTS_DIR (default loadtest/results)   K6_RAW=1 (also keep every raw data point as raw.csv.gz)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
TEST="${1:-}"; shift || true
case "$TEST" in search|mixed) ;; *) echo "usage: BASE_URL=https://host $0 search|mixed [-- k6 args]"; exit 2;; esac
[ "${1:-}" = "--" ] && shift
: "${BASE_URL:?Set BASE_URL, e.g. BASE_URL=https://abc.example.com}"
command -v k6 >/dev/null || { echo "k6 not found. Install it: brew install k6"; exit 2; }

RESULTS_DIR="${RESULTS_DIR:-$HERE/results}"
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-$TEST${RUN_LABEL:+-$RUN_LABEL}"
RUN_DIR="$RESULTS_DIR/logs/$RUN_ID"
CSV="$RESULTS_DIR/results.csv"
mkdir -p "$RUN_DIR"
export BASE_URL RUN_ID RUN_DIR

HEADER="run_id,timestamp_utc,test,base_url,scope,endpoint,requests,error_pct,avg_ms,p50_ms,p90_ms,p95_ms,p99_ms,max_ms,p95_limit_ms,threshold,peak_vus,duration_s"
{ echo "run_id:   $RUN_ID"; echo "test:     $TEST"; echo "base_url: $BASE_URL"; echo "k6:       $(k6 version | head -1)"
  echo "host:     $(uname -sm)"; env | grep -E '^(VUS|RAMP|DURATION|THINK|SEARCH_ROLES|SEEDED_|P95_)' | sort; } > "$RUN_DIR/meta.txt"
cat "$RUN_DIR/meta.txt"; echo

EXTRA=()
[ "${K6_RAW:-0}" = "1" ] && EXTRA+=(--out "csv=$RUN_DIR/raw.csv.gz")
START=$(date +%s)
( while sleep 20; do echo "  ... running, $(( $(date +%s) - START ))s elapsed (full log: $RUN_DIR/k6.log)"; done ) & HB=$!
trap 'kill $HB 2>/dev/null' EXIT

# stdout+stderr both go to the terminal and to k6.log
k6 run --no-color "${EXTRA[@]+"${EXTRA[@]}"}" "$@" "$HERE/$TEST.js" 2>&1 | tee "$RUN_DIR/k6.log"
CODE=${PIPESTATUS[0]}
kill $HB 2>/dev/null

if [ -s "$RUN_DIR/rows.csv" ]; then
  [ -s "$CSV" ] || echo "$HEADER" > "$CSV"
  cat "$RUN_DIR/rows.csv" >> "$CSV"
  echo "Appended $(wc -l < "$RUN_DIR/rows.csv" | tr -d ' ') rows to $CSV"
else
  echo "No summary was produced (the run aborted early?). See $RUN_DIR/k6.log"
fi
echo "Logs:    $RUN_DIR/"
case $CODE in 0) echo "Exit: 0 (all thresholds met)";; 99) echo "Exit: 99 (one or more thresholds FAILED)";; *) echo "Exit: $CODE (k6 error, see log)";; esac
exit $CODE
