# LAB06C · API latency and alert recovery

This exercise instruments the existing FastAPI service, measures platform latency and tests a controlled burst of missing routes. Run only on the local, isolated `kind-forge-platform` cluster. No downtime or replica changes are required. The drill creates a real warning. Check existing Alertmanager receivers before running it if you have connected external notifications.

[View the 404 drill results and evidence](06c-results.md)

## What changes

- [Middleware](../../apps/platform-api/app/main.py) measures time to response headers or an exception with a monotonic timer. The histogram uses registered API route templates. Probes, scrapes, unmatched paths and query strings do not create duration series.
- The previous request counter still includes missing routes under `route="unmatched"`. The API contract remains at 0.2.0 for the existing load client. A separate local image tag identifies this build.
- The [new rule group](../../infra/observability/lab06c-rules.yaml) and [dashboard](../../infra/observability/lab06c-dashboard.yaml) run alongside LAB06A and LAB06B. They use the existing PodMonitor, Prometheus, Alertmanager and Grafana. No changes to the Loki release are required.

## Preflight and deployment

From the repository root in PowerShell, check that the LAB06B work is accounted for and the cluster is the intended one. The script requires the project's development dependencies, Docker, kind, kubectl and Helm. Record the current Helm revision for rollback.

```powershell
$ctx = "kind-forge-platform"
git status --short --branch
helm history platform-api --kube-context $ctx -n forge
kubectl --context $ctx -n forge get hpa,pods
.\.venv\Scripts\python.exe .\scripts\lab06c.py deploy
```

[Deploy](../../scripts/lab06c.py) runs pytest in the API directory without the cache plugin, previews the manifests, builds a local image, loads it into kind and upgrades the platform-api release with autoscaling enabled. It applies the new resources only after rollout. The Docker context contains only the Dockerfile, requirements and app directory. Existing API tunnels may stop when the pods change. The following commands open their own temporary localhost tunnels.

Stop on any failure. A partially completed deployment can leave a new API revision in the cluster. Inspect Helm history and rollout status before retrying.

## Measure latency

```powershell
.\.venv\Scripts\python.exe .\scripts\lab06c.py check
```

The check requires two healthy scrape targets or more and four healthy, inactive Forge rules. It sends 135 sequential sample requests over roughly 45 seconds via one forwarded pod. Prometheus aggregates available samples from all replicas over two minutes. These percentiles estimate server time from cumulative histogram buckets. They exclude client network time and response body transfer. This is a functional check, not a capacity test.

```promql
histogram_quantile(0.95, sum by (le) (
  rate(forge_http_request_duration_seconds_bucket{namespace="forge",job="forge-api",route="/api/v1/platform"}[2m])
))
```

The result is in seconds. The check converts to milliseconds. The p95 warning requires more than 100 ms and at least 100 estimated observations in the window, sustained for two minutes. This threshold is an exercise setting. The missing-route drill does not verify the latency warning.

Reuse the Grafana tunnel if it is open. Otherwise run this command in a separate terminal.

```powershell
kubectl --context kind-forge-platform -n monitoring port-forward service/obs-grafana 3000:80
```

Open [ForgePlatform - API latency and alerts](http://127.0.0.1:3000/d/forge-lab06c/forgeplatform-api-latency-and-alerts) and choose the last 15 minutes. Empty percentiles during idle periods and empty alert series outside the drill are expected.

## Exercise a warning and observe recovery

After the latency check passes, stop other traffic generators. Confirm the local Alertmanager routes are appropriate for a drill.

```powershell
.\.venv\Scripts\python.exe .\scripts\lab06c.py drill
```

The script generates at most 40 intentional HTTP 404 responses, spaced at least three seconds apart. It stops sending requests when the warning fires, or after about two minutes if the rule does not fire. It never scales down the application. Ctrl+C stops the client and closes its tunnels. Allow the 90-second measurement window to clear before repeating.

| Observation | Evidence |
| --- | --- |
| Inactive | Both original and both new rules evaluate successfully. The drill alert is absent from Alertmanager. |
| Pending | The estimated increase in unmatched 404 responses over 90 seconds exceeds five. |
| Firing | The condition holds for 30 seconds. The script separately checks for the alert in Alertmanager. |
| Recovered | Prometheus is inactive again, the alert disappears from Alertmanager and the platform endpoint returns HTTP 200. |

Prometheus estimates increases between scrapes. The rule covers all unmatched routes. To distinguish the exercise from other traffic, replace the marker below with the probe ID printed in the report filename.

```logql
{namespace="forge",app="platform-api",container="api"} |= "lab06c-REPLACE_ME" |= "404 Not Found"
```

The JSON report is written one directory above the repository. It records UTC observations, the number of deliberate 404s and the result. Observation times include polling delay. Alertmanager receipt alone does not demonstrate delivery to an external receiver.

## Incident record

Use the report and screenshots to document an actual run. Keep the exercise separate from unplanned incidents.

| Field | Record after the drill |
| --- | --- |
| Environment | Cluster, image tag and Helm revision |
| Latency | p50, p95 and p99 in ms, with the measurement window |
| Trigger | Probe ID and number of 404s |
| Timeline | First pending, firing, Alertmanager receipt and recovery in UTC |
| Impact | Observed responses and replica availability |
| Recovery | End of test traffic, return to inactive and final API response |
| Evidence | Dashboard, matching Loki entries and sanitized report |

## Troubleshooting and rollback

If the rules are missing, inspect `kubectl --context kind-forge-platform -n monitoring get prometheusrule forge-lab06c -o yaml`. If firing is visible without Alertmanager receipt, check Prometheus alerting targets and Alertmanager routing. If latency is absent, verify that the running image uses the new tag and the platform route received traffic.

If rollback is needed, verify the recorded pre-lab revision against history. Only remove the two resources created by this exercise. Leave the LAB06A rules and the logging release intact.

```powershell
$ctx = "kind-forge-platform"
helm history platform-api --kube-context $ctx -n forge
$previous = Read-Host "Verified pre-LAB06C revision"
if ($previous -notmatch '^[1-9][0-9]*$') { throw "Invalid revision" }
helm rollback platform-api $previous --kube-context $ctx -n forge --wait --timeout 5m
if ($LASTEXITCODE -ne 0) { throw "Inspect Helm history before continuing" }
kubectl --context $ctx -n monitoring delete -f ./infra/observability/lab06c-rules.yaml -f ./infra/observability/lab06c-dashboard.yaml --ignore-not-found
kubectl --context $ctx -n forge get hpa,pods
```
