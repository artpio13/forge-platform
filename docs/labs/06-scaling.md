# LAB06A · How a third pod picked up traffic

**ForgePlatform · 31 December 2026 · Local kind cluster · API 0.2.0**

At a target of **80 requests per second**, Kubernetes added a third API replica. Prometheus discovered it, and Grafana showed traffic spreading across all three pods. The client checked **9,592 responses with zero failures**. After traffic subsided, the deployment returned to two replicas.

[Setup](06-observability.md) · [Baseline and monitoring checks](06-results.md) · [80 RPS client output](../images/lab06/client-80.png) · [HPA events](../images/lab06/hpa-events.webp) · [Final pod state](../images/lab06/recovery.png)

![Grafana shows the third target appearing and the three traffic series converging near 27 requests per second each.](../images/lab06/grafana-80.webp)

## Three runs at 60, 80 and 100 RPS

RPS means requests per second. The target applies to the whole service. The client reports the rate it achieved by dividing the number of attempts by elapsed time. Each check required HTTP 200 and API version 0.2.0 from `GET /api/v1/platform`.

| Measurement | 60 RPS baseline | 80 RPS trial | 100 RPS burst |
|---|---:|---:|---:|
| Client duration | 120.03 s | 120.03 s | 30.06 s |
| Measured mean RPS | 59.94 | 79.91 | 99.79 |
| Requests checked | 7,194 | 9,592 | 3,000 |
| Failed checks | 0 | 0 | 0 |
| Client p95 | 5.75 ms | 6.41 ms | 7.91 ms |
| Highest observed HPA CPU | 64% | 82% | 98% |
| Observed replicas | 2 | 2 → 3 → 2 | 2 → 4 → 2 |

The runs occurred in the order 60, 100, then 80 RPS. The client recorded 19,786 checks across these three LAB06A runs with zero failures. Only the 60 and 80 RPS trials ran for the same duration. Increasing the target from 60 to 80 added 2,398 checks. Client p95 rose by 0.66 ms. These observations describe individual runs and do not establish maximum throughput.

![CPU and desired replicas for the two 120-second runs. The 80 RPS trial crossed the CPU target and requested a third replica.](../images/lab06/hpa-60-80.png)

The chart uses the [60 RPS samples](../images/lab06/samples.csv) and [80 RPS samples](../images/lab06/samples-80.csv) transcribed from the terminal. Each line starts at the first visible sample, when the client pod was still pending. The chart ends when the client pod succeeded. Kubernetes recorded the subsequent scale-down separately.

## What happened at 80 RPS

| Time (UTC) | HPA CPU | Current / desired | Observation |
|---|---:|---:|---|
| 17:23:05 | 4% | 2 / 2 | Baseline |
| 17:23:35 | 58% | 2 / 2 | CPU approached the 60% target |
| 17:23:45 | 80% | 2 / 3 | First visible request for a third replica |
| 17:24:06 | 82% | 3 / 3 | First sample with three current replicas |
| 17:24:36 | 60% | 3 / 3 | CPU returned to target while traffic continued |
| 17:25:07 | 58% | 3 / 3 | Client completed |
| Later check | 4% | 2 / 2 | Both remaining pods ready with zero restarts |

The HPA responds to CPU relative to requested CPU. At the first scale-out recommendation the simplified calculation was `ceil(2 × 80 / 60) = 3`. About 20 seconds separated the first observed recommendation and the first observation of three current replicas. The client polls roughly every ten seconds, so these timestamps cannot establish the exact pod startup time.

The Grafana clock was one hour ahead of UTC. Around 18:24 local time, the healthy target count rose from two to three. The new pod's traffic climbed as the original two dropped from roughly 37–39 requests/s each. All three converged near 26–27 requests/s. The CPU panel peaked at 63.0% using a one-minute rate, while the HPA sampled up to 82% through Metrics Server. The two measurements use different sources and time windows.

The [final status](../images/lab06/recovery.png) shows `ScalingActive=True` and `ScalingLimited=True` with reason `TooFewReplicas`. The two-replica minimum kept both pods running at low CPU. The configured scale-down stabilization window was 90 seconds.

## 30-second burst at 100 RPS

The [HPA watch](../images/lab06/burst-hpa.png) shows CPU reaching 98% and replicas moving from two to four and back to two. The [wider dashboard view](../images/lab06/burst-dashboard.webp) shows the original 60 RPS plateau and a shorter second burst. Both healthy and discovered targets reached four. This was a separate run from the later 80 RPS experiment.

The HTTP 200 panel peaked at 75 requests/s in this view. The panel sums per-pod rates over a rolling 45-second window. The client recorded 3,000 requests over 30.06 seconds at a mean of 99.79 requests/s. The burst was shorter than the dashboard window, so the plotted rate can include idle time. The 7.91 ms p95 describes this short burst. A longer run would be needed to assess sustained performance.

## Repeat the 80 RPS trial

Start the [monitoring tunnels](06-observability.md) and wait for two available pods. Run each command from the project root after the previous one succeeds.

```powershell
.\.venv\Scripts\python.exe .\scripts\lab06.py check
.\.venv\Scripts\python.exe .\scripts\lab05.py --seconds 120 --rps 80
.\.venv\Scripts\python.exe .\scripts\lab06.py after-load
```

Keep the dashboard open until the replica count stabilizes. Then capture the HPA events and the final pod state.

```powershell
kubectl --context kind-forge-platform -n forge describe hpa platform-api
kubectl --context kind-forge-platform -n forge get pods -o wide
```
