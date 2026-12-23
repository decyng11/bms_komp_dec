// Zakładka Zysk i bloki z niej przeniesione (EMS): wartości ze stanów i atrybutów encji są pokazywane jako tekst, nie wykonywane jako HTML.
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
    window.__states['sensor.bms_profit_today'] = S('1.5', { months: [{ month: P, net: P }, { month: '2026-12"><img src=x onerror="window.__xss=1">', net: 1 }, { month: '2026-11', net: P }, { month: '2026-10', net: 5 }], history: [] });
    window.__el.hass = window.__mk();
  }, P);
  await e.q(() => __el.shadowRoot.querySelector('[data-tab="log"]').click());
  await sleep(900);
  const read = (tab, word) => e.q(([tab, word]) => {
    const c = __el.shadowRoot.querySelector(`[data-tab-content="${tab}"]`);
    return { img: c.querySelectorAll('img[src="x"]').length, xss: window.__xss || 0, text: c.textContent.includes(word), shown: c.textContent.includes('<img src=x') };
  }, [tab, word]);
  const r = await read('log', 'Dzisiaj');
  await e.q(() => __el.shadowRoot.querySelector('.tab[data-tab="ems"]').click());
  await sleep(900);
  const m = await read('ems', 'Rezerwa SOC');
  // Zysk pokazuje wyłącznie liczby i nazwy miesięcy — wartości w złym formacie są pomijane
  check('Zysk: tylko poprawny miesiąc ma słupek', await e.q(() => __el.shadowRoot.querySelectorAll('#logTabBody [data-month]').length === 1));
  check('Zysk: śmieci z atrybutu nie trafiają na ekran', !r.shown, r);
  check('EMS: wartości widoczne jako tekst', m.shown, m);
  for (const [n, x] of [['Zysk', r], ['EMS', m]]) {
    check(n + ' narysowane', x.text, x);
    check(n + ': nic z wartości nie stało się elementem HTML ani się nie wykonało', x.img === 0 && x.xss === 0, x);
  }
  await b.close();
  console.log(`XSS_ZYSK PASS=${PASS} FAIL=${FAIL}`);
  process.exit(FAIL ? 1 : 0);
})();
