# LAB06A · Monitoring the API under load

**31 December 2026 · Local kind cluster · API 0.2.0 · kube-prometheus-stack 97.3.1**

Two FastAPI pods handled **7,194 requests with zero failed checks**. The client measured **5.75 ms p95**. Prometheus collected metrics from both pods, and Grafana showed traffic rising to about 60 requests per second before returning to zero. The Horizontal Pod Autoscaler (HPA) kept two replicas throughout the observed run.

[Setup and replay](06-observability.md) · [Client and verification output](../images/lab06/load-results.png) · [HPA samples](../images/lab06/samples.csv) · [Previous experiment](05-results.md)

![Grafana shows HTTP 200 traffic split between two pods, CPU near the target and two available replicas.](../images/lab06/grafana-load.webp)

## Why did the replica count stay at two?

The HPA used CPU measurements from Metrics Server. Its highest recorded sample was **64% of requested CPU** against a **60% target**. That is four percentage points above target, or a relative deviation of `64 / 60 − 1 ≈ 6.7%`.

With the [default Kubernetes tolerance of 10%](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/#tolerance), the upper edge is `60% × 1.10 = 66%`. The observed decision fits that tolerance. The screenshots do not establish the controller's effective tolerance setting.

The [final HPA status](../images/lab06/hpa-status.png) showed `ScalingActive=True`, two current and two desired replicas, and no listed events. The 90-second stabilization window applies to scale-down. No scale-out occurred, so this run cannot establish how long a new replica takes to become available.

![The requested replica count reached four in LAB05 and stayed at two in LAB06A. HPA CPU peaked at 114% and 64%, respectively.](../images/lab06/hpa-comparison.png)

The chart aligns the first visible sample of each run, including client pod startup. The [LAB05 observations](../images/lab05/samples.csv) ended before the later return to two replicas. The [LAB06A CSV](../images/lab06/samples.csv) transcribes all 13 UTC observations from the client terminal. The Grafana load screenshot displays local time, one hour ahead of UTC.

| Measurement | LAB05 | LAB06A |
|---|---:|---:|
| Client duration | 120.03 s | 120.03 s |
| Actual requests/s | 59.94 | 59.94 |
| Requests checked | 7,194 | 7,194 |
| Failed checks | 0 | 0 |
| Client p95 | 5.26 ms | 5.75 ms |
| Highest sampled HPA CPU | 114% | 64% |
| Maximum desired replicas | 4 | 2 |

The client checked HTTP 200 and API version 0.2.0 on `GET /api/v1/platform`. The two runs differ by 0.49 ms at p95. A single run per configuration cannot isolate the impact of monitoring or explain the change in CPU demand.

## What the dashboard captured

| Signal | Before load | During load |
|---|---|---|
| Platform route | 0 requests/s | 60.2 requests/s peak, HTTP 200 |
| Traffic split | Both pods idle on this route | About 30 requests/s each |
| CPU relative to requests | 3.10% at the last idle sample | 62.9% peak |
| Pod working set | 38.0 and 37.6 MiB at the last idle sample | Individual peaks of 39.6 and 40.2 MiB |
| Healthy / discovered targets | 2 / 2 | 2 / 2 |
| Current / desired / available replicas | 2 / 2 / 2 | 2 / 2 / 2 |

Grafana estimates CPU from a one-minute rate of container CPU usage divided by requested cores. The panel and HPA use different sampling windows and sources, which can produce slightly different peaks. The graph shows the rate returning to zero and CPU falling to 3.17% after load.

![Baseline with two available replicas and two healthy targets.](../images/lab06/grafana-idle.webp)

## Verification and interpretation

The [PodMonitor](../../infra/observability/forge.yaml) discovered two distinct pod endpoints on port 8000. Both returned metrics successfully. The filtered target view shows the two instances sharing the job label `forge-api`.

![Both Forge API metrics endpoints are UP.](../images/lab06/forge-targets.webp)

The post-load check passed. It found two healthy targets, nine HTTP counter series, two CPU series and two memory series. Prometheus successfully evaluated `ForgeNoHealthyScrapes` and `ForgeInsufficientReplicas`. This check covered rule evaluation only. Alert delivery was outside the experiment.

The script estimated **7,442.07** recent requests with the following expression.

```promql
sum(increase(forge_http_requests_total{
  namespace="forge", job="forge-api", route="/api/v1/platform"
}[5m]))
```

[Prometheus extrapolates counter changes](https://prometheus.io/docs/prometheus/latest/querying/functions/#increase) over the query window. The five-minute window also extends beyond the two-minute client run. The estimate confirms recent traffic. The client summary supplies the exact count for this test.

## Screenshot index

| Question | Evidence |
|---|---|
| Which components ran? | [Monitoring pods](../images/lab06/monitoring-pods.png) · [Grafana overview](../images/lab06/grafana-home.webp) |
| What did Prometheus discover? | [Target overview](../images/lab06/targets-overview.webp) · [Target count](../images/lab06/target-count.webp) · [Scrape health per pod](../images/lab06/up-by-pod.webp) |
| Which metrics were available? | [HTTP counters by route and status](../images/lab06/http-counters.webp) · [CPU in millicores](../images/lab06/cpu.webp) · [Memory in MiB](../images/lab06/memory.webp) |
| How did the run end? | [Load test and rule checks](../images/lab06/load-results.png) · [HPA conditions and pod resource usage](../images/lab06/hpa-status.png) |

## Repeat the experiment

Follow the [installation and port-forwarding instructions](06-observability.md). With Prometheus listening on localhost port 9090, run each command from the repository root after the previous one succeeds.

```powershell
.\.venv\Scripts\python.exe .\scripts\lab06.py check
.\.venv\Scripts\python.exe .\scripts\lab05.py --seconds 120 --rps 60
.\.venv\Scripts\python.exe .\scripts\lab06.py after-load
kubectl --context kind-forge-platform -n forge describe hpa platform-api
```

For a separate scale-out trial, keep the same configuration and increase only the requested rate to 80 requests/s. Record the achieved rate, HPA observations, available replicas and client failures separately.
