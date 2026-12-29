// Szybkie akcje w zakładce Plan: 4 wiersze (ignoruj plan, doładuj, sprzedaj, blokada PV), rozwijane, aktywne podświetlone z godziną końca i „Zakończ”
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const seed = (attrs) => {
  const t0 = new Date().toISOString();
  __states['sensor.bms_plan_view'] = { state: 'pv', attributes: Object.assign({ table: [], generated_at: t0 }, attrs), last_updated: t0, last_changed: t0 };
  __el.hass = __mk(); __el.shadowRoot.querySelector('.tab[data-tab="charts"]').click(); __el._planGo('manual');
};
const IDLE = { pause: { active: false, options: [4, 8, 12, 24] }, quick: { sell: { active: false, options: [0.5, 1, 2, 3] }, pv: { active: false, options: [1, 2, 3, 4, 6] } }, overrides: [], charge_speed_kw: 5 };
(async () => {
  const b = await chromium.launch();
  const m = await openCard(b, { mobile: true, admin: true });
  await m.q(() => { window.__sv = []; const rec = (n) => (x) => { window.__sv.push([n, x.service_data]); return { response: {} }; }; window.__svc = {}; ['plan_pause_set', 'plan_pause_clear', 'quick_set', 'quick_clear', 'override_set', 'override_clear'].forEach(n => { window.__svc['bms_komp_dec.' + n] = rec(n); }); });
  await m.q(seed, IDLE); await sleep(1200);
  const g = await m.q(() => {
    const s = __el.shadowRoot.querySelector('[data-tile="ch-quick"]');
    const first = [...__el.shadowRoot.querySelectorAll('[data-tab-content="charts"] [data-tile]')].find((x) => x.getClientRects().length);
    return { has: !!s, first: first && first.dataset.tile, titles: s ? [...s.querySelectorAll('.px-q-tx b')].map(x => x.textContent) : [], on: s ? s.querySelectorAll('.px-q-row.on').length : -1 };
  });
  ok(g.has && g.first === 'ch-quick', 'kafelek „Szybkie akcje” jest na górze widoku „Steruj ręcznie”');
  ok(JSON.stringify(g.titles) === JSON.stringify(['Ignoruj plan', 'Doładuj z sieci', 'Sprzedaj z baterii', 'Zablokuj ładowanie z PV']), 'cztery wiersze: ' + JSON.stringify(g.titles));
  ok(g.on === 0, 'bez aktywnych akcji nic nie jest podświetlone');
  const open = async (id) => { await m.q((id) => __el.shadowRoot.querySelector('[data-q-hd="' + id + '"]').click(), id); await sleep(150); return m.q((id) => { const h = __el.shadowRoot.querySelector('[data-q-hd="' + id + '"]'); const bd = h.nextElementSibling; return { vis: !bd.hidden, btns: [...bd.querySelectorAll('[data-q-h]')].map(x => x.textContent.trim()) }; }, id); };
  let o = await open('sell');
  ok(o.vis && JSON.stringify(o.btns) === JSON.stringify(['30 min', '1 h', '2 h', '3 h']), 'sprzedaż: 30 min / 1 h / 2 h / 3 h: ' + JSON.stringify(o));
  await m.q(() => __el.shadowRoot.querySelector('[data-q-do="sell"][data-q-h="0.5"]').click()); await sleep(500);
  let sv = await m.q(() => window.__sv);
  ok(sv.length === 1 && sv[0][0] === 'quick_set' && sv[0][1].kind === 'sell' && Number(sv[0][1].hours) === 0.5, 'klik „30 min”: quick_set sell 0,5: ' + JSON.stringify(sv));
  await m.q(seed, IDLE); await sleep(300);
  o = await open('pv');
  ok(o.vis && JSON.stringify(o.btns) === JSON.stringify(['1 h', '2 h', '3 h', '4 h', '6 h']), 'blokada PV: 1 / 2 / 3 / 4 / 6 h: ' + JSON.stringify(o));
  await m.q(() => __el.shadowRoot.querySelector('[data-q-do="pv"][data-q-h="6"]').click()); await sleep(500);
  sv = await m.q(() => window.__sv);
  ok(sv.length === 2 && sv[1][0] === 'quick_set' && sv[1][1].kind === 'pv' && Number(sv[1][1].hours) === 6, 'klik „6 h”: quick_set pv 6: ' + JSON.stringify(sv[1]));
  await m.q(seed, IDLE); await sleep(300);
  o = await open('plan');
  ok(JSON.stringify(o.btns) === JSON.stringify(['4 h', '8 h', '12 h', '24 h']), 'ignoruj plan: 4 / 8 / 12 / 24 h');
  await m.q(() => __el.shadowRoot.querySelector('[data-q-do="plan"][data-q-h="8"]').click()); await sleep(500);
  sv = await m.q(() => window.__sv);
  ok(sv[2] && sv[2][0] === 'plan_pause_set' && String(sv[2][1].hours) === '8', 'klik „8 h”: plan_pause_set hours=8');
  await m.q(seed, IDLE); await sleep(300);
  await m.q(() => { const r = __states['sensor.bms_reserve_soc'] || { state: '20', attributes: {} }; r.attributes = Object.assign({}, r.attributes, { capacity_kwh: 20 }); __states['sensor.bms_reserve_soc'] = r; const s = __states[__el._entities ? __el._entities.soc : ''] || Object.entries(__states).filter(([k]) => /battery$|soc$/.test(k) && k !== 'sensor.bms_reserve_soc').map((x) => x[1])[0]; if (s) s.state = '40'; __el.hass = __mk(); }); await sleep(300);
  await open('charge');
  await m.q(() => { const r = __el.shadowRoot.getElementById('exQr'); r.value = '70'; r.dispatchEvent(new Event('input', { bubbles: true })); });
  ok(await m.q(() => /70%/.test(__el.shadowRoot.getElementById('exQv').textContent)), 'suwak pokazuje wybrany cel 70%');
  const est = await m.q(() => __el.shadowRoot.getElementById('exQe').textContent);
  await m.q(() => __el.shadowRoot.querySelector('[data-q-chg]').click()); await sleep(500);
  sv = await m.q(() => window.__sv);
  ok(sv[3] && sv[3][0] === 'override_set' && sv[3][1].kind === 'charge' && Number(sv[3][1].target) === 70 && sv[3][1].until_target === true && /Gotowe ok\. \d\d:\d\d/.test(est), 'klik „Ładuj do 70%”: override_set charge target 70: ' + JSON.stringify(sv[3]) + ' ' + est);
  // aktywne: podświetlone, z godziną końca i „Zakończ”
  await m.q(seed, { pause: { active: true, until_hm: '07:30', next_day: true, options: [4, 8, 12, 24] },
    quick: { sell: { active: true, until_hm: '23:59', options: [0.5, 1, 2, 3] }, pv: { active: true, until_hm: '02:15', options: [1, 2, 3, 4, 6] } },
    overrides: [{ id: 'o1', kind: 'charge', target: 70, end: Date.now() / 1000 + 7200, text: 'Ręczne nadpisanie: ładuję z sieci (do 70%) do 01:40.' }] });
  await sleep(1200);
  const a = await m.q(() => { const s = __el.shadowRoot.querySelector('[data-tile="ch-quick"]'); const on = [...s.querySelectorAll('.px-q-row.on')]; return { n: on.length, txt: on.map(r => r.querySelector('small').textContent), ends: on.map(r => !!r.querySelector('[data-q-end]')), bg: getComputedStyle(on[0]).backgroundColor, ic: getComputedStyle(on[0].querySelector('.px-q-ic')).backgroundColor }; });
  ok(a.n === 4 && a.ends.every(Boolean), 'wszystkie cztery aktywne: podświetlone i z przyciskiem „Zakończ”: ' + JSON.stringify(a));
  ok(/ignorowany do 07:30 jutro/.test(a.txt[0]) && /ładuję z sieci/.test(a.txt[1]) && /Sprzedaż do 23:59/.test(a.txt[2]) && /Blokada do 02:15/.test(a.txt[3]), 'podpisy z godziną końca: ' + JSON.stringify(a.txt));
  ok(a.bg !== 'rgba(0, 0, 0, 0)' && a.ic !== 'rgba(0, 0, 0, 0)', 'tło wiersza i ikona są podświetlone (kolor ' + a.bg + ')');
  await m.q(() => __el.shadowRoot.querySelector('[data-q-end="sell"]').click()); await sleep(500);
  await m.q(() => __el.shadowRoot.querySelector('[data-q-end="charge"]').click()); await sleep(500);
  await m.q(() => __el.shadowRoot.querySelector('[data-q-end="plan"]').click()); await sleep(500);
  sv = await m.q(() => window.__sv);
  ok(sv.slice(4).map(x => x[0]).join() === 'quick_clear,override_clear,plan_pause_clear' && sv[4][1].kind === 'sell' && sv[5][1].id === 'o1', '„Zakończ” woła właściwe usługi: ' + JSON.stringify(sv.slice(4)));
  ok(await m.q(() => { const x = __el.shadowRoot.querySelector('[data-tile="ch-quick"]'); return x.scrollWidth <= x.clientWidth + 1; }), 'telefon: kafelek mieści się w ekranie');
  ok(m.errs.length === 0, 'brak błędów w konsoli: ' + JSON.stringify(m.errs));
  await b.close();
  console.log(fails ? `\n${fails} niepowodzeń` : '\nOK'); process.exit(fails ? 1 : 0);
})();
