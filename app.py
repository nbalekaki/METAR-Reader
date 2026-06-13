import re
import requests
from flask import Flask, jsonify, render_template

app = Flask(__name__)

WEATHER_CODES = {
    'RA': 'Rain', 'SN': 'Snow', 'DZ': 'Drizzle', 'GR': 'Hail',
    'GS': 'Small Hail', 'PL': 'Ice Pellets', 'IC': 'Ice Crystals',
    'FG': 'Fog', 'BR': 'Mist', 'HZ': 'Haze', 'DU': 'Dust',
    'SA': 'Sand', 'VA': 'Volcanic Ash', 'SQ': 'Squall',
    'TS': 'Thunderstorm', 'SH': 'Showers', 'FZ': 'Freezing',
    'BC': 'Patches', 'BL': 'Blowing', 'DR': 'Drifting',
    'MI': 'Shallow', 'PR': 'Partial', 'UP': 'Unknown Precipitation',
    'FC': 'Funnel Cloud/Tornado',
}

COVERAGE_MAP = {
    'SKC': 'Sky Clear', 'CLR': 'Clear below 12,000 ft',
    'NSC': 'No Significant Cloud', 'NCD': 'No Cloud Detected',
    'FEW': 'Few', 'SCT': 'Scattered',
    'BKN': 'Broken', 'OVC': 'Overcast', 'VV': 'Vertical Visibility',
}


def fetch_metar(icao):
    url = f"https://aviationweather.gov/api/data/metar?ids={icao}&format=raw&hours=1"
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    text = response.text.strip()
    if not text:
        return None
    return text.split('\n')[0].strip()


def parse_wind(token):
    m = re.match(r'(VRB|\d{3})(\d{2,3})(G(\d{2,3}))?(KT|MPS)', token)
    if not m:
        return None
    return {
        'direction': m.group(1),
        'speed': int(m.group(2)),
        'gust': int(m.group(4)) if m.group(4) else None,
        'unit': m.group(5),
        'variable': None,
    }


def parse_visibility(token):
    if token == 'CAVOK':
        return {'display': 'CAVOK (>10 km, no cloud below 5000 ft)', 'raw': token}
    if token == '9999':
        return {'display': '10+ km (> 6 SM)', 'raw': token}
    if token.endswith('SM'):
        return {'display': f"{token[:-2]} statute miles", 'raw': token}
    try:
        meters = int(token)
        return {'display': f"{meters} m ({meters / 1609.34:.1f} SM)", 'raw': token}
    except ValueError:
        return {'display': token, 'raw': token}


def parse_sky(sky_tokens):
    layers = []
    for token in sky_tokens:
        m = re.match(r'(SKC|CLR|NSC|NCD|FEW|SCT|BKN|OVC|VV)(\d{3})?', token)
        if m:
            layers.append({
                'coverage': COVERAGE_MAP.get(m.group(1), m.group(1)),
                'altitude': int(m.group(2)) * 100 if m.group(2) else None,
            })
    return layers


def parse_temp_dewpoint(token):
    m = re.match(r'(M?\d+)/(M?\d+)', token)
    if not m:
        return None, None
    def to_int(s):
        return -int(s[1:]) if s.startswith('M') else int(s)
    return to_int(m.group(1)), to_int(m.group(2))


def parse_altimeter(token):
    if token.startswith('A'):
        inHg = int(token[1:]) / 100
        return {'inHg': round(inHg, 2), 'hPa': round(inHg * 33.8639, 1)}
    if token.startswith('Q'):
        hPa = int(token[1:])
        return {'inHg': round(hPa / 33.8639, 2), 'hPa': hPa}
    return None


def decode_weather(token):
    s = token
    intensity = ''
    if s.startswith('+'):
        intensity, s = 'Heavy ', s[1:]
    elif s.startswith('-'):
        intensity, s = 'Light ', s[1:]
    elif s.startswith('VC'):
        intensity, s = 'In Vicinity ', s[2:]
    parts = []
    while len(s) >= 2:
        code = s[:2]
        if code in WEATHER_CODES:
            parts.append(WEATHER_CODES[code])
            s = s[2:]
        else:
            break
    return (intensity + ' '.join(parts)) if parts else token


def get_flight_category(visibility, sky_layers):
    # Ceiling: lowest BKN or OVC layer
    ceiling = None
    for layer in sky_layers:
        if layer['coverage'] in ('Broken', 'Overcast', 'Vertical Visibility') and layer['altitude']:
            ceiling = layer['altitude']
            break

    vis_sm = None
    if visibility:
        raw = visibility.get('raw', '')
        if raw == '9999' or raw == 'CAVOK':
            vis_sm = 10.0
        elif raw.endswith('SM'):
            part = raw[:-2].strip()
            try:
                if '/' in part:
                    chunks = part.split()
                    if len(chunks) == 2:
                        num, den = chunks[1].split('/')
                        vis_sm = int(chunks[0]) + int(num) / int(den)
                    else:
                        num, den = part.split('/')
                        vis_sm = int(num) / int(den)
                else:
                    vis_sm = float(part)
            except ValueError:
                pass

    if ceiling is not None and vis_sm is not None:
        if ceiling < 500 or vis_sm < 1:    return 'LIFR'
        if ceiling < 1000 or vis_sm < 3:   return 'IFR'
        if ceiling < 3000 or vis_sm < 5:   return 'MVFR'
        return 'VFR'
    if ceiling is None and vis_sm is not None:
        if vis_sm < 1:  return 'LIFR'
        if vis_sm < 3:  return 'IFR'
        if vis_sm < 5:  return 'MVFR'
        return 'VFR'
    if ceiling is not None and vis_sm is None:
        if ceiling < 500:   return 'LIFR'
        if ceiling < 1000:  return 'IFR'
        if ceiling < 3000:  return 'MVFR'
        return 'VFR'
    return 'VFR'


def parse_metar(raw):
    # Strip type identifier and maintenance flag that some sources prepend/append
    cleaned = raw.strip().rstrip('$').strip()
    if cleaned.startswith(('METAR ', 'SPECI ')):
        cleaned = cleaned.split(' ', 1)[1]
    tokens = cleaned.split()
    result = {
        'raw': raw, 'station': None, 'time': None,
        'wind': None, 'visibility': None, 'weather': [],
        'sky': [], 'temperature': None, 'dewpoint': None,
        'altimeter': None, 'remarks': None, 'flight_category': None,
    }
    i = 0

    # Station ID
    if tokens[i].isalpha() and len(tokens[i]) == 4:
        result['station'] = tokens[i]; i += 1

    # Timestamp ddhhmmZ
    if i < len(tokens) and re.match(r'\d{6}Z', tokens[i]):
        t = tokens[i]
        result['time'] = f"Day {t[:2]}, {t[2:4]}:{t[4:6]} UTC"
        i += 1

    # Optional qualifiers
    if i < len(tokens) and tokens[i] in ('AUTO', 'COR', 'SPECI'):
        i += 1

    # Wind
    if i < len(tokens) and re.match(r'(VRB|\d{3})\d{2,3}(G\d{2,3})?(KT|MPS)', tokens[i]):
        result['wind'] = parse_wind(tokens[i]); i += 1
        if i < len(tokens) and re.match(r'\d{3}V\d{3}', tokens[i]):
            result['wind']['variable'] = tokens[i]; i += 1

    # Visibility (handles whole SM, fraction SM, metres, CAVOK, 9999)
    if i < len(tokens):
        t = tokens[i]
        if re.match(r'^\d+SM$', t) or re.match(r'^\d+/\d+SM$', t) or t in ('9999', 'CAVOK'):
            result['visibility'] = parse_visibility(t); i += 1
        elif re.match(r'^\d+$', t) and i + 1 < len(tokens) and re.match(r'^\d+/\d+SM$', tokens[i+1]):
            # e.g. "1 1/4SM" split across two tokens
            combined = tokens[i+1]
            result['visibility'] = parse_visibility(combined); i += 2

    # Present weather
    wx_re = re.compile(r'^(\+|-|VC)?(MI|PR|BC|DR|BL|SH|TS|FZ)?(DZ|RA|SN|SG|IC|PL|GR|GS|UP)?(BR|FG|FU|VA|DU|SA|HZ|PY)?(PO|SQ|FC|SS|DS)?$')
    sky_prefixes = ('SKC', 'CLR', 'NSC', 'NCD', 'FEW', 'SCT', 'BKN', 'OVC', 'VV')
    while i < len(tokens):
        t = tokens[i]
        if any(t.startswith(p) for p in sky_prefixes):
            break
        if wx_re.match(t) and t not in sky_prefixes:
            decoded = decode_weather(t)
            result['weather'].append({'raw': t, 'decoded': decoded}); i += 1
        else:
            break

    # Sky conditions
    sky_tokens = []
    while i < len(tokens) and any(tokens[i].startswith(p) for p in sky_prefixes):
        sky_tokens.append(tokens[i]); i += 1
    result['sky'] = parse_sky(sky_tokens)

    # Temp / dewpoint
    if i < len(tokens) and re.match(r'M?\d+/M?\d+', tokens[i]):
        result['temperature'], result['dewpoint'] = parse_temp_dewpoint(tokens[i]); i += 1

    # Altimeter
    if i < len(tokens) and re.match(r'[AQ]\d{4}', tokens[i]):
        result['altimeter'] = parse_altimeter(tokens[i]); i += 1

    # Remarks
    if i < len(tokens) and tokens[i] == 'RMK':
        result['remarks'] = ' '.join(tokens[i + 1:])

    result['flight_category'] = get_flight_category(result['visibility'], result['sky'])

    # Flatten visibility for JSON
    if result['visibility']:
        result['visibility'] = result['visibility']['display']

    return result


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/metar/<icao>')
def get_metar(icao):
    icao = icao.upper().strip()
    if not re.match(r'^[A-Z]{3,4}$', icao):
        return jsonify({'error': 'Invalid ICAO code. Use 3–4 letters (e.g. KORD, EGLL).'}), 400
    try:
        raw = fetch_metar(icao)
        if not raw:
            return jsonify({'error': f'No METAR found for {icao}.'}), 404
        return jsonify(parse_metar(raw))
    except requests.exceptions.Timeout:
        return jsonify({'error': 'Request timed out. Try again.'}), 504
    except requests.exceptions.RequestException as e:
        return jsonify({'error': f'Failed to fetch METAR: {e}'}), 502


if __name__ == '__main__':
    app.run(debug=True)
