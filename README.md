# ForgePlatform

A local platform engineering lab built with FastAPI, Docker, kind and Helm. The first experiment captured pod replacement and manual scaling. The 0.2.0 release adds runtime metadata, a catalog and Prometheus metrics.

[Lab notes in Polish](docs/ForgePlatform.md) · [Watch output](docs/images/watch.png) · [ReplicaSet events](docs/images/replicaset.png)

## What the experiment showed

After a controlled deletion, the ReplicaSet replaced pod cg96t with ggv75. The replacement reached 1/1 Ready at age six seconds. Three additional pods then reached readiness during scale-out from two to five. Both original replicas shared one worker. This experiment did not measure request availability or node failover.

## 0.2.0 API

| GET | Purpose |
|---|---|
| /health | Process health for startup and liveness |
| /ready | Returns 503 in Kubernetes if required runtime metadata is missing |
| /api/v1/platform | Version and environment |
| /api/v1/runtime | Hostname, pod, namespace and node from the Downward API |
| /api/v1/templates | Read-only catalog. Python is an example, Java and .NET are planned |
| /metrics | Per-process HTTP counters in Prometheus text format |
| /docs | Swagger UI |

The chart runs two non-root replicas with a read-only root filesystem and no mounted service account token. Keep runtime metadata and metrics internal. The lab uses a ClusterIP service. Prometheus, HPA and a template generator are outside this release.

## Upgrade an existing lab from PowerShell

Start in the repository root with Docker Desktop, Python, Helm, kubectl and the forge-platform kind cluster running. Merge these files into a separate Git branch, preserving the existing infra directory. Stop on any failed command. Record the current deployed revision before upgrading. The chart restores the replica count to two.

```powershell
$ctx = "kind-forge-platform"
helm history platform-api --kube-context $ctx -n forge
kubectl --context $ctx -n forge get deployment platform-api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps/platform-api/requirements-dev.txt
Push-Location apps/platform-api
..\..\.venv\Scripts\python.exe -m pytest -q
Pop-Location
helm lint ./charts/platform-api
helm template platform-api ./charts/platform-api -n forge
docker build -t forge-platform-api:0.2.0 ./apps/platform-api
kind load docker-image forge-platform-api:0.2.0 --name forge-platform
helm upgrade platform-api ./charts/platform-api --kube-context $ctx -n forge --reset-values --wait --timeout 3m
kubectl --context $ctx -n forge rollout status deployment/platform-api --timeout=90s
kubectl --context $ctx -n forge get pods -o wide
kubectl --context $ctx -n forge port-forward service/platform-api 8080:80
```

Stop the old port-forward before testing. In another terminal:

```powershell
$base = "http://127.0.0.1:8080"
Invoke-RestMethod "$base/ready"
Invoke-RestMethod "$base/api/v1/platform"
Invoke-RestMethod "$base/api/v1/runtime"
Invoke-RestMethod "$base/api/v1/templates"
(Invoke-WebRequest -UseBasicParsing "$base/metrics").Content
```

Expect version 0.2.0, environment kubernetes and a pod name matching the pod list. A port-forward targets one pod. Check the Deployment for both ready replicas. During rollout the controller can add one extra pod and targets zero unavailable replicas.

## Recovery

If a rollout stalls, inspect the new pod and its events before reverting. With imagePullPolicy Never the exact image must exist on the worker. Keep the old image loaded for rollback.

```powershell
kubectl --context kind-forge-platform -n forge describe pods -l app.kubernetes.io/instance=platform-api
helm history platform-api --kube-context kind-forge-platform -n forge
```

To revert, substitute the previously recorded successful revision for REVISION in the following command and reopen the port-forward after the rollout.

```powershell
helm rollback platform-api REVISION --kube-context kind-forge-platform -n forge --wait --timeout 3m
```
