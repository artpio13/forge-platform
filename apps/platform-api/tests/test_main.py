import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in ("FORGE_ENV", "POD_NAME", "POD_NAMESPACE", "NODE_NAME"):
        monkeypatch.delenv(key, raising=False)


def test_health():
    assert client.get("/health").json() == {"status": "ok", "service": "forge-platform-api"}


def test_platform():
    info = client.get("/api/v1/platform").json()
    assert (info["name"], info["version"], info["environment"]) == ("ForgePlatform", "0.2.0", "local")


def test_local():
    assert client.get("/ready").status_code == 200
    assert client.get("/api/v1/runtime").json()["pod_name"] is None


def test_incomplete_metadata(monkeypatch):
    monkeypatch.setenv("FORGE_ENV", "kubernetes")
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200


def test_downward_api(monkeypatch):
    for key, value in dict(FORGE_ENV="kubernetes", POD_NAME="api-1",
                           POD_NAMESPACE="forge", NODE_NAME="worker").items():
        monkeypatch.setenv(key, value)
    assert client.get("/ready").status_code == 200
    data = client.get("/api/v1/runtime").json()
    assert [data[k] for k in ("pod_name", "namespace", "node_name")] == ["api-1", "forge", "worker"]
    assert client.get("/api/v1/platform").json()["environment"] == "kubernetes"


def test_catalog():
    assert [item["status"] for item in client.get("/api/v1/templates").json()] == [
        "example", "planned", "planned"]


def test_metrics():
    client.get("/health")
    client.get("/unknown-123")
    result = client.get("/metrics")
    assert result.headers["content-type"].startswith("text/plain")
    assert 'forge_http_requests_total{route="/health",status="200"}' in result.text
    assert 'route="unmatched"' in result.text
    assert "/unknown-123" not in result.text
