// Porady do ustawień z „Zastosuj/Cofnij”, zużycie baterii w zł i rok do roku (EMS i Analizy)
const { openCard, chromium } = require('./ui_env');
const { seed, curve, tab, sr } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const BASE = () => ({ savings: { last30: { days: 0 } }, accuracy: { pv: {}, load: {}, soc: {}, pv_correction: {}, days: [], pv_by_horizon: [] }, reviews: [], reviews_tally: {}, arb_proof: [], pv_correction_on: true,
  advice: [{ id: 'cycle_eff_100', level: 'warn', title: 'Sprawność cyklu <i>100%</i>', text: 'Opis', apply: { key: 'cycle_efficiency', to: 90, from: 100, label: 'Sprawność cyklu baterii' } }],
  advice_done: [],
  yoy: { available: true, window: 30, cur: { revenue: 40, cost: 10, net: 30, import_kwh: 100, export_kwh: 150 }, prev: { revenue: 20, cost: 30, net: -10, import_kwh: 160, export_kwh: 60 }, diff: { revenue: 20, cost: -20, net: 40, import_kwh: -60, export_kwh: 90 }, pct: { revenue: 100, cost: -66.7, net: null, import_kwh: -37.5, export_kwh: 150 }, note: 'Okres porównywany: test.' },
  grid_watch: { rows: [{ date: '2026-12-10', max10: 252, max: 254, min: 231, m250: 41, m253: 0 }], worst: null, warn_v: 250, limit_v: 253, days_over: 1, note: 'Falownik odłącza się powyżej ok. 253 V.', pv_under: null },
  vt_watch: { rows: [{ key: 'grid_l1', label: 'Sieć L1', unit: 'V', now: 243, today: [236, 252], week: [230, 253], record: 254, avg_today: 244 }, { key: 't_dc', label: 'Falownik: DC', unit: '°C', now: 52.5, today: [30.1, 61.2], week: [28, 66.4], record: 70.9, avg_today: 45 }] },
  pv_watch: { rows: [{ date: '2026-12-10', forecast: 6.0, actual: 5.5, ratio: 0.92, peak_w: 4800, share1: 56, status: 'ok', text: 'zgodnie z prognozą' }, { date: '2026-12-09', forecast: 6.0, actual: 2.0, ratio: 0.33, peak_w: 1900, share1: 50, status: 'snow', text: 'poniżej prognozy, możliwy śnieg' }],
    today: { peak_w: 3200, e1: 2.0, e2: 0.0, p1_peak: 2100, p2_peak: 20 }, avg_ratio: 0.62, best_peak_w: 4800, pv_under: { days: [{}, {}, {}], ratio: 0.42 } },
  wear_view: { wear_per_kwh: 0.2, total_wear: 2, days: [{ date: '2026-11-24', dis_kwh: 10, wear_pln: 2, net: 5, net_after: 3 }] },
  plan_story: { text: 'Plan jest stabilny: w ciągu doby zmieniał 0% decyzji.', rows: [{ date: '2026-11-24', slots: { 6: { 'ładowanie': '02:00–04:00' }, 12: { 'ładowanie': '02:00–04:00' }, 18: { 'ładowanie': 'pomijam' } } }] } });
(async () => {
  const b = await chromium.launch();
  for (const admin of [true, false]) {
    const e = await openCard(b, {});
    await seed(e, { curve: curve() });
    await e.q(([base, admin]) => {
      window.__svc = window.__svc || {}; window.__calls2 = []; window.__ad = JSON.parse(JSON.stringify(base));
      window.__svc['bms_komp_dec.insights_get'] = () => ({ response: JSON.parse(JSON.stringify(window.__ad)) });
      window.__svc['bms_komp_dec.advice_apply'] = (d) => { window.__calls2.push('apply:' + (d.service_data || d).id);
        window.__ad.advice = []; window.__ad.advice_done = [{ id: 'cycle_eff_100', label: 'Sprawność cyklu baterii', from: 100, to: 90 }];
        return { response: { ok: true, from: 100, to: 90, advice: [], advice_done: window.__ad.advice_done } }; };
      window.__svc['bms_komp_dec.advice_revert'] = (d) => { window.__calls2.push('revert:' + (d.service_data || d).id);
        window.__ad.advice_done = []; return { response: { ok: true, from: 90, to: 100, advice: [], advice_done: [] } }; };
      if (!admin) window.__admin = false;
      window.__el.hass = window.__mk();
    }, [BASE(), admin]);
    await tab(e, 'ems'); await sleep(1200);
    const t = await sr(e, '#exAdviceBox');
    await tab(e, 'tools'); await sleep(900);
    const t2 = await sr(e, '#exSavBox');
    ok(/Sprawność cyklu/.test(t) && await e.q(() => !__el.shadowRoot.querySelector('#exAdviceBox [data-role="advice-item"] i')), `${admin ? 'admin' : 'zwykły'}: porada widoczna, HTML zescape-owany`);
    const has = await e.q(() => !!__el.shadowRoot.querySelector('#exAdviceBox [data-exi="adv-apply"]'));
    ok(has === admin, `${admin ? 'admin ma' : 'zwykły nie ma'} przycisk Zastosuj`);
    ok(/Rok do roku/.test(t2) && /Rok temu/.test(t2) && /−37%|−38%/.test(t2) && /\+40,00 zł/.test(t2), 'rok do roku: tabela i różnice');
    ok(!/Zużycie baterii w złotówkach|Po zużyciu/.test(t2), 'tabela zużycia baterii usunięta');
    ok(!/Monitor PV|Napięcie sieci|Napięcia i temperatury/.test(t2), 'oszczędności: monitory są w Ustawienia → Monitor');
    await tab(e, 'monitor'); await sleep(1200);
    const t3 = await sr(e, '#monitorRoot');
    ok(/Napięcie sieci/.test(t3) && /252 V/.test(t3) && /41 min/.test(t3), 'monitor: napięcie sieci, tabela');
    ok(/Monitor PV/.test(t3) && /PV1 2,0 kWh/.test(t3) && /PV2 0,0 kWh/.test(t3) && /możliwy śnieg/.test(t3) && /56\/44/.test(t3) && /4,8 kW/.test(t3) && /PV poniżej prognozy 3 doby z rzędu/.test(t3) && /42%/.test(t3), 'monitor PV: stringi, tabela dni, ocena, seria poniżej prognozy');
    ok(/Napięcia i temperatury/.test(t3) && /Sieć L1/.test(t3) && /243 V/.test(t3) && /236–252 V/.test(t3) && /Falownik: DC/.test(t3) && /52,5 °C/.test(t3) && /30,1–61,2 °C/.test(t3) && /70,9 °C/.test(t3), 'napięcia i temperatury: tabela');
    await tab(e, 'ems'); await sleep(600);
    ok(!/Decyzje planu w ciągu doby|Plan jest stabilny/.test(t2), 'oś decyzji planu usunięta');
    if (admin) {
      await e.q(() => __el.shadowRoot.querySelector('#exAdviceBox [data-exi="adv-apply"]').click()); await sleep(500);
      ok(await e.q(() => JSON.stringify(window.__calls2) === '["apply:cycle_eff_100"]'), 'zastosowanie: wywołana usługa z id');
      ok(await e.q(() => !!__el.shadowRoot.querySelector('#exAdviceBox [data-exi="adv-revert"]') && !__el.shadowRoot.querySelector('#exAdviceBox [data-exi="adv-apply"]')), 'po zastosowaniu: jest Cofnij, nie ma Zastosuj');
      await e.q(() => __el.shadowRoot.querySelector('#exAdviceBox [data-exi="adv-revert"]').click()); await sleep(500);
      ok(await e.q(() => JSON.stringify(window.__calls2) === '["apply:cycle_eff_100","revert:cycle_eff_100"]'), 'cofnięcie: wywołana usługa');
    }
    ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
    await e.page.context().close();
  }
  console.log(fails ? `FAILS ${fails}` : 'ALL OK');
  await b.close(); process.exit(fails ? 1 : 0);
})();
