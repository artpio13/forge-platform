from fastapi.testclient import TestClient

from app.main import app, registry

client = TestClient(app)
METRIC = "forge_http_request_duration_seconds"


def count(route):
    return registry.get_sample_value(METRIC + "_count", {"route": route}) or 0


def test_histogram_counts_requests_without_query_labels():
    route = "/api/v1/platform"
    before = count(route)
    for probe in ("lab06c-one", "lab06c-two"):
        assert client.get(route, params={"probe": probe}).status_code == 200
    assert count(route) == before + 2
    assert registry.get_sample_value(METRIC + "_sum", {"route": route}) > 0
    assert registry.get_sample_value(METRIC + "_bucket", {"route": route, "le": "+Inf"}) == count(route)
    body = client.get("/metrics").text
    assert "# TYPE " + METRIC + " histogram" in body
    assert "lab06c-one" not in body and "lab06c-two" not in body


def test_background_and_unmatched_paths_are_excluded():
    labels = {"route": "unmatched", "status": "404"}
    metric = "forge_http_requests_total"
    before = registry.get_sample_value(metric, labels) or 0
    for route in ["/health", "/ready", "/metrics", "/api/v1/lab06c-missing"]:
        client.get(route)
        assert count(route) == 0
    assert count("unmatched") == 0
    assert registry.get_sample_value(metric, labels) == before + 1
