# LAB06A • Observe the API during autoscaling

**Question.** When traffic rises, how long does it take for the HPA decision to become available capacity? Compare the desired and available series in Grafana and check the client report for failures.

## Scope

Use the existing LAB05 lab with two or more available pods, an active HPA and the 0.2.0 API. The application version stays unchanged. No API Helm upgrade is needed. The script targets only kind-forge-platform. Use an isolated local cluster. The stack installs cluster-wide CRDs, RBAC, an admission webhook and a node exporter DaemonSet. Metrics are ephemeral. The 6h retention and 1GB retention setting are not a hard disk quota.

The release obs uses kube-prometheus-stack 97.3.1 in monitoring. The installer verifies the archive SHA-256 against the digest from the [chart index](https://prometheus-community.github.io/helm-charts/index.yaml). The [values](../../infra/observability/values-kind.yaml) are for kind. Do not copy the kubelet TLS settings from this environment into production.

The [PodMonitor](../../infra/observability/forge.yaml) lives in monitoring, selects the API pods in forge and scrapes each named http port every 10 seconds. A new replica becomes a separate target. The release label selects the monitor and both rules. Grafana imports the [dashboard](../../infra/observability/dashboard.yaml) from a labeled ConfigMap.

Metrics Server continues to feed the HPA. Prometheus measures container CPU independently via kubelet/cAdvisor. The CPU panel divides the aggregate CPU rate by requested cores. Different sample windows and pod readiness can produce differences from kubectl get hpa. The 60% line and the two-replica warning reflect LAB05 settings.

## Install from the repository root

Use Windows PowerShell, Helm 4, kubectl and the existing Python environment. Check that the kind cluster is running and that no other Prometheus Operator manages it.

```powershell
kubectl --context kind-forge-platform -n forge get deployment,hpa
helm --kube-context kind-forge-platform list -A
.\.venv\Scripts\python.exe .\scripts\lab06.py install
kubectl --context kind-forge-platform -n monitoring get pods
```

The installer reuses a deployed release of the same name and chart version without changing Helm values. It reapplies the two Forge manifests. For Helm failures inspect the existing release before retrying.

In a second terminal leave this running.

```powershell
kubectl --context kind-forge-platform -n monitoring port-forward service/obs-kube-prometheus-stack-prometheus 9090:9090
```

In a third terminal copy the generated Grafana password locally and start the second tunnel. Do not share the password or include it in screenshots. Clear the clipboard after logging in.

```powershell
$encoded = kubectl --context kind-forge-platform -n monitoring get secret obs-grafana -o jsonpath='{.data.admin-password}'
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded)) | Set-Clipboard
kubectl --context kind-forge-platform -n monitoring port-forward service/obs-grafana 3000:80
```

Open [Grafana](http://127.0.0.1:3000/d/forge-lab06) as admin. Look for **ForgePlatform - API and autoscaling** under Dashboards. In the first terminal run each line only after the previous check succeeds.

```powershell
.\.venv\Scripts\python.exe .\scripts\lab06.py check
.\.venv\Scripts\python.exe .\scripts\lab05.py --seconds 120 --rps 60
.\.venv\Scripts\python.exe .\scripts\lab06.py after-load
kubectl --context kind-forge-platform -n forge describe hpa platform-api
```

The checks poll for up to 19 attempts. They require healthy targets matching the HPA count, HTTP counters, CPU and memory series, and successful evaluations of both rules. The last check also requires an increase on the platform route over the last five minutes. It does not prove a specific rate or successful scaling. Use the actual LAB05 JSON summary and the HPA events for those conclusions.

## Evidence to collect

- Wait for at least one minute of baseline before load. The two traffic panels may initially have no data. Health and readiness probes are excluded from them.
- Observe the dashboard over 15 minutes. Keep watching after load until scale-down stabilizes. Record peak desired, peak available, final replicas, observed delays and the client totals, failures and p95. Scaling to four replicas is not guaranteed.
- Record screenshots without credentials. A short gap in a rate graph can reflect the need for two counter samples. The client measures end-to-end latency. The current API exports no latency histogram.
- Inspect [Prometheus](http://127.0.0.1:9090) with `up{job="forge-api"}` and the Alerts page. ForgeNoHealthyScrapes warns after two minutes without any healthy API scrape. ForgeInsufficientReplicas warns after two minutes below two available replicas when deployment metrics exist. Alertmanager has no external notification receiver configured for this lab.

## Troubleshooting

```powershell
helm --kube-context kind-forge-platform -n monitoring status obs
kubectl --context kind-forge-platform -n monitoring get podmonitor,prometheusrule -l release=obs
kubectl --context kind-forge-platform -n monitoring get events --sort-by=.metadata.creationTimestamp
kubectl --context kind-forge-platform -n forge get pods -l app.kubernetes.io/instance=platform-api
kubectl --context kind-forge-platform -n monitoring logs deployment/obs-grafana -c grafana-sc-dashboard --tail=40
```

If port-forward fails while pods start, wait for readiness and restart the affected tunnel. For missing CPU inspect kubelet targets. For missing HPA series inspect kube-state-metrics. A working kubectl top alone does not verify Prometheus. Stop tunnels with Ctrl+C.

## Optional cleanup

Only remove the release if it was created for this lab. This removes its ephemeral monitoring data. Shared CRDs are left in place. The application and Metrics Server are separate releases.

```powershell
kubectl --context kind-forge-platform -n monitoring delete -f infra/observability/dashboard.yaml -f infra/observability/forge.yaml --ignore-not-found
helm --kube-context kind-forge-platform -n monitoring uninstall obs
```
