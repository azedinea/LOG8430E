#!/usr/bin/env bash
# Complete YCSB campaign for ONE database and ONE cluster size, following the TP2 guide:
#   1. start the replicated cluster (3 or 5 containers, one node each)
#   2. check connectivity and replication (scripts/check-cluster.sh)
#   3. for each workload, 10 times: delete data -> load -> run -> delete data
#
#   ./scripts/run-all.sh <redis|mongodb|cassandra> <3|5> [repetitions=10] [threads=16]
#
# Environment variables (optional):
#   WORKLOADS="a b c d e"   workloads to run
#   OPS_E=20000             operationcount for workload E (scans are ~50x more expensive)
#   MONGO_W=majority        MongoDB write concern (majority | 1)
#   CASS_CL=QUORUM          Cassandra read/write consistency level (QUORUM | ONE | ALL)
#
# Launch from the config/ folder (Linux, macOS, WSL or Git Bash).
# Outputs go to results/<db>-<n>/ ; the cluster is left running (run-everything.sh stops it).
set -x
set -euo pipefail

DB="${1:?usage: run-all.sh <redis|mongodb|cassandra> <3|5> [repetitions] [threads]}"
N="${2:?usage: run-all.sh <redis|mongodb|cassandra> <3|5> [repetitions] [threads]}"
REPS="${3:-10}"
THREADS="${4:-16}"
WORKLOADS="${WORKLOADS:-a b c d e}"
OPS_E="${OPS_E:-20000}"
MONGO_W="${MONGO_W:-majority}"
CASS_CL="${CASS_CL:-QUORUM}"

COMPOSE="docker-compose-${DB}-${N}.yml"
OUT="${OUT_DIR:-results/${DB}-${N}}"
[ -f "$COMPOSE" ] || { echo "missing $COMPOSE"; exit 1; }

dc() { docker compose -f "$COMPOSE" "$@"; }

nodes() { local prefix="$1" sep="${2:- }" out=""; for i in $(seq 1 "$N"); do out+="${out:+$sep}${prefix}${i}"; done; echo "$out"; }

case "$DB" in
  redis)
    BINDING=redis
    NODES=$(nodes redis)
    # The binding connects to one node; writes must go to the primary.
    DBPROPS=(-p redis.host=redis1 -p redis.port=6379)
    reset() {
      # FLUSHALL is replicated; WAIT blocks until every replica acknowledged it
      printf 'FLUSHALL\nWAIT %d 10000\n' "$((N - 1))" | dc exec -T redis1 redis-cli >/dev/null
    }
    ;;
  mongodb)
    BINDING=mongodb
    NODES=$(nodes mongo)
    HOSTS=$(for i in $(seq 1 "$N"); do printf 'mongo%d:27017,' "$i"; done); HOSTS=${HOSTS%,}
    URI="mongodb://${HOSTS}/ycsb?replicaSet=rs0&w=${MONGO_W}&maxPoolSize=32"
    DBPROPS=(-p "mongodb.url=${URI}")
    reset() {
      dc exec -T mongo1 mongosh --quiet "mongodb://${HOSTS}/ycsb?replicaSet=rs0" \
        --eval 'db.dropDatabase({w: "majority"})' >/dev/null
    }
    ;;
  cassandra)
    BINDING=cassandra-cql
    NODES=$(nodes cassandra)
    DBPROPS=(-p "hosts=$(nodes cassandra ,)" -p port=9042 -p cassandra.keyspace=ycsb
             -p "cassandra.readconsistencylevel=${CASS_CL}" -p "cassandra.writeconsistencylevel=${CASS_CL}")
    reset() {
      dc exec -T cassandra1 cqlsh -e 'TRUNCATE ycsb.usertable;' >/dev/null
      # TRUNCATE takes a snapshot on every node; remove them so disks do not fill up
      for node in $NODES; do dc exec -T "$node" nodetool clearsnapshot --all >/dev/null; done
    }
    ;;
  *) echo "unknown database: $DB"; exit 1 ;;
esac

mkdir -p "$OUT"
{
  echo "date: $(date -Iseconds)"
  echo "host: $(uname -a)"
  docker version --format 'docker: {{.Server.Version}}'
  docker compose version
  echo "database: $DB  nodes: $N  threads: $THREADS  repetitions: $REPS"
  echo "workloads: $WORKLOADS  operationcount(E): $OPS_E"
  if [ "$DB" = mongodb ]; then echo "write concern: $MONGO_W"; fi
  if [ "$DB" = cassandra ]; then echo "consistency level: $CASS_CL  replication factor: $N"; fi
} >> "$OUT/environment.txt"

echo "### Step 1 - start the $N-node $DB cluster"
dc build ${NO_CACHE:+--no-cache} ycsb
# shellcheck disable=SC2086
dc up -d --wait --wait-timeout 900 $NODES
case "$DB" in
  mongodb)   dc run --rm --no-deps mongo-init ;;
  cassandra) dc run --rm --no-deps cassandra-init ;;
esac

echo "### Step 2 - connectivity and replication check"
./scripts/check-cluster.sh "$DB" "$N" | tee "$OUT/connectivity.txt"

echo "### Step 3 - YCSB: delete -> load -> run -> delete, $REPS times per workload"
ycsb() {  # ycsb <load|run> <workload> <rep> [extra args...]
  local phase="$1" wl="$2" rep="$3"; shift 3
  local name; name=$(printf '%s_workload%s_r%02d' "$phase" "$wl" "$rep")
  local wlfile="workloads/workload${wl}"
  if [ "$wl" = x ]; then wlfile="/config/workloadx"; fi
  local cmd=(docker compose -f "$COMPOSE" run --rm --no-deps -T ycsb "$phase" "$BINDING" -s
             -P "$wlfile" -P /config/common.properties
             -threads "$THREADS" "${DBPROPS[@]}" "$@")
  printf "%q " "${cmd[@]}" >> "$OUT/commands.txt"; echo >> "$OUT/commands.txt"
  "${cmd[@]}" > "$OUT/${name}.txt" 2> "$OUT/${name}.log"
}

for wl in $WORKLOADS; do
  extra=""
  if [ "$wl" = e ]; then extra="-p operationcount=${OPS_E}"; fi
  for rep in ${REP_LIST:-$(seq 1 "$REPS")}; do
    echo "  $DB-$N  workload $(echo "$wl" | tr a-z A-Z)  repetition $rep/$REPS"
    reset
    ycsb load "$wl" "$rep"
    # shellcheck disable=SC2086
    ycsb run "$wl" "$rep" $extra
    reset
  done
done

echo "Done: $OUT"
