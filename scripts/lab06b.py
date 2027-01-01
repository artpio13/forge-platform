"""LAB06B. Check one API access log through the two local port forwards."""
import json
import secrets
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen


def check():
    marker = "lab06b-" + secrets.token_hex(8)
    with urlopen("http://127.0.0.1:18080/api/v1/platform?probe=" + marker, timeout=6) as r:
        if r.status != 200 or json.load(r).get("name") != "ForgePlatform":
            raise ValueError("Check the API tunnel on 18080")
    selector = '{namespace="forge",app="platform-api",container="api"}'
    expr = selector + ' |= "' + marker + '"'
    print("API 200. Try in Grafana Explore:", expr, flush=True)
    for _ in range(24):
        now = time.time_ns()
        params = urlencode(dict(query=expr, start=now-300_000_000_000, end=now, limit=20))
        with urlopen("http://127.0.0.1:3100/loki/api/v1/query_range?" + params, timeout=8) as r:
            results = json.load(r)["data"]["result"]
        for stream in results:
            if any(marker in line for _, line in stream["values"]):
                print("PASS: Loki found the API access log in pod", stream["stream"]["pod"])
                return
        time.sleep(3)
    raise RuntimeError("No matching log. Check Alloy logs, RBAC and API access logging.")


if __name__ == "__main__":
    try:
        check()
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        sys.exit(f"FAIL: {error}")
