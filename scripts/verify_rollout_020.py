"""Check both replicas of ForgePlatform 0.2.0 in a selected kind cluster."""
import argparse
from functools import partial
import json
import subprocess
import sys

DEFAULT_CONTEXT = "kind-forge-platform"
LABEL = "app.kubernetes.io/instance=platform-api"
PROBE = """
import json
import urllib.request

def get(path):
    with urllib.request.urlopen("http://127.0.0.1:8000" + path, timeout=3) as r:
        return r.read().decode()

result = {p: json.loads(get(p)) for p in (
    "/health", "/ready", "/api/v1/platform", "/api/v1/runtime", "/api/v1/templates")}
metrics = get("/metrics").splitlines()
result["counter"] = any(line.startswith("forge_http_requests_total{") for line in metrics)
result["histogram"] = any(
    line.startswith('forge_http_request_duration_seconds_count{route="/api/v1/platform"} ')
    and float(line.split()[1]) > 0 for line in metrics
)
print(json.dumps(result))
"""


def run_kubectl(context, *args, stdin=None):
    command = ["kubectl", "--context", context, "-n", "forge", *args]
    cmd = subprocess.run(command, input=stdin, text=True, timeout=35,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if cmd.returncode:
        raise RuntimeError(cmd.stderr.strip() or "kubectl failed")
    return json.loads(cmd.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", default=DEFAULT_CONTEXT)
    parser.add_argument("--expected-image", help="Require this exact api container image")
    parser.add_argument("--check-histogram", action="store_true", help="Require LAB06C metrics")
    args = parser.parse_args()
    kubectl = partial(run_kubectl, args.context)
    pods = kubectl("get", "pods", "-l", LABEL, "-o", "json")["items"]
    live = [p for p in pods if not p["metadata"].get("deletionTimestamp")]
    if len(live) != 2:
        raise RuntimeError(f"Expected two active pods for LAB 04, found {len(live)}")
    for pod in live:
        name = pod["metadata"]["name"]
        ready = any(c["type"] == "Ready" and c["status"] == "True"
                    for c in pod["status"].get("conditions", []))
        if not ready:
            raise RuntimeError(f"{name} is not Ready")
        if args.expected_image:
            images = [c["image"] for c in pod["spec"]["containers"] if c["name"] == "api"]
            if images != [args.expected_image]:
                raise RuntimeError(f"{name} expected {args.expected_image}, found {images}")
        data = kubectl("exec", "-i", name, "-c", "api", "--", "python", "-", stdin=PROBE)
        runtime = data["/api/v1/runtime"]
        info = data["/api/v1/platform"]
        checks = {
            "health": data["/health"]["status"] == "ok",
            "readiness": data["/ready"]["status"] == "ready",
            "version": runtime["version"] == info["version"] == "0.2.0",
            "environment": runtime["environment"] == info["environment"] == "kubernetes",
            "pod": runtime["pod_name"] == name,
            "namespace": runtime["namespace"] == "forge",
            "node": runtime["node_name"] == pod["spec"]["nodeName"],
            "catalog": any(t["id"] == "python-fastapi" for t in data["/api/v1/templates"]),
            "metrics": data["counter"],
        }
        if args.check_histogram:
            checks["histogram"] = data["histogram"]
        failed = [key for key, passed in checks.items() if not passed]
        if failed:
            raise RuntimeError(f"{name} failed: {', '.join(failed)}")
        print(f"PASS {name} | {runtime['node_name']} | v0.2.0 | 6 endpoints")
    print("PASS 2/2 replicas")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as err:
        sys.exit(f"FAIL: {err}")
