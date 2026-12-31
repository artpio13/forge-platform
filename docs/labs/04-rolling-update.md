# LAB 04 · Rolling out ForgePlatform API 0.2.0

**31 December 2026 · local kind cluster · namespace `forge`**

The Deployment completed its update. Both new replicas were ready and had zero container restarts at inspection. The available HTTP trace ends with responses from 0.1.0, so it leaves request availability during the transition unresolved.

| Observation | Before | After |
|---|---|---|
| Helm revision | 4 | 5 · deployed |
| Image tag | 0.1.0 | 0.2.0 |
| Ready replicas | 2/2 | 2/2 |
| Active ReplicaSet suffix | 67dccc9cf4 | 657ddfbb8f |
| Docker-reported disk usage | 223 MB | 201 MB |
| Documented GET routes | 2 | 6 |

## What changed for a caller?

The existing health and platform routes remain available in the schema. Version 0.2.0 adds readiness, runtime metadata, a template catalog and a Prometheus metrics endpoint. Swagger confirms the routes are registered. Use the check below to test their responses.

| [Swagger 0.1.0](../images/lab04/before.webp) | [Swagger 0.2.0](../images/lab04/after.webp) |
|---|---|
| ![Two GET routes](../images/lab04/before.webp) | ![Six GET routes](../images/lab04/after.webp) |

## What happened during the update?

1. The [build and lint output](../images/lab04/images.png) shows both images, the kind import and a successful Helm lint. The icon recommendation was informational.
2. In the [pod watch](../images/lab04/watch.png), the first new pod reached 1/1 Ready at age two seconds. An old pod then entered Terminating and the next replacement started. Pod age measures one pod's lifetime.
3. The final snapshot shows two available replicas using the new image. The previous ReplicaSet has zero desired and current replicas. Both new pods run on the same worker, so worker failure remains a separate test.

![Rollout status, ReplicaSets and Helm revision history](../images/lab04/result.png)

The same history also records the earlier rollback in revision 3, which restored revision 1. Revision 4 was the last 0.1.0 release before this upgrade.

## What did the HTTP check establish?

The [request trace](../images/lab04/probe.png) shows successful 0.1.0 responses from 11:26:59 through 11:27:11 UTC. The client session ended, the temporary pod was deleted and kubectl reported a timeout. There is no visible 0.2.0 response in that series. The cause of the timeout is unresolved. The Deployment reported a successful rollout separately.

For the next upgrade, keep the probe running independently of the terminal, retain its timestamped logs, and check for both versions, failed requests and sampling gaps before removing it. Report the observed failure count and sampling interval.

## Verify the deployed replicas

Run from the repository root in PowerShell with the local cluster running. The check expects two active replicas. It uses kubectl exec to run a short Python HTTP client inside each api container. It requires permission to list pods and execute commands in those pods. It makes six local GET requests per pod and compares runtime metadata with the Kubernetes pod record.

```powershell
.\.venv\Scripts\python.exe .\scripts\verify_rollout_020.py
```

Expected final line is `PASS 2/2 replicas`. The process exits with a nonzero code if any check fails. This tests each replica directly and cannot reconstruct traffic during the earlier rollout.

## Prepare for CPU autoscaling

```powershell
kubectl --context kind-forge-platform -n forge top pods -l app.kubernetes.io/instance=platform-api
kubectl --context kind-forge-platform -n forge get deployment platform-api -o jsonpath='{.spec.template.spec.containers[0].resources.requests.cpu}'
```

Look for CPU and memory readings for both pods and a CPU request for the API container. The application request counter and the resource metrics used by CPU-based HPA serve different purposes.
