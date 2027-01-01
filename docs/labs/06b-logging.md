# LAB06B · Trace a request from FastAPI to Grafana

A single Alloy collector reads Kubernetes pod logs through the API. It discovers pods in forge with the platform-api instance label and keeps the api container. Its Role allows reading pod logs across forge, so the selector is a collection filter, not an authorization boundary. Alloy sends logs to one Loki instance. The existing obs-grafana sidecar provisions Forge Loki from a labeled ConfigMap.

Use only the isolated kind lab. Loki has no authentication and is reachable inside the cluster. Keep port forwards on localhost. Pod replacement discards emptyDir data. Retention is set to 24 hours with asynchronous cleanup. Keep secrets out of request URLs and logs.

See the [recorded results and dashboard verification](06b-results.md) for a successful request and an intentional HTTP 404.

## Deploy from the project root

Use the existing observability branch with the LAB06A stack running. Verify no existing Helm release uses the name forge-logs.

```powershell
$ctx = "kind-forge-platform"
helm --kube-context $ctx list -n monitoring
kubectl --context $ctx -n forge get pods -l app.kubernetes.io/instance=platform-api
helm upgrade --install forge-logs ./infra/logging --kube-context $ctx -n monitoring --dry-run=server --hide-secret
helm upgrade --install forge-logs ./infra/logging --kube-context $ctx -n monitoring --wait --timeout 8m
kubectl --context $ctx -n monitoring get pods
```

Leave each port forward running in a separate terminal. Reuse an existing Grafana tunnel if available.

```powershell
kubectl --context kind-forge-platform -n monitoring port-forward service/forge-loki 3100:3100
```

```powershell
kubectl --context kind-forge-platform -n forge port-forward service/platform-api 18080:80
```

```powershell
kubectl --context kind-forge-platform -n monitoring port-forward service/obs-grafana 3000:80
```

Run the check in the original terminal. It sends a single GET with a random probe ID and looks for that ID in Loki for about 72 seconds.

```powershell
.\.venv\Scripts\python.exe .\scripts\lab06b.py
```

Open [Grafana Explore](http://127.0.0.1:3000/explore), select **Forge Loki**, choose Code and paste the query printed by the script. Set the time range to the last 15 minutes. Capture the matching pod name and line, checking for sensitive data before publishing. The probe passes independently of Grafana, so verify this UI step separately.

To repeat the 200 and 404 check, follow the [paired request test](06b-results.md#repeat-the-paired-request-test).

## Explore LogQL

All API logs by pod, including probes and scrapes

```logql
{namespace="forge",app="platform-api",container="api"}
```

Platform access logs excluding background traffic

```logql
{namespace="forge",app="platform-api"} |= "GET /api/v1/platform"
```

Uvicorn client and server errors. An empty result is expected without matching errors.

```logql
{namespace="forge",app="platform-api"} |~ `HTTP/[0-9.]+" [45][0-9]{2} `
```

Platform log entries per pod over five minutes

```logql
sum by (pod) (count_over_time({namespace="forge",app="platform-api"} |= "GET /api/v1/platform" [5m]))
```

## Diagnosis

```powershell
kubectl --context kind-forge-platform -n monitoring logs deployment/forge-alloy --tail=40
kubectl --context kind-forge-platform -n monitoring logs deployment/forge-loki --tail=40
kubectl --context kind-forge-platform -n monitoring logs deployment/obs-grafana -c grafana-sc-datasources --tail=30
kubectl --context kind-forge-platform -n forge logs -l app.kubernetes.io/instance=platform-api -c api --since=5m --tail=-1 | Select-String 'lab06b-'
```

If the marker is missing at the source, check Uvicorn access logging and the API tunnel. If present there but missing in Loki, inspect Alloy discovery, RBAC and write errors. If the script passes but Explore has no source, inspect the Grafana sidecar.

## Optional cleanup

Removing this release discards local Loki data. The separate obs release remains installed.

```powershell
helm --kube-context kind-forge-platform uninstall forge-logs -n monitoring
```
