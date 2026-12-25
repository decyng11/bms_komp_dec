// Zakładka „Plan”: najpierw plan słowami; szybkie akcje i wykresy pod przyciskami.
const { openCard, chromium } = require('./ui_env');
const { seed, curve, REPORT, HEALTH, tab } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

const setView = (e, extra) => e.q((extra) => {
  const p = (n) => String(n).padStart(2, '0');
  const base = new Date(); base.setMinutes(0, 0, 0);
  const row = (i, action, label, o) => { const d = new Date(base.getTime() + i * 3600000);
    return Object.assign({ t: `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:00:00`, h: d.getHours(), day: `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`, action, label, buy: 0.9, sell: 0.4, soc: 60, floor: 15, pv: 0, load: 1, cost: 0 }, o || {}); };
  const rows = [row(-2, 'grid', 'STARA GODZINA'),
    row(0, 'home', 'Bateria zasila dom', { soc: 58 }), row(1, 'home', 'Bateria zasila dom', { soc: 55 }),
    row(2, 'sell', 'Sprzedaj z baterii', { sell: 0.95, soc: 40 }), row(3, 'sell', 'Sprzedaj z baterii', { sell: 1.1, soc: 30 }),
    row(4, 'home', 'Bateria zasila dom', { soc: 22 }),
    row(5, 'grid', 'Ładuj z sieci', { buy: 0.7, soc: 60 }), row(6, 'grid', 'Ładuj z sieci', { buy: 0.62, soc: 90 }),
    row(7, 'pv', 'Ładuj z PV', { soc: 95 })];
  window.__states['sensor.bms_plan_view'] = { state: 'ok', attributes: Object.assign({ table: rows, overrides: [], pause: { active: false } }, extra), last_updated: new Date().toISOString() };
  window.__el.hass = window.__mk();
}, extra || {});
const vis = (e, t) => e.q((t) => { const x = __el.shadowRoot.querySelector(`[data-tab-content="charts"] [data-tile="${t}"]`); return !!x && x.getClientRects().length > 0; }, t);
const words = (e) => e.q(() => (__el.shadowRoot.querySelector('#planWords') || {}).innerText || '');
const click = async (e, sel) => { await e.q((s) => __el.shadowRoot.querySelector(s).click(), sel); await sleep(900); };

(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, { mobile: true });
  await seed(e, { curve: curve(), report: REPORT(), health: HEALTH });
  await setView(e);
  await tab(e, 'charts'); await sleep(1500);
  ok(await vis(e, 'ch-words'), 'plan słowami widoczny od razu');
  for (const t of ['ch-quick', 'ch-plan24', 'ch-override', 'ch-energy', 'ch-pvprod', 'ch-prices']) ok(!(await vis(e, t)), 'na start ukryte: ' + t);
  let s = await words(e);
  ok(/Teraz według planu/i.test(s) && /Bateria zasila dom/.test(s), 'teraz: co robi dom: ' + s.slice(0, 120));
  ok(!/STARA GODZINA/.test(s), 'miniona godzina pominięta');
  ok(/Sprzedaj z baterii/.test(s) && /1,10 zł/.test(s), 'sprzedaż z najlepszą ceną');
  ok(/Ładuj z sieci/.test(s) && /do 90%/.test(s) && /0,62 zł/.test(s), 'ładowanie: do ilu i od jakiej ceny');
  ok(!/bateria 67% · do \d\d:00 · bateria/.test(s.replace(/\s+/g, ' ')), 'karta „Teraz” nie powtarza słowa „bateria”');
  ok(/55%/.test(s) && /22%/.test(s), 'dom z baterii: do ilu spadnie');
  ok(/Ładuj z PV/.test(s), 'ładowanie z PV');
  ok((s.match(/Sprzedaj z baterii/g) || []).length === 1, 'sąsiednie godziny złączone');
  ok(/1 zmian/.test(s) && /niezastosowan/.test(s), 'ostrzeżenie: plan zakłada niezastosowaną zmianę harmonogramu');
  ok(await e.q(() => __el.shadowRoot.querySelector('#logTabBody, [data-tab-content="charts"]').scrollWidth <= 392), 'mieści się w telefonie');

  await click(e, '#planWords [data-pl="manual"]');
  ok(await vis(e, 'ch-quick') && await vis(e, 'ch-override') && !(await vis(e, 'ch-words')) && !(await vis(e, 'ch-plan24')), 'Steruj ręcznie: szybkie akcje i nadpisanie');
  await click(e, '#planBack');
  ok(await vis(e, 'ch-words') && !(await vis(e, 'ch-quick')), '‹ Plan wraca');
  await click(e, '#planWords [data-pl="charts"]');
  ok(await vis(e, 'ch-hourly') && await vis(e, 'ch-day') && !(await vis(e, 'ch-quick')) && !(await vis(e, 'ch-words')), '„Godzina po godzinie i dzień wstecz”: tabela bez wykresów');
  await click(e, '#planBack');
  await click(e, '#planWords [data-pl="stats"]'); await sleep(700);
  ok(await e.q(() => __el._activeTab === 'stats' && __el._statsSub === 'power' && ['ch-plan24', 'ch-energy'].every((t) => { const x = __el.shadowRoot.querySelector('[data-tab-content="stats"] [data-tile="' + t + '"]'); return !!x && x.getClientRects().length > 0; })), '„Pokaż wykresy” otwiera Wykresy → Przebiegi i ceny');
  ok(await e.q(() => { const c = __el.shadowRoot.querySelector('#exPlanCv'); return !!c && c.getBoundingClientRect().width > 200; }), 'wykres planu narysowany w pełnej szerokości');
  await tab(e, 'main'); await sleep(300); await tab(e, 'charts'); await sleep(900);
  ok(await vis(e, 'ch-words') && !(await vis(e, 'ch-plan24')), 'ponowne wejście zaczyna od planu słowami');

  await setView(e, { pause: { active: true, until_hm: '18:00' }, overrides: [{ id: 'a', kind: 'no_sell', text: 'Ręczne nadpisanie: <img src=x onerror="window.__xss=1"> nie sprzedaję' }] });
  await sleep(1200); s = await words(e);
  ok(/wstrzymany do 18:00/.test(s), 'pauza planu widoczna: ' + s.slice(0, 160));
  ok(/Ręczne nadpisanie/.test(s) && await e.q(() => !window.__xss && !__el.shadowRoot.querySelector('#planWords img')), 'nadpisanie pokazane jako tekst');
  await setView(e, { table: [] }); await sleep(1200);
  ok(/jeszcze nie jest policzony/.test(await words(e)), 'brak tabeli: komunikat zamiast pustki');
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await b.close();
  console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
