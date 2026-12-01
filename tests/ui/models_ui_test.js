// Zakładka „Modele”: ukryta do włączenia przełącznika, karty modeli, auto, tabela, wykres
const { openCard, chromium } = require('./ui_env');
const { seed, curve, tab } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const MODELS = () => ({
  active: 'classic', auto: false, chosen: 'classic', pick: 'classic', pick_at: null, ready: true, days: 40, need: 21, classic_days: 60,
  rows: [
    { date: '2026-11-12', weekday: 3, actual: 10, classic: 11, learned: 10.2, err_c: 10, err_l: 2, src_c: 'issued', src_l: 'retro', better: 'learned' },
    { date: '2026-11-11', weekday: 2, actual: 12, classic: 11, learned: 13.5, err_c: -8.3, err_l: 12.5, src_c: 'issued', src_l: 'issued', better: 'classic' },
  ],
  windows: { '7': { n: 2, mape_c: 9.2, mape_l: 7.3, wins_c: 1, wins_l: 1, bias_c: 0.9, bias_l: 7.3 }, '14': { n: 2, mape_c: 9.2, mape_l: 7.3, wins_c: 1, wins_l: 1, bias_c: 0.9, bias_l: 7.3 }, '30': { n: 2, mape_c: 9.2, mape_l: 7.3, wins_c: 1, wins_l: 1, bias_c: 0.9, bias_l: 7.3 } },
  hourly: { hour: 10, actual: [0.3, 0.3, 0.3, 0.3, 0.3, 0.4, 0.5, 0.6, 0.6, 0.5, 0.5].concat(Array(13).fill(null)), classic: Array(24).fill(0.45), learned: Array(24).fill(0.5) },
  tomorrow: { classic: 11, learned: 10.5 },
});
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, {});
  await seed(e, {});
  await e.q((m) => {
    const S = (v, a) => ({ state: String(v), attributes: a || {}, last_updated: new Date().toISOString() });
    window.__states['sensor.bms_load_forecast'] = S(10, { models: m });
    ['models_tab', 'load_model_learned', 'load_model_auto'].forEach((k) => { window.__states['switch.bms_' + k] = S('off', {}); });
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
      first: q('[data-role="mdl-table"] tbody tr').textContent.replace(/\s+/g, ' '), lines: __el.shadowRoot.querySelectorAll('[data-role="mdl-chart"] polyline').length };
  });
  ok(r.cards.length === 2 && /Klasyczny.*aktywny/.test(r.cards[0]) && !/aktywny/.test(r.cards[1]), 'dwie karty, aktywny klasyczny: ' + JSON.stringify(r.cards));
  ok(/9,2%/.test(r.tiles) && /7,3%/.test(r.tiles) && /1 : 1/.test(r.tiles), 'kafelki porównania: ' + r.tiles);
  ok(r.rows === 2 && /12\.11/.test(r.first) && /\+10,0%/.test(r.first) && /retro/.test(r.first) && /Uczący/.test(r.first), 'tabela: ' + r.first);
  ok(r.lines === 3, 'wykres ma 3 linie: ' + r.lines);
  await e.q(() => { __el.shadowRoot.querySelector('[data-mdl="pick"][data-v="learned"]').click(); });
  await sleep(300);
  let c = await e.q(() => window.__calls.filter(x => x[0] === 'switch'));
  ok(c.some(x => x[1] === 'turn_on' && x[2].entity_id === 'switch.bms_load_model_learned'), 'klik w Uczący się włącza przełącznik: ' + JSON.stringify(c));
  await e.q(() => { window.__calls.length = 0; __el.shadowRoot.querySelector('[data-mdl="auto"]').click(); });
  await sleep(300);
  c = await e.q(() => window.__calls.filter(x => x[0] === 'switch'));
  ok(c.some(x => x[1] === 'turn_on' && x[2].entity_id === 'switch.bms_load_model_auto'), 'auto włącza przełącznik: ' + JSON.stringify(c));
  await e.q(() => { window.__calls.length = 0; __el.shadowRoot.querySelector('[data-mdl="win"][data-v="7"]').click(); });
  await sleep(300);
  ok(await e.q(() => __el.shadowRoot.querySelector('.mdl-w.on').textContent) === '7 dni', 'przełącznik okna 7 dni');
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await b.close();
  if (fails) { console.log(fails + ' niepowodzeń'); process.exit(1); }
  console.log('OK');
})();
