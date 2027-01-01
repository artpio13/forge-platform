"""Verify one successful GET and one intentional 404 in local Forge Loki."""
import json
import secrets
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

API = "http://127.0.0.1:18080"
LOKI = "http://127.0.0.1:3100/loki/api/v1/query_range"
SELECTOR = '{namespace="forge",app="platform-api",container="api"}'
CASES = {200: "/api/v1/platform", 404: "/api/v1/lab06b-missing"}


def send(path, expected):
    try:
        with urlopen(API + path, timeout=6) as response:
            status = response.status
            if expected == 200 and json.load(response).get("name") != "ForgePlatform":
                raise ValueError("Unexpected API response on port 18080")
    except HTTPError as error:
        status = error.code
        error.close()
    if status != expected:
        raise RuntimeError(f"GET {path} returned {status}, expected {expected}")
    print(f"GET {path} -> {status}", flush=True)


def find_pod(path, status):
    query = SELECTOR + f' |= "GET {path} HTTP/" |~ `HTTP/[0-9.]+" {status} `'
    now = time.time_ns()
    params = urlencode(dict(query=query, start=now-300_000_000_000, end=now, limit=20))
    try:
        with urlopen(LOKI + "?" + params, timeout=6) as response:
            results = json.load(response)["data"]["result"]
    except HTTPError as error:
        with error:
            raise RuntimeError(f"Loki HTTP {error.code}: {error.read(300)!r}") from error
    for stream in results:
        if stream["values"] and stream["stream"].get("pod"):
            return stream["stream"]["pod"]
    return None


def main():
    marker = "lab06b-" + secrets.token_hex(8)
    paths = {code: f"{route}?probe={marker}" for code, route in CASES.items()}
    for code, path in paths.items():
        send(path, code)
    print(f'Grafana Explore: {SELECTOR} |= "{marker}"', flush=True)
    pending = dict(paths)
    deadline = time.monotonic() + 75
    while pending and time.monotonic() < deadline:
        for code, path in list(pending.items()):
            pod = find_pod(path, code)
            if pod:
                print(f"Loki matched HTTP {code} in {pod}", flush=True)
                del pending[code]
        if pending:
            time.sleep(2)
    if pending:
        raise RuntimeError(f"Missing HTTP codes in Loki: {list(pending)}. Check API logs and Alloy.")
    print("PASS: Loki matched HTTP 200 and the expected HTTP 404.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        sys.exit(f"FAIL: {error}")
