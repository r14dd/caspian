#!/usr/bin/env bash
# Runs every browser suite once, one at a time, and prints one line per suite.
# Serves site/ on a free port unless QA_URL is already set. Logs: out/qa-logs/<suite>.log.
# SUITE_TIMEOUT (seconds, default 900) stops a suite that hangs; it then counts as failed.
set -u

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT" || exit 1
LOGS=out/qa-logs
mkdir -p "$LOGS"

SUITES="t1_load t2_slider t2b_scrub t2c_photoscrub t3_grid t4_islands t4b t5_charts t6_future t7_url t8_phone t9_a11y t10_vp t11_new t12_redesign probe_qa page2_qa places_qa test_view whole_qa widths_qa theme_qa"

server_pid=""
stop_server() {
  if [ -n "$server_pid" ]; then
    kill "$server_pid" 2>/dev/null
    wait "$server_pid" 2>/dev/null
  fi
}
trap stop_server EXIT
trap 'exit 130' INT TERM

if [ -z "${QA_URL:-}" ]; then
  port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("", 0)); print(s.getsockname()[1])')
  python3 -m http.server "$port" --directory site >/dev/null 2>&1 &
  server_pid=$!
  QA_URL="http://localhost:$port/"
  for _ in $(seq 50); do
    curl -sf -o /dev/null "$QA_URL" && break
    sleep 0.2
  done
fi
export QA_URL
echo "page: $QA_URL"

limit=${SUITE_TIMEOUT:-900}
failed=0
for name in $SUITES; do
  log="$LOGS/$name.log"
  nice -n 19 node "qa/$name.js" >"$log" 2>&1 &
  pid=$!
  waited=0
  while kill -0 "$pid" 2>/dev/null && [ "$waited" -lt "$limit" ]; do
    sleep 1
    waited=$((waited + 1))
  done
  if kill -0 "$pid" 2>/dev/null; then
    pkill -P "$pid" 2>/dev/null
    kill "$pid" 2>/dev/null
    wait "$pid" 2>/dev/null
    code="timeout"
    echo "stopped after ${limit}s" >>"$log"
  else
    wait "$pid"
    code=$?
  fi
  fails=$(awk '/^FAIL /{n++} END{print n+0}' "$log")
  printf '%-16s exit %-8s FAIL lines %s\n' "$name" "$code" "$fails"
  if [ "$code" != "0" ] || [ "$fails" -gt 0 ]; then
    failed=$((failed + 1))
  fi
done

if [ "$failed" -eq 0 ]; then
  echo "ALL SUITES PASSED"
else
  echo "$failed SUITES WITH FAILURES"
  exit 1
fi
