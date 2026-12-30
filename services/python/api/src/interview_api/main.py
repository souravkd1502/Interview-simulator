"""FastAPI entry point for the Interview Simulator."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from common.logging import configure, get_logger, shutdown
from fastapi import FastAPI
from pydantic import BaseModel

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure(Path(__file__).resolve().parents[1] / "config" / "logger.yaml")
    try:
        yield
    finally:
        shutdown()


app = FastAPI(
    title="Interview Simulator API",
    description=(
        "The Interview Simulator API supports interview practice and skill assessments. "
        "Use the health endpoint to check that the API can respond to requests."
    ),
    version="0.1.0",
    lifespan=lifespan,
)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


@app.get(
    "/health",
    tags=["Health"],
    summary="Check API liveness",
    response_description="The API is running and responding to requests.",
)
async def health() -> HealthResponse:
    """Check that the API can respond independently of the database and other services."""
    logger.info("Health check passed")
    return HealthResponse()
