# METAR Reader

A Python web app that fetches live aviation weather reports (METARs) by ICAO airport code and displays them in a decoded, human-readable format.

## Features

- Live METAR fetch from [aviationweather.gov](https://aviationweather.gov)
- Full decoding: wind, visibility, sky conditions, weather phenomena, temp/dewpoint, altimeter
- Flight category classification: VFR / MVFR / IFR / LIFR
- Supports both US (A-format) and international (Q-format) altimeter settings
- Handles edge cases: variable wind, fractional visibility, CAVOK, maintenance flag (`$`), `METAR`/`SPECI` prefixes
- Dark-themed browser UI with color-coded flight category badge

## Quick Start

```bash
# 1. Clone or download the project
cd METAR-Reader

# 2. Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate        # macOS / Linux
# venv\Scripts\activate         # Windows

# 3. Install dependencies
pip install flask requests

# 4. Start the server
python app.py

# 5. Open in browser
open http://127.0.0.1:5000
```

## Usage

Enter any 4-letter ICAO airport code in the search box and press **Fetch** or hit `Enter`.

| Example Code | Airport |
|---|---|
| `KORD` | Chicago O'Hare |
| `KLAX` | Los Angeles International |
| `EGLL` | London Heathrow |
| `YSSY` | Sydney Kingsford Smith |
| `RJTT` | Tokyo Haneda |

## Project Structure

```
METAR-Reader/
├── app.py                 # Flask server + METAR fetcher + parser
├── templates/
│   └── index.html         # Single-page UI
├── static/
│   ├── style.css          # Dark theme styles
│   └── app.js             # Frontend fetch + DOM rendering
├── venv/                  # Python virtual environment (not committed)
└── README.md
```

## METAR Decoding Reference

A raw METAR looks like this:

```
KORD 131356Z 27015G22KT 10SM FEW045 SCT250 22/12 A2992 RMK AO2 SLP132
```

| Field | Example | Meaning |
|---|---|---|
| Station | `KORD` | ICAO airport identifier |
| Time | `131356Z` | Day 13, 13:56 UTC |
| Wind | `27015G22KT` | 270° at 15 kt, gusting 22 kt |
| Visibility | `10SM` | 10 statute miles |
| Sky | `FEW045` | Few clouds at 4,500 ft |
| Temp/Dew | `22/12` | 22°C / 12°C |
| Altimeter | `A2992` | 29.92 inHg |
| Remarks | `RMK AO2 SLP132` | Automated station, sea-level pressure 1013.2 hPa |

### Sky Coverage

| Code | Meaning | Coverage |
|---|---|---|
| `SKC` / `CLR` | Sky Clear | 0/8 |
| `FEW` | Few | 1–2/8 |
| `SCT` | Scattered | 3–4/8 |
| `BKN` | Broken | 5–7/8 |
| `OVC` | Overcast | 8/8 |
| `VV` | Vertical Visibility | Sky obscured |

### Flight Categories

| Category | Ceiling | Visibility | Color |
|---|---|---|---|
| **VFR** | ≥ 3,000 ft | ≥ 5 SM | Green |
| **MVFR** | 1,000–2,999 ft | 3–4 SM | Blue |
| **IFR** | 500–999 ft | 1–2 SM | Red |
| **LIFR** | < 500 ft | < 1 SM | Purple |

### Present Weather Codes

| Prefix | Meaning |
|---|---|
| `-` | Light |
| *(none)* | Moderate |
| `+` | Heavy |
| `VC` | In vicinity |

| Descriptor | Code | Phenomenon | Code |
|---|---|---|---|
| Thunderstorm | `TS` | Rain | `RA` |
| Freezing | `FZ` | Snow | `SN` |
| Showers | `SH` | Drizzle | `DZ` |
| Blowing | `BL` | Fog | `FG` |
| | | Mist | `BR` |
| | | Haze | `HZ` |

## API Endpoint

The app exposes one JSON endpoint:

```
GET /metar/<ICAO>
```

**Example response** for `GET /metar/KORD`:

```json
{
  "raw": "METAR KORD 131356Z 27015G22KT 10SM FEW045 SCT250 22/12 A2992 RMK AO2 SLP132",
  "station": "KORD",
  "time": "Day 13, 13:56 UTC",
  "wind": { "direction": "270", "speed": 15, "gust": 22, "unit": "KT", "variable": null },
  "visibility": "10 statute miles",
  "weather": [],
  "sky": [
    { "coverage": "Few", "altitude": 4500 },
    { "coverage": "Scattered", "altitude": 25000 }
  ],
  "temperature": 22,
  "dewpoint": 12,
  "altimeter": { "inHg": 29.92, "hPa": 1013.2 },
  "remarks": "AO2 SLP132",
  "flight_category": "VFR"
}
```

**Error responses:**

| Status | Meaning |
|---|---|
| `400` | Invalid ICAO code |
| `404` | No METAR found for station |
| `502` | Upstream fetch failed |
| `504` | Upstream request timed out |

## Dependencies

| Package | Version | Purpose |
|---|---|---|
| Flask | ≥ 2.0 | Web server and routing |
| requests | ≥ 2.28 | HTTP fetch from aviationweather.gov |

Python 3.8+ required.

## Data Source

METARs are fetched from the **NOAA Aviation Weather Center** public API:

```
https://aviationweather.gov/api/data/metar?ids=<ICAO>&format=raw&hours=1
```

No API key required. Data is updated every 20–60 minutes depending on the station.

## License

MIT
