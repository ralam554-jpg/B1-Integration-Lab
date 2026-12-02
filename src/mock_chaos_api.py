#!/usr/bin/env python3
"""
Local Chaos HTTP API Server for Bachelor AI (B1) Integration Lab (Sessions 1-7).
Serves paginated slices of data/raw/api_events.json with realistic failure modes:
- 401 Unauthorized when Authorization: Bearer b1-token is missing/invalid
- 429 Too Many Requests with Retry-After: 2 on every 3rd authenticated request
- 503 Service Unavailable with ~20% probability
- Truncated/corrupt JSON payload on page 4 unless query parameter strict=1 is passed
"""

import argparse
import json
import os
import random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

EXPECTED_TOKEN = "Bearer b1-token"


class ChaosAPIHandler(BaseHTTPRequestHandler):
    request_counter = 0

    def _send_json(self, status_code: int, payload: dict | str, extra_headers: dict | None = None):
        body = payload.encode("utf-8") if isinstance(payload, str) else json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path != "/v1/events":
            self._send_json(404, {"error": "NOT_FOUND", "message": f"Unknown endpoint {parsed.path}"})
            return

        # 1. Enforce Bearer token authentication
        auth_header = self.headers.get("Authorization", "")
        if auth_header != EXPECTED_TOKEN:
            self._send_json(
                401,
                {"error": "UNAUTHORIZED", "message": "Missing or invalid Bearer token"},
                {"WWW-Authenticate": 'Bearer realm="b1-telemetry"'},
            )
            return

        ChaosAPIHandler.request_counter += 1
        req_num = ChaosAPIHandler.request_counter

        # 2. Rate limiting every 3rd request
        if req_num % 3 == 0:
            self._send_json(
                429,
                {"error": "TOO_MANY_REQUESTS", "message": "Rate limit exceeded. Respect Retry-After."},
                {"Retry-After": "2"},
            )
            return

        # 3. Transient 503 failure (~20% probability)
        if random.random() < 0.20:
            self._send_json(
                503,
                {"error": "SERVICE_UNAVAILABLE", "message": "Upstream telemetry buffer temporarily saturated"},
            )
            return

        # Parse pagination & strict parameters
        qs = parse_qs(parsed.query)
        try:
            page = max(1, int(qs.get("page", ["1"])[0]))
            limit = max(1, min(100, int(qs.get("limit", ["25"])[0])))
        except ValueError:
            self._send_json(400, {"error": "BAD_REQUEST", "message": "Invalid page or limit parameter"})
            return

        strict = qs.get("strict", ["0"])[0] == "1"

        # 4. Corrupt payload simulation on page 4 when strict=1 is omitted
        if page == 4 and not strict:
            self._send_json(200, '{"page": 4, "events": [{"event_id": "EVT-1076", "corrupt": [')
            return

        events = self.server.events_data
        start = (page - 1) * limit
        end = start + limit
        page_slice = events[start:end]

        response_payload = {
            "page": page,
            "limit": limit,
            "total_records": len(events),
            "events": page_slice,
        }
        self._send_json(200, response_payload)

    def log_message(self, format, *args):
        print(f"[CHAOS-API] {self.address_string()} - {format % args}")


def main():
    parser = argparse.ArgumentParser(description="Run local Chaos HTTP API server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8088, help="Bind port (default: 8088)")
    parser.add_argument("--data", default="data/raw/api_events.json", help="Path to api_events.json")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducible chaos")
    args = parser.parse_args()

    random.seed(args.seed)

    if not os.path.exists(args.data):
        raise FileNotFoundError(f"Dataset not found: {args.data}")

    with open(args.data, "r", encoding="utf-8") as f:
        events_data = json.load(f)

    server = ThreadingHTTPServer((args.host, args.port), ChaosAPIHandler)
    server.events_data = events_data
    print(f"[CHAOS-API] Serving {len(events_data)} events on http://{args.host}:{args.port}/v1/events")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[CHAOS-API] Shutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
