"""
Unit tests for app.py — METAR Reader
Run with: python -m pytest test_app.py -v
      or: python -m unittest test_app -v
"""
import unittest
from unittest.mock import patch, MagicMock

from app import (
    parse_wind, parse_visibility, parse_sky,
    parse_temp_dewpoint, parse_altimeter,
    decode_weather, get_flight_category, parse_metar, app,
)


# ---------------------------------------------------------------------------
# parse_wind
# ---------------------------------------------------------------------------
class TestParseWind(unittest.TestCase):
    """
    parse_wind splits a single token like '27015KT' or 'VRB05G20KT' into
    a dict with direction, speed, gust, unit, and a variable placeholder.
    """

    def test_standard_wind(self):
        """270° at 15 kt, no gust."""
        result = parse_wind('27015KT')
        self.assertEqual(result['direction'], '270')
        self.assertEqual(result['speed'], 15)
        self.assertIsNone(result['gust'])
        self.assertEqual(result['unit'], 'KT')

    def test_gusting_wind(self):
        """Wind with a gust component (G22)."""
        result = parse_wind('27015G22KT')
        self.assertEqual(result['speed'], 15)
        self.assertEqual(result['gust'], 22)

    def test_variable_direction(self):
        """VRB = variable direction, no numeric heading."""
        result = parse_wind('VRB05KT')
        self.assertEqual(result['direction'], 'VRB')
        self.assertEqual(result['speed'], 5)
        self.assertIsNone(result['gust'])

    def test_mps_units(self):
        """Some international METARs report wind in metres per second."""
        result = parse_wind('18008MPS')
        self.assertEqual(result['unit'], 'MPS')
        self.assertEqual(result['speed'], 8)

    def test_three_digit_speed(self):
        """High-speed wind with 3-digit speed value."""
        result = parse_wind('360100KT')
        self.assertEqual(result['speed'], 100)

    def test_invalid_token_returns_none(self):
        """A non-wind token should return None, not raise."""
        self.assertIsNone(parse_wind('10SM'))
        self.assertIsNone(parse_wind('KORD'))
        self.assertIsNone(parse_wind(''))


# ---------------------------------------------------------------------------
# parse_visibility
# ---------------------------------------------------------------------------
class TestParseVisibility(unittest.TestCase):
    """
    parse_visibility returns a dict with 'display' (human string) and 'raw'
    (original token) so get_flight_category can re-parse the numeric value.
    """

    def test_cavok(self):
        """CAVOK = ceiling and visibility OK, > 10 km, no significant cloud."""
        result = parse_visibility('CAVOK')
        self.assertIn('CAVOK', result['display'])
        self.assertEqual(result['raw'], 'CAVOK')

    def test_9999(self):
        """9999 metres = visibility > 10 km (ICAO international format)."""
        result = parse_visibility('9999')
        self.assertIn('10+', result['display'])

    def test_statute_miles(self):
        """10SM = 10 statute miles (US format)."""
        result = parse_visibility('10SM')
        self.assertIn('10', result['display'])
        self.assertIn('statute miles', result['display'])

    def test_fractional_sm(self):
        """1/4SM = quarter-mile visibility (very low IFR/LIFR condition)."""
        result = parse_visibility('1/4SM')
        self.assertIn('1/4', result['display'])

    def test_metric_metres(self):
        """800 metres (common at international airports)."""
        result = parse_visibility('0800')
        self.assertIn('800', result['display'])
        self.assertIn('SM', result['display'])

    def test_raw_field_preserved(self):
        """The raw token must be preserved exactly for flight category logic."""
        self.assertEqual(parse_visibility('5SM')['raw'], '5SM')
        self.assertEqual(parse_visibility('9999')['raw'], '9999')


# ---------------------------------------------------------------------------
# parse_sky
# ---------------------------------------------------------------------------
class TestParseSky(unittest.TestCase):
    """
    parse_sky takes a list of sky tokens and returns a list of layer dicts
    with 'coverage' (human label) and 'altitude' (feet, or None for CLR/SKC).
    """

    def test_sky_clear(self):
        """SKC = Sky Clear, no altitude."""
        layers = parse_sky(['SKC'])
        self.assertEqual(len(layers), 1)
        self.assertEqual(layers[0]['coverage'], 'Sky Clear')
        self.assertIsNone(layers[0]['altitude'])

    def test_clr(self):
        """CLR = Clear below 12,000 ft (used by automated stations)."""
        layers = parse_sky(['CLR'])
        self.assertIn('Clear', layers[0]['coverage'])

    def test_altitude_conversion(self):
        """FEW045 → altitude code 045 × 100 = 4,500 ft."""
        layers = parse_sky(['FEW045'])
        self.assertEqual(layers[0]['coverage'], 'Few')
        self.assertEqual(layers[0]['altitude'], 4500)

    def test_multiple_layers(self):
        """Multiple sky layers are returned in order."""
        layers = parse_sky(['FEW015', 'BKN040', 'OVC080'])
        self.assertEqual(len(layers), 3)
        self.assertEqual(layers[1]['coverage'], 'Broken')
        self.assertEqual(layers[2]['altitude'], 8000)

    def test_overcast(self):
        """OVC = Overcast, 8/8 cloud cover."""
        layers = parse_sky(['OVC010'])
        self.assertEqual(layers[0]['coverage'], 'Overcast')
        self.assertEqual(layers[0]['altitude'], 1000)

    def test_vertical_visibility(self):
        """VV = sky obscured, vertical visibility reported instead of ceiling."""
        layers = parse_sky(['VV002'])
        self.assertEqual(layers[0]['coverage'], 'Vertical Visibility')
        self.assertEqual(layers[0]['altitude'], 200)

    def test_empty_input(self):
        """No sky tokens → empty list, no crash."""
        self.assertEqual(parse_sky([]), [])


# ---------------------------------------------------------------------------
# parse_temp_dewpoint
# ---------------------------------------------------------------------------
class TestParseTempDewpoint(unittest.TestCase):
    """
    parse_temp_dewpoint splits 'TEMP/DEWPOINT' tokens.
    Negative values use an 'M' prefix (e.g. M05 = -5°C).
    """

    def test_positive_temps(self):
        """Both temp and dewpoint above zero."""
        temp, dew = parse_temp_dewpoint('22/12')
        self.assertEqual(temp, 22)
        self.assertEqual(dew, 12)

    def test_negative_temp(self):
        """M prefix means minus — M03 → -3°C."""
        temp, dew = parse_temp_dewpoint('M03/M10')
        self.assertEqual(temp, -3)
        self.assertEqual(dew, -10)

    def test_mixed_temps(self):
        """Positive temp, negative dewpoint (dry cold air)."""
        temp, dew = parse_temp_dewpoint('02/M05')
        self.assertEqual(temp, 2)
        self.assertEqual(dew, -5)

    def test_zero_temp(self):
        """Zero degrees — should not be treated as negative."""
        temp, dew = parse_temp_dewpoint('00/00')
        self.assertEqual(temp, 0)
        self.assertEqual(dew, 0)

    def test_invalid_token(self):
        """Malformed token returns (None, None) without raising."""
        temp, dew = parse_temp_dewpoint('KORD')
        self.assertIsNone(temp)
        self.assertIsNone(dew)


# ---------------------------------------------------------------------------
# parse_altimeter
# ---------------------------------------------------------------------------
class TestParseAltimeter(unittest.TestCase):
    """
    parse_altimeter handles two formats:
      A2992 → US format (divide by 100 to get inHg, then convert to hPa)
      Q1013 → International format (value is already hPa, convert to inHg)
    """

    def test_us_format_inches(self):
        """A2992 = 29.92 inHg (standard pressure)."""
        result = parse_altimeter('A2992')
        self.assertAlmostEqual(result['inHg'], 29.92, places=2)
        self.assertAlmostEqual(result['hPa'], 1013.2, delta=1.0)

    def test_international_format_hpa(self):
        """Q1013 = 1013 hPa."""
        result = parse_altimeter('Q1013')
        self.assertEqual(result['hPa'], 1013)
        self.assertAlmostEqual(result['inHg'], 29.92, delta=0.1)

    def test_low_pressure(self):
        """Low pressure system — should still parse correctly."""
        result = parse_altimeter('A2950')
        self.assertAlmostEqual(result['inHg'], 29.50, places=2)

    def test_high_pressure(self):
        """High pressure system."""
        result = parse_altimeter('Q1040')
        self.assertEqual(result['hPa'], 1040)

    def test_unknown_prefix_returns_none(self):
        """Unrecognised prefix → None without raising."""
        self.assertIsNone(parse_altimeter('X1234'))
        self.assertIsNone(parse_altimeter(''))


# ---------------------------------------------------------------------------
# decode_weather
# ---------------------------------------------------------------------------
class TestDecodeWeather(unittest.TestCase):
    """
    decode_weather expands raw weather codes into readable strings.
    Intensity prefixes: - (light), + (heavy), VC (in vicinity).
    Codes are consumed two characters at a time from WEATHER_CODES.
    """

    def test_simple_rain(self):
        self.assertEqual(decode_weather('RA'), 'Rain')

    def test_light_rain(self):
        """-RA = light rain."""
        result = decode_weather('-RA')
        self.assertIn('Light', result)
        self.assertIn('Rain', result)

    def test_heavy_snow(self):
        """+SN = heavy snow."""
        result = decode_weather('+SN')
        self.assertIn('Heavy', result)
        self.assertIn('Snow', result)

    def test_thunderstorm_rain(self):
        """TSRA = thunderstorm with rain (compound code)."""
        result = decode_weather('TSRA')
        self.assertIn('Thunderstorm', result)
        self.assertIn('Rain', result)

    def test_freezing_fog(self):
        """FZFG = freezing fog."""
        result = decode_weather('FZFG')
        self.assertIn('Freezing', result)
        self.assertIn('Fog', result)

    def test_in_vicinity(self):
        """VCSH = showers in the vicinity."""
        result = decode_weather('VCSH')
        self.assertIn('Vicinity', result)
        self.assertIn('Showers', result)

    def test_unknown_code_passthrough(self):
        """Unrecognised codes are returned unchanged."""
        self.assertEqual(decode_weather('XY'), 'XY')

    def test_mist(self):
        self.assertEqual(decode_weather('BR'), 'Mist')

    def test_haze(self):
        self.assertEqual(decode_weather('HZ'), 'Haze')


# ---------------------------------------------------------------------------
# get_flight_category
# ---------------------------------------------------------------------------
class TestFlightCategory(unittest.TestCase):
    """
    Flight categories are determined by the LOWEST ceiling (BKN or OVC)
    and visibility. Whichever gives the WORSE category wins.

    VFR:  ceiling ≥ 3000 ft  AND  vis ≥ 5 SM
    MVFR: ceiling 1000–2999  OR   vis 3–4 SM
    IFR:  ceiling 500–999    OR   vis 1–2 SM
    LIFR: ceiling < 500      OR   vis < 1 SM
    """

    def _vis(self, raw):
        """Helper: build a visibility dict the way parse_metar does."""
        return {'raw': raw}

    def _sky(self, *layers):
        """Helper: build sky layer list from (coverage, altitude) tuples."""
        return [{'coverage': c, 'altitude': a} for c, a in layers]

    def test_vfr(self):
        cat = get_flight_category(self._vis('10SM'), self._sky(('Few', 5000)))
        self.assertEqual(cat, 'VFR')

    def test_mvfr_ceiling(self):
        """Ceiling at 2500 ft → MVFR even with good visibility."""
        cat = get_flight_category(self._vis('10SM'), self._sky(('Broken', 2500)))
        self.assertEqual(cat, 'MVFR')

    def test_mvfr_visibility(self):
        """Visibility 4 SM → MVFR even with high ceiling."""
        cat = get_flight_category(self._vis('4SM'), self._sky(('Few', 5000)))
        self.assertEqual(cat, 'MVFR')

    def test_ifr_ceiling(self):
        """Ceiling at 800 ft → IFR."""
        cat = get_flight_category(self._vis('10SM'), self._sky(('Broken', 800)))
        self.assertEqual(cat, 'IFR')

    def test_ifr_visibility(self):
        """Visibility 1.5 SM → IFR."""
        cat = get_flight_category(self._vis('1 1/2SM'), self._sky(('Few', 5000)))
        self.assertEqual(cat, 'IFR')

    def test_lifr_ceiling(self):
        """Ceiling at 300 ft → LIFR."""
        cat = get_flight_category(self._vis('10SM'), self._sky(('Overcast', 300)))
        self.assertEqual(cat, 'LIFR')

    def test_lifr_visibility(self):
        """Visibility 1/4 SM → LIFR."""
        cat = get_flight_category(self._vis('1/4SM'), self._sky(('Overcast', 5000)))
        self.assertEqual(cat, 'LIFR')

    def test_ceiling_only(self):
        """No visibility data — ceiling alone drives the category."""
        cat = get_flight_category(None, self._sky(('Broken', 600)))
        self.assertEqual(cat, 'IFR')

    def test_visibility_only(self):
        """No sky data — visibility alone drives the category."""
        cat = get_flight_category(self._vis('8SM'), [])
        self.assertEqual(cat, 'VFR')

    def test_cavok_is_vfr(self):
        """CAVOK always implies VFR conditions."""
        cat = get_flight_category(self._vis('CAVOK'), [])
        self.assertEqual(cat, 'VFR')

    def test_9999_is_vfr(self):
        """9999 m visibility (ICAO max) = VFR."""
        cat = get_flight_category(self._vis('9999'), [])
        self.assertEqual(cat, 'VFR')

    def test_few_clouds_not_ceiling(self):
        """FEW clouds are NOT a ceiling — should not trigger IFR alone."""
        cat = get_flight_category(self._vis('10SM'), self._sky(('Few', 500)))
        self.assertEqual(cat, 'VFR')

    def test_scattered_not_ceiling(self):
        """SCT clouds are NOT a ceiling either."""
        cat = get_flight_category(self._vis('10SM'), self._sky(('Scattered', 500)))
        self.assertEqual(cat, 'VFR')

    def test_no_data_defaults_vfr(self):
        """Both None → default to VFR (can't determine otherwise)."""
        cat = get_flight_category(None, [])
        self.assertEqual(cat, 'VFR')


# ---------------------------------------------------------------------------
# parse_metar — integration tests
# ---------------------------------------------------------------------------
class TestParseMetar(unittest.TestCase):
    """
    End-to-end tests for parse_metar. Each test targets a specific
    real-world edge case in the raw METAR format.
    """

    def test_standard_us_metar(self):
        """Typical US METAR with all common fields."""
        raw = 'KORD 131356Z 27015KT 10SM FEW045 SCT250 22/12 A2992 RMK AO2 SLP132'
        r = parse_metar(raw)
        self.assertEqual(r['station'], 'KORD')
        self.assertEqual(r['time'], 'Day 13, 13:56 UTC')
        self.assertEqual(r['wind']['direction'], '270')
        self.assertEqual(r['wind']['speed'], 15)
        self.assertIn('10', r['visibility'])
        self.assertEqual(r['temperature'], 22)
        self.assertEqual(r['dewpoint'], 12)
        self.assertAlmostEqual(r['altimeter']['inHg'], 29.92, places=2)
        self.assertEqual(r['remarks'], 'AO2 SLP132')
        self.assertEqual(r['flight_category'], 'VFR')

    def test_metar_prefix_stripped(self):
        """aviationweather.gov prepends 'METAR ' — must be stripped silently."""
        raw = 'METAR KORD 130651Z 20005KT 10SM CLR 19/14 A2993'
        r = parse_metar(raw)
        self.assertEqual(r['station'], 'KORD')
        self.assertIsNotNone(r['altimeter'])

    def test_speci_prefix_stripped(self):
        """Special observation reports start with 'SPECI '."""
        raw = 'SPECI KORD 130651Z 20005KT 10SM CLR 19/14 A2993'
        r = parse_metar(raw)
        self.assertEqual(r['station'], 'KORD')

    def test_maintenance_flag_stripped(self):
        """A trailing '$' signals station maintenance — must not break parsing."""
        raw = 'METAR KORD 130651Z 20005KT 10SM CLR 19/14 A2993 $'
        r = parse_metar(raw)
        self.assertIsNotNone(r['altimeter'])

    def test_auto_qualifier(self):
        """AUTO means the report is from an automated station, not a human observer."""
        raw = 'EGLL 130720Z AUTO 29013KT 9999 FEW027 15/08 Q1022'
        r = parse_metar(raw)
        self.assertEqual(r['station'], 'EGLL')
        self.assertEqual(r['wind']['speed'], 13)

    def test_gusting_wind(self):
        """G<speed> suffix in the wind token sets the gust field."""
        raw = 'KORD 131356Z 27015G22KT 10SM FEW045 22/12 A2992'
        r = parse_metar(raw)
        self.assertEqual(r['wind']['gust'], 22)

    def test_variable_wind_direction(self):
        """180V260 token after the main wind token gives a variable range."""
        raw = 'KORD 131356Z 22010KT 180V260 10SM SKC 20/10 A2995'
        r = parse_metar(raw)
        self.assertEqual(r['wind']['variable'], '180V260')

    def test_negative_temperatures(self):
        """M-prefixed values are negative — common in cold climates."""
        raw = 'CYYZ 131200Z 36010KT 15SM SKC M05/M12 A3005'
        r = parse_metar(raw)
        self.assertEqual(r['temperature'], -5)
        self.assertEqual(r['dewpoint'], -12)

    def test_international_altimeter(self):
        """Q-format altimeter (hPa) used outside the US."""
        raw = 'EGLL 130720Z 29013KT 9999 FEW027 15/08 Q1022'
        r = parse_metar(raw)
        self.assertEqual(r['altimeter']['hPa'], 1022)

    def test_present_weather_rain(self):
        """RA in the weather field decodes to 'Rain'."""
        raw = 'KORD 131356Z 27010KT 5SM RA OVC020 18/16 A2985'
        r = parse_metar(raw)
        self.assertTrue(any('Rain' in w['decoded'] for w in r['weather']))

    def test_present_weather_heavy_thunderstorm(self):
        """+TSRA = heavy thunderstorm with rain."""
        raw = 'KORD 131356Z 27010KT 2SM +TSRA OVC010 18/16 A2970'
        r = parse_metar(raw)
        self.assertTrue(any('Heavy' in w['decoded'] and 'Rain' in w['decoded']
                            for w in r['weather']))

    def test_multiple_sky_layers(self):
        """Multiple cloud layers in ascending altitude order."""
        raw = 'KORD 131356Z 27010KT 10SM FEW015 BKN040 OVC080 18/16 A2985'
        r = parse_metar(raw)
        self.assertEqual(len(r['sky']), 3)
        self.assertEqual(r['sky'][0]['altitude'], 1500)
        self.assertEqual(r['sky'][1]['altitude'], 4000)
        self.assertEqual(r['sky'][2]['altitude'], 8000)

    def test_cavok(self):
        """CAVOK replaces visibility + sky in one token."""
        raw = 'YSSY 130600Z 18010KT CAVOK 22/10 Q1018'
        r = parse_metar(raw)
        self.assertIn('CAVOK', r['visibility'])
        self.assertEqual(r['flight_category'], 'VFR')

    def test_lifr_conditions(self):
        """Low ceiling + low visibility → LIFR."""
        raw = 'KORD 131356Z 27005KT 1/4SM FG OVC002 08/08 A2980'
        r = parse_metar(raw)
        self.assertEqual(r['flight_category'], 'LIFR')

    def test_remarks_captured(self):
        """Everything after RMK is stored as a single remarks string."""
        raw = 'KORD 131356Z 27015KT 10SM CLR 22/12 A2992 RMK AO2 SLP132 T02170117'
        r = parse_metar(raw)
        self.assertIn('AO2', r['remarks'])
        self.assertIn('SLP132', r['remarks'])

    def test_raw_field_preserved(self):
        """The original raw string must be returned unchanged in 'raw'."""
        raw = 'KORD 131356Z 27015KT 10SM CLR 22/12 A2992'
        r = parse_metar(raw)
        self.assertEqual(r['raw'], raw)


# ---------------------------------------------------------------------------
# Flask route tests
# ---------------------------------------------------------------------------
class TestFlaskRoutes(unittest.TestCase):
    """
    Tests for the HTTP layer. fetch_metar is mocked so no network calls are
    made — routes are tested purely for correct status codes and JSON shape.
    """

    def setUp(self):
        app.testing = True
        self.client = app.test_client()

    def test_index_returns_200(self):
        """The root route should serve the HTML page."""
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)

    @patch('app.fetch_metar')
    def test_valid_icao_returns_200(self, mock_fetch):
        """A valid ICAO with a mocked METAR returns 200 and parsed JSON."""
        mock_fetch.return_value = 'KORD 131356Z 27015KT 10SM CLR 22/12 A2992'
        response = self.client.get('/metar/KORD')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['station'], 'KORD')
        self.assertIn('flight_category', data)

    @patch('app.fetch_metar')
    def test_no_metar_found_returns_404(self, mock_fetch):
        """When fetch_metar returns None (no data), the route returns 404."""
        mock_fetch.return_value = None
        response = self.client.get('/metar/ZZZZ')
        self.assertEqual(response.status_code, 404)
        self.assertIn('error', response.get_json())

    def test_invalid_icao_too_short_returns_400(self):
        """A code shorter than 3 letters is rejected before any network call."""
        response = self.client.get('/metar/K')
        self.assertEqual(response.status_code, 400)

    def test_invalid_icao_with_digits_returns_400(self):
        """ICAO codes are letters only — digits should be rejected."""
        response = self.client.get('/metar/K1RD')
        self.assertEqual(response.status_code, 400)

    @patch('app.fetch_metar')
    def test_network_timeout_returns_504(self, mock_fetch):
        """A requests.Timeout from the upstream API becomes a 504."""
        import requests as req
        mock_fetch.side_effect = req.exceptions.Timeout
        response = self.client.get('/metar/KORD')
        self.assertEqual(response.status_code, 504)

    @patch('app.fetch_metar')
    def test_network_error_returns_502(self, mock_fetch):
        """Any other requests exception becomes a 502."""
        import requests as req
        mock_fetch.side_effect = req.exceptions.ConnectionError('unreachable')
        response = self.client.get('/metar/KORD')
        self.assertEqual(response.status_code, 502)

    @patch('app.fetch_metar')
    def test_icao_is_uppercased(self, mock_fetch):
        """Lowercase input should be uppercased before use."""
        mock_fetch.return_value = 'KORD 131356Z 27015KT 10SM CLR 22/12 A2992'
        response = self.client.get('/metar/kord')
        self.assertEqual(response.status_code, 200)
        mock_fetch.assert_called_once_with('KORD')


if __name__ == '__main__':
    unittest.main(verbosity=2)
