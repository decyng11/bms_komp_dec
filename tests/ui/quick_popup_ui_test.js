// Przycisk ⚡ w nagłówku: okno z szybkimi akcjami, plakietka z liczbą aktywnych, te same usługi co kafelek w Planie
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const seed = (attrs) => {
  const t0 = new Date().toISOString();
  __states['sensor.bms_plan_view'] = { state: 'pv', attributes: Object.assign({ table: [], generated_at: t0 }, attrs), last_updated: t0, last_changed: t0 };
  __el.hass = __mk();
};
const IDLE = { pause: { active: false, options: [4, 8, 12, 24] }, quick: { sell: { active: false, options: [0.5, 1, 2, 3] }, pv: { active: false, options: [1, 2, 3, 4, 6] } }, overrides: [] };
(async () => {
  const b = await chromium.launch();
  for (const mobile of [true, false]) {
    const tag = mobile ? 'telefon' : 'komputer';
    const m = await openCard(b, { mobile, admin: true });
    await m.q(() => { window.__sv = []; window.__svc = {}; ['plan_pause_set', 'plan_pause_clear', 'quick_set', 'quick_clear', 'override_set', 'override_clear'].forEach(n => { window.__svc['bms_komp_dec.' + n] = (x) => { window.__sv.push([n, x.service_data]); return { response: {} }; }; }); });
    await m.q(seed, IDLE); await sleep(1000);
    ok(await m.q(() => { const b = __el.shadowRoot.getElementById('quickBtn'); return !!b && __el.shadowRoot.getElementById('quickN').hidden; }), tag + ': przycisk ⚡ jest, bez plakietki gdy nic nie działa');
    ok(await m.q(() => { const o = __el.shadowRoot.getElementById('quickOv'); return !o || o.hidden; }), tag + ': okno domyślnie zamknięte');
    await m.q(() => __el.shadowRoot.getElementById('quickBtn').click()); await sleep(300);
    const t = await m.q(() => { const o = __el.shadowRoot.getElementById('quickOv'); const r = o.querySelector('.inb').getBoundingClientRect(); return { vis: !o.hidden, titles: [...o.querySelectorAll('.px-q-tx b')].map(x => x.textContent), exp: __el.shadowRoot.getElementById('quickBtn').getAttribute('aria-expanded'), w: r.width, vw: innerWidth }; });
    ok(t.vis && t.titles.length === 4 && t.exp === 'true' && t.w <= t.vw, tag + ': okno pokazuje cztery wiersze: ' + JSON.stringify(t));
    await m.q(() => __el.shadowRoot.querySelector('#quickOv [data-q-hd="sell"]').click()); await sleep(200);
    await m.q(() => __el.shadowRoot.querySelector('#quickOv [data-q-do="sell"][data-q-h="1"]').click()); await sleep(500);
    const sv = await m.q(() => window.__sv);
    ok(sv.length === 1 && sv[0][0] === 'quick_set' && sv[0][1].kind === 'sell' && Number(sv[0][1].hours) === 1, tag + ': klik „1 h” w oknie woła quick_set: ' + JSON.stringify(sv));
    await m.q(seed, Object.assign({}, IDLE, { pause: { active: true, until_hm: '17:44', options: [4, 8, 12, 24] }, quick: { sell: { active: true, until_hm: '10:44', options: [0.5, 1, 2, 3] }, pv: { active: false, options: [1, 2, 3, 4, 6] } } })); await sleep(1300);
    const a = await m.q(() => ({ n: __el.shadowRoot.getElementById('quickN').textContent, hid: __el.shadowRoot.getElementById('quickN').hidden, on: __el.shadowRoot.querySelectorAll('#quickOv .px-q-row.on').length, ends: __el.shadowRoot.querySelectorAll('#quickOv [data-q-end]').length }));
    ok(a.n === '2' && !a.hid && a.on === 2 && a.ends === 2, tag + ': plakietka 2, dwa podświetlone wiersze z „Zakończ”: ' + JSON.stringify(a));
    await m.q(() => __el.shadowRoot.querySelector('#quickOv [data-q-end="plan"]').click()); await sleep(500);
    ok((await m.q(() => window.__sv)).some(x => x[0] === 'plan_pause_clear'), tag + ': „Zakończ” w oknie woła plan_pause_clear');
    await m.page.keyboard.press('Escape'); await sleep(200);
    ok(await m.q(() => __el.shadowRoot.getElementById('quickOv').hidden), tag + ': Esc zamyka okno');
    await m.q(() => __el.shadowRoot.getElementById('quickBtn').click()); await sleep(200);
    await m.q(() => __el.shadowRoot.querySelector('#quickOv [data-quick="close"]').click()); await sleep(200);
    ok(await m.q(() => __el.shadowRoot.getElementById('quickOv').hidden), tag + ': ✕ zamyka okno');
    // kafelek w Planie zostaje
    await m.q(() => __el.shadowRoot.querySelector('.tab[data-tab="charts"]').click()); await sleep(600);
    ok(await m.q(() => !!__el.shadowRoot.querySelector('[data-tile="ch-quick"] .px-q-row')), tag + ': kafelek „Szybkie akcje” w Planie nadal jest');
    ok(m.errs.length === 0, tag + ': brak błędów w konsoli: ' + JSON.stringify(m.errs));
  }
  await b.close();
  console.log(fails ? `\n${fails} niepowodzeń` : '\nOK'); process.exit(fails ? 1 : 0);
})();
