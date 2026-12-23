// Licznik gwarancji baterii w „Analizy i narzędzia”: kafelki, formularz (tylko administrator), zapis, bez kasowania wpisywanego tekstu.
const { chromium, openCard } = require('./ui_env.js');
const { seed, curve, REPORT, HEALTH, tab, sr } = require('./extras_helpers.js');
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let fails = 0;
const ok = (n, c, d) => { console.log((c ? 'ok   ' : 'FAIL ') + n + (c ? '' : ' ' + JSON.stringify(d))); if (!c) fails++; };
const W = (o) => Object.assign({ set: true, cfg: { since: '2024-12-23', years: 10, cycles: 6000, mwh: 0 }, source: 'falownik', from: null, used_kwh: 7000, used_cycles: 700, daily_kwh: 10,
  limits: [{ id: 'years', limit: 10, used: 2, pct: 20, left_years: 8, ends: '2034-12-23' }, { id: 'cycles', limit: 6000, used: 700, pct: 12, left_years: 14.5, ends: '2041-06-25' }], first: 'years', expired: false }, o);
const EMPTY = W({ set: false, cfg: { since: '', years: 0, cycles: 0, mwh: 0 }, source: null, used_kwh: null, used_cycles: null, daily_kwh: null, limits: [], first: null });
const box = (e) => e.q(() => { const x = __el.shadowRoot.querySelector('#exWarrBox'); return x ? x.textContent.replace(/\s+/g, ' ').trim() : ''; });
const rerender = (e, w) => e.q((w) => { const st = window.__states['sensor.bms_battery_health']; st.attributes = Object.assign({}, st.attributes, { warranty: w }); st.last_updated = new Date().toISOString(); __el.hass = __mk(); __el._lastLogKey = null; __el._renderLogTab(); }, w);
const open = async (e, w) => {
  await seed(e, { curve: curve(), report: REPORT(), health: Object.assign({}, HEALTH, { warranty: w }) });
  await tab(e, 'tools');
  await e.page.waitForFunction(() => /Gwarancja baterii/.test((__el.shadowRoot.querySelector('#exWarrBox') || {}).textContent || ''), null, { timeout: 8000 });
};

(async () => {
  const browser = await chromium.launch();
  let e = await openCard(browser);
  await open(e, W({}));
  let t = await box(e);
  ok('zużyte cykle i energia ze źródłem', /700/.test(t) && /7,0 MWh/.test(t) && /licznika falownika/.test(t), t);
  ok('czas: zostało 8 lat do 12.2034', /zostało 8 lat/.test(t) && /12\.2034/.test(t), t);
  ok('cykle: 12%, 700 z 6000', /12%/.test(t) && /700 z 6000/.test(t) && /06\.2041/.test(t), t);
  ok('mówi, co skończy się najpierw', /Najpierw skończy się: czas \(12\.2034\)/.test(t), t);

  // administrator zapisuje warunki; sensor w międzyczasie się odświeża i nie kasuje wpisu
  await e.q(() => { window.__out = []; window.__svc = window.__svc || {}; window.__svc['bms_komp_dec.warranty_set'] = (m) => { window.__out.push(m.service_data); return { response: null }; }; });
  await e.q(() => { const r = __el.shadowRoot; const set = (k, v) => { r.querySelector(`#exWarrBox [data-wf="${k}"]`).value = v; }; r.querySelector('#exWarrBox details').open = true; r.querySelector('#exWarrBox [data-wf="cycles"]').focus(); set('since', '2025-03-01'); set('years', '12'); set('cycles', '8000'); set('mwh', '30.5'); });
  await rerender(e, W({ used_cycles: 701, used_kwh: 7010 }));
  await sleep(300);
  const kept = await e.q(() => ['since', 'years', 'cycles', 'mwh'].map((k) => __el.shadowRoot.querySelector(`#exWarrBox [data-wf="${k}"]`).value));
  ok('odświeżenie sensora nie kasuje wpisywanych wartości', JSON.stringify(kept) === JSON.stringify(['2025-03-01', '12', '8000', '30.5']), kept);
  ok('a kafelki się odświeżają', /701/.test(await box(e)), await box(e));
  const styled = await e.q(() => getComputedStyle(__el.shadowRoot.querySelector('#exWarrBox [data-wf="save"]')).borderTopStyle);
  ok('przycisk „Zapisz” w stylu panelu (nie surowy przeglądarki)', styled !== 'outset', styled);
  await e.q(() => __el.shadowRoot.querySelector('#exWarrBox [data-wf="save"]').click());
  await sleep(300);
  const out = await e.q(() => window.__out);
  ok('zapis wysyła liczby i datę', out.length === 1 && out[0].since === '2025-03-01' && out[0].years === 12 && out[0].cycles === 8000 && out[0].mwh === 30.5, out);

  await rerender(e, W({ expired: true, first: 'mwh', limits: [{ id: 'mwh', limit: 6.5, used: 7, pct: 108, left_years: 0, ends: '2026-12-23' }] }));
  await sleep(200);
  ok('przekroczony warunek: ostrzeżenie', /Gwarancja wykorzystana \(energia\)/.test(await box(e)), await box(e));
  await rerender(e, EMPTY);
  await sleep(200);
  t = await box(e);
  ok('pusto: zachęta bez NaN', /Przepisz warunki z karty gwarancyjnej/.test(t) && !/NaN|undefined|null/.test(t), t);
  ok('brak błędów strony', e.errs.length === 0, e.errs);
  await e.ctx.close();

  e = await openCard(browser, { admin: false, mobile: true });
  await open(e, W({}));
  ok('domownik widzi stan, bez formularza', /700 z 6000/.test(await box(e)) && !(await e.q(() => !!__el.shadowRoot.querySelector('#exWarrBox [data-wf]'))), await box(e));
  ok('telefon: bez przewijania w bok', await e.q(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  ok('brak błędów strony (domownik)', e.errs.length === 0, e.errs);
  await browser.close();
  console.log(fails ? `FAILS ${fails}` : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
