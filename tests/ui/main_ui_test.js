// Ekran główny: alerty, znaczniki rezerwy/celu na pierścieniu baterii, linia PV bez przecinania napisów, rachunek dnia, brak wykresu SOC, przyciski nadpisań
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, {});
  const _n = new Date(); const today = _n.getFullYear() + '-' + String(_n.getMonth() + 1).padStart(2, '0') + '-' + String(_n.getDate()).padStart(2, '0');   // data lokalna (jak _todayKey w karcie), nie UTC
  const rows = []; for (let h = 0; h < 24; h++) rows.push({ t: new Date().toISOString(), h, day: today, action: 'idle', label: 'Bez zmian', peak: false, buy: 0.7, sell: 0.4, pv: 0, load: 0.5, soc: h === 23 ? 55 : 60, floor: 20, import_kwh: 0, export_kwh: 0, cost: 0 });
  const soc = []; for (let h = 0; h < 24; h++) soc.push(h <= new Date().getHours() ? 70 - h : null);
  await e.q((a) => {
    const t = new Date().toISOString();
    __states['sensor.bms_plan_view'] = { state: 'pv', attributes: a.pv, last_updated: t, last_changed: t };
    __states['sensor.bms_profit_today'] = { state: '1', attributes: { sums: { day: { revenue: 1.1, cost: 2.5, net: -1.4 } }, extras: { day: { savings: { saving: 4.2, without_cost: 6.05 } } } }, last_updated: t, last_changed: t };
    const rs = __states['sensor.bms_reserve_soc'] || (__states['sensor.bms_reserve_soc'] = { state: '20', attributes: {}, last_updated: t, last_changed: t });
    rs.attributes = Object.assign({}, rs.attributes, { inverter_floor: 20, capacity_kwh: 14 });
    window.__svc = window.__svc || {}; window.__wsCalls = [];
    window.__svc['bms_komp_dec.override_set'] = (m) => { window.__wsCalls.push(['override_set', m.service_data]); return { response: { overrides: [] } }; };
    window.__svc['bms_komp_dec.override_clear'] = (m) => { window.__wsCalls.push(['override_clear', m.service_data]); return { response: { overrides: [] } }; };
    __el.hass = __mk();
  }, { pv: { why: { kind: 'idle', text: 'ok', details: [] }, table: rows, today_text: 'Ładuję 02:00–04:00 do 80%, sprzedaję 18:00–20:00.', overrides: [{ id: 'x1', kind: 'no_sell', text: 'Nie sprzedawaj do 18:00' }], soc_history: [{ date: today, soc, grid: Array(24).fill(0), sale: Array(24).fill(0), plan: Array(24).fill(60), empty: false }], generated_at: new Date().toISOString() } });
  await e.page.waitForFunction(() => !!__el.shadowRoot.querySelector('#exMainBox .mp-bill'), null, { timeout: 10000 });
  await sleep(300);
  const m = await e.q(() => { const b = __el.shadowRoot.getElementById('exMainBox'); return { bill: b.querySelector('.mp-bill').textContent, svg: !!b.querySelector('.mp-chart svg'), paths: b.querySelectorAll('.mp-chart path').length, chips: b.querySelectorAll('.mp-chip').length, btns: b.querySelectorAll('[data-mp]').length }; });
  ok(/4,20 zł/.test(m.bill) && /1,10 zł/.test(m.bill) && /6,05 zł/.test(m.bill), 'rachunek dnia: oszczędzone, sprzedałem, bez PV: ' + m.bill);
  // wykres doby: plany z wielu dni nie mogą rozciągać osi czasu
  const span = await e.q(() => {
    const C = window.Chart, ready = __el._chartReady, el0 = __el._el, now = Date.now(), pa = __el._pvAttrs; let got = null;
    const hist = Array.from({ length: 9 }, (_, i) => ({ date: new Date(now - (8 - i) * 864e5).toLocaleDateString('sv-SE'), soc: [], plan: Array(24).fill(50) }));
    const cv = document.createElement('canvas'), box = document.createElement('div'); box.append(cv);
    window.Chart = class { constructor(c, o) { got = o; } destroy() {} }; __el._pvAttrs = () => ({ soc_history: hist }); __el._chartReady = () => true; __el._el = (id) => (id === 'historyChart' ? cv : el0.call(__el, id));
    const hd = __el._historyData, ci = __el._chartJsInstance; __el._chartJsInstance = null; let err = null;
    try { __el._historyData = { pv: [{ x: now - 864e5, y: 1 }, { x: now, y: 1 }], load: [], soc: [], price: [], sell: [] }; __el._renderHistoryChart(); } catch (x) { err = x.message; }
    window.Chart = C; __el._chartReady = ready; __el._el = el0; __el._historyData = hd; __el._chartJsInstance = ci; __el._pvAttrs = pa;
    const p = got && got.data.datasets.find((d) => /PLAN SOC/.test(d.label)).data; return { err, n: p && p.length, back: p && p.length ? (now - p[0].x) / 36e5 : null };
  });
  ok(span.n >= 20 && span.back <= 24.1, 'wykres doby: plan tylko z ostatniej doby ' + JSON.stringify(span));
  const wn1 = await e.q(() => { const x = __el.shadowRoot.querySelector('#exMainBox [data-role="whatsnew"]'); return x ? x.textContent : null; });
  ok(wn1 && /Nowości w wersji/.test(wn1) && /Panel przez chmurę/.test(wn1) && /Wykres mocy/.test(wn1), 'nowości po aktualizacji widoczne: ' + (wn1 || '').slice(0, 50));
  await e.q(() => __el.shadowRoot.querySelector('#exMainBox [data-mp-wn]').click()); await sleep(300);
  ok(await e.q(() => !__el.shadowRoot.querySelector('#exMainBox [data-role="whatsnew"]') && !!localStorage.getItem('bms_whatsnew_seen')), '„Rozumiem” chowa nowości i zapamiętuje wersję');
  const td = await e.q(() => { const x = __el.shadowRoot.querySelector('#exMainBox [data-role="plan-today"]'); return x ? x.textContent : null; });
  ok(td && /Ładuję 02:00–04:00 do 80%, sprzedaję 18:00–20:00/.test(td), 'ekran główny: zdanie „plan na dziś”: ' + td);
  ok(!m.svg && m.paths === 0, 'wykres poziomu baterii usunięty z ekranu głównego (został rachunek dnia i znaczniki)');
  ok(m.chips === 1 && m.btns === 0, 'ekran główny: bez przycisków, aktywne nadpisanie jako znacznik');
  await sleep(2500);
  const fm = await e.q(() => { const s = __el.shadowRoot.getElementById('nodesBox'); return { tick: !!s.querySelector('line[stroke="#ff3b30"]'), tgt: !!s.querySelector('rect[style*="af52de"]') }; });
  ok(fm.tick && fm.tgt, 'pierścień baterii: kreska rezerwy i znacznik celu dnia');
  const ch = await e.q(() => { const b = __el.shadowRoot.getElementById('nodesBox'); return { chips: Array.from(b.querySelectorAll('.nf-chip')).map(c => c.textContent), leg: (b.querySelector('.nf-leg') || {}).textContent || '' }; });
  ok(ch.chips.length >= 3 && /Zgromadzone/.test(ch.chips[0]) && /kWh/.test(ch.chips[0]) && /Do rezerwy 20%/.test(ch.chips[1]) && /Przy tym tempie/.test(ch.chips[2]), 'pasek wskaźników pod schematem: ' + JSON.stringify(ch.chips));
  ok(/rezerwa 20%/.test(ch.leg) && /plan na koniec dnia 55%/.test(ch.leg), 'legenda znaczników: ' + ch.leg);
  // linia PV nie przecina napisów pod słońcem
  const geo = await e.q(() => { const s = __el.shadowRoot.getElementById('nodesBox'); const lines = Array.from(s.querySelectorAll('path.nf-line')); const txt = Array.from(s.querySelectorAll('text')).filter(t => /produkcja PV|dziś/.test(t.textContent)); const pv = lines.find(l => /^M300/.test(l.getAttribute('d'))); const y0 = pv ? Math.min(...pv.getAttribute('d').match(/[\d.]+ ([\d.]+)/g).map(x => parseFloat(x.split(' ')[1]))) : null; const ys = txt.map(t => parseFloat(t.getAttribute('y'))); return { y0, maxTxt: ys.length ? Math.max(...ys) : null }; });
  ok(geo.y0 === null || geo.maxTxt === null || geo.y0 > geo.maxTxt, 'linia PV zaczyna się pod napisami: ' + JSON.stringify(geo));
  await e.q(() => __el.shadowRoot.querySelector('#exMainBox [data-mp-del="x1"]').click()); await sleep(300);
  const calls = await e.q(() => window.__wsCalls);
  ok(calls.some(c => c[0] === 'override_clear' && c[1].id === 'x1'), 'krzyżyk usuwa nadpisanie: ' + JSON.stringify(calls));
  // alert: brak danych z falownika
  await e.q(() => { for (const k of ['sensor.bms_soc', 'sensor.inverter_battery', 'sensor.inverter_battery_soc']) if (__states[k]) __states[k].state = 'unavailable'; __el.hass = __mk(); });
  await sleep(400);
  const al = await e.q(() => { const s = __el.shadowRoot.getElementById('statusBanner'); return { vis: s.style.display !== 'none', t: s.textContent }; });
  ok(al.vis && /Brak danych z falownika/.test(al.t), 'alert: brak danych z falownika: ' + al.t.slice(0, 60));
  await e.page.screenshot({ path: process.env.SHOT || '/tmp/main_ui.png', fullPage: true });
  await b.close();
  console.log(fails ? 'FAILED ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
