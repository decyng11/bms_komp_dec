/**
 * DecSpec EMS — moduł „Energia” w zakładce Wykresy (wykresy jak w panelu Energia Home Assistanta).
 * Ładowany na żądanie przez bms-panel.js (kontrakt modułu: 1). Nie dodawaj tego pliku do zasobów dashboardu ręcznie.
 *
 * Dane: ustawienia panelu Energia (energy/get_prefs) i statystyki długoterminowe recordera — te same, z których korzysta
 * Home Assistant. Gdy panel Energia nie jest skonfigurowany (albo działa wersja bez HA), liczniki EMS. Prognoza PV i złotówki
 * (gdy HA nie ma kosztów) — z usługi bms_komp_dec.energy_dash_get.
 */
(function () {
  'use strict';
  const install = function (BmsPanel, shared) {
    const TC = shared.TC;
    const C = { solar: '#ff9800', gridIn: '#488fc2', gridOut: '#8353d1', batOut: '#4db6ac', batIn: '#f06292', home: '#5c8a3a', gas: '#b0415a', water: '#00bcd4', fc: '#9e9e9e', plus: '#34d399', minus: '#f87171' };
    const DEV_COLORS = ['#4269d0', '#f4bd4a', '#ff725c', '#6cc5b0', '#a463f2', '#ff8ab7', '#3ca951', '#97bbf5', '#9c6b4e', '#9498a0'];
    const MONTHS = ['styczeń', 'luty', 'marzec', 'kwiecień', 'maj', 'czerwiec', 'lipiec', 'sierpień', 'wrzesień', 'październik', 'listopad', 'grudzień'];
    const SHORT = ['sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru'];
    const PRESETS = [['today', 'Dzisiaj'], ['yesterday', 'Wczoraj'], ['week', 'Ten tydzień'], ['month', 'Ten miesiąc'], ['quarter', 'Ten kwartał'], ['year', 'Ten rok'], ['last7', 'Ostatnie 7 dni'], ['last30', 'Ostatnie 30 dni'], ['last12m', 'Ostatnie 12 miesięcy']];
    const esc = (v) => String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const num = (v) => { const n = Number(v); return v === null || v === undefined || v === '' || !isFinite(n) ? null : n; };
    const nf = (v, d) => (num(v) === null ? '—' : Number(v).toLocaleString('pl-PL', { minimumFractionDigits: d, maximumFractionDigits: d }));
    const enTick = (v) => Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 3 });      // opis osi
    const kwh = (v, unit) => nf(v, Math.abs(Number(v) || 0) >= 100 ? 0 : (Math.abs(Number(v) || 0) >= 10 ? 1 : 2)) + ' ' + (unit || 'kWh');
    const zl = (v) => (num(v) === null ? '—' : (Number(v) < -0.004 ? '−' : '') + nf(Math.abs(v), 2) + ' zł');
    const pad = (n) => String(n).padStart(2, '0');
    const dkey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const day0 = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
    const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
    const addMonths = (d, n) => new Date(d.getFullYear(), d.getMonth() + n, 1);
    const fromKey = (k) => { const m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(String(k || '')); return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null; };
    const daysBetween = (a, b) => Math.round((day0(b) - day0(a)) / 86400000) + 1;     // włącznie

    // zakres dla presetu: {start, end} (pełne dni, włącznie) i jednostka przesuwania strzałkami
    const rangeFor = (preset, now) => {
      const t = day0(now);
      if (preset === 'yesterday') return { start: addDays(t, -1), end: addDays(t, -1), unit: 'days' };
      if (preset === 'week') { const s = addDays(t, -((t.getDay() + 6) % 7)); return { start: s, end: addDays(s, 6), unit: 'days' }; }
      if (preset === 'month') return { start: new Date(t.getFullYear(), t.getMonth(), 1), end: new Date(t.getFullYear(), t.getMonth() + 1, 0), unit: 'months', n: 1 };
      if (preset === 'quarter') { const q = Math.floor(t.getMonth() / 3) * 3; return { start: new Date(t.getFullYear(), q, 1), end: new Date(t.getFullYear(), q + 3, 0), unit: 'months', n: 3 }; }
      if (preset === 'year') return { start: new Date(t.getFullYear(), 0, 1), end: new Date(t.getFullYear(), 11, 31), unit: 'months', n: 12 };
      if (preset === 'last7') return { start: addDays(t, -6), end: t, unit: 'days' };
      if (preset === 'last30') return { start: addDays(t, -29), end: t, unit: 'days' };
      if (preset === 'last12m') return { start: addMonths(t, -11), end: new Date(t.getFullYear(), t.getMonth() + 1, 0), unit: 'months', n: 12 };
      return { start: t, end: t, unit: 'days' };
    };
    const shifted = (r, dir) => {
      if (r.unit === 'months') {
        const s = addMonths(r.start, dir * r.n);
        return { start: s, end: new Date(s.getFullYear(), s.getMonth() + r.n, 0), unit: 'months', n: r.n };
      }
      const len = daysBetween(r.start, r.end);
      return { start: addDays(r.start, dir * len), end: addDays(r.end, dir * len), unit: 'days' };
    };
    const periodOf = (r) => { const n = daysBetween(r.start, r.end); return n <= 2 ? 'hour' : (n > 35 ? 'month' : 'day'); };
    const rangeLabel = (r, now) => {
      const a = r.start, b = r.end, y = now.getFullYear();
      const yr = (d) => (d.getFullYear() === y ? '' : ' ' + d.getFullYear());
      const one = (d) => `${d.getDate()} ${SHORT[d.getMonth()]}${yr(d)}`;
      if (dkey(a) === dkey(b)) return dkey(a) === dkey(now) ? 'Dzisiaj' : (dkey(a) === dkey(addDays(now, -1)) ? 'Wczoraj' : one(a));
      if (r.unit === 'months' && r.n === 1) return MONTHS[a.getMonth()] + yr(a);
      if (r.unit === 'months' && r.n === 3 && a.getMonth() % 3 === 0) return `${['I', 'II', 'III', 'IV'][a.getMonth() / 3]} kwartał${yr(a)}`;
      if (r.unit === 'months' && r.n === 12 && a.getMonth() === 0) return String(a.getFullYear());
      if (a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth()) return `${a.getDate()}–${one(b)}`;
      return `${one(a)} – ${one(b)}`;
    };

    // kubełki osi czasu
    const buckets = (r, period) => {
      const out = [];
      if (period === 'hour') {
        for (let d = r.start; d <= r.end; d = addDays(d, 1)) for (let h = 0; h < 24; h++) out.push({ key: dkey(d) + 'T' + pad(h), day: dkey(d), h, label: pad(h) + ':00', tip: `${d.getDate()} ${SHORT[d.getMonth()]}, ${pad(h)}:00–${pad(h + 1)}:00` });
      } else if (period === 'day') {
        for (let d = r.start; d <= r.end; d = addDays(d, 1)) out.push({ key: dkey(d), label: `${d.getDate()}.${pad(d.getMonth() + 1)}`, tip: `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}` });
      } else {
        for (let d = addMonths(r.start, 0); d <= r.end; d = addMonths(d, 1)) out.push({ key: `${d.getFullYear()}-${pad(d.getMonth() + 1)}`, label: SHORT[d.getMonth()], tip: `${MONTHS[d.getMonth()]} ${d.getFullYear()}` });
      }
      return out;
    };
    const keyOf = (ts, period) => {
      const d = new Date(ts);
      if (period === 'hour') return dkey(d) + 'T' + pad(d.getHours());
      if (period === 'day') return dkey(d);
      return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
    };

    // źródła z ustawień panelu Energia (stary układ flow_from/flow_to i nowy ze stat_energy_from/to na źródle „grid”)
    const parsePrefs = (prefs, info) => {
      const src = { solar: [], gridIn: [], gridOut: [], batIn: [], batOut: [], gas: [], water: [], cost: [], comp: [], forecast: [], devices: [] };
      const costOf = (info && info.cost_sensors) || {};
      const push = (a, v) => { if (typeof v === 'string' && v && !a.includes(v)) a.push(v); };
      ((prefs && prefs.energy_sources) || []).forEach((s) => {
        if (!s || typeof s !== 'object') return;
        if (s.type === 'solar') { push(src.solar, s.stat_energy_from); (s.config_entry_solar_forecast || []).forEach((id) => push(src.forecast, id)); }
        else if (s.type === 'battery') { push(src.batOut, s.stat_energy_from); push(src.batIn, s.stat_energy_to); }
        else if (s.type === 'grid') {
          const from = Array.isArray(s.flow_from) ? s.flow_from : (s.stat_energy_from ? [s] : []);
          const to = Array.isArray(s.flow_to) ? s.flow_to : (s.stat_energy_to ? [s] : []);
          from.forEach((f) => { push(src.gridIn, f.stat_energy_from); push(src.cost, f.stat_cost || costOf[f.stat_energy_from]); });
          to.forEach((f) => { push(src.gridOut, f.stat_energy_to); push(src.comp, f.stat_compensation || costOf[f.stat_energy_to]); });
        } else if (s.type === 'gas' || s.type === 'water') { push(src[s.type], s.stat_energy_from); }
      });
      ((prefs && prefs.device_consumption) || []).forEach((d) => { if (d && typeof d.stat_consumption === 'string') src.devices.push({ id: d.stat_consumption, name: d.name || '', parent: d.included_in_stat || '' }); });
      return src;
    };

    // podział energii w kubełku — tak jak liczy panel Energia w HA
    const split = (v) => {
      const solar = Math.max(0, v.solar), gi = Math.max(0, v.gridIn), go = Math.max(0, v.gridOut), bi = Math.max(0, v.batIn), bo = Math.max(0, v.batOut);
      const gridToBat = Math.max(0, Math.min(bi - solar, gi));
      const batToGrid = Math.max(0, Math.min(bo, go - solar));
      const solarToBat = Math.max(0, Math.min(solar, bi - gridToBat));
      const solarToGrid = Math.max(0, Math.min(solar - solarToBat, go - batToGrid));
      const usedSolar = Math.max(0, solar - solarToBat - solarToGrid);
      const usedGrid = Math.max(0, gi - gridToBat);
      const usedBat = Math.max(0, bo - batToGrid);
      return { gridToBat, batToGrid, solarToBat, solarToGrid, usedSolar, usedGrid, usedBat, home: usedSolar + usedGrid + usedBat };
    };
    const SPLIT_KEYS = ['gridToBat', 'batToGrid', 'solarToBat', 'solarToGrid', 'usedSolar', 'usedGrid', 'usedBat', 'home'];
    const BASE_KEYS = ['solar', 'gridIn', 'gridOut', 'batIn', 'batOut', 'gas', 'water', 'cost', 'comp'];

    // zsumowane serie dla zakresu: rows[i] = {solar, gridIn, …, + podział}, totals, devices
    const summarise = (stats, src, r, period) => {
      const bk = buckets(r, period), idx = {}; bk.forEach((b, i) => { idx[b.key] = i; });
      const rows = bk.map(() => { const o = {}; BASE_KEYS.forEach((k) => { o[k] = 0; }); return o; });
      const has = {};
      const addTo = (id, fn) => ((stats && stats[id]) || []).forEach((row) => {
        const v = num(row.change); if (v === null) return;
        const i = idx[keyOf(row.start, period)]; if (i === undefined) return;
        fn(i, v);
      });
      BASE_KEYS.forEach((k) => (src[k] || []).forEach((id) => addTo(id, (i, v) => { rows[i][k] += v; has[k] = true; })));
      const devices = src.devices.map((d) => {
        const values = bk.map(() => 0); let total = 0;
        addTo(d.id, (i, v) => { values[i] += v; total += v; });
        return Object.assign({}, d, { values, total });
      });
      rows.forEach((row) => Object.assign(row, split(row)));
      const totals = {};
      BASE_KEYS.concat(SPLIT_KEYS).forEach((k) => { totals[k] = rows.reduce((a, row) => a + row[k], 0); });
      return { bk, rows, totals, devices, has };
    };

    Object.assign(BmsPanel.prototype, {
      _enS() {
        if (!this._en) this._en = { preset: 'today', range: rangeFor('today', new Date()), compare: false, data: null, at: 0, loading: false, err: '', menu: false, charts: [], seq: 0 };
        return this._en;
      },
      // wywoływane przy wejściu w zakładkę i przy każdej aktualizacji stanów (tanie, gdy nic się nie zmieniło)
      _enRender() {
        const root = this._el('energyRoot'); if (!root || !this._hass) return;
        if (this._enPending) { const p = this._enPending; this._enPending = null; this._enShow(p[0], p[1], p[2]); }
        const s = this._enS(), now = new Date();
        if (!root.dataset.built) { root.dataset.built = '1'; this._enShell(root); }
        // „Dzisiaj” po północy i presety bieżące przesuwają się razem z zegarem
        if (s.preset && s.preset !== 'custom') {
          const r = rangeFor(s.preset, now);
          if (dkey(r.start) !== dkey(s.range.start) || dkey(r.end) !== dkey(s.range.end)) { s.range = r; this._enDrop(); }
        }
        const live = day0(s.range.end) >= day0(now);
        const stale = !s.data || (live && Date.now() - s.at > 300000) || s.at === 0;
        if (stale && !s.loading && !(s.err && Date.now() - s.at < 30000)) this._enLoad();
        this._enPaint();
      },
      _enShell(root) {
        root.innerHTML = `<div class="en-bar" role="toolbar" aria-label="Wybór okresu">
            <button type="button" class="en-b" data-en="now">Teraz</button>
            <button type="button" class="en-b en-arrow" data-en="prev" aria-label="Poprzedni okres">‹</button>
            <button type="button" class="en-b en-label" data-en="menu" aria-haspopup="true" aria-expanded="false"></button>
            <button type="button" class="en-b en-arrow" data-en="next" aria-label="Następny okres">›</button>
            <button type="button" class="en-b" data-en="cmp" aria-pressed="false">Porównaj</button>
          </div>
          <div class="en-menu" hidden>
            <div class="en-presets">${PRESETS.map(([k, l]) => `<button type="button" data-en="preset" data-v="${k}">${l}</button>`).join('')}</div>
            <div class="en-custom"><label>Od <input type="date" data-en-from></label><label>Do <input type="date" data-en-to></label><button type="button" class="en-b" data-en="apply">Pokaż</button></div>
          </div>
          <div class="en-body"><div class="chart-empty">Ładowanie…</div></div>`;
        root.addEventListener('click', (ev) => {
          const b = ev.target && ev.target.closest ? ev.target.closest('[data-en]') : null; if (!b) return;
          this._enAct(b.dataset.en, b.dataset.v);
        });
      },
      _enAct(act, v) {
        const s = this._enS(), root = this._el('energyRoot'), now = new Date();
        const set = (range, preset) => { s.range = range; s.preset = preset; this._enDrop(); s.menu = false; this._enRender(); };
        if (act === 'menu') { s.menu = !s.menu; this._enPaint(); return; }
        if (act === 'preset') { set(rangeFor(v, now), v); return; }
        if (act === 'now') {                                   // bieżący okres tego samego rodzaju
          const n = daysBetween(s.range.start, s.range.end);
          const p = s.range.unit === 'months' ? (s.range.n === 1 ? 'month' : s.range.n === 3 ? 'quarter' : (s.range.start.getMonth() === 0 ? 'year' : 'last12m')) : (n === 1 ? 'today' : n === 7 ? 'week' : n === 30 ? 'last30' : 'today');
          set(rangeFor(p, now), p); return;
        }
        if (act === 'prev' || act === 'next') {
          const r = shifted(s.range, act === 'prev' ? -1 : 1);
          if (act === 'next' && r.start > addDays(now, 1)) return;       // najdalej jutro (prognoza)
          set(r, 'custom'); return;
        }
        if (act === 'cmp') { s.compare = !s.compare; this._enDrop(); this._enRender(); return; }
        if (act === 'apply') {
          let a = fromKey(root.querySelector('[data-en-from]').value), b = fromKey(root.querySelector('[data-en-to]').value);
          if (!a && !b) return;
          a = a || b; b = b || a; if (a > b) { const t = a; a = b; b = t; }
          if (daysBetween(a, b) > 1100) a = addDays(b, -1099);
          set({ start: a, end: b, unit: 'days' }, 'custom'); return;
        }
        if (act === 'retry') { this._enDrop(); this._enRender(); }
      },
      // inny okres: porzuć dane i trwające pobieranie (jego wynik nie może nadpisać nowego wyboru)
      _enDrop() { const s = this._enS(); s.seq++; s.loading = false; s.data = null; s.at = 0; s.err = ''; },
      async _enPrefs() {
        const s = this._enS();
        if (s.prefs !== undefined && Date.now() - s.prefsAt < 600000) return s.prefs;
        let prefs = null, info = null;
        try { prefs = await this._hass.callWS({ type: 'energy/get_prefs' }); } catch (e) { prefs = null; }
        if (prefs) { try { info = await this._hass.callWS({ type: 'energy/info' }); } catch (e) { info = null; } }
        let src = parsePrefs(prefs, info), own = false;
        if (!src.solar.length && !src.gridIn.length && !src.gridOut.length && !src.batIn.length && !src.batOut.length) {
          // panel Energia nieskonfigurowany — liczniki EMS
          const one = (key) => { const e = this._eid('sensor', key); return this._hass.states[e] ? [e] : []; };
          const rest = src;
          src = parsePrefs(null, null);
          src.solar = one('energy_pv_today'); src.gridIn = one('energy_grid_import_today'); src.gridOut = one('energy_grid_export_today');
          src.batIn = one('energy_battery_charge_today'); src.batOut = one('energy_battery_discharge_today');
          src.gas = rest.gas; src.water = rest.water; src.devices = rest.devices; own = true;
        }
        s.prefs = { src, own }; s.prefsAt = Date.now();
        return s.prefs;
      },
      async _enStats(src, r, period) {
        const ids = [];
        BASE_KEYS.forEach((k) => (src[k] || []).forEach((id) => { if (!ids.includes(id)) ids.push(id); }));
        src.devices.forEach((d) => { if (!ids.includes(d.id)) ids.push(d.id); });
        const out = {};
        for (let i = 0; i < ids.length; i += 40) {                  // wersja bez HA przyjmuje najwyżej 40 serii naraz
          const res = await this._hass.callWS({ type: 'recorder/statistics_during_period', start_time: r.start.toISOString(), end_time: addDays(r.end, 1).toISOString(),
            statistic_ids: ids.slice(i, i + 40), period, units: { energy: 'kWh' }, types: ['change'] });
          Object.assign(out, res || {});
        }
        return out;
      },
      // Home Assistant zamyka godzinę dopiero po jej upływie, więc tuż po północy „Dzisiaj” było puste. Godziny bez zapisu
      // składamy ze statystyk 5-minutowych. Zwraca dodatkowe wiersze [{start, change}] dla każdej serii.
      async _enFresh(src) {
        const ids = []; BASE_KEYS.forEach((k) => (src[k] || []).forEach((id) => ids.push(id))); src.devices.forEach((d) => ids.push(d.id));
        const list = [...new Set(ids)], from = new Date(); from.setMinutes(0, 0, 0); from.setHours(from.getHours() - 1);
        const ask = async (period) => {
          const out = {};
          for (let i = 0; i < list.length; i += 40) Object.assign(out, await this._hass.callWS({ type: 'recorder/statistics_during_period', start_time: from.toISOString(), statistic_ids: list.slice(i, i + 40), period, units: { energy: 'kWh' }, types: ['change'] }) || {});
          return out;
        };
        const hourOf = (row) => Math.floor(new Date(row.start).getTime() / 3600000);
        try {
          const [five, hour] = await Promise.all([ask('5minute'), ask('hour')]), out = {};
          list.forEach((id) => {
            const done = new Set((hour[id] || []).map(hourOf)), sums = {};
            (five[id] || []).forEach((row) => { const h = hourOf(row), v = num(row.change); if (!done.has(h) && v !== null) sums[h] = (sums[h] || 0) + v; });
            out[id] = Object.keys(sums).map((h) => ({ start: h * 3600000, change: sums[h] }));
          });
          return out;
        } catch (e) { return {}; }
      },
      async _enExtra(r) {
        try {
          const res = await this._hass.callWS({ type: 'call_service', domain: 'bms_komp_dec', service: 'energy_dash_get', service_data: { start: dkey(r.start), end: dkey(r.end) }, return_response: true });
          return (res && res.response !== undefined ? res.response : res) || {};
        } catch (e) { return { error: String((e && e.message) || e) }; }
      },
      async _enLoad() {
        const s = this._enS();
        const seq = ++s.seq, r = s.range, compare = s.compare, period = periodOf(r);
        s.loading = true;
        try {
          const { src, own } = await this._enPrefs();
          const prev = compare ? shifted(r, -1) : null;
          const live = day0(r.start) <= new Date() && day0(r.end) >= day0(new Date());
          const jobs = [Promise.all([this._enStats(src, r, period), live ? this._enFresh(src) : {}]).then(([a, b]) => { Object.keys(b).forEach((id) => { if (b[id].length) a[id] = (a[id] || []).concat(b[id]); }); return a; }), this._enExtra(r), prev ? this._enStats(src, prev, period) : null, prev ? this._enExtra(prev) : null];
          if (src.forecast.length) jobs.push(this._hass.callWS({ type: 'energy/solar_forecast' }).catch(() => null));
          const [stats, extra, prevStats, prevExtra, haFc] = await Promise.all(jobs);
          if (seq !== s.seq) return;                                 // w międzyczasie wybrano inny okres
          const cur = summarise(stats, src, r, period);
          const data = { r, period, own, src, cur, money: this._enMoney(cur, src, extra, period), fc: this._enForecast(cur, src, extra, haFc, period), prev: null };
          if (prev) { const p = summarise(prevStats, src, prev, period); data.prev = { r: prev, cur: p, money: this._enMoney(p, src, prevExtra, period) }; }
          s.data = data; s.err = '';
          this._enLoadBill();
        } catch (e) {
          if (seq !== s.seq) return;
          s.err = String((e && e.message) || e); console.warn('EMS energy:', e);
        } finally {
          if (seq === s.seq) { s.loading = false; s.at = Date.now(); this._enPaint(); }
        }
      },
      // złotówki w kubełkach: z kosztów panelu Energia, a gdy ich nie ma — z księgi i godzin EMS
      _enMoney(cur, src, extra, period) {
        if (src.cost.length || src.comp.length) return { own: false, rows: cur.rows.map((r) => ({ cost: r.cost, rev: r.comp })) };
        const m = (extra && extra.money) || {};
        const rows = cur.bk.map((b) => {
          if (period === 'hour') { const h = m.hours && m.hours[b.day] && m.hours[b.day][b.h]; return h ? { cost: h[1], rev: h[0] } : { cost: null, rev: null }; }
          if (period === 'day') { const d = m.days && m.days[b.key]; return d ? { cost: d[1], rev: d[0] } : { cost: null, rev: null }; }
          let cost = null, rev = null;
          Object.keys(m.days || {}).forEach((k) => { if (k.slice(0, 7) === b.key) { cost = (cost || 0) + m.days[k][1]; rev = (rev || 0) + m.days[k][0]; } });
          return { cost, rev };
        });
        return { own: true, rows };
      },
      // prognoza PV w kubełkach: z prognozy panelu Energia (gdy jest), inaczej zapisana/bieżąca prognoza EMS
      _enForecast(cur, src, extra, haFc, period) {
        const wh = {};
        if (haFc) src.forecast.forEach((id) => {
          Object.entries((haFc[id] && haFc[id].wh_hours) || {}).forEach(([ts, v]) => { const k = keyOf(ts, period); if (num(v) !== null) wh[k] = (wh[k] || 0) + Number(v) / 1000; });
        });
        const f = (extra && extra.forecast) || {};
        const rows = cur.bk.map((b) => {
          if (wh[b.key] !== undefined) return wh[b.key];
          if (period === 'hour') { const h = f.hours && f.hours[b.day]; return h ? num(h[b.h]) : null; }
          if (period === 'day') return f.days ? num(f.days[b.key]) : null;
          let sum = null; Object.keys(f.days || {}).forEach((k) => { if (k.slice(0, 7) === b.key && num(f.days[k]) !== null) sum = (sum || 0) + Number(f.days[k]); });
          return sum;
        });
        return rows.some((v) => v !== null) ? rows : null;
      },
      async _enLoadBill() {
        const s = this._enS();
        if (!this._billTabOn() || (s.billAt && Date.now() - s.billAt < 600000)) return;
        s.billAt = Date.now();
        try {
          const res = await this._hass.callWS({ type: 'call_service', domain: 'bms_komp_dec', service: 'energybill_get', service_data: {}, return_response: true });
          s.bill = (res && res.response !== undefined ? res.response : res) || null;
          s.paintKey = ''; this._enPaint();
        } catch (e) { s.bill = null; }
      },

      _enPaint() {
        const root = this._el('energyRoot'); if (!root) return;
        const s = this._enS(), now = new Date();
        const label = root.querySelector('[data-en="menu"]');
        const txt = rangeLabel(s.range, now) + ' ▾'; if (label.textContent !== txt) label.textContent = txt;
        label.setAttribute('aria-expanded', s.menu ? 'true' : 'false');
        const menu = root.querySelector('.en-menu'); if (menu.hidden === s.menu) {
          menu.hidden = !s.menu;
          if (s.menu) { root.querySelector('[data-en-from]').value = dkey(s.range.start); root.querySelector('[data-en-to]').value = dkey(s.range.end); }
        }
        root.querySelectorAll('[data-en="preset"]').forEach((b) => b.classList.toggle('on', b.dataset.v === s.preset));
        const cmp = root.querySelector('[data-en="cmp"]'); cmp.classList.toggle('on', s.compare); cmp.setAttribute('aria-pressed', s.compare ? 'true' : 'false');
        const body = root.querySelector('.en-body');
        const ready = this._chartReady();
        if (!ready && s.data) { if (!s.chartWait) s.chartWait = setTimeout(() => { s.chartWait = null; this._enPaint(); }, 500); }
        if (!s.data) {
          const msg = s.err ? `<div class="chart-empty">Nie udało się wczytać danych: ${esc(s.err)}<br><button type="button" class="en-b" data-en="retry">Spróbuj ponownie</button></div>` : '<div class="chart-empty">Ładowanie…</div>';
          if (s.paintKey !== msg) { s.paintKey = msg; this._enDestroy(); body.innerHTML = msg; }
          return;
        }
        // rysujemy tylko widoczne (w ukrytym elemencie płótna mają zerową szerokość)
        if (!root.offsetParent) return;
        const key = `${s.seq}|${s.at}|${TC('text')}|${ready}`;
        if (s.paintKey === key) return;
        s.paintKey = key;
        this._enDestroy();
        body.innerHTML = this._enHtml(s.data, s);
        if (ready) this._enCharts(s.data, s);
      },
      _enDestroy() {
        const s = this._enS();
        s.charts.forEach((c) => { try { c.destroy(); } catch (e) { /* już zniszczony */ } }); s.charts = [];
      },
      _enName(id, name) {
        if (name) return name;
        const st = this._hass.states[id];
        return (st && st.attributes && st.attributes.friendly_name) || id;
      },
      _enHtml(d, s) {
        const t = d.cur.totals, has = d.cur.has;
        const unitOf = (ids, def) => { const st = ids.length && this._hass.states[ids[0]]; return (st && st.attributes && st.attributes.unit_of_measurement) || def; };
        const card = (id, title, inner, sub) => `<div class="chart-card en-card" data-card="${id}"><div class="chart-head"><span>${title}</span>${sub ? `<span class="sub">${sub}</span>` : ''}</div>${inner}</div>`;
        const chart = (id, h) => `<div class="en-chart" style="height:${h || 240}px;"><canvas data-chart="${id}" role="img" aria-label="Wykres"></canvas></div>`;
        const leg = (items) => `<div class="en-leg">${items.map(([c, l]) => `<span><i style="background:${c}"></i>${esc(l)}</span>`).join('')}</div>`;
        const anything = BASE_KEYS.some((k) => has[k]) || d.cur.devices.some((x) => x.total > 0);
        let h = '';
        if (d.own) h += '<div class="en-note">Panel Energia w Home Assistant nie jest skonfigurowany — wykresy liczą z liczników EMS.</div>';
        if (!anything) { const now = new Date(); h += dkey(d.r.end) >= dkey(now) && now.getHours() < 1 ? '<div class="en-note">Nowy dzień dopiero się zaczął. Pierwsze dane pojawią się po kilku minutach. <button type="button" class="en-b" data-en="preset" data-v="yesterday">Pokaż wczoraj</button></div>' : '<div class="en-note">Brak zapisanych statystyk z tego okresu.</div>'; }

        h += card('dist', 'Dystrybucja energii', this._enDistribution(t));

        const moneyRows = d.money.rows;
        const sum = (k) => moneyRows.reduce((a, r) => (r[k] === null ? a : (a || 0) + r[k]), null);
        const cost = sum('cost'), rev = sum('rev');
        const row = (c, label, val, money, unit) => `<tr><td><i style="background:${c}"></i>${label}</td><td>${kwh(val, unit)}</td><td>${money === undefined ? '' : money}</td></tr>`;
        let rows = row(C.solar, 'Produkcja PV', t.solar)
          + row(C.batOut, 'Z baterii', t.batOut) + row(C.batIn, 'Do baterii', -t.batIn)
          + row(C.gridIn, 'Pobór z sieci', t.gridIn, zl(cost)) + row(C.gridOut, 'Oddane do sieci', -t.gridOut, zl(rev === null ? null : -rev));
        if (d.src.gas.length) rows += row(C.gas, 'Gaz', t.gas, undefined, unitOf(d.src.gas, 'm³'));
        if (d.src.water.length) rows += row(C.water, 'Woda', t.water, undefined, unitOf(d.src.water, 'l'));
        const net = cost === null && rev === null ? null : (cost || 0) - (rev || 0);
        h += card('sources', 'Źródła', `<table class="en-tbl"><thead><tr><th>Źródło</th><th>Energia</th><th>Koszt</th></tr></thead><tbody>${rows}
            <tr class="en-sum"><td>Zużycie domu</td><td>${kwh(t.home)}</td><td>${zl(net)}</td></tr></tbody></table>`
          + (d.money.own && net !== null ? '<div class="en-note">Koszt z cen i liczników EMS (bez opłat stałych). Minus = zarobek.</div>' : ''));

        const fcSum = d.fc ? d.fc.reduce((a, v) => a + (v || 0), 0) : null;
        h += card('solar', 'Produkcja słoneczna', chart('solar') + leg([[C.solar, 'produkcja']].concat(d.fc ? [[C.fc, 'prognoza']] : []).concat(d.prev ? [['rgba(255,152,0,.35)', 'poprzedni okres']] : [])),
          kwh(t.solar) + (fcSum !== null ? ` · prognoza ${kwh(fcSum)}` : ''));
        h += card('usage', 'Zużycie energii', chart('usage', 280) + leg([[C.solar, 'z PV'], [C.gridIn, 'z sieci'], [C.batOut, 'z baterii'], [C.gridOut, 'oddane'], [C.batIn, 'do baterii']]), kwh(t.home));
        h += card('money', 'Bilans w złotówkach', net === null && !(d.prev && d.prev.money.rows.some((r) => r.cost !== null || r.rev !== null))
          ? '<div class="chart-empty">Brak zapisanych cen i liczników EMS dla tego okresu.</div>' : chart('money', 220) + leg([[C.plus, 'na plusie'], [C.minus, 'dopłata']].concat(d.prev ? [['rgba(148,148,148,.45)', 'poprzedni okres']] : [])),
          net === null ? '—' : (net <= 0 ? 'zarobek ' + zl(-net) : 'koszt ' + zl(net)));
        h += this._enBillCard(s, card, chart);
        if (d.src.gas.length) h += card('gas', 'Gaz', chart('gas', 200), kwh(t.gas, unitOf(d.src.gas, 'm³')));
        if (d.src.water.length) h += card('water', 'Woda', chart('water', 200), kwh(t.water, unitOf(d.src.water, 'l')));
        h += card('sankey', 'Przepływ energii w okresie', this._enSankey(d));
        const devs = d.cur.devices.filter((x) => x.total > 0.001);
        if (devs.length) {
          h += card('devices', 'Urządzenia — razem', chart('devices', Math.max(160, Math.min(devs.length, 12) * 28 + 40)));
          h += card('devdetail', 'Urządzenia — w czasie', chart('devdetail', 260) + leg(this._enDevTop(d).map((x, i) => [DEV_COLORS[i % DEV_COLORS.length], this._enName(x.id, x.name)]).concat([['rgba(148,148,148,.5)', 'reszta domu']])));
        }
        h += card('gauges', 'Wskaźniki', this._enGauges(t));
        return h;
      },
      _enBillCard(s, card, chart) {
        const b = s.bill;
        if (!b || !this._billTabOn() || !(Array.isArray(b.history) && b.history.length)) return '';
        return card('bill', 'Rachunek — okresy rozliczeniowe', chart('bill', 200) + (b.forecast && b.current ? '<div class="en-note">Jaśniejszy słupek: prognoza bieżącego okresu.</div>' : ''));
      },
      // schemat jak „Dystrybucja energii” w HA
      _enDistribution(t) {
        const home = t.home;
        const node = (x, y, col, icon, lines, name, below) => `<g transform="translate(${x} ${y})"><circle r="40" fill="none" stroke="${col}" stroke-width="2.5"/>
          ${pic(icon, col)}${lines.map((l, i) => `<text y="${6 + i * 15}" text-anchor="middle" font-size="${lines.length > 1 ? 10.5 : 12}" font-weight="600" fill="${l[1] || 'currentColor'}">${l[0]}</text>`).join('')}
          <text y="${below ? 58 : -50}" text-anchor="middle" font-size="12" fill="var(--muted)">${name}</text></g>`;
        const ICON = { sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4', grid: 'M12 2.5 8 21.5M12 2.5l4 19M5 7.5h14M6.5 12h11M5 7.5v2M19 7.5v2M6.5 12v2M17.5 12v2M10.6 9.5l3.8 5M13.4 9.5l-3.8 5M9.3 16l5.6 5.2M14.7 16l-5.6 5.2', home: 'M3.5 11.5 12 4l8.5 7.5M6 9.8V20h12V9.8M10 20v-5.5h4V20', bat: 'M7 6.5h10a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1v-13a1 1 0 0 1 1-1zM10 6.5v-3h4v3M12.6 10l-2.4 4h3.6l-2.4 4' };
        const pic = (k, col) => `<g transform="translate(-10 -33) scale(.84)" fill="none" stroke="${col}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${ICON[k]}"/></g>`;
        const flows = [   // linie kończą się na brzegu kółek, nie pod napisami
          ['M160 101 C160 145 195 162 233 168', t.usedSolar, C.solar], ['M145 101 C145 145 120 163 84 168', t.solarToGrid, C.gridOut], ['M152 102 L152 230', t.solarToBat, C.batIn],
          ['M88 182 L230 182', t.usedGrid, C.gridIn], ['M178 240 C185 205 205 197 233 196', t.usedBat, C.batOut], ['M85 199 C112 200 132 210 137 233', t.gridToBat, C.gridIn], ['M124 242 C118 220 100 210 79 209', t.batToGrid, C.gridOut],
        ];
        const max = Math.max(0.001, ...flows.map((f) => f[1]));
        const still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        const paths = flows.filter((f) => f[1] > 0.005).map((f) => `<path d="${f[0]}" fill="none" stroke="${f[2]}" stroke-width="1.8" opacity=".75"/>`
          + (still ? '' : `<circle r="${(2.5 + 2 * f[1] / max).toFixed(1)}" fill="${f[2]}"><animateMotion dur="${(1.6 + 3 * (1 - f[1] / max)).toFixed(1)}s" repeatCount="indefinite" path="${f[0]}"/></circle>`)).join('');
        // obwód domu pokolorowany proporcjonalnie do źródeł
        let off = 0; const R = 40, L = 2 * Math.PI * R;
        const ring = home > 0.005 ? [[t.usedSolar, C.solar], [t.usedBat, C.batOut], [t.usedGrid, C.gridIn]].filter((p) => p[0] > 0.005).map(([v, col]) => {
          const len = v / home * L, seg = `<circle r="${R}" fill="none" stroke="${col}" stroke-width="3" stroke-dasharray="${len.toFixed(1)} ${(L - len).toFixed(1)}" stroke-dashoffset="${(-off).toFixed(1)}" transform="rotate(-90)"/>`;
          off += len; return seg;
        }).join('') : '';
        return `<svg class="en-dist" viewBox="0 0 320 320" role="img" aria-label="Dystrybucja energii: PV ${kwh(t.solar)}, z sieci ${kwh(t.gridIn)}, do sieci ${kwh(t.gridOut)}, dom ${kwh(home)}">${paths}
          ${node(152, 62, C.solar, 'sun', [[kwh(t.solar)]], 'PV', false)}
          ${node(48, 186, C.gridIn, 'grid', [['← ' + kwh(t.gridOut), C.gridOut], ['→ ' + kwh(t.gridIn), C.gridIn]], 'Sieć', true)}
          <g transform="translate(270 182)">${ring || `<circle r="${R}" fill="none" stroke="var(--line)" stroke-width="2.5"/>`}${pic('home', 'var(--text2)')}<text y="8" text-anchor="middle" font-size="12" font-weight="600" fill="currentColor">${kwh(home)}</text><text y="58" text-anchor="middle" font-size="12" fill="var(--muted)">Dom</text></g>
          ${node(152, 270, C.batOut, 'bat', [['↓ ' + kwh(t.batIn), C.batIn], ['↑ ' + kwh(t.batOut), C.batOut]], '', true)}
        </svg>`;
      },
      _enDevTop(d) { return d.cur.devices.filter((x) => x.total > 0.001).sort((a, b) => b.total - a.total).slice(0, 9); },
      // wykres Sankeya: źródła → dom / sieć / bateria → urządzenia
      _enSankey(d) {
        const t = d.cur.totals;
        const links = [['s', 'h', t.usedSolar], ['g', 'h', t.usedGrid], ['b', 'h', t.usedBat], ['s', 'bi', t.solarToBat], ['g', 'bi', t.gridToBat], ['s', 'go', t.solarToGrid], ['b', 'go', t.batToGrid]];
        const top = d.cur.devices.filter((x) => x.total > 0.001 && !x.parent).sort((a, b) => b.total - a.total).slice(0, 6);
        const devSum = top.reduce((a, x) => a + x.total, 0);
        const total = links.reduce((a, l) => a + l[2], 0);
        if (total < 0.01) return '<div class="chart-empty">Brak przepływów w tym okresie.</div>';
        const meta = { s: ['PV', C.solar], g: ['Z sieci', C.gridIn], b: ['Z baterii', C.batOut], h: ['Dom', C.home], bi: ['Do baterii', C.batIn], go: ['Do sieci', C.gridOut] };
        top.forEach((x, i) => { meta['d' + i] = [this._enName(x.id, x.name), DEV_COLORS[i % DEV_COLORS.length]]; links.push(['h', 'd' + i, x.total * Math.min(1, t.home / Math.max(devSum, 1e-9))]); });
        const val = {}; links.forEach(([a, b, v]) => { val[a] = val[a] || { out: 0, in: 0 }; val[b] = val[b] || { out: 0, in: 0 }; val[a].out += v; val[b].in += v; });
        const cols = [['s', 'g', 'b'], ['h', 'bi', 'go'], top.map((x, i) => 'd' + i)].map((c) => c.filter((k) => val[k] && Math.max(val[k].in, val[k].out) > 0.005)).filter((c) => c.length);
        const H = 260, GAP = 14, W = 340, NW = 10;
        const size = (k) => Math.max(val[k].in, val[k].out);
        const scale = Math.min(...cols.map((c) => (H - GAP * (c.length - 1)) / c.reduce((a, k) => a + size(k), 0)));
        const pos = {};
        cols.forEach((c, ci) => {
          const x = cols.length === 1 ? 0 : ci * (W - NW) / (cols.length - 1);
          let y = (H - c.reduce((a, k) => a + size(k) * scale, 0) - GAP * (c.length - 1)) / 2;
          c.forEach((k) => { pos[k] = { x, y, h: Math.max(1.5, size(k) * scale), o: y, i: y, ci }; y += size(k) * scale + GAP; });
        });
        let ribbons = '';
        links.forEach(([a, b, v]) => {
          if (v <= 0.005 || !pos[a] || !pos[b]) return;
          const A = pos[a], B = pos[b], th = Math.max(1, v * scale), x1 = A.x + NW, x2 = B.x, m = (x1 + x2) / 2, y1 = A.o, y2 = B.i;
          A.o += v * scale; B.i += v * scale;
          ribbons += `<path d="M${x1} ${y1} C${m} ${y1} ${m} ${y2} ${x2} ${y2} L${x2} ${y2 + th} C${m} ${y2 + th} ${m} ${y1 + th} ${x1} ${y1 + th} Z" fill="${meta[a === 'h' ? b : a][1]}" opacity=".38"><title>${esc(meta[a][0])} → ${esc(meta[b][0])}: ${kwh(v)}</title></path>`;
        });
        const nodes = Object.keys(pos).map((k) => {
          const p = pos[k], right = p.ci === cols.length - 1 && cols.length > 1;
          const tx = right ? p.x - 5 : p.x + NW + 5, anchor = right ? 'end' : 'start';
          const name = meta[k][0].length > 22 ? meta[k][0].slice(0, 21) + '…' : meta[k][0];
          return `<rect x="${p.x}" y="${p.y}" width="${NW}" height="${p.h}" rx="2" fill="${meta[k][1]}"/><text x="${tx}" y="${p.y + p.h / 2 - 2}" text-anchor="${anchor}" font-size="11" font-weight="600" fill="currentColor">${esc(name)}</text><text x="${tx}" y="${p.y + p.h / 2 + 11}" text-anchor="${anchor}" font-size="10" fill="var(--muted)">${kwh(size(k))}</text>`;
        }).join('');
        return `<svg class="en-sankey" viewBox="-2 -8 ${W + 4} ${H + 20}" role="img" aria-label="Przepływ energii ze źródeł do odbiorników">${ribbons}${nodes}</svg>`;
      },
      _enGauges(t) {
        const pct = (v) => Math.max(0, Math.min(100, v));
        const gauge = (val, frac, color, title, sub) => {
          const L = Math.PI * 40;
          return `<div class="en-gauge"><svg viewBox="0 0 100 58" role="img" aria-label="${esc(title)}: ${esc(val)}"><path d="M10 50 A40 40 0 0 1 90 50" fill="none" stroke="var(--line)" stroke-width="10"/>
            ${frac === null ? '' : `<path d="M10 50 A40 40 0 0 1 90 50" fill="none" stroke="${color}" stroke-width="10" stroke-dasharray="${(L * frac).toFixed(1)} ${L.toFixed(1)}"/>`}
            <text x="50" y="50" text-anchor="middle" font-size="14" font-weight="700" fill="currentColor">${esc(val)}</text></svg><div class="en-gt">${title}</div><div class="en-note">${sub}</div></div>`;
        };
        // cały pobór z sieci, także ten, który naładował baterię (tak liczy panel Energia HA i raport EMS); inaczej noc na tanim prądzie udawała własną energię
        const self = t.home > 0.01 ? pct((1 - t.gridIn / t.home) * 100) : null;
        const own = t.solar > 0.01 ? pct((t.solar - t.solarToGrid) / t.solar * 100) : null;
        const net = t.gridOut - t.gridIn, flow = t.gridOut + t.gridIn;
        const col = (v) => (v >= 66 ? C.plus : v >= 33 ? '#ffb300' : C.minus);
        return `<div class="en-gauges">
          ${gauge(self === null ? '—' : Math.round(self) + ' %', self === null ? null : self / 100, col(self), 'Samowystarczalność', t.home > 0.01 && t.gridIn >= t.home ? `z sieci ${kwh(t.gridIn)}, dom zużył ${kwh(t.home)}` : 'tyle zużycia nie pochodzi z sieci')}
          ${gauge(own === null ? '—' : Math.round(own) + ' %', own === null ? null : own / 100, col(own), 'Autokonsumpcja PV', 'tyle produkcji zostało u Ciebie')}
          ${gauge(flow > 0.01 ? kwh(Math.abs(net)) : '—', flow > 0.01 ? Math.abs(net) / flow : null, net >= 0 ? C.gridOut : C.gridIn, 'Bilans z siecią', net >= 0 ? 'więcej oddane niż pobrane' : 'więcej pobrane niż oddane')}
        </div>`;
      },
      _enCharts(d, s) {
        const root = this._el('energyRoot'), rows = d.cur.rows, bk = d.cur.bk, prev = d.prev;
        const labels = bk.map((b) => b.label);
        const r3 = (v) => (v === null || v === undefined ? null : Math.round(v * 1000) / 1000);
        const make = (id, cfg) => {
          const cv = root.querySelector(`canvas[data-chart="${id}"]`); if (!cv) return;
          try { s.charts.push(new window.Chart(cv.getContext('2d'), cfg)); } catch (e) { console.warn('EMS energy chart ' + id, e); }
        };
        const opts = (unit, extra) => {
          const o = {
            responsive: true, maintainAspectRatio: false, animation: { duration: 450 }, interaction: { mode: 'index', intersect: false },
            plugins: { legend: { display: false }, tooltip: { backgroundColor: TC('tip'), titleColor: TC('text'), bodyColor: TC('text2'), borderColor: TC('line'), borderWidth: 1,
              filter: (it) => it.parsed.y !== 0 && it.parsed.y !== null,
              callbacks: { title: (it) => (it.length ? bk[it[0].dataIndex].tip : ''), label: (c) => `${c.dataset.label}: ${nf(Math.abs(c.parsed.y), 2)} ${unit}` } } },
            scales: {
              x: { stacked: true, grid: { display: false }, ticks: { color: TC('muted'), maxRotation: 0, autoSkip: true, autoSkipPadding: 8, font: { size: 10 } } },
              y: { stacked: true, grid: { color: TC('grid') }, ticks: { color: TC('muted'), font: { size: 10 }, callback: (v) => enTick(Math.abs(v)) } },
            },
          };
          return Object.assign(o, extra || {});
        };
        const bar = (label, data, color, stack, more) => Object.assign({ type: 'bar', label, data: data.map(r3), backgroundColor: color, borderRadius: 3, stack, barPercentage: 0.9, categoryPercentage: 0.85 }, more || {});
        const prevAt = (fn) => bk.map((b, i) => (prev && prev.cur.rows[i] ? fn(prev.cur.rows[i], i) : null));

        const solar = [bar('Produkcja', rows.map((r) => r.solar), C.solar, 'now')];
        if (prev) solar.unshift(bar('Poprzedni okres', prevAt((r) => r.solar), 'rgba(255,152,0,.35)', 'prev'));
        if (d.fc) solar.push({ type: 'line', label: 'Prognoza', data: d.fc.map(r3), borderColor: C.fc, borderDash: [6, 4], borderWidth: 2, pointRadius: 0, tension: 0.35, fill: false, stack: 'fc' });
        make('solar', { type: 'bar', data: { labels, datasets: solar }, options: opts('kWh') });

        const neg = (fn) => rows.map((r) => -fn(r));
        const usage = [
          bar('Z PV', rows.map((r) => r.usedSolar), C.solar, 'now'), bar('Z sieci', rows.map((r) => r.usedGrid + r.gridToBat), C.gridIn, 'now'), bar('Z baterii', rows.map((r) => r.usedBat + r.batToGrid), C.batOut, 'now'),
          bar('Oddane do sieci', neg((r) => r.solarToGrid + r.batToGrid), C.gridOut, 'now'), bar('Do baterii', neg((r) => r.solarToBat + r.gridToBat), C.batIn, 'now'),
        ];
        if (prev) usage.push(bar('Poprzednio: zużycie domu', prevAt((r) => r.home), 'rgba(148,148,148,.45)', 'prev'));
        make('usage', { type: 'bar', data: { labels, datasets: usage }, options: opts('kWh') });

        const netOf = (m) => (m && (m.cost !== null || m.rev !== null) ? (m.rev || 0) - (m.cost || 0) : null);
        const money = d.money.rows.map(netOf);
        const md = [bar('Bilans', money, money.map((v) => (v >= 0 ? C.plus : C.minus)), 'now')];
        md[0].backgroundColor = money.map((v) => (v >= 0 ? C.plus : C.minus));
        if (prev) md.unshift(bar('Poprzedni okres', bk.map((b, i) => netOf(prev.money.rows[i])), 'rgba(148,148,148,.45)', 'prev'));
        const mo = opts('zł');
        mo.plugins.tooltip.callbacks.label = (c) => `${c.dataset.label}: ${zl(c.parsed.y)}`;
        mo.scales.y.ticks.callback = (v) => enTick(v);
        make('money', { type: 'bar', data: { labels, datasets: md }, options: mo });

        ['gas', 'water'].forEach((k) => {
          if (!d.src[k].length) return;
          const st = this._hass.states[d.src[k][0]], unit = (st && st.attributes && st.attributes.unit_of_measurement) || (k === 'gas' ? 'm³' : 'l');
          const ds = [bar(k === 'gas' ? 'Gaz' : 'Woda', rows.map((r) => r[k]), C[k], 'now')];
          if (prev) ds.unshift(bar('Poprzedni okres', prevAt((r) => r[k]), 'rgba(148,148,148,.45)', 'prev'));
          make(k, { type: 'bar', data: { labels, datasets: ds }, options: opts(unit) });
        });

        const devs = d.cur.devices.filter((x) => x.total > 0.001).sort((a, b) => b.total - a.total).slice(0, 12);
        if (devs.length) {
          make('devices', { type: 'bar', data: { labels: devs.map((x) => this._enName(x.id, x.name)), datasets: [{ label: 'Energia', data: devs.map((x) => r3(x.total)), backgroundColor: devs.map((x, i) => DEV_COLORS[i % DEV_COLORS.length]), borderRadius: 4 }] },
            options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${nf(c.parsed.x, 2)} kWh` } } },
              scales: { x: { grid: { color: TC('grid') }, ticks: { color: TC('muted') } }, y: { grid: { display: false }, ticks: { color: TC('text2'), font: { size: 11 } } } } } });
          const top = this._enDevTop(d);
          const det = top.map((x, i) => bar(this._enName(x.id, x.name), x.values, DEV_COLORS[i % DEV_COLORS.length], 'now'));
          det.push(bar('Reszta domu', rows.map((r, i) => Math.max(0, r.home - d.cur.devices.filter((x) => !x.parent).reduce((a, x) => a + x.values[i], 0))), 'rgba(148,148,148,.5)', 'now'));
          make('devdetail', { type: 'bar', data: { labels, datasets: det }, options: opts('kWh') });
        }

        const b = s.bill;
        if (b && Array.isArray(b.history) && b.history.length) {
          const list = b.history.map((r) => ({ start: r.start, end: r.end, total: Number(r.total) || 0, fc: false }));
          if (b.forecast && b.current) list.push({ start: b.current.start, end: b.current.end, total: Number(b.forecast.total) || 0, fc: true });
          const short = (k) => { const x = fromKey(String(k).slice(0, 10)); return x ? `${x.getDate()}.${pad(x.getMonth() + 1)}` : String(k); };
          make('bill', { type: 'bar', data: { labels: list.map((r) => short(r.start)), datasets: [{ label: 'Rachunek', data: list.map((r) => r3(r.total)), backgroundColor: list.map((r) => (r.fc ? 'rgba(72,143,194,.4)' : C.gridIn)), borderRadius: 4 }] },
            options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { title: (it) => (it.length ? `${short(list[it[0].dataIndex].start)} – ${short(list[it[0].dataIndex].end)}` : ''), label: (c) => zl(c.parsed.y) + (list[c.dataIndex].fc ? ' (prognoza)' : '') } } },
              scales: { x: { grid: { display: false }, ticks: { color: TC('muted'), font: { size: 10 } } }, y: { grid: { color: TC('grid') }, ticks: { color: TC('muted'), callback: (v) => enTick(v) } } } } });
        }
      },
    });
    // skrót do ustawienia okresu z innych miejsc karty (Zysk, raport miesięczny)
    BmsPanel.prototype._enShow = function (preset, start, end) {
      const s = this._enS();
      if (preset) { s.preset = preset; s.range = rangeFor(preset, new Date()); }
      else if (start && end) { s.preset = 'custom'; s.range = { start: fromKey(start), end: fromKey(end), unit: 'days' }; const a = s.range.start; if (a.getDate() === 1 && dkey(s.range.end) === dkey(new Date(a.getFullYear(), a.getMonth() + 1, 0))) s.range = { start: a, end: s.range.end, unit: 'months', n: 1 }; }
      this._enDrop();
    };
    BmsPanel._enTest = { rangeFor, shifted, periodOf, rangeLabel, buckets, parsePrefs, split, summarise };
  };
  install.contract = 1;
  install.version = '0.9.6.21';
  window.__bmsEnergyInstall = install;
})();
