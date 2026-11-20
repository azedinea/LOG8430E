// Initialises replica set rs0 from the RS_MEMBERS environment variable
// (e.g. "mongo1,mongo2,mongo3") and waits until every member is PRIMARY or SECONDARY.
// Run by the mongo-init service:  mongosh --host mongo1 --quiet /init-replica-set.js

const hosts = process.env.RS_MEMBERS.split(",");

let initiated = true;
try {
  rs.status();
} catch (e) {
  initiated = false;
}

if (!initiated) {
  const config = {
    _id: "rs0",
    members: hosts.map((h, i) => ({
      _id: i,
      host: `${h}:27017`,
      priority: i === 0 ? 2 : 1, // mongo1 is the preferred primary
    })),
  };
  printjson(rs.initiate(config));
}

for (let attempt = 0; attempt < 120; attempt++) {
  try {
    const members = rs.status().members;
    const primaries = members.filter((m) => m.stateStr === "PRIMARY").length;
    const secondaries = members.filter((m) => m.stateStr === "SECONDARY").length;
    if (primaries === 1 && secondaries === hosts.length - 1) {
      print(`replica set rs0 ready: 1 PRIMARY, ${secondaries} SECONDARY`);
      members.forEach((m) => print(`  ${m.name}  ${m.stateStr}`));
      quit(0);
    }
  } catch (e) {
    // not ready yet
  }
  sleep(1000);
}
print("ERROR: replica set did not converge within 120 s");
quit(1);
