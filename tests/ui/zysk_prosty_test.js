// Zakładka Zysk ma być krótka: słupki miesięcy, „Dzisiaj” i „Od początku”, dwa odnośniki.
// Reszta jest w Ustawieniach: sterowanie w EMS, cel i raport w „Rachunek za prąd”, analizy i dziennik w „Analizy i narzędzia”.
const { openCard, chromium } = require('./ui_env');
const { seed, curve, REPORT, HEALTH, tab, sr } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const day = (i) => { const d = new Date(2026, 11, 22 - i); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const P = (a, n, s) => ({ days: 30, actual: a, nobat: n, simple: s, vs_nobat: n - a, vs_simple: s - a, stock: 0 });
const INS = {
  savings: { today: P(2.1, 5.4, 3.9), last30: P(140, 255, 190), month: P(120, 205, 160), year: P(1400, 2550, 1900), total: P(1400, 2550, 1900),
    daily: Array.from({ length: 12 }, (_, i) => ({ date: day(11 - i), actual: 3, nobat: 8, simple: 6, complete: true })), since: day(30), params: { cap: 10, eff: .9, floor: 15 } },
  accuracy: { days: Array.from({ length: 10 }, (_, i) => ({ date: day(10 - i), pv_fc: 10, pv_act: 8, load_fc: 12, load_act: 10, soc_mae: 4 })), pv: { mape: 18.5, bias: 12, n: 10 }, load: { mape: 20, bias: 20, n: 10 }, soc: { mae: 4.5, n: 10 }, pv_correction: {} },
  reviews: [], arb_proof: [{ date: day(1), in: 3.4, out: 4.1, leak: 0, level: 'ok', text: 'z sieci nic nie sprzedano' }],
  cost_forecast: { today: { so_far: 2.1, rest_plan: 3.4, total: 5.5 }, tomorrow: { plan: 4.2 }, note: 'Szacunek z planu.' },
  wear_view: { wear_per_kwh: .2, days: [{ date: day(1), kwh: 6, wear: 1.2, net: 4, after: 2.8 }] },
  plan_story: { text: 'Plan zmieniał się 2 razy.', rows: [] }, yoy: { available: false, note: 'Porównanie pojawi się po roku.' }, pv_caution: { current: 90 },
  bill: { goal: { status: 'ok', text: 'wydane 80 zł z 250 zł', pct: 32 }, forecast: { projected: -180, low: -220, high: -140 } },
  deeds: { text: '12 okien ładowania' }, advice: [{ id: 'a', title: 'Podnieś rezerwę', text: 'Rano brakowało energii.', apply: { to: 20 } }],
  price_views: { calendar: Array.from({ length: 8 }, (_, i) => ({ date: day(7 - i), avg: .6, level: 'mid' })), heat: Array.from({ length: 5 }, (_, i) => ({ date: day(4 - i), h: Array(24).fill(.5) })) },
};
const AN = { cfg: {}, auto: {}, sim: { days: 40, extrapolated: false, note: 'Szacunek.', savings_year: { pv: 2000, battery: 800, ems: 300, total: 3100 }, cfg: {},
  scenarios: [{ key: 'nopv', name: 'Bez PV i bez baterii', period: 400, year: 3650 }, { key: 'ems', name: 'PV + bateria + EMS', period: 120, year: 1100 }] } };

async function setup(b, opts = {}, ins = INS, pre) {
  const e = await openCard(b, opts);
  if (pre) await e.q(pre);
  await seed(e, { curve: curve(), report: REPORT(), health: HEALTH });
  await e.q(([ins, an, days]) => {
    window.__svc = window.__svc || {};
    window.__svc['bms_komp_dec.insights_get'] = () => ({ response: JSON.parse(JSON.stringify(ins)) });
    window.__svc['bms_komp_dec.analysis_get'] = () => ({ response: JSON.parse(JSON.stringify(an)) });
    const S = (v, a) => ({ state: String(v), attributes: a || {}, last_updated: new Date().toISOString() });
    const st = window.__states;
    st['sensor.bms_profit_today'] = S(2.1, { export_kwh: 4, import_kwh: 6, months: [['2026-07', 142], ['2026-08', 128], ['2026-09', 76], ['2026-10', 18], ['2026-11', -24], ['2026-12', -31.2]].map(([month, net]) => ({ month, net })), history: days.map((date, i) => ({ date, net: i % 3 ? 3 : -2 })) });
    st['sensor.bms_profit_month'] = S(-31.2); st['sensor.bms_profit_total'] = S(412.5);
    st['sensor.bms_pge_profit_today'] = S(1.2, { brutto_zl: 1.4, brutto_kwh: 3, godziny: [{ godzina: '12–13', pobor: 0, oddanie: 1, netto: 1, cena: 1, wartosc: 1.2 }] });
    st['sensor.bms_pge_sent_net_today'] = S(2.4);
    ['profit_check', 'auto_apply'].forEach((k) => { st['switch.bms_' + k] = S('off', { friendly_name: k }); });
    st['number.bms_min_sell_margin'] = S(0.2, { min: 0, max: 5, step: 0.01 });
    const now = new Date().toISOString();
    st['sensor.bms_decision_log'] = S(9, { entries: Array.from({ length: 9 }, (_, i) => ({ ts: now, kind: 'command', level: 'ok', msg: 'komenda ' + i })) });
    window.__el.hass = window.__mk();
  }, [ins, AN, Array.from({ length: 20 }, (_, i) => day(19 - i))]);
  return e;
}
const q = (e, f, a) => e.q(f, a);
const vis = (e, sel) => q(e, (sel) => { const x = __el.shadowRoot.querySelector(sel); return !!x && x.getClientRects().length > 0; }, sel);
const hub = async (e, k) => { await tab(e, 'settings'); await q(e, (k) => __el.shadowRoot.querySelector(`[data-hub="${k}"]`).click(), k); await sleep(900); };

(async () => {
  const b = await chromium.launch();
  const e = await setup(b, { mobile: true });
  await tab(e, 'log'); await sleep(1500);

  // ---- Zysk: trzy kafelki, mieści się bez długiego przewijania
  const tiles = await q(e, () => [...__el.shadowRoot.querySelectorAll('[data-tab-content="log"] [data-tile]')].map(t => t.dataset.tile));
  ok(JSON.stringify(tiles) === JSON.stringify(['log-bilans', 'log-sums', 'log-records', 'log-links']), 'Zysk: cztery kafelki ' + JSON.stringify(tiles));
  const h = await q(e, () => Math.round(__el.shadowRoot.querySelector('#logTabBody').getBoundingClientRect().height));
  ok(h > 250 && h < 700, 'Zysk na telefonie: wysokość ' + h + ' px (< 700)');
  const card = async () => (await q(e, () => __el.shadowRoot.querySelector('[data-tile="log-bilans"]').innerText)).replace(/\s+/g, ' ');
  ok(/Grudzień: dopłacasz/i.test(await card()) && /[-−]31,20 zł/.test(await card()), 'bieżący miesiąc słowami: ' + await card());
  ok(await q(e, () => __el.shadowRoot.querySelectorAll('#logTabBody [data-month]').length === 6), 'sześć miesięcy');
  ok(await q(e, () => !__el.shadowRoot.querySelector('#logTabBody [data-bar]') && /lipiec/i.test(__el.shadowRoot.querySelector('[data-month="2026-07"]').getAttribute('aria-label'))), 'bez słupków — same przyciski miesięcy (wykres jest w Wykresach)');
  await q(e, () => __el.shadowRoot.querySelector('[data-month="2026-07"]').click()); await sleep(300);
  ok(/Lipiec: na plusie/i.test(await card()) && /\+142,00 zł/.test(await card()), 'dotknięcie pokazuje wybrany miesiąc: ' + await card());
  await q(e, () => __el.shadowRoot.querySelector('#logTabBody [data-zl="chart"]').click()); await sleep(1200);
  ok(await q(e, () => __el._activeTab === 'stats' && __el._statsSub === 'energy' && !!__el._en && __el._en.range.start.getMonth() === 6 && __el._en.range.start.getDate() === 1), '„Wykres tego miesiąca” otwiera Wykresy → Energia z lipcem');
  await tab(e, 'log'); await sleep(600);
  ok(await q(e, () => { const x = [...__el.shadowRoot.querySelectorAll('[data-tile="log-sums"] .chart-card')].map((c) => Math.round(c.getBoundingClientRect().top)); return x.length === 2 && x[0] === x[1]; }), '„Dzisiaj” i „Od początku” obok siebie');
  const t = await sr(e, '#logTabBody');
  ok(/Dzisiaj/.test(t) && /\+2,10 zł/.test(t) && /Od początku/.test(t) && /\+412,50 zł/.test(t), 'dziś i od początku');
  ok(!/Co EMS zrobił|ostatnie 14 dni|Oszczędność|wysłane/.test(t), 'na Zysku nie ma starych bloków');
  ok((await sr(e, '.tabs .tab[data-tab="log"] .tl')) === 'Zysk', 'nazwa zakładki: Zysk');

  // ---- odnośniki
  await q(e, () => __el.shadowRoot.querySelector('#logTabBody [data-zl="tools"]').click()); await sleep(900);
  ok(await q(e, () => __el._activeTab === 'tools') && await vis(e, '#journalBox'), '„Szczegóły i dziennik” otwiera Analizy z dziennikiem');
  await tab(e, 'log'); await sleep(300);
  await q(e, () => __el.shadowRoot.querySelector('#logTabBody [data-zl="bill"]').click()); await sleep(900);
  ok(await q(e, () => __el._activeTab === 'bill'), 'odnośnik „Rachunek za prąd”');
  await q(e, () => __el.shadowRoot.querySelector('#billRoot [data-bl="sub"][data-v="hist"]').click()); await sleep(900);

  // ---- Rachunek: cel, raport miesięczny, PGE
  const goal = await sr(e, '#exGoalBox');
  ok(goal && /Rachunek i cel/.test(goal) && /Cel miesięczny/.test(goal) && /Jutro wg planu/.test(goal), 'Rachunek: cel i prognoza kosztu');
  ok(/Listopad 2026/.test(await sr(e, '#exReportBox')), 'Rachunek: raport miesięczny');
  const pge = await sr(e, '#pgeDayBox');
  ok(pge && /Zysk wg PGE \(dziś\)/i.test(pge) && /1,20 zł/.test(pge) && /2,400 kWh/.test(pge) && await q(e, () => __el.shadowRoot.querySelectorAll('#pgeDayBox [data-role="pge-hours"] tr').length === 3), 'Rachunek: kafelki i godziny PGE');

  // ---- EMS: funkcje automatyczne i porady
  await hub(e, 'ems');
  ok(await vis(e, '[data-tile="ems-auto"]') && await vis(e, '[data-tile="ems-advice"]'), 'EMS: funkcje automatyczne i porady');
  const adv = await sr(e, '#exAdviceBox');
  ok(adv && /Podnieś rezerwę/.test(adv) && /Ostrożność prognozy PV/.test(adv), 'EMS: porady do ustawień i ostrożność PV');
  ok(/Rezerwa SOC/.test(await sr(e, '#autoBox')), 'EMS: aktualna rezerwa SOC');
  await q(e, () => { window.__calls.length = 0; __el.shadowRoot.querySelector('#autoBox [data-switch="switch.bms_profit_check"]').click(); }); await sleep(600);
  ok(await q(e, () => window.__calls.some(c => c[0] === 'switch' && c[1] === 'toggle' && c[2].entity_id === 'switch.bms_profit_check')), 'przełącznik działa w nowym miejscu');
  await q(e, () => { window.__calls.length = 0; const i = __el.shadowRoot.querySelector('#autoBox input[data-number="number.bms_min_sell_margin"]'); i.value = '0,35'; i.value = '0.35'; i.dispatchEvent(new Event('change', { bubbles: true })); }); await sleep(600);
  ok(await q(e, () => window.__calls.some(c => c[0] === 'number' && c[1] === 'set_value' && c[2].value === 0.35)), 'pole liczbowe zapisuje');
  await q(e, () => { window.__noconfirm = true; window.__calls.length = 0; __el.shadowRoot.querySelector('#autoBox [data-service="auto_apply_now"]').click(); }); await sleep(600);
  ok(await q(e, () => window.__calls.some(c => c[0] === 'bms_komp_dec' && c[1] === 'auto_apply_now')), 'przycisk „Zastosuj propozycję teraz”');

  // ---- Analizy i narzędzia
  await hub(e, 'tools');
  ok(/Zapłaciłeś/.test(await sr(e, '#exSavBox')) && /\+115,00 zł/.test(await sr(e, '#exSavBox')), 'oszczędności z wyborem okresu');
  await q(e, () => __el.shadowRoot.querySelector('#exSavBox [data-exi="period"][data-p="month"]').click()); await sleep(200);
  ok(/\+85,00 zł/.test(await sr(e, '#exSavBox')), 'zmiana okresu');
  ok(await q(e, () => !!__el.shadowRoot.querySelector('#exSimBox table')), 'symulacja roczna');
  ok(/18,5%/.test(await sr(e, '#exAccBox')), 'trafność prognoz');
  ok(/Test zaniku sieci/.test(await sr(e, '#exToolsBox')) && /rozbudowa/.test(await sr(e, '#exToolsBox')), 'test zaniku sieci i rozbudowa');
  ok(/89,2%/.test(await sr(e, '#exHealthBox')), 'zdrowie baterii');
  ok(await q(e, () => __el.shadowRoot.querySelectorAll('#journalBox [data-role="journal-row"]').length === 9), 'pełny dziennik');
  await q(e, () => { window.__calls.length = 0; __el.shadowRoot.querySelector('#journalBox [data-logclear="problems"]').click(); }); await sleep(400);
  ok(await q(e, () => window.__calls.some(c => c[1] === 'log_clear' && c[2].only === 'problems')), 'czyszczenie dziennika');

  // ---- usunięte z panelu
  const all = await q(e, () => __el.shadowRoot.querySelector('.app').textContent);
  ['Z samą baterią', 'zasługa EMS', 'Co EMS zrobił za Ciebie', 'Kalendarz drogich dni', 'Mapa cieplna', 'nie sprzedajemy prądu z sieci', 'Zużycie baterii w złotówkach', 'Decyzje planu w ciągu doby', 'dzień po dniu', 'Porównanie pojawi się po roku']
    .forEach((w) => ok(!all.includes(w), 'usunięte: ' + w));
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await e.page.context().close();

  // ---- rok do roku pojawia się, gdy są dane
  const y = await setup(b, {}, Object.assign({}, INS, { yoy: { available: true, note: 'ok', cur: { actual: 10 }, prev: { actual: 20 }, diff: { actual: -10 }, pct: { actual: -50 } } }));
  await hub(y, 'tools');
  ok(/Rok do roku/.test(await sr(y, '#exSavBox')), 'rok do roku widoczny, gdy jest rok danych');
  await y.page.context().close();

  // ---- bez bilansu miesięcy (starsza integracja) widać przynajmniej bieżący miesiąc
  const n = await setup(b, {});
  await n.q(() => { delete window.__states['sensor.bms_profit_today'].attributes.months; window.__states['sensor.bms_profit_today'].last_updated = 'y'; window.__el.hass = window.__mk(); });
  await tab(n, 'log'); await sleep(900);
  ok(await q(n, () => __el.shadowRoot.querySelectorAll('#logTabBody [data-month]').length === 1) && /[-−]31,20 zł/.test(await sr(n, '#logTabBody')), 'jeden słupek z bieżącego miesiąca');
  await n.page.context().close();

  // ---- Rachunek wyłączony: raport i cel zostają w Analizach, odnośnik znika
  const off = await setup(b, {});
  await off.q(() => { window.__states['switch.bms_bill_tab'] = { state: 'off', attributes: {}, last_updated: 'x' }; window.__el.hass = window.__mk(); });
  await tab(off, 'log'); await sleep(900);
  ok(!(await vis(off, '#logTabBody [data-zl="bill"]')), 'bez Rachunku nie ma odnośnika');
  await hub(off, 'tools');
  ok(await vis(off, '#exReportBox') && await vis(off, '#exGoalBox'), 'raport i cel są w Analizach');
  await off.page.context().close();

  // ---- tryb prosty chowa Analizy
  const s = await setup(b, {});
  await s.q(() => { window.__states['switch.bms_simple_mode'] = { state: 'on', attributes: {}, last_updated: 'x' }; window.__el.hass = window.__mk(); });
  await tab(s, 'settings'); await sleep(500);
  ok(!(await vis(s, '[data-hub="tools"]')), 'tryb prosty: bez „Analiz i narzędzi”');
  await s.page.context().close();

  // ---- stary zapisany układ nie przeciąga przeniesionych kafelków z powrotem, bez admina bez błędów
  const old = await setup(b, { admin: false }, INS, () => { localStorage.setItem('bms_panel_layout', JSON.stringify({ v: 2, order: { log: ['log-sim', 'log-bilans', 'log-auto', 'log-today'] }, hidden: ['log-accuracy'] })); });
  await tab(old, 'log'); await sleep(900);
  const ot = await q(old, () => [...__el.shadowRoot.querySelectorAll('[data-tab-content="log"] [data-tile]')].map(t => t.dataset.tile));
  ok(ot.length === 4 && ot.includes('log-bilans'), 'stary układ: cztery kafelki ' + JSON.stringify(ot));
  await hub(old, 'tools'); await hub(old, 'ems');
  ok(old.errs.length === 0, 'bez admina brak błędów JS ' + JSON.stringify(old.errs));

  await b.close();
  console.log(fails ? `FAILS ${fails}` : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
