// Ekran główny na telefonie: jedna karta stanu, wyższy schemat z większymi napisami, bez powtórek, przełącznik okresu zamiast tabeli.
// Na komputerze układ zostaje bez zmian.
const fs = require('fs');
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const SUMS = { day: { revenue: 0.42, cost: 0.27, net: 0.15 }, yesterday: { revenue: 1.86, cost: 0.9, net: 0.96 }, week: { revenue: 9.74, cost: 6.1, net: 3.64 },
  month: { revenue: 41.2, cost: 96.35, net: -55.15 }, prev_month: { revenue: 78.6, cost: 52.1, net: 26.5 }, year: { revenue: 1284.5, cost: 611.3, net: 673.2 } };
const EXTRAS = { day: { savings: { without_cost: 7.2, saving: 7.35 }, split: { load_kwh: 3.1, pv_pct: 60, battery_pct: 27, grid_pct: 13 } }, month: { savings: { without_cost: 80, saving: 24.85 }, tariff: { peak_kwh: 4, peak_pct: 53, offpeak_kwh: 3.5, offpeak_pct: 47 } } };
const WHY = { kind: 'pv', text: 'Ładuję baterię z własnej produkcji PV; nadwyżka trafi do sieci dopiero po naładowaniu.', details: [] };
const DEVS = [['hp', '🔥', 1412, true], ['ac', '❄️', 255, true], ['bo', '🚿', 0, false], ['ev', '🚗', 7400, true], ['pr', '🧺', 0, false]].map(([id, icon, power, running]) => ({ id, name: 'Urządzenie ' + id, icon, category: 'x', room: '', power, today_kwh: 1, today_cost: 1, running }));
const setup = (e, o = {}) => e.q(([o, SUMS, EXTRAS, WHY]) => {
  const S = (v, a) => ({ state: String(v), attributes: a || {}, last_updated: new Date().toISOString(), last_changed: new Date().toISOString() });
  const st = window.__states, day = __el._todayKey(), h = new Date().getHours();
  const P = Object.assign({ soc: 67, pv: 3200, load: 900, grid: -800, batt: -1500 }, o.p);
  st['sensor.bms_soc'] = S(P.soc); st['sensor.bms_pv_power'] = S(P.pv); st['sensor.bms_load_power'] = S(P.load); st['sensor.bms_grid_power'] = S(P.grid); st['sensor.bms_battery_power'] = S(P.batt);
  const E = o.day || [8.2, 3.1, 0.4, 2.1, 3.6, 0.2];
  ['pv', 'load', 'grid_import', 'grid_export', 'battery_charge', 'battery_discharge'].forEach((k, i) => { st[`sensor.bms_energy_${k}_today`] = S(E[i]); });
  const d1 = new Date(Date.now() + 864e5), pd = [{ kwh: 13.3, lo: 11.7, hi: 14.9 }, { kwh: 12, lo: 9.8, hi: 14.2 }];
  st['sensor.bms_reserve_soc'] = S(20, Object.assign({ price_buy: 0.68, price_sell: 0.2, inverter_floor: 20, pv_daily: pd, autonomy: { hours: 6.8, text: '6 h 50 min', usable_kwh: 4.7, load_w: 900, floor: 20 } }, o.cap === null ? {} : { capacity_kwh: 10 }));
  const table = []; for (let i = h; i < 24; i++) table.push({ day, h: i, pv: i < 16 ? 1 : 0, load: 0.4, soc: 52, import_kwh: o.big ? 3 : 0, export_kwh: o.big ? 3 : 0 });
  const pvEid = __el._eid('sensor', 'plan_view'); st[pvEid] = S('ok', { why: o.why === undefined ? WHY : o.why, table, today_text: 'Reszta dnia bez ładowania z sieci i sprzedaży — dom na PV i baterii.' });
  st[__el._eid('sensor', 'profit_today')] = S(0.15, o.sums === null ? {} : { sums: SUMS, extras: o.extras === null ? {} : EXTRAS });
  if (o.devs) st['sensor.bms_devices'] = S(o.devs.length, { devices: o.devs, power_total: 0 }); else delete st['sensor.bms_devices'];
  __el.hass = __mk(); __el._setTheme('dark'); if (o.skin) __el._setSkin(o.skin);
}, [o, SUMS, EXTRAS, WHY]);
// napisy schematu, które się stykają albo wychodzą poza rysunek
const crash = (e) => e.q(() => {
  const svg = __el.shadowRoot.querySelector('#nodesBox svg'); if (!svg) return ['brak schematu'];
  const sr = svg.getBoundingClientRect(), T = [...svg.querySelectorAll('text')].map((t) => ({ t: t.textContent, r: t.getBoundingClientRect() })).filter((x) => x.r.width > 0), out = [];
  T.forEach((a, i) => { if (a.r.left < sr.left - 1 || a.r.right > sr.right + 1 || a.r.bottom > sr.bottom + 1 || a.r.top < sr.top - 1) out.push('poza rysunkiem: ' + a.t);
    T.slice(i + 1).forEach((b) => { const w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left), h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top); if (w > 1.5 && h > 4) out.push(a.t + ' × ' + b.t); }); });
  return out;
});
const st = (e) => e.q(() => { const r = __el.shadowRoot, $ = (s) => r.querySelector(s), vis = (n) => !!n && n.getClientRects().length > 0;
  return { ph: $('.app').classList.contains('ph'), joined: !!$('[data-tile="main-active"] > #whyBox'), whyFirst: $('[data-tab-content="main"]').firstElementChild.id, whyVis: vis($('#whyBox')), rows: [...r.querySelectorAll('#planBox .pl-row')].length,
    table: vis($('[data-role=money-table]')), money: vis($('#moneyBox')), seg: r.querySelectorAll('.mny-seg button').length, chips: [...r.querySelectorAll('.nf-chip')].map((c) => c.textContent), leg: ($('.nf-leg') || {}).textContent || '', svg: ($('#nodesBox svg') || {}).textContent || '',
    top: Math.round($('.nodes-card').getBoundingClientRect().top), bottom: Math.round($('#nodesBox svg').getBoundingClientRect().bottom), over: $('.app').scrollWidth - $('.app').clientWidth }; });
const three = (e) => e.q(() => [...__el.shadowRoot.querySelectorAll('.mny-3 b')].map((b) => b.textContent.replace(/\s/g, ' ')).join('|'));

(async () => {
  const b = await chromium.launch();
  {
    const e = await openCard(b, { mobile: true }); await setup(e); await sleep(600);
    let s = await st(e);
    ok(s.ph && s.joined && s.whyVis, 'telefon: „co robi EMS” jest w jednej karcie z funkcjami');
    ok(/8,2 \/ 13,3 kWh/.test(s.svg) && await e.q(() => /8,2 \/ 13,3/.test(__el.shadowRoot.getElementById('planBox').textContent)), 'prognoza PV na dziś taka sama w schemacie i planie (13,3 kWh)');
    ok(/67%/.test(s.svg) && /6,7 kWh/.test(s.svg) && !s.chips.some((c) => /Zgromadzone|Zysk|Straty/.test(c)) && s.chips.length === 2, 'energia w pierścieniu, bez powtórzonych kafelków: ' + s.chips);
    ok(/rezerwa 20%/.test(s.leg) && /koniec dnia 52%/.test(s.leg) && /straty ok\. 0 W/.test(s.leg), 'legenda: rezerwa, plan, straty: ' + s.leg);
    ok(s.rows === 2 && !s.table && s.money && s.seg === 6, 'plan: 2 paski; zamiast tabeli przełącznik 6 okresów');
    ok(!(await crash(e)).length, 'schemat 390 px: napisy się nie stykają ' + JSON.stringify(await crash(e)));
    ok(await three(e) === '0,42 zł|0,27 zł|+0,15 zł', 'dziś: ' + await three(e));
    for (const [k, w] of [['yesterday', '1,86 zł|0,90 zł|+0,96 zł'], ['week', '9,74 zł|6,10 zł|+3,64 zł'], ['month', '41,20 zł|96,35 zł|−55,15 zł'], ['prev_month', '78,60 zł|52,10 zł|+26,50 zł'], ['year', '1 285 zł|611,30 zł|+673,20 zł']]) {
      await e.q((k) => __el.shadowRoot.querySelector(`[data-mny="${k}"]`).click(), k); ok(await three(e) === w, `okres ${k}: ` + await three(e)); }
    await setup(e, { p: { pv: 3300 } }); await sleep(200);
    ok(await e.q(() => __el.shadowRoot.querySelector('.mny-seg .on').dataset.mny === 'year'), 'wybrany okres zostaje po odświeżeniu danych');
    ok(await e.q(() => { const r = __el.shadowRoot; r.querySelector('[data-mny=month]').click(); return /drogie godziny/.test(r.getElementById('moneyBox').textContent) && !r.querySelector('#moneyBox [data-role=split]'); }), 'miesiąc: udział drogich godzin');
    ok(await e.q(() => { const r = __el.shadowRoot; r.querySelector('[data-mny=day]').click(); return !!r.querySelector('#moneyBox [data-role=split]') && /Oszczędzam.*7,35/.test(r.getElementById('moneyBox').textContent); }), 'dziś: skąd energia i oszczędność');
    ok(await e.q(() => { const x = [...__el.shadowRoot.querySelectorAll('#moneyBox *')]; const c = __el.shadowRoot.getElementById('moneyBox').getBoundingClientRect(); return x.every((n) => n.getBoundingClientRect().right <= c.right + 1); }), 'kwoty mieszczą się w karcie');
    // dotknięcie węzłów
    for (const k of ['pv', 'home', 'grid', 'batt']) { const p = await e.q((k) => { const n = __el.shadowRoot.querySelectorAll(`.nf-hit[data-k="${k}"]`); const r = n[0].getBoundingClientRect(); return { n: n.length, x: r.x + r.width / 4, y: r.y + r.height / 3 }; }, k);
      await e.q(() => scrollTo(0, 0)); await e.q((k) => __el.shadowRoot.querySelector(`.nf-hit[data-k="${k}"]`).dispatchEvent(new MouseEvent('click', { bubbles: true, composed: true })), k); await sleep(120);
      ok(p.n === 1 && await e.q(() => !__el.shadowRoot.getElementById('nodePop').hidden), `węzeł ${k}: okienko po dotknięciu`); await e.q(() => __el._hidePop()); }
    // układ kafelków: ukrycie, kolejność, edycja
    await e.q(() => __el._layoutToggle('main-active')); await sleep(150); s = await st(e);
    ok(!s.joined && s.whyFirst === 'whyBox' && s.whyVis, 'ukryte funkcje: „co robi EMS” zostaje widoczne');
    await e.q(() => __el._layoutToggle('main-active')); await e.q(() => __el._layoutToggle('main-flow')); await sleep(150); await setup(e); await sleep(150); s = await st(e);
    ok(s.joined && s.rows === 5, 'ukryty schemat: paski mocy, baterii i sieci wracają do planu');
    await e.q(() => __el._layoutToggle('main-flow')); await e.q(() => __el._layoutToggle('main-plan')); await setup(e, { p: { load: 700 } }); await sleep(700); s = await st(e);
    ok(s.chips.some((c) => /Zysk dziś/.test(c)), 'ukryty plan: „Zysk dziś” wraca pod schemat');
    await e.q(() => __el._layoutToggle('main-plan')); await e.q(() => __el._layEditOn()); await sleep(200); s = await st(e);
    ok(!s.joined && s.whyFirst === 'whyBox', 'edycja układu: karty rozdzielone'); await e.q(() => __el._layEditOff()); await sleep(200); s = await st(e); ok(s.joined, 'po edycji znów jedna karta');
    await e.q(() => __el._layoutMoveTo('main-active', 'charts')); await sleep(200); s = await st(e); ok(!s.joined && s.whyFirst === 'whyBox' && s.whyVis, 'funkcje przeniesione na inną zakładkę: „co robi EMS” zostaje na głównym');
    await e.q(() => __el._layoutMoveTo('main-active', 'main')); await sleep(100);
    ok(!e.errs.length, 'bez błędów JS ' + JSON.stringify(e.errs)); await e.page.context().close();
  }
  // brak danych i złe dane
  for (const [n, o, chk] of [['bez pojemności', { cap: null }, (s) => !/NaN|undefined/.test(s.svg) && /67%/.test(s.svg)], ['bez „co robi EMS”', { why: null }, (s) => !s.whyVis], ['bez kwot', { sums: null }, (s) => !s.money && s.chips.some((c) => /Zysk/.test(c))], ['bez oszczędności', { extras: null }, (s) => s.money], ['wstrzyknięcie', { why: { kind: 'x', text: '<img src=x onerror=window.__pwn=1>; <b>x</b>', details: ['<img src=x>'] } }, (s) => s.joined]]) {
    const e = await openCard(b, { mobile: true }); await setup(e, o); await sleep(500); const s = await st(e);
    ok(chk(s) && !e.errs.length && await e.q(() => !window.__pwn && !__el.shadowRoot.querySelector('#whyBox img')), n + ' ' + JSON.stringify(e.errs)); await e.page.context().close(); }
  // szerokości, kierunki przepływu, długie liczby, urządzenia
  const P = [{ pv: 0, load: 2450, grid: 1200, batt: 1250, soc: 9 }, { pv: 12800, load: 11100, grid: -10950, batt: -10400, soc: 100 }, { pv: 0, load: 0, grid: 0, batt: 0, soc: 0 }];
  for (const w of [320, 360, 430, 540]) {
    const e = await openCard(b, { mobile: true }); await e.page.setViewportSize({ width: w, height: 844 }); await e.q((w) => { document.getElementById('h').style.width = w + 'px'; }, w);
    for (const p of P) for (const devs of [null, DEVS.slice(0, 1), DEVS]) { await setup(e, { p, devs, big: true, day: [88.8, 77.7, 66.6, 55.5, 44.4, 33.3] }); await sleep(450); const s = await st(e), c = await crash(e);
      ok(s.ph && !c.length && s.over <= 0, `${w} px, SOC ${p.soc}, urządzeń ${devs ? devs.length : 0}: ${JSON.stringify(c)}`); }
    if (w !== 540) await e.q(() => scrollTo(0, 0)); ok(!e.errs.length, w + ' px: bez błędów JS'); await e.page.context().close(); }
  // style
  for (const skin of ['m3', 'glass', 'matrix', 'space', 'comfort', 'hero']) { const e = await openCard(b, { mobile: true }); await setup(e, { skin }); await sleep(700); const s = await e.q(() => { const r = __el.shadowRoot; return { j: !!r.querySelector('.st-card > #whyBox'), m: r.querySelectorAll('.mny-seg button').length, o: r.querySelector('.app').scrollWidth - r.querySelector('.app').clientWidth }; });
    for (const [n, o] of [['zwykłe', {}], ['duże', { p: P[1], day: [88.8, 77.7, 66.6, 55.5, 44.4, 33.3], big: true }], ['z urządzeniami', { p: P[0], devs: DEVS, big: true }]]) { await setup(e, Object.assign({ skin }, o)); await sleep(500); const c = await e.q(() => {
      const g = [...__el.shadowRoot.querySelectorAll('#nodesBox svg')].find((x) => /Przepływ mocy/.test(x.getAttribute('aria-label') || '')), sr = g.getBoundingClientRect(), T = [...g.querySelectorAll('text')].map((t) => ({ t: t.textContent, r: t.getBoundingClientRect() })), out = [];
      T.forEach((a, i) => { if (a.r.left < sr.left - 1 || a.r.right > sr.right + 1 || a.r.bottom > sr.bottom + 1) out.push('ucięte: ' + a.t); T.slice(i + 1).forEach((b) => { if (Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left) > 1.5 && Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top) > 4) out.push(a.t + ' × ' + b.t); }); }); return out; });
      ok(!c.length, `styl ${skin}, ${n} liczby: napisy schematu całe i osobno ${JSON.stringify(c)}`); }
    await setup(e, { skin }); await sleep(400);
    ok(s.j && s.m === 6 && s.o <= 0 && !e.errs.length, `styl ${skin}: karta stanu i przełącznik ` + JSON.stringify([s, e.errs])); fs.mkdirSync('shots', { recursive: true }); await e.page.screenshot({ path: `shots/phone_home_${skin}.png`, fullPage: true }); await e.page.context().close(); }
  // komputer bez zmian, przejście szerokości w obie strony
  {
    const e = await openCard(b, {}); await setup(e); await sleep(600); let s = await st(e);
    ok(!s.ph && !s.joined && s.whyFirst === 'whyBox' && s.table && !s.money && s.rows === 6 && s.chips.length === 5, 'komputer: dotychczasowy układ (tabela, 5 kafelków, paski)');
    ok(await e.q((t) => __el.shadowRoot.querySelector('#whyBox .why-t').textContent === t, WHY.text), 'komputer: pełne zdanie bez zmian');
    await e.q(() => { document.getElementById('h').style.width = '390px'; }); await sleep(700); s = await st(e); ok(s.ph && s.joined && s.money && !s.table && s.rows === 2, 'zwężenie karty: układ telefonu bez przeładowania');
    await e.q(() => { document.getElementById('h').style.width = '1060px'; }); await sleep(700); s = await st(e); ok(!s.ph && !s.joined && !s.money && s.table && s.rows === 6, 'rozszerzenie karty: układ komputera');
    ok(!e.errs.length, 'komputer: bez błędów JS ' + JSON.stringify(e.errs)); await e.page.context().close();
  }
  await b.close();
  console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
