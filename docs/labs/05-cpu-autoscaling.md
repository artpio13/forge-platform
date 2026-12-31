# LAB 05 · Reproduce CPU autoscaling on kind

[Measured results](05-results.md) · [Chart defaults](../../charts/platform-api/values.yaml) · [Python client](../../scripts/lab05_client.py)

**Question.** Does the API scale up under sustained traffic and return to two replicas after the traffic stops?

This guide assumes a local kind cluster running the API from the [README](../../README.md). Run PowerShell from the repository root. Start a new terminal if an existing port-forward is active. The chart and API versions are 0.3.0 and 0.2.0 respectively.

## 1. Check for an existing metrics provider

```powershell
$ctx = "kind-forge-platform"
kubectl --context $ctx get nodes
kubectl --context $ctx -n forge get deployment platform-api
helm history platform-api --kube-context $ctx -n forge
kubectl --context $ctx get deployment -A | Select-String metrics-server
kubectl --context $ctx get apiservice v1beta1.metrics.k8s.io
kubectl --context $ctx -n forge top pods
```

Record the current successful Helm revision for recovery. If both API pods have numeric CPU and memory values, continue to step 3. If the APIService is missing and no Metrics Server deployment exists, install the provider. If the provider already exists but is unhealthy, use the diagnostics below.

## 2. Install Metrics Server once

```powershell
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/
helm repo update metrics-server
helm upgrade --install metrics-server metrics-server/metrics-server --version 3.14.0 --kube-context $ctx -n kube-system
kubectl --context $ctx -n kube-system rollout status deployment/metrics-server --timeout=120s
kubectl --context $ctx wait --for=condition=Available apiservice/v1beta1.metrics.k8s.io --timeout=120s
kubectl --context $ctx top nodes
kubectl --context $ctx -n forge top pods
```

Allow the first readings to arrive. If the API is still unavailable, inspect the provider.

```powershell
kubectl --context $ctx -n kube-system logs deployment/metrics-server --tail=60
kubectl --context $ctx describe apiservice v1beta1.metrics.k8s.io
kubectl --context $ctx -n kube-system get pods -o wide
```

<details>
<summary>Local kind workaround for a confirmed kubelet x509 error</summary>

The original kubelet certificates lacked IP subject alternative names. Prefer trusted certificates that cover the node addresses. The [test-only values](../../infra/metrics-server/kind-test-only.yaml) disable kubelet certificate verification by Metrics Server. Use this workaround only on a disposable, isolated kind cluster, never on a shared or cloud cluster.

```powershell
helm upgrade metrics-server metrics-server/metrics-server --version 3.14.0 --kube-context $ctx -n kube-system -f ./infra/metrics-server/kind-test-only.yaml --wait --timeout 2m
```

Repeat both top checks. Once trusted certificates are configured, restore verification by upgrading this lab release with its default values. A manual patch to the live Deployment alone does not update Helm's saved values.

</details>

## 3. Enable the autoscaler

The API requests 50m CPU per pod. A target of 60% corresponds to a mean of 30m per pod. The 500m CPU limit serves a separate purpose. The HPA uses CPU measurements from Metrics Server independently of the HTTP counters at /metrics.

The [Deployment template](../../charts/platform-api/templates/deployment.yaml) omits `spec.replicas` when the HPA is enabled. During the initial handover the number of pods can briefly fall to one. Wait for the minimum of two ready pods before sending traffic. Keep using the override on future upgrades while autoscaling is desired.

```powershell
$chart = "./charts/platform-api"
$cfg = "$chart/values-kind-hpa.yaml"
helm lint $chart -f $cfg
helm template platform-api $chart -n forge -f $cfg
helm upgrade platform-api $chart --kube-context $ctx -n forge -f $cfg --wait --timeout 3m
kubectl --context $ctx -n forge get deployment platform-api
kubectl --context $ctx -n forge get hpa platform-api -w
```

Leave the watch open. Wait for a numeric CPU target. If the value stays unknown, inspect the HPA conditions and check the CPU requests.

## 4. Generate traffic from a second terminal

```powershell
.\.venv\Scripts\python.exe .\scripts\lab05.py --seconds 120 --rps 60
```

The [launcher](../../scripts/lab05.py) uses kubectl to inspect the HPA and create a temporary pod in the forge namespace. The pod runs a Python client against a fixed in-cluster address, using the existing API image. It has a time limit and no mounted service account token. The launcher collects its logs and removes the pod.

The report `forge-lab05-*.json` includes HPA observations, the achieved rate, failed checks and p95 latency. A timeout, an HTTP failure or the wrong API version counts as a failed check. The target rate is an upper bound. The client stops recording at the end of the load phase.

## 5. Capture scale-down

Keep the HPA watch open after the client exits. When the deployment returns to two replicas, run the following in the second terminal.

```powershell
kubectl --context kind-forge-platform -n forge describe hpa platform-api
kubectl --context kind-forge-platform -n forge get deployment platform-api
```

Compare the controller events with the [recorded run](05-results.md). The reference run showed 2 → 4 → 3 → 2 replicas. Timing and the peak count depend on the machine. The 90-second stabilization window retains recent recommendations, so lower CPU readings can coexist with four replicas.

If there is no scale-out, inspect the achieved rate, failures, workload CPU and HPA conditions before changing the test. Stop the watch with Ctrl+C.

## 6. Return to fixed replicas if needed

To disable HPA on this lab's chart, use the same release with the fixed replica settings. The Metrics Server deployment remains available. For a rollback to an older chart, first confirm the intended revision in Helm history.

```powershell
helm upgrade platform-api ./charts/platform-api --kube-context kind-forge-platform -n forge --set autoscaling.enabled=false --set replicaCount=2 --wait --timeout 3m
kubectl --context kind-forge-platform -n forge get deployment platform-api
```

[Metrics Server](https://github.com/kubernetes-sigs/metrics-server) · [Kubernetes HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
