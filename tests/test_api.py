"""API-level tests using httpx against the ASGI app."""

from __future__ import annotations

import httpx
import pytest

from skymath.main import app

BIRTH = {
    "date": "1990-03-15",
    "time": "14:30",
    "tz": "Europe/London",
    "lat": 51.5074,
    "lon": -0.1278,
    "house_system": "placidus",
}

BIRTH_NO_TIME = {**BIRTH, "time": None}


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.mark.anyio
async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


@pytest.mark.anyio
async def test_chart_with_time_has_houses(client):
    r = await client.post("/v1/chart", json=BIRTH)
    assert r.status_code == 200
    body = r.json()
    assert body["engine"] == {
        "name": "skymath",
        "version": body["engine"]["version"],
        "ephemeris": "moshier",
    }
    assert body["houses"] is not None
    assert len(body["houses"]["cusps"]) == 12
    assert isinstance(body["houses"]["ascendant"], float)
    assert isinstance(body["houses"]["midheaven"], float)
    for planet in body["planets"]:
        assert 1 <= planet["house"] <= 12
    assert len(body["aspects"]) > 0


@pytest.mark.anyio
async def test_chart_includes_chiron_over_http(client):
    # Chiron comes from the Swiss asteroid file bundled with kerykeion. This also guards
    # against pyswisseph's thread-local ephemeris path (FastAPI runs sync routes in a
    # worker thread), where the data path must be set inside the compute call.
    r = await client.post("/v1/chart", json=BIRTH)
    names = {p["name"] for p in r.json()["planets"]}
    assert "Chiron" in names


@pytest.mark.anyio
async def test_chart_without_time_omits_houses(client):
    r = await client.post("/v1/chart", json=BIRTH_NO_TIME)
    assert r.status_code == 200
    body = r.json()
    assert body["houses"] is None
    for planet in body["planets"]:
        assert planet["house"] is None


@pytest.mark.anyio
async def test_chart_is_deterministic(client):
    r1 = await client.post("/v1/chart", json=BIRTH)
    r2 = await client.post("/v1/chart", json=BIRTH)
    assert r1.json() == r2.json()


@pytest.mark.anyio
async def test_transits_single_day(client):
    r = await client.post("/v1/transits", json={"natal": BIRTH, "date": "2026-07-20"})
    assert r.status_code == 200
    body = r.json()
    assert len(body["days"]) == 1
    day = body["days"][0]
    assert day["date"] == "2026-07-20"
    assert len(day["transiting"]) >= 11
    for aspect in day["aspects"]:
        assert set(aspect) >= {"transiting", "natal", "type", "orb"}


@pytest.mark.anyio
async def test_transits_range(client):
    r = await client.post(
        "/v1/transits",
        json={"natal": BIRTH, "date": "2026-07-01", "from": "2026-07-01", "to": "2026-07-05"},
    )
    assert r.status_code == 200
    days = r.json()["days"]
    assert [d["date"] for d in days] == [
        "2026-07-01",
        "2026-07-02",
        "2026-07-03",
        "2026-07-04",
        "2026-07-05",
    ]


@pytest.mark.anyio
async def test_transits_bad_range(client):
    r = await client.post(
        "/v1/transits",
        json={"natal": BIRTH, "date": "2026-07-01", "from": "2026-07-05", "to": "2026-07-01"},
    )
    assert r.status_code == 422


@pytest.mark.anyio
async def test_synastry(client):
    other = {**BIRTH, "date": "1988-11-02", "time": "09:00"}
    r = await client.post("/v1/synastry", json={"a": BIRTH, "b": other})
    assert r.status_code == 200
    body = r.json()
    assert body["engine"]["name"] == "skymath"
    for aspect in body["aspects"]:
        assert set(aspect) >= {"a", "b", "type", "orb"}


@pytest.mark.anyio
async def test_moon_endpoint(client):
    r = await client.get("/v1/moon", params={"date": "2000-01-21"})
    assert r.status_code == 200
    body = r.json()
    assert body["phase"] == "Full Moon"
    assert body["illumination"] > 0.97
    assert body["sign"] in {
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
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    "payload",
    [
        {**BIRTH, "tz": "Not/AZone"},
        {**BIRTH, "date": "1990-13-15"},
        {**BIRTH, "date": "15-03-1990"},
        {**BIRTH, "time": "25:00"},
        {**BIRTH, "lat": 200.0},
        {**BIRTH, "lon": -400.0},
        {**BIRTH, "house_system": "nonsense"},
        {"date": "1990-03-15"},
    ],
)
async def test_chart_validation_rejects_junk(client, payload):
    r = await client.post("/v1/chart", json=payload)
    assert r.status_code == 422


@pytest.mark.anyio
async def test_sky_events_endpoint(client):
    # August 2026 window: contains the Aug 12 total solar and Aug 28 partial lunar eclipse.
    r = await client.get("/v1/sky-events", params={"start": "2026-08-01", "days": 31})
    assert r.status_code == 200
    body = r.json()
    assert body["engine"]["name"] == "skymath"
    assert body["start"] == "2026-08-01"
    assert len(body["days"]) == 31
    assert body["days"][0]["date"] == "2026-08-01"
    for day in body["days"]:
        assert 350_000.0 < day["moon_distance_km"] < 410_000.0
        assert 0.0 <= day["illumination"] <= 1.0
        assert day["phase"]
        names = {b["name"] for b in day["bodies"]}
        assert {"Sun", "Moon", "Venus", "Mars", "Jupiter", "Saturn"} <= names
    # The per-day facts agree with the single-purpose endpoints (same instant, same math).
    aug12 = body["days"][11]
    moon_r = await client.get("/v1/moon", params={"date": "2026-08-12"})
    assert aug12["phase"] == moon_r.json()["phase"]
    assert aug12["illumination"] == moon_r.json()["illumination"]
    assert [(e["kind"], e["date"], e["type"]) for e in body["eclipses"]] == [
        ("solar", "2026-08-12", "total"),
        ("lunar", "2026-08-28", "partial"),
    ]


@pytest.mark.anyio
async def test_sky_events_quiet_range_has_no_eclipses(client):
    r = await client.get("/v1/sky-events", params={"start": "2026-04-01", "days": 10})
    assert r.status_code == 200
    body = r.json()
    assert body["eclipses"] == []
    assert len(body["days"]) == 10


@pytest.mark.anyio
@pytest.mark.parametrize(
    "params",
    [
        {"start": "2026-08-01", "days": 0},
        {"start": "2026-08-01", "days": 367},
        {"start": "2026-13-01", "days": 5},
        {"start": "01-08-2026", "days": 5},
    ],
)
async def test_sky_events_validation_rejects_junk(client, params):
    r = await client.get("/v1/sky-events", params=params)
    assert r.status_code == 422
