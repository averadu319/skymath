# skymath

An open-source astrology **computation** microservice. It turns birth/event data into raw
astronomical and astrological numbers — planet positions, house cusps, aspects, transits,
synastry aspects and moon phases — over a small JSON HTTP API.

skymath is **pure math**. It contains no interpretations, no scoring, no textual readings
and no product logic. It only answers "where were the bodies and what are the geometric
relationships".

Built on the [Swiss Ephemeris](https://www.astro.com/swisseph/) via
[`pyswisseph`](https://pypi.org/project/pyswisseph/) and
[`kerykeion`](https://pypi.org/project/kerykeion/).

## Conventions

- **Zodiac:** tropical.
- **Houses:** Placidus by default. Also available: `koch`, `whole_sign`, `equal`,
  `regiomontanus`, `campanus`, `porphyry`.
- **Bodies:** Sun, Moon, Mercury, Venus, Mars, Jupiter, Saturn, Uranus, Neptune, Pluto and
  the Mean North Node. Chiron is included when it can be computed (see ephemeris note).
- **Time zones:** the birth date/time is interpreted as **local civil time** in the given
  IANA zone and converted to Universal Time before computation. When `time` is `null` the
  chart is *degraded*: planet longitudes are computed for local noon as a neutral
  reference, and houses / ascendant / midheaven and per-planet house numbers are omitted
  (`null`), because they are undefined without a birth time.
- **Aspects:** conjunction, sextile, square, trine, opposition, with default orbs of
  8/6/7/7/8 degrees respectively. Each aspect reports its exact orb and, when body speeds
  make it cheap to derive, an `applying` / `separating` flag.
- **Determinism:** identical requests always produce byte-identical responses.

## Ephemeris

skymath uses the **Moshier** analytical ephemeris (`FLG_MOSEPH`) for the classical bodies.
This mode needs **no external data files**, is deterministic, and is accurate to the
arc-second level for Sun–Pluto over several millennia. This keeps the service simple and
self-contained.

Chiron is not defined by the Moshier model. When the Swiss asteroid data file bundled with
`kerykeion` (`seas_18.se1`, valid roughly 1800–2400 CE) is available, Chiron is added using
that file; otherwise it is simply omitted. The classical bodies always use Moshier.

Every response includes an `engine` block naming the active ephemeris:

```json
{ "engine": { "name": "skymath", "version": "0.1.0", "ephemeris": "moshier" } }
```

## API

All endpoints return JSON and use named response schemas. Interactive docs are served at
`/docs` (OpenAPI at `/openapi.json`).

### `GET /health`

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

### `POST /v1/chart`

Natal / event chart. `time` may be `null` for a degraded (no-house) chart.

```bash
curl -s http://localhost:8000/v1/chart \
  -H 'content-type: application/json' \
  -d '{
        "date": "1990-03-15",
        "time": "14:30",
        "tz": "Europe/London",
        "lat": 51.5074,
        "lon": -0.1278,
        "house_system": "placidus"
      }'
```

Returns `planets` (each with ecliptic `longitude`, `sign`, `degree` in sign, `retrograde`,
`speed`, and `house`), `houses` (12 `cusps` + `ascendant` + `midheaven`, or `null` without
a time), and natal `aspects`.

### `POST /v1/transits`

Transiting positions and the aspects they make to a natal chart. Use `date` for a single
day, or `from`/`to` for an inclusive day range (max 366 days). Transiting positions are
computed for 12:00 UT of each day.

```bash
# single day
curl -s http://localhost:8000/v1/transits \
  -H 'content-type: application/json' \
  -d '{"natal": {"date":"1990-03-15","time":"14:30","tz":"Europe/London","lat":51.5,"lon":-0.12},
       "date": "2026-07-20"}'

# range
curl -s http://localhost:8000/v1/transits \
  -H 'content-type: application/json' \
  -d '{"natal": {"date":"1990-03-15","time":"14:30","tz":"Europe/London","lat":51.5,"lon":-0.12},
       "date": "2026-07-20", "from": "2026-07-01", "to": "2026-07-07"}'
```

### `POST /v1/synastry`

Raw inter-chart aspects between two charts (each planet of A against each planet of B).

```bash
curl -s http://localhost:8000/v1/synastry \
  -H 'content-type: application/json' \
  -d '{"a": {"date":"1990-03-15","time":"14:30","tz":"Europe/London","lat":51.5,"lon":-0.12},
       "b": {"date":"1988-11-02","time":"09:00","tz":"Europe/London","lat":51.5,"lon":-0.12}}'
```

### `GET /v1/moon?date=YYYY-MM-DD`

Moon phase, illuminated fraction (0–1) and moon zodiac sign for 12:00 UT of the date.

```bash
curl -s "http://localhost:8000/v1/moon?date=2000-01-21"
```

### `GET /v1/sky-events?start=YYYY-MM-DD&days=N`

Real-sky facts for a run of days (max 366), one read per day at 12:00 UT: moon phase and
illuminated fraction, geocentric Moon distance in kilometres, classical-body longitudes,
plus every solar and lunar eclipse whose maximum falls inside the range — kind, type
(total / annular / partial / hybrid; total / partial / penumbral), UTC civil date and
instant of the maximum, and the eclipse magnitude.

```bash
curl -s "http://localhost:8000/v1/sky-events?start=2026-08-01&days=31"
```

## Running

### With uv

```bash
uv sync --frozen --extra dev
uv run uvicorn skymath.main:app --reload
```

The API is served on <http://localhost:8000>.

> `pyswisseph` ships no CPython 3.12 wheel, so `uv sync` compiles it from source; a C
> compiler (`build-essential` on Debian/Ubuntu, Xcode CLT on macOS, MSVC on Windows) must
> be present.

### With Docker

```bash
docker build -t skymath .
docker run --rm -p 8000:8000 skymath
```

The image is slim, runs as a non-root user, and defines a `/health` HEALTHCHECK.

## Development

```bash
uv sync --frozen --extra dev
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

## License

skymath is licensed under the **GNU Affero General Public License v3.0 or later**
(AGPL-3.0-or-later); see [LICENSE](LICENSE). It builds on `pyswisseph` and `kerykeion`,
which are themselves AGPL, so the whole service is distributed under the AGPL. If you run a
modified version of this service over a network, the AGPL requires you to offer users the
corresponding source of your modified version.

Authored by the skymath contributors.
