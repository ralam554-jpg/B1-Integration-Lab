import urllib.request
import json
import time
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--token", default="b1-token")
parser.add_argument("--url", default="http://127.0.0.1:8088/v1/events")
args = parser.parse_args()

def log(message):
    print(message)
    with open("logs/harvester.log", "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + message + "\n")

def main():
    page = 1
    all_events = []

    while True:
        retries = 0
        rate_retries = 0
        strict = False

        while True:
            url = f"{args.url}?page={page}&limit=25"

            if strict:
                url += "&strict=1"

            request = urllib.request.Request(
                url,
                headers={"Authorization": "Bearer " + args.token}
            )

            try:
                with urllib.request.urlopen(request, timeout=10) as response:
                    body = response.read()
                    status = response.status
                    headers = dict(response.headers)

                try:
                    data = json.loads(body)
                except json.JSONDecodeError as e:
                    offset = len(e.doc[:e.pos].encode("utf-8"))
                    log(f"Corrupt JSON: page={page}, HTTP={status}")
                    log(f"Headers: {headers}")
                    log(f"Raw byte offset: {offset}")

                    if strict:
                        return 4

                    strict = True
                    log("Retrying with strict=1")
                    continue

                events = data["events"]
                log(f"Page {page}: HTTP 200, {len(events)} events")
                break

            except urllib.request.HTTPError as e:
                log(f"Page {page}: HTTP {e.code}")

                if e.code == 401:
                    return 3

                elif e.code == 429:
                    if rate_retries >= 10:
                        return 4
                    rate_retries += 1
                    delay = int(e.headers["Retry-After"])
                    log(f"Rate limited: waiting {delay}s")
                    time.sleep(delay)

                elif e.code == 503:
                    if retries >= 4:
                        return 4

                    jitter = (time.time_ns() % 1000) / 1000
                    delay = 2 ** retries + jitter
                    retries += 1
                    log(f"Retry {retries}/4 in {delay:.2f}s")
                    time.sleep(delay)

                else:
                    return 4

            except (urllib.request.URLError, TimeoutError) as e:
                log(f"Connection error: {e}")
                if retries >= 4:
                    return 4
                time.sleep(2 ** retries)
                retries += 1

        if not events:
            break

        all_events.extend(events)
        page += 1

    with open("data/raw/harvested_api.json", "w") as f:
        json.dump(all_events, f, indent=2)

    log(f"SUCCESS: Harvested {len(all_events)} events")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
