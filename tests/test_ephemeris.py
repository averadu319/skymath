"""Unit tests for the core ephemeris math."""

from __future__ import annotations

import math

from skymath import ephemeris


def test_j2000_sun_longitude_matches_reference():
    # J2000 epoch: 2000-01-01 12:00 UT. Documented Sun ecliptic longitude ~= 280.37 deg
    # (about 10 deg 22' Capricorn).
    jd = ephemeris.julian_ut_noon("2000-01-01")
    lon, _speed = ephemeris._body_position(jd, ephemeris.swe.SUN)
    assert abs(lon - 280.37) < 0.1
    sign, degree = ephemeris.sign_of(lon)
    assert sign == "Capricorn"
    assert abs(degree - 10.37) < 0.1


def test_sign_of_boundaries():
    assert ephemeris.sign_of(0.0) == ("Aries", 0.0)
    assert ephemeris.sign_of(29.999)[0] == "Aries"
    assert ephemeris.sign_of(30.0)[0] == "Taurus"
    assert ephemeris.sign_of(359.5) == ("Pisces", 29.5)


def test_house_of_wraparound():
    # Cusps every 30 degrees but rotated so house 1 starts at 350 (wraps past 0 Aries).
    cusps = [(350.0 + 30.0 * i) % 360.0 for i in range(12)]
    assert ephemeris.house_of(355.0, cusps) == 1
    assert ephemeris.house_of(5.0, cusps) == 1
    assert ephemeris.house_of(25.0, cusps) == 2


def test_classical_bodies_present_and_deterministic():
    jd = ephemeris.julian_ut_noon("2010-06-15")
    first = ephemeris.compute_planets(jd)
    second = ephemeris.compute_planets(jd)
    assert first == second
    names = {p["name"] for p in first}
    for expected in ("Sun", "Moon", "Pluto", "North Node"):
        assert expected in names


def test_aspect_detection_known_geometry():
    a = {"name": "A", "longitude": 10.0, "speed": 1.0}
    b = {"name": "B", "longitude": 130.0, "speed": 0.5}
    match = ephemeris._match_aspect(a, b, ephemeris.DEFAULT_ORBS)
    assert match is not None
    assert match["type"] == "trine"
    assert match["orb"] < 1e-6

    c = {"name": "C", "longitude": 190.0, "speed": 0.0}
    opp = ephemeris._match_aspect(a, c, ephemeris.DEFAULT_ORBS)
    assert opp["type"] == "opposition"
    assert opp["orb"] < 1e-6

    d = {"name": "D", "longitude": 45.0, "speed": 0.0}
    assert ephemeris._match_aspect(a, d, ephemeris.DEFAULT_ORBS) is None


def test_applying_flag_direction():
    # Faster body behind a slower one, separation just over conjunction -> applying.
    a = {"name": "A", "longitude": 5.0, "speed": 1.0}
    b = {"name": "B", "longitude": 8.0, "speed": 0.2}
    match = ephemeris._match_aspect(a, b, ephemeris.DEFAULT_ORBS)
    assert match["type"] == "conjunction"
    assert match["applying"] is True


def test_moon_phase_full_and_new():
    full = ephemeris.moon_phase(ephemeris.julian_ut_noon("2000-01-21"))
    assert full["phase"] == "Full Moon"
    assert full["illumination"] > 0.97

    new = ephemeris.moon_phase(ephemeris.julian_ut_noon("2000-01-06"))
    assert new["phase"] == "New Moon"
    assert new["illumination"] < 0.03


def test_illumination_formula_bounds():
    for e in (0.0, 90.0, 180.0, 270.0):
        illum = (1.0 - math.cos(math.radians(e))) / 2.0
        assert 0.0 <= illum <= 1.0


def _year_span(year: int) -> tuple[float, float]:
    return (
        ephemeris.julian_ut_noon(f"{year}-01-01") - 0.5,
        ephemeris.julian_ut_noon(f"{year}-12-31") + 0.5,
    )


def test_solar_eclipses_2026_reference():
    # 2026 has exactly two solar eclipses: annular on Feb 17 and total on Aug 12
    # (maximum ~17:46 UT, magnitude ~1.04) — canonical published values.
    eclipses = ephemeris.solar_eclipses(*_year_span(2026))
    assert [(e["date"], e["type"]) for e in eclipses] == [
        ("2026-02-17", "annular"),
        ("2026-08-12", "total"),
    ]
    total = eclipses[1]
    assert total["max_utc"].startswith("2026-08-12T17:4")
    assert 1.0 < total["magnitude"] < 1.1
    annular = eclipses[0]
    assert 0.9 < annular["magnitude"] < 1.0


def test_lunar_eclipses_2026_reference():
    # 2026 has exactly two lunar eclipses: total on Mar 3 and partial on Aug 28.
    eclipses = ephemeris.lunar_eclipses(*_year_span(2026))
    assert [(e["date"], e["type"]) for e in eclipses] == [
        ("2026-03-03", "total"),
        ("2026-08-28", "partial"),
    ]
    assert eclipses[0]["magnitude"] > 1.0  # total: Moon fully inside the umbra
    assert 0.0 < eclipses[1]["magnitude"] < 1.0


def test_eclipse_search_is_deterministic_and_bounded():
    span = _year_span(2026)
    assert ephemeris.solar_eclipses(*span) == ephemeris.solar_eclipses(*span)
    # A quiet window contains no eclipses at all.
    quiet = (
        ephemeris.julian_ut_noon("2026-04-01") - 0.5,
        ephemeris.julian_ut_noon("2026-04-30") + 0.5,
    )
    assert ephemeris.solar_eclipses(*quiet) == []
    assert ephemeris.lunar_eclipses(*quiet) == []


def test_moon_distance_stays_in_physical_range():
    # Perigee ~356.5k km, apogee ~406.7k km; every day of a synodic month must fall inside.
    distances = [
        ephemeris.moon_distance_km(ephemeris.julian_ut_noon(f"2026-08-{day:02d}"))
        for day in range(1, 31)
    ]
    assert min(distances) > 350_000.0
    assert max(distances) < 410_000.0
    assert distances == [round(d, 1) for d in distances]


def test_civil_date_survives_minute_rounding_at_midnight():
    # A maximum in the last seconds of a UTC day must stay attributed to THAT day: the date
    # comes from the unrounded moment, while the instant may round into the next midnight.
    jd = ephemeris.julian_ut_noon("2026-08-12") + 0.5 - 10.0 / 86400.0  # 23:59:50 UT
    date, max_utc = ephemeris._jd_to_utc_minute(jd)
    assert date == "2026-08-12"
    assert max_utc == "2026-08-13T00:00:00Z"
