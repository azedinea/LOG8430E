#!/bin/sh
# Dispatches "ycsb <load|run> <binding> ..." to the matching binding directory,
# so command lines keep the canonical YCSB form.
set -e
[ $# -lt 2 ] && { echo "usage: ycsb <load|run> <redis|mongodb|cassandra-cql> [options]"; exit 1; }
case "$2" in
  redis)          dir=/opt/ycsb/redis ;;
  mongodb)        dir=/opt/ycsb/mongodb ;;
  cassandra-cql)  dir=/opt/ycsb/cassandra ;;
  *) echo "unsupported binding: $2"; exit 1 ;;
esac
exec "$dir/bin/ycsb" "$@"
