"""Check both replicas of ForgePlatform 0.2.0 in the local kind lab."""
import json
import subprocess
import sys

KUBE = ["kubectl", "--context", "kind-forge-platform", "-n", "forge"]
LABEL = "app.kubernetes.io/instance=platform-api"
PROBE = """
import json
import urllib.request

def get(path):
    with urllib.request.urlopen("http://127.0.0.1:8000" + path, timeout=3) as r:
        return r.read().decode()

result = {p: json.loads(get(p)) for p in (
    "/health", "/ready", "/api/v1/platform", "/api/v1/runtime", "/api/v1/templates")}
result["counter"] = any(line.startswith("forge_http_requests_total{")
                        for line in get("/metrics").splitlines())
print(json.dumps(result))
"""


def kubectl(*args, stdin=None):
    cmd = subprocess.run(KUBE + list(args), input=stdin, text=True, timeout=35,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if cmd.returncode:
        raise RuntimeError(cmd.stderr.strip() or "kubectl failed")
    return json.loads(cmd.stdout)


def main():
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
