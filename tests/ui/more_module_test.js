// Moduł „Więcej”: kopia systemu, strażnik falownika, słońce i chmury, rekordy, baner. Dane z more_env.js.
const { chromium } = require('playwright'); const { openCard } = require('./ui_env.js'); const DATA = require('./more_env.js');
(async () => {
  const b = await chromium.launch(); let fail = 0; const ok = (n, c, x) => { console.log((c ? 'ok   ' : 'FAIL ') + n + (c ? '' : ' ' + JSON.stringify(x))); if (!c) fail++; };
  const start = async (o, D = DATA()) => { const e = await openCard(b, o || {}); const p = e.p || e.page;
    await p.evaluate((D) => { window.__svc = window.__svc || {}; window.__log = []; for (const k in D) window.__svc['bms_komp_dec.' + k] = async (m) => { window.__log.push([k, m.service_data]); if (window.__fail === k) throw { message: 'Celowy błąd' }; return { response: JSON.parse(JSON.stringify(D[k])) }; }; }, D);
    const tab = async (x) => { await p.evaluate((x) => window.__el.shadowRoot.querySelector(`.tab[data-tab="${x}"]`).click(), x); await p.waitForTimeout(400); };
    const txt = (id) => p.evaluate((id) => { const r = window.__el.shadowRoot.getElementById(id); return r ? r.innerText : null; }, id);
    const click = async (sel) => { await p.evaluate((s) => window.__el.shadowRoot.querySelector(s).click(), sel); await p.waitForTimeout(350); };
    const log = (k) => p.evaluate((k) => window.__log.filter((l) => !k || l[0] === k), k);
    return { e, p, tab, txt, click, log }; };
  let t = await start({ mobile: true });
  ok('moduł nie jest pobierany na ekranie głównym', !t.e.reqs.some((r) => r.includes('bms-more.js')), t.e.reqs);
  // kopia
  await t.tab('backup'); ok('moduł pobrany przy pierwszym użyciu, raz', t.e.reqs.filter((r) => r.includes('bms-more.js')).length === 1);
  let s = await t.txt('backupRoot'); ok('lista części i data ostatniej kopii', /Historia energii/.test(s) && /20\.12\.2026, 21:10/.test(s), s);
  ok('hasła domyślnie odznaczone', await t.p.evaluate(() => { const r = window.__el.shadowRoot; return !r.querySelector('[data-mo-make="secrets"]').checked && r.querySelector('[data-mo-make="energy"]').checked; }));
  await t.click('[data-mo-make="journal"]');
  const [dl] = await Promise.all([t.p.waitForEvent('download'), t.click('[data-mo="make"]')]);
  ok('pobranie pliku o właściwej nazwie', dl.suggestedFilename() === 'ems-kopia-2026-12-26-0110.ems', dl.suggestedFilename());
  let l = await t.log('backup_make'); ok('do kopii idą tylko zaznaczone części', l.length === 1 && !l[0][1].parts.includes('journal') && !l[0][1].parts.includes('secrets') && l[0][1].parts.includes('energy'), l);
  await t.p.setInputFiles('#moFile', { name: 'ems-kopia.ems', mimeType: 'application/octet-stream', buffer: Buffer.from([1, 2, 250, 255]) }); await t.p.waitForTimeout(400);
  l = await t.log('backup_check'); ok('plik wysłany do sprawdzenia bez zniekształceń', l.length === 1 && l[0][1].data === Buffer.from([1, 2, 250, 255]).toString('base64'), l);
  s = await t.txt('backupRoot'); ok('podgląd zawartości', /212 dni/.test(s) && /wersja EMS 0\.9\.6\.18/.test(s), s); ok('zmiany w falowniku pokazane dopiero po zaznaczeniu', !/50 → 20/.test(s));
  await t.click('[data-mo-pick="inverter"]'); ok('lista zmian w falowniku', /50 → 20/.test(await t.txt('backupRoot')));
  await t.click('[data-mo="sure"]'); ok('pytanie o potwierdzenie, nic nie wysłane', /nie da się cofnąć/.test(await t.txt('backupRoot')) && !(await t.log('backup_restore')).length);
  await t.click('[data-mo="unsure"]'); await t.click('[data-mo="sure"]'); await t.click('[data-mo="restore"]');
  l = await t.log('backup_restore'); ok('przywrócenie dopiero po potwierdzeniu', l.length === 1 && l[0][1].parts.join() === 'settings,energy,inverter', l); ok('wynik', /Przywrócono: ustawienia EMS/.test(await t.txt('backupRoot')));
  await t.p.evaluate(() => { window.__fail = 'backup_check'; }); await t.p.setInputFiles('#moFile', { name: 'x', mimeType: 'a/b', buffer: Buffer.from('x') }); await t.p.waitForTimeout(400); ok('błąd pliku czytelny', /Celowy błąd/.test(await t.txt('backupRoot'))); await t.p.evaluate(() => { window.__fail = ''; });
  // strażnik
  await t.tab('guard'); s = await t.txt('guardRoot'); ok('zmiany, powód, wersja, czarna skrzynka', /30 → 80/.test(s) && /zabezpieczenia i parametry/.test(s) && /1174-1807/.test(s) && /105 odczytów/.test(s) && /102 odczyty/.test(s), s);
  await t.click('[data-mo="undo"]'); l = await t.log('inverter_watch_decide'); ok('Przywróć → restore: true', l.length === 1 && l[0][1].restore === true, l); s = await t.txt('guardRoot'); ok('po decyzji spokój i komunikat', /Przywrócono ustawienia falownika: 2/.test(s) && /Bez zmian/.test(s) && !/Przywróć poprzednie/.test(s), s);
  await t.click('[data-mo="box-save"]'); ok('zapis na żądanie', (await t.log('blackbox_action'))[0][1].action === 'save');
  // słońce i chmury
  await t.p.evaluate(() => window.__el._statsGo('sun')); await t.p.waitForTimeout(500); s = await t.txt('moRadar'); ok('radar: zdanie, 9 słupków, wiatr, trafność', /nadciągną chmury/.test(s) && /37 km\/h/.test(s) && /0,31 kW/.test(s) && await t.p.evaluate(() => window.__el.shadowRoot.querySelectorAll('.mo-now > div').length === 9), s);
  s = await t.txt('moShade'); ok('mapa cieni: godziny i strata', /14–16/.test(s) && /65%/.test(s), s);
  const vis = () => t.p.evaluate(() => [...window.__el.shadowRoot.querySelectorAll('[data-tab-content="stats"] [data-tile]')].filter((n) => getComputedStyle(n).display !== 'none').map((n) => n.dataset.tile).join());
  ok('w części „Słońce i chmury” tylko jej kafelki', await vis() === 'ch-radar,ch-shade', await vis());
  for (const [v, w] of [['energy', 'st-energy'], ['power', 'ch-energy,ch-plan24,ch-prices'], ['forecast', 'ch-loadcons,ch-hourly-today,ch-hourly-tomorrow,st-models,st-acc']]) { await t.p.evaluate((v) => window.__el._statsGo(v), v); await t.p.waitForTimeout(150); ok('część ' + v, (await vis()).split(',').sort().join() === w.split(',').sort().join(), await vis()); }
  await t.p.evaluate(() => window.__el._statsGo('sun')); await t.click('[data-mo-sun="radar_plan"]'); l = await t.log('solar_sense_set'); ok('wpływ na plan tylko po zaznaczeniu', l.length === 1 && l[0][1].radar_plan === true && Object.keys(l[0][1]).length === 1, l);
  // rekordy
  await t.tab('log'); s = await t.txt('moRecords'); ok('rekordy i serie z przecinkiem', /38,72 zł/.test(s) && /najdłużej 23/.test(s) && /to Twój rekord/.test(s), s);
  ok('bez poziomego przewijania na telefonie', await t.p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); ok('brak błędów strony', !t.e.errs.length, t.e.errs);
  // baner
  const banner = (ic) => t.p.evaluate((ic) => { const el = window.__el; const h = { ...el._hass, states: { ...el._hass.states, 'sensor.bms_monitor_status': { state: 'ok', attributes: { inverter_changes: ic } } } }; el.hass = h; el._renderStatusBanner(); const r = el.shadowRoot.getElementById('statusBanner'); return [r.innerText, [...r.querySelectorAll('[data-inv]')].map((x) => x.dataset.inv).join()]; }, ic);
  let bn = await banner({ n: 5, can: 2, items: [{ name: 'Program 1 <b>SOC</b>', from: '30', to: '80' }] }); ok('baner pyta o przywrócenie, nazwa nie jest kodem', /Program 1 <b>SOC<\/b>: 30 → 80/.test(bn[0]) && bn[1] === 'yes,no,see', bn);
  bn = await banner({ n: 1, can: 0, items: [{ name: 'X', from: '1', to: '2' }] }); ok('bez bezpiecznego przywracania: „Rozumiem”', bn[1] === 'no,see', bn); bn = await banner(null); ok('brak zmian → brak banera', bn[1] === '', bn);
  await t.p.close();
  // chmura: łączenie, kod, połączona z nową wersją, odłączanie dopiero po potwierdzeniu
  t = await start(); await t.tab('cloud'); s = await t.txt('cloudRoot'); ok('chmura: opis przed połączeniem', /Połącz z chmurą/.test(s) && /Innych urządzeń/.test(s), s); ok('chmura: serwer decspec.eu wpisany z góry, inny schowany', /decspec\.eu/.test(s) && await t.p.evaluate(() => { const r = window.__el.shadowRoot, i = r.querySelector('[data-mo-in="url"]'); return i.value === 'https://decspec.eu' && !i.closest('details').open; }));
  await t.p.evaluate(() => { const r = window.__el.shadowRoot; [['url', 'ems.dom.pl'], ['name', 'Dom']].forEach(([k, v]) => { const i = r.querySelector(`[data-mo-in="${k}"]`); i.value = v; i.dispatchEvent(new Event('input')); }); });
  ok('chmura: odświeżenie w trakcie pisania zostawia pole', await t.p.evaluate(() => { const r = window.__el.shadowRoot, i = r.querySelector('[data-mo-in="name"]'); i.focus(); window.__el._moRender(); window.__el._moRender(); return i.isConnected && r.activeElement === i && i.value === 'Dom'; }));
  await t.click('[data-mo="cloud-on"]'); l = await t.log('cloud_pair'); ok('chmura: wysyła adres i nazwę', l.length === 1 && l[0][1].url === 'ems.dom.pl' && l[0][1].name === 'Dom', l); ok('chmura: kod widoczny', /ABCD-2345/.test(await t.txt('cloudRoot'))); await t.p.close();
  const CD = DATA(); CD.cloud_get = { ...CD.cloud_get, url: 'https://ems.dom.pl', state: 'on', owner: 'an***@x.pl', name: '<img src=x onerror=alert(1)>', since: 1798240000, release: { version: '0.9.6.18', build: 3, notes: '<b>nowe</b>' } };
  t = await start({}, CD); await t.tab('cloud'); s = await t.txt('cloudRoot'); ok('chmura: połączona, konto i nowa wersja; obcy tekst nie jest HTML', /an\*\*\*@x\.pl/.test(s) && /0\.9\.6\.18/.test(s) && /<b>nowe<\/b>/.test(s) && await t.p.evaluate(() => !window.__el.shadowRoot.querySelector('#cloudRoot img')), s);
  await t.click('[data-mo="cloud-ask"]'); ok('chmura: odłączenie pyta', !(await t.log('cloud_unpair')).length && /Zdalny dostęp zniknie/.test(await t.txt('cloudRoot'))); await t.click('[data-mo="cloud-off"]'); ok('chmura: odłączona po potwierdzeniu', (await t.log('cloud_unpair')).length === 1); await t.p.close();
  // domownik
  t = await start({ admin: false }); ok('domownik nie widzi kopii i strażnika', await t.p.evaluate(() => ['hubBackup', 'hubGuard', 'hubCloud'].every((i) => window.__el.shadowRoot.getElementById(i).style.display === 'none')));
  await t.tab('backup'); ok('strona kopii bez danych dla domownika', /administrator/.test(await t.txt('backupRoot')) && !(await t.log('backup_info')).length); await t.p.evaluate(() => window.__el._statsGo('sun')); await t.p.waitForTimeout(400);
  ok('domownik ogląda radar bez przełączników', /nadciągną/.test(await t.txt('moRadar')) && await t.p.evaluate(() => !window.__el.shadowRoot.querySelector('[data-mo-sun]'))); bn = null; await t.p.close();
  // stany puste i brak modułu
  const D = DATA(); D.solar_sense_get.radar = { state: 'off' }; D.solar_sense_get.shade = { cells: [], days: 0, learned: 2, known: 0, today: Array(24).fill(null), hours: [], path: [] }; D.solar_sense_get.radar_acc = []; D.records_get = { days: 1, ready: false, records: [], streaks: [] }; D.blackbox_get = { items: [] }; D.inverter_watch_get = { watched: 0, pending: [], history: [], firmware: [] };
  t = await start({}, D); await t.p.evaluate(() => window.__el._statsGo('sun')); await t.p.waitForTimeout(500); ok('radar wyłączony: opis i przycisk', /położenie domu trafia/.test(await t.txt('moRadar')) && await t.p.evaluate(() => !!window.__el.shadowRoot.querySelector('[data-mo="radar-on"]'))); ok('mapa w nauce', /dopiero się uczy/.test(await t.txt('moShade')));
  await t.tab('log'); ok('za krótka historia: 1 dzień', /masz 1 dzień/.test(await t.txt('moRecords')), await t.txt('moRecords')); await t.tab('guard'); s = await t.txt('guardRoot'); ok('strażnik bez falownika i bez zapisów', /Nie widzę ustawień/.test(s) && /Nie ma jeszcze żadnego zapisu/.test(s), s); ok('brak błędów (puste)', !t.e.errs.length, t.e.errs); await t.p.close();
  const e = await openCard(b, { override: { 'bms-more.js': (r) => r.fulfill({ status: 404, body: 'x' }) } }); const p = e.p || e.page; await p.evaluate(() => window.__el.shadowRoot.querySelector('.tab[data-tab="backup"]').click()); await p.waitForTimeout(800);
  ok('brak pliku modułu: komunikat, nie pusta strona', await p.evaluate(() => /Nie udało się wczytać modułu/.test(window.__el.shadowRoot.getElementById('backupRoot').innerText)));
  await b.close(); process.exit(fail ? 1 : 0);
})();
