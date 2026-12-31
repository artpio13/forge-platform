# LAB 05 · CPU autoscaling on kind

**ForgePlatform v0.3.0 · Helm chart 0.3.0 · API image 0.2.0 · 31 December 2026**

The Horizontal Pod Autoscaler (HPA) raised the API deployment from **2 to 4 replicas** during a two-minute load test. As CPU demand fell, it reduced the target to **3 and then 2**. Both remaining replicas were ready at the final check.

![CPU peaked at 114% of the request. HPA scaled from two to four, then three, then two replicas.](../images/lab05/hpa.png)

[Run output](../images/lab05/run.png) · [13 CPU samples](../images/lab05/samples.csv) · [HPA events](../images/lab05/rescale-events.png) · [Final deployment](../images/lab05/idle-deployment.webp)

## What the client measured

| Measurement | Completed run |
|---|---:|
| Load duration | 120.03 s |
| Requested / measured rate | 60 / 59.94 requests/s |
| Requests | 7,194 |
| Failed checks | 0 |
| Client latency, 95th percentile | 5.26 ms |

A temporary pod sent GET requests through the Kubernetes Service to `/api/v1/platform`. The client checked HTTP status 200 and API version 0.2.0. The figures cover one completed run on a local cluster with one worker. The first run ended with a keyboard interrupt and is excluded.

## How scaling worked

Each API container requested 50 millicores of CPU. The 60% target corresponds to 30 millicores on average. The HPA could select between 2 and 8 replicas. Metrics Server supplied resource usage. The API's Prometheus counter tracked HTTP traffic separately.

| Observation (UTC) | CPU / request | Current | Desired | Interpretation |
|---|---:|---:|---:|---|
| 12:34:17 | 4% | 2 | 2 | First visible sample of the completed run |
| 12:34:37 | 62% | 2 | 2 | Slightly above target, no change observed |
| 12:34:57 | 107% | 2 | 4 | First visible recommendation for four replicas |
| 12:35:07 | 114% | 4 | 4 | Four current replicas reported |
| 12:35:28 | 49% | 4 | 4 | CPU fell below target |
| 12:36:19 | 35% | 4 | 4 | Client pod succeeded |

At 107% the simplified calculation gives `ceil(2 × 107 / 60) = 4`. The 114% peak represents about 57 millicores per measured pod, well below the 500 millicore CPU limit. The shaded interval shows two consecutive observations. Sampling every ten seconds does not establish exact scheduling latency.

### Why the graph ends at four replicas

The client stopped recording when the test finished. The subsequent [SuccessfulRescale events](../images/lab05/rescale-events.png) show the controller choosing three replicas and then two because the metrics were below target. The chart uses a 90-second scale-down stabilization window. The screenshots show relative event ages, so the exact elapsed time from the end of traffic to two ready replicas remains unknown.

At the [final check](../images/lab05/idle-deployment.webp), the deployment showed 2/2 ready and HPA reported 4% against the 60% target. Each pod used 2m CPU and 37 MiB of memory. The condition `ScalingLimited=True` with reason `TooFewReplicas` indicates that the configured floor of two constrained a lower recommendation. Both `AbleToScale` and `ScalingActive` were true.

## Troubleshooting the metrics outage

[Before the change](../images/lab05/before.webp), Metrics Server was running but its pod was 0/1 Ready. The APIService reported MissingEndpoints. The kubelet certificates lacked IP subject alternative names for the addresses used by Metrics Server, so certificate verification failed. The readiness check had no measurements to serve.

For the isolated kind lab a Deployment patch added `--kubelet-insecure-tls` to Metrics Server. [After the change](../images/lab05/metrics.webp), the pod was 1/1 Ready and the Metrics API returned CPU and memory measurements.

This lab workaround disables kubelet certificate verification. In shared environments, use trusted serving certificates with SANs matching the node addresses. The repository records the local override separately in `infra/metrics-server/kind-test-only.yaml`. A direct Deployment patch alone does not update the Helm values.

## Repeat the experiment

Start with the autoscaler enabled and numeric CPU readings. From the repository root in PowerShell, start a watch and leave it running past the end of the load test.

```powershell
kubectl --context kind-forge-platform -n forge get hpa platform-api -w
```

In a second terminal, run the load client. Wait until the watch returns to two replicas before recording the final events and readiness.

```powershell
.\.venv\Scripts\python.exe .\scripts\lab05.py --seconds 120 --rps 60
```

```powershell
$ctx = "kind-forge-platform"
kubectl --context $ctx -n forge describe hpa platform-api
kubectl --context $ctx -n forge get deployment platform-api
kubectl --context $ctx -n forge top pods
```

The CSV contains the 13 visible samples transcribed from the completed run. The separate event sequence comes from the HPA controller. No cooldown timestamps were extrapolated.

[HPA algorithm](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/) · [Metrics Server requirements](https://github.com/kubernetes-sigs/metrics-server)
