# LAB 05 · CPU autoscaling on kind

**Goal** — Observe the CPU signal, the replica decision and the return to idle. The app image stays at 0.2.0. Chart 0.3.0 adds an optional autoscaler. No rebuild or Git tag is required.

The API's `/metrics` exposes HTTP counters. For this experiment Metrics Server supplies resource usage to Kubernetes. At a 50m CPU request per API container, a 60% target corresponds to a mean of 30m per pod. The 500m CPU limit has a different purpose. A short spike may be smoothed out.

## 1. Start from the tested code

Use PowerShell at the repo root. Start a branch from the verified tag with a clean working tree, then merge the package folders into the root. Preserve local chart customizations if any. This kit is based on the 0.2.0 chart.

```powershell
Set-Location E:\lab\forge-platform
git status --short
git switch -c feature/hpa-v0.3.0 v0.2.0
```

All subsequent commands assume the package has been extracted. Stop on any unexpected failure. Use the same terminal for variables.

```powershell
$ctx = "kind-forge-platform"
kubectl --context $ctx get nodes
kubectl --context $ctx get deployment -A | Select-String metrics-server
kubectl --context $ctx get apiservice v1beta1.metrics.k8s.io
helm history platform-api --kube-context $ctx -n forge
git diff -- charts/platform-api
```

If a provider already exists, inspect its logs and APIService conditions before installing anything. If the Deployment search returns nothing and the APIService is missing (NotFound), proceed. Record the current successful platform-api revision. The screenshot shows revision 5.

## 2. Install the metrics provider

```powershell
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/
helm repo update metrics-server
helm upgrade --install metrics-server metrics-server/metrics-server --version 3.14.0 --kube-context $ctx -n kube-system
kubectl --context $ctx -n kube-system rollout status deployment/metrics-server --timeout=120s
kubectl --context $ctx wait --for=condition=Available apiservice/v1beta1.metrics.k8s.io --timeout=120s
kubectl --context $ctx top nodes
kubectl --context $ctx -n forge top pods
```

Wait for the first samples if needed. The gate is numeric CPU and memory values for both API pods. If it fails, inspect the cause.

```powershell
kubectl --context $ctx -n kube-system logs deployment/metrics-server --tail=60
kubectl --context $ctx describe apiservice v1beta1.metrics.k8s.io
kubectl --context $ctx -n kube-system get pods -o wide
```

**Only for an isolated, disposable kind cluster with a confirmed kubelet x509 certificate verification error** — the optional file below disables verification of the kubelet serving certificate by Metrics Server. Avoid this on shared or cloud clusters. It does not fix image pull or network failures. Prefer trusted kubelet certificates where available.

```powershell
helm upgrade metrics-server metrics-server/metrics-server --version 3.14.0 --kube-context $ctx -n kube-system -f ./infra/metrics-server/kind-test-only.yaml --wait --timeout 2m
```

Repeat both top checks. To restore verification once trusted certificates are configured, upgrade the metrics-server release with --reset-values and without the override file.

## 3. Enable HPA

The default chart keeps two fixed replicas. With the override, the Deployment omits spec.replicas so upgrades do not impose a count on the HPA. On first handover the count may temporarily fall to one. Do this before generating traffic. The HPA minimum is two. Keep using the override on subsequent upgrades while autoscaling is desired.

```powershell
$chart = "./charts/platform-api"
$cfg = "$chart/values-kind-hpa.yaml"
helm lint $chart -f $cfg
helm template platform-api $chart -n forge -f $cfg
helm upgrade platform-api $chart --kube-context $ctx -n forge -f $cfg --wait --timeout 3m
kubectl --context $ctx -n forge get deployment platform-api
kubectl --context $ctx -n forge get hpa platform-api -w
```

Wait for two ready replicas and a numeric CPU target. If you see sustained unknown values, use kubectl describe hpa and check CPU requests. Leave the watch open. Ctrl+C only stops observation.

## 4. Measure in a second PowerShell terminal

```powershell
Set-Location E:\lab\forge-platform
.\.venv\Scripts\python.exe .\scripts\lab05.py --seconds 120 --rps 60
```

The Python launcher needs kubectl on PATH and permission to read the HPA and create, inspect, read logs from and remove its temporary pod in forge. It uses the previously loaded image, a fixed internal service, no API token in the pod, and a time limit. There is no port-forward or additional pip dependency. If the process is interrupted abruptly the pod has a deadline. Use the exact name printed in the report filename to check for a leftover pod.

The report forge-lab05-*.json records HPA readings about every ten seconds and a client summary with response count, errors, achieved rate and p95 latency in milliseconds. Failed requests include timeouts, HTTP errors and unexpected API versions. The target rate is an upper bound. The tool stops after the load phase. Keep watching HPA separately for the cooldown and record its final state. The 90-second scale-down stabilization window is not a deadline.

If CPU remains below target, check the achieved rate and test errors. After cooldown, try 80 or 100 requests per second for up to 180 seconds in this local lab. Reaching eight replicas is not a success criterion.

```powershell
kubectl --context kind-forge-platform -n forge describe hpa platform-api
kubectl --context kind-forge-platform -n forge get deployment platform-api
```

| Evidence to capture | Result |
|---|---|
| Idle CPU and ready replicas | Pending |
| Peak CPU, desired and actual replicas | Pending |
| Requests, failed checks and p95 | Pending |
| Time to return to two replicas | Pending |

## 5. Restore the prior configuration if desired

Check history first. Use the recorded pre-lab revision only if it matches the intended release. Rolling back platform-api removes its HPA and restores its previous chart. Metrics Server remains available to other workloads.

```powershell
helm history platform-api --kube-context kind-forge-platform -n forge
# Only if revision 5 is the verified pre-lab release
helm rollback platform-api 5 --kube-context kind-forge-platform -n forge --wait
```

[Metrics Server](https://github.com/kubernetes-sigs/metrics-server) · [Kubernetes HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
