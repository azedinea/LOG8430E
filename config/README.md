# Reproducing the experiments (replicated version, 3 and 5 nodes)

This folder follows the *Experimental Guide for TP2 – LOG8430E*. Each database is
deployed as a **replicated** cluster of 3 containers, then 5 containers, with one
node per container. YCSB then runs every workload 10 times with the cycle
*delete → load → run → delete*.

YCSB is built from commit `ae02b31f` of https://github.com/brianfrankcooper/YCSB.

## Topologies

| Database | Replication model | 3 nodes | 5 nodes | YCSB connects to |
|---|---|---|---|---|
| Redis 7.2.5 | Asynchronous primary → replicas | `redis1` primary + 2 replicas | `redis1` primary + 4 replicas | `redis1` (the primary) |
| MongoDB 7.0.14 | Replica set `rs0` (1 primary, oplog replication) | 1 primary + 2 secondaries | 1 primary + 4 secondaries | the replica set (driver finds the primary) |
| Cassandra 4.1.6 | Masterless ring, keyspace RF = number of nodes | RF = 3 | RF = 5 | all nodes (token-aware driver) |

In every topology, each node holds a full copy of the data, so adding nodes adds
replication work and no capacity.

## Contents

| File | Purpose |
|---|---|
| `docker-compose-redis-3.yml`, `docker-compose-redis-5.yml` | Redis primary + replicas, YCSB client |
| `docker-compose-mongodb-3.yml`, `docker-compose-mongodb-5.yml` | MongoDB replica set, init container, YCSB client |
| `docker-compose-cassandra-3.yml`, `docker-compose-cassandra-5.yml` | Cassandra ring (sequential bootstrap), schema init, YCSB client |
| `redis/redis.conf` | Configuration shared by every Redis node (AOF everysec, noeviction) |
| `mongodb/mongod.conf` | Configuration shared by every member (`replSetName: rs0`, 0.5 GB cache) |
| `mongodb/init-replica-set.js` | `rs.initiate()` with every member, then waits for convergence |
| `cassandra/ycsb-schema.cql` | Keyspace `ycsb` (RF replaced by 3 or 5) and table `usertable` |
| `ycsb/Dockerfile`, `ycsb/ycsb-wrapper.sh` | YCSB client image (built from source, JDK 11) |
| `ycsb/common.properties` | Shared parameters (100,000 records, 100,000 operations) |
| `scripts/generate-compose.py` | Regenerates the six compose files (node resources, images) |
| `scripts/check-cluster.sh` | Guide step 2: cluster health + write on one node / read on the others |
| `scripts/run-all.sh` | Campaign for one database and one cluster size |
| `scripts/run-everything.sh` | Every database on 3 then 5 nodes, stopping all other stacks in between |
| `scripts/parse-results.py` | Raw values, means and the 3-node vs 5-node comparison as CSV |

## Fixed experimental parameters

| Parameter | Value |
|---|---|
| Records | 100,000 × 10 fields × 100 B (~1 KB/record) |
| Operations per run | 100,000 (workload E: 20,000) |
| Workloads | A, B, C, D, E (env `WORKLOADS`) |
| Repetitions | 10 per workload: delete → load → run → delete |
| Client threads | 16 |
| Redis node / MongoDB node | 1 vCPU, 1.5 GB RAM each |
| Cassandra node | 1.5 vCPU, 2.5 GB RAM each (JVM heap 1 GB) |
| YCSB client | 2 vCPU, 2 GB RAM |
| Write acknowledgement | Redis: primary only (async replication); MongoDB: `w=majority`; Cassandra: `QUORUM` reads and writes |

Resources are set **per node**, so the 5-node cluster consumes more resources in
total than the 3-node cluster. All containers share one host.

## Prerequisites

* Docker Engine 24+ with Compose v2, and a bash shell (Linux, WSL2, Git Bash or macOS).
* At least 8 cores and **20 GB of RAM allocated to Docker**. Five Cassandra nodes
  alone need about 12.5 GB. With Docker Desktop, raise the memory in
  *Settings → Resources*. If the host is smaller, lower the values at the top of
  `scripts/generate-compose.py`, regenerate the files and report the new values.
* Expected duration: about 1 to 2 hours per database and cluster size, so 6 to
  12 hours for the full campaign.

## Procedure

Full campaign (Redis, MongoDB and Cassandra, each on 3 then 5 nodes):

```bash
cd config
./scripts/run-everything.sh 10 16
```

One database and one size, for example to debug a cluster:

```bash
./scripts/run-all.sh mongodb 3 10 16
./scripts/check-cluster.sh mongodb 3      # connectivity check alone, on a running cluster
docker compose -f docker-compose-mongodb-3.yml --profile client down -v
```

Options:

```bash
WORKLOADS="a b c" ./scripts/run-everything.sh                   # fewer workloads
DATABASES="redis mongodb" SIZES="3 5" ./scripts/run-everything.sh
MONGO_W=1 CASS_CL=ONE ./scripts/run-everything.sh               # weaker acknowledgement
```

## Outputs

* `results/<db>-<n>/connectivity.txt`: output of the guide's step 2 check
* `results/<db>-<n>/<phase>_workload<X>_r<NN>.txt`: final YCSB results (stdout)
* `results/<db>-<n>/<phase>_workload<X>_r<NN>.log`: 10-second status lines (stderr)
* `results/<db>-<n>/commands.txt` and `environment.txt`: exact commands and environment
* `results/raw_results.csv`: raw values before aggregation
* `results/summary.csv`: mean, standard deviation, min and max over the 10 repetitions
* `results/replication_impact.csv`: 3 nodes vs 5 nodes, with the change in %
