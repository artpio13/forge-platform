# LAB07 · Test a pull request in a disposable Kubernetes cluster

An API test can pass even when a Service selects the wrong pods. [Forge CI](../../.github/workflows/ci.yml) checks the API, renders the charts and then starts a fresh kind cluster to test traffic through Kubernetes. The existing lab on your workstation stays separate.

[First run results](07-results.md) · [Run metadata](../evidence/lab07/run-1.json)

## What runs on GitHub

Open a pull request into `master`. A push to that PR runs the checks again. A push to `master` tests the resulting commit, and a manual run is available once the workflow is on the default branch. The first push to a feature branch alone does not trigger this workflow.

| Job | What it checks | What a failure tells you |
| --- | --- | --- |
| **API and Helm** | Python 3.13 dependencies, API tests, Helm lint, rendered resources and negative tests | Fix the application or the declared configuration before building an image. |
| **Docker and kind** | Image user, rollout, pod identity, metrics and a request through the Service | Inspect the failing step to separate image, workload and routing problems. |

The second job depends on the first. Each job runs on a GitHub-hosted Ubuntu runner. The workflow grants read access to repository contents, pins actions to commit IDs and disables persisted checkout credentials. It uses no deployment secrets, publishes no images and creates no release.

## Run the first job locally

Use PowerShell at the repository root with Python 3.13 and Helm on PATH. The commands below use the existing virtual environment. The [CI requirements](../../scripts/ci/requirements.txt) include the existing API test dependencies and PyYAML. They leave the application image dependencies unchanged.

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install -r scripts/ci/requirements.txt
& $python -m pip check
Push-Location apps/platform-api
try {
    & $python -m pytest -q tests
} finally {
    Pop-Location
}
helm lint --strict charts/platform-api
helm lint --strict charts/platform-api -f charts/platform-api/values-kind-hpa.yaml
helm lint --strict infra/logging -n monitoring
& $python -m unittest discover -s scripts/ci -v
```

Check each exit code before continuing. Helm lint can log the logging chart's release-name guard. The [manifest tests](../../scripts/ci/test_manifests.py) also render the chart with its required name `forge-logs` in namespace `monitoring`. A render failure fails the job.

### What the manifest tests protect

- **Replica ownership.** The default Deployment specifies two replicas. With the HPA override, the Deployment omits the count and the autoscaler targets 60% CPU across 2–8 replicas.
- **Pod permissions.** API and Loki pods disable the automatic service account token. Alloy uses its own account to read pods and logs in `forge`. The tests check the Role and RoleBinding, pod identity, seccomp and container restrictions.
- **Traffic and telemetry.** The Service must select the API pods. The tests check probe paths, resource settings, PodMonitor selection, three Grafana dashboards and the four expected alert names.

To see an unsafe change get rejected, run one test from the repository root.

```powershell
& $python -m unittest discover -s scripts/ci -k unsafe -v
```

The test mutates copies of the rendered pod in memory. An `OK` result means the policy rejected all six cases, including a root user override and a writable root filesystem. Nothing is applied to a cluster.

### Windows with Python 3.15

The local Windows run used Python 3.15.3 and Helm 4.3.3. pip downloaded PyYAML 6.0.3 as source and the optional C extension required Microsoft Visual C++. If you see that build error, use the pure Python implementation in the project virtual environment. This keeps the pinned version and restores the previous environment setting after installation.

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$previous = $env:PYYAML_FORCE_LIBYAML
try {
    $env:PYYAML_FORCE_LIBYAML = "0"
    & $python -m pip install --no-cache-dir --no-binary=PyYAML "PyYAML==6.0.3"
    if ($LASTEXITCODE -ne 0) { throw "PyYAML installation failed" }
} finally {
    $env:PYYAML_FORCE_LIBYAML = $previous
}
& $python -m pip install -r scripts/ci/requirements.txt
& $python -c "import yaml; print(yaml.__version__, yaml.__with_libyaml__)"
& $python -m unittest discover -s scripts/ci -v
```

The Windows run printed `6.0.3 False` and passed all seven manifest tests. Here `False` means the optional extension is disabled. A successful `pip check` alone cannot confirm that `import yaml` works.

## Follow one image through the second job

1. Docker builds `forge-platform-api:ci-<sha>` from the checked-out revision. The job checks the image user before cluster creation. On a pull request, the tested SHA can represent GitHub's test merge.
2. kind creates a single-node cluster with a run-specific name, a pinned Kubernetes node image and a temporary kubeconfig. Helm installs the default chart into `forge` after kind loads the image. The chart uses `imagePullPolicy: Never`.
3. [The rollout verifier](../../scripts/verify_rollout_020.py) checks exactly two ready pods. In each pod it checks the requested image, health, readiness, platform, runtime identity, template catalog and metrics. The LAB06C histogram must record a platform request on that same replica.
4. [The Service probe](../../scripts/ci/service.py) runs inside one pod and requests `http://platform-api:80/api/v1/platform`. It checks HTTP 200, platform name, API version and Kubernetes environment. This extra request exercises DNS and routing. A single response cannot prove that traffic is evenly balanced.
5. The job writes the tested revision and image to the run summary after successful probes. It attempts cluster deletion even if setup or a later step fails.

The image tag identifies a build. The API still reports version `0.2.0`. The CI cluster uses fixed replicas and omits the monitoring stack. The manifest tests check structure and names. Actual HPA scaling and alert delivery to Alertmanager have separate exercises in [LAB05](05-results.md) and [LAB06C](06c-latency-alerts.md).

## Read a failed run

| Symptom | First place to check |
| --- | --- |
| Chart or policy test fails | Read the test name and assertion. Render the relevant chart with the same values and namespace. |
| `ErrImageNeverPull` | Compare the build tag, the image loaded into kind and the Helm value for `image.tag`. |
| Rollout timeout | Open **Inspect failed rollout** and review the pod states, then inspect the preceding Helm output. |
| Per-pod probe fails | Check the named replica, its metadata and the counter or histogram assertion. |
| Both replicas pass but the Service probe fails | Check the Service selector, named port, endpoints and cluster DNS. |

For each new revision, check both job results and compare the image tag in the summary with the tested SHA. The workflow reports status. Requiring a passing check before merge is a separate repository setting.
