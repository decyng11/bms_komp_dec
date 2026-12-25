// Wykresy zebrane w jednej zakładce: z Zysku i z raportu miesięcznego przycisk prowadzi do Wykresy → Energia z wybranym miesiącem.
const { openCard, chromium } = require('./ui_env');
const { seed, curve, REPORT, HEALTH, tab, billHist } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const DAYS = Array.from({ length: 25 }, (_, i) => ({ date: `2026-11-${String(1 + i).padStart(2, '0')}`, net: Math.round(Math.sin(i) * 300) / 100 }));
const state = (e) => e.q(() => ({ tab: __el._activeTab, sub: __el._statsSub, range: __el._en && __el._en.range ? [__el._en.range.start.getMonth() + 1, __el._en.range.start.getDate(), __el._en.range.end.getDate()] : null,
  label: (__el.shadowRoot.querySelector('#energyRoot [data-en="menu"]') || {}).textContent || '' }));
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, {});
  await seed(e, { curve: curve(), report: REPORT({ year: 2026, month: 11, title: 'Listopad 2026', days: DAYS, days_with_data: 25 }), health: HEALTH });
  await tab(e, 'bill'); await sleep(900); await billHist(e); await sleep(600);
  ok(await e.q(() => !__el.shadowRoot.querySelector('#exReportBox .bms-bal')), 'raport miesięczny: bez własnego wykresu dni');
  ok(await e.q(() => !!__el.shadowRoot.querySelector('#exReportBox [data-ex="rep-chart"]')), 'raport: przycisk do wykresu');
  await e.q(() => __el.shadowRoot.querySelector('#exReportBox [data-ex="rep-chart"]').click()); await sleep(1500);
  const r = await state(e);
  ok(r.tab === 'stats', 'otwiera zakładkę Wykresy (' + JSON.stringify(r) + ')');
  ok(r.range && r.range[0] === 11 && r.range[1] === 1 && r.range[2] === 30, 'Energia ustawiona na listopad (' + JSON.stringify(r) + ')');
  ok(/listopad/i.test(r.label), 'podpis okresu: listopad (' + r.label + ')');
  // Rachunek → „Wykres okresów”
  await tab(e, 'bill'); await sleep(900); await billHist(e); await sleep(600);
  const hasBl = await e.q(() => !!__el.shadowRoot.querySelector('#billRoot [data-bl="chart"]'));
  if (hasBl) { await e.q(() => __el.shadowRoot.querySelector('#billRoot [data-bl="chart"]').click()); await sleep(1200); const w = await state(e); ok(w.tab === 'stats' && w.sub === 'energy', 'Rachunek → Wykresy → Energia (' + JSON.stringify(w) + ')'); }
  else console.log('info: brak okresów rozliczeniowych w danych testowych');
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await b.close();
  console.log(fails ? `FAILS ${fails}` : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
