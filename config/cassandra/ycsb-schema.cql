-- Schema expected by the YCSB cassandra-cql binding.
-- __RF__ is replaced by the number of nodes (3 or 5) by the cassandra-init service,
-- so every node holds a full replica, as in the Redis and MongoDB deployments.

CREATE KEYSPACE IF NOT EXISTS ycsb
  WITH REPLICATION = {'class': 'NetworkTopologyStrategy', 'dc1': __RF__};

CREATE TABLE IF NOT EXISTS ycsb.usertable (
  y_id   varchar PRIMARY KEY,
  field0 varchar,
  field1 varchar,
  field2 varchar,
  field3 varchar,
  field4 varchar,
  field5 varchar,
  field6 varchar,
  field7 varchar,
  field8 varchar,
  field9 varchar
);
