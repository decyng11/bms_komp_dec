// Rachunek: na wierzchu paragon i pobór wg stref; reszta pod „Historia i faktury” i „Ustawienia taryfy”.
const { openCard, chromium } = require('./ui_env');
const { seed, tab } = require('./extras_helpers');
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
async function setup(b, data, opts) {
  const e = await openCard(b, Object.assign({ mobile: true }, opts || {}));
  await seed(e, {});
  await e.q((d) => {
    window.__svc = window.__svc || {};
    window.__svc['bms_komp_dec.energybill_get'] = () => ({ response: d });
    window.__states['switch.bms_bill_tab'] = { state: 'on', attributes: {}, last_updated: new Date().toISOString() };
    window.__el.hass = window.__mk();
  }, data);
  await sleep(500);
  await tab(e, 'bill'); await sleep(2200);
  return e;
}
const txt = (e) => e.q(() => __el.shadowRoot.getElementById('billRoot').innerText.replace(/\s+/g, ' '));
const vis = (e, sel) => e.q((s) => { const x = __el.shadowRoot.querySelector(s); return !!x && x.getClientRects().length > 0; }, sel);
const click = async (e, sel) => { await e.q((s) => __el.shadowRoot.querySelector(s).click(), sel); await sleep(500); };
(async () => {
  const b = await chromium.launch();
  const e = await setup(b, DATA());
  let t = await txt(e);
  ok(/Grudzień, prognoza/i.test(t), 'nagłówek paragonu: ' + t.slice(0, 120));
  ok(!/wzrosły opłaty stałe/i.test(t), 'bez flagi nie ma przypomnienia');
  ok(/Prąd 300,00 zł/.test(t) && /Przesył 120,00 zł/.test(t) && /Opłaty stałe 30,00 zł/.test(t) && /Z depozytu −50,00 zł/.test(t) && /Do zapłaty 400,00 zł/.test(t), 'pozycje paragonu sumują się do kwoty');
  ok(/Kiedy bierzesz prąd \(do dziś\)/i.test(t) && /Dzień, 80,0 kWh 70,00 zł/.test(t) && /Noc, 40,5 kWh 20,00 zł/.test(t), 'pobór wg stref');
  ok(!/Historia okresów|Porównanie z fakturą|Odczyty licznika/.test(t), 'szczegóły nie zaśmiecają wierzchu');
  ok(!(await vis(e, '#billExtraHome')), 'raport miesięczny i PGE schowane na wierzchu');
  ok(await e.q(() => __el.shadowRoot.getElementById('billRoot').getBoundingClientRect().height < 700), 'mieści się na ekranie telefonu');
  await click(e, '#billRoot [data-bl="sub"][data-v="hist"]');
  t = await txt(e);
  ok(/Historia okresów/.test(t) && /Porównanie z fakturą PGE/.test(t) && /Odczyty licznika/.test(t), '„Historia i faktury” pokazuje szczegóły');
  ok(await vis(e, '#billExtraHome'), 'w szczegółach wraca raport miesięczny');
  await click(e, '#billRoot [data-bl="sub"][data-v="main"]');
  ok(/Do zapłaty 400,00 zł/.test(await txt(e)) && !/Historia okresów/.test(await txt(e)), '‹ Rachunek wraca');
  await click(e, '#billRoot [data-bl="edit"]');
  ok(await e.q(() => !!__el.shadowRoot.getElementById('blFix') && __el.shadowRoot.querySelectorAll('#billRoot [data-blz]').length === 2) && !/Do zapłaty|Historia okresów/.test(await txt(e)), '„Ustawienia taryfy” otwiera sam formularz');
  await click(e, '#billRoot [data-bl="cancel"]');
  ok(/Do zapłaty 400,00 zł/.test(await txt(e)), 'Anuluj wraca na paragon');
  await click(e, '#billRoot [data-bl="sub"][data-v="hist"]');
  await tab(e, 'main'); await sleep(200); await tab(e, 'bill'); await sleep(900);
  ok(!/Historia okresów/.test(await txt(e)), 'ponowne wejście zaczyna od paragonu');
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await e.page.context().close();

  const g = await setup(b, Object.assign(DATA(), { gaps: ['brak cen zakupu od 3 dni'] }), { admin: false });
  ok(/brak cen zakupu od 3 dni/.test(await txt(g)), 'ostrzeżenie o brakach widoczne na wierzchu');
  ok(!(await vis(g, '#billRoot [data-bl="edit"]')), 'bez admina nie ma ustawień taryfy');
  await g.page.context().close();

  const f = await setup(b, Object.assign(DATA(), { fee_notice: true }));
  ok(/wzrosły opłaty stałe/i.test(await txt(f)) && /Ustawienia taryfy/.test(await txt(f)), '2027: przypomnienie o opłatach stałych z drogą do ustawień');
  await f.page.context().close();
  const f2 = await setup(b, Object.assign(DATA(), { fee_notice: true }), { admin: false });
  ok(!/wzrosły opłaty stałe/i.test(await txt(f2)), 'bez admina nie przypominamy (nie może zapisać)');
  await f2.page.context().close();

  const n = await setup(b, Object.assign(DATA(), { ok: false, configured: false, current: null, forecast: null, reason: 'Brak taryfy.' }));
  ok(/Brak taryfy\./.test(await txt(n)) && /Skonfiguruj rachunek/.test(await txt(n)), 'bez konfiguracji: powód i przycisk');
  await n.page.context().close();
  await b.close();
  console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
