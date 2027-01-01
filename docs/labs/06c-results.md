# LAB06C · Tracing a 404 alert from trigger to recovery

**1 January 2027 · Controlled exercise · Local Kubernetes cluster**

The test client sent **16 requests** to a deliberately missing route. Prometheus raised `ForgeLab06cNotFoundBurst` and the client found the warning in Alertmanager **48.35 seconds** after the initial inactive reading. The client then stopped the test traffic. At **123.77 seconds**, the rule was inactive again, the warning was absent from Alertmanager and the platform endpoint returned **HTTP 200**.

[Runbook](06c-latency-alerts.md) · [Drill script](../../scripts/lab06c.py) · [Prometheus rules](../../infra/observability/lab06c-rules.yaml) · [JSON report](../evidence/lab06c/lab06c-1de9a276ead3.json)

## Reading the dashboard

![Grafana from 22:05 to 22:25 CET. The 404 estimate crosses five and the warning progresses from pending to firing before clearing.](../images/lab06c/latency-and-alerts.webp)

The top panels cover the registered platform route. The latency check peaked at 1.26 requests/s on the two-minute traffic graph. Peak estimates for p50, p95 and p99 were 0.394, 0.812 and 0.963 ms respectively. The [baseline](#baseline-before-the-drill) below records a single query during the check. The graph shows the maxima over the displayed range.

The lower panels show the later drill. The estimated 404 increase peaked at **16.7** and returned to zero. Prometheus extrapolates between scrapes over a 90-second window. The client counted **16 actual responses**. The alert panel plots only active states, so the end of the firing line coincides with the return to inactivity. The report below confirms recovery.

## What triggered the alert?

The client requested `GET /api/v1/lab06c-missing?probe=lab06c-1de9a276ead3` about every three seconds. The API counts unknown routes together under `route="unmatched"`. The probe ID remains in the access log, so a single test can be traced without creating a new metric label for every run.

The rule evaluates every 15 seconds. It fires when the estimated increase in unmatched 404 responses over a rolling 90-second window stays above five for 30 seconds.

```promql
sum(increase(forge_http_requests_total{
  namespace="forge", job="forge-api", route="unmatched", status="404"
}[90s])) > 5
```

## From first observation to recovery

| UTC | Warsaw (CET) | Elapsed | Prometheus | Alertmanager |
| --- | --- | ---: | --- | --- |
| 21:20:48.974 | 22:20:48.974 | 0.00 s | Inactive | Absent |
| 21:21:10.112 | 22:21:10.112 | 21.14 s | Pending | Absent |
| 21:21:37.320 | 22:21:37.320 | 48.35 s | Firing | Present |
| 21:22:52.746 | 22:22:52.746 | 123.77 s | Inactive | Absent |

The client sampled state roughly every three seconds. The table shows when it observed each transition, rounded to milliseconds. The 27.21 seconds between the pending and firing observations reflect polling delay. Prometheus still used the configured 30-second hold.

**Recovery took 75.43 seconds from the first observed firing state.** As earlier requests aged out of the sliding window, the alert cleared. The client made no deployment changes. The test confirmed receipt by Alertmanager. Delivery to an external notification channel was outside the exercise.

![PowerShell output showing the latency check, all four alert observations, and a successful final API check](../images/lab06c/check-and-drill.png)

The [JSON transcription](../evidence/lab06c/lab06c-1de9a276ead3.json) preserves the fields and full UTC timestamps from the [original report capture](../images/lab06c/report.webp).

## Correlating the alert with Loki

Grafana Explore returned **16 lines**. The visible entries carry the same probe ID as the client report, which records 16 intentional 404 responses. The latest visible 404 occurred at **22:21:34.295 CET**. The access dashboard then shows `GET /api/v1/platform` returning **200 OK at 22:22:52.750 CET**, within milliseconds of the recovery observation.

![The API access dashboard shows the burst of 404s and the final successful platform request](../images/lab06c/api-access.webp)

[Open the Loki Explore capture](../images/lab06c/loki-explore.webp) · [API logging lab](06b-results.md)

To isolate this run, select **Forge Loki** in Explore and set the time range to 21:19–21:24 UTC on 1 January 2027. Use the following filter while the logs are retained.

```logql
{namespace="forge", app="platform-api", container="api"}
  |= "GET /api/v1/lab06c-missing?probe=lab06c-1de9a276ead3 "
  |= "404 Not Found"
```

The access dashboard counts log lines in a 60-second window. Its peak of 16 matches the client count. Prometheus uses a 90-second estimate across all unmatched routes, so its value can differ. The successful recovery request used the registered platform route. The missing route was supposed to return 404 throughout the drill.

## Baseline before the drill

The [rollout](../images/lab06c/rollout.png) upgraded `platform-api` in the `forge` namespace on `kind-forge-platform` from Helm revision 6 to **7**. The deployed image was `forge-platform-api:lab06c-0b268f03920e`. All four Forge alert rules were inactive at the start of the check.

The client sent 135 sequential requests to `/api/v1/platform` over about 45 seconds via one forwarded pod. Prometheus estimated the following percentiles from a two-minute histogram window across replicas.

| Server-side duration | p50 | p95 | p99 |
| --- | ---: | ---: | ---: |
| Time to response headers | 0.388 ms | 0.734 ms | 0.947 ms |

These estimates exclude network time and response body transfer. This exercise did not trigger the separate `ForgePlatformSlowP95` alert.

The [earlier metrics dashboard](../images/lab06c/pre-drill-metrics.webp) covers **21:58:11–22:15:09 CET**. It shows two available replicas, two healthy scrape targets and a peak HTTP 200 rate of 2.90 requests/s. The capture ends before the 404 burst, so it cannot establish continuous replica availability during the drill.

To verify replica counts for the drill itself, select **22:19–22:24 CET** on the HPA dashboard. The [LAB06C dashboard](../../infra/observability/lab06c-dashboard.yaml) shows the 90-second estimate and the active alert states for that same interval.
