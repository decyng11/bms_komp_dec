// Zakładka „Rachunek”: widoczna domyślnie, chowana przełącznikiem, raport, edycja ustawień, odczyty
const { openCard, chromium } = require('./ui_env');
const { billHist, seed, tab } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const DATA = () => ({
  ok: true, configured: true, since: '2026-10-01', zone_now: 'Szczyt', gaps: [], buy_now: 0.8, sell_now: 0.3,
  cfg: { import_entity: 'sensor.x_import', start_day: 1, months: 1, tariff_start: null, readings: ['2026-11-05'], mode: 'net_billing', gross: true, vat: 23, fixed_month: 30, extra_kwh: 0, start_balance: 0, rce: 'hourly', deposit_factor: 1.23, return_pct: 30, expiry_months: 12, bank_factor: 0.8, hourly_balance: true,
    zones: [{ name: 'Dzień', energy: 0.5, dist: 0.3, months: [], days: 'all', hours: '7-13' }, { name: 'Noc', energy: 0.4, dist: 0.1, months: [], days: 'all', hours: '' }] },
  current: { start: '2026-12-01', end: '2026-12-31', days: 31, elapsed: 0.13, hours: 96, import_kwh: 120.5, export_kwh: 40, energy: 90, dist: 40, fixed: 4, covered: 20, total: 114, sales_value: 25, settled_kwh: 0, refund: 0, expired: 0,
    by_zone: { Dzień: { kwh: 80, cost: 70 }, Noc: { kwh: 40.5, cost: 20 } }, sell: { avg_price: 0.31, period_avg_price: 0.28, timing_gain: 1.2, best_hours: [{ hour: '2026-12-02 12:00', price: 0.5, kwh: 2 }] } },
  forecast: { total: 400, low: 350, high: 460, est_kwh: 600, est_hours: 600, energy: 300, dist: 120, fixed: 30, covered: 50, balance: null, import_kwh: 600, export_kwh: 150 },
  compare: { import_meter: 118, export_meter: 41, import_ems: 120.5, export_ems: 40, import_diff: 2.5, export_diff: -1 },
  invoices: [{ from: '2026-11-01', to: '2026-11-30', import_kwh: 560, export_kwh: null, hours: 600, expected: 720, ems_import: 570.5, bal_import: 561.2, ems_export: 100, bal_export: 90, diff_import: 10.5, pct_import: 1.9, diff_bal_import: 1.2, pct_bal_import: 0.2, diff_export: null, pct_export: null, diff_bal_export: null, pct_bal_export: null }],
  history: [{ start: '2026-11-01', end: '2026-11-30', total: 380, import_kwh: 560, complete: true }], lots: [{ amount: 25, expires: '2027-12-31' }],
});
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, {});
  await seed(e, {});
  await e.q((d) => {
    window.__svc = window.__svc || {};
    window.__calls2 = [];
    window.__svc['bms_komp_dec.energybill_get'] = () => ({ response: d });
    window.__svc['bms_komp_dec.energybill_set'] = (m) => { window.__calls2.push(['set', m.service_data.config]); return { response: Object.assign({}, d, { cfg: Object.assign({}, d.cfg, m.service_data.config) }) }; };
    window.__svc['bms_komp_dec.energybill_backfill'] = (m) => { window.__calls2.push(['backfill', m.service_data]); return { response: Object.assign({}, d, { backfilled: 5 }) }; };
    window.__svc['bms_komp_dec.energybill_reading'] = (m) => { window.__calls2.push(['reading', m.service_data]); return { response: d }; };
    window.__states['switch.bms_bill_tab'] = { state: 'on', attributes: {}, last_updated: new Date().toISOString() };
    window.__el.hass = window.__mk();
  }, DATA());
  await sleep(500);
  const hub = () => e.q(() => { const x = __el.shadowRoot.getElementById('hubBill'); return x ? x.style.display : null; });
  ok(await hub() === '', 'hub Rachunek widoczny przy włączonym przełączniku');
  await e.q(() => { window.__states['switch.bms_bill_tab'].state = 'off'; window.__el.hass = window.__mk(); });
  await sleep(1200);
  ok(await hub() === 'none', 'hub Rachunek ukryty po wyłączeniu przełącznika');
  await e.q(() => { window.__states['switch.bms_bill_tab'].state = 'on'; window.__el.hass = window.__mk(); });
  await sleep(1200);
  await tab(e, 'bill'); await sleep(2500); await billHist(e);
  await e.q(() => __el.shadowRoot.querySelector('#billRoot [data-bl="chart"]').click()); await sleep(1200);
  ok(await e.q(() => __el._activeTab === 'stats' && __el._statsSub === 'energy'), '„Wykres okresów” otwiera Wykresy → Energia');
  await tab(e, 'bill'); await sleep(1200); await billHist(e);
  const txt = () => e.q(() => __el.shadowRoot.getElementById('billRoot').textContent.replace(/\s+/g, ' '));
  console.log(await e.q(() => JSON.stringify([__el._activeTab, __el.shadowRoot.getElementById("billRoot").innerHTML.length, __el._ex && __el._ex.bill && [__el._ex.bill.err, !!__el._ex.bill.data]])));
  let t = await txt();
  ok(/Prognoza rachunku/.test(t) && /400,00 zł/.test(t) && /350,00 zł – 460,00 zł/.test(t), 'prognoza i zakres: ' + t.slice(0, 200));
  ok(/Pobór w przedziałach/.test(t) && /Dzień/.test(t) && /Noc/.test(t), 'pobór w przedziałach');
  ok(/Sprzedaż na RCE/.test(t) && /0,310/.test(t) && /\+1,20 zł/.test(t), 'sprzedaż RCE');
  ok(/Historia okresów/.test(t) && /380,00 zł/.test(t), 'historia');
  ok(/05\.11\.2026/.test(t), 'odczyt na liście');
  ok(/Porównanie z fakturą PGE/.test(t) && /01\.11\.2026 – 30\.11\.2026/.test(t) && /\+1,20 kWh \(\+0,2%\)/.test(t) && /\+10,50 kWh \(\+1,9%\)/.test(t), 'faktura: różnice po i bez bilansowania');
  ok(/tylko z 600 z 720 godzin/.test(t) && !/Oddane: faktura/.test(t), 'faktura: ostrzeżenie o brakach, bez pustej strony oddania');
  await e.q(() => { window.__svc['bms_komp_dec.energybill_invoice'] = (m) => { window.__calls2.push(['inv', m.service_data]); return { response: window.__last || { ok: false, cfg: {}, invoices: [], reason: 'x' } }; }; });
  await e.q(() => { const r = __el.shadowRoot.getElementById('billRoot'); const set = (k, v) => { const i = r.querySelector('[data-inv="' + k + '"]'); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); }; set('from', '2026-12-01'); set('to', '2026-12-10'); set('imp', '123,4'); });
  await e.q(() => { window.__last = null; __el._ex.bill.at += 1; __el._exBill(); });
  ok(await e.q(() => __el.shadowRoot.querySelector('[data-inv="imp"]').value === '123,4'), 'faktura: wpisane pola przetrwały odświeżenie');
  await e.q((d) => { window.__last = d; __el.shadowRoot.querySelector('[data-bl="iadd"]').click(); }, DATA()); await sleep(300);
  ok(await e.q(() => { const c = window.__calls2.find(x => x[0] === 'inv'); return !!c && c[1].from === '2026-12-01' && c[1].to === '2026-12-10' && c[1].import_kwh === 123.4 && !('export_kwh' in c[1]); }), 'faktura: wywołanie usługi z liczbą z przecinkiem');
  ok(/Porównanie z drugim licznikiem/.test(t) && /\+2,50 kWh/.test(t), 'porównanie liczników');
  await e.q(() => { __el.shadowRoot.querySelector('[data-bl="view"][data-v="sofar"]').click(); });
  await sleep(300);
  t = await txt();
  ok(/Do zapłaty dotychczas/.test(t) && /114,00 zł/.test(t), 'widok „dotychczas”: ' + t.slice(0, 120));
  await e.q(() => { __el.shadowRoot.querySelector('[data-bl="edit"]').click(); });
  await sleep(300);
  ok(await e.q(() => __el.shadowRoot.querySelectorAll('#billRoot [data-blz]').length) === 2, 'edytor pokazuje 2 przedziały');
  await e.q(() => { __el.shadowRoot.querySelector('[data-bl="zadd"]').click(); });
  await sleep(300);
  ok(await e.q(() => __el.shadowRoot.querySelectorAll('#billRoot [data-blz]').length) === 3, 'dodanie przedziału');
  await e.q(() => { const r = __el.shadowRoot; r.getElementById('blFix').value = '45,5'; r.getElementById('blIe').value = 'sensor.pobor_total'; r.getElementById('blMode').value = 'net_metering'; r.querySelector('[data-bl="save"]').click(); });
  await sleep(500);
  const c = await e.q(() => window.__calls2.filter(x => x[0] === 'set'));
  ok(c.length === 1 && c[0][1].fixed_month === 45.5 && c[0][1].mode === 'net_metering' && c[0][1].zones.length === 3 && c[0][1].import_entity === 'sensor.pobor_total' && c[0][1].zones[0].name === 'Dzień', 'zapis ustawień: ' + JSON.stringify(c).slice(0, 200));
  await e.q(() => { const r = __el.shadowRoot; r.getElementById('blRd').value = '2026-12-05'; r.querySelector('[data-bl="radd"]').click(); });
  await sleep(500);
  const rc = await e.q(() => window.__calls2.filter(x => x[0] === 'reading'));
  ok(rc.length === 1 && rc[0][1].date === '2026-12-05' && rc[0][1].remove === false, 'dodanie odczytu: ' + JSON.stringify(rc));
  await e.q(() => { const x = __el.shadowRoot.querySelector('[data-bl="backfill"]'); if (x) x.click(); });
  await sleep(500);
  const bc = await e.q(() => window.__calls2.filter(x => x[0] === 'backfill'));
  ok(bc.length === 1 && bc[0][1].days === 365, 'import historii: ' + JSON.stringify(bc));
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await b.close();
  console.log(fails ? 'FAILED ' + fails : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
