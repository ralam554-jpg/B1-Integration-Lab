import sqlite3
import json
from datetime import datetime, timezone

conn = sqlite3.connect("data/telemetry.db", timeout=10)
conn.execute("PRAGMA foreign_keys = ON")
conn.execute("PRAGMA journal_mode = WAL")

source = "data/clean/clean_records.jsonl"

with open(source) as f:
    records = [json.loads(line) for line in f]

with open("data/quarantine/rejected.jsonl") as f:
    quarantined = sum(1 for line in f)

started = datetime.now(timezone.utc).isoformat()
inserted = 0

try:
    conn.execute("BEGIN IMMEDIATE")

    cursor = conn.execute("""
        INSERT INTO ingestion_runs
        (started_at_utc, source_file, rows_read,
         rows_inserted, rows_quarantined, exit_status)
        VALUES (?, ?, ?, 0, ?, 0)
    """, (started, source, len(records), quarantined))

    run_id = cursor.lastrowid

    for r in records:

        location = (
            "Paris" if r["source_type"] == "ESP32_API"
            else "Unknown"
        )

        conn.execute("""
            INSERT INTO devices
            (device_id, device_type, location, first_seen_utc)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET
            first_seen_utc = MIN(
                devices.first_seen_utc,
                excluded.first_seen_utc
            )
        """, (
            r["device_id"],
            r["source_type"],
            location,
            r["timestamp_utc"]
        ))

        cursor = conn.execute("""
            INSERT OR IGNORE INTO telemetry_readings
            (record_hash, device_id, timestamp_utc,
             temp_c, humidity_pct, status, run_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            r["record_hash"],
            r["device_id"],
            r["timestamp_utc"],
            r["temp_c"],
            r["humidity_pct"],
            r["status"],
            run_id
        ))

        inserted += cursor.rowcount

    conn.execute("""
        UPDATE ingestion_runs
        SET rows_inserted = ?
        WHERE run_id = ?
    """, (inserted, run_id))

    conn.commit()

    print("Rows read:", len(records))
    print("Rows inserted:", inserted)
    print("Rows quarantined:", quarantined)
    print("SUCCESS")

except Exception as e:
    conn.rollback()
    print("DATABASE ERROR:", e)
    raise SystemExit(1)

finally:
    conn.close()
