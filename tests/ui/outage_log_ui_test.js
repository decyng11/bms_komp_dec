// Dziennik zaników prądu w Ustawieniach → Wyłączenia prądu: lista, podsumowanie, „Kopiuj”, także gdy zapowiedzi są wyłączone.
const { chromium, openCard } = require('./ui_env.js');
const { tab, sr } = require('./extras_helpers.js');
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let fails = 0;
const ok = (n, c, d) => { console.log((c ? 'ok   ' : 'FAIL ') + n + (c ? '' : ' ' + JSON.stringify(d))); if (!c) fails++; };
const it = (o) => Object.assign({ start: '2026-12-23T13:00:00+01:00', end: '2026-12-23T14:30:00+01:00', minutes: 90, ongoing: false, phases: 'L1, L2, L3', full: true, soc0: 80, soc1: 65, kwh: 1.54 }, o);
const ITEMS = [
  it({ start: '2026-12-23T18:00:00+01:00', end: null, minutes: null, ongoing: true, soc1: null, kwh: null }),
  it({}),
  it({ start: '2026-12-02T07:10:00+01:00', end: '2026-12-02T07:21:00+01:00', minutes: 11, phases: 'L2', full: false, soc1: null, kwh: null }),
  it({ start: '2026-11-30T02:00:00+01:00', end: null, minutes: null, phases: '<img src=x onerror=window.__xss=1>', full: false, soc0: null, soc1: null, kwh: null }),
];

(async () => {
  const browser = await chromium.launch();
  for (const mobile of [false, true]) {
    const e = await openCard(browser, mobile ? { mobile: true } : undefined);
    const who = mobile ? 'telefon: ' : '';
    await e.q((items) => {
      window.__svc = window.__svc || {};
      window.__items = items;
      window.__svc['bms_komp_dec.outage_watch_get'] = () => ({ response: { enabled: false, items: [] } });
      window.__svc['bms_komp_dec.outage_log_get'] = () => ({ response: { items: JSON.parse(JSON.stringify(window.__items)) } });
      Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (t) => { window.__copied = t; } } });
    }, ITEMS);
    await tab(e, 'settings');
    await e.q(() => __el.shadowRoot.querySelector('[data-hub="outage"]').click());
    await sleep(600);
    const root = await sr(e, '#outageRoot');
    const txt = await e.q(() => __el.shadowRoot.querySelector('#outageRoot').textContent.replace(/\s+/g, ' '));
    ok(who + 'nagłówek i zapowiedzi wyłączone obok siebie', /Dziennik zaników prądu/.test(txt) && /GUGiK/.test(txt), txt);
    ok(who + 'trwający zanik', /23\.12 18:00.*trwa/.test(txt), txt);
    ok(who + 'zakończony: godziny, czas, z baterii', /23\.12 13:00–14:30/.test(txt) && /1 h 30 min/.test(txt) && /1,5 kWh/.test(txt) && /cała sieć/.test(txt), txt);
    ok(who + 'jedna faza nazwana', /faza L2/.test(txt) && /11 min/.test(txt), txt);
    ok(who + 'koniec niezapisany', /koniec niezapisany/.test(txt), txt);
    ok(who + 'podsumowanie', /4 zaniki/.test(txt) && /łącznie 1 h 41 min/.test(txt), txt);
    ok(who + 'nic nie wstrzykuje HTML', await e.q(() => !window.__xss && !__el.shadowRoot.querySelector('#outageRoot img')));
    ok(who + 'mieści się w szerokości', await e.q(() => { const r = __el.shadowRoot.querySelector('#outageRoot'); return r.scrollWidth <= r.clientWidth + 1; }));
    await e.q(() => __el.shadowRoot.querySelector('#outageRoot [data-olcopy]').click());
    await sleep(300);
    const c = await e.q(() => window.__copied || '');
    ok(who + '„Kopiuj”: pełne daty i czas trwania', /23\.12\.2026 13:00 – 23\.12\.2026 14:30, 1 h 30 min, cała sieć \(L1, L2, L3\)/.test(c), c);
    if (!mobile) {
      await e.q(() => { window.__items = []; const x = __el._exS().outlog; x.at = 0; __el._exOutage(); });
      await sleep(400);
      const t2 = await e.q(() => __el.shadowRoot.querySelector('#outageRoot').textContent.replace(/\s+/g, ' '));
      ok('pusto: wyjaśnienie, kiedy zaniki są widoczne', /Nie zapisano żadnego zaniku/.test(t2) && /UPS/.test(t2), t2);
    }
  }
  await browser.close();
  console.log(fails ? `FAIL ${fails}` : 'PASS'); process.exit(fails ? 1 : 0);
})();
