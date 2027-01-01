import os
import socket
from time import perf_counter

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest
from pydantic import BaseModel

SERVICE_NAME = "forge-platform-api"
SERVICE_VERSION = "0.2.0"
app = FastAPI(title="ForgePlatform API", version=SERVICE_VERSION,
              description="Secure Internal Developer Platform", redoc_url=None)
registry = CollectorRegistry()
requests_total = Counter("forge_http_requests", "Completed HTTP requests excluding metrics",
                         ["route", "status"], registry=registry)
duration = Histogram(
    "forge_http_request_duration_seconds",
    "Seconds from middleware entry to response headers or an exception.",
    ["route"],
    buckets=(.00025, .0005, .001, .002, .003, .005, .0075, .01, .015, .025,
             .05, .075, .1, .15, .25, .5, 1, 2.5, 5, 10),
    registry=registry,
)


class HealthResponse(BaseModel):
    status: str
    service: str


@app.middleware("http")
async def count_requests(request: Request, call_next):
    started = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        elapsed = perf_counter() - started
        # Keep unknown paths in one bucket to bound label cardinality.
        route = getattr(request.scope.get("route"), "path", "unmatched")
        if route != "/metrics":
            requests_total.labels(route, str(status)).inc()
            if route.startswith("/api/"):
                duration.labels(route).observe(elapsed)


@app.get("/health", tags=["Health"])
def health_check() -> HealthResponse:
    return HealthResponse(status="ok", service=SERVICE_NAME)


@app.get("/ready", tags=["Health"])
def ready(response: Response):
    if os.getenv("FORGE_ENV") == "kubernetes":
        if not all(os.getenv(k) for k in ("POD_NAME", "POD_NAMESPACE", "NODE_NAME")):
            response.status_code = 503
            return {"status": "not_ready"}
    return {"status": "ready"}


@app.get("/api/v1/platform", tags=["Platform"])
def platform_info():
    return {"name": "ForgePlatform", "version": SERVICE_VERSION,
            "environment": os.getenv("FORGE_ENV", "local"), "description": app.description}


@app.get("/api/v1/runtime", tags=["Platform"])
def runtime():
    return {"service": SERVICE_NAME, "version": SERVICE_VERSION,
            "environment": os.getenv("FORGE_ENV", "local"), "hostname": socket.gethostname(),
            "pod_name": os.getenv("POD_NAME"), "namespace": os.getenv("POD_NAMESPACE"),
            "node_name": os.getenv("NODE_NAME")}


@app.get("/api/v1/templates", tags=["Platform"])
def templates():
    return [{"id": "python-fastapi", "status": "example", "path": "apps/platform-api"},
            {"id": "java-spring-boot", "status": "planned"},
            {"id": "dotnet-aspnet-core", "status": "planned"}]


@app.get("/metrics", response_class=Response, tags=["Observability"])
def metrics():
    return Response(generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST})
