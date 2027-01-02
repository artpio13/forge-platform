"""Run inside an API pod to check Service DNS and routing in namespace forge."""
import json
import time
from urllib.error import URLError
from urllib.request import urlopen


def check(url="http://platform-api:80/api/v1/platform"):
    for attempt in range(10):
        try:
            with urlopen(url, timeout=3) as response:
                data = json.load(response)
            break
        except (URLError, TimeoutError):
            if attempt == 9:
                raise
            time.sleep(2)  # CoreDNS and the Service endpoints may still be converging.
    if (response.status != 200 or data.get("name") != "ForgePlatform"
            or data.get("environment") != "kubernetes" or data.get("version") != "0.2.0"):
        raise RuntimeError("Unexpected platform response through the Service")
    print(f"PASS {url} | HTTP 200 | ForgePlatform 0.2.0 | kubernetes")


if __name__ == "__main__":
    check()
