"""In-pod client for the fixed local ForgePlatform service."""
import concurrent.futures
import http.client
import json
import math
import time


def sample():
    start = time.monotonic()
    conn = http.client.HTTPConnection("platform-api.forge.svc.cluster.local", 80, timeout=2)
    try:
        conn.request("GET", "/api/v1/platform")
        response = conn.getresponse()
        valid = response.status == 200 and json.loads(response.read())["version"] == "0.2.0"
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        valid = False
    finally:
        conn.close()
    return valid, (time.monotonic() - start) * 1000


def measure(seconds, rate):
    start = time.monotonic()
    results = []
    # Spread requests across 100 ms windows. Never retry or catch up on missed windows.
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        while time.monotonic() - start < seconds:
            tick = time.monotonic()
            results.extend(pool.map(lambda _: sample(), range(rate // 10)))
            time.sleep(max(0, 0.1 - (time.monotonic() - tick)))
    times = sorted(ms for _, ms in results)
    elapsed = time.monotonic() - start
    return dict(seconds=round(elapsed, 2), requested_rps=rate, requests=len(results),
                actual_rps=round(len(results) / elapsed, 2),
                failed=sum(not ok for ok, _ in results),
                p95_ms=round(times[math.ceil(0.95 * len(times)) - 1], 2))


