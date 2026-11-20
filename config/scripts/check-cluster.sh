#!/usr/bin/env bash
# Step 2 of the TP2 guide: checks that the replicated cluster is healthy and that a
# write on one node can be read from another node, BEFORE YCSB is used.
#
#   ./scripts/check-cluster.sh <redis|mongodb|cassandra> <3|5>
#
# Prints a report (also saved by run-all.sh to results/<db>-<n>/connectivity.txt)
# and exits with a non-zero code if the check fails.

set -euo pipefail

DB="${1:?usage: check-cluster.sh <redis|mongodb|cassandra> <3|5>}"
N="${2:?usage: check-cluster.sh <redis|mongodb|cassandra> <3|5>}"
COMPOSE="docker-compose-${DB}-${N}.yml"
dc() { docker compose -f "$COMPOSE" "$@"; }
fail() { echo "CHECK FAILED: $*" >&2; exit 1; }

echo "=== Connectivity check: $DB, $N nodes ($(date -Iseconds)) ==="
dc ps --format 'table {{.Name}}\t{{.Status}}'
echo

case "$DB" in
  redis)
    echo "--- INFO replication on the primary (redis1)"
    info="$(dc exec -T redis1 redis-cli INFO replication | tr -d '\r')"
    echo "$info"
    grep -q "^role:master" <<<"$info" || fail "redis1 is not the primary"
    grep -q "^connected_slaves:$((N - 1))$" <<<"$info" || fail "expected $((N - 1)) connected replicas"

    echo "--- write on redis1, read on every replica"
    printf 'SET tp2:check ok\nWAIT %d 5000\n' "$((N - 1))" | dc exec -T redis1 redis-cli
    for i in $(seq 2 "$N"); do
      v="$(dc exec -T "redis$i" redis-cli GET tp2:check | tr -d '\r')"
      echo "redis$i: GET tp2:check -> $v"
      [ "$v" = ok ] || fail "redis$i did not receive the replicated key"
    done
    dc exec -T redis1 redis-cli DEL tp2:check >/dev/null
    ;;

  mongodb)
    echo "--- rs.status()"
    status="$(dc exec -T mongo1 mongosh --quiet --eval \
      'rs.status().members.map(m => m.name + "  " + m.stateStr + "  health=" + m.health).join("\n")' | tr -d '\r')"
    echo "$status"
    [ "$(grep -c '  PRIMARY  ' <<<"$status")" -eq 1 ] || fail "expected exactly one PRIMARY"
    [ "$(grep -c '  SECONDARY  ' <<<"$status")" -eq "$((N - 1))" ] || fail "expected $((N - 1)) SECONDARY members"
    primary="$(grep '  PRIMARY  ' <<<"$status" | cut -d: -f1)"

    echo "--- insert on the primary with w=$N, read on every secondary"
    dc exec -T "$primary" mongosh --quiet --eval \
      "db.getSiblingDB('tp2check').c.insertOne({_id: 1, ok: 'ok'}, {writeConcern: {w: $N, wtimeout: 10000}})"
    for node in $(grep '  SECONDARY  ' <<<"$status" | cut -d: -f1); do
      v="$(dc exec -T "$node" mongosh --quiet --eval \
        "db.getMongo().setReadPref('secondary'); db.getSiblingDB('tp2check').c.findOne({_id: 1}).ok" | tr -d '\r')"
      echo "$node: findOne -> $v"
      [ "$v" = ok ] || fail "$node did not receive the replicated document"
    done
    dc exec -T "$primary" mongosh --quiet --eval "db.getSiblingDB('tp2check').dropDatabase()" >/dev/null
    ;;

  cassandra)
    echo "--- nodetool status"
    status="$(dc exec -T cassandra1 nodetool status | tr -d '\r')"
    echo "$status"
    [ "$(grep -c '^UN' <<<"$status")" -eq "$N" ] || fail "expected $N nodes Up/Normal"

    echo "--- keyspace ycsb"
    dc exec -T cassandra1 cqlsh -e "DESCRIBE KEYSPACE ycsb;" | grep -i "replication"

    echo "--- write with CONSISTENCY ALL on cassandra1, read with CONSISTENCY ONE on every node"
    dc exec -T cassandra1 cqlsh -e \
      "CONSISTENCY ALL; INSERT INTO ycsb.usertable (y_id, field0) VALUES ('tp2-check', 'ok');"
    for i in $(seq 1 "$N"); do
      out="$(dc exec -T "cassandra$i" cqlsh -e \
        "CONSISTENCY ONE; SELECT field0 FROM ycsb.usertable WHERE y_id = 'tp2-check';" | tr -d '\r')"
      echo "cassandra$i: $(grep -o ' ok$' <<<"$out" || echo 'missing')"
      grep -q ' ok$' <<<"$out" || fail "cassandra$i did not return the replicated row"
    done
    dc exec -T cassandra1 cqlsh -e "CONSISTENCY ALL; DELETE FROM ycsb.usertable WHERE y_id = 'tp2-check';"
    ;;

  *) fail "unknown database: $DB" ;;
esac

echo
echo "CHECK OK: $DB cluster with $N nodes is replicated and reachable"
