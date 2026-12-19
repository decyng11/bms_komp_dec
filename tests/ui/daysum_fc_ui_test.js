// Sumy dnia na schemacie przepływu karty głównej: „dotąd / prognoza na cały dzień” (prognoza = dotychczasowe + reszta dnia z planu)
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch();
  for (const skin of ['classic', 'm3', 'glass']) {
    const e = await openCard(b, { mobile: true, admin: false });
    await e.q((skin) => {
      const t0 = new Date().toISOString(), d0 = new Date(); d0.setMinutes(0, 0, 0);
      const dk = (d) => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
      const rows = [];
      for (let i = 0; i < 30; i++) { const d = new Date(d0.getTime() + i * 3600e3); rows.push({ t: d.toISOString(), h: d.getHours(), day: dk(d), action: 'idle', label: 'Bez zmian', peak: false, buy: 0.7, sell: 0.5, pv: 1, load: 0.5, soc: 50, floor: 20, import_kwh: 0.2, export_kwh: 0, cost: 0 }); }
      const S = (v) => ({ state: String(v), attributes: {}, last_updated: t0, last_changed: t0 });
      __states['sensor.bms_plan_view'] = { state: 'pv', attributes: { table: rows, generated_at: t0 }, last_updated: t0, last_changed: t0 };
      __states['sensor.bms_energy_pv_today'] = S(3.2); __states['sensor.bms_energy_load_today'] = S(4.1); __states['sensor.bms_energy_grid_import_today'] = S(1.1); __states['sensor.bms_energy_grid_export_today'] = S(0);
      window.__rest = rows.filter(r => r.day === dk(new Date())).length;
      __el._setSkin(skin); __el.hass = __mk();
    }, skin);
    await sleep(1200);
    const txt = await e.q(() => __el.shadowRoot.querySelector('[data-tile="main-flow"]').innerText.replace(/\s+/g, ' '));
    ok(/dziś 3,2 \/ \d+,\d kWh/.test(txt) && /dziś 4,1 \/ \d+,\d kWh/.test(txt), `${skin}: PV i dom „dziś dotąd / prognoza”: ` + (txt.match(/dziś[^d]{0,40}kWh/g) || []).join(' | '));
    ok(/pobór 1,1 · oddane 0,0 kWh/.test(txt), `${skin}: sieć czytelnie „pobór 1,1 · oddane 0,0 kWh” (bez strzałek)`);
    await e.page.context().close();
  }
  await b.close();
  console.log(fails ? `\n${fails} niepowodzeń` : '\nOK'); process.exit(fails ? 1 : 0);
})();
