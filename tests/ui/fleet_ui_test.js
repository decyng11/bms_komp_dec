// Flota (etap 1): sekcja z sumami, zwijane klastry, edytor (dodawanie/usuwanie/limity), zapis do fleet_set, XSS
const { openCard, chromium } = require('./ui_env');
const { tab } = require('./extras_helpers');
const fs = require('fs');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const PAY = JSON.parse(fs.readFileSync('devices_payload.json', 'utf8'));
const CFG = { clusters: [{ id: 'k1', name: 'Dom <img src=x onerror=window.__pwn=1>' }], inverters: [{ id: 'f1', name: 'F1', cluster: 'k1', role: 'master', pv_eid: 'sensor.pv1', power_eid: '', temp_eid: '', mode_eid: '' }],
  batteries: [{ id: 'b1', name: 'B1', cluster: 'k1', capacity_kwh: 10, type: 'LV', soc_eid: 'sensor.s1', power_eid: '', temp_eid: '' }] };
const FLEET = { config: CFG, limits: { inverters: 10, batteries: 30, clusters: 10 }, issues: [{ level: 'warn', cluster: 'k1', id: 'k1:x', text: 'Uwaga <b>x</b>' }],
  totals: { clusters: 1, inverters: 1, batteries: 1, pv_kw: 3.2, capacity_kwh: 10, soc: 55, soc_spread: null },
  clusters: [{ id: 'k1', name: CFG.clusters[0].name, pv_kw: 3.2, capacity_kwh: 10, soc: 55, status: 'warn',
    inverters: [{ id: 'f1', name: 'F1', role: 'master', power_kw: 3.2, temp_c: 40, mode: 'Zero export', online: true }],
    batteries: [{ id: 'b1', name: 'B1', type: 'LV', capacity_kwh: 10, soc: 55, power_kw: -1, temp_c: 25 }] }] };
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, {});
  await e.q(({ pay, fleet }) => {
    window.__svc = window.__svc || {}; window.__fl = [];
    window.__svc['bms_komp_dec.devices_get'] = () => ({ response: JSON.parse(JSON.stringify(pay)) });
    window.__svc['bms_komp_dec.fleet_get'] = () => ({ response: JSON.parse(JSON.stringify(fleet)) });
    window.__svc['bms_komp_dec.fleet_set'] = (m) => { window.__fl.push((m.service_data || m).fleet); return { response: JSON.parse(JSON.stringify(fleet)) }; };
    window.__el.hass = window.__mk();
  }, { pay: PAY, fleet: FLEET });
  const R = (f, a) => e.q(f, a);
  ok(await R(() => !!__el.shadowRoot.querySelector('[data-hub="fleet"]')), 'Ustawienia mają osobną pozycję „Flota falowników”');
  await tab(e, 'dev'); await sleep(1200);
  ok(await R(() => !__el.shadowRoot.getElementById('devRoot').textContent.includes('🏭 Flota')), 'w „Urządzeniach” floty już nie ma');
  await R(() => __el.shadowRoot.querySelector('[data-hub="fleet"]').click()); await sleep(1200);
  ok(await R(() => __el._activeTab === 'fleet' && __el.shadowRoot.querySelector('.tab[data-tab="settings"]').classList.contains('active')), 'otwiera się jako podstrona Ustawień');
  ok(await R(() => __el.shadowRoot.getElementById('fleetRoot').textContent.includes('🏭 Flota')), 'flota na własnej zakładce');
  ok(await R(() => __el.shadowRoot.textContent.includes('🏭 Flota')), 'sekcja Flota widoczna');
  ok(await R(() => __el.shadowRoot.textContent.includes('55 %') || __el.shadowRoot.textContent.includes('55%')), 'sumy: SOC floty');
  ok(await R(() => !window.__pwn && !__el.shadowRoot.querySelector('img[src="x"]')), 'XSS: nazwa klastra jest zakodowana');
  ok(await R(() => !__el.shadowRoot.textContent.includes('F1: ')), 'klaster zwinięty — falowniki ukryte');
  await R(() => __el.shadowRoot.querySelector('[data-dv="fl-toggle"]').click()); await sleep(150);
  ok(await R(() => __el.shadowRoot.textContent.includes('F1') && __el.shadowRoot.textContent.includes('B1')), 'rozwinięcie klastra pokazuje falownik i baterię');
  await R(() => __el.shadowRoot.querySelector('[data-dv="fl-edit"]').click()); await sleep(200);
  ok(await R(() => !!__el.shadowRoot.querySelector('[data-flf="inverters.0.pv_eid"]')), 'edytor otwarty');
  await R(() => __el.shadowRoot.querySelector('[data-dv="fl-add-bat"]').click()); await sleep(150);
  await R(() => { const n = __el.shadowRoot.querySelector('[data-flf="batteries.1.capacity_kwh"]'); n.value = '7,5'; });
  await R(() => __el.shadowRoot.querySelector('[data-dv="fl-add-inv"]').click()); await sleep(150);
  ok(await R(() => __el.shadowRoot.querySelectorAll('[data-flf$=".capacity_kwh"]').length === 2 && __el.shadowRoot.querySelector('[data-flf="batteries.1.capacity_kwh"]').value === '7.5'), 'dodanie baterii/falownika zachowuje wpisane wartości');
  await R(() => __el.shadowRoot.querySelector('[data-dv="fl-add-cl"]').click()); await sleep(150);
  await R(() => __el.shadowRoot.querySelector('[data-dv="fl-save"]').click()); await sleep(500);
  const sent = await R(() => window.__fl[window.__fl.length - 1]);
  ok(sent && sent.clusters.length === 2 && sent.inverters.length === 2 && sent.batteries.length === 2 && sent.batteries[1].capacity_kwh === 7.5, 'fleet_set dostaje pełną konfigurację: ' + JSON.stringify(sent && [sent.clusters.length, sent.inverters.length, sent.batteries.length]));
  ok(await R(() => !__el.shadowRoot.querySelector('[data-dv="fl-save"]')), 'po zapisie wraca widok floty');
  // limity
  await R(() => __el.shadowRoot.querySelector('[data-dv="fl-edit"]').click()); await sleep(150);
  for (let i = 0; i < 12; i++) await R(() => { const x = __el.shadowRoot.querySelector('[data-dv="fl-add-inv"]'); if (x && !x.disabled) x.click(); });
  ok(await R(() => __el.shadowRoot.querySelectorAll('[data-flf$=".role"]').length === 10 && __el.shadowRoot.querySelector('[data-dv="fl-add-inv"]').disabled), 'limit 10 falowników');
  await R(() => __el.shadowRoot.querySelector('[data-dv="fl-del"][data-k="inverters"]').click()); await sleep(100);
  ok(await R(() => __el.shadowRoot.querySelectorAll('[data-flf$=".role"]').length === 9), 'usuwanie falownika');
  await R(() => __el.shadowRoot.querySelector('[data-dv="fl-cancel"]').click()); await sleep(100);
  ok(await R(() => !!__el.shadowRoot.querySelector('[data-dv="fl-edit"]')), 'anuluj wraca do widoku');
  // ---- rozbudowa: sumy, błędy, porównanie, historia, wyszukiwanie
  const e3 = await openCard(b, { mobile: true });
  const F3 = JSON.parse(JSON.stringify(FLEET));
  Object.assign(F3.totals, { grid_kw: -1.25, load_kw: 2.5, battery_kw: -1, today_kwh: 18.4 });
  Object.assign(F3.clusters[0], { grid_kw: -1.25, load_kw: 2.5, battery_kw: -1, today_kwh: 18.4, meter: 'sum' });
  Object.assign(F3.clusters[0].inverters[0], { grid_kw: -1.25, load_kw: 2.5, today_kwh: 18.4, kwp: 6, fault: 'F64: <i>radiator</i>' });
  F3.compare = { per_kwp: false, common_days: 30, rows: [{ id: 'f1', name: 'F1', cluster: 'k1', kwp: 6, d7: 70.5, d30: 300, days30: 30, weak: false, gap_pct: null },
    { id: 'f2', name: 'F2<img src=x onerror=window.__pwn=1>', cluster: 'k1', kwp: 0, d7: 30, d30: 150, days30: 30, weak: true, gap_pct: 49 }] };
  const T = Math.floor(Date.now() / 1000);
  F3.log = [{ key: 'k1:fault_f1:F64', text: 'Dom: błąd F64 <b>x</b>', level: 'warn', start: T - 600, end: null }]
    .concat(Array.from({ length: 14 }, (_, i) => ({ key: 'k' + i, text: 'alarm nr ' + i, level: 'warn', start: T - 90000 - i * 100, end: T - 86000 - i * 100 })));
  const DISC = { inverters: [{ name: 'Deye <img src=x onerror=window.__pwn=1>', pv_eid: 'sensor.inverter_pv_power', grid_eid: 'sensor.inverter_grid_power', load_eid: '', temp_eid: '', mode_eid: '', day_eid: 'sensor.inverter_today_production', fault_eid: 'sensor.inverter_device_fault' }],
    batteries: [{ name: 'Bateria — Deye', soc_eid: 'sensor.inverter_battery', power_eid: 'sensor.inverter_battery_power', temp_eid: '' }] };
  await e3.q(({ fleet, disc }) => {
    window.__svc = window.__svc || {}; window.__fl = []; window.__disc = 0;
    window.__svc['bms_komp_dec.fleet_get'] = () => ({ response: JSON.parse(JSON.stringify(fleet)) });
    window.__svc['bms_komp_dec.fleet_set'] = (m) => { window.__fl.push((m.service_data || m).fleet); return { response: JSON.parse(JSON.stringify(fleet)) }; };
    window.__svc['bms_komp_dec.fleet_discover'] = () => { window.__disc++; return { response: JSON.parse(JSON.stringify(disc)) }; };
    window.__el.hass = window.__mk();
  }, { fleet: F3, disc: DISC });
  await e3.q(() => __el.shadowRoot.querySelector('[data-hub="fleet"]').click()); await sleep(1500);
  const txt = () => e3.q(() => __el.shadowRoot.getElementById('fleetRoot').textContent.replace(/\s+/g, ' '));
  let t = await txt();
  ok(['Sieć', 'Dom', 'Baterie — moc', 'Produkcja dziś', '18,4 kWh', '2,50 kW', '-1,25 kW'].every((x) => t.includes(x) || t.includes(x.replace(',', '.'))), 'kafle: sieć, dom, moc baterii, produkcja dziś');
  ok(t.includes('Porównanie falowników') && t.includes('słabszy o 49') && /70[,.]5/.test(t), 'porównanie 7/30 dni ze wskazaniem słabszego');
  ok(t.includes('Historia alarmów') && t.includes('trwa') && t.includes('błąd F64') && !t.includes('alarm nr 12'), 'historia: trwający alarm, lista skrócona');
  await e3.q(() => __el.shadowRoot.querySelector('[data-dv="fl-allog"]').click()); await sleep(200);
  ok((await txt()).includes('alarm nr 12'), 'historia: pokaż wszystkie');
  await e3.q(() => __el.shadowRoot.querySelector('[data-dv="fl-toggle"]').click()); await sleep(150);
  t = await txt();
  ok(t.includes('F64: <i>radiator</i>') && t.includes('dziś'), 'wiersz falownika: błąd jako tekst i produkcja dziś');
  ok(await e3.q(() => !window.__pwn && !__el.shadowRoot.querySelector('#fleetRoot img, #fleetRoot i, #fleetRoot b b')), 'XSS: porównanie, historia i błędy zakodowane');
  const over = await e3.q(() => { const r = __el.shadowRoot.getElementById('fleetRoot'); return [r.scrollWidth, r.clientWidth]; });
  ok(over[0] <= over[1] + 1, 'telefon: brak poziomego przewijania ' + over);
  const fit = await e3.q(() => { const r = __el.shadowRoot.getElementById('fleetRoot'); const tb = r.querySelector('.dv-tbl'); const card = tb.closest('.chart-card');
    const tiles = r.querySelectorAll('.dv-grid .dv-tile'); return { tb: tb.getBoundingClientRect().right, card: card.getBoundingClientRect().right, two: tiles[0].offsetTop === tiles[1].offsetTop }; });
  ok(fit.tb <= fit.card - 4 && fit.two, 'telefon: tabela porównania mieści się w karcie, kafle po dwa w rzędzie ' + JSON.stringify(fit));
  await e3.page.screenshot({ path: 'fleet_telefon.png', fullPage: true });
  await e3.q(() => __el.shadowRoot.querySelector('[data-dv="fl-disc"]').click()); await sleep(500);
  t = await txt();
  ok(await e3.q(() => window.__disc === 1) && t.includes('sensor.inverter_pv_power') && t.includes('sensor.inverter_battery'), 'wyszukiwanie pokazuje znalezione falowniki i baterie');
  ok(await e3.q(() => !window.__pwn && window.__fl.length === 0), 'nazwa urządzenia zakodowana, nic nie zapisane samo');
  await e3.q(() => __el.shadowRoot.querySelector('[data-dv="fl-disc-add"]').click()); await sleep(300);
  ok(await e3.q(() => __el.shadowRoot.querySelectorAll('[data-flf$=".role"]').length === 2 && __el.shadowRoot.querySelector('[data-flf="inverters.1.day_eid"]').value === 'sensor.inverter_today_production'
    && __el.shadowRoot.querySelectorAll('[data-flf$=".capacity_kwh"]').length === 2), 'zaznaczone trafiają do formularza, z encjami');
  ok(await e3.q(() => ['grid_eid', 'load_eid', 'day_eid', 'fault_eid', 'kwp'].every((f) => !!__el.shadowRoot.querySelector(`[data-flf="inverters.0.${f}"]`)) && !!__el.shadowRoot.querySelector('[data-flf="clusters.0.meter"]')), 'edytor: nowe pola i wybór „sieć i dom”');
  const over2 = await e3.q(() => { const r = __el.shadowRoot.getElementById('fleetRoot'); return [r.scrollWidth, r.clientWidth]; });
  ok(over2[0] <= over2[1] + 1, 'telefon: edytor mieści się na ekranie ' + over2);
  await e3.page.screenshot({ path: 'fleet_edytor.png', fullPage: true });
  await e3.q(() => { __el.shadowRoot.querySelector('[data-flf="inverters.1.kwp"]').value = '8,2'; __el.shadowRoot.querySelector('[data-flf="clusters.0.meter"]').value = 'master'; });
  await e3.q(() => __el.shadowRoot.querySelector('[data-dv="fl-save"]').click()); await sleep(500);
  const s3 = await e3.q(() => window.__fl[window.__fl.length - 1]);
  ok(s3 && s3.inverters[1].kwp === 8.2 && s3.clusters[0].meter === 'master' && s3.inverters[1].fault_eid === 'sensor.inverter_device_fault', 'zapis: moc paneli, sieć z mastera, encja błędu');
  ok(e3.errs.length === 0, 'brak błędów JS (rozbudowa) ' + JSON.stringify(e3.errs));

  // bez modułu Urządzeń wczytanego wcześniej: wejście prosto na flotę też działa
  const e2 = await openCard(b, {});
  await e2.q(({ fleet }) => { window.__svc = window.__svc || {}; window.__svc['bms_komp_dec.fleet_get'] = () => ({ response: JSON.parse(JSON.stringify(fleet)) }); window.__el.hass = window.__mk(); }, { fleet: FLEET });
  await e2.q(() => __el.shadowRoot.querySelector('[data-hub="fleet"]').click()); await sleep(1500);
  ok(await e2.q(() => __el.shadowRoot.getElementById('fleetRoot').textContent.includes('Falowniki')), 'prosto z Ustawień: flota się wczytuje');
  await e2.q(() => __el.shadowRoot.querySelector('#fleetRoot [data-dv="fl-edit"]').click()); await sleep(300);
  ok(await e2.q(() => !!__el.shadowRoot.querySelector('#fleetRoot [data-flf]')), 'i da się ją skonfigurować');
  ok(e.errs.length === 0 && e2.errs.length === 0, 'brak błędów JS ' + JSON.stringify(e.errs.concat(e2.errs)));
  await b.close();
  console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
