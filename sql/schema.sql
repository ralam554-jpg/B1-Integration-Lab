PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    device_type TEXT NOT NULL
        CHECK(device_type IN ('SENSOR_CSV', 'ESP32_API')),
    location TEXT NOT NULL,
    first_seen_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at_utc TEXT NOT NULL,
    source_file TEXT NOT NULL,
    rows_read INTEGER NOT NULL,
    rows_inserted INTEGER NOT NULL,
    rows_quarantined INTEGER NOT NULL,
    exit_status INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS telemetry_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_hash TEXT NOT NULL UNIQUE,
    device_id TEXT NOT NULL
        REFERENCES devices(device_id) ON DELETE RESTRICT,
    timestamp_utc TEXT NOT NULL,
    temp_c REAL NOT NULL
        CHECK(temp_c BETWEEN -40.0 AND 85.0),
    humidity_pct REAL NOT NULL
        CHECK(humidity_pct BETWEEN 0.0 AND 100.0),
    status TEXT NOT NULL
        CHECK(status IN ('OK', 'WARN', 'ERR')),
    run_id INTEGER NOT NULL
        REFERENCES ingestion_runs(run_id)
);

CREATE INDEX IF NOT EXISTS idx_readings_device_time
ON telemetry_readings(device_id, timestamp_utc);

