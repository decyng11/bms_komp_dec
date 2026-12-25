// Widok „Energia”: zmiana okresu w trakcie pobierania nie może zostawić na ekranie danych poprzedniego okresu.
const { openCard, chromium } = require('./ui_env');
const { seed, curve, REPORT, HEALTH } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch();
  for (const mobile of [false, true]) {
    const e = await openCard(b, { mobile });
    await seed(e, { curve: curve(), report: REPORT(), health: HEALTH });
    await e.q(() => {
      window.__delay = 0;
      const h = __el._hass, orig = h.callWS;
      h.callWS = async (m) => {
        if (m.type === 'recorder/statistics_during_period') { const d = window.__delay; if (d) await new Promise((r) => setTimeout(r, d)); }
        return orig(m);
      };
      __el._statsGo('energy');
    });
    await sleep(900);
    const state = () => e.q(() => { const s = __el._en, x = s.data; return { preset: s.preset, loading: s.loading, same: !!x && +x.r.start === +s.range.start && +x.r.end === +s.range.end, label: __el.shadowRoot.querySelector('[data-en="menu"]').textContent }; });
    const press = (act, v) => e.q(([act, v]) => __el.shadowRoot.querySelector(`#energyRoot [data-en="${act}"]${v ? `[data-v="${v}"]` : ''}`).click(), [act, v]);
    let st = await state();
    ok(st.same && !st.loading, `${mobile ? 'telefon' : 'komputer'}: dzisiaj wczytane ` + JSON.stringify(st));
    await e.q(() => { window.__delay = 900; });
    await press('menu'); await press('preset', 'yesterday');
    await sleep(150);
    await e.q(() => { window.__delay = 0; });
    await press('menu'); await press('preset', 'week');
    await sleep(1600);
    st = await state();
    ok(st.preset === 'week' && st.same && !st.loading, 'wolne „wczoraj” nie nadpisuje nowszego „tygodnia” ' + JSON.stringify(st));
    await e.q(() => { window.__delay = 700; });
    await press('cmp'); await sleep(100); await press('prev');
    await sleep(1800);
    st = await state();
    const cmp = await e.q(() => !!(__el._en.data && __el._en.data.prev));
    ok(st.same && !st.loading && cmp, 'porównanie + poprzedni okres w trakcie pobierania: dane zgodne z wyborem ' + JSON.stringify(st));
    ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
    await e.page.context().close();
  }
  await b.close();
  console.log(fails ? `FAILS ${fails}` : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
