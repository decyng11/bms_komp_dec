// 0.9.6.12 (+0.9.6.13: porównanie z falownikiem, ostrożność z cen): pod wykresem planu — szacunek kosztu, scenariusze PV, powód braku wstrzymania, ostrzeżenie o cenie
const { openCard, chromium } = require('./ui_env');
const { seed, curve, tab, sr } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
(async () => {
  const b = await chromium.launch();
  const open = async (extra) => {
    const e = await openCard(b, {});
    await seed(e, { curve: curve(), monitor: { alarms: [], low_soc_active: false, watches: [] } });
    await e.q((x) => { __states['sensor.bms_plan_curve'].attributes.assumptions = Object.assign({ load_rest_today_kwh: 6, load_today_source: 'tempo dnia', pv_hourly_tomorrow: true }, x); __el.hass = __mk(); }, extra);
    await tab(e, 'ems');
    await e.page.waitForFunction(() => !!__el.shadowRoot.querySelector('#exPlanCv'), null, { timeout: 8000 });
    return await sr(e, '#exPlanBox');
  };
  let t = await open({
    plan_cost: { hours: 30, cost_plan: 4.1, cost_base: 6.35, saving: 2.25, end_soc_plan: 40, end_soc_base: 25 },
    scenarios: { weak: { k: 0.6, min_soc: 10, min_hour: 5, end_soc: 12, hits_floor: true }, good: { k: 1.2, min_soc: 30, min_hour: 6, end_soc: 90, hits_floor: false } },
    inverter_cmp: { available: true, hours: 30, cost_inv: 5.1, cost_plan: 4.1, saving: 1.2, end_soc_inv: 20, end_soc_plan: 40 },
    load_caution: { on: false, applied: false, q: 0.82, mult: 1.1, extra_kwh: 3.0, price_hi: 1.8, price_lo: 0.6 },
    base_hits_floor: false, hold_reason: 'Bateria nie jest wstrzymywana: test.', price_warning: 'Cena zakupu z encji (3.50 zł/kWh) różni się od tabeli.',
  });
  ok(/plan oszczędza ok\. 2[,.]25 zł/.test(t), 'koszt planu i oszczędność');
  ok(/przy słabym PV \(×0[,.]6\) SOC spadnie do 10% o 05:00/.test(t), 'scenariusz słaby ostrzega o progu');
  ok(/przy dobrym PV \(×1[,.]2\) na końcu 90%/.test(t), 'scenariusz dobry');
  ok(/Bateria nie jest wstrzymywana: test\./.test(t), 'powód braku wstrzymania');
  ok(/Cena zakupu z encji/.test(t), 'ostrzeżenie o cenie');
  ok(/Plan a obecne ustawienia falownika \(30 h\)/.test(t) && /plan jest lepszy o ok\. 1[,.]20 zł/.test(t), 'plan vs falownik');
  ok(/kwantyl 82%/.test(t) && /zużycie × 1[,.]10/.test(t) && /tylko podgląd/.test(t), 'ostrożność z cen: podgląd');
  t = await open({ inverter_cmp: { available: false, reason: 'Time of Use jest wyłączone w falowniku: test.' } });
  ok(/Time of Use jest wyłączone w falowniku: test\./.test(t), 'powód braku porównania');
  t = await open({});
  ok(!/Szacunek na|Scenariusze|wstrzymywana|Cena zakupu z encji|obecne ustawienia falownika|Ostrożność zużycia/.test(t), 'stary backend: brak nowych linii');
  console.log(fails ? `FAILS ${fails}` : 'ALL OK'); await b.close(); process.exit(fails ? 1 : 0);
})();
