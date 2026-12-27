// wykres narysowany przy ukrytym kafelku nie może zostać rozciągnięty po pokazaniu; menu nie wchodzi pod pasek HA
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path');
(async () => {
  const js = fs.readFileSync(path.resolve(__dirname, '../../custom_components/bms_komp_dec/frontend/bms-panel.js'), 'utf8');
  const b = await chromium.launch(); let fail = 0; const ok = (n, c, x) => { console.log((c ? 'ok   ' : 'FAIL ') + n + (c ? '' : ' ' + JSON.stringify(x))); if (!c) fail++; };
  const ctx = await b.newContext({ viewport: { width: 1400, height: 800 } }); const p = await ctx.newPage(); const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  await p.route('**/*', r => /^(data|about):/.test(r.request().url()) ? r.continue() : r.abort());
  await p.setContent('<html><body style="margin:0;--header-height:56px"><div id="h" style="width:1100px"></div><div style="height:2000px"></div></body></html>');
  await p.evaluate(() => { window.Chart = class { constructor() {} destroy() {} }; window.Chart._adapters = { _date: class { formats() { return {}; } } }; });
  await p.addScriptTag({ content: js });
  await p.evaluate(() => {
    const el = document.createElement('bms-panel-card'); el.setConfig({ type: 'custom:bms-panel-card' }); document.getElementById('h').appendChild(el);
    el.hass = { states: {}, entities: {}, language: 'pl', callService: async () => {}, callWS: async () => ({}), callApi: async () => [], connection: { subscribeMessage: async () => () => {} } };
    window.el = el;
    // oba wykresy rysowane w chwili, gdy ich kafelek jest niewidoczny (jak przy przenoszeniu na inną zakładkę)
    const days = ['Wczoraj', 'Dziś', 'Jutro', 'SOB', 'NIE'].map((label, i) => ({ label, date: '2026-01-0' + (i + 1), forecast: 15 + i, actual: i < 2 ? 14 : null }));
    const hours = Array.from({ length: 24 }, (_, i) => 0.3 + (i % 5) / 10);
    for (const id of ['chartLoadCons', 'chartHourlyFc']) {
      const cv = el.shadowRoot.getElementById(id); window['wrap_' + id] = cv.closest('.section'); cv.closest('.section').style.display = 'none'; cv.style.display = 'block';
    }
    el._drawLoadConsumptionChart(el.shadowRoot.getElementById('chartLoadCons'), days, null);
    el._drawHourlyForecastChart(el.shadowRoot.getElementById('chartHourlyFc'), hours, null, null);
  });
  const size = () => p.evaluate(() => ['chartLoadCons', 'chartHourlyFc'].map(id => { const cv = el.shadowRoot.getElementById(id); return { id, css: cv.clientWidth, bmp: Math.round(cv.width / (devicePixelRatio || 1)) }; }));
  // pokazanie: kafelki trafiają w widoczne miejsce karty (tak jak po przeniesieniu na panel główny)
  const show = () => p.evaluate(() => {
    const box = document.createElement('div'); el.shadowRoot.appendChild(box);
    for (const id of ['chartLoadCons', 'chartHourlyFc']) { const w = window['wrap_' + id]; w.style.display = 'block'; box.appendChild(w); }
  });
  await show(); await p.waitForTimeout(300);
  let s = await size();
  ok('po pokazaniu kafelka bitmapa ma szerokość wykresu (bez rozciągania)', s.every(c => c.css > 600 && Math.abs(c.css - c.bmp) <= 1), s);
  await p.evaluate(() => { document.getElementById('h').style.width = '700px'; }); await p.waitForTimeout(300);
  s = await size();
  ok('po zwężeniu panelu wykres rysuje się od nowa', s.every(c => c.css > 0 && c.css < 700 && Math.abs(c.css - c.bmp) <= 1), s);
  const top = await p.evaluate(() => { const nav = el.shadowRoot.querySelector('.tabs.side'); return nav ? parseFloat(getComputedStyle(nav).top) : null; });
  ok('menu z boku przykleja się pod paskiem Home Assistant', top === 66, top);
  ok('brak błędów strony', errs.length === 0, errs);
  await b.close(); process.exit(fail ? 1 : 0);
})();
