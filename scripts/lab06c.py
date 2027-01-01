"""LAB06C on kind-forge-platform. No Python dependencies beyond the standard library."""
import argparse
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import threading
from collections import deque
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps" / "platform-api"
OBS = ROOT / "infra" / "observability"
CTX = "kind-forge-platform"
K = ["kubectl", "--context", CTX]
H = ["helm", "--kube-context", CTX, "-n", "forge"]
ALERT = "ForgeLab06cNotFoundBurst"
EXPECTED = {"ForgeNoHealthyScrapes", "ForgeInsufficientReplicas", ALERT, "ForgePlatformSlowP95"}
MATCH = 'namespace="forge",job="forge-api"'
PLATFORM = MATCH + ',route="/api/v1/platform"'
BUCKET = "forge_http_request_duration_seconds_bucket{" + PLATFORM + "}"
ROUTE = "/api/v1/platform"
MANIFESTS = [OBS / f"lab06c-{part}.yaml" for part in ("rules", "dashboard")]


def read(*cmd):
    return json.loads(subprocess.check_output(cmd, timeout=30))


def run(*cmd):
    subprocess.run(cmd, check=True)


def preflight():
    hpa = read(*K, "-n", "forge", "get", "hpa/platform-api", "-o", "json")
    spec = hpa["spec"]
    if (spec.get("minReplicas"), spec["maxReplicas"]) != (2, 8):
        raise RuntimeError("Unexpected HPA. Review LAB05 before proceeding.")
    dep = read(*K, "-n", "forge", "get", "deployment/platform-api", "-o", "json")
    if dep["status"].get("availableReplicas", 0) < 2:
        raise RuntimeError("Wait for two available API replicas.")
    image = dep["spec"]["template"]["spec"]["containers"][0]["image"]
    print("Current API image:", image, flush=True)
    return image


def deploy():
    current = preflight()
    if not current.startswith("forge-platform-api:"):
        raise RuntimeError("Unexpected image repository. Check helm get values.")
    releases = read(*H, "list", "--filter", "^platform-api$", "-o", "json")
    if len(releases) != 1 or releases[0]["status"] != "deployed":
        raise RuntimeError("Check the platform-api release.")
    print("Previous Helm revision:", releases[0]["revision"], flush=True)
    subprocess.run([sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q", "tests"],
                   cwd=APP, check=True)
    for manifest in MANIFESTS:
        run(*K, "-n", "monitoring", "apply", "--dry-run=server", "-f", str(manifest))
    with tempfile.TemporaryDirectory() as tmp:
        # Keep the Docker context independent of pytest cache permissions.
        base = Path(tmp)
        for name in ("Dockerfile", "requirements.txt"):
            shutil.copyfile(APP / name, base / name)
        shutil.copytree(APP / "app", base / "app", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        digest = hashlib.sha256()
        for file in sorted(p for p in base.rglob("*") if p.is_file()):
            digest.update(file.relative_to(base).as_posix().encode())
            digest.update(file.read_bytes())
        tag = "lab06c-" + digest.hexdigest()[:12]
        image = "forge-platform-api:" + tag
        upgrade = [*H, "upgrade", "platform-api", str(ROOT / "charts" / "platform-api"),
                   "--reuse-values", "--set", "autoscaling.enabled=true",
                   "--set-string", "image.tag=" + tag]
        run(*upgrade, "--dry-run=server", "--hide-secret")
        run("docker", "build", "-t", image, str(base))
        run("kind", "load", "docker-image", image, "--name", "forge-platform")
    run(*upgrade, "--wait", "--timeout", "5m")
    run(*K, "-n", "forge", "rollout", "status", "deployment/platform-api", "--timeout=120s")
    if preflight() != image:
        raise RuntimeError("Unexpected deployed image.")
    for manifest in MANIFESTS:
        run(*K, "-n", "monitoring", "apply", "-f", str(manifest))
    print("Deployment complete. Run check to verify data and rule evaluation.")


@contextmanager
def forward(namespace, service, port):
    cmd = [*K, "-n", namespace, "port-forward", "--address", "127.0.0.1",
           "service/" + service, ":" + str(port)]
    # Drain kubectl continuously so no file handles or full pipes block shutdown.
    ready = threading.Event()
    lines = deque(maxlen=8)
    address = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace") as proc:
        def drain():
            try:
                for line in proc.stdout:
                    lines.append(line.strip())
                    match = re.search(r"Forwarding from 127\.0\.0\.1:(\d+)", line)
                    if match and not address:
                        address.append("http://127.0.0.1:" + match[1])
                        ready.set()
            finally:
                ready.set()

        reader = threading.Thread(target=drain, daemon=True)
        try:
            reader.start()
            if not ready.wait(30) or not address or proc.poll() is not None:
                raise RuntimeError(f"Cannot forward {service}: " + " ".join(lines.copy()))
            yield address[0]
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            if reader.ident is not None:
                reader.join()


def get(url):
    with urlopen(url, timeout=6) as response:
        return json.load(response)


def query(prom, expr):
    data = get(prom + "/api/v1/query?" + urlencode({"query": expr}))["data"]["result"]
    return [float(s["value"][1]) for s in data]


def rules(prom):
    groups = get(prom + "/api/v1/rules?type=alert")["data"]["groups"]
    return {r["name"]: r for g in groups if g["name"] in ("forge.api", "forge.lab06c")
            for r in g["rules"] if r["name"] in EXPECTED}


def baseline(api, prom):
    if get(api + ROUTE).get("name") != "ForgePlatform":
        raise RuntimeError("Unexpected API.")
    for _ in range(30):
        current = rules(prom)
        if current.keys() == EXPECTED and all(r.get("health") == "ok" for r in current.values()):
            print("Rule states:", {k: v["state"] for k, v in current.items()}, flush=True)
            if any(r["state"] != "inactive" for r in current.values()):
                raise RuntimeError("Wait for inactive Forge rules before starting.")
            healthy = query(prom, "sum(up{" + MATCH + "})")
            if healthy and healthy[0] >= 2:
                return
        time.sleep(4)
    raise RuntimeError("Check Forge rules, Prometheus targets and release labels.")


def latency(api, prom):
    print("Sampling the platform endpoint for 45 seconds via one forwarded pod.", flush=True)
    for _ in range(135):
        if get(api + ROUTE).get("name") != "ForgePlatform":
            raise RuntimeError("Unexpected API response.")
        time.sleep(1 / 3)
    for _ in range(10):
        ms = []
        for q in (.50, .95, .99):
            expr = f"histogram_quantile({q}, sum by (le) (rate({BUCKET}[2m])))"
            values = query(prom, expr)
            if values and math.isfinite(values[0]):
                ms.append(round(values[0] * 1000, 3))
        if len(ms) == 3:
            print("PASS: server latency estimates in ms", dict(zip(("p50", "p95", "p99"), ms)))
            return
        time.sleep(4)
    raise RuntimeError("No complete histogram. Check API image, /metrics and Prometheus targets.")


def received(am):
    items = get(am + "/api/v2/alerts?" + urlencode({"filter": f'alertname="{ALERT}"'}))
    return any(a["labels"].get("alertname") == ALERT and a["labels"].get("lab") == "lab06c"
               for a in items)


def missing(api, marker):
    try:
        with urlopen(api + "/api/v1/lab06c-missing?probe=" + marker, timeout=5):
            raise RuntimeError("Expected HTTP 404. Is the path now registered?")
    except HTTPError as exc:
        with exc:
            if exc.code != 404:
                raise


def drill(api, prom, am):
    if received(am):
        raise RuntimeError("Alert already in Alertmanager. Wait for recovery.")
    marker = "lab06c-" + secrets.token_hex(6)
    report = ROOT.parent / (marker + ".json")
    print("Report:", report, flush=True)
    data = {"probe": marker, "requests_404": 0, "events": [], "passed": False}
    started = time.monotonic()
    previous = None
    pending = firing = delivered = False
    try:
        while time.monotonic() - started < 330:
            rule = rules(prom)[ALERT]
            if rule.get("health") != "ok":
                raise RuntimeError("Rule evaluation failed.")
            state = rule["state"]
            seen = received(am)
            if previous != (state, seen):
                event = dict(utc=datetime.now(timezone.utc).isoformat(),
                             prometheus=state, alertmanager_present=seen)
                print(event, flush=True)
                data["events"].append(event)
                previous = (state, seen)
            pending |= state == "pending"
            firing |= state == "firing"
            delivered |= seen
            if firing and state == "inactive" and not seen:
                if not (pending and delivered):
                    raise RuntimeError("Incomplete observation of pending or Alertmanager receipt.")
                if get(api + ROUTE).get("name") != "ForgePlatform":
                    raise RuntimeError("Final API check failed.")
                data["passed"] = True
                print("PASS: pending, firing, Alertmanager receipt, recovery and API 200.")
                return
            if not firing:
                if time.monotonic() - started >= 120 or data["requests_404"] >= 40:
                    raise RuntimeError("No firing state. Inspect the 404 counter and rule.")
                missing(api, marker)
                data["requests_404"] += 1
            time.sleep(3)
        raise RuntimeError("Recovery deadline reached. Check for other 404 traffic.")
    finally:
        report.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["deploy", "check", "drill"])
    action = parser.parse_args().action
    if action == "deploy":
        deploy()
        return
    preflight()
    rule = subprocess.check_output(
        [*K, "-n", "monitoring", "get", "prometheusrule/forge-lab06c",
         "--ignore-not-found", "-o", "name"], timeout=30)
    if not rule.strip():
        raise RuntimeError("Missing forge-lab06c PrometheusRule. Run deploy before check or drill.")
    print("Waiting for Prometheus rules and targets (up to 30 attempts).", flush=True)
    with ExitStack() as stack:
        api = stack.enter_context(forward("forge", "platform-api", 80))
        prom = stack.enter_context(forward("monitoring", "obs-kube-prometheus-stack-prometheus", 9090))
        baseline(api, prom)
        if action == "check":
            latency(api, prom)
        else:
            am = stack.enter_context(forward("monitoring", "obs-kube-prometheus-stack-alertmanager", 9093))
            drill(api, prom, am)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"FAIL: {error}")
