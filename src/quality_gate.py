import csv
import json
import re
import math
import hashlib
from datetime import datetime, timezone
from pathlib import Path


def normalize(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return {k.strip(): normalize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [normalize(v) for v in value]
    return value


def reject(code, detail):
    return False, None, {
        "error_code": code,
        "error_detail": detail
    }


def number(value):
    if isinstance(value, bool):
        raise ValueError("Boolean is not a measurement")
    value = re.sub(r"(?<=\d),(?=\d)", ".", str(value))
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite number")
    return result if result != 0 else 0.0


def validate_record(raw):
    if not isinstance(raw, dict):
        return reject("INVALID_RECORD", "Expected an object")

    r = normalize(raw)

    if r.get("parse_error"):
        return reject("INVALID_CSV", r["parse_error"])

    source = r.get("source_type")

    if source == "ESP32_API":
        device = r.get("device_id")
        timestamp = r.get("timestamp")
        record_id = r.get("event_id")

        readings = r.get("readings")

        if not isinstance(readings, list):
            return reject("INVALID_READINGS", "Expected a list")

        metrics = {}

        for item in readings:
            if not isinstance(item, dict):
                return reject("INVALID_READINGS", "Invalid metric")

            metric = item.get("metric")

            if metric in ("temp", "humidity"):
                if metric in metrics:
                    return reject("DUPLICATE_METRIC", metric)
                metrics[metric] = item.get("val")

        temp = metrics.get("temp")
        humidity = metrics.get("humidity")

        if not isinstance(r.get("active"), bool):
            return reject("INVALID_ACTIVE", "Expected boolean")

        if "status" in r:
            status = r["status"]
        elif r.get("last_error") is not None:
            status = "ERR"
        elif not r["active"]:
            status = "WARN"
        else:
            status = "OK"

        pattern = r"esp32-paris-[0-9]{2}"

    else:
        device = r.get("sensor_id")
        timestamp = r.get("timestamp")
        temp = r.get("temp_c")
        humidity = r.get("humidity")
        status = r.get("status")
        record_id = r.get("record_id")
        pattern = r"S-[0-9]{2}"

    if not isinstance(device, str) or not re.fullmatch(pattern, device):
        return reject("INVALID_DEVICE_ID", str(device))

    try:
        if not isinstance(timestamp, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", timestamp
        ):
            raise ValueError()

        dt = datetime.strptime(
            timestamp, "%Y-%m-%dT%H:%M:%SZ"
        ).replace(tzinfo=timezone.utc)

        minimum = datetime(2026, 1, 1, tzinfo=timezone.utc)

        if not minimum <= dt <= datetime.now(timezone.utc):
            raise ValueError()

    except (ValueError, TypeError):
        return reject("INVALID_TIMESTAMP", str(timestamp))

    try:
        temp = number(temp)
    except (ValueError, TypeError):
        return reject("INVALID_TEMP", str(temp))

    if not -40 <= temp <= 85:
        return reject("TEMP_OUT_OF_RANGE", str(temp))

    try:
        humidity = number(humidity)
    except (ValueError, TypeError):
        return reject("INVALID_HUMIDITY", str(humidity))

    if not 0 <= humidity <= 100:
        return reject("HUMIDITY_OUT_OF_RANGE", str(humidity))

    if status not in ("OK", "WARN", "ERR"):
        return reject("INVALID_STATUS", str(status))

    fingerprint = json.dumps(
        [device, timestamp, temp, humidity]
    )

    record_hash = hashlib.sha256(
        fingerprint.encode("utf-8")
    ).hexdigest()

    clean = {
        "source_type": source,
        "record_id": record_id,
        "device_id": device,
        "timestamp_utc": timestamp,
        "temp_c": temp,
        "humidity_pct": humidity,
        "status": status,
        "record_hash": record_hash
    }

    return True, clean, None


def read_records(path):
    with open(path, encoding="utf-8", errors="strict", newline="") as f:

        if path.suffix == ".json":
            for i, raw in enumerate(json.load(f), 1):
                record = dict(raw) if isinstance(raw, dict) else {}
                record["source_type"] = "ESP32_API"
                yield i, record, raw

        else:
            first = f.readline()
            f.seek(0)

            delimiter = ";" if first.count(";") > first.count(",") else ","

            fields = [
                "sensor_id", "timestamp",
                "temp_c", "humidity", "status"
            ]

            reader = csv.reader(f, delimiter=delimiter)

            for i, row in enumerate(reader, 1):
                if i == 1 and row and row[0].strip() == "sensor_id":
                    continue

                record = dict(zip(fields, row))
                record["source_type"] = "SENSOR_CSV"
                record["record_id"] = f"{path.stem}-{i}"

                if len(row) != 5:
                    record["parse_error"] = "Expected 5 columns"

                yield i, record, row


def main():
    files = [
        Path("data/raw/raw_telemetry.csv"),
        Path("data/raw/daemon_burst.csv"),
        Path("data/raw/harvested_api.json")
    ]

    seen = set()
    clean_records = []
    circuit_open = False
    summary = []

    clean_path = Path("data/clean/clean_records.jsonl")
    clean_path.unlink(missing_ok=True)

    with open("data/quarantine/rejected.jsonl", "w") as quarantine:

        for path in files:
            total = 0
            rejected = 0
            duplicates = 0
            accepted = 0

            for line, raw, original in read_records(path):
                total += 1

                valid, clean, error = validate_record(raw)

                if valid:
                    key = clean["record_hash"]

                    if key in seen:
                        duplicates += 1
                        continue

                    seen.add(key)
                    clean["source_file"] = path.name
                    clean_records.append(clean)
                    accepted += 1

                else:
                    rejected += 1

                    entry = {
                        "quarantine_ts": datetime.now(
                            timezone.utc
                        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "source_file": path.name,
                        "line_number": line,
                        "raw_payload": original,
                        **error
                    }

                    quarantine.write(json.dumps(entry) + "\n")

            rate = rejected / total if total else 0

            message = (
                f"{path.name}: total={total}, "
                f"accepted={accepted}, rejected={rejected}, "
                f"duplicates={duplicates}, "
                f"rejection_rate={rate:.2%}"
            )

            print(message)
            summary.append(message)

            if rate > 0.25:
                circuit_open = True

    with open("logs/quality_report.txt", "w") as f:
        f.write("\n".join(summary) + "\n")

    if circuit_open:
        print("DATA_QUALITY_CIRCUIT_OPEN")
        return 5

    with open(clean_path, "w") as f:
        for record in clean_records:
            f.write(json.dumps(record) + "\n")

    print(f"SUCCESS: {len(clean_records)} clean records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
