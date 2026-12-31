# ForgePlatform changelog

Each release tracks the platform configuration. The API image changes only when application code changes.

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
