from fastapi import FastAPI
from pydantic import BaseModel

SERVICE_NAME = "forge-platform-api"
SERVICE_VERSION = "0.1.0"


app = FastAPI(
    title="ForgePlatform API",
    description="Secure Internal Developer Platform",
    version=SERVICE_VERSION,
    docs_url="/docs",
    redoc_url=None
)


class HealthResponse(BaseModel):
    status: str
    service: str


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"]
)
def health_check():
    return HealthResponse(
        status="ok",
        service=SERVICE_NAME
    )


@app.get(
    "/api/v1/platform",
    tags=["Platform"]
)
def platform_info():
    return {
        "name": "ForgePlatform",
        "version": SERVICE_VERSION,
        "environment": "local",
        "description": "Secure Internal Developer Platform"
    }