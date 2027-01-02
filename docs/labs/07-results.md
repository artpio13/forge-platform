# LAB07 · Can a pull request deploy to a fresh cluster?

**Yes. On 2 January 2027, [Forge CI run #1](https://github.com/artpio13/forge-platform/actions/runs/53295041257) finished in 90 seconds.** Both API replicas passed six endpoint checks each. A request to `/api/v1/platform` through the Kubernetes Service returned HTTP 200. The runner then deleted the cluster.

[Pull request #2](https://github.com/artpio13/forge-platform/pull/2) · [Workflow at the time of the run](https://github.com/artpio13/forge-platform/blob/7cf1f9b57c76039748d5b404123689e51636b396/.github/workflows/ci.yml) · [Run metadata](../evidence/lab07/run-1.json) · [Repeat the exercise](07-continuous-integration.md)

![GitHub Actions shows both jobs passing and the smoke test summary with the tested image, two replicas and HTTP 200](../images/lab07/forge-ci-run-1.webp)

## Where did the 90 seconds go?

| Phase | Time (UTC) | Duration |
| --- | --- | ---: |
| Run start to first job | 12:06:57–12:07:01 | 4 s |
| [API and Helm](https://github.com/artpio13/forge-platform/actions/runs/53295041257/job/165047826203) | 12:07:01–12:07:13 | 12 s |
| Between jobs | 12:07:13–12:07:16 | 3 s |
| [Docker and kind](https://github.com/artpio13/forge-platform/actions/runs/53295041257/job/165047921642) | 12:07:16–12:08:27 | 71 s |

Cluster creation took **38 seconds**, the longest step in this run. Building the image and checking its configured user took 9 seconds. Loading the image and deploying with Helm took 8 seconds, verification took 2 seconds and deletion took 5 seconds. These steps are part of the 71-second job. The remaining time includes runner setup and tool checks.

The [JSON snapshot](../evidence/lab07/run-1.json) contains selected GitHub API fields and durations calculated from timestamps for attempt 1. It omits setup and checkout steps from the step lists. The run summary above preserves the application checks.

## Which revision ran?

GitHub tested the proposed merge of the feature branch into `master`. The two commits have different histories but the same file tree in this run.

| Reference | Revision |
| --- | --- |
| Base, tagged v0.4.0 | `5d2ec5b` |
| Feature branch at the start of the run | `7cf1f9b` |
| Test merge used by the runner | `ea41f83` |
| Image loaded into kind | `forge-platform-api:ci-ea41f8387208963e823d769b8443df1b0b2a2cf3` |

The [pull request event](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request) supplied the test merge SHA. The image stayed on the runner and in the temporary cluster.

## What did we verify?

1. **Before deployment.** The workflow ran API tests, linted the API chart with fixed replicas and HPA values, linted the logging chart and checked rendered manifests. The local baseline passed nine API tests and seven manifest tests. One manifest test rejected six unsafe changes in memory.
2. **Inside each replica.** The [rollout verifier](../../scripts/verify_rollout_020.py) checked the expected image and readiness, then queried health, readiness, platform info, runtime metadata, templates and metrics. The histogram check used a sample from the same pod as the platform request.
3. **Through the Service.** A [separate probe](../../scripts/ci/service.py) requested the platform endpoint by Service name from inside a pod. This exercised DNS and routing. A single response cannot establish how requests are distributed across replicas.
4. **Cleanup.** The diagnostic step for failed rollouts was skipped. The deletion step succeeded for `forge-ci-53295041257-1`.

This was a single-node integration test with two fixed replicas. It did not publish an image, deploy to production or change the workstation cluster. See the separate [autoscaling](05-results.md) and [alert recovery](06c-results.md) experiments for load and monitoring evidence.
