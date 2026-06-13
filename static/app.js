const input   = document.getElementById('icao-input');
const btn     = document.getElementById('search-btn');
const errorEl = document.getElementById('error-msg');
const loadEl  = document.getElementById('loading');
const resultEl = document.getElementById('result');

const show = el => el.classList.remove('hidden');
const hide = el => el.classList.add('hidden');
const set  = (id, val) => { document.getElementById(id).textContent = val ?? '—'; };

function formatWind(w) {
  if (!w) return '—';
  const dir = w.direction === 'VRB' ? 'Variable' : `${w.direction}°`;
  let s = `${dir} at ${w.speed} ${w.unit}`;
  if (w.gust) s += ` (gusting ${w.gust} ${w.unit})`;
  if (w.variable) s += `\nVariable between ${w.variable}`;
  return s;
}

function formatSky(layers) {
  if (!layers || !layers.length) return 'Clear';
  return layers.map(l =>
    l.altitude ? `${l.coverage} at ${l.altitude.toLocaleString()} ft` : l.coverage
  ).join('\n');
}

async function fetchMetar() {
  const icao = input.value.trim().toUpperCase();
  if (icao.length < 3) return;

  hide(errorEl);
  hide(resultEl);
  show(loadEl);

  try {
    const res  = await fetch(`/metar/${encodeURIComponent(icao)}`);
    const data = await res.json();
    hide(loadEl);

    if (!res.ok) {
      errorEl.textContent = data.error || 'Unknown error.';
      show(errorEl);
      return;
    }

    document.getElementById('raw-text').textContent = data.raw;

    const badge = document.getElementById('category-badge');
    badge.textContent = data.flight_category || '—';
    badge.className   = `category-badge ${data.flight_category || ''}`;

    set('val-station', data.station);
    set('val-time',    data.time);
    set('val-wind',    formatWind(data.wind));
    set('val-vis',     data.visibility);
    document.getElementById('val-sky').textContent = formatSky(data.sky);

    set('val-wx', data.weather?.length
      ? data.weather.map(w => w.decoded).join(', ')
      : 'None reported');

    const tc = data.temperature ?? '—';
    const dc = data.dewpoint    ?? '—';
    const tf = data.temperature != null ? Math.round(data.temperature * 9 / 5 + 32) : '—';
    const df = data.dewpoint    != null ? Math.round(data.dewpoint    * 9 / 5 + 32) : '—';
    set('val-temp', `${tc}°C / ${dc}°C  (${tf}°F / ${df}°F)`);

    const alt = data.altimeter;
    set('val-alt', alt ? `${alt.inHg} inHg  (${alt.hPa} hPa)` : '—');

    const remarksCard = document.getElementById('card-remarks');
    if (data.remarks) {
      set('val-remarks', data.remarks);
      show(remarksCard);
    } else {
      hide(remarksCard);
    }

    show(resultEl);
  } catch {
    hide(loadEl);
    errorEl.textContent = 'Network error — is the server running?';
    show(errorEl);
  }
}

btn.addEventListener('click', fetchMetar);
input.addEventListener('keydown', e => { if (e.key === 'Enter') fetchMetar(); });
