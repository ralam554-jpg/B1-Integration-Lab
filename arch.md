# Telemetry System Architecture

UNTRUSTED DATA SOURCES
+-------------------+   +-------------------+
| Local C Daemon    |   | Remote HTTP API   |
| CSV Output        |   | JSON Events       |
+---------+---------+   +---------+---------+
          |                       |
          v                       v
   daemon_burst.csv        API Harvester
          |                       |
          |                harvested_api.json
          |                       |
          +-----------+-----------+
                      |
           ===== TRUST BOUNDARY =====
                      |
                      v
              +---------------+
              | Quality Gate  |
              | Validation    |
              | Deduplication |
              +-------+-------+
                      |
             +--------+--------+
             |                 |
             v                 v
       Clean Records       Quarantine
             |
             v
         DB Loader
             |
             v
       SQLite Database
             |
             v
        SQL Analytics

FAILURE DOMAINS AND BACKPRESSURE

1. Memory exhaustion:
   Contain C daemon using ulimit.

2. API rate limiting:
   Pause requests using Retry-After.

3. API unavailable:
   Exponential backoff and retry.

4. Malformed payload:
   Reject and send to quarantine.

5. Disk full:
   Stop ingestion and report failure.

6. SQLite lock:
   Roll back transaction and retry later.

7. Rejection rate above 25%:
   Open circuit breaker and stop DB loading.

