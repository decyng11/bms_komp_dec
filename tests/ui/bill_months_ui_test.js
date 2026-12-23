// Rachunek: tabela „Miesiąc po miesiącu” i lista faktur z PGE (także stare i bez kWh), na telefonie bez poziomego przewijania
const { openCard, chromium } = require('./ui_env');
const { billHist, seed, tab } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const inv = (i, extra) => Object.assign({ number: 'F/' + i, kind: 'faktura', issued: '2026-' + String(i).padStart(2, '0') + '-05', from: '2026-' + String(i - 1).padStart(2, '0') + '-01', to: '2026-' + String(i - 1).padStart(2, '0') + '-28', import_kwh: 100 + i, export_kwh: 10, amount: 40 + i }, extra || {});
const DATA = () => ({
  ok: false, configured: true, reason: 'Brak godzin w tym okresie.', gaps: [], cfg: { mode: 'net_billing', gross: true, vat: 23, readings: [] }, history: [], invoices: [],
  months: [
    { month: '2026-12', ongoing: true, src: 'ems', partial: false, import_kwh: 310.4, export_kwh: 45, cost: 240.5, pstryk: null },
    { month: '2026-11', ongoing: false, src: 'meter', partial: false, import_kwh: 420, export_kwh: null, cost: 330, pstryk: { bought_kwh: 418, cost: 300.25, revenue: 12, balance: -288.25 } },
    { month: '2026-10', ongoing: false, src: 'ems', partial: true, import_kwh: 365, export_kwh: 130, cost: null, pstryk: null },
  ],
  pge: { amount: 99, due: '2026-12-28', bank_kwh: null, fetched: '2026-12-22T12:00', counts: { docs: 14, invoices: 9, no_kwh: 2 },
    history: [inv(12, { kind: 'prognoza', import_kwh: null, export_kwh: null, from: null, to: null, amount: 250.5 }), inv(11), inv(10), inv(9), inv(8), inv(7), inv(6), inv(5), inv(3, { kind: 'korekta', amount: -12, number: '<img src=x onerror=window.__x=1>' })] },
});
(async () => {
  const b = await chromium.launch();
  for (const mobile of [false, true]) {
    const e = await openCard(b, { mobile });
    await seed(e, {});
    await e.q((d) => {
      window.__svc = window.__svc || {};
      window.__svc['bms_komp_dec.energybill_get'] = () => ({ response: d });
      window.__el.hass = window.__mk();
    }, DATA());
    await tab(e, 'bill'); await sleep(2000); await billHist(e);
    const txt = () => e.q(() => __el.shadowRoot.getElementById('billRoot').textContent.replace(/\s+/g, ' '));
    let t = await txt();
    const tag = mobile ? 'telefon' : 'komputer';
    ok(/Miesiąc po miesiącu/.test(t), tag + ': jest tabela miesięcy');
    const rows = await e.q(() => Array.from(__el.shadowRoot.querySelectorAll('#billRoot [data-role="months"] tbody tr')).map((r) => r.textContent.replace(/\s+/g, ' ')));
    ok(rows.length === 3, tag + ': trzy miesiące (' + rows.length + ')');
    ok(/grudzień 2026/.test(rows[0]) && /trwa/.test(rows[0]) && /310/.test(rows[0]) && /240,50 zł/.test(rows[0]) && /EMS/.test(rows[0]), tag + ': bieżący miesiąc: ' + rows[0]);
    ok(/listopad 2026/.test(rows[1]) && /licznik operatora/.test(rows[1]) && /—/.test(rows[1]) && /Pstryk/.test(rows[1]) && /300,25 zł/.test(rows[1]), tag + ': miesiąc z licznika, z Pstrykiem: ' + rows[1]);
    ok(/niepełne dane/.test(rows[2]) && /—/.test(rows[2]), tag + ': braki oznaczone, bez kosztu: ' + rows[2]);
    ok(/Faktury z PGE/.test(t) && /250,50 zł/.test(t) && /faktura prognozowa/.test(t), tag + ': lista faktur z PGE');
    const list = () => e.q(() => __el.shadowRoot.querySelectorAll('#billRoot [data-role="pge-inv"] > div').length);
    ok(await list() === 6, tag + ': na start 6 najnowszych (' + await list() + ')');
    await e.q(() => __el.shadowRoot.querySelector('#billRoot [data-bl="allinv"]').click()); await sleep(400);
    ok(await list() === 9, tag + ': „pokaż wszystkie” pokazuje 9 (' + await list() + ')');
    t = await txt();
    ok(/korekta/i.test(t) && /-12,00 zł|−12,00 zł/.test(t), tag + ': korekta z ujemną kwotą');
    ok(/Dokumenty z PGE: 14/.test(t) && /faktury: 9/.test(t) && /bez odczytu kWh: 2/.test(t), tag + ': ile PGE zwróciło');
    ok(await e.q(() => !window.__x && !__el.shadowRoot.querySelector('#billRoot img')), tag + ': numer faktury nie wstrzykuje HTML');
    ok(await e.q(() => { const r = __el.shadowRoot.getElementById('billRoot'); return r.scrollWidth <= r.clientWidth + 1; }), tag + ': bez poziomego przewijania');
    await e.q(() => __el.shadowRoot.querySelector('#billRoot [data-role="months"]').scrollIntoView());
    await sleep(300);
    await e.page.screenshot({ path: `bill_months_${tag}.png` });
    ok(e.errs.length === 0, tag + ': brak błędów JS ' + JSON.stringify(e.errs));
    await e.ctx.close();
  }
  await b.close();
  console.log(fails ? `FAILS ${fails}` : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
