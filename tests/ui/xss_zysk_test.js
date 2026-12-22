// Zakładka „Zysk i log”: wartości ze stanów i atrybutów encji są pokazywane jako tekst, nie wykonywane jako HTML.
const { openCard, chromium } = require('./ui_env');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let PASS = 0, FAIL = 0;
const check = (n, c, x) => { if (c) PASS++; else { FAIL++; console.log('FAIL:', n, x === undefined ? '' : JSON.stringify(x)); } };
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, { admin: true });
  const P = '<img src=x onerror="window.__xss=1">';
  await e.q((P) => {
    const S = (v, a) => ({ state: String(v), attributes: a || {}, last_updated: new Date().toISOString() });
    window.__states['sensor.bms_reserve_soc'] = S(P, { enabled: true, need_kwh: P, until_hour: P });
    window.__states['sensor.bms_profit_today'] = S('1.5', { export_kwh: P, import_kwh: P, history: [] });
    window.__el.hass = window.__mk();
  }, P);
  await e.q(() => __el.shadowRoot.querySelector('[data-tab="log"]').click());
  await sleep(900);
  const r = await e.q(() => {
    const c = __el.shadowRoot.querySelector('[data-tab-content="log"]');
    return { img: c.querySelectorAll('img[src="x"]').length, xss: window.__xss || 0, text: c.textContent.includes('Rezerwa SOC'), shown: c.textContent.includes('<img src=x') };
  });
  check('zakładka Zysk narysowana', r.text, r);
  check('wartości widoczne jako tekst', r.shown, r);
  check('nic z wartości nie stało się elementem HTML ani się nie wykonało', r.img === 0 && r.xss === 0, r);
  await b.close();
  console.log(`XSS_ZYSK PASS=${PASS} FAIL=${FAIL}`);
  process.exit(FAIL ? 1 : 0);
})();
