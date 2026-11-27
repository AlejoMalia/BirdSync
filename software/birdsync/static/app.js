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
    tile(t('at_home'), s.present ? t('yes') : t('no')),
    tile(t('visits_today'), fmt((status.activity || {}).visits_today, 0)),
  );
  renderSmart();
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

const speciesName = (code) => t('species_' + code);
const when = (ts) => new Date(ts * 1000).toLocaleString(lang, { dateStyle: 'short', timeStyle: 'short' });

function renderSmart() {
  const s = status.state;
  const p = status.profile || {};
  const a = status.activity || {};
  const active = s.alerts && s.alerts !== 'none' ? String(s.alerts).split(',') : [];
  $('alerts').replaceChildren(...active.map((code) => el('p', { class: 'notice' },
    el('b', {}, `⚠ ${t('alert_' + code)}. `), t('advice_' + code))));

  let who = t('resident_unknown');
  if (p.resident && p.resident !== 'generic') who = speciesName(p.resident);
  $('residentState').textContent = `${who} · ${t('phase_' + (p.phase || 'unknown'))}`;
  const facts = [];
  if (p.species === 'auto' && p.candidate && p.candidate !== 'generic') {
    facts.push(`${t('best_guess')}: ${speciesName(p.candidate)} (${p.conf} %)`);
  }
  if (p.weights) facts.push(`${t('median_weight')}: ${fmt(p.median_g)} g (${p.weights} ${t('visits_word')})`);
  if (p.votes) facts.push(`${t('picture_votes')}: ${fmt(p.votes)}`);
  if (a.last_visit) facts.push(`${t('last_visit')}: ${when(a.last_visit)}`);
  facts.push(`${t('sensor_every')} ${p.interval_min} min · ${t('heat_limit')} ${p.hot_c} °C`);
  $('residentFacts').textContent = facts.join(' · ');
  $('residentNote').textContent = status.model ? t('model_note') : t('no_model_note');

  const rows = (status.alerts || []).slice().reverse();
  const table = el('table', {}, el('tr', {}, el('th', {}, t('alert_word')),
    el('th', {}, t('started')), el('th', {}, t('ended'))));
  for (const r of rows) {
    table.append(el('tr', {}, el('td', {}, t('alert_' + r.code)), el('td', {}, when(r.start)),
      el('td', {}, r.end ? when(r.end) : t('still_active'))));
  }
  $('alertLog').replaceChildren(rows.length ? table : el('p', { class: 'muted' }, t('no_alerts')));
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

function chart(rows, title, unit, series, opts = {}) {
  const xText = opts.tick || timeLabel;
  const rowText = opts.row || ((r) => new Date(r.t * 1000).toLocaleString(lang));
  rows = rows.filter((r) => series.some((s) => r[s.key] !== null));
  if (!rows.length) return el('div', {});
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
      'text-anchor': i === 0 ? 'start' : i === 4 ? 'end' : 'middle' }, xText(v)));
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
    tip.replaceChildren(el('div', {}, rowText(best)),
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
  for (const r of (opts.allRows ? rows : rows.slice(-100).reverse())) {
    table.append(el('tr', {}, el('td', {}, rowText(r)),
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
  loadPower();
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
      chart(rows, t('visits_chart'), t('visits_word'), [{ key: 'visits', label: t('visits_word') }]),
      chart(rows.map((r) => ({ ...r, present_min: r.present_s === null ? null : r.present_s / 60 })),
        t('presence_chart'), 'min', [{ key: 'present_min', label: t('presence_chart') }]),
      chart(rows, t('solar_power'), 'W', [{ key: 'solar_w', label: t('solar_power') }]),
    );
  } catch (e) { fail(e); }
}

/* ------------------------------------------------------------- voltage */
let picked = null;

function sessionNotes(s) {
  const notes = [];
  if (s.open) notes.push(t('session_running'));
  if (s.flags & 1) notes.push(`${t('flag_low')} (${fmt(s.low_ms, 0)} ms)`);
  if (s.flags & 8) notes.push(t('flag_brownout'));
  else if (s.flags & 2) notes.push(t('flag_esp'));
  if (s.flags & 4) notes.push(t('flag_pi'));
  return notes.join(' · ') || '–';
}

async function loadPower() {
  try {
    const { sessions, warn_mv: warn } = await api('api/power');
    if (!sessions.length) {
      $('powerLog').replaceChildren(el('p', { class: 'muted' }, t('power_none')));
      $('sessionPick').hidden = true;
      $('powerCharts').replaceChildren();
      return;
    }
    const head = ['started', 'power_length', 'power_rest', 'power_min', 'power_drop', 'power_during',
      'power_peak', 'power_gap', 'power_notes'];
    const table = el('table', {}, el('tr', {}, ...head.map((k) => el('th', {}, t(k)))));
    sessions.forEach((s, i) => {
      const older = sessions[i + 1];
      const gap = older ? Math.max(0, s.start - older.start - older.seconds) / 60 : null;
      table.append(el('tr', {}, ...[when(s.start), `${s.seconds} s`, `${s.rest_mv} mV`,
        `${s.min_mv} mV`, `${s.rest_mv - s.min_mv} mV`, t('act_' + s.min_at), `${s.peak_ma} mA`,
        gap === null ? '–' : `${fmt(gap, 0)} min`, sessionNotes(s)].map((v) => el('td', {}, v))));
    });
    $('powerLog').replaceChildren(table);

    const id = (s) => `${s.seq}:${s.start}`;
    const drawable = sessions.filter((s) => s.has_curve);
    if (!drawable.some((s) => id(s) === picked)) picked = drawable.length ? id(drawable[0]) : null;
    $('sessionPick').hidden = !drawable.length;
    $('session').replaceChildren(...drawable.map((s) =>
      el('option', { value: id(s) }, `#${s.seq} · ${when(s.start)}`)));
    if (picked) $('session').value = picked;

    const cards = [];
    const chosen = drawable.find((s) => id(s) === picked);
    if (chosen) {
      const points = (await api(`api/power/curve?seq=${chosen.seq}&start=${chosen.start}`))
        .map((p) => ({ t: p.ms / 1000, mv: p.mv, ma: p.ma, rest: chosen.rest_mv, warn,
          act: p.act }));
      if (points.length) {
        const opts = { tick: (v) => `${fmt(v, 0)} s`, allRows: true,
          row: (r) => `${fmt(r.t, 2)} s · ${t('act_' + r.act)}` };
        cards.push(chart(points, t('power_voltage'), 'mV', [{ key: 'mv', label: t('power_lowest') },
          { key: 'rest', label: t('power_rest') }, { key: 'warn', label: t('power_warning') }], opts),
        chart(points, t('power_current'), 'mA', [{ key: 'ma', label: t('power_current') }], opts));
      }
      const uses = ['boot', 'idle', 'live', 'record', 'audio'].filter((a) => chosen[a + '_mv']);
      const byUse = el('table', {}, el('tr', {}, el('th', {}, t('power_during')),
        el('th', {}, t('power_min')), el('th', {}, t('power_drop'))));
      for (const a of uses) {
        byUse.append(el('tr', {}, el('td', {}, t('act_' + a)), el('td', {}, `${chosen[a + '_mv']} mV`),
          el('td', {}, `${chosen.rest_mv - chosen[a + '_mv']} mV`)));
      }
      cards.push(el('div', { class: 'card' }, el('h2', {}, t('power_by_use')), byUse));
    }
    if (sessions.length > 1) {
      const trend = sessions.slice().reverse().map((s) => ({ t: s.start, rest: s.rest_mv,
        low: s.min_mv }));
      cards.push(chart(trend, t('power_trend'), 'mV', [{ key: 'rest', label: t('power_rest') },
        { key: 'low', label: t('power_lowest') }]));
    }
    $('powerCharts').replaceChildren(...cards);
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
  ['power_trace', 'check'],
  ['sag_mv', 'number', [2500, 3200]],
];
const SMART_FIELDS = [
  ['species', 'select', ['auto', 'generic', 'blue_tit', 'coal_tit', 'crested_tit', 'great_tit',
    'pied_flycatcher', 'tree_sparrow', 'nuthatch', 'house_sparrow']],
  ['hole_mm', 'select', [28, 32, 35]],
  ['hemisphere', 'select', ['north', 'south']],
  ['adapt', 'check'],
  ['activity', 'check'],
  ['bird_min_g', 'number', [3, 30]],
  ['id_photos', 'number', [0, 6]],
];

function formValues() {
  const out = {};
  for (const [key, kind] of [...FIELDS, ...SMART_FIELDS]) {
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
    const build = ([key, kind, range]) => {
      let input;
      if (kind === 'select') {
        const values = range.includes(cfg[key]) ? range : [...range, cfg[key]];
        const text = (v) => ({ sensor_min: `${v} min`, hole_mm: `${v} mm`,
          camera_mode: t('mode_' + v), species: speciesName(v),
          hemisphere: t('hemisphere_' + v) })[key];
        input = el('select', {}, ...values.map((v) => el('option', { value: v }, text(v))));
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
    };
    $('fields').replaceChildren(...FIELDS.map(build));
    $('smartFields').replaceChildren(...SMART_FIELDS.map(build));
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
$('session').addEventListener('change', () => { picked = $('session').value; loadPower(); });
$('forget').addEventListener('click', () => {
  if (window.confirm(t('confirm_forget'))) act('api/resident/reset', {}, 'saved');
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
