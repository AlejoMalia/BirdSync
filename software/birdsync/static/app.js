'use strict';
const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') node.className = v;
    else node.setAttribute(k, v);
  }
  node.append(...children);
  return node;
};

let T = {};
let lang = localStorage.getItem('lang') || 'en';
let tab = 'home';
let status = null;
let source = 'indoor';
let hours = 24;
let timer = null;

const t = (key) => T[key] || key;

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-BirdSync': '1' },
    body: JSON.stringify(body),
  };
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && path !== 'api/login') showLogin();
    throw new Error(data.error || res.status);
  }
  return data;
}

function notice(message) {
  $('notice').textContent = message;
  $('notice').hidden = !message;
}
const fail = (e) => notice(t('err_' + e.message) === 'err_' + e.message
  ? `${t('err_generic')} (${e.message})` : t('err_' + e.message));

async function setLanguage(next) {
  lang = next;
  localStorage.setItem('lang', lang);
  T = await (await fetch(`api/i18n?lang=${lang}`)).json();
  document.documentElement.lang = lang;
  $('lang').value = lang;
  for (const node of document.querySelectorAll('[data-i18n]')) {
    node.textContent = t(node.dataset.i18n);
  }
  $('stream').alt = t('live_view');
}

function showLogin() {
  clearInterval(timer);
  timer = null;
  stopStream();
  $('tabs').hidden = true;
  for (const s of document.querySelectorAll('main section')) s.hidden = true;
  $('login').hidden = false;
}

function showTab(next) {
  tab = next;
  notice('');
  for (const s of document.querySelectorAll('main section')) s.hidden = s.id !== tab;
  for (const b of $('tabs').children) b.setAttribute('aria-pressed', b.dataset.tab === tab);
  if (tab !== 'home') stopStream();
  if (tab === 'home' && status) renderHome();
  if (tab === 'history') loadHistory();
  if (tab === 'gallery') loadGallery();
  if (tab === 'settings') loadSettings();
}

/* ---------------------------------------------------------------- home */
function fmt(v, digits = 1) {
  return v === null || v === undefined ? '–'
    : Number(v).toLocaleString(lang, { maximumFractionDigits: digits });
}

function tile(label, value) {
  return el('div', { class: 'tile' }, el('span', {}, label), el('b', {}, value));
}

function renderHome() {
  const s = status.state;
  const x = status.latest || {};
  $('tiles').replaceChildren(
    tile(t('nest_temp'), `${fmt(x.nest_c)} °C`),
    tile(t('nest_humidity'), `${fmt(x.nest_rh, 0)} %`),
    tile(t('outdoor_temp'), `${fmt(x.out_c)} °C`),
    tile(t('weight'), `${fmt(x.weight_g, 0)} g`),
    tile(t('light'), `${fmt(x.lux, 0)} lx`),
    tile(t('energy_level'), t('level_' + s.level)),
  );
  const on = s.reason && s.reason !== 'none';
  const left = s.left_s ? ` · ${Math.floor(s.left_s / 60)}:${String(s.left_s % 60).padStart(2, '0')}` : '';
  $('camState').textContent = on ? t('reason_' + s.reason) + left : t('camera_idle');
  $('camOn').hidden = on;
  $('camOn').disabled = s.level === 'survival';
  $('camMore').hidden = !on;
  $('camOff').hidden = s.reason !== 'ondemand';
  $('live').hidden = !on;
  $('motion').checked = status.motion;
  if (document.activeElement !== $('ir')) $('ir').value = status.ir;
  if (on) startStream(); else stopStream();

  $('banks').replaceChildren(...['a', 'b'].map((k) => {
    const name = k.toUpperCase();
    const roles = [];
    if (s.supply === name) roles.push(t('supplying'));
    if (s.charge === name) roles.push(s.solar_w > 0.05 ? t('charging') : t('next_to_charge'));
    const bar = el('i');
    bar.style.width = `${Math.max(0, Math.min(100, s['soc_' + k]))}%`;
    return el('div', {},
      el('div', { class: 'bank' }, el('span', {}, `${t('bank')} ${name}`),
        el('div', { class: 'meter' }, bar), el('b', {}, `${fmt(s['soc_' + k], 0)} %`)),
      el('div', { class: 'muted' },
        `${fmt(s['volts_' + k], 2)} V · ${fmt(s['temp_' + k])} °C · ${roles.join(' · ') || t('standby')}`));
  }), el('p', { class: 'muted' },
    `${t('solar_now')}: ${fmt(s.solar_w)} W · ${t('sensor_every')} ${s.interval_s / 60} min · ${t('reserve_note')}`));
}

function startStream() {
  if (tab !== 'home' || document.hidden) return;
  const url = `api/stream/${source}.mjpg`;
  if ($('stream').dataset.url !== url) {
    $('stream').dataset.url = url;
    $('stream').src = url;
  }
  for (const b of document.querySelectorAll('.source')) {
    b.setAttribute('aria-pressed', b.dataset.source === source);
  }
}
function stopStream() {
  $('stream').removeAttribute('src');
  delete $('stream').dataset.url;
}

async function refresh() {
  try {
    status = await api('api/status');
  } catch (e) {
    if (e.message !== 'login') fail(e);
    return;
  }
  $('badge').hidden = !status.simulate;
  $('badge').textContent = t('simulation');
  if (status.error) notice(`${t('err_generic')} (${status.error})`);
  else if (status.state.nest_hot) notice(t('alert_hot'));
  else if (status.state.shutdown) notice(t('pi_off'));
  if (tab === 'home') renderHome();
}

/* ------------------------------------------------------------- history */
const SVG = 'http://www.w3.org/2000/svg';
const svg = (tag, attrs, text) => {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
};

function niceTicks(lo, hi) {
  if (hi - lo < 1) { lo -= 1; hi += 1; }
  const raw = (hi - lo) / 4;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw);
  const ticks = [];
  for (let v = Math.floor(lo / step) * step; v < hi + step; v += step) ticks.push(+v.toFixed(6));
  return ticks;
}

function timeLabel(ts) {
  const d = new Date(ts * 1000);
  return hours <= 24 ? d.toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString(lang, { day: 'numeric', month: 'short' });
}

function chart(rows, title, unit, series) {
  const W = 860, H = 210, L = 44, R = 12, Top = 10, B = 24;
  const values = rows.flatMap((r) => series.map((s) => r[s.key])).filter((v) => v !== null);
  const ticks = niceTicks(Math.min(...values), Math.max(...values));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const t0 = rows[0].t, t1 = Math.max(rows[rows.length - 1].t, t0 + 1);
  const X = (v) => L + ((v - t0) / (t1 - t0)) * (W - L - R);
  const Y = (v) => Top + (1 - (v - lo) / (hi - lo)) * (H - Top - B);
  const root = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `${title} (${unit})` });
  for (const v of ticks) {
    root.append(svg('line', { x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: 'var(--grid)' }),
      svg('text', { x: L - 6, y: Y(v) + 4, 'text-anchor': 'end' }, fmt(v)));
  }
  for (let i = 0; i <= 4; i++) {
    const v = t0 + ((t1 - t0) * i) / 4;
    root.append(svg('text', { x: X(v), y: H - 6,
      'text-anchor': i === 0 ? 'start' : i === 4 ? 'end' : 'middle' }, timeLabel(v)));
  }
  series.forEach((s, i) => {
    const d = rows.filter((r) => r[s.key] !== null)
      .map((r, j) => `${j ? 'L' : 'M'}${X(r.t).toFixed(1)},${Y(r[s.key]).toFixed(1)}`).join('');
    root.append(svg('path', { d, fill: 'none', stroke: `var(--s${i + 1})`, 'stroke-width': 2,
      'stroke-linejoin': 'round' }));
  });
  const cross = svg('line', { y1: Top, y2: H - B, stroke: 'var(--axis)', visibility: 'hidden' });
  const dots = series.map((_, i) => svg('circle', { r: 4, fill: `var(--s${i + 1})`,
    stroke: 'var(--surface)', 'stroke-width': 2, visibility: 'hidden' }));
  root.append(cross, ...dots);

  const tip = el('div', { class: 'tooltip' });
  tip.hidden = true;
  const box = el('div', { class: 'chart' }, root, tip);
  root.addEventListener('pointermove', (ev) => {
    const rect = root.getBoundingClientRect();
    const at = t0 + (((ev.clientX - rect.left) / rect.width) * W - L) / (W - L - R) * (t1 - t0);
    let best = rows[0];
    for (const r of rows) if (Math.abs(r.t - at) < Math.abs(best.t - at)) best = r;
    cross.setAttribute('x1', X(best.t));
    cross.setAttribute('x2', X(best.t));
    cross.setAttribute('visibility', 'visible');
    series.forEach((s, i) => {
      dots[i].setAttribute('visibility', best[s.key] === null ? 'hidden' : 'visible');
      dots[i].setAttribute('cx', X(best.t));
      dots[i].setAttribute('cy', Y(best[s.key] ?? lo));
    });
    tip.replaceChildren(el('div', {}, new Date(best.t * 1000).toLocaleString(lang)),
      ...series.map((s) => el('div', {}, `${s.label}: ${fmt(best[s.key])} ${unit}`)));
    tip.hidden = false;
    const px = (X(best.t) / W) * rect.width;
    tip.style.left = `${px > rect.width / 2 ? px - tip.offsetWidth - 10 : px + 10}px`;
    tip.style.top = '8px';
  });
  root.addEventListener('pointerleave', () => {
    tip.hidden = true;
    cross.setAttribute('visibility', 'hidden');
    for (const d of dots) d.setAttribute('visibility', 'hidden');
  });

  const card = el('div', { class: 'card' }, el('h2', {}, `${title} (${unit})`));
  if (series.length > 1) {
    card.append(el('div', { class: 'legend' }, ...series.map((s, i) => {
      const key = el('i');
      key.style.background = `var(--s${i + 1})`;
      return el('span', {}, key, s.label);
    })));
  }
  const table = el('table', {}, el('tr', {}, el('th', {}, t('time')),
    ...series.map((s) => el('th', {}, s.label))));
  for (const r of rows.slice(-100).reverse()) {
    table.append(el('tr', {}, el('td', {}, new Date(r.t * 1000).toLocaleString(lang)),
      ...series.map((s) => el('td', {}, fmt(r[s.key])))));
  }
  card.append(box, el('details', {}, el('summary', {}, t('table')),
    el('div', { class: 'table' }, table)));
  return card;
}

async function loadHistory() {
  for (const b of document.querySelectorAll('.range')) {
    b.setAttribute('aria-pressed', +b.dataset.hours === hours);
  }
  try {
    const rows = await api(`api/history?hours=${hours}`);
    if (!rows.length) {
      $('charts').replaceChildren(el('p', { class: 'muted' }, t('no_data')));
      return;
    }
    const pair = [{ key: 'nest_c', label: t('nest') }, { key: 'out_c', label: t('outdoors') }];
    $('charts').replaceChildren(
      chart(rows, t('temperature'), '°C', pair),
      chart(rows, t('humidity'), '%', [{ key: 'nest_rh', label: t('nest') },
        { key: 'out_rh', label: t('outdoors') }]),
      chart(rows, t('batteries'), '%', [{ key: 'soc_a', label: `${t('bank')} A` },
        { key: 'soc_b', label: `${t('bank')} B` }]),
      chart(rows, t('weight'), 'g', [{ key: 'weight_g', label: t('weight') }]),
      chart(rows, t('solar_power'), 'W', [{ key: 'solar_w', label: t('solar_power') }]),
    );
  } catch (e) { fail(e); }
}

/* ------------------------------------------------------------- gallery */
async function loadGallery() {
  try {
    const names = await api('api/gallery');
    if (!names.length) {
      $('media').replaceChildren(el('p', { class: 'muted' }, t('no_media')));
      return;
    }
    $('media').replaceChildren(...names.map((n) => {
      const view = n.endsWith('.wav') ? el('audio', { controls: '', src: `media/${n}` })
        : el('img', { src: `media/${n}`, loading: 'lazy', alt: n });
      const kind = n.includes('audio') ? t('audio') : n.includes('outdoor') ? t('outdoor') : t('indoor');
      const when = `${n.slice(0, 4)}-${n.slice(4, 6)}-${n.slice(6, 8)} ${n.slice(9, 11)}:${n.slice(11, 13)}`;
      return el('figure', {}, view, el('figcaption', {},
        `${when} · ${kind}${n.includes('motion') ? ' · ' + t('motion_clip') : ''}`));
    }));
  } catch (e) { fail(e); }
}

/* ------------------------------------------------------------ settings */
const FIELDS = [
  ['sensor_min', 'select', [5, 10, 15, 30, 60]],
  ['camera_mode', 'select', ['ondemand', 'scheduled', 'fixed']],
  ['session_min', 'number', [1, 30]],
  ['windows', 'text'],
  ['fixed_hours_normal', 'number', [0, 24]],
  ['ble_period_s', 'number', [10, 600]],
  ['full_pct', 'number', [1, 99]],
  ['normal_pct', 'number', [1, 99]],
  ['saving_pct', 'number', [10, 99]],
  ['reserve_target', 'number', [20, 100]],
  ['nest_alert_c', 'number', [25, 45]],
  ['counter', 'check'],
  ['heat', 'check'],
  ['heat_below_c', 'number', [-20, 15]],
];

function formValues() {
  const out = {};
  for (const [key, kind] of FIELDS) {
    const input = $('f_' + key);
    out[key] = kind === 'check' ? (input.checked ? '1' : '0') : input.value.trim() || 'none';
  }
  out.tz_min = String(-new Date().getTimezoneOffset());
  return out;
}

async function showEstimate() {
  try {
    const e = await api('api/estimate?' + new URLSearchParams(formValues()));
    const days = (d) => (d === null ? t('sun_covers') : `${fmt(d)} ${t('days')}`);
    $('estimate').replaceChildren(el('h2', {}, t('estimate_title')),
      el('div', { class: 'tiles' }, tile(t('wh_day'), `${fmt(e.wh_day, 2)} Wh`),
        tile(t('days_dark'), days(e.days_dark)), tile(t('days_winter'), days(e.days_winter)),
        tile(t('days_summer'), days(e.days_summer))),
      el('div', { class: 'muted' }, t('estimate_note')));
  } catch (e) {
    $('estimate').replaceChildren(el('span', { class: 'muted' }, t('err_invalid')));
  }
}

async function loadSettings() {
  try {
    const cfg = await api('api/config');
    $('fields').replaceChildren(...FIELDS.map(([key, kind, range]) => {
      let input;
      if (kind === 'select') {
        const values = range.includes(cfg[key]) ? range : [...range, cfg[key]];
        input = el('select', {}, ...values.map((v) => el('option', { value: v },
          key === 'sensor_min' ? `${v} min` : t('mode_' + v))));
      } else if (kind === 'check') {
        input = el('input', { type: 'checkbox' });
      } else {
        input = el('input', kind === 'number'
          ? { type: 'number', min: range[0], max: range[1], required: '' }
          : { type: 'text', placeholder: '07:00-07:15,19:00-19:15' });
      }
      input.id = 'f_' + key;
      if (kind === 'check') input.checked = cfg[key] === 1;
      else input.value = key === 'windows' && cfg[key] === 'none' ? '' : cfg[key];
      const label = el('label', kind === 'check' ? { class: 'inline' } : {});
      if (kind === 'check') label.append(input, el('span', {}, t('cfg_' + key)));
      else label.append(el('span', {}, t('cfg_' + key)), input);
      return el('div', {}, label, el('small', {}, t('help_' + key)));
    }));
    showEstimate();
  } catch (e) { fail(e); }
}

/* -------------------------------------------------------------- events */
async function act(path, body, done) {
  try {
    notice('');
    await api(path, body);
    await refresh();
    if (done) notice(t(done));
  } catch (e) { fail(e); }
}

$('login').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  try {
    await api('api/login', { password: $('password').value });
    $('password').value = '';
    start();
  } catch (e) { fail(e); }
});
$('lang').addEventListener('change', async () => {
  await setLanguage($('lang').value);
  if (!$('tabs').hidden) showTab(tab);
});
for (const b of $('tabs').children) b.addEventListener('click', () => showTab(b.dataset.tab));
for (const b of document.querySelectorAll('.source')) {
  b.addEventListener('click', () => { source = b.dataset.source; startStream(); });
}
for (const b of document.querySelectorAll('.range')) {
  b.addEventListener('click', () => { hours = +b.dataset.hours; loadHistory(); });
}
$('camOn').addEventListener('click', () => act('api/camera', { on: true }));
$('camMore').addEventListener('click', () => act('api/camera', { on: true, minutes: 10 }));
$('camOff').addEventListener('click', () => act('api/camera', { on: false }));
$('snap').addEventListener('click', () => act('api/snapshot', { camera: source }, 'saved_gallery'));
$('audio').addEventListener('click', async () => {
  $('audio').disabled = true;
  await act('api/audio', {}, 'saved_gallery');
  $('audio').disabled = false;
});
$('motion').addEventListener('change', () => act('api/options', { motion: $('motion').checked }));
$('ir').addEventListener('change', () => act('api/options', { ir: $('ir').value }));
$('config').addEventListener('input', showEstimate);
$('config').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const values = formValues();
  if (values.camera_mode === 'fixed' && !window.confirm(t('confirm_fixed'))) return;
  try {
    await api('api/config', values);
    await refresh();
    await loadSettings();
    notice(t('saved'));
  } catch (e) { fail(e); }
});
$('tare').addEventListener('click', () => {
  if (window.confirm(t('confirm_tare'))) act('api/tare', {}, 'saved');
});
document.addEventListener('visibilitychange', () => {
  if (document.hidden) stopStream(); else if (!$('tabs').hidden) refresh();
});

async function start() {
  try {
    status = await api('api/status');
  } catch (e) {
    showLogin();
    return;
  }
  $('login').hidden = true;
  $('tabs').hidden = false;
  showTab('home');
  await refresh();
  clearInterval(timer);
  timer = setInterval(() => { if (!document.hidden) refresh(); }, 2000);
}

setLanguage(lang).then(start);
