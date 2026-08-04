"""FastAPI application exposing the skymath computation endpoints."""

from __future__ import annotations

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from . import __version__
from .models import (
    ChartRequest,
    ChartResponse,
    HealthResponse,
    MoonResponse,
    SkyEventsResponse,
    SynastryRequest,
    SynastryResponse,
    TransitRequest,
    TransitResponse,
)
from .service import (
    build_chart,
    build_moon,
    build_sky_events,
    build_synastry,
    build_transits,
)

app = FastAPI(
    title="skymath",
    version=__version__,
    description=(
        "Open-source astrology computation microservice. Tropical zodiac, Placidus "
        "houses by default, Swiss Ephemeris in Moshier (data-file-free) mode."
    ),
)


@app.exception_handler(ValueError)
async def _value_error_handler(_request: Request, exc: ValueError) -> JSONResponse:
    """Surface domain validation errors (e.g. bad date range) as 422 responses."""

    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/health", response_model=HealthResponse, tags=["meta"], operation_id="get_health")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post(
    "/v1/chart",
    response_model=ChartResponse,
    tags=["chart"],
    operation_id="post_chart",
)
def post_chart(request: ChartRequest) -> ChartResponse:
    return build_chart(request)


@app.post(
    "/v1/transits",
    response_model=TransitResponse,
    tags=["transits"],
    operation_id="post_transits",
)
def post_transits(request: TransitRequest) -> TransitResponse:
    return build_transits(request.natal, request.date, request.from_, request.to)


@app.post(
    "/v1/synastry",
    response_model=SynastryResponse,
    tags=["synastry"],
    operation_id="post_synastry",
)
def post_synastry(request: SynastryRequest) -> SynastryResponse:
    return build_synastry(request.a, request.b)


@app.get(
    "/v1/moon",
    response_model=MoonResponse,
    tags=["moon"],
    operation_id="get_moon",
)
def get_moon(
    date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$", examples=["2026-07-20"]),
) -> MoonResponse:
    return build_moon(date)


@app.get(
    "/v1/sky-events",
    response_model=SkyEventsResponse,
    tags=["moon"],
    operation_id="get_sky_events",
)
def get_sky_events(
    start: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$", examples=["2026-08-01"]),
    days: int = Query(31, ge=1, examples=[31]),
) -> SkyEventsResponse:
    return build_sky_events(start, days)
