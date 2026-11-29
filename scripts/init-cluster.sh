#!/usr/bin/env bash
# Initialise the cluster once, then create the tables. Safe to re-run.
for i in $(seq 1 60); do
  out=$(./cockroach init --insecure --host=cockroach1:26257 2>&1)
  echo "$out" | grep -qiE "successfully initialized|already been initialized" && break
  echo "waiting for nodes ($i)"; sleep 2
done
for i in $(seq 1 30); do
  ./cockroach sql --insecure --host=cockroach1:26257 -f /schema.sql && echo "schema ready" && exit 0
  sleep 2
done
exit 1
