#!/bin/bash

set -e
set -o pipefail

cd "$(dirname"$0")"

trap 'echo "PIPELINE FAILED: exit code $?"' ERR

mkdir -p bin logs data/raw data/clean data/quarantine

echo "PHASE 1: System forensics"

gcc -Wall -Wextra -O2 src/sensor_daemon.c -o bin/sensor_daemon

truncate -s 0 data/raw/daemon_burst.csv

(
    ulimit -v 16384
    exec bin/sensor_daemon data/raw/daemon_burst.csv
) > logs/daemon.out 2> logs/daemon.err &

PID=$!

echo "Process PID: $PID" > logs/pipeline_forensics.txt

while [ -d /proc/$PID ]; do
    grep -E 'Name|VmSize|VmRSS|Threads' /proc/$PID/status || true
    ls -l /proc/$PID/fd || true
    sleep 0.2
done >> logs/pipeline_forensics.txt 2>&1

CODE=0
wait "PID"||CODE=?

echo "Daemon exit code: $CODE"

echo "Exit code: $CODE" >> logs/pipeline_forensics.txt

if [ "CODE"-ne0]&&["CODE" -ne 137 ]; then
    exit "$CODE"
fi

echo "PHASE 2: HTTP ingestion"

python3 src/api_harvester.py

echo "PHASE 3: Quality gate"

python3 src/quality_gate.py

echo "PHASE 4: SQLite storage"

sqlite3 -bail data/telemetry.db < sql/schema.sql

python3 src/db_loader.py

sqlite3 -bail -header -column data/telemetry.db < sql/analytics.sql > logs/analytics_report.txt

echo "FINAL AUDIT"

echo "Clean records:"
wc -l data/clean/clean_records.jsonl

echo "Quarantined records:"
wc -l data/quarantine/rejected.jsonl

echo "Database records:"
sqlite3 data/telemetry.db "SELECT COUNT(*) FROM telemetry_readings;"

echo "Database integrity:"
sqlite3 data/telemetry.db "PRAGMA integrity_check;"

echo "PIPELINE COMPLETED SUCCESSFULLY"
