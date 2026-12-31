"""Run a bounded check against the local kind lab only. Standard library + kubectl."""
import argparse
import datetime
import json
from pathlib import Path
import subprocess
import sys
import time

KUBE = ["kubectl", "--context", "kind-forge-platform", "-n", "forge"]
IMAGE = "forge-platform-api:0.2.0"


def kube(*args, body=None):
    cmd = subprocess.run(KUBE + list(args), input=body, capture_output=True,
                         text=True, timeout=25)
    if cmd.returncode:
        raise RuntimeError(cmd.stderr.strip() or "kubectl failed")
    return cmd.stdout


def snapshot():
    status = json.loads(kube("get", "hpa", "platform-api", "-o", "json"))["status"]
    metrics = status.get("currentMetrics") or []
    cpu = next((m["resource"]["current"].get("averageUtilization")
                for m in metrics if m.get("resource", {}).get("name") == "cpu"), None)
    return dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                cpu_percent=cpu, replicas=status.get("currentReplicas"),
                desired=status.get("desiredReplicas"))


def run(seconds, rate):
    first = snapshot()
    if first["cpu_percent"] is None:
        raise RuntimeError("Wait for a numeric CPU value in kubectl get hpa.")
    name = "forge-lab05-" + str(time.time_ns())
    # Ship only the small in-pod client, excluding host-side kubectl operations.
    code = Path(__file__).with_name("lab05_client.py").read_text(encoding="utf-8")
    code += f"\nprint(json.dumps(measure({seconds}, {rate})))\n"
    pod = dict(apiVersion="v1", kind="Pod", metadata=dict(name=name, namespace="forge"),
               spec=dict(restartPolicy="Never", activeDeadlineSeconds=seconds+60,
                         automountServiceAccountToken=False,
                         securityContext=dict(runAsNonRoot=True, runAsUser=10001,
                                              seccompProfile=dict(type="RuntimeDefault")),
                         containers=[dict(name="check", image=IMAGE, imagePullPolicy="Never",
                                          command=["python", "-B", "-c", code],
                                          securityContext=dict(allowPrivilegeEscalation=False,
                                                               readOnlyRootFilesystem=True,
                                                               capabilities=dict(drop=["ALL"])),
                                          resources=dict(requests=dict(cpu="50m", memory="32Mi"),
                                                         limits=dict(cpu="500m", memory="128Mi")))]))
    report = Path(name + ".json")
    data = {"pod": name, "hpa": [first], "http": None}
    print("Report:", report, flush=True)
    kube("create", "-f", "-", body=json.dumps(pod))
    try:
        deadline = time.monotonic() + seconds + 80
        while time.monotonic() < deadline:
            phase = kube("get", "pod", name, "-o", "jsonpath={.status.phase}").strip()
            point = snapshot()
            data["hpa"].append(point)
            print(phase, point, flush=True)
            if phase == "Failed":
                raise RuntimeError(kube("describe", "pod", name))
            if phase == "Succeeded":
                data["http"] = json.loads(kube("logs", name))
                print(data["http"])
                if data["http"]["failed"]:
                    raise RuntimeError("Some checks failed. Inspect the JSON report.")
                return
            time.sleep(10)
        raise RuntimeError("Timed out waiting for the test pod.")
    finally:
        report.write_text(json.dumps(data, indent=2), encoding="utf-8")
        kube("delete", "pod", name, "--wait=false", "--ignore-not-found")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, choices=[30, 60, 120, 180], default=120)
    parser.add_argument("--rps", type=int, choices=[10, 20, 40, 60, 80, 100], default=60)
    args = parser.parse_args()
    try:
        run(args.seconds, args.rps)
    except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError, KeyError) as error:
        sys.exit(f"FAIL: {error}")
