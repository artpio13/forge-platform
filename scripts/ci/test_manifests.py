"""Offline checks for the exact charts and observability files in ForgePlatform."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2]
OBS = ROOT / "infra/observability"
API = "platform-api"
HPA = "HorizontalPodAutoscaler"


def render(release, chart, namespace, *options):
    output = subprocess.check_output(
        ["helm", "template", release, chart, "--namespace", namespace, *options],
        cwd=ROOT, encoding="utf-8", timeout=45,
    )
    resources = {}
    for item in yaml.safe_load_all(output):
        if item is None:
            continue
        key = (item["kind"], item["metadata"]["name"])
        if key in resources:
            raise ValueError(f"{chart}: duplicate {key}")
        resources[key] = item
    return resources


def check_pod(pod, *, token=False):
    """Enforce this lab's pod defaults and reject unsafe container overrides."""
    if pod.get("automountServiceAccountToken") is not token:
        raise ValueError("unexpected service account token setting")
    if any(pod.get(key) for key in ("hostNetwork", "hostPID", "hostIPC")):
        raise ValueError("host namespaces")
    if any("hostPath" in v for v in pod.get("volumes", [])):
        raise ValueError("hostPath volume")
    for container in pod["containers"] + pod.get("initContainers", []):
        security = {**pod.get("securityContext", {}), **container.get("securityContext", {})}
        caps = security.get("capabilities", {})
        checks = {
            "non-root": security.get("runAsNonRoot") is True
                        and security.get("runAsUser") == 10001 and security.get("runAsGroup") == 10001,
            "seccomp": security.get("seccompProfile", {}).get("type") == "RuntimeDefault",
            "privileged": security.get("privileged", False) is False,
            "privilege escalation": security.get("allowPrivilegeEscalation") is False,
            "read-only filesystem": security.get("readOnlyRootFilesystem") is True,
            "capabilities": caps.get("drop") == ["ALL"] and not caps.get("add"),
        }
        for label, valid in checks.items():
            if not valid:
                raise ValueError(f"{container['name']}: {label}")


class ChartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixed = render(API, "charts/platform-api", "forge")
        cls.scaled = render(API, "charts/platform-api", "forge",
                            "-f", "charts/platform-api/values-kind-hpa.yaml")
        cls.logs = render("forge-logs", "infra/logging", "monitoring")

    def test_api_security_and_probes(self):
        for profile in (self.fixed, self.scaled):
            pod = profile["Deployment", API]["spec"]["template"]["spec"]
            check_pod(pod)
            api, = pod["containers"]
            self.assertEqual(api["name"], "api")
            self.assertEqual(api["imagePullPolicy"], "Never")
            for key, path in (("startupProbe", "/health"), ("livenessProbe", "/health"),
                              ("readinessProbe", "/ready")):
                self.assertEqual(api[key]["httpGet"], {"path": path, "port": "http"})
            for field in ("requests", "limits"):
                for resource in ("cpu", "memory"):
                    self.assertTrue(api["resources"][field][resource])

    def test_service_routes_to_api(self):
        for profile in (self.fixed, self.scaled):
            service = profile["Service", API]["spec"]
            template = profile["Deployment", API]["spec"]["template"]
            self.assertEqual(service["type"], "ClusterIP")
            self.assertTrue(service["selector"])
            self.assertLessEqual(service["selector"].items(), template["metadata"]["labels"].items())
            port, = service["ports"]
            target, = template["spec"]["containers"][0]["ports"]
            self.assertEqual((port["port"], port["targetPort"]), (80, target["name"]))
            self.assertEqual(target["containerPort"], 8000)

    def test_replica_ownership(self):
        self.assertEqual(self.fixed["Deployment", API]["spec"]["replicas"], 2)
        self.assertFalse(any(kind == HPA for kind, _ in self.fixed))
        self.assertNotIn("replicas", self.scaled["Deployment", API]["spec"])
        hpa = self.scaled[HPA, API]["spec"]
        self.assertEqual(hpa["scaleTargetRef"], {"apiVersion": "apps/v1", "kind": "Deployment", "name": API})
        self.assertEqual((hpa["minReplicas"], hpa["maxReplicas"]), (2, 8))
        metric, = hpa["metrics"]
        self.assertEqual(metric["resource"], {"name": "cpu", "target": {
            "type": "Utilization", "averageUtilization": 60}})

    def test_loki_and_alloy_access(self):
        for name in ("forge-loki", "forge-alloy"):
            pod = self.logs["Deployment", name]["spec"]["template"]["spec"]
            check_pod(pod, token=name == "forge-alloy")
        alloy = self.logs["Deployment", "forge-alloy"]["spec"]["template"]["spec"]
        self.assertEqual(alloy["serviceAccountName"], "forge-alloy")
        rbac = {"Role", "RoleBinding", "ClusterRole", "ClusterRoleBinding"}
        self.assertEqual({key for key in self.logs if key[0] in rbac},
                         {("Role", "forge-alloy"), ("RoleBinding", "forge-alloy")})
        role = self.logs["Role", "forge-alloy"]
        self.assertEqual(role["metadata"]["namespace"], "forge")
        self.assertCountEqual(role["rules"], [
            {"apiGroups": [""], "resources": ["pods"], "verbs": ["get", "list", "watch"]},
            {"apiGroups": [""], "resources": ["pods/log"], "verbs": ["get"]},
        ])
        binding = self.logs["RoleBinding", "forge-alloy"]
        self.assertEqual(binding["metadata"]["namespace"], "forge")
        self.assertEqual(binding["roleRef"], {
            "apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": "forge-alloy"})
        self.assertEqual(binding["subjects"], [
            {"kind": "ServiceAccount", "name": "forge-alloy", "namespace": "monitoring"}])

    def test_dashboard_json(self):
        for cm, uid in [
            (self.logs["ConfigMap", "forge-logs-dashboard"], "forge-logs-lab06b"),
            (yaml.safe_load((OBS / "dashboard.yaml").read_text(encoding="utf-8")), "forge-lab06"),
            (yaml.safe_load((OBS / "lab06c-dashboard.yaml").read_text(encoding="utf-8")), "forge-lab06c"),
        ]:
            self.assertEqual(cm["metadata"]["labels"]["grafana_dashboard"], "1")
            payload, = cm["data"].values()
            dashboard = json.loads(payload)
            self.assertEqual(dashboard["uid"], uid)
            self.assertTrue(dashboard["panels"])

    def test_monitor_selection_and_alert_inventory(self):
        monitor, base = yaml.safe_load_all((OBS / "forge.yaml").read_text(encoding="utf-8"))
        extra = yaml.safe_load((OBS / "lab06c-rules.yaml").read_text(encoding="utf-8"))
        self.assertEqual(monitor["kind"], "PodMonitor")
        spec = monitor["spec"]
        self.assertEqual(spec["namespaceSelector"]["matchNames"], ["forge"])
        self.assertEqual(spec["selector"]["matchLabels"], self.fixed["Service", API]["spec"]["selector"])
        endpoint, = spec["podMetricsEndpoints"]
        self.assertEqual((endpoint["path"], endpoint["port"]), ("/metrics", "http"))
        alerts = []
        for rules in (base, extra):
            self.assertEqual(rules["kind"], "PrometheusRule")
            self.assertEqual(rules["metadata"]["labels"]["release"], "obs")
            for group in rules["spec"]["groups"]:
                for rule in group["rules"]:
                    self.assertTrue(rule["expr"].strip())
                    alerts.append(rule["alert"])
        self.assertCountEqual(alerts, ["ForgeNoHealthyScrapes", "ForgeInsufficientReplicas",
                                       "ForgeLab06cNotFoundBurst", "ForgePlatformSlowP95"])

    def test_unsafe_changes_are_rejected(self):
        original = self.fixed["Deployment", API]["spec"]["template"]["spec"]
        check_pod(original)  # A broken baseline would mask the error each case targets.
        for key, value, reason in [
            ("runAsUser", 0, "non-root"),
            ("privileged", True, "privileged"),
            ("allowPrivilegeEscalation", True, "privilege escalation"),
            ("readOnlyRootFilesystem", False, "read-only filesystem"),
            ("capabilities", {"drop": ["ALL"], "add": ["SYS_ADMIN"]}, "capabilities"),
        ]:
            with self.subTest(key=key):
                pod = deepcopy(original)
                pod["containers"][0]["securityContext"][key] = value
                with self.assertRaisesRegex(ValueError, reason):
                    check_pod(pod)
        with self.assertRaisesRegex(ValueError, "service account token"):
            check_pod({**original, "automountServiceAccountToken": True})
