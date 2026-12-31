from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_check():
    response = client.get("/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok",
        "service": "forge-platform-api"
    }


def test_platform_info():
    response = client.get("/api/v1/platform")

    assert response.status_code == 200

    data = response.json()

    assert data["name"] == "ForgePlatform"
    assert data["version"] == "0.1.0"
    assert data["environment"] == "local"