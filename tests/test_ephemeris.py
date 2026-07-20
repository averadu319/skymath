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
