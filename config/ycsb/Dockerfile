# YCSB client image used for every experiment.
# YCSB is built from source at a pinned commit so that the MongoDB binding
# ships a Java driver (5.x) compatible with MongoDB 7.0. The 0.17.0 binary
# release (2019) bundles an older driver.
#
# Build (from the config/ folder):  docker compose -f docker-compose-redis.yml build ycsb

FROM maven:3.9-eclipse-temurin-11 AS build
ARG YCSB_COMMIT=ae02b31fa7784b3892f121c06638aa0cd972fa06
RUN apt-get update && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN git clone https://github.com/brianfrankcooper/YCSB.git . \
 && git checkout ${YCSB_COMMIT}

RUN rm -f mongodb/src/main/java/site/ycsb/db/AsyncMongoDbClient.java \
          mongodb/src/test/java/site/ycsb/db/AsyncMongoDbClientTest.java \
&& perl -0pi -e 's#\s*<dependency>\s*<groupId>com\.allanbank</groupId>.*?</dependency>##s; s#\s*<repositories>.*?</repositories>##s' mongodb/pom.xml\
&& ! grep -q allanbank mongodb/pom.xml

RUN mvn -q -B -Dmaven.test.skip=true -Dcheckstyle.skip=true \
      -pl site.ycsb:redis-binding,site.ycsb:mongodb-binding,site.ycsb:cassandra-binding \
      -am clean package
# One self-contained directory per binding (bin/ycsb + lib/)
RUN mkdir -p /opt/ycsb/redis /opt/ycsb/mongodb /opt/ycsb/cassandra \
 && tar -xzf redis/target/ycsb-redis-binding-*.tar.gz         -C /opt/ycsb/redis     --strip-components=1 \
 && tar -xzf mongodb/target/ycsb-mongodb-binding-*.tar.gz     -C /opt/ycsb/mongodb   --strip-components=1 \
 && tar -xzf cassandra/target/ycsb-cassandra-binding-*.tar.gz -C /opt/ycsb/cassandra --strip-components=1 \
 && cp -r workloads /opt/ycsb/workloads

FROM eclipse-temurin:11-jre
RUN apt-get update && apt-get install -y --no-install-recommends python3 \
 && ln -sf /usr/bin/python3 /usr/bin/python \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /opt/ycsb /opt/ycsb
COPY ycsb-wrapper.sh /usr/local/bin/ycsb
RUN chmod +x /usr/local/bin/ycsb
WORKDIR /opt/ycsb
ENTRYPOINT ["ycsb"]
