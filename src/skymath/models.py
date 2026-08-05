"""Pydantic request and response schemas. Every response uses a named model."""

from __future__ import annotations

import re
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator

from .ephemeris import HOUSE_SYSTEMS

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}$")


def _validate_date(value: str) -> str:
    if not _DATE_RE.match(value):
        raise ValueError("date must be formatted as YYYY-MM-DD")
    year, month, day = (int(p) for p in value.split("-"))
    if not (1 <= month <= 12 and 1 <= day <= 31):
        raise ValueError("date has an out-of-range month or day")
    return value


def _validate_time(value: str | None) -> str | None:
    if value is None:
        return None
    if not _TIME_RE.match(value):
        raise ValueError("time must be formatted as HH:MM")
    hour, minute = (int(p) for p in value.split(":"))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("time has an out-of-range hour or minute")
    return value


class Engine(BaseModel):
    name: str
    version: str
    ephemeris: str


class BirthData(BaseModel):
    """A birth (or event) moment and location."""

    date: str = Field(..., examples=["2000-01-01"])
    time: str | None = Field(None, examples=["12:00"])
    tz: str = Field(..., examples=["UTC"], description="IANA time-zone name")
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    house_system: str = Field("placidus")

    @field_validator("date")
    @classmethod
    def _check_date(cls, value: str) -> str:
        return _validate_date(value)

    @field_validator("time")
    @classmethod
    def _check_time(cls, value: str | None) -> str | None:
        return _validate_time(value)

    @field_validator("tz")
    @classmethod
    def _check_tz(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown IANA time zone: {value!r}") from exc
        return value

    @field_validator("house_system")
    @classmethod
    def _check_house_system(cls, value: str) -> str:
        key = value.lower()
        if key not in HOUSE_SYSTEMS:
            allowed = ", ".join(sorted(HOUSE_SYSTEMS))
            raise ValueError(f"unsupported house_system; choose one of: {allowed}")
        return key


class PlanetPosition(BaseModel):
    name: str
    longitude: float = Field(..., description="Tropical ecliptic longitude in degrees")
    sign: str
    degree: float = Field(..., description="Degrees within the zodiac sign")
    retrograde: bool
    speed: float = Field(..., description="Longitude speed in degrees/day")
    house: int | None = Field(None, ge=1, le=12)


class Houses(BaseModel):
    cusps: list[float] = Field(..., min_length=12, max_length=12)
    ascendant: float
    midheaven: float


class NatalAspect(BaseModel):
    a: str
    b: str
    type: str
    angle: float
    orb: float
    applying: bool | None = None


class TransitAspect(BaseModel):
    transiting: str
    natal: str
    type: str
    angle: float
    orb: float
    applying: bool | None = None


class SynastryAspect(BaseModel):
    a: str
    b: str
    type: str
    angle: float
    orb: float
    applying: bool | None = None


class ChartRequest(BirthData):
    pass


class ChartResponse(BaseModel):
    engine: Engine
    planets: list[PlanetPosition]
    houses: Houses | None = None
    aspects: list[NatalAspect]


class TransitRequest(BaseModel):
    natal: BirthData
    date: str = Field(..., examples=["2026-07-20"])
    # ``from`` is a Python keyword; accept it via a pre-validator and expose it as ``from_``.
    from_: str | None = Field(None, examples=["2026-07-01"])
    to: str | None = Field(None, examples=["2026-07-07"])

    @model_validator(mode="before")
    @classmethod
    def _map_from_keyword(cls, data: Any) -> Any:
        if isinstance(data, dict) and "from" in data:
            data = dict(data)
            data["from_"] = data.pop("from")
        return data

    @field_validator("date", "from_", "to")
    @classmethod
    def _check_dates(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_date(value)


class TransitDay(BaseModel):
    date: str
    transiting: list[PlanetPosition]
    aspects: list[TransitAspect]


class TransitResponse(BaseModel):
    engine: Engine
    days: list[TransitDay]


class SynastryRequest(BaseModel):
    a: BirthData
    b: BirthData


class SynastryResponse(BaseModel):
    engine: Engine
    aspects: list[SynastryAspect]


class MoonResponse(BaseModel):
    engine: Engine
    date: str
    phase: str
    illumination: float
    sign: str
    longitude: float


class SkyBody(BaseModel):
    name: str
    longitude: float = Field(..., description="Tropical ecliptic longitude in degrees")


class SkyDay(BaseModel):
    """One civil day's real-sky facts at 12:00 UT — everything a per-day caller needs in one
    read: moon phase + illumination, geocentric Moon distance, and body longitudes."""

    date: str
    moon_distance_km: float = Field(..., description="Geocentric Moon distance, kilometres")
    phase: str = Field(..., description="Moon phase name, e.g. 'Waxing Gibbous'")
    illumination: float = Field(..., description="Lit fraction of the lunar disc, 0..1")
    bodies: list[SkyBody] = Field(..., description="Classical body set at 12:00 UT")


class EclipseEvent(BaseModel):
    kind: str = Field(..., description="'solar' or 'lunar'")
    type: str = Field(
        ...,
        description=(
            "Solar: total | annular | partial | hybrid. Lunar: total | partial | penumbral."
        ),
    )
    date: str = Field(..., description="UTC civil date of the eclipse maximum")
    max_utc: str = Field(..., description="Instant of maximum eclipse, ISO-8601 UTC, minute")
    magnitude: float = Field(
        ...,
        description=(
            "Solar: fraction of the solar diameter covered at maximum. Lunar: umbral "
            "magnitude (penumbral magnitude for penumbral eclipses)."
        ),
    )


class SkyEventsResponse(BaseModel):
    engine: Engine
    start: str
    days: list[SkyDay]
    eclipses: list[EclipseEvent]


class HealthResponse(BaseModel):
    status: str
