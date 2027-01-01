"""Install or check LAB06 on kind-forge-platform only. Python standard library."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode
from urllib.request import urlopen

CTX = "kind-forge-platform"
ROOT = Path(__file__).resolve().parents[1] / "infra" / "observability"
VERSION = "97.3.1"
CHART = "kube-prometheus-stack-" + VERSION
DIGEST = "4a263e4d73f1111a6a52ef2c96961f579726e518fec48e93c9472c760a1dce30"
KUBE = ["kubectl", "--context", CTX]
HELM = ["helm", "--kube-context", CTX, "-n", "monitoring"]
APP = 'namespace="forge",job="forge-api"'
HPA = 'namespace="forge",horizontalpodautoscaler="platform-api"'


def read(*cmd):
    return json.loads(subprocess.check_output(cmd, timeout=30))


def install():
    dep = read(*KUBE, "-n", "forge", "get", "deployment/platform-api", "-o", "json")
    pod = dep["spec"]["template"]
    if (pod["metadata"]["labels"].get("app.kubernetes.io/instance") != "platform-api"
            or not any(p.get("name") == "http" for c in pod["spec"]["containers"]
                       for p in c.get("ports", []))):
        raise RuntimeError("Deployment does not match LAB06 PodMonitor.")
    if dep["status"].get("availableReplicas", 0) < 2:
        raise RuntimeError("Wait for two available API pods.")
    hpa = read(*KUBE, "-n", "forge", "get", "hpa/platform-api", "-o", "json")
    if not any(c["type"] == "ScalingActive" and c["status"] == "True"
               for c in hpa["status"].get("conditions", [])):
        raise RuntimeError("LAB05 HPA is not active. Check kubectl top pods.")
    releases = read(*HELM, "list", "--all-namespaces", "-o", "json")
    existing = [r for r in releases if r["namespace"] == "monitoring" and r["name"] == "obs"]
    if any(r["chart"].startswith("kube-prometheus-stack-") and r not in existing
           for r in releases):
        raise RuntimeError("Another kube-prometheus-stack exists. Check helm list -A.")
    if existing:
        if existing[0]["chart"] != CHART or existing[0]["status"] != "deployed":
            raise RuntimeError("Check existing release with helm status obs -n monitoring.")
        print("Using existing obs release. Helm values unchanged.")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / (CHART + ".tgz")
            print("Downloading", CHART, flush=True)
            url = f"https://github.com/prometheus-community/helm-charts/releases/download/{CHART}/{CHART}.tgz"
            with urlopen(url, timeout=90) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != DIGEST:
                raise RuntimeError("Chart SHA-256 mismatch. Installation stopped.")
            archive.write_bytes(data)
            subprocess.run([*HELM, "install", "obs", str(archive), "--create-namespace",
                            "-f", str(ROOT / "values-kind.yaml"), "--wait", "--timeout", "12m"],
                           check=True)
    for name in ("forge.yaml", "dashboard.yaml"):
        subprocess.run([*KUBE, "-n", "monitoring", "apply", "-f", str(ROOT / name)], check=True)
    print("Resources applied. Forward Prometheus on 9090 and run lab06.py check.")


def api(path):
    with urlopen("http://127.0.0.1:9090/api/v1/" + path, timeout=6) as response:
        return json.load(response)["data"]


def query(expr):
    result = api("query?" + urlencode({"query": expr}))["result"]
    return [float(s["value"][1]) for s in result if math.isfinite(float(s["value"][1]))]


def inspect_stack(load):
    checks = {
        "Healthy scrapes": 'sum(up{' + APP + '})',
        "Discovered targets": 'count(up{' + APP + '})',
        "HTTP counters": 'count(forge_http_requests_total{' + APP + '})',
        "HPA current": 'max(kube_horizontalpodautoscaler_status_current_replicas{' + HPA + '})',
        "HPA desired": 'max(kube_horizontalpodautoscaler_status_desired_replicas{' + HPA + '})',
        "CPU series": 'count(container_cpu_usage_seconds_total{namespace="forge",container="api"})',
        "Memory series": 'count(container_memory_working_set_bytes{namespace="forge",container="api"})',
    }
    if load:
        checks["Recent platform requests"] = ('sum(increase(forge_http_requests_total{'
                                              + APP + ',route="/api/v1/platform"}[5m]))')
    values = {key: next(iter(query(q)), 0) for key, q in checks.items()}
    rules = {r["name"] for g in api("rules")["groups"] if g["name"] == "forge.api"
             for r in g["rules"] if r.get("health") == "ok"}
    print(values, "Healthy rules:", sorted(rules), flush=True)
    return (all(v > 0 for v in values.values()) and values["Healthy scrapes"] >= 2
            and values["Healthy scrapes"] == values["Discovered targets"] == values["HPA current"]
            and {"ForgeNoHealthyScrapes", "ForgeInsufficientReplicas"} <= rules)


def verify(load):
    for attempt in range(19):
        try:
            if inspect_stack(load):
                print("PASS: metrics and rule evaluations confirmed.")
                return
        except (OSError, ValueError, KeyError) as exc:
            print("Waiting for Prometheus on localhost:9090", exc, flush=True)
        if attempt < 18:
            time.sleep(10)
    raise RuntimeError("Check port-forward, Prometheus targets, rules and HPA.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "check", "after-load"])
    action = parser.parse_args().action
    try:
        if action == "install":
            install()
        else:
            verify(action == "after-load")
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError, KeyError) as error:
        sys.exit(f"FAIL: {error}")
