# ForgePlatform API na kind

Uruchom PowerShell w katalogu głównym repozytorium. Wymagane są działający Docker Desktop, klaster kind forge-platform, kubectl oraz Helm. Aplikacja musi zawierać app/main.py z obiektem app i requirements.txt z fastapi oraz uvicorn. Python 3.13 w obrazie działa niezależnie od środowiska Windows. Jeśli requirements.txt zawiera pytest i httpx, one także trafią do obrazu.

## Wdrożenie

Wykonuj polecenia po kolei. Po błędzie zatrzymaj się i sprawdź komunikat.

```powershell
kubectl --context kind-forge-platform get nodes
helm lint ./charts/platform-api
helm template platform-api ./charts/platform-api --namespace forge
docker build -t forge-platform-api:0.1.0 ./apps/platform-api
kind load docker-image forge-platform-api:0.1.0 --name forge-platform
helm upgrade --install platform-api ./charts/platform-api --kube-context kind-forge-platform --namespace forge --create-namespace --wait --timeout 3m
kubectl --context kind-forge-platform -n forge get deploy,pods,svc -o wide
kubectl --context kind-forge-platform -n forge get endpointslices
kubectl --context kind-forge-platform -n forge port-forward service/platform-api 8080:80
```

W drugim terminalu sprawdź wyniki. Oczekuj statusu ok i nazwy ForgePlatform.

```powershell
Invoke-RestMethod http://127.0.0.1:8080/health
Invoke-RestMethod http://127.0.0.1:8080/api/v1/platform
```

Deployment utrzymuje dwie repliki. Service wskazuje pody przez etykietę instancji i mapuje port 80 na port http (8000). Port-forward wybiera jeden pod. Aby zobaczyć oba gotowe adresy, sprawdź EndpointSlice. Ctrl+C kończy przekierowanie i pozostawia wdrożenie w klastrze.

## Diagnostyka

```powershell
kubectl --context kind-forge-platform -n forge describe pods -l app.kubernetes.io/instance=platform-api
kubectl --context kind-forge-platform -n forge logs deployment/platform-api --tail=50
helm history platform-api --kube-context kind-forge-platform -n forge
```

- ErrImageNeverPull oznacza brak lokalnego obrazu o wskazanym tagu na węźle. Porównaj tag z values.yaml i ponów kind load.
- Jeśli port 8080 jest zajęty, użyj 8081:80 i zmień adres testu.
- Przy zmianie kodu nadaj obrazowi kolejny tag w docker build, kind load i values.yaml. Powtórz helm upgrade. Ten sam tag może pozostawić stare pody.
- Dwie repliki na jednym workerze pozwalają ćwiczyć wymianę podów. Awaria workera może zatrzymać obie.
- Aby usunąć tylko to wydanie, wykonaj poniższą komendę. Namespace i klaster pozostaną.

```powershell
helm uninstall platform-api --kube-context kind-forge-platform -n forge
```
