-- Query 1: Anomaly rate by device

SELECT
    d.device_id,
    COUNT(t.reading_id) AS total_readings,
    SUM(CASE WHEN t.status IN ('WARN', 'ERR')
        THEN 1 ELSE 0 END) AS anomalies,
    ROUND(
        100.0 * SUM(CASE WHEN t.status IN ('WARN', 'ERR')
        THEN 1 ELSE 0 END)
        / NULLIF(COUNT(t.reading_id), 0), 2
    ) AS failure_rate
FROM devices d
LEFT JOIN telemetry_readings t
ON d.device_id = t.device_id
GROUP BY d.device_id
ORDER BY failure_rate DESC;


-- Query 2: Thermal spike detection

WITH changes AS (
    SELECT
        device_id,
        timestamp_utc,
        temp_c,
        LAG(temp_c) OVER (
            PARTITION BY device_id
            ORDER BY timestamp_utc, reading_id
        ) AS previous_temp
    FROM telemetry_readings
)
SELECT
    device_id,
    timestamp_utc,
    previous_temp,
    temp_c,
    ROUND(temp_c - previous_temp, 2) AS spike
FROM changes
WHERE temp_c - previous_temp > 4.0
ORDER BY spike DESC;


-- Query 3: 15-minute aggregation

SELECT
    d.device_type,
    strftime(
        '%Y-%m-%d %H:', t.timestamp_utc
    ) || printf(
        '%02d:00',
        (CAST(strftime('%M', t.timestamp_utc)
        AS INTEGER) / 15) * 15
    ) AS time_bucket,
    MIN(t.temp_c) AS min_temp,
    ROUND(AVG(t.temp_c), 2) AS avg_temp,
    MAX(t.temp_c) AS max_temp
FROM telemetry_readings t
JOIN devices d ON t.device_id = d.device_id
GROUP BY d.device_type, time_bucket
ORDER BY time_bucket, d.device_type;


-- Query 4: Ingestion audit trail

SELECT
    r.run_id,
    r.source_file,
    r.rows_inserted,
    COUNT(t.reading_id) AS actual_rows,
    r.rows_inserted - COUNT(t.reading_id)
        AS discrepancy
FROM ingestion_runs r
LEFT JOIN telemetry_readings t
ON r.run_id = t.run_id
GROUP BY r.run_id
ORDER BY r.run_id;
