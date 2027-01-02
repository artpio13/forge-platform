# ForgePlatform

A local Kubernetes lab for deploying a Python API, testing a rolling update and watching the cluster respond to load. It runs on Docker and kind with one control plane and one worker.

**[Autoscaling results](docs/labs/05-results.md) · [Run the experiment](docs/labs/05-cpu-autoscaling.md) · [Rolling update](docs/labs/04-rolling-update.md) · [Changelog](CHANGELOG.md)**

## Can a pull request deploy to a clean cluster?

[Forge CI run #1](https://github.com/artpio13/forge-platform/actions/runs/53295041257) finished in **90 seconds**. Both replicas passed six endpoint checks each. An in-cluster request through the Kubernetes Service returned HTTP 200, then the runner removed the temporary kind cluster. [See the timing breakdown and test evidence](docs/labs/07-results.md).

## How did Prometheus detect a burst of 404s?

A controlled test sent **16 requests** to a missing route on the local cluster. The client observed the warning in Alertmanager after **48.35 seconds**. After the test traffic stopped, the warning cleared and the platform endpoint returned HTTP 200.

![Grafana shows a latency check followed by the 404 burst and the pending and firing states](docs/images/lab06c/latency-and-alerts.webp)

| Lab | What to inspect |
| --- | --- |
| [Prometheus and Grafana](docs/labs/06-observability.md) | API traffic, scrape health and available replicas |
| [Loki and Alloy](docs/labs/06b-results.md) | Trace a request by its probe ID |
| [Latency and alert recovery](docs/labs/06c-results.md) | Compare the alert timeline with the access logs and [repeat the drill](docs/labs/06c-latency-alerts.md) |
| [Continuous integration](docs/labs/07-continuous-integration.md) | [Inspect the first run](docs/labs/07-results.md) or repeat the API and Helm checks locally |

## What happened under load?

A Python client ran inside the cluster for 120 seconds. It sent requests to the API through a Kubernetes Service and checked each response for HTTP 200 and the expected version. The Horizontal Pod Autoscaler (HPA) increased the replica count from two to four. When CPU usage fell, the controller stepped down to three and then two. Both remaining replicas were ready at the final check.

![CPU peaked at 114% of the CPU request. HPA scaled from two to four replicas, then returned to two.](docs/images/lab05/hpa.png)

The two-minute run recorded **7,194 requests, zero failed checks and 5.26 ms p95 latency**. These measurements describe one local run. The [13 samples](docs/images/lab05/samples.csv) cover the load phase. The [controller events](docs/images/lab05/rescale-events.png) capture the subsequent scale-down.

## How it works

```mermaid
flowchart TD
    Client["Python test pod"] -->|HTTP| Service["ClusterIP service"]
    Service --> API["FastAPI pods"]
    Deployment["Deployment"] -->|manages| API
    Kubelet["Kubelet"] -->|CPU readings| Metrics["Metrics Server"]
    Metrics -->|Metrics API| HPA["Horizontal Pod Autoscaler"]
    HPA -->|replica target| Deployment
    Helm["Helm chart"] --> Deployment
    Helm --> HPA
```

- **Deployment.** Helm deploys the [API](apps/platform-api/app/main.py) with startup, readiness and liveness probes. The chart defaults to two replicas. [The kind override](charts/platform-api/values-kind-hpa.yaml) lets HPA manage the count from 2 to 8.
- **Scaling.** A 60% CPU target with a 50m request corresponds to an average of 30m per pod. Metrics Server supplies CPU usage. The API exposes separate HTTP counters at `/metrics`.
- **Isolation.** The API runs as UID 10001 with a read-only root filesystem, all Linux capabilities dropped and no mounted service account token. The [pod template](charts/platform-api/templates/deployment.yaml) supplies pod and node metadata via the Downward API.

## Run locally

Use PowerShell at the repository root with Python, Docker Desktop in Linux container mode, kind, kubectl and Helm. The API image uses Python 3.13. The commands below target the local `kind-forge-platform` context.

### 1. Run the API tests

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps/platform-api/requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest apps/platform-api/tests -q -p no:cacheprovider -o pythonpath=apps/platform-api
```

### 2. Create the lab and deploy the API

For a fresh lab, create the cluster once. If `kind get clusters` already lists `forge-platform`, skip creation.

```powershell
kind create cluster --name forge-platform --config ./infra/kind/cluster.yaml
```

The chart version is **0.3.0**. The baseline below uses the **0.2.0** tag. LAB06C deploys a separate image tag and keeps the same API version. The chart uses `imagePullPolicy: Never`, so load the image into kind before installing. The following configuration starts with two fixed replicas. If you already enabled HPA, keep the override from [LAB 05](docs/labs/05-cpu-autoscaling.md) on upgrades.

```powershell
$ctx = "kind-forge-platform"
kubectl --context $ctx get nodes
docker build -t forge-platform-api:0.2.0 ./apps/platform-api
kind load docker-image forge-platform-api:0.2.0 --name forge-platform
helm lint ./charts/platform-api
helm upgrade --install platform-api ./charts/platform-api --kube-context $ctx -n forge --create-namespace --wait --timeout 3m
kubectl --context $ctx -n forge get deployment,pods,svc
kubectl --context $ctx -n forge port-forward service/platform-api 8080:80
```

### 3. Verify the service

Open [Swagger UI](http://127.0.0.1:8080/docs) while the port-forward is active. In a second terminal at the repo root, verify readiness and the version. Run the two-replica check before starting a load test.

```powershell
Invoke-RestMethod http://127.0.0.1:8080/ready
Invoke-RestMethod http://127.0.0.1:8080/api/v1/platform
.\.venv\Scripts\python.exe ./scripts/verify_rollout_020.py
```

Expect `ready`, version `0.2.0` and environment `kubernetes`. The [verification script](scripts/verify_rollout_020.py) uses kubectl exec to check all six endpoints in both pods. Stop port forwarding with Ctrl+C. Continue to the [CPU autoscaling guide](docs/labs/05-cpu-autoscaling.md) for Metrics Server and load testing.

## Experiments and limits

| Experiment | Observation | Evidence |
|---|---|---|
| Pod replacement | The replacement reported 1/1 Ready at age six seconds. | [Lab notes in Polish](docs/ForgePlatform.md) |
| Manual scaling and rollback | Replica count increased from two to five. Helm revision 3 restored revision 1. | [Pod watch](docs/images/watch.png) · [Helm history](docs/images/lab04/result.png) |
| Rolling update | Two new replicas became ready. The client trace ended before it captured the new version. | [Rollout analysis](docs/labs/04-rolling-update.md) |
| CPU autoscaling | The replica count followed 2 → 4 → 3 → 2. | [Measurement report](docs/labs/05-results.md) |

The single worker limits this lab to pod-level recovery. The results do not establish worker failover or uninterrupted service during an update. A local kubelet certificate workaround is documented in LAB 05 and is disabled by default.

## API reference

| GET | Response |
|---|---|
| `/health` | Process health for startup and liveness |
| `/ready` | Readiness, including required Kubernetes metadata |
| `/api/v1/platform` | Platform name, version and environment |
| `/api/v1/runtime` | Pod, namespace and node identity |
| `/api/v1/templates` | Read-only catalog with a Python example and planned Java and .NET entries |
| `/metrics` | Per-process HTTP counters and API duration histograms in Prometheus text format |

The [latency and alert report](docs/labs/06c-results.md) connects these metrics to Grafana, Loki and Alertmanager. The [CI workflow](.github/workflows/ci.yml) checks the API histogram in each replica.
