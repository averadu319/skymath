"""Core astronomical/astrological math built on the Swiss Ephemeris (Moshier mode).

Pure computation only: ecliptic positions, tropical signs, Placidus (and a few other)
house systems, aspects, transits, synastry and moon phases. No interpretation, scoring
or textual output lives here.

The Moshier analytical ephemeris is used (``FLG_MOSEPH``): it needs no external data
files and gives arc-second-level precision for the classical planet set. Bodies that the
Moshier model does not define (e.g. Chiron) are skipped rather than guessed.
"""

from __future__ import annotations

import math
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import swisseph as swe

# Primary ephemeris for the classical bodies: the Moshier analytical model. It needs no
# external data files, is deterministic, and is accurate to arc-seconds for Sun..Pluto.
EPHEMERIS = "moshier"
_FLAGS = swe.FLG_MOSEPH | swe.FLG_SPEED

# kerykeion ships the Swiss asteroid file (seas_18.se1, ~1800-2400) which defines Chiron.
# We enable it purely so Chiron can be reported when it computes cleanly; the classical
# bodies always stay on Moshier. Chiron is simply omitted when the file/date is unavailable.
_SWISS_FLAGS = swe.FLG_SWIEPH | swe.FLG_SPEED


def _locate_optional_data() -> str | None:
    try:
        import kerykeion  # noqa: PLC0415

        data_dir = os.path.join(os.path.dirname(kerykeion.__file__), "sweph")
        return data_dir if os.path.isdir(data_dir) else None
    except Exception:  # pragma: no cover - defensive; kerykeion is a hard dependency
        return None


# pyswisseph keeps the ephemeris search path in thread-local storage, so it must be set in
# the thread that performs the calc (FastAPI runs sync endpoints in a worker thread). We
# therefore re-apply it inside ``compute_planets`` rather than once at import time.
_OPTIONAL_DATA_DIR = _locate_optional_data()
_OPTIONAL_AVAILABLE = _OPTIONAL_DATA_DIR is not None

_UTC = ZoneInfo("UTC")

SIGNS = [
    "Aries",
    "Taurus",
    "Gemini",
    "Cancer",
    "Leo",
    "Virgo",
    "Libra",
    "Scorpio",
    "Sagittarius",
    "Capricorn",
    "Aquarius",
    "Pisces",
]

# Ordered classical body set. Node is the Mean North Node.
PLANET_DEFS: list[tuple[str, int]] = [
    ("Sun", swe.SUN),
    ("Moon", swe.MOON),
    ("Mercury", swe.MERCURY),
    ("Venus", swe.VENUS),
    ("Mars", swe.MARS),
    ("Jupiter", swe.JUPITER),
    ("Saturn", swe.SATURN),
    ("Uranus", swe.URANUS),
    ("Neptune", swe.NEPTUNE),
    ("Pluto", swe.PLUTO),
    ("North Node", swe.MEAN_NODE),
]

# Attempted, but undefined under Moshier -> silently skipped when unavailable.
_OPTIONAL_DEFS: list[tuple[str, int]] = [
    ("Chiron", swe.CHIRON),
]

HOUSE_SYSTEMS: dict[str, bytes] = {
    "placidus": b"P",
    "koch": b"K",
    "whole_sign": b"W",
    "equal": b"A",
    "regiomontanus": b"R",
    "campanus": b"C",
    "porphyry": b"O",
}

ASPECTS: dict[str, float] = {
    "conjunction": 0.0,
    "sextile": 60.0,
    "square": 90.0,
    "trine": 120.0,
    "opposition": 180.0,
}

DEFAULT_ORBS: dict[str, float] = {
    "conjunction": 8.0,
    "opposition": 8.0,
    "trine": 7.0,
    "square": 7.0,
    "sextile": 6.0,
}


def to_julian_ut(date: str, time: str | None, tz: str) -> tuple[float, bool]:
    """Convert a local civil date/time in an IANA zone to a Julian Day (UT).

    When ``time`` is ``None`` the chart is degraded: noon local time is used as a neutral
    reference so planet longitudes are still meaningful, and ``has_time`` is ``False`` so
    callers know houses/ascendant must be omitted.
    """

    zone = ZoneInfo(tz)
    year, month, day = (int(p) for p in date.split("-"))

    if time is not None:
        hour, minute = (int(p) for p in time.split(":"))
        has_time = True
    else:
        hour, minute = 12, 0
        has_time = False

    local = datetime(year, month, day, hour, minute, tzinfo=zone)
    utc = local.astimezone(_UTC)
    ut_hours = utc.hour + utc.minute / 60.0 + utc.second / 3600.0
    jd = swe.julday(utc.year, utc.month, utc.day, ut_hours, swe.GREG_CAL)
    return jd, has_time


def julian_ut_noon(date: str) -> float:
    """Julian Day for 12:00 UT on the given calendar date."""

    year, month, day = (int(p) for p in date.split("-"))
    return swe.julday(year, month, day, 12.0, swe.GREG_CAL)


def sign_of(longitude: float) -> tuple[str, float]:
    """Return (tropical sign name, degrees within the sign) for an ecliptic longitude."""

    lon = longitude % 360.0
    index = int(lon // 30.0)
    return SIGNS[index], lon - index * 30.0


def _body_position(jd: float, body_id: int, flags: int = _FLAGS) -> tuple[float, float]:
    """Return (ecliptic longitude, longitude speed deg/day) for a body. May raise."""

    values, _retflag = swe.calc_ut(jd, body_id, flags)
    return values[0] % 360.0, values[3]


def compute_planets(jd: float, cusps: list[float] | None = None) -> list[dict]:
    """Compute the ordered body set at ``jd``.

    ``cusps`` (12 house cusps) enables house assignment; when ``None`` house is ``None``.
    """

    bodies: list[tuple[str, int, int]] = [(n, i, _FLAGS) for n, i in PLANET_DEFS]
    if _OPTIONAL_DATA_DIR is not None:
        # Set the Swiss data path in the current thread (thread-local in pyswisseph).
        swe.set_ephe_path(_OPTIONAL_DATA_DIR)
        bodies += [(n, i, _SWISS_FLAGS) for n, i in _OPTIONAL_DEFS]

    result: list[dict] = []
    for name, body_id, flags in bodies:
        try:
            longitude, speed = _body_position(jd, body_id, flags)
        except swe.Error:
            # Body undefined for this ephemeris/date (e.g. Chiron outside the file range).
            continue
        sign, degree = sign_of(longitude)
        result.append(
            {
                "name": name,
                "longitude": round(longitude, 6),
                "sign": sign,
                "degree": round(degree, 6),
                "retrograde": speed < 0,
                "speed": round(speed, 6),
                "house": house_of(longitude, cusps) if cusps else None,
            }
        )
    return result


def compute_houses(jd: float, lat: float, lon: float, system: str) -> dict:
    """Return 12 cusps plus ascendant and midheaven for the given house system."""

    hsys = HOUSE_SYSTEMS[system]
    cusps, ascmc = swe.houses_ex(jd, lat, lon, hsys)
    cusp_list = list(cusps)
    # pyswisseph returns 12 cusps (house 1..12); guard the legacy 13-length form.
    if len(cusp_list) == 13:
        cusp_list = cusp_list[1:]
    return {
        "cusps": [round(c % 360.0, 6) for c in cusp_list],
        "ascendant": round(ascmc[0] % 360.0, 6),
        "midheaven": round(ascmc[1] % 360.0, 6),
    }


def house_of(longitude: float, cusps: list[float]) -> int | None:
    """House number (1..12) that contains ``longitude`` given ordered cusps."""

    lon = longitude % 360.0
    for i in range(12):
        start = cusps[i] % 360.0
        end = cusps[(i + 1) % 12] % 360.0
        if start <= end:
            if start <= lon < end:
                return i + 1
        else:  # cusp span wraps past 0 degrees Aries
            if lon >= start or lon < end:
                return i + 1
    return None


def _separation(lon_a: float, lon_b: float) -> float:
    """Signed shortest angular delta (b - a) in the range (-180, 180]."""

    return ((lon_b - lon_a + 180.0) % 360.0) - 180.0


def _match_aspect(
    body_a: dict,
    body_b: dict,
    orbs: dict[str, float],
) -> dict | None:
    """Return the tightest aspect (if any) between two bodies within orb."""

    delta = _separation(body_a["longitude"], body_b["longitude"])
    separation = abs(delta)
    rel_speed = body_b["speed"] - body_a["speed"]
    # Rate of change of the separation magnitude.
    d_sep = math.copysign(1.0, delta) * rel_speed

    for aspect_name, angle in ASPECTS.items():
        allowed = orbs.get(aspect_name, DEFAULT_ORBS[aspect_name])
        orb = abs(separation - angle)
        if orb <= allowed:
            signed_orb = separation - angle
            applying = (d_sep * signed_orb) < 0 if rel_speed != 0 else None
            return {
                "type": aspect_name,
                "angle": angle,
                "orb": round(orb, 6),
                "applying": applying,
            }
    return None


def natal_aspects(bodies: list[dict], orbs: dict[str, float]) -> list[dict]:
    """Aspects between every unordered pair of natal bodies."""

    out: list[dict] = []
    for i in range(len(bodies)):
        for j in range(i + 1, len(bodies)):
            match = _match_aspect(bodies[i], bodies[j], orbs)
            if match:
                out.append(
                    {
                        "a": bodies[i]["name"],
                        "b": bodies[j]["name"],
                        **match,
                    }
                )
    return out


def cross_aspects(
    set_a: list[dict],
    set_b: list[dict],
    orbs: dict[str, float],
    key_a: str,
    key_b: str,
) -> list[dict]:
    """Aspects for the full cross product of two body sets (transits, synastry)."""

    out: list[dict] = []
    for a in set_a:
        for b in set_b:
            match = _match_aspect(a, b, orbs)
            if match:
                out.append({key_a: a["name"], key_b: b["name"], **match})
    return out


_AU_KM = 149_597_870.7

# Solar eclipse type bits. ANNULAR_TOTAL (hybrid) is its own bit, listed first so the
# rarest type is named before the common ones if an engine ever sets several bits.
_SOLAR_ECLIPSE_TYPES: list[tuple[int, str]] = [
    (swe.ECL_ANNULAR_TOTAL, "hybrid"),
    (swe.ECL_TOTAL, "total"),
    (swe.ECL_ANNULAR, "annular"),
    (swe.ECL_PARTIAL, "partial"),
]

_LUNAR_ECLIPSE_TYPES: list[tuple[int, str]] = [
    (swe.ECL_TOTAL, "total"),
    (swe.ECL_PARTIAL, "partial"),
    (swe.ECL_PENUMBRAL, "penumbral"),
]


def _jd_to_utc_minute(jd: float) -> tuple[str, str]:
    """Convert a Julian Day (UT) to (civil date, ISO-8601 instant rounded to the minute).

    The civil date comes from the UNROUNDED moment: a maximum in the last seconds of a UTC
    day must stay attributed to that day, or it would land outside the very search window
    that found it (the rounded instant may then read 00:00 of the next day — accepted).
    """

    year, month, day, hour = swe.revjul(jd, swe.GREG_CAL)
    moment = datetime(year, month, day, tzinfo=_UTC) + timedelta(hours=hour)
    date = moment.date().isoformat()
    rounded = moment + timedelta(seconds=30)
    return date, f"{rounded:%Y-%m-%dT%H:%M}:00Z"


def _eclipse_type(retflag: int, table: list[tuple[int, str]]) -> str:
    for bit, name in table:
        if retflag & bit:
            return name
    # Not an input error (the app maps ValueError to 422): an engine anomaly is a 500.
    raise RuntimeError(f"unrecognized eclipse type flags: {retflag}")


def moon_distance_km(jd: float) -> float:
    """Geocentric Moon distance in kilometres at ``jd``."""

    values, _retflag = swe.calc_ut(jd, swe.MOON, _FLAGS)
    return round(values[2] * _AU_KM, 1)


def solar_eclipses(jd_start: float, jd_end: float) -> list[dict]:
    """All solar eclipses whose maximum falls within ``[jd_start, jd_end]``.

    Each entry: kind, type (total/annular/partial/hybrid), civil UTC date of the maximum,
    the maximum instant rounded to the minute, and the eclipse magnitude at the point of
    maximum (fraction of the solar diameter covered; > 1 for total eclipses).
    """

    out: list[dict] = []
    jd = jd_start - 1e-6  # include an eclipse peaking exactly at the range start
    while True:
        retflag, tret = swe.sol_eclipse_when_glob(jd, _FLAGS, 0, False)
        maximum = tret[0]
        if maximum > jd_end:
            return out
        _where_flag, _geopos, attr = swe.sol_eclipse_where(maximum, _FLAGS)
        date, max_utc = _jd_to_utc_minute(maximum)
        out.append(
            {
                "kind": "solar",
                "type": _eclipse_type(retflag, _SOLAR_ECLIPSE_TYPES),
                "date": date,
                "max_utc": max_utc,
                "magnitude": round(attr[8], 4),
            }
        )
        jd = maximum + 1.0


def lunar_eclipses(jd_start: float, jd_end: float) -> list[dict]:
    """All lunar eclipses whose maximum falls within ``[jd_start, jd_end]``.

    Magnitude is the umbral magnitude, except for penumbral eclipses where the umbral
    value is non-positive and the penumbral magnitude is reported instead. Lunar eclipse
    magnitudes are location-independent; the geopos argument is a formality.
    """

    out: list[dict] = []
    jd = jd_start - 1e-6
    while True:
        retflag, tret = swe.lun_eclipse_when(jd, _FLAGS, 0, False)
        maximum = tret[0]
        if maximum > jd_end:
            return out
        _how_flag, attr = swe.lun_eclipse_how(maximum, (0.0, 0.0, 0.0), _FLAGS)
        kind = _eclipse_type(retflag, _LUNAR_ECLIPSE_TYPES)
        magnitude = attr[1] if kind == "penumbral" else attr[0]
        date, max_utc = _jd_to_utc_minute(maximum)
        out.append(
            {
                "kind": "lunar",
                "type": kind,
                "date": date,
                "max_utc": max_utc,
                "magnitude": round(magnitude, 4),
            }
        )
        jd = maximum + 1.0


def moon_phase(jd: float) -> dict:
    """Moon phase name, illumination fraction and moon zodiac sign at ``jd``."""

    sun_lon, _ = _body_position(jd, swe.SUN)
    moon_lon, _ = _body_position(jd, swe.MOON)
    elongation = (moon_lon - sun_lon) % 360.0
    illumination = (1.0 - math.cos(math.radians(elongation))) / 2.0
    sign, _degree = sign_of(moon_lon)
    return {
        "phase": _phase_name(elongation),
        "illumination": round(illumination, 6),
        "sign": sign,
        "longitude": round(moon_lon, 6),
    }


def _phase_name(elongation: float) -> str:
    if elongation < 22.5 or elongation >= 337.5:
        return "New Moon"
    if elongation < 67.5:
        return "Waxing Crescent"
    if elongation < 112.5:
        return "First Quarter"
    if elongation < 157.5:
        return "Waxing Gibbous"
    if elongation < 202.5:
        return "Full Moon"
    if elongation < 247.5:
        return "Waning Gibbous"
    if elongation < 292.5:
        return "Last Quarter"
    return "Waning Crescent"
