# ForgePlatform • Lab 01 — odtworzenie poda i skalowanie

**30 grudnia 2026 · API 0.1.0 · kind · Helm · namespace `forge`**

Po usunięciu jednego poda ReplicaSet utworzył nowy. W kolejnym ćwiczeniu liczba replik wzrosła z dwóch do pięciu. W notatkach odnotowano też powrót do dwóch replik. Historia Helma pozwoli ustalić, czy wykonano rollback, czy kolejną aktualizację.

## 1. Stan początkowy

Klaster `forge-platform` miał dwa węzły Ready. Obie repliki działały na `forge-platform-worker`. Helm pokazywał wydanie `platform-api` w rewizji 1. Service typu ClusterIP kierował ruch z portu 80 na port kontenera 8000. Przez lokalny port 8080 sprawdzono /health i /api/v1/platform.

```powershell
$ctx = "kind-forge-platform"
kubectl --context $ctx cluster-info
kubectl --context $ctx get nodes -o wide
kubectl --context $ctx get pods -A
kubectl --context $ctx -n forge get all -o wide
```

![Deployment zwiększa rozmiar ReplicaSet z 0 do 2](images/deployment.png)

## 2. Kontrolowane usunięcie poda

W jednym terminalu obserwowałem zmiany, a w drugim usunąłem pojedynczy pod. Nazwa poniżej pochodzi z tego eksperymentu. Przy powtórce należy wybrać aktualny pod z listy.

```powershell
kubectl --context kind-forge-platform -n forge get pods -w
```

```powershell
kubectl --context kind-forge-platform -n forge delete pod platform-api-67dccc9cf4-cg96t
kubectl --context kind-forge-platform -n forge get events --sort-by=.metadata.creationTimestamp
```

| Pod | Obserwacja |
|---|---|
| cg96t | Przeszedł w stan Terminating, następnie Completed. |
| pbmmn | Pozostał gotowy. |
| ggv75 | Pojawił się jako Pending. W wieku 1 s działał z gotowością 0/1. W wieku 6 s osiągnął 1/1. |

![Kontroler ReplicaSet rejestruje utworzenie ggv75](images/replicaset.png)

Zmiana nazwy i zdarzenie SuccessfulCreate potwierdzają utworzenie nowego poda. Licznik restartów kontenera pozostał równy zero. Wiek 6 s opisuje nowy pod. Nie mierzy czasu niedostępności usługi. Do pomiaru dostępności potrzebny byłby ciągły test ruchu.

![Zdarzenia klastra i początkowe odmowy połączenia](images/events.png)

Sonda gotowości na /health chwilowo otrzymała connection refused. Późniejsze 1/1 wskazuje na udany start. W 0.2.0 startupProbe sprawdza /health przed uruchomieniem pozostałych sond. Warto po wdrożeniu sprawdzić, czy ostrzeżenia się powtarzają.

## 3. Skalowanie poziome z 2 do 5

![Obserwacja wymiany poda, a następnie trzech nowych replik](images/watch.png)

Każdy wiersz to aktualizacja stanu. Po odtworzeniu ggv75 pojawiają się trzy kolejne unikalne nazwy. Wszystkie osiągają 1/1. W scenariuszu z ręcznie ustawionym replicaCount=5 to operator wybiera liczbę replik, a kontrolery doprowadzają klaster do tego stanu. HPA dobierałby liczbę replik według metryk. Zrzut nie pokazuje działania HPA.

## 4. Powrót do dwóch replik

Notatki wskazują zmianę 5 → 2. Przed aktualizacją warto zachować wynik poniższych poleceń. W historii sprawdź kolumnę DESCRIPTION, a w Deployment liczbę READY.

```powershell
helm history platform-api --kube-context kind-forge-platform -n forge
kubectl --context kind-forge-platform -n forge get deployment platform-api
```

**Wniosek.** Eksperyment potwierdza odtworzenie pojedynczego poda. Obie początkowe repliki korzystały z tego samego workera, więc utrata węzła pozostaje oddzielnym scenariuszem do przetestowania.
