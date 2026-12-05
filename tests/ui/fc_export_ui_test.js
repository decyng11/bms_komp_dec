// Ustawienia → Kopie i profile → „Dane do analizy prognoz”: jeden klik wywołuje usługę forecast_export i pobiera plik JSON.
const { openCard, chromium } = require('./ui_env');
const { seed, curve, REPORT, HEALTH, openSec } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const DOC = { filename: 'ems_dane_prognoz_202611201200.json', text: '{"format":"bms_komp_dec_forecast_export","load":{},"insights":{}}', counts: { load_days: 61, pv_days: 40, hour_buckets: 900 } };

(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, { admin: true });
  await seed(e, { curve: curve(), report: REPORT(), health: HEALTH });
  await e.q((doc) => { window.__svc = window.__svc || {}; window.__fcN = 0; window.__dl = [];
    window.__svc['bms_komp_dec.forecast_export'] = () => { window.__fcN++; return { response: JSON.parse(JSON.stringify(doc)) }; };
    __el._dgDownload = (name, text, type) => window.__dl.push({ name, text, type }); }, DOC);
  await openSec(e, 'backup'); await sleep(500);
  const txt = await e.q(() => __el.shadowRoot.textContent);
  ok(/Dane do analizy prognoz/.test(txt) && /bez adresów, haseł ani numerów seryjnych/.test(txt), 'karta „Dane do analizy prognoz” z informacją, że nie ma w niej danych wrażliwych');
  ok(await e.q(() => !!__el.shadowRoot.querySelector('[data-act="fc-export"]')), 'jest przycisk pobierania');
  await e.q(() => __el.shadowRoot.querySelector('[data-act="fc-export"]').click()); await sleep(600);
  const r = await e.q(() => ({ n: window.__fcN, dl: window.__dl, msg: (__el.shadowRoot.getElementById('dgFcExpMsg') || {}).textContent }));
  ok(r.n === 1, 'jedno kliknięcie = jedno wywołanie usługi forecast_export');
  ok(r.dl.length === 1 && r.dl[0].name === DOC.filename && r.dl[0].text === DOC.text && /json/.test(r.dl[0].type), 'pobrano plik z nazwą i treścią z integracji');
  ok(/61 dni zużycia, 40 dni prognoz PV/.test(r.msg), 'komunikat podaje liczbę dni: ' + r.msg);
  // błąd (brak uprawnień): komunikat, bez pobierania, przycisk znów działa
  await e.q(() => { window.__svc['bms_komp_dec.forecast_export'] = () => { throw new Error('Unauthorized'); }; });
  await e.q(() => __el.shadowRoot.querySelector('[data-act="fc-export"]').click()); await sleep(500);
  const r2 = await e.q(() => ({ dl: window.__dl.length, msg: (__el.shadowRoot.getElementById('dgFcExpMsg') || {}).textContent }));
  ok(r2.dl === 1 && /Nie udało się/.test(r2.msg) && /Unauthorized/.test(r2.msg), 'błąd usługi: komunikat i brak drugiego pliku');
  await e.q(() => { window.__svc['bms_komp_dec.forecast_export'] = () => ({ response: {} }); });
  await e.q(() => __el.shadowRoot.querySelector('[data-act="fc-export"]').click()); await sleep(400);
  ok(/pusta odpowiedź/.test(await e.q(() => __el.shadowRoot.getElementById('dgFcExpMsg').textContent)), 'pusta odpowiedź: czytelny komunikat, nie wyjątek');
  await b.close();
  console.log(`FC_EXPORT_UI FAILS ${fails}`);
  process.exit(fails ? 1 : 0);
})();
