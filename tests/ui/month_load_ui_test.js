// Miesięczna prognoza zużycia w „Rachunek i cel”: sumy, tabela doba po dobie z prognozą obok realnego
const { openCard, chromium } = require('./ui_env');
const { billHist, seed, curve, tab, sr } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

const BASE = () => ({ savings: { last30: { days: 0 } }, accuracy: { pv: {}, load: {}, soc: {}, pv_correction: {}, days: [], pv_by_horizon: [] }, reviews: [], reviews_tally: {}, arb_proof: [], pv_correction_on: true, wear_cost: 0 });
const BILL = () => ({ forecast: null, goal: null, goal_value: 0, breakdown: [], month_title: null, piggy: null,
  load_month: { so_far: 94, rest: 227, total: 321, avg_day: 9.4, prev_total: 279, days_left: 20,
    rows: [{ date: '2026-11-09', act: 10, fc: 12, today: false, future: false }, { date: '2026-11-10', act: 4, fc: 11, today: true, future: false }, { date: '2026-11-11', act: null, fc: 11, today: false, future: true }] } });
async function mk(b, bill) {
  const e = await openCard(b, {});
  await seed(e, { curve: curve() });
  await e.q(([base, bill]) => {
    window.__svc = window.__svc || {};
    window.__svc['bms_komp_dec.insights_get'] = () => ({ response: Object.assign(JSON.parse(JSON.stringify(base)), bill === undefined ? {} : { bill: JSON.parse(JSON.stringify(bill)) }) });
    window.__el.hass = window.__mk();
  }, [BASE(), bill]);
  await tab(e, 'bill'); await sleep(1200); await billHist(e);
  return e;
}
const q = (e, sel) => e.q((sel) => { const x = __el.shadowRoot.querySelector('#exGoalBox ' + sel); return x ? { t: x.textContent.replace(/\s+/g, ' ').trim(), s: x.getAttribute('data-status'), w: (x.querySelector('[data-role="bar"]') || {}).style ? x.querySelector('[data-role="bar"]').style.width : null } : null; }, sel);

(async () => {
  const b = await chromium.launch();
  const e = await mk(b, BILL());
  const lm = await e.q(() => { const x = __el.shadowRoot.querySelector('#exGoalBox [data-role="load-month"]'); if (!x) return null; return { sum: x.querySelector('[data-role="lm-sum"]').textContent.replace(/\s+/g, ' '), rows: [...x.querySelectorAll('[data-role="lm-row"]')].map(r => [...r.children].map(c => c.textContent.trim())) }; });
  ok(lm && /Dotąd 94,0 kWh/.test(lm.sum) && /~227,0 kWh/.test(lm.sum) && /~321,0 kWh/.test(lm.sum) && /śr. 9,4/.test(lm.sum) && /poprzedni miesiąc 279,0/.test(lm.sum), 'sumy miesiąca: ' + JSON.stringify(lm && lm.sum));
  ok(lm && lm.rows.length === 3 && lm.rows[0].join('|') === '09.11|12,0|10,0|−2,0', 'dzień miniony: prognoza obok realnego i różnica: ' + JSON.stringify(lm && lm.rows[0]));
  ok(lm && /dziś/.test(lm.rows[1][0]) && lm.rows[1][1] === '~11,0' && lm.rows[2][2] === '—', 'dziś i przyszłość: prognoza z tyldą, brak realnego: ' + JSON.stringify(lm && lm.rows));
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await b.close();
  if (fails) { console.log(fails + ' niepowodzeń'); process.exit(1); }
  console.log('OK');
})();
