# LAB06B · Finding an API request in Loki

On 1 January 2027, a request to `GET /api/v1/platform` returned HTTP 200 on the local kind cluster. The Python check found the same probe ID in Loki. Grafana Explore then displayed that ID in the API access log at 17:01:22.058 local time.

![The Python check receives HTTP 200 and finds the matching access log in Loki](../images/lab06b/probe.webp)

![Grafana Explore shows the same probe ID in the request URL and the HTTP 200 response](../images/lab06b/match.webp)

## Reproduce the lookup

Follow the [deployment and port forwarding instructions](06b-logging.md). Run `scripts/lab06b.py` and paste its printed query into **Explore → Forge Loki → Code**. Use the last 15 minutes. The historical query below identifies the recorded request. Each new run produces a fresh ID.

```logql
{namespace="forge",app="platform-api",container="api"} |= "lab06b-b06adcd8997bc499"
```

The [unfiltered view](../images/lab06b/overview.webp) includes Kubernetes probes and Prometheus scrapes. The route filter below returned one line in the captured hour. Its request path, probe ID and response code identify the test even among thousands of background entries.

```logql
{namespace="forge",app="platform-api",container="api"} |= "GET /api/v1/platform"
```

## Deployment evidence

| Check | Observation |
| --- | --- |
| [Helm release](../images/lab06b/release.png) | `forge-logs` revision 1 was deployed in `monitoring` with chart 0.1.0. |
| [Workloads and services](../images/lab06b/workloads.png) | Both new pods were ready with zero restarts. The Loki service listened on port 3100. |
| [Alloy startup](../images/lab06b/alloy.png) | Alloy used the pod service account and loaded the Kubernetes discovery, log source and write components. |
| [Loki ingestion](../images/lab06b/loki.png) | The ingester flushed streams from two distinct API pods with the same namespace, app and container labels. |

The probe demonstrates one successful lookup. It does not measure delivery latency, completeness or long-term durability. This lab uses temporary pod storage. A replacement Loki pod can lose previous data.

## Dashboard verification · HTTP 200 and 404

On 1 January 2027 at 19:01 CET, the [Helm upgrade](../images/lab06b/helm-revision-2.webp) brought `forge-logs` to revision 2. The dashboard ConfigMap appeared in `monitoring`. Loki and Alloy each had one ready pod, 124 minutes of uptime and zero restarts.

![Grafana shows one 200 and one 404 for one pod. Only the missing route appears in the error panel.](../images/lab06b/access-dashboard.webp)

Both requests carried the marker `lab06b-d21d0b2afcf1e425`.

| Local time (CET) | Request | Response | Access panel | Error panel |
| --- | --- | --- | --- | --- |
| 19:01:42.320 | `GET /api/v1/platform` | 200 OK | Yes | No |
| 19:01:42.329 | `GET /api/v1/lab06b-missing` | 404 Not Found | Yes | Yes |

The two status series overlap because each reached one in the same 60-second window. The pod panel counts both access lines together. The timestamps identify separate requests and cannot be used to calculate their latency.

![The 4xx and 5xx filter in Explore returns exactly the intentional 404, logged at INFO level](../images/lab06b/explore-404.webp)

The missing route exercises the 4xx filter. This run did not exercise a 5xx response or verify alert delivery.

### Upgrade notes

The original [server dry run](../images/lab06b/upgrade-dry-run.png) reported a missing `last-applied-configuration` annotation for the nine existing Helm resources. That preview did not persist changes. Helm managed the actual upgrade.

For a new installation, use the [runbook](06b-logging.md). If an existing release lacks the [dashboard](../../infra/logging/dashboards/forge-logs.json), preview the upgrade with Helm and review the output before applying it. Skip both commands when the dashboard is already present.

```powershell
$ctx = "kind-forge-platform"
helm upgrade forge-logs ./infra/logging --kube-context $ctx -n monitoring --dry-run=server --hide-secret
helm upgrade forge-logs ./infra/logging --kube-context $ctx -n monitoring --wait --timeout 5m
```

### Repeat the paired request test

Keep the API and Loki tunnels open. Run the check from the repository root.

```powershell
.\.venv\Scripts\python.exe .\scripts\lab06b_check.py
```

The [check](../../scripts/lab06b_check.py) queries Loki for the exact path, fresh marker and expected response code of each request. It fails if either response differs or the corresponding log is missing. In Grafana, open [ForgePlatform - API access logs](http://127.0.0.1:3000/d/forge-logs-lab06b/forgeplatform-api-access-logs). Look for both requests in the access panel and only the intentional 404 of this pair in the error panel. Use the printed query in Explore to isolate this run from other traffic.

### Why filter by code?

A Uvicorn access line can have level INFO even when the response is 404. Match the response code immediately after the HTTP version to avoid matching digits inside the URL.

```logql
{namespace="forge",app="platform-api",container="api"} |= "GET /api/" |~ `HTTP/[0-9.]+" [45][0-9]{2} `
```

Extract the status at query time and count matching entries per minute.

```logql
sum by (status) (
  count_over_time(
    {namespace="forge",app="platform-api",container="api"} |= "GET /api/"
    | regexp `HTTP/[0-9.]+" (?P<status>[0-9]{3}) `
    | status=~"[1-5][0-9]{2}" [1m]
  )
)
```

The charts use rolling 60-second counts of GET access lines under `/api/`. A single request can appear in several consecutive points. Empty intervals can mean no matching traffic or missing logs. Compare with Prometheus before drawing conclusions about availability.
