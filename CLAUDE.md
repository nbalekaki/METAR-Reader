# METAR Reader — Claude Code Context

## Project Overview

Python + Flask web app that fetches live METARs from aviationweather.gov and decodes them in the browser. Single-file backend, no database, no auth.

## Running the App

```bash
source venv/bin/activate
python app.py
# → http://127.0.0.1:5000
```

If port 5000 is taken (macOS AirPlay Receiver conflict), run on another port:
```bash
flask run --port 5001
```

## Architecture

```
app.py          Flask routes + all parsing logic (single file, ~200 lines)
templates/      Jinja2 HTML (index.html only)
static/         style.css + app.js (vanilla JS, no build step)
```

The entire parser lives in `app.py`. Functions are deliberately isolated and easy to extend:

| Function | Purpose |
|---|---|
| `fetch_metar(icao)` | HTTP GET to aviationweather.gov, returns raw string |
| `parse_metar(raw)` | Tokenizes and dispatches to sub-parsers, returns dict |
| `parse_wind(token)` | Decodes wind token |
| `parse_visibility(token)` | Decodes visibility token |
| `parse_sky(tokens)` | Decodes list of sky condition tokens |
| `parse_temp_dewpoint(token)` | Decodes temp/dew token, handles `M` prefix for negatives |
| `parse_altimeter(token)` | Handles both `A` (inHg) and `Q` (hPa) formats |
| `decode_weather(token)` | Expands present-weather codes using `WEATHER_CODES` dict |
| `get_flight_category(vis, sky)` | Returns VFR / MVFR / IFR / LIFR |

## Key Parser Behaviors

- Raw strings from aviationweather.gov may be prefixed with `METAR ` or `SPECI ` — stripped before tokenizing.
- Strings may end with `$` (maintenance needed indicator) — stripped before tokenizing.
- Negative temperatures use `M` prefix (e.g. `M03/M10` = -3°C / -10°C).
- Variable wind direction encoded as separate token after the wind token (e.g. `180V260`).
- Fractional visibility can be split across two tokens (e.g. `1` `1/4SM`).
- International altimeter uses `Q` prefix (hPa); US uses `A` prefix (inHg × 100).

## Frontend

Vanilla JS in `static/app.js`. No framework, no build step. Calls `GET /metar/<icao>` and renders into pre-existing DOM elements by ID.

Flight category badge color is driven purely by CSS classes (`.VFR`, `.MVFR`, `.IFR`, `.LIFR`).

## Data Source

```
https://aviationweather.gov/api/data/metar?ids=<ICAO>&format=raw&hours=1
```

No API key. Returns plain text; first line is the most recent METAR.

## Common Extension Points

- **TAF support**: add `fetch_taf(icao)` calling `?dataType=taf` on the same API.
- **Airport name lookup**: aviationweather.gov also has a station info endpoint.
- **More present-weather codes**: extend the `WEATHER_CODES` dict in `app.py`.
- **Recent history**: change `hours=1` to `hours=3` in the fetch URL and return a list.

## Dependencies

```
flask
requests
```

Install: `pip install flask requests`
Python 3.8+, no other requirements.
