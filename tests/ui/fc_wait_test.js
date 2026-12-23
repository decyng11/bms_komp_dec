// Pod wykresem zużycia: informacja, po ilu pełnych dniach pojawi się prognoza
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, { mobile: true });
  const days = [{ date: '2026-12-22', label: 'Wczoraj', actual: 34, forecast: null }, { date: '2026-12-23', label: 'Dziś', actual: 4, forecast: null }, { date: '2026-12-24', label: 'Jutro', actual: null, forecast: null }];
  const show = async (extra) => {
    await e.q(({ days, extra }) => {
      window.__el.shadowRoot.querySelector('[data-tab=charts]').click();
      const h = window.__mk(); h.states['sensor.bms_load_forecast'] = { state: '0', attributes: Object.assign({ days, profile_days: 4, history_14d: [] }, extra) };
      window.__el._lastLoadConsKey = null; window.__el.hass = h;
    }, { days, extra });
    await sleep(700);
    return e.q(() => __el.shadowRoot.getElementById('loadConsFooter').textContent.replace(/\s+/g, ' '));
  };
  let t = await show({ history_days: 4, history_needed: 5 });
  ok(t.includes('Prognoza po 5 pełnych dniach (masz 4)'), '4 dni: wiadomo, czemu nie ma prognozy — ' + t);
  t = await show({ history_days: 0 });
  ok(t.includes('Prognoza po 5 pełnych dniach (masz 0)'), 'pierwszy dzień też to mówi — ' + t);
  t = await show({ history_days: 5, history_needed: 5 });
  ok(!t.includes('Prognoza po') && t.includes('Historia: 5 dni'), '5 dni: bez dopisku — ' + t);
  t = await show({ history_days: 6, history_needed: 7 });
  ok(t.includes('Prognoza po 7 pełnych dniach (masz 6)'), 'próg bierze się z integracji — ' + t);
  ok(e.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs));
  await b.close();
  console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
