// 0.9.6.14: Rachunek za prąd → kafelki „Zysk wg PGE (dziś)” i „Wysłano netto (dziś)” z brutto drobnym drukiem + tabela godzin
const { openCard, chromium } = require('./ui_env');
const { billHist, seed, curve, tab, sr } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const HOURS = [
  { godzina: '12–13', pobor: 0.03038, oddanie: 0.00026, netto: 0, cena: 1.5, wartosc: 0, trwa: false },
  { godzina: '13–14', pobor: 0.01516, oddanie: 1.894, netto: 1.87884, cena: 2.0, wartosc: 3.7577, trwa: false },
  { godzina: '14–15', pobor: 0.72926, oddanie: 0.41536, netto: 0, cena: 2.03, wartosc: 0, trwa: false },
  { godzina: '15–16', pobor: 0.01, oddanie: 0.2, netto: 0.19, cena: 2.04, wartosc: 0.3876, trwa: true },
];
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, {});
  await seed(e, { curve: curve() });
  await e.q((h) => {
    const t = new Date().toISOString();
    window.__states['sensor.bms_pge_profit_today'] = { state: '4.15', attributes: { brutto_zl: 4.63, brutto_kwh: 2.31, godziny: h, luki: 0 }, last_updated: t, last_changed: t };
    window.__states['sensor.bms_pge_sent_net_today'] = { state: '2.069', attributes: { brutto_zl: 4.63, brutto_kwh: 2.31, godziny: h, luki: 0 }, last_updated: t, last_changed: t };
    __el.hass = __mk();
  }, HOURS);
  await tab(e, 'bill'); await sleep(900); await billHist(e);
  const t = await sr(e, '#pgeDayBox');
  ok(/Zysk wg PGE \(dziś\)/i.test(t) && /4,15 zł/.test(t), 'kafelek Zysk wg PGE: 4,15 zł');
  ok(/brutto 4,63 zł/.test(t), 'drobny druk: brutto 4,63 zł');
  ok(/Wysłano netto \(dziś\)/i.test(t) && /2,069 kWh/.test(t) && /brutto 2,310 kWh/.test(t), 'kafelek Wysłano netto + brutto kWh');
  ok(!/wg PGE/i.test(await sr(e, '#logTabBody')), 'na zakładce Zysk kafelków PGE nie ma');
  const rows = await e.q(() => { const d = __el.shadowRoot.querySelector('[data-role="pge-hours"]'); return d ? d.querySelectorAll('tr').length : 0; });
  ok(rows === 1 + 4 + 1, 'tabela godzin: nagłówek + 4 godziny + razem (' + rows + ')');
  ok(/\(trwa\)/.test(t), 'bieżąca godzina oznaczona „trwa”');
  ok(/13–14/.test(t) && /3,76 zł/.test(t), 'godzina 13–14: 3,76 zł');
  // brak sensorów PGE → kafelków nie ma
  await e.q(() => { delete window.__states['sensor.bms_pge_profit_today']; delete window.__states['sensor.bms_pge_sent_net_today']; __el._lastLogKey = null; __el.hass = __mk(); });
  await sleep(900);
  const t2 = await sr(e, '#pgeDayBox');
  ok(!/Zysk wg PGE/i.test(t2) && await e.q(() => __el.shadowRoot.querySelector('#pgeDayBox').closest('.section').style.display === 'none'), 'bez sensorów PGE kafelki znikają');
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await b.close();
  console.log(fails ? `FAILS ${fails}` : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
