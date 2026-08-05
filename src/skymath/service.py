"""Application service layer: turns validated requests into computed responses."""

from __future__ import annotations

from datetime import date as date_cls
from datetime import timedelta

from . import __version__, ephemeris
from .models import (
    BirthData,
    ChartResponse,
    Engine,
    MoonResponse,
    SkyEventsResponse,
    SynastryResponse,
    TransitDay,
    TransitResponse,
)

_MAX_RANGE_DAYS = 366


def _engine() -> Engine:
    return Engine(name="skymath", version=__version__, ephemeris=ephemeris.EPHEMERIS)


def _natal_bodies(birth: BirthData) -> tuple[list[dict], dict | None]:
    """Compute natal bodies and (when a time is present) houses for a birth object."""

    jd, has_time = ephemeris.to_julian_ut(birth.date, birth.time, birth.tz)
    houses: dict | None = None
    cusps: list[float] | None = None
    if has_time:
        houses = ephemeris.compute_houses(jd, birth.lat, birth.lon, birth.house_system)
        cusps = houses["cusps"]
    bodies = ephemeris.compute_planets(jd, cusps)
    return bodies, houses


def build_chart(birth: BirthData) -> ChartResponse:
    bodies, houses = _natal_bodies(birth)
    aspects = ephemeris.natal_aspects(bodies, ephemeris.DEFAULT_ORBS)
    return ChartResponse(
        engine=_engine(),
        planets=bodies,
        houses=houses,
        aspects=aspects,
    )


def _transit_day(natal_bodies: list[dict], day: str) -> TransitDay:
    jd = ephemeris.julian_ut_noon(day)
    transiting = ephemeris.compute_planets(jd, None)
    aspects = ephemeris.cross_aspects(
        transiting,
        natal_bodies,
        ephemeris.DEFAULT_ORBS,
        key_a="transiting",
        key_b="natal",
    )
    return TransitDay(date=day, transiting=transiting, aspects=aspects)


def build_transits(
    natal: BirthData,
    single_date: str,
    date_from: str | None,
    date_to: str | None,
) -> TransitResponse:
    natal_bodies, _ = _natal_bodies(natal)

    if date_from and date_to:
        start = date_cls.fromisoformat(date_from)
        end = date_cls.fromisoformat(date_to)
        if end < start:
            raise ValueError("'to' must not be earlier than 'from'")
        span = (end - start).days + 1
        if span > _MAX_RANGE_DAYS:
            raise ValueError(f"date range too large; max {_MAX_RANGE_DAYS} days")
        days = [(start + timedelta(days=i)).isoformat() for i in range(span)]
    else:
        days = [single_date]

    return TransitResponse(
        engine=_engine(),
        days=[_transit_day(natal_bodies, day) for day in days],
    )


def build_synastry(a: BirthData, b: BirthData) -> SynastryResponse:
    bodies_a, _ = _natal_bodies(a)
    bodies_b, _ = _natal_bodies(b)
    aspects = ephemeris.cross_aspects(
        bodies_a,
        bodies_b,
        ephemeris.DEFAULT_ORBS,
        key_a="a",
        key_b="b",
    )
    return SynastryResponse(engine=_engine(), aspects=aspects)


def build_moon(day: str) -> MoonResponse:
    jd = ephemeris.julian_ut_noon(day)
    data = ephemeris.moon_phase(jd)
    return MoonResponse(engine=_engine(), date=day, **data)


def build_sky_events(start: str, days: int) -> SkyEventsResponse:
    if days < 1:
        raise ValueError("days must be at least 1")
    if days > _MAX_RANGE_DAYS:
        raise ValueError(f"date range too large; max {_MAX_RANGE_DAYS} days")

    first = date_cls.fromisoformat(start)
    dates = [(first + timedelta(days=i)).isoformat() for i in range(days)]

    day_entries = []
    for day in dates:
        jd = ephemeris.julian_ut_noon(day)
        moon = ephemeris.moon_phase(jd)
        day_entries.append(
            {
                "date": day,
                "moon_distance_km": ephemeris.moon_distance_km(jd),
                "phase": moon["phase"],
                "illumination": moon["illumination"],
                "bodies": [
                    {"name": body["name"], "longitude": body["longitude"]}
                    for body in ephemeris.compute_planets(jd)
                ],
            }
        )

    # The eclipse search covers the range's civil span in full: from 00:00 UT of the first
    # day to 24:00 UT of the last (noon JD ± half a day).
    jd_start = ephemeris.julian_ut_noon(dates[0]) - 0.5
    jd_end = ephemeris.julian_ut_noon(dates[-1]) + 0.5
    eclipses = ephemeris.solar_eclipses(jd_start, jd_end) + ephemeris.lunar_eclipses(
        jd_start, jd_end
    )
    eclipses.sort(key=lambda e: e["max_utc"])

    return SkyEventsResponse(
        engine=_engine(),
        start=start,
        days=day_entries,
        eclipses=eclipses,
    )
