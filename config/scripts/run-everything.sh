#!/usr/bin/env bash
# Runs the whole TP2 campaign: every database, on 3 then 5 nodes, one cluster at a time.
# Before each cluster starts, ALL stacks are stopped and their volumes removed, so only
# the cluster under test is running and it starts from empty volumes.
#
#   ./scripts/run-everything.sh [repetitions=10] [threads=16]
#
# Optional environment variables: DATABASES="redis mongodb cassandra", SIZES="3 5",
# plus those of run-all.sh (WORKLOADS, OPS_E, MONGO_W, CASS_CL).
# Launch from the config/ folder (Linux, macOS, WSL or Git Bash).
set -x
set -euo pipefail

REPS="${1:-10}"
THREADS="${2:-16}"
read -r -a DATABASES <<<"${DATABASES:-redis mongodb cassandra}"
read -r -a SIZES <<<"${SIZES:-3 5}"

cd "$(dirname "$0")/.."

stop_all() {
  for f in docker-compose-*-*.yml; do
    docker compose -f "$f" --profile client down -v --remove-orphans >/dev/null 2>&1 || true
  done
}

assert_nothing_running() {
  local running
  running="$(docker ps --format '{{.Names}}' | grep -E '^bench-' || true)"
  if [ -n "$running" ]; then
    echo "ERROR: benchmark containers still running:" $running >&2
    exit 1
  fi
}

# Always leave the machine clean, even after a failure or Ctrl+C
trap 'echo "Stopping all stacks..."; stop_all' EXIT

if [ -d results ] && [ -z "${KEEP_RESULTS:-}" ]; then
  mv results "results-$(date +%Y%m%d-%H%M%S)"
fi

for db in "${DATABASES[@]}"; do
  for n in "${SIZES[@]}"; do
    echo
    echo "################  $db - $n nodes  ################"
    stop_all
    assert_nothing_running
    NO_CACHE=1 ./scripts/run-all.sh "$db" "$n" "$REPS" "$THREADS"
  done
done

stop_all
assert_nothing_running
python3 scripts/parse-results.py results
echo "Campaign complete: see results/raw_results.csv, results/summary.csv and results/replication_impact.csv"
