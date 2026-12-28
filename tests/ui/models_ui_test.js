// Zakładka „Modele”: ukryta do włączenia przełącznika, karty modeli, auto, tabela, wykres
const { openCard, chromium } = require('./ui_env');
const { seed, curve, tab } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const MODELS = () => ({
  active: 'classic', chosen: 'classic', ready: true, days: 40, need: 21, classic_days: 60,
  rows: [
    { date: '2026-11-12', weekday: 3, actual: 10, classic: 11, learned: 10.2, mixed: 10.6, naive: 12, err_c: 10, err_l: 2, err_b: 6, err_n: 20, src_c: 'issued', src_l: 'retro', src_b: 'retro', better: 'learned', anomaly: false, away: false },
    { date: '2026-11-11', weekday: 2, actual: 12, classic: 11, learned: 13.5, mixed: 12.2, naive: 9, err_c: -8.3, err_l: 12.5, err_b: 1.7, err_n: -25, src_c: 'issued', src_l: 'issued', src_b: 'issued', better: 'classic', anomaly: true, away: false },
  ],
  windows: { '7': { n: 2, mape_c: 9.2, mape_l: 7.3, mape_b: 3.9, mape_n: 22.5, wins_c: 1, wins_l: 1, bias_c: 0.9, bias_l: 7.3 }, '14': { n: 2, mape_c: 9.2, mape_l: 7.3, mape_b: 3.9, mape_n: 22.5, wins_c: 1, wins_l: 1, bias_c: 0.9, bias_l: 7.3 }, '30': { n: 2, mape_c: 9.2, mape_l: 7.3, mape_b: 3.9, mape_n: 22.5, wins_c: 1, wins_l: 1, bias_c: 0.9, bias_l: 7.3 } },
  hourly: { hour: 10, actual: [0.3, 0.3, 0.3, 0.3, 0.3, 0.4, 0.5, 0.6, 0.6, 0.5, 0.5].concat(Array(13).fill(null)), classic: Array(24).fill(0.45), learned: Array(24).fill(0.5) },
  tomorrow: { classic: 11, learned: 10.5, mixed: 10.8 }, weight: 0.6, interval: { pct: 9.5, value: 10.8, low: 9.8, high: 11.8 }, away_days: 0,
});
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, {});
  await seed(e, {});
  await e.q((m) => {
    const S = (v, a) => ({ state: String(v), attributes: a || {}, last_updated: new Date().toISOString() });
    window.__states['sensor.bms_load_forecast'] = S(10, { models: m });
    ['models_tab', 'load_model_learned', 'load_model_mixed'].forEach((k) => { window.__states['switch.bms_' + k] = S('off', {}); });
    window.__el.hass = window.__mk();
  }, MODELS());
  await sleep(500);
  const hub = () => e.q(() => { const x = __el.shadowRoot.getElementById('hubModels'); return x ? x.style.display : null; });
  ok(await hub() === 'none', 'hub Modele ukryty, gdy przełącznik wyłączony');
  await e.q(() => { window.__states['switch.bms_models_tab'].state = 'on'; window.__el.hass = window.__mk(); });
  await sleep(1500);
  ok(await hub() === '', 'hub Modele widoczny po włączeniu przełącznika');
  await tab(e, 'models'); await sleep(1500);
  const r = await e.q(() => {
    const q = (s) => __el.shadowRoot.querySelector(s);
    const cards = [...__el.shadowRoot.querySelectorAll('#modelsRoot .mdl-card')].map(x => x.textContent.replace(/\s+/g, ' '));
    return { cards, tiles: q('[data-role="mdl-tiles"]') && q('[data-role="mdl-tiles"]').textContent.replace(/\s+/g, ' '), rows: __el.shadowRoot.querySelectorAll('[data-role="mdl-table"] tbody tr').length,
      html: q('[data-role="mdl-table"] tbody tr').innerHTML,
      first: q('[data-role="mdl-table"] tbody tr').textContent.replace(/\s+/g, ' '), lines: __el.shadowRoot.querySelectorAll('[data-role="mdl-chart"] polyline').length };
  });
  ok(r.cards.length === 3 && /Mieszany.*60%/.test(r.cards[2]) && /Klasyczny.*aktywny/.test(r.cards[0]) && !/aktywny/.test(r.cards[1]), 'trzy karty, aktywny klasyczny: ' + JSON.stringify(r.cards));
  ok(/9,2%/.test(r.tiles) && /7,3%/.test(r.tiles) && /1 : 1/.test(r.tiles), 'kafelki porównania: ' + r.tiles);
  ok(r.rows === 2 && /12\.11/.test(r.first) && /\+10,0%/.test(r.first) && /retro/.test(r.first) && /class="best"/.test(r.html), 'tabela: ' + r.first);
  ok(r.lines === 0, 'zakładka Modele bez wykresu (przeniesiony do zakładki Wykresy): ' + r.lines);
  await e.q(() => __el.shadowRoot.querySelector('#modelsRoot [data-mdl="chart"]').click()); await sleep(900);
  const st = await e.q(() => ({ tab: __el._activeTab, sub: __el._statsSub, lines: __el.shadowRoot.querySelectorAll('#statsModelsBox [data-role="mdl-chart"] polyline').length }));
  ok(st.tab === 'stats' && st.sub === 'forecast' && st.lines === 3, 'przycisk otwiera Wykresy → Prognozy, wykres ma 3 linie: ' + JSON.stringify(st));
  await tab(e, 'models'); await sleep(900);
  const ex = await e.q(() => ({ iv: (__el.shadowRoot.querySelector('[data-role="mdl-interval"]') || {}).textContent, cols: __el.shadowRoot.querySelectorAll('[data-role="mdl-table"] thead th').length,
    tiles: __el.shadowRoot.querySelector('[data-role="mdl-tiles"]').textContent.replace(/\s+/g, ' '), flag: __el.shadowRoot.querySelectorAll('[data-role="mdl-table"] tbody tr')[1].textContent }));
  ok(/9,8–11,8/.test(ex.iv) && /±9,5%/.test(ex.iv), 'przedział niepewności: ' + ex.iv);
  ok(ex.cols === 6 && /mieszany3,9%/.test(ex.tiles) && /tydzień temu22,5%/.test(ex.tiles), 'kolumny i kafelki: ' + ex.cols + ' ' + ex.tiles);
  ok(/⚠/.test(ex.flag), 'anomalia oznaczona w tabeli');
  await e.q(() => { __el.shadowRoot.querySelector('[data-mdl="pick"][data-v="learned"]').click(); });
  await sleep(300);
  let c = await e.q(() => window.__calls.filter(x => x[0] === 'switch'));
  ok(c.some(x => x[1] === 'turn_on' && x[2].entity_id === 'switch.bms_load_model_learned') && c.some(x => x[1] === 'turn_off' && x[2].entity_id === 'switch.bms_load_model_mixed'), 'klik w Uczący się: włącza uczący, wyłącza mieszany: ' + JSON.stringify(c));
  await e.q(() => { window.__calls.length = 0; __el.shadowRoot.querySelector('[data-mdl="pick"][data-v="mixed"]').click(); });
  await sleep(300);
  c = await e.q(() => window.__calls.filter(x => x[0] === 'switch'));
  ok(c.some(x => x[1] === 'turn_on' && x[2].entity_id === 'switch.bms_load_model_mixed') && c.some(x => x[1] === 'turn_off' && x[2].entity_id === 'switch.bms_load_model_learned'), 'klik w Mieszany: włącza mieszany, wyłącza uczący: ' + JSON.stringify(c));
  ok(await e.q(() => !__el.shadowRoot.querySelector('[data-mdl="auto"]')), 'brak wyboru automatycznego');
  await e.q(() => { window.__calls.length = 0; __el.shadowRoot.querySelector('[data-mdl="win"][data-v="7"]').click(); });
  await sleep(300);
  ok(await e.q(() => __el.shadowRoot.querySelector('.mdl-w.on').textContent) === '7 dni', 'przełącznik okna 7 dni');
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await b.close();
  if (fails) { console.log(fails + ' niepowodzeń'); process.exit(1); }
  console.log('OK');
})();
