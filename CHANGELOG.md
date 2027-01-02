# ForgePlatform changelog

Each release tracks the platform configuration. The API image changes only when application code changes.

## Unreleased · Continuous integration

- Added [pull request checks](docs/labs/07-continuous-integration.md) for the API, both Helm charts, pod permissions and observability resources.
- Added a disposable kind deployment that checks both replicas and the Kubernetes Service using the image built for the tested commit.
- Extended the LAB04 verifier with optional context, image and histogram checks. The existing local command keeps its defaults.
- [Recorded the first CI run](docs/labs/07-results.md) and documented the Windows PyYAML installation workaround.

## v0.4.0 · Observability and alerting

- Added Prometheus scrape monitoring, Grafana panels and rules for missing scrapes and insufficient replicas.
- Collected API access logs with Alloy and Loki. [Verified the request lookup](docs/labs/06b-results.md) with a probe ID.
- Added a server-side duration histogram, p95 and unmatched 404 warnings, and a [repeatable drill](docs/labs/06c-latency-alerts.md) for the local kind cluster.
- [Recorded 16 intentional 404s](docs/labs/06c-results.md), observed the warning in Alertmanager and verified HTTP 200 after recovery.

## v0.3.0 · CPU autoscaling

- Enabled optional HPA in the Helm chart. The kind override sets a target of 60% of requested CPU and allows 2–8 replicas.
- Added a bounded Python load test with a JSON report. The API image remains at 0.2.0.
- Documented the Metrics Server certificate issue and the local-only workaround.
- [Results recorded after tagging](docs/labs/05-results.md) include all scaling decisions and the final two ready replicas.

## v0.2.0 · Runtime visibility

- Added readiness, runtime metadata, a read-only service catalog and Prometheus counters.
- Added a startup probe and a rolling update strategy with one extra pod and zero planned unavailable replicas.
- Extended test coverage to seven checks and added a [per-pod smoke test](scripts/verify_rollout_020.py).

## v0.1.0 · First deployment

- Packaged the FastAPI health and platform endpoints in a non-root Docker image.
- Deployed two replicas behind a ClusterIP service using Helm on kind.
- Tested pod replacement, manual scaling and Helm rollback.
