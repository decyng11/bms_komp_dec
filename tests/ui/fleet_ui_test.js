// Falowniki: lista, dodawanie w 4 krokach, szczegóły, adres, bateria, usuwanie, porównanie w Wykresach, schemat przepływu; XSS i zwykły użytkownik
const { openCard, chromium } = require('./ui_env');
const fs = require('fs');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const P = JSON.parse(fs.readFileSync('inverters_payload.json', 'utf8'));                       // prawdziwe odpowiedzi EMS z 4 udawanymi falownikami
const BAD = '<img src=x onerror=window.__pwn=1>'; const copy = (x) => JSON.parse(JSON.stringify(x));
const one = () => { const f = copy(P.fleet); f.trial = null; f.clusters = [f.clusters[0]]; f.clusters[0].inverters = [f.clusters[0].inverters[0]]; f.config.inverters = [f.config.inverters[0]]; f.clusters[0].inverters[0].role = f.config.inverters[0].role = 'single'; f.issues = []; f.log = []; f.totals.inverters = 1; return f; };
const rich = () => { const f = copy(P.fleet); const set = (id, k, v) => { f.clusters.forEach((c) => c.inverters.forEach((i) => { if (i.id === id) i[k] = v; })); f.config.inverters.forEach((i) => { if (i.id === id && k in i) i[k] = v; }); };
  set('f2', 'name', 'Dach ' + BAD); set('f3', 'fault', 'F64: ' + BAD); set('f4', 'online', false);
  f.issues = [{ level: 'warn', cluster: 'k2', id: 'x', text: 'Zestaw B: ' + BAD }]; const t = Math.floor(Date.now() / 1000);
  f.trial.sets[1].name = 'B ' + BAD; f.trial.sets[1].why = BAD; f.trial.log[0].text = BAD; f.trial.sets[1].inverters[0].steps[0].name = BAD;
  f.log = Array.from({ length: 12 }, (_, i) => ({ start: t - 90000 * (i + 1), end: i ? t - 90000 * (i + 1) + 600 : null, text: `alarm nr ${i + 1} ${BAD}` }));
  f.compare = { per_kwp: true, common_days: 20, rows: [['f1', 'Falownik', 8, 60, 200, 0], ['f2', 'Dach ' + BAD, 8, 33, 102, 49], ['f3', 'Garaż', 8, 61, 205, 0], ['f4', 'Stodoła', 8, null, 12, 0]].map(([id, name, kwp, d7, d30, gap]) => ({ id, name, kwp, d7, d30, days30: id === 'f4' ? 2 : 30, weak: gap > 0, gap_pct: gap || null })) };
  return f; };
const PROBE = { token: 'tok1', label: 'Deye ' + BAD, values: { pv: 5.8, grid: -5.9, load: 0.1, batt: -1.2, charge: 1.2, soc: 80, today: 19.1, temp: 41 }, same_meter: 'f1', has_battery: true };
const start = async (b, fleet, o = {}) => {
  const e = await openCard(b, o);
  await e.q(({ fleet, scan, probe, live }) => {
    window.__svc = window.__svc || {}; window.__c = []; window.__fleet = fleet; const S = (n, f) => { window.__svc['bms_komp_dec.' + n] = (m) => { const d = m.service_data || m; window.__c.push([n, JSON.parse(JSON.stringify(d))]); const r = f(d); if (r instanceof Error) throw r; return { response: JSON.parse(JSON.stringify(r)) }; }; };
    S('fleet_get', () => window.__fleet); S('inverters_scan', () => scan); S('inverters_edit', () => ({ ok: true })); S('inverters_remove', () => ({ ok: true })); S('inverters_trial', (d) => { if (d.export_kw === 'abc') return new Error('Limit wpisz <i>jako</i> liczbę'); if ('on' in d) window.__fleet.trial.on = d.on; if ('export_kw' in d) window.__fleet.trial.export_kw = +String(d.export_kw).replace(',', '.') || 0; return { ok: true }; }); S('inverters_add', (d) => ({ id: 'f9', name: d.name }));
    S('inverters_probe', () => window.__probeErr ? new Error(window.__probeErr) : probe);
    if (live) window.__states['sensor.bms_inverters'] = { state: String(live.inverters.length), attributes: live, last_updated: new Date().toISOString() };
    window.__el.hass = window.__mk();
  }, { fleet, scan: o.scan || P.scan, probe: PROBE, live: o.live });
  e.root = () => e.q(() => __el.shadowRoot.getElementById('fleetRoot').textContent.replace(/\s+/g, ' '));
  e.act = async (a, v) => { await e.q(([a, v]) => { const l = [...__el.shadowRoot.querySelectorAll(`#fleetRoot [data-dv="${a}"]`)]; (v === undefined ? l[0] : typeof v === 'number' ? l[v] : l.find((x) => x.dataset.v === v || x.dataset.id === v)).click(); }, [a, v]); await sleep(250); };
  e.type = (k, v) => e.q(([k, v]) => { const i = __el.shadowRoot.querySelector(`#fleetRoot [data-iv="${k}"]`); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); i.dispatchEvent(new Event('change', { bubbles: true })); }, [k, v]);
  e.calls = (n) => e.q((n) => window.__c.filter((x) => x[0] === n).map((x) => x[1]), n);
  e.wide = () => e.q(() => { const r = __el.shadowRoot.getElementById('fleetRoot'); return r.scrollWidth <= r.clientWidth + 1; });
  e.nextOff = () => e.q(() => __el.shadowRoot.querySelector('#fleetRoot [data-dv="iv-next"]').disabled);
  return e;
};
(async () => {
  const b = await chromium.launch();
  // ---- jeden falownik, dodawanie
  const e = await start(b, one(), { mobile: true });
  ok(await e.q(() => __el.shadowRoot.getElementById('hubFleet').textContent.includes('Falowniki') && !__el.shadowRoot.getElementById('hubFleet').textContent.includes('Flota')), 'Ustawienia mają pozycję „Falowniki”');
  await e.q(() => __el.shadowRoot.querySelector('[data-hub="fleet"]').click()); await sleep(1500);
  let t = await e.root();
  ok(await e.q(() => __el._activeTab === 'fleet' && __el.shadowRoot.querySelector('.tab[data-tab="settings"]').classList.contains('active')), 'otwiera się jako podstrona Ustawień');
  ok(t.includes('steruje nim EMS') && t.includes('Dodaj falownik') && !t.includes('Zestaw A') && !/flot|klaster/i.test(t), 'jeden falownik: bez zestawów i starych nazw');
  await e.act('iv-add'); await sleep(300); t = await e.root();
  ok(t.includes('Krok 1 z 4') && await e.nextOff(), 'krok 1: bez adresu „Dalej” jest wyłączone');
  await e.type('brand', 'deye'); await sleep(200); ok((await e.root()).includes('Jak przygotować: Deye'), 'wybór marki pokazuje instrukcję');
  await e.type('host', '192.168.1.60'); ok(!(await e.nextOff()), 'wpisany adres odblokowuje „Dalej”');
  await e.q(() => { window.__probeErr = 'Falownik nie odpowiada <b>x</b>'; }); await e.act('iv-next'); await sleep(300); t = await e.root();
  ok(t.includes('Krok 1 z 4') && t.includes('<b>x</b>') && await e.q(() => __el.shadowRoot.querySelector('#fleetRoot [data-iv="host"]').value === '192.168.1.60'), 'błąd zostaje w kroku 1, wpisany adres nie znika');
  await e.q(() => { window.__probeErr = ''; }); await e.act('iv-next'); await sleep(300); t = await e.root();
  ok(t.includes('Krok 2 z 4') && t.includes('5,80 kW') && t.includes('Oddawanie do sieci') && t.includes('Ładowanie baterii') && t.includes('policzy go tylko raz'), 'krok 2: odczyty po ludzku i wspólny licznik');
  ok((await e.calls('inverters_probe')).slice(-1)[0].brand === 'deye' && (await e.calls('inverters_add')).length === 0, 'próba idzie z marką, nic jeszcze nie dodano');
  await e.act('iv-next'); ok(await e.nextOff(), 'krok 3: bez wyboru baterii nie da się iść dalej');
  await e.act('iv-bat', 'shared'); t = await e.root(); ok(t.includes('Z którym falownikiem?') && t.includes('Który jest główny (master)?') && !(await e.nextOff()), 'wspólna bateria: jedyny falownik wybrany sam, pytanie o głównego');
  await e.act('iv-lead', 'new'); await e.act('iv-next'); ok(await e.nextOff(), 'krok 4: nazwa jest wymagana');
  await e.type('name', 'Dach zachód'); await e.type('kwp', '7,2'); t = await e.root(); ok(t.includes('Krok 4 z 4') && t.includes('główny') && t.includes('Niczego w nim nie zmieni') && await e.wide(), 'krok 4: podsumowanie, mieści się na telefonie');
  await e.act('iv-back'); await e.act('iv-next'); ok(await e.q(() => __el.shadowRoot.querySelector('#fleetRoot [data-iv="name"]').value === 'Dach zachód'), 'Wstecz i Dalej: wpisane dane zostają');
  await e.act('iv-next'); await sleep(400); const add = (await e.calls('inverters_add'))[0];
  ok(add && add.token === 'tok1' && add.name === 'Dach zachód' && add.battery === 'shared' && add.mate === 'f1' && add.lead === 'new' && add.kwp === '7,2' && add.meter === 'auto', 'dodanie: ' + JSON.stringify(add));
  ok((await e.root()).includes('Dodano „Dach zachód”'), 'po dodaniu wraca lista z potwierdzeniem');
  ok(!(await e.q(() => !!window.__pwn || !!__el.shadowRoot.querySelector('#fleetRoot img'))) && !e.errs.length, 'XSS i błędy JS: czysto ' + JSON.stringify(e.errs)); await e.ctx.close();

  // ---- wyniki wyszukiwania
  const s = await start(b, one(), { mobile: true, scan: Object.assign(copy(P.scan), { found: [{ host: '192.168.1.5', label: 'Deye', added: 'Falownik' }, { host: '192.168.1.60', label: 'Huawei ' + BAD, added: '' }], others: [{ id: 'x1', name: 'Solax z HA' }], ports: [{ path: '/dev/ttyUSB0', label: 'FTDI' }] }) });
  await s.q(() => __el.shadowRoot.querySelector('[data-hub="fleet"]').click()); await sleep(1200); await s.act('iv-add'); await sleep(300); t = await s.root();
  ok(t.includes('już dodany jako') && t.includes('już jest w Home Assistant') && t.includes('Kabel USB') && await s.q(() => __el.shadowRoot.querySelector('#fleetRoot .iv-opt.on').dataset.v === 'h:192.168.1.60' && __el.shadowRoot.querySelector('#fleetRoot .iv-opt').disabled), 'znalezione: nowy zaznaczony sam, dodany nieaktywny');
  await s.act('iv-pick', 'o:x1'); await s.act('iv-next'); await sleep(200); ok((await s.calls('inverters_probe'))[0].other === 'x1', 'falownik z innej integracji idzie bez adresu');
  ok(!(await s.q(() => !!window.__pwn)) && !s.errs.length, 'XSS w wynikach wyszukiwania ' + JSON.stringify(s.errs)); await s.ctx.close();

  // ---- cztery falowniki z alarmami, telefon i komputer
  for (const mobile of [true, false]) {
    const n = mobile ? 'telefon: ' : 'komputer: '; const m = await start(b, rich(), { mobile, live: P.live });
    await m.q(() => __el.shadowRoot.querySelector('[data-hub="fleet"]').click()); await sleep(1500); t = await m.root();
    ok(t.includes('Zestaw A') && t.includes('Zestaw B') && t.includes('80%') && t.includes('nie odpowiada') && t.includes('zgłasza błąd') && t.includes('Z pozostałych tylko czyta dane'), n + 'zestawy, naładowanie, awarie, kto jest sterowany');
    ok(t.includes('Historia alarmów (12)') && t.includes('trwa') && !t.includes('alarm nr 12'), n + 'historia skrócona'); await m.act('iv-log'); await m.act('iv-alllog'); ok((await m.root()).includes('alarm nr 12'), n + 'historia: pokaż wszystkie');
    ok(await m.wide(), n + 'bez przewijania w bok'); await m.page.screenshot({ path: `shots/falowniki_${mobile ? 'telefon' : 'komputer'}.png`, fullPage: true });
    // tryb testów sterowania kilkoma falownikami
    ok(t.includes('Tryb testów') && t.includes('nic z tego nie jest wysyłane') && t.includes('EMS zleciłby teraz: sprzedaż z baterii do sieci, razem 10,4 kW') && t.includes('sprzedaje 5,4 kW') && t.includes('tylko falownikiem „Falownik”'), n + 'tryb testów: podgląd i wyraźna informacja');
    const det = (k) => m.q((k) => { __el.shadowRoot.querySelector(`#fleetRoot [data-k="${k}"]`).click(); }, k); await det('t_k2'); await det('t_lim'); await det('t_log'); await sleep(100);
    ok(await m.q(() => { const x = __el.shadowRoot.querySelector('[data-k="t_k2"]').parentElement; return x.open && x.textContent.includes('Export First') && x.textContent.includes('5400 W') && x.textContent.includes('Bez osobnego polecenia'); }), n + 'tryb testów: polecenia dla falowników');
    await m.q(() => { const i = __el.shadowRoot.querySelector('#fleetRoot [data-ivt]'); i.focus(); i.value = 'abc'; i.dispatchEvent(new Event('input', { bubbles: true })); return __el._ivLoad(); }); await sleep(100);
    ok(await m.q(() => __el.shadowRoot.querySelector('#fleetRoot [data-ivt]').value === 'abc' && __el.shadowRoot.querySelectorAll('.iv-try details[open]').length === 3), n + 'odświeżenie nie kasuje wpisywanej liczby ani otwartych opisów');
    await m.act('iv-try-save'); await sleep(200); ok((await m.root()).includes('<i>jako</i>'), n + 'zły limit: komunikat'); await m.q(() => { const i = __el.shadowRoot.querySelector('#fleetRoot [data-ivt]'); i.value = '10,5'; i.dispatchEvent(new Event('input', { bubbles: true })); }); await m.act('iv-try-save'); await sleep(300);
    ok((await m.calls('inverters_trial')).slice(-1)[0].export_kw === '10,5' && await m.q(() => __el.shadowRoot.querySelector('#fleetRoot [data-ivt]').value === '10,5'), n + 'limit zapisany'); ok(await m.wide(), n + 'tryb testów mieści się na ekranie');
    await m.act('iv-try'); await sleep(300); ok((await m.calls('inverters_trial')).slice(-1)[0].on === false && (await m.root()).includes('Włącz tryb testów') && !(await m.root()).includes('sprzedaje 5,4'), n + 'wyłączenie'); await m.act('iv-try'); await sleep(300); ok((await m.root()).includes('sprzedaje 5,4 kW'), n + 'ponowne włączenie');
    await m.act('iv-one', 'f1'); t = await m.root(); ok(t.includes('steruje nim EMS') && !t.includes('Usuń z EMS') && !t.includes('Zmień adres'), n + 'sterowanego nie da się usunąć ani przepiąć');
    await m.act('iv-back'); await m.act('iv-one', 'f4'); t = await m.root(); ok(t.includes('nie, tylko odczyt') && t.includes('wspólny z „Garaż”') && t.includes('Ustaw jako główny'), n + 'szczegóły dodatkowego');
    await m.type('name', 'Obora'); await m.type('kwp', '6,5'); await m.act('iv-save'); await sleep(300); let q = (await m.calls('inverters_edit'))[0]; ok(q.id === 'f4' && q.name === 'Obora' && q.kwp === '6,5' && q.meter === 'f3', n + 'zapis zmian ' + JSON.stringify(q));
    await m.act('iv-one', 'f4'); await m.act('iv-battery'); ok(await m.q(() => [...__el.shadowRoot.querySelectorAll('#fleetRoot .iv-opt.on')].map((x) => x.dataset.v).join() === 'shared,f3'), n + 'zmiana baterii: zaznaczone to, co jest teraz');
    await m.act('iv-bat', 'own'); await m.act('iv-next'); await sleep(300); q = (await m.calls('inverters_edit')).slice(-1)[0]; ok(q.battery === 'own' && q.id === 'f4', n + 'zmiana baterii wysłana');
    await m.act('iv-one', 'f4'); await m.act('iv-address'); await sleep(200); await m.type('host', '192.168.1.99'); await m.act('iv-next'); await sleep(300); ok((await m.root()).includes('Krok 2 z 2'), n + 'nowy adres w dwóch krokach');
    await m.act('iv-next'); await sleep(300); q = (await m.calls('inverters_edit')).slice(-1)[0]; ok(q.token === 'tok1' && q.id === 'f4' && (await m.calls('inverters_probe'))[0].replace === 'f4', n + 'nowy adres zapisany');
    await m.act('iv-one', 'f4'); await m.act('iv-del'); ok((await m.calls('inverters_remove')).length === 0 && (await m.root()).includes('Na pewno usunąć'), n + 'usuwanie pyta'); await m.act('iv-del'); await sleep(300); ok((await m.calls('inverters_remove'))[0].id === 'f4', n + 'usunięto po potwierdzeniu');
    // schemat przepływu i dymek
    await m.q(() => { __el.shadowRoot.querySelector('.tab[data-tab="main"]').click(); }); await sleep(900);
    ok(await m.q(() => { const x = __el.shadowRoot.querySelector('.mf-svg'); const s2 = x && x.textContent; return !!x && s2.includes('Zestaw A') && s2.includes('Zestaw B') && s2.includes('9,5') && s2.includes('7,9'); }), n + 'schemat: zestawy i sumy');
    await m.q(() => { __el._popPinned = true; __el._showPop('inv:f3'); }); await sleep(200); ok(await m.q(() => { const x = __el.shadowRoot.getElementById('nodePop').textContent; return x.includes('Garaż') && x.includes('Z paneli') && x.includes('tylko odczyt'); }), n + 'dymek falownika');
    await m.q(() => __el.shadowRoot.querySelector('#nodePop .np-go').click()); await sleep(900); ok((await m.root()).includes('Garaż') && await m.q(() => __el._activeTab === 'fleet' && !!__el.shadowRoot.querySelector('#fleetRoot [data-dv="iv-save"]')), n + 'z dymka do szczegółów falownika');
    // Wykresy: porównanie
    await m.q(() => { __el.shadowRoot.querySelector('.tab[data-tab="stats"]').click(); }); await sleep(1500); const c = () => m.q(() => __el.shadowRoot.getElementById('invCompare').textContent.replace(/\s+/g, ' '));
    t = await c(); ok(t.includes('słabszy o 49%') && t.includes('25,0') && t.includes('dane z 2 dni') && t.includes('kWh na 1 kWp') && await m.q(() => __el.shadowRoot.getElementById('stInv').offsetHeight > 50), n + 'porównanie 30 dni w Wykresach');
    await m.q(() => __el.shadowRoot.querySelector('#invCompare [data-ivd="7"]').click()); await sleep(150); ok((await c()).includes('7,5'), n + 'porównanie 7 dni');
    await m.q(() => __el.shadowRoot.getElementById('stInv').scrollIntoView()); await m.page.screenshot({ path: `shots/porownanie_${mobile ? 'telefon' : 'komputer'}.png` });
    ok(!(await m.q(() => !!window.__pwn)) && !m.errs.length, n + 'XSS i błędy JS: czysto ' + JSON.stringify(m.errs)); await m.ctx.close();
  }
  // ---- zwykły użytkownik i awaria odczytu
  const u = await start(b, rich(), { admin: false }); await u.q(() => __el.shadowRoot.querySelector('[data-hub="fleet"]').click()); await sleep(1300);
  ok(!(await u.root()).includes('Dodaj falownik') && (await u.root()).includes('Tryb testów') && !(await u.q(() => !!__el.shadowRoot.querySelector('#fleetRoot [data-ivt], #fleetRoot [data-dv="iv-try"]'))), 'zwykły użytkownik nie dodaje falowników i nie zmienia trybu testów'); await u.act('iv-one', 'f2'); ok(!(await u.root()).includes('Usuń z EMS') && !(await u.q(() => !!__el.shadowRoot.querySelector('#fleetRoot input'))), 'ani ich nie zmienia'); await u.ctx.close();
  const z = await start(b, null, {}); await z.q(() => __el.shadowRoot.querySelector('[data-hub="fleet"]').click()); await sleep(1300); ok((await z.root()).includes('Nie udało się wczytać listy'), 'awaria odczytu: czytelny komunikat'); await z.ctx.close();
  await b.close(); console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
