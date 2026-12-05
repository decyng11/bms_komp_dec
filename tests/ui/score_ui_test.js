// Ocena prognoz na historii (zakładka Modele, dół): przycisk, wywołanie usługi, tabele
const { openCard, chromium } = require('./ui_env');
const { seed, tab } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const DATA = {
  date: '2026-12-05',
  load: { classic: { issued: { n: 8, mae: 4.2, wape: 9.1, bias: 3.2, skill: 0.25, naive_mae: 5.6 }, retro: { n: 12, mae: 2.1, wape: 4.5, bias: -1, skill: 0.6 } } },
  shape: { days: 14, variants: { avg_type: { n: 14, mae_pp: 0.9, mae_evening_pp: 1.4, skill: null }, similar_temp: { n: 12, mae_pp: 0.7, mae_evening_pp: 1.0, skill: 0.22 } } },
  pv: [{ h: 1, raw: { n: 10, mae: 2, wape: 30, bias: 20 }, adj: { n: 10, mae: 1.5, wape: 22, bias: 3 }, skill_raw: 0.1, skill_adj: 0.3 }],
  soc: { days: 7, mae: 8.5, bias: -2, mae_evening: 12.3, bias_evening: -6 },
};
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, {});
  await seed(e, {});
  await e.q((d) => {
    window.__svc = window.__svc || {};
    window.__calls3 = [];
    window.__svc['bms_komp_dec.forecast_scorecard'] = (m) => { window.__calls3.push(m.service); return { response: d }; };
    const S = (v) => ({ state: String(v), attributes: {}, last_updated: new Date().toISOString() });
    ['models_tab', 'load_model_learned', 'load_model_mixed'].forEach((k) => { window.__states['switch.bms_' + k] = S('on'); });
    window.__el.hass = window.__mk();
  }, DATA);
  await sleep(500);
  await tab(e, 'models'); await sleep(1500);
  const txt = () => e.q(() => __el.shadowRoot.getElementById('scoreRoot').textContent.replace(/\s+/g, ' '));
  let t = await txt();
  ok(/Ocena prognoz na historii/.test(t) && /Oceń prognozy/.test(t), 'sekcja i przycisk widoczne');
  await e.q(() => { __el.shadowRoot.querySelector('[data-sc="run"]').click(); });
  await sleep(800);
  t = await txt();
  ok(/wydane/.test(t) && /retro/.test(t) && /\+0,25/.test(t), 'zużycie: wydane/retro i skill');
  ok(/3 dni o podobnej temperaturze/.test(t) && /\+0,22/.test(t), 'kształt godzinowy: warianty');
  ok(/\+1 d/.test(t) && /\+0,30/.test(t), 'PV: horyzont i skill korekty');
  ok(/12,3 pp/.test(t), 'SOC 17–23');
  ok((await e.q(() => window.__calls3.length)) === 1, 'usługa wywołana raz');
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await b.close();
  console.log(fails ? 'FAILED ' + fails : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
