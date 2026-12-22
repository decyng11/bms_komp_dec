// Reguły tygodniowe w kafelku „Ręczne nadpisanie planu”
const { openCard, chromium } = require('./ui_env');
const { seed, tab } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch(); const e = await openCard(b, { mobile: true });
  await seed(e, {});
  await e.q(() => {
    window.__calls3 = []; window.__svc = window.__svc || {};
    for (const n of ['week_rule_set', 'week_rule_delete']) window.__svc['bms_komp_dec.' + n] = (m) => { window.__calls3.push([n, m.service_data]); return { response: {} }; };
    const t0 = new Date().toISOString();
    __states['sensor.bms_plan_view'] = { state: 'pv', last_updated: t0, last_changed: t0, attributes: {
      overrides: [{ id: 'w1-2026-12-22', rule: 'w1', kind: 'no_sell', text: 'Reguła tygodniowa: nie sprzedaję do 21:00.' }],
      week_rules: [{ id: 'w1', kind: 'no_sell', days: [0, 1, 2, 3, 4], start: '17:00', end: '21:00', on: true, text: 'nie sprzedawaj z baterii, pn–pt 17:00–21:00', last: '21.12 17:00–21:00 · bateria 60% → 45% <img src=x onerror="window.__xss=1">' }] } };
    __el.hass = __mk();
  });
  await tab(e, 'charts'); await sleep(2000);
  const box = () => e.q(() => __el.shadowRoot.getElementById('exOvrBox').textContent.replace(/\s+/g, ' '));
  const click = (sel) => e.q((s) => __el.shadowRoot.querySelector('#exOvrBox ' + s).click(), sel);
  let t = await box();
  ok(/Reguły tygodniowe/.test(t) && /pn–pt 17:00–21:00/.test(t) && /Ostatnio: 21\.12 .*60% → 45%/.test(t), 'lista reguł z ostatnim wynikiem');
  ok(await e.q(() => !window.__xss && !__el.shadowRoot.querySelector('#exOvrBox [data-px-del]')), 'okno reguły bez przycisku „Usuń nadpisanie”, wynik bez HTML');
  await click('[data-wk-on="w1"]'); await sleep(300);
  await click('[data-wk-del="w1"]'); await sleep(300);
  ok(await e.q(() => { const c = window.__calls3; return c[0][0] === 'week_rule_set' && c[0][1].id === 'w1' && c[0][1].enabled === false && c[1][0] === 'week_rule_delete' && c[1][1].id === 'w1'; }), 'wyłącz i usuń wołają usługi');
  await e.q(() => { const r = __el.shadowRoot.getElementById('exOvrBox'); const set = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
    set(r.querySelector('select[data-wk="kind"]'), 'charge'); });
  await sleep(200);
  await e.q(() => { const r = __el.shadowRoot.getElementById('exOvrBox'); const set = (s, v) => { const el = r.querySelector(s); el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); };
    set('[data-wk="target"]', '90'); set('[data-wk="start"]', '23:00'); set('[data-wk="end"]', '05:00');
    const so = r.querySelector('[data-wk-day="5"]'); so.click(); });
  await click('[data-wk-add]'); await sleep(300);
  ok(await e.q(() => { const c = window.__calls3[2]; return !!c && c[0] === 'week_rule_set' && c[1].kind === 'charge' && c[1].target === 90 && c[1].start === '23:00' && c[1].end === '05:00' && JSON.stringify(c[1].days) === '[0,1,2,3,4,5]'; }), 'nowa reguła: akcja, cel, godziny, dni');
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await e.q(() => { const old = __states['sensor.bms_plan_view']; const t1 = new Date(Date.now() + 1000).toISOString();
    __states['sensor.bms_plan_view'] = { state: 'pv', last_updated: t1, last_changed: t1, attributes: Object.assign({}, old.attributes, { week_rules: [Object.assign({}, old.attributes.week_rules[0], { last: '21.12 17:00–21:00 · bateria 60% → 45% · pobrano 0,5 kWh · oddano 0,0 kWh' })] }) };
    __el.hass = __mk(); });
  await sleep(1500);
  ok(/pobrano 0,5 kWh/.test(await box()), 'lista odświeża się po nowym wyniku');
  await e.q(() => __el.shadowRoot.querySelector('[data-tile="ch-override"]').scrollIntoView());
  await e.page.locator('[data-tile="ch-override"]').screenshot({ path: '/mnt/user-data/outputs/reguly-tygodniowe.png' });
  await b.close(); console.log('WEEKUI fails=' + fails); process.exit(fails ? 1 : 0);
})();
