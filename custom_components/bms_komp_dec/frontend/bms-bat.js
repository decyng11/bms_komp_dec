/**
 * DecSpec EMS — moduł „Baterie BMS”: zakładka z bateriami (ogniwa, temperatury, stan), dodawanie i wykresy w zakładce Wykresy.
 * Ładowany na żądanie przez bms-panel.js (kontrakt modułu: 1). Nie dodawaj tego pliku do zasobów dashboardu ręcznie.
 * Dane liczy integracja (usługa bms_komp_dec.batteries). Panel niczego do baterii nie wysyła.
 */
(function () {
  'use strict';
  const install = function (BmsPanel, shared) {
    void shared;
    const esc = (v) => String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const num = (v) => { const n = Number(v); return v === null || v === undefined || v === '' || !isFinite(n) ? null : n; };
    const nf = (v, d) => (num(v) === null ? '—' : Number(v).toLocaleString('pl-PL', { minimumFractionDigits: d, maximumFractionDigits: d }).replace('-', '−'));
    const u = (v, d, unit) => (num(v) === null ? '—' : `${nf(v, d)} ${unit}`);
    const watt = (w) => { const a = Math.abs(num(w) || 0); return a >= 1000 ? `${nf(a / 1000, 2)} kW` : `${nf(a, 0)} W`; };
    const kwh = (v) => (num(v) === null ? '—' : `${nf(v, Math.abs(v) >= 100 ? 0 : 1)} kWh`);
    const pad = (n) => String(n).padStart(2, '0');
    const errText = (e) => String((e && (e.message || e.code)) || e || 'nieznany błąd').slice(0, 300);
    const plural = (n, a, b, c) => (n === 1 ? a : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? b : c));
    const MONTHS = ['sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru'];
    const COLORS = ['#4b8bf5', '#e0912f', '#22a884', '#c45ab3', '#8a6cf0', '#d9594c', '#5aa0a8', '#9aa03a'];
    const SRC = { ble: ['Bluetooth', '📶'], cable: ['Kabel', '🔌'], ha: ['Home Assistant', '🏠'], mqtt: ['Drugi EMS', '📡'] };
    const STATE = { ok: ['Połączona', 'ok'], connecting: ['Łączę…', ''], lost: ['Brak połączenia', 'bad'], paused: ['Przerwa', 'warn'], off: ['Wyłączona', ''] };
    const hours = (h) => { if (h < 1) return `${Math.max(1, Math.round(h * 60))} min`; const m = Math.round(h * 60); return m >= 600 ? `${Math.round(h)} h` : `${Math.floor(m / 60)} h ${m % 60 ? `${m % 60} min` : ''}`.trim(); };
    const flow = (p) => { const v = num(p); if (v === null) return ['—', '']; if (Math.abs(v) < 15) return ['spoczynek', '']; return v > 0 ? [`ładowanie ${watt(v)}`, 'chg'] : [`rozładowanie ${watt(v)}`, 'dsg']; };
    const dClass = (mv) => (mv === null || mv === undefined ? '' : (mv <= 30 ? 'ok' : (mv <= 100 ? 'warn' : 'bad')));
    const btn = (act, label, o) => `<button type="button" class="btn bt-btn${o && o.main ? ' bt-main' : ''}${o && o.danger ? ' bt-danger' : ''}" data-bt="${act}"${o && o.v !== undefined ? ` data-v="${esc(o.v)}"` : ''}${o && o.dis ? ' disabled' : ''}>${label}</button>`;

    const CSS = `
      #batRoot { display:block; }
      .bt-head { display:flex; align-items:center; justify-content:space-between; gap:12px; margin:0 0 12px; } .bt-head h2 { margin:0; font-size:20px; font-weight:700; }
      .bt-card { background:var(--card); border-radius:20px; padding:16px; margin-bottom:12px; min-width:0; box-sizing:border-box; }
      .bt-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(min(100%, 400px), 1fr)); gap:12px; align-items:start; } .bt-grid .bt-card { margin:0; }
      .bt-top { display:flex; justify-content:space-between; gap:10px; align-items:flex-start; } .bt-name { font-size:16px; font-weight:700; overflow-wrap:anywhere; min-width:0; }
      .bt-name small { display:block; font-size:12px; font-weight:400; color:var(--muted); margin-top:2px; }
      .bt-chip { flex:none; display:inline-flex; align-items:center; gap:6px; font-size:12px; font-weight:600; padding:5px 10px; border-radius:999px; background:var(--surface); color:var(--text2); white-space:nowrap; }
      .bt-chip::before { content:''; width:8px; height:8px; border-radius:50%; background:var(--muted2); } .bt-chip.ok::before { background:var(--green); } .bt-chip.bad::before { background:var(--red); } .bt-chip.warn::before { background:var(--orange); }
      .bt-soc { display:flex; align-items:baseline; gap:10px; margin:12px 0 8px; flex-wrap:wrap; } .bt-soc b { font-size:34px; line-height:1; font-weight:700; font-variant-numeric:tabular-nums; } .bt-soc span { font-size:14px; color:var(--text2); } .bt-soc .r { margin-left:auto; font-size:13px; color:var(--muted); }
      .bt-soc .chg, .bt-v.chg { color:var(--green); } .bt-soc .dsg, .bt-v.dsg { color:var(--orange); }
      .bt-bar { height:10px; border-radius:6px; background:var(--surface); overflow:hidden; } .bt-bar i { display:block; height:100%; border-radius:6px; background:var(--green); transition:width .6s ease; } .bt-bar i.low { background:var(--orange); } .bt-bar i.vlow { background:var(--red); }
      .bt-kv { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:10px 12px; margin-top:14px; } .bt-kv div { min-width:0; } .bt-kv span { display:block; font-size:12px; color:var(--muted); } .bt-kv b { font-size:15px; font-weight:600; font-variant-numeric:tabular-nums; overflow-wrap:anywhere; }
      .bt-v.ok { color:var(--green); } .bt-v.warn { color:var(--orange); } .bt-v.bad { color:var(--red); }
      .bt-cells { margin-top:16px; } .bt-cells-h { display:flex; justify-content:space-between; gap:8px; font-size:12px; color:var(--muted); margin-bottom:8px; } .bt-cells-h b { font-weight:600; }
      .bt-cg { display:grid; grid-template-columns:repeat(8, minmax(0, 1fr)); gap:8px 4px; } .bt-c { min-width:0; text-align:center; font-variant-numeric:tabular-nums; }
      .bt-c .b { height:34px; border-radius:7px; background:var(--surface); display:flex; align-items:flex-end; overflow:hidden; } .bt-c .b i { display:block; width:100%; background:var(--accent); opacity:.55; border-radius:5px 5px 0 0; transition:height .5s ease; }
      .bt-c.hi.loud .b i { background:var(--orange); opacity:1; } .bt-c.lo.loud .b i { background:var(--red); opacity:1; } .bt-c em { display:block; font-style:normal; font-size:10px; line-height:1.3; color:var(--muted); margin-top:3px; } .bt-c u { display:block; text-decoration:none; font-size:11px; line-height:1.25; letter-spacing:-.02em; }
      .bt-c.hi u, .bt-c.lo u { font-weight:700; }
      .bt-al { margin-top:12px; padding:10px 12px; border-radius:12px; font-size:13px; line-height:1.45; background:rgba(255,69,58,.14); overflow-wrap:anywhere; } .bt-al.warn { background:rgba(255,159,10,.16); } .bt-al.info { background:var(--surface); color:var(--text2); }
      .bt-more { margin-top:12px; border-top:1px solid var(--line); padding-top:4px; } .bt-row { display:flex; justify-content:space-between; gap:12px; padding:8px 0; font-size:13px; border-top:1px solid var(--line); } .bt-row:first-child { border-top:0; } .bt-row span { color:var(--muted); } .bt-row b { font-weight:600; text-align:right; min-width:0; overflow-wrap:anywhere; font-variant-numeric:tabular-nums; }
      .bt-acts { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; } .bt-btn { padding:10px 16px; min-height:44px; background:var(--surface); border:1px solid var(--line); color:var(--text); box-shadow:none; } .bt-btn[disabled] { opacity:.5; }
      #batRoot .btn.bt-btn.bt-main { background:var(--pal-btn, var(--accent)); color:var(--bt-on, #fff); border-color:transparent; font-weight:700; } #batRoot .btn.bt-btn.bt-danger { color:var(--red); }
      .bt-p { margin:0 0 10px; font-size:13px; line-height:1.5; color:var(--text2); overflow-wrap:anywhere; } .bt-h { margin:0 0 6px; font-size:16px; font-weight:700; } .bt-step { font-size:12px; color:var(--muted); margin-bottom:6px; }
      .bt-opts { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 230px), 1fr)); gap:10px; margin-top:12px; } .bt-opt { display:flex; gap:12px; align-items:flex-start; text-align:left; padding:14px; border-radius:16px; border:1px solid var(--line); background:var(--surface); color:var(--text); font:inherit; cursor:pointer; min-height:60px; min-width:0; } .bt-opt:hover, .bt-opt.on { border-color:var(--accent); } .bt-opt[disabled] { opacity:.55; cursor:default; }
      .bt-opt i { font-style:normal; font-size:22px; line-height:1; flex:none; } .bt-opt span { min-width:0; } .bt-opt b { display:block; font-size:14px; font-weight:600; overflow-wrap:anywhere; } .bt-opt small { display:block; font-size:12px; line-height:1.4; color:var(--muted); margin-top:3px; overflow-wrap:anywhere; }
      .bt-f { display:block; margin:0 0 12px; } .bt-f > span { display:block; font-size:12px; color:var(--muted); margin-bottom:4px; } .bt-f input:not([type="checkbox"]), .bt-f select { width:100%; box-sizing:border-box; min-height:44px; padding:10px 12px; border-radius:12px; border:1px solid var(--line); background:var(--input-bg, var(--surface)); color:var(--text); font:inherit; font-size:16px; }
      .bt-two { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:0 12px; } .bt-ck { display:flex; gap:12px; align-items:flex-start; padding:10px 0; border-top:1px solid var(--line); cursor:pointer; } .bt-ck input { flex:none; width:20px; height:20px; margin:1px 0 0; accent-color:var(--accent); } .bt-ck span { min-width:0; font-size:14px; } .bt-ck small { display:block; font-size:12px; line-height:1.4; color:var(--muted); margin-top:2px; }
      .bt-msg { margin-top:12px; padding:10px 12px; border-radius:12px; background:var(--surface); font-size:13px; line-height:1.5; overflow-wrap:anywhere; } .bt-msg.bad { color:var(--red); }
      .bt-wait { display:flex; gap:10px; align-items:center; font-size:14px; color:var(--text2); padding:14px 0; } .bt-wait::before { content:''; flex:none; width:18px; height:18px; border-radius:50%; border:2px solid var(--line); border-top-color:var(--accent); animation:btspin 1s linear infinite; } @keyframes btspin { to { transform:rotate(360deg); } }
      .bt-empty { text-align:center; padding:28px 16px; } .bt-empty i { font-style:normal; font-size:40px; } .bt-empty .bt-acts { justify-content:center; }
      .bt-chart { margin-top:18px; } .bt-chart:first-child { margin-top:0; } .bt-chart h4 { margin:0 0 6px; font-size:14px; font-weight:600; display:flex; justify-content:space-between; gap:10px; } .bt-chart h4 span { font-weight:400; font-size:12px; color:var(--muted); font-variant-numeric:tabular-nums; text-align:right; }
      .bt-chart svg { display:block; width:100%; touch-action:pan-y; overflow:visible; } .bt-chart text { fill:var(--muted); font-size:11px; font-family:inherit; font-variant-numeric:tabular-nums; } .bt-leg { display:flex; flex-wrap:wrap; gap:6px 14px; font-size:12px; color:var(--text2); margin-top:8px; } .bt-leg i { display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px; vertical-align:-1px; }
      .bt-seg { display:flex; gap:6px; flex-wrap:wrap; margin-bottom:14px; } .bt-seg button { min-height:36px; padding:6px 14px; border-radius:999px; border:1px solid var(--line); background:var(--surface); color:var(--text2); font:inherit; font-size:13px; cursor:pointer; } .bt-seg button.on { background:var(--accent); color:var(--bt-on, #fff); border-color:transparent; font-weight:600; }
      @media (prefers-reduced-motion: reduce) { .bt-wait::before { animation-duration:3s; } .bt-bar i, .bt-c .b i { transition:none; } }
    `;

    // napis na przycisku w kolorze akcentu: z palety albo dobrany do jasności akcentu danego stylu
    const onAccent = (el) => { const cs = getComputedStyle(el), own = cs.getPropertyValue('--on-accent').trim(), m = /^#([0-9a-f]{6})$/i.exec(cs.getPropertyValue('--accent').trim()); let v = own || '#fff';
      if (!own && m) { const l = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4))), y = 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2]; v = (y + 0.05) / 0.055 > 1.05 / (y + 0.05) * 1.6 ? '#101010' : '#fff'; }
      if (el.style.getPropertyValue('--bt-on') !== v) el.style.setProperty('--bt-on', v); };
    // wykres liniowy: kilka serii, jedna oś, odczyt pod palcem lub myszą
    const niceStep = (span, n) => { const raw = span / Math.max(1, n), p = Math.pow(10, Math.floor(Math.log10(raw || 1))), f = raw / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p; };
    const scale = (vals, o) => {
      let lo = Math.min(...vals), hi = Math.max(...vals); if (o.min !== undefined) lo = Math.min(lo, o.min); if (o.max !== undefined) hi = Math.max(hi, o.max); if (o.zero) { lo = Math.min(0, lo); hi = Math.max(0, hi); }
      if (hi - lo < (o.span || 1)) { const m = (o.span || 1) - (hi - lo); if (o.zero || o.min !== undefined) hi += m; else { lo -= m / 2; hi += m / 2; } }
      const st = niceStep(hi - lo, 4), a = Math.floor(lo / st + 1e-9) * st, b = Math.ceil(hi / st - 1e-9) * st, t = []; for (let v = a; v <= b + st / 2; v += st) t.push(Math.round(v / st) * st);
      return { lo: a, hi: b, ticks: t, dig: Math.max(0, -Math.floor(Math.log10(st) + 1e-9)) };
    };
    const lineSvg = (w, h, series, t0, t1, o) => {
      const vals = []; series.forEach((s) => s.pts.forEach((p) => { if (p[1] !== null) vals.push(p[1]); })); if (!vals.length) return '';
      const sc = scale(vals, o), L = 44, R = 8, T = 8, B = 22, x = (t) => L + (t - t0) / (t1 - t0) * (w - L - R), y = (v) => T + (sc.hi - v) / (sc.hi - sc.lo) * (h - T - B);
      let g = sc.ticks.map((v) => `<line x1="${L}" x2="${w - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--line)" stroke-width="${v === 0 && sc.lo < 0 ? 1.6 : 1}"/><text x="${L - 6}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${nf(v, sc.dig)}</text>`).join('');
      const hrs = (t1 - t0) / 3600, step = (hrs > 30 ? (w < 460 ? 24 : 12) : (w < 460 ? 6 : 3)), d = new Date(t0 * 1000); d.setMinutes(0, 0, 0);
      for (let i = 0; i < 200; i++) { d.setHours(d.getHours() + 1); const t = d.getTime() / 1000; if (t > t1) break; if (d.getHours() % step) continue; const px = x(t); if (px < L + 14 || px > w - R - 14) continue; g += `<text x="${px.toFixed(1)}" y="${h - 6}" text-anchor="middle">${step >= 12 && d.getHours() === 0 ? `${d.getDate()}.${pad(d.getMonth() + 1)}` : `${pad(d.getHours())}:00`}</text>`; }
      const lines = series.map((s) => { let p = '', last = null; s.pts.forEach((q) => { if (q[1] === null) { last = null; return; } p += `${last === null || q[0] - last > 1200 ? 'M' : 'L'}${x(q[0]).toFixed(1)} ${y(q[1]).toFixed(1)}`; last = q[0]; }); return `<path d="${p}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`; }).join('');
      return `<svg viewBox="0 0 ${w} ${h}" height="${h}" role="img" aria-label="${esc(o.title)}" data-lx="${L}" data-rx="${w - R}" data-t0="${t0}" data-t1="${t1}">${g}${lines}<line class="bt-x" y1="${T}" y2="${h - B}" stroke="var(--muted)" stroke-width="1" stroke-dasharray="3 3" visibility="hidden"/></svg>`;
    };
    // słupki: ładowanie w górę, rozładowanie w dół
    const barSvg = (w, h, rows, o) => {
      const mx = Math.max(0.5, ...rows.map((r) => Math.max(r.a, r.b))), st = niceStep(mx, 2), top = Math.ceil(mx / st - 1e-9) * st, L = 44, R = 8, T = 8, B = 22, mid = T + (h - T - B) / 2, k = (h - T - B) / 2 / top, sl = (w - L - R) / rows.length, bw = Math.max(2, Math.min(34, sl * 0.68)), dig = Math.max(0, -Math.floor(Math.log10(st) + 1e-9));
      let g = ''; for (let v = -top; v <= top + st / 2; v += st) { const yy = (mid - v * k).toFixed(1); g += `<line x1="${L}" x2="${w - R}" y1="${yy}" y2="${yy}" stroke="var(--line)" stroke-width="${Math.abs(v) < st / 2 ? 1.6 : 1}"/><text x="${L - 6}" y="${(mid - v * k + 4).toFixed(1)}" text-anchor="end">${nf(Math.abs(v), dig)}</text>`; }
      const every = Math.ceil(rows.length / Math.max(2, Math.floor((w - L - R) / 46)));
      rows.forEach((r, i) => { const cx = L + sl * (i + 0.5), x0 = (cx - bw / 2).toFixed(1), ha = r.a * k, hb = r.b * k, q = Math.min(4, bw / 2);
        const up = ha > 0.4 ? `<path d="M${x0} ${mid}v${-Math.max(0, ha - q).toFixed(1)}q0 ${-Math.min(q, ha).toFixed(1)} ${q} ${-Math.min(q, ha).toFixed(1)}h${(bw - 2 * q).toFixed(1)}q${q} 0 ${q} ${Math.min(q, ha).toFixed(1)}v${Math.max(0, ha - q).toFixed(1)}z" fill="var(--green)"/>` : '';
        const dn = hb > 0.4 ? `<path d="M${x0} ${mid}v${Math.max(0, hb - q).toFixed(1)}q0 ${Math.min(q, hb).toFixed(1)} ${q} ${Math.min(q, hb).toFixed(1)}h${(bw - 2 * q).toFixed(1)}q${q} 0 ${q} ${-Math.min(q, hb).toFixed(1)}v${-Math.max(0, hb - q).toFixed(1)}z" fill="var(--orange)"/>` : '';
        g += `${up}${dn}<rect class="bt-hit" data-i="${i}" x="${(cx - sl / 2).toFixed(1)}" y="${T}" width="${sl.toFixed(1)}" height="${h - T - B}" fill="transparent"/>`;
        if ((rows.length - 1 - i) % every === 0) g += `<text x="${cx.toFixed(1)}" y="${h - 6}" text-anchor="middle">${esc(r.l)}</text>`; });
      return `<svg viewBox="0 0 ${w} ${h}" height="${h}" role="img" aria-label="${esc(o.title)}">${g}</svg>`;
    };

    Object.assign(BmsPanel.prototype, {
      _btS() {
        if (!this._bt) this._bt = { view: 'list', live: null, hist: null, err: '', open: {}, wiz: null, edit: null, msg: '', busy: '', at: 0, range: 24, pick: 'sum', del: '' };
        if (!this._btCss && this.shadowRoot) { const st = document.createElement('style'); st.textContent = CSS; this.shadowRoot.appendChild(st); this._btCss = true; }
        return this._bt;
      },
      async _btCall(op, data) {
        const r = await this._hass.callWS({ type: 'call_service', domain: 'bms_komp_dec', service: 'batteries', service_data: Object.assign({ op }, data || {}), return_response: true });
        return (r && r.response) || {};
      },
      _btVisible() { return this._activeTab === 'bat' && this.isConnected && !document.hidden; },
      _btOpen() {
        const root = this._el('batRoot'); if (!root) return; const s = this._btS();
        if (!root._btOn) {
          root._btOn = true;
          root.addEventListener('click', (ev) => { const b = ev.target && ev.target.closest ? ev.target.closest('[data-bt]') : null; if (b && root.contains(b) && !b.disabled) this._safe(() => this._btAct(b.dataset.bt, b.dataset.v, b)); });
          root.addEventListener('change', (ev) => { const f = ev.target && ev.target.dataset ? ev.target.dataset.bf : null; if (f) this._safe(() => this._btField(f, ev.target)); });
          root.addEventListener('input', (ev) => { const f = ev.target && ev.target.dataset ? ev.target.dataset.bf : null; if (f && ev.target.type !== 'checkbox' && ev.target.tagName !== 'SELECT') this._safe(() => this._btField(f, ev.target, true)); });
        }
        this._btRender(); this._btLoop(true); void s;
      },
      // odświeżanie tylko przy otwartej zakładce
      _btLoop(now) {
        clearTimeout(this._btT);
        const s = this._btS();
        const go = async () => {
          if (!this._btVisible()) { this._btT = null; return; }
          const run = this._btRun = (this._btRun || 0) + 1;
          try { const d = await this._btCall('live'); if (run !== this._btRun) return; s.live = d; s.err = ''; s.at = Date.now(); } catch (e) { if (run !== this._btRun) return; s.err = errText(e); }
          if (s.view === 'list' && !s.edit && !this._typing(this._el('batRoot'))) this._safe(() => this._btRender());
          const wait = s.live && s.live.bats && s.live.bats.length ? Math.max(3, Math.min(10, (s.live.opts || {}).poll || 3)) : 10;
          if (this._btVisible()) this._btT = setTimeout(go, wait * 1000);
        };
        if (now) go(); else this._btT = setTimeout(go, 3000);
      },
      _btAdmin() { return !this._dgIsAdmin || this._dgIsAdmin(); },

      // ---------------------------------------------------------------- lista
      _btCells(r) {
        const s = r.s, cells = s.cells || []; if (!cells.length) return '';
        const good = cells.filter((c) => c !== null), lo = Math.min(...good), hi = Math.max(...good), base = Math.min(lo, hi - 0.02) - 0.006, span = Math.max(0.02, hi - base);
        const flat = hi - lo < 0.0005, loud = (s.delta_mv || 0) >= 20;      // przy małej różnicy skrajne ogniwa to nie problem: bez kolorów
        return `<div class="bt-cells"><div class="bt-cells-h"><span>Ogniwa (${cells.length})</span><span>różnica <b class="bt-v ${dClass(s.delta_mv)}">${u(s.delta_mv, 0, 'mV')}</b></span></div><div class="bt-cg">${cells.map((c, i) => {
          const k = c === null || flat ? '' : (i + 1 === s.cell_max_no ? ' hi' : (i + 1 === s.cell_min_no ? ' lo' : '')), kl = k && loud ? `${k} loud` : k;
          return `<div class="bt-c${kl}" title="Ogniwo ${i + 1}: ${u(c, 3, 'V')}"><div class="b"><i style="height:${c === null ? 0 : Math.max(8, Math.min(100, (c - base) / span * 100)).toFixed(0)}%"></i></div><u>${c === null ? '—' : nf(c, 3)}</u><em>${i + 1}${/ hi\b/.test(k) ? ' ▲' : (/ lo\b/.test(k) ? ' ▼' : '')}</em></div>`;
        }).join('')}</div></div>`;
      },
      _btAlarms(r) {
        const p = (r.s && r.ok && r.s.problems) || []; if (!p.length) return '';
        const lv = p.some((x) => x.level === 'protect' || x.level === 'fault') ? '' : (p.some((x) => x.level === 'warn') ? ' warn' : ' info');
        return `<div class="bt-al${lv}" role="status">${lv === ' info' ? '' : '⚠ '}${[...new Set(p.map((x) => x.text))].map(esc).join(', ')}</div>`;
      },
      _btCard(r) {
        const st = this._btS(), s = r.s, dead = !r.ok, src = SRC[r.src] || ['', ''], sc = STATE[r.state] || STATE.connecting, open = !!st.open[r.id], adm = this._btAdmin();
        const chip = `<span class="bt-chip ${sc[1]}">${r.state === 'paused' && r.pause_s ? `Przerwa ${Math.ceil(r.pause_s / 60)} min` : sc[0]}</span>`;
        const head = `<div class="bt-top"><div class="bt-name">${esc(r.name)}<small>${src[0]}${r.info && r.info.model ? ' · ' + esc(r.info.model) : ''}</small></div>${chip}</div>`;
        const why = dead && r.state !== 'off' && r.state !== 'paused' && r.err ? `<div class="bt-al info">${esc(r.err)}</div>` : (r.state === 'paused' ? '<div class="bt-al info">Bluetooth jest wolny: możesz teraz otworzyć aplikację BMS w telefonie. EMS połączy się potem sam.</div>' : '');
        let body = '';
        if (s) {
          const fl = flow(s.power), old = dead && r.age !== null ? `<div class="bt-p" style="margin:10px 0 0">Ostatni odczyt ${r.age < 120 ? `${Math.round(r.age)} s` : (r.age < 7200 ? `${Math.round(r.age / 60)} min` : `${Math.round(r.age / 3600)} h`)} temu.</div>` : '';
          const eta = r.eta ? `${r.eta.to === 'full' ? 'pełna' : 'pusta'} za ${hours(r.eta.h)}` : (r.cap_kwh && s.soc !== null ? `${nf(r.cap_kwh * s.soc / 100, 1)} z ${nf(r.cap_kwh, 1)} kWh` : '');
          const temp = s.temp_max === null ? '' : `<div><span>Temperatura</span><b>${s.temp_min !== null && s.temp_min !== s.temp_max ? `${nf(s.temp_min, 0)}–${nf(s.temp_max, 0)} °C` : u(s.temp_max, 0, '°C')}</b></div>`;
          body = `<div${dead ? ' style="opacity:.55"' : ''}><div class="bt-soc"><b>${s.soc === null ? '—' : `${nf(s.soc, 0)}%`}</b><span class="${fl[1]}">${dead ? '' : fl[0]}</span><span class="r">${eta}</span></div>
            <div class="bt-bar" role="img" aria-label="Stan naładowania ${nf(s.soc, 0)} procent"><i class="${s.soc !== null && s.soc < 10 ? 'vlow' : (s.soc !== null && s.soc < 20 ? 'low' : '')}" style="width:${Math.max(0, Math.min(100, s.soc || 0))}%"></i></div>
            <div class="bt-kv"><div><span>Napięcie</span><b>${u(s.voltage, 2, 'V')}</b></div><div><span>Prąd</span><b>${u(s.current, 1, 'A')}</b></div>${temp || `<div><span>Cykle</span><b>${nf(s.cycles, 0)}</b></div>`}
            <div><span>Naładowano dziś</span><b>${kwh(r.energy.day[0])}</b></div><div><span>Rozładowano dziś</span><b>${kwh(r.energy.day[1])}</b></div>${s.cells && s.cells.length ? '' : ''}<div><span>Kondycja</span><b>${s.soh === null ? '—' : `${nf(s.soh, 0)}%`}</b></div></div>
            ${this._btCells(r)}</div>${old}`;
        } else if (r.state === 'connecting') body = '<div class="bt-wait">Czekam na pierwszy odczyt…</div>';
        const row = (k, v) => (v === '' || v === null || v === undefined ? '' : `<div class="bt-row"><span>${k}</span><b>${v}</b></div>`);
        const onoff = (v) => (v === null || v === undefined ? '' : (v ? 'włączone' : 'wyłączone'));
        let more = '';
        if (open) {
          const i = r.info || {}, w = r.weak;
          more = `<div class="bt-more">${s ? row('Najwyższe ogniwo', s.cell_max === null ? '' : `nr ${s.cell_max_no}: ${u(s.cell_max, 3, 'V')}`) + row('Najniższe ogniwo', s.cell_min === null ? '' : `nr ${s.cell_min_no}: ${u(s.cell_min, 3, 'V')}`)
            + row('Najczęściej najniższe', w && w.lo_pct >= 40 ? `ogniwo ${w.lo} (${w.lo_pct}% czasu)` : '') + row('Najczęściej najwyższe', w && w.hi_pct >= 40 ? `ogniwo ${w.hi} (${w.hi_pct}% czasu)` : '')
            + row('Temperatury', (s.temps || []).map((t) => `${nf(t.v, 0)}°`).join(' · ')) + row('Tranzystory BMS', s.temp_mos === null ? '' : u(s.temp_mos, 0, '°C')) + row('Ładowanie w BMS', onoff(s.chg)) + row('Rozładowanie w BMS', onoff(s.dsg)) + row('Wyrównywanie ogniw', s.bal === null ? '' : (s.bal ? 'pracuje' : 'nie pracuje'))
            + row('Grzałka', s.heat ? 'grzeje' : '') + row('Pojemność', s.cap_ah ? `${nf(s.cap_ah, 0)} Ah${r.cap_kwh ? ` (${nf(r.cap_kwh, 1)} kWh)` : ''}` : (r.cap_kwh ? `${nf(r.cap_kwh, 1)} kWh` : '')) + row('Zostało', s.remain_ah ? `${nf(s.remain_ah, 0)} Ah` : '') + row('Cykle', s.cycles === null ? '' : nf(s.cycles, 0)) : ''}
            ${row('W tym miesiącu', `+${kwh(r.energy.month[0])} / −${kwh(r.energy.month[1])}`)}${row('Od dodania', `+${kwh(r.energy.tot[0])} / −${kwh(r.energy.tot[1])}`)}${row('Producent', esc(i.maker || ''))}${row('Model', esc(i.model || ''))}${row('Oprogramowanie', esc(i.sw || ''))}${row('Numer seryjny', esc(i.serial || ''))}${row('Ponowne połączenia', r.reconnects ? nf(r.reconnects, 0) : '')}
            ${(s && s.packs && s.packs.length > 1) ? s.packs.map((p, n) => row(`Moduł ${n + 1}`, `${p.soc === null ? '' : `${nf(p.soc, 0)}% · `}${u(p.voltage, 1, 'V')}${p.delta_mv === null ? '' : ` · ${p.delta_mv} mV`}`)).join('') : ''}</div>
            ${adm ? `<div class="bt-acts">${r.src === 'ble' && r.state !== 'off' ? (r.state === 'paused' ? btn('resume', 'Połącz teraz', { v: r.id }) : btn('pause', 'Zwolnij Bluetooth na 10 min', { v: r.id })) : ''}${btn('edit', 'Ustawienia', { v: r.id })}</div>` : ''}`;
        }
        return `<div class="bt-card" data-bat="${esc(r.id)}">${head}${this._btAlarms(r)}${why}${body}${more}<div class="bt-acts">${btn('toggle', open ? 'Zwiń' : 'Szczegóły', { v: r.id })}</div></div>`;
      },
      _btSum(d) {
        const t = d.total, fl = flow(t.power); if (t.n < 2) return '';
        const inv = d.inv_soc !== null && t.soc !== null ? d.inv_soc - t.soc : null;
        return `<div class="bt-card" id="btSum"><div class="bt-top"><div class="bt-name">Wszystkie baterie<small>${t.live} z ${t.n} ${plural(t.n, 'połączona', 'połączone', 'połączonych')}</small></div>${t.alarms ? `<span class="bt-chip bad">${t.alarms} ${plural(t.alarms, 'alarm', 'alarmy', 'alarmów')}</span>` : (t.live === t.n ? '<span class="bt-chip ok">Bez alarmów</span>' : '<span class="bt-chip warn">Brak części danych</span>')}</div>
          <div class="bt-soc"><b>${t.soc === null ? '—' : `${nf(t.soc, 0)}%`}</b><span class="${fl[1]}">${fl[0]}</span><span class="r">${t.energy_kwh !== null ? `${nf(t.energy_kwh, 1)} z ${nf(t.cap_kwh, 1)} kWh` : ''}</span></div><div class="bt-bar"><i style="width:${Math.max(0, Math.min(100, t.soc || 0))}%"></i></div>
          <div class="bt-kv"><div><span>Prąd</span><b>${u(t.current, 1, 'A')}</b></div><div><span>Największa różnica</span><b class="bt-v ${dClass(t.delta_mv)}">${u(t.delta_mv, 0, 'mV')}</b></div><div><span>Temperatura</span><b>${t.temp_max === null ? '—' : `${nf(t.temp_min, 0)}–${nf(t.temp_max, 0)} °C`}</b></div>
          <div><span>Naładowano dziś</span><b>${kwh(t.day[0])}</b></div><div><span>Rozładowano dziś</span><b>${kwh(t.day[1])}</b></div><div><span>Miesiąc</span><b>+${nf(t.month[0], 0)} / −${nf(t.month[1], 0)} kWh</b></div></div>
          ${t.soc_kind === 'mean' ? '<div class="bt-al info">Średnia z baterii. Wpisz pojemność każdej w jej ustawieniach, a suma będzie dokładna.</div>' : ''}
          ${inv !== null && Math.abs(inv) >= 5 ? `<div class="bt-al info">Falownik pokazuje ${nf(d.inv_soc, 0)}%, a baterie ${nf(t.soc, 0)}%. Taka różnica zwykle znika po pełnym naładowaniu.</div>` : ''}</div>`;
      },
      _btOptions(d) {
        const o = d.opts, s = this._btS(), pl = d.polls.map((p) => [p, p < 60 ? `co ${p} s` : 'co minutę']); if (!this._btAdmin()) return '';
        const sel = (k, v) => `<select data-bf="opt:${k}">${pl.map(([p, l]) => `<option value="${p}"${p === v ? ' selected' : ''}>${l}</option>`).join('')}</select>`;
        return `<div class="bt-card"><h3 class="bt-h">Odświeżanie i udostępnianie</h3><div class="bt-two"><label class="bt-f"><span>Odczyt z baterii</span>${sel('poll', o.poll)}</label><label class="bt-f"><span>Encje w Home Assistancie</span>${sel('ent_s', o.ent_s)}</label></div>
          <label class="bt-ck"><input type="checkbox" data-bf="opt:share"${o.share ? ' checked' : ''}${d.mqtt && !o.share ? ' disabled' : ''}><span><b>Gateway: udostępniaj te baterie innym EMS</b><small>${d.mqtt ? esc(d.mqtt) : 'Ten EMS stoi przy bateriach i wysyła odczyty przez MQTT. W drugim EMS dodaj baterię sposobem „Drugi EMS”.'}</small></span></label>
          ${o.share ? `<label class="bt-f" style="margin-top:8px"><span>Nazwa tego EMS</span><input data-bf="opt:gw_name" value="${esc(o.gw_name)}" maxlength="40"></label>` : ''}${s.optMsg ? `<div class="bt-msg bad">${esc(s.optMsg)}</div>` : ''}</div>`;
      },
      _btRender() {
        const root = this._el('batRoot'); if (!root) return; const s = this._btS(); let html; onAccent(root);
        if (s.view === 'add') html = this._btWizard();
        else if (s.edit) html = this._btEdit();
        else if (!s.live) html = s.err ? `<div class="bt-card"><div class="bt-msg bad">${esc(s.err)}</div></div>` : '<div class="bt-card"><div class="bt-wait">Wczytuję baterie…</div></div>';
        else {
          const d = s.live, adm = this._btAdmin();
          const msg = (s.msg ? `<div class="bt-msg" style="margin:0 0 12px" role="status">${esc(s.msg)}</div>` : '') + (s.err ? `<div class="bt-msg bad" style="margin:0 0 12px">Brak świeżych danych: ${esc(s.err)}</div>` : '');
          if (!d.bats.length) html = `${msg}<div class="bt-card bt-empty"><i>🔋</i><h3 class="bt-h">Zobacz wnętrze baterii</h3><p class="bt-p">Napięcie każdego ogniwa, temperatury, cykle i alarmy prosto z BMS. Przez Bluetooth albo kabel, także kilka baterii różnych marek naraz.</p><p class="bt-p">EMS tylko czyta. Niczego w baterii nie zmienia i nie steruje na tej podstawie falownikiem.</p>${adm ? `<div class="bt-acts">${btn('add', 'Dodaj baterię', { main: true })}</div>` : ''}</div>${this._btOptions(d)}`;
          else html = `<div class="bt-head"><h2>Baterie BMS</h2>${adm ? btn('add', 'Dodaj baterię', { main: true }) : ''}</div>${msg}${this._btSum(d)}<div class="bt-grid">${d.bats.map((r) => this._btCard(r)).join('')}</div><div class="bt-acts" style="margin:12px 0">${btn('charts', 'Wykresy baterii')}</div>${this._btOptions(d)}`;
        }
        if (root._btHtml === html) return;
        const f = this.shadowRoot.activeElement, key = f && root.contains(f) ? (f.dataset.bf || (f.dataset.bt ? `${f.dataset.bt}|${f.dataset.v || ''}` : '')) : '';
        root._btHtml = html; root.innerHTML = html;
        if (key) { const el = [...root.querySelectorAll('[data-bf],[data-bt]')].find((e) => (e.dataset.bf || `${e.dataset.bt}|${e.dataset.v || ''}`) === key); if (el) el.focus({ preventScroll: true }); }
      },

      // ---------------------------------------------------------------- ustawienia baterii
      _btEdit() {
        const s = this._btS(), e = s.edit, c = e.cfg, t = (k, l, v, x) => `<label class="bt-f"><span>${l}</span><input data-bf="ed:${k}" value="${esc(v === null || v === undefined ? '' : v)}"${x || ''}></label>`, ck = (k, l, d2) => `<label class="bt-ck"><input type="checkbox" data-bf="ed:${k}"${c[k] ? ' checked' : ''}><span><b>${l}</b><small>${d2}</small></span></label>`;
        return `<div class="bt-card" style="max-width:640px"><h3 class="bt-h">Ustawienia: ${esc(e.name)}</h3><div class="bt-two">${t('name', 'Nazwa', c.name, ' maxlength="40"')}${t('kwh', 'Pojemność w kWh', c.kwh === null ? '' : String(c.kwh).replace('.', ','), ` inputmode="decimal" placeholder="${e.cap ? `z BMS: ${nf(e.cap, 1)}` : 'np. 14,3'}"`)}</div>
          ${ck('on', 'Odczyt włączony', 'Po wyłączeniu EMS zwalnia Bluetooth albo kabel. Statystyki zostają.')}${ck('total', 'Licz w sumie wszystkich baterii', 'Wyłącz dla baterii, która nie pracuje z tym falownikiem.')}
          ${c.src === 'ble' ? ck('release', 'Zwalniaj Bluetooth między odczytami', 'Aplikacja w telefonie połączy się wtedy łatwiej, ale odczyt będzie co 30 s lub rzadziej.') : ''}${c.src === 'ha' ? ck('invert', 'Odwróć znak prądu', 'Włącz, gdy przy ładowaniu widzisz „rozładowanie”.') : ''}
          ${s.msg2 ? `<div class="bt-msg bad" role="alert">${esc(s.msg2)}</div>` : ''}<div class="bt-acts">${btn('ed-save', s.busy ? 'Zapisuję…' : 'Zapisz', { main: true, dis: !!s.busy })}${btn('ed-close', 'Anuluj')}</div>
          <div class="bt-more" style="margin-top:20px">${s.del === e.id ? `<p class="bt-p" style="margin-top:10px">Usunąć „${esc(e.name)}” razem z jej statystykami i encjami? Tego nie da się cofnąć.</p><div class="bt-acts">${btn('ed-del2', 'Usuń baterię', { danger: true })}${btn('ed-keep', 'Zostaw')}</div>` : `<div class="bt-acts">${btn('ed-del', 'Usuń baterię…', { danger: true })}</div>`}</div></div>`;
      },

      // ---------------------------------------------------------------- dodawanie
      _btWizard() {
        const w = this._btS().wiz, stepper = (n, l) => `<div class="bt-step">Krok ${n} z 3 · ${l}</div>`, err = w.err ? `<div class="bt-msg bad" role="alert">${esc(w.err)}</div>` : '';
        const opt = (act, v, ic, b, sm, o) => `<button type="button" class="bt-opt${o && o.on ? ' on' : ''}" data-bt="${act}" data-v="${esc(v)}"${o && o.dis ? ' disabled' : ''}><i>${ic}</i><span><b>${esc(b)}</b><small>${esc(sm)}</small></span></button>`;
        if (w.step === 1) return `<div class="bt-card">${stepper(1, 'jak podłączyć')}<h3 class="bt-h">Jak EMS ma czytać baterię?</h3><p class="bt-p">EMS tylko czyta. Kabla między baterią a falownikiem nie ruszaj: falownik go potrzebuje.</p>
          <div class="bt-opts">${opt('w-src', 'ble', '📶', 'Bluetooth', 'Najprościej, bez przewodów. Zasięg kilka metrów, także przez bramkę ESPHome.')}${opt('w-src', 'cable', '🔌', 'Kabel', 'USB-RS485, USB-UART albo konwerter RS485 na Wi-Fi. Najpewniejszy odczyt.')}${opt('w-src', 'ha', '🏠', 'Encje z Home Assistanta', 'Bateria jest już w Home Assistancie, np. przez ESPHome albo BMS_BLE.')}${opt('w-src', 'mqtt', '📡', 'Drugi EMS (Remote)', 'Bateria stoi daleko, a przy niej działa inny EMS z włączonym Gateway.')}</div><div class="bt-acts">${btn('w-close', 'Anuluj')}</div></div>`;
        if (w.step === 2) {
          const back = `<div class="bt-acts">${btn('w-back', 'Wstecz')}${w.src !== 'cable' || w.via !== 'tcp' ? btn('w-scan', 'Szukaj ponownie', { dis: w.busy }) : ''}</div>`;
          const title = { ble: 'Wybierz baterię w zasięgu', cable: 'Kabel i rodzaj BMS', ha: 'Wybierz urządzenie', mqtt: 'Wybierz baterię z drugiego EMS' }[w.src];
          let b = '';
          if (w.busy === 'probe') b = `<div class="bt-wait">${w.src === 'cable' && !w.proto ? 'Sprawdzam kolejne rodzaje BMS, to może potrwać ponad minutę…' : 'Łączę się z baterią…'}</div>`;
          else if (w.busy) b = '<div class="bt-wait">Szukam…</div>';
          else {
            const d = w.scan || { rows: [], why: '' }; const why = d.why ? `<div class="bt-msg">${esc(d.why)}</div>` : '';
            if (w.src === 'ble') {
              const known = d.rows.filter((r) => r.type), rest = d.rows.filter((r) => !r.type), sig = (r) => (r.rssi === null ? '' : (r.rssi > -65 ? 'dobry sygnał' : (r.rssi > -82 ? 'średni sygnał' : 'słaby sygnał')));
              const line = (r) => opt('w-ble', r.mac, '🔋', r.name || r.mac, [r.added ? 'już dodana' : (r.label || 'nierozpoznane urządzenie'), sig(r), r.name ? r.mac : ''].filter(Boolean).join(' · '), { dis: r.added, on: w.mac === r.mac });
              b = `${known.length ? `<div class="bt-opts">${known.map(line).join('')}</div>` : (d.why ? why : '<div class="bt-msg">Nie rozpoznałem żadnej baterii. Podejdź bliżej z odbiornikiem i zamknij aplikację BMS w telefonie.</div>')}
                ${rest.length ? (w.all ? `<p class="bt-p" style="margin:16px 0 0">Inne urządzenia. Wybierz tylko wtedy, gdy wiesz, że to Twoja bateria.</p><div class="bt-opts">${rest.map(line).join('')}</div>` : `<div class="bt-acts">${btn('w-all', `Pokaż inne urządzenia (${rest.length})`)}</div>`) : ''}
                ${w.mac ? `<div class="bt-more" style="margin-top:16px;padding-top:14px"><label class="bt-f"><span>Rodzaj BMS</span><select data-bf="w:type"><option value="">— wybierz —</option>${(d.types || []).map((t) => `<option value="${esc(t.type)}"${t.type === w.type ? ' selected' : ''}>${esc(t.label)}</option>`).join('')}</select></label>${(d.types || []).some((t) => t.type === w.type && t.pin) ? `<label class="bt-f"><span>PIN do Bluetooth (tylko jeśli ustawiony)</span><input data-bf="w:pin" value="${esc(w.pin)}" maxlength="32" autocomplete="off" type="password"></label>` : ''}<div class="bt-acts">${btn('w-probe', 'Sprawdź', { main: true, dis: !w.type })}</div></div>` : ''}`;
            } else if (w.src === 'cable') {
              const dr = d.drivers || [], cur = dr.find((x) => x.key === w.proto), ports = d.rows;
              b = `<div class="bt-seg" role="group" aria-label="Rodzaj kabla"><button type="button" class="${w.via === 'serial' ? 'on' : ''}" data-bt="w-via" data-v="serial">Kabel USB</button><button type="button" class="${w.via === 'tcp' ? 'on' : ''}" data-bt="w-via" data-v="tcp">Konwerter Wi-Fi/LAN</button></div>
                ${w.via === 'tcp' ? `<div class="bt-two"><label class="bt-f"><span>Adres IP konwertera</span><input data-bf="w:host" value="${esc(w.host)}" placeholder="192.168.1.60" inputmode="decimal" autocomplete="off"></label><label class="bt-f"><span>Port</span><input data-bf="w:tcp" value="${esc(w.tcp)}" inputmode="numeric" autocomplete="off"></label></div><p class="bt-p">Ustaw w konwerterze tryb przezroczysty (TCP Server, bez „Modbus TCP”) i prędkość z opisu niżej.</p>`
                : (ports.length ? `<label class="bt-f"><span>Port USB</span><select data-bf="w:port">${ports.map((p) => `<option value="${esc(p.path)}"${p.path === w.port ? ' selected' : ''}>${esc(p.label)}${p.added ? ' (pracuje już z baterią)' : ''}</option>`).join('')}</select></label>` : '<div class="bt-msg" style="margin:0 0 12px">Nie widzę kabla USB. Włóż go do urządzenia, na którym działa EMS, i naciśnij „Szukaj ponownie”.</div>')}
                <label class="bt-f"><span>Rodzaj BMS</span><select data-bf="w:proto"><option value="">Nie wiem, wykryj sam</option>${dr.map((x) => `<option value="${esc(x.key)}"${x.key === w.proto ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>
                ${cur ? `<div class="bt-msg" style="margin:0 0 12px">${esc(cur.hint)}${w.via === 'tcp' ? ` Prędkość: ${cur.bauds[0]} b/s.` : ''}</div><div class="bt-two">${cur.addr ? `<label class="bt-f"><span>Numer baterii (${cur.addr_min}–${cur.addr_max})</span><input data-bf="w:addr" value="${esc(w.addr)}" inputmode="numeric" autocomplete="off"></label>` : ''}${w.via === 'serial' && cur.bauds.length > 1 ? `<label class="bt-f"><span>Prędkość</span><select data-bf="w:baud">${cur.bauds.map((x) => `<option value="${x}"${String(x) === String(w.baud) ? ' selected' : ''}>${x} b/s</option>`).join('')}</select></label>` : ''}</div>` : ''}
                <div class="bt-acts">${btn('w-probe', 'Sprawdź', { main: true, dis: w.via === 'tcp' ? !w.host : !w.port })}</div>`;
            } else if (w.src === 'ha') b = d.rows.length ? `<div class="bt-opts">${d.rows.map((r) => opt('w-ha', r.device_id, '🔋', r.name, [r.added ? 'już dodana' : r.label, r.cells ? `${r.cells} ogniw` : ''].filter(Boolean).join(' · '), { dis: r.added })).join('')}</div>` : why;
            else b = d.rows.length ? `<div class="bt-opts">${d.rows.map((r) => opt('w-mq', `${r.gw}|${r.bid}`, '🔋', r.name, [r.added ? 'już dodana' : r.gw_name, r.live ? `${nf(r.soc, 0)}%` : 'teraz bez odczytu'].join(' · '), { dis: r.added || !r.live })).join('')}</div>` : why;
          }
          return `<div class="bt-card">${stepper(2, 'która bateria')}<h3 class="bt-h">${title}</h3>${b}${err}${w.busy === 'probe' ? '' : back}</div>`;
        }
        const p = w.probe, s = p.s, fl = flow(s.power);
        return `<div class="bt-card" style="max-width:640px">${stepper(3, 'sprawdź i nazwij')}<h3 class="bt-h">Bateria odpowiada</h3><p class="bt-p">Porównaj z ekranem baterii albo aplikacją BMS.${p.info && (p.info.maker || p.info.model) ? ` Rozpoznany BMS: ${esc([p.info.maker, p.info.model].filter(Boolean).join(' '))}.` : ''}</p>
          <div class="bt-kv"><div><span>Stan</span><b>${s.soc === null ? '—' : `${nf(s.soc, 0)}%`}</b></div><div><span>Napięcie</span><b>${u(s.voltage, 2, 'V')}</b></div><div><span>Teraz</span><b class="bt-v ${fl[1]}">${fl[0]}</b></div><div><span>Ogniwa</span><b>${s.cells.length || '—'}</b></div><div><span>Różnica ogniw</span><b class="bt-v ${dClass(s.delta_mv)}">${u(s.delta_mv, 0, 'mV')}</b></div><div><span>Temperatura</span><b>${u(s.temp_max, 0, '°C')}</b></div></div>
          <div class="bt-two" style="margin-top:16px"><label class="bt-f"><span>Nazwa</span><input data-bf="w:name" value="${esc(w.name)}" maxlength="40" placeholder="np. Garaż"></label><label class="bt-f"><span>Pojemność w kWh</span><input data-bf="w:kwh" value="${esc(w.kwh)}" inputmode="decimal" placeholder="${p.cap_kwh ? `z BMS: ${nf(p.cap_kwh, 1)}` : 'np. 14,3'}"></label></div>
          <label class="bt-ck"><input type="checkbox" data-bf="w:total"${w.total ? ' checked' : ''}><span><b>Licz w sumie wszystkich baterii</b><small>Wyłącz dla baterii, która nie pracuje z tym falownikiem.</small></span></label>
          ${w.src === 'ha' ? `<label class="bt-ck"><input type="checkbox" data-bf="w:invert"${w.invert ? ' checked' : ''}><span><b>Odwróć znak prądu</b><small>Zaznacz, gdy bateria się ładuje, a wyżej widzisz „rozładowanie”.</small></span></label>` : ''}${err}<div class="bt-acts">${btn('w-add', w.busy ? 'Dodaję…' : 'Dodaj', { main: true, dis: !!w.busy })}${btn('w-back', 'Wstecz')}</div></div>`;
      },
      _btField(f, el, typing) {
        const s = this._btS(), [g, k] = f.split(':'), v = el.type === 'checkbox' ? el.checked : el.value;
        if (g === 'opt') { if (!typing) this._btOpt(k, el.type === 'checkbox' ? v : (k === 'gw_name' ? v : Number(v))); return; }
        if (g === 'ed') { s.edit.cfg[k] = v; return; }
        const w = s.wiz; if (!w) return; const was = w[k]; w[k] = v;
        if (k === 'proto' && was !== v) { const d = ((w.scan || {}).drivers || []).find((x) => x.key === v); w.addr = d && d.addr ? String(d.addr_def) : ''; w.baud = d ? String(d.bauds[0]) : ''; this._btRender(); }
        else if (k === 'type' && was !== v) this._btRender();
        else if (k === 'host') { const b = this._el('batRoot').querySelector('[data-bt="w-probe"]'); if (b) b.disabled = !String(v).trim(); }
      },
      async _btOpt(k, v) {
        const s = this._btS(); s.optMsg = '';
        try { const r = await this._btCall('options', { [k]: v }); if (s.live && r.opts) s.live.opts = r.opts; } catch (e) { s.optMsg = errText(e); const r = this._el('batRoot'); if (r) r._btHtml = null; }
        this._btRender();
      },
      async _btScan() {
        const s = this._btS(), w = s.wiz; if (!w) return; if (w.src === 'cable' && w.via === 'tcp' && w.scan) { this._btRender(); return; }
        w.busy = 'scan'; w.err = ''; this._btRender();
        try { const d = await this._btCall('scan', { src: w.src }); if (s.wiz !== w) return; w.scan = d; if (w.src === 'cable' && !d.rows.some((p) => p.path === w.port)) { const fr = d.rows.find((p) => !p.added) || d.rows[0]; w.port = fr ? fr.path : ''; } } catch (e) { if (s.wiz !== w) return; w.scan = { rows: [], why: '' }; w.err = errText(e); }
        w.busy = ''; this._btRender();
      },
      async _btProbe() {
        const s = this._btS(), w = s.wiz; if (!w || w.busy) return; const d = { src: w.src };
        if (w.src === 'ble') Object.assign(d, { mac: w.mac, type: w.type, pin: w.pin });
        else if (w.src === 'cable') { Object.assign(d, { via: w.via, proto: w.proto, addr: w.addr, baud: w.baud ? Number(w.baud) : 0 }, w.via === 'tcp' ? { host: w.host.trim(), port: w.tcp } : { port: w.port }); }
        else if (w.src === 'ha') Object.assign(d, { device_id: w.device_id, invert: !!w.invert });
        else Object.assign(d, { gw: w.gw, bid: w.bid });
        w.busy = 'probe'; w.err = ''; this._btRender();
        try { const r = await this._btCall('probe', d); if (s.wiz !== w) return; if (r.ok) { w.probe = r; w.step = 3; if (!w.name) w.name = w.guess || ''; } else w.err = r.why || 'Bateria nie odpowiada.'; } catch (e) { if (s.wiz !== w) return; w.err = errText(e); }
        w.busy = ''; this._btRender();
      },
      async _btAct(a, v) {
        const s = this._btS(), w = s.wiz, top = () => { const r = this._el('batRoot'); if (r && r.scrollIntoView && r.getBoundingClientRect().top < 0) r.scrollIntoView({ block: 'start' }); };
        if (a === 'add') { s.view = 'add'; s.msg = ''; s.wiz = { step: 1, src: '', via: 'serial', port: '', host: '', tcp: '8899', proto: '', addr: '', baud: '', mac: '', type: '', pin: '', name: '', kwh: '', total: true, invert: false, busy: '', err: '', guess: '' }; this._btRender(); top(); }
        else if (a === 'w-close') { s.view = 'list'; s.wiz = null; this._btRender(); this._btLoop(true); }
        else if (a === 'w-src') { Object.assign(w, { src: v, step: 2, scan: null, err: '', mac: '', all: false }); this._btScan(); top(); }
        else if (a === 'w-back') { w.err = ''; w.step -= 1; w.probe = null; this._btRender(); }
        else if (a === 'w-scan') this._btScan();
        else if (a === 'w-all') { w.all = true; this._btRender(); }
        else if (a === 'w-via') { w.via = v; w.err = ''; this._btRender(); }
        else if (a === 'w-ble') { const r = w.scan.rows.find((x) => x.mac === v); w.mac = v; w.type = r.type || ''; w.guess = r.name || ''; w.err = ''; if (r.type && !r.pin) this._btProbe(); else this._btRender(); }
        else if (a === 'w-ha') { const r = w.scan.rows.find((x) => x.device_id === v); w.device_id = v; w.guess = r ? r.name : ''; this._btProbe(); }
        else if (a === 'w-mq') { const [gw, bid] = v.split('|'), r = w.scan.rows.find((x) => x.gw === gw && x.bid === bid); Object.assign(w, { gw, bid, guess: r ? r.name : '' }); this._btProbe(); }
        else if (a === 'w-probe') this._btProbe();
        else if (a === 'w-add') {
          w.busy = 'add'; w.err = ''; this._btRender();
          try { await this._btCall('add', Object.assign({ token: w.probe.token, name: w.name || w.guess || 'Bateria', kwh: String(w.kwh).trim().replace(',', '.'), total: w.total }, w.src === 'ha' ? { invert: !!w.invert } : {})); s.msg = `Dodano „${w.name || w.guess || 'Bateria'}”.`; s.view = 'list'; s.wiz = null; s.live = null; this._btRender(); this._btLoop(true); } catch (e) { w.busy = ''; w.err = errText(e); this._btRender(); }
        } else if (a === 'toggle') { s.open[v] = !s.open[v]; this._btRender(); }
        else if (a === 'pause' || a === 'resume') { try { await this._btCall('pause', { id: v, minutes: a === 'pause' ? 10 : 0 }); } catch (e) { s.msg = errText(e); } this._btLoop(true); }
        else if (a === 'edit') { const r = s.live.bats.find((x) => x.id === v); if (!r) return; s.edit = { id: r.id, name: r.name, cap: r.s ? r.cap_kwh : null, cfg: Object.assign({}, r.cfg) }; s.msg2 = ''; s.del = ''; this._btRender(); top(); }
        else if (a === 'ed-close') { s.edit = null; this._btRender(); this._btLoop(true); }
        else if (a === 'ed-del') { s.del = s.edit.id; this._btRender(); } else if (a === 'ed-keep') { s.del = ''; this._btRender(); }
        else if (a === 'ed-save') {
          const c = s.edit.cfg, d = { id: s.edit.id, name: c.name, kwh: String(c.kwh === null ? '' : c.kwh).trim().replace(',', '.'), on: !!c.on, total: !!c.total }; if (c.src === 'ble') d.release = !!c.release; if (c.src === 'ha') d.invert = !!c.invert;
          s.busy = 'ed'; this._btRender(); try { await this._btCall('edit', d); s.edit = null; s.msg = 'Zapisano.'; } catch (e) { s.msg2 = errText(e); } s.busy = ''; this._btRender(); this._btLoop(true);
        } else if (a === 'ed-del2') { try { await this._btCall('remove', { id: s.edit.id }); s.msg = `Usunięto „${s.edit.name}”.`; s.edit = null; s.del = ''; s.live = null; } catch (e) { s.msg2 = errText(e); } this._btRender(); this._btLoop(true); }
        else if (a === 'charts') this._statsGo('bms');
      },

      // ---------------------------------------------------------------- Wykresy → Baterie BMS
      async _btCharts(force) {
        const box = this._el('btCharts'); if (!box) return; const s = this._btS();
        if (!box._btOn) {
          box._btOn = true; box.addEventListener('click', (ev) => { const b = ev.target.closest ? ev.target.closest('[data-bc]') : null; if (!b) return; if (b.dataset.bc === 'range') s.range = Number(b.dataset.v); else s.pick = b.dataset.v; this._btDraw(); });
          const mv = (ev) => this._safe(() => this._btHover(ev)); box.addEventListener('pointermove', mv); box.addEventListener('pointerdown', mv); box.addEventListener('pointerleave', () => this._safe(() => this._btHover(null)));
          if (window.ResizeObserver) { let w0 = 0; new ResizeObserver(() => { const w = box.clientWidth; if (w && Math.abs(w - w0) > 4) { w0 = w; this._safe(() => this._btDraw()); } }).observe(box); }
        }
        if (s.hist && !force && Date.now() - s.histAt < 60000) { this._btDraw(); return; }
        if (s.histBusy) return; s.histBusy = true;
        try { s.hist = await this._btCall('history'); s.histErr = ''; } catch (e) { s.histErr = errText(e); }
        s.histBusy = false; s.histAt = Date.now(); this._safe(() => this._btDraw());
      },
      _btDraw() {
        const box = this._el('btCharts'), s = this._btS(); if (!box) return; const d = s.hist; onAccent(box);
        if (!d) { box.innerHTML = s.histErr ? `<div class="bt-msg bad">${esc(s.histErr)}</div>` : '<div class="bt-wait">Wczytuję…</div>'; return; }
        if (!d.bats.length) { box.innerHTML = '<p class="bt-p">Dodaj baterię w zakładce „Baterie”, a pojawią się tu wykresy.</p>'; return; }
        const w = Math.max(280, Math.round(box.clientWidth || 600)), t1 = d.now, t0 = t1 - s.range * 3600, h = w < 500 ? 170 : 200;
        const ser = (i) => d.bats.map((b, n) => ({ name: b.name, color: COLORS[n % COLORS.length], pts: b.h.filter((r) => r[0] >= t0 - 300).map((r) => [r[0] + 150, r[i]]) }));
        const defs = [['soc', 'Stan naładowania', 1, '%', 0, { min: 0, max: 100, span: 10 }], ['pow', 'Moc (plus: ładowanie)', 2, 'W', 0, { zero: true, span: 200 }], ['mv', 'Różnica napięć ogniw', 3, 'mV', 0, { min: 0, span: 20 }], ['tmp', 'Temperatura baterii', 4, '°C', 0, { span: 6 }]];
        this._btSer = {}; let html = `<div class="bt-seg" role="group" aria-label="Zakres"><button type="button" class="${s.range === 24 ? 'on' : ''}" data-bc="range" data-v="24">24 godziny</button><button type="button" class="${s.range === 72 ? 'on' : ''}" data-bc="range" data-v="72">3 dni</button></div>`;
        const leg = d.bats.length > 1 ? `<div class="bt-leg">${d.bats.map((b, n) => `<span><i style="background:${COLORS[n % COLORS.length]}"></i>${esc(b.name)}</span>`).join('')}</div>` : '';
        let any = false;
        defs.forEach(([k, title, i, unit, dig, o]) => { const sr = ser(i), svg = lineSvg(w, h, sr, t0, t1, Object.assign({ title }, o)); if (!svg) return; any = true; this._btSer[k] = { sr, unit, dig }; html += `<div class="bt-chart" data-ck="${k}"><h4>${title}, ${unit}<span></span></h4>${svg}${leg}</div>`; });
        if (!any) html += '<p class="bt-p">Pierwsze punkty pojawią się po kilku minutach odczytu.</p>';
        // słupki dzień i miesiąc
        const many = d.bats.length > 1; if (!many || (s.pick !== 'sum' && !d.bats.some((b) => b.id === s.pick))) s.pick = many ? 'sum' : d.bats[0].id;
        const use = d.bats.filter((b) => (s.pick === 'sum' ? b.total : b.id === s.pick)), add = (m, k, r) => { const x = m[k] || (m[k] = [0, 0]); x[0] += r[0] || 0; x[1] += r[1] || 0; }, dm = {}, mm = {}; use.forEach((b) => { Object.keys(b.days).forEach((k) => add(dm, k, b.days[k])); Object.keys(b.months).forEach((k) => add(mm, k, b.months[k])); });
        const now = new Date(t1 * 1000), days = [], mon = []; for (let i = 29; i >= 0; i--) { const x = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i), k = `${x.getFullYear()}-${pad(x.getMonth() + 1)}-${pad(x.getDate())}`, r = dm[k] || [0, 0]; days.push({ l: `${x.getDate()}.${pad(x.getMonth() + 1)}`, a: r[0], b: r[1] }); }
        for (let i = 11; i >= 0; i--) { const x = new Date(now.getFullYear(), now.getMonth() - i, 1), r = mm[`${x.getFullYear()}-${pad(x.getMonth() + 1)}`] || [0, 0]; mon.push({ l: MONTHS[x.getMonth()], a: r[0], b: r[1] }); }
        this._btBars = { day: days, mon }; const l2 = '<div class="bt-leg"><span><i style="background:var(--green)"></i>ładowanie</span><span><i style="background:var(--orange)"></i>rozładowanie</span></div>';
        html += `<div style="margin-top:22px">${many ? `<div class="bt-seg" role="group" aria-label="Która bateria">${[['sum', 'Razem'], ...d.bats.map((b) => [b.id, b.name])].map(([v, l]) => `<button type="button" class="${s.pick === v ? 'on' : ''}" data-bc="pick" data-v="${esc(v)}">${esc(l)}</button>`).join('')}</div>` : ''}
          <div class="bt-chart" data-bk="day"><h4>Energia dzień po dniu, kWh<span></span></h4>${barSvg(w, h, days, { title: 'Energia dzień po dniu' })}${l2}</div><div class="bt-chart" data-bk="mon"><h4>Energia miesiącami, kWh<span></span></h4>${barSvg(w, h, mon, { title: 'Energia miesiącami' })}${l2}</div></div>`;
        box.innerHTML = html;
      },
      _btHover(ev) {
        const box = this._el('btCharts'); if (!box) return; const clear = (c) => { const l = c.querySelector('.bt-x'), t = c.querySelector('h4 span'); if (l) l.setAttribute('visibility', 'hidden'); if (t) t.textContent = ''; };
        const c = ev && ev.target && ev.target.closest ? ev.target.closest('.bt-chart') : null; box.querySelectorAll('.bt-chart').forEach((x) => { if (x !== c) clear(x); }); if (!c) return;
        const out = c.querySelector('h4 span'), svg = c.querySelector('svg');
        if (c.dataset.bk) { const hit = ev.target.closest('.bt-hit'); if (!hit) { clear(c); return; } const r = this._btBars[c.dataset.bk][Number(hit.dataset.i)]; out.textContent = `${r.l}: +${nf(r.a, 1)} / −${nf(r.b, 1)}`; return; }
        const m = this._btSer && this._btSer[c.dataset.ck]; if (!m) return; const b = svg.getBoundingClientRect(), px = (ev.clientX - b.left) * (svg.viewBox.baseVal.width / b.width), L = +svg.dataset.lx, R = +svg.dataset.rx, t0 = +svg.dataset.t0, t1 = +svg.dataset.t1; if (px < L || px > R) { clear(c); return; }
        const t = t0 + (px - L) / (R - L) * (t1 - t0), parts = []; let at = null; m.sr.forEach((q) => { let best = null; q.pts.forEach((p) => { if (p[1] !== null && Math.abs(p[0] - t) <= 450 && (!best || Math.abs(p[0] - t) < Math.abs(best[0] - t))) best = p; }); if (best) { at = best[0]; parts.push(`${m.sr.length > 1 ? `${q.name} ` : ''}${nf(best[1], m.dig)}`); } });
        const l = c.querySelector('.bt-x'); if (at === null) { clear(c); return; } const x = L + (at - t0) / (t1 - t0) * (R - L); l.setAttribute('x1', x); l.setAttribute('x2', x); l.setAttribute('visibility', 'visible');
        const dt = new Date(at * 1000); out.textContent = `${pad(dt.getHours())}:${pad(dt.getMinutes())} · ${parts.join(' · ')}`;
      },
    });
    BmsPanel._btTest = { flow, hours, scale, lineSvg, barSvg };
  };
  install.contract = 1;
  install.version = '0.9.6.21';
  window.__bmsBatInstall = install;
})();
