// Baterie BMS: zakładka domyślnie ukryta, przełącznik, lista, ogniwa, dodawanie (Bluetooth, kabel, encje, drugi EMS), ustawienia, wykresy, XSS, zwykły użytkownik
const { openCard, chromium } = require('./ui_env');
const fs = require('fs');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const P = JSON.parse(fs.readFileSync('batteries_payload.json', 'utf8')), copy = (x) => JSON.parse(JSON.stringify(x)), BAD = '<img src=x onerror=window.__pwn=1>';
const start = async (b, o = {}, pay = P) => {
  const e = await openCard(b, o);
  await e.q(({ P, on }) => { window.__P = P; window.__c = []; window.__fail = {}; window.__svc = window.__svc || {};
    window.__svc['bms_komp_dec.batteries'] = async (m) => { const d = JSON.parse(JSON.stringify(m.service_data)); window.__c.push(d); const k = d.op === 'scan' ? 'scan_' + d.src : d.op; if (window.__fail[k]) throw new Error(window.__fail[k]); return { response: JSON.parse(JSON.stringify(window.__P[k] || { ok: true })) }; };
    if (on) window.__states['switch.bms_bms_tab'] = { state: 'on', attributes: {}, last_updated: new Date().toISOString() }; window.__el.hass = window.__mk(); }, { P: pay, on: o.on !== false });
  await sleep(300);
  e.root = () => e.q(() => __el.shadowRoot.getElementById('batRoot').textContent.replace(/\s+/g, ' '));
  e.act = async (a, v) => { const hit = await e.q(([a, v]) => { const l = [...__el.shadowRoot.querySelectorAll(`#batRoot [data-bt="${a}"]`)], x = v === undefined ? l[0] : l.find((y) => y.dataset.v === v); if (!x || x.disabled) return false; x.click(); return true; }, [a, v]); await sleep(250); return hit; };
  e.type = (k, v) => e.q(([k, v]) => { const i = __el.shadowRoot.querySelector(`#batRoot [data-bf="${k}"]`); if (i.type === 'checkbox') i.checked = v; else i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); i.dispatchEvent(new Event('change', { bubbles: true })); }, [k, v]);
  e.calls = (op) => e.q((op) => window.__c.filter((x) => x.op === op), op);
  e.wide = (id) => e.q((id) => { const r = __el.shadowRoot.getElementById(id); return r.scrollWidth <= r.clientWidth + 1; }, id || 'batRoot');
  e.shown = (id) => e.q((id) => { const x = __el.shadowRoot.getElementById(id); return !!x && getComputedStyle(x).display !== 'none'; }, id);
  e.open = async () => { await e.q(() => __el.shadowRoot.querySelector('.tab[data-tab="bat"]').click()); await sleep(900); };
  return e;
};
(async () => {
  const b = await chromium.launch();
  // ---- domyślnie ukryta
  let e = await start(b, { mobile: true, on: false });
  ok(!(await e.shown('tabBat')) && !(await e.shown('chipBms')) && !(await e.shown('stBms')), 'bez włączenia: nie ma zakładki ani części w Wykresach');
  ok(!(await e.q(() => window.__c.length)) && !e.reqs.some((r) => r.includes('bms-bat.js')), 'ukryta zakładka niczego nie pobiera');
  await e.q(() => { window.__states['switch.bms_bms_tab'] = { state: 'off', attributes: {}, last_updated: new Date().toISOString() }; window.__el.hass = window.__mk(); }); await sleep(300); await e.q(() => __el.shadowRoot.querySelector('.tab[data-tab="settings"]').click()); await sleep(400);
  ok(await e.shown('hubBat') && !(await e.shown('tabBat')) && await e.q(() => __el.shadowRoot.getElementById('hubBat').getAttribute('aria-checked')) === 'false', 'Ustawienia: przełącznik widoczny i wyłączony'); await e.q(() => __el.shadowRoot.getElementById('hubBat').click()); await sleep(900);
  ok(await e.q(() => window.__calls.some((c) => c[0] === 'switch' && c[1] === 'turn_on' && c[2].entity_id === 'switch.bms_bms_tab')) && await e.shown('tabBat') && await e.q(() => __el.shadowRoot.getElementById('hubBat').getAttribute('aria-checked')) === 'true', 'przełącznik w Ustawieniach włącza zakładkę');
  await e.q(() => { window.__states['switch.bms_bms_tab'] = { state: 'on', attributes: {}, last_updated: new Date().toISOString() }; window.__el.hass = window.__mk(); }); await sleep(500);
  ok(await e.shown('tabBat') && await e.shown('chipBms'), 'po włączeniu przełącznika zakładka pojawia się od razu'); await e.open();
  ok(e.reqs.filter((r) => r.includes('bms-bat.js')).length === 1, 'moduł pobrany raz, dopiero przy otwarciu');
  let t = await e.root();
  ok(t.includes('Wszystkie baterie') && t.includes('3 z 3 połączone') && t.includes('Garaż dół') && t.includes('JK_PB2A16S15P') && t.includes('Drugi EMS'), 'suma i trzy baterie');
  ok(await e.q(() => __el.shadowRoot.querySelectorAll('#batRoot .bt-c').length) === 47 && t.includes('różnica 35 mV') && t.includes('Duża różnica napięć ogniw'), 'wszystkie ogniwa, różnica i alarm');
  ok(await e.q(() => [...__el.shadowRoot.querySelectorAll('#batRoot .bt-c em')].filter((x) => /[▲▼]/.test(x.textContent)).length) === 6 && await e.q(() => __el.shadowRoot.querySelectorAll('#batRoot .loud').length) === 2, 'skrajne ogniwa zaznaczone, kolor tylko przy dużej różnicy');
  ok(t.includes('Falownik pokazuje 71%'), 'porównanie z falownikiem'); ok(await e.wide() , 'telefon: nic nie wystaje');
  const n = (await e.calls('live')).length; await sleep(3600); ok((await e.calls('live')).length > n, 'odświeża się co 3 s');
  await e.q(() => __el.shadowRoot.querySelector('.tab[data-tab="main"]').click()); await sleep(300); const n2 = (await e.calls('live')).length; await sleep(3800); ok((await e.calls('live')).length === n2, 'poza zakładką nie odpytuje'); await e.open();
  await e.act('toggle', 'aaaaaa'); t = await e.root(); ok(t.includes('Ładowanie w BMS') && t.includes('Zwolnij Bluetooth na 10 min') && t.includes('Najwyższe ogniwo') && await e.wide(), 'szczegóły');
  await sleep(3400); ok((await e.root()).includes('Zwolnij Bluetooth'), 'odświeżenie nie zwija szczegółów'); await e.act('pause', 'aaaaaa'); ok(JSON.stringify((await e.calls('pause'))[0]) === '{"op":"pause","id":"aaaaaa","minutes":10}', 'przerwa na aplikację w telefonie');
  // ---- ustawienia baterii
  await e.act('edit', 'aaaaaa'); await e.type('ed:name', 'Piwnica'); await e.type('ed:kwh', '14,5'); await sleep(3300); ok(await e.q(() => __el.shadowRoot.querySelector('#batRoot [data-bf="ed:name"]').value) === 'Piwnica', 'odświeżanie nie kasuje wpisywanego tekstu');
  await e.act('ed-save'); const ed = (await e.calls('edit'))[0]; ok(ed.id === 'aaaaaa' && ed.name === 'Piwnica' && ed.kwh === '14.5' && ed.on === true && ed.release === false && !('mac' in ed), 'zapis ustawień ' + JSON.stringify(ed));
  await e.act('edit', 'aaaaaa').then((x) => x || e.act('toggle', 'aaaaaa').then(() => e.act('edit', 'aaaaaa'))); await e.act('ed-del'); ok((await e.calls('remove')).length === 0 && (await e.root()).includes('Tego nie da się cofnąć'), 'usuwanie pyta'); await e.act('ed-del2'); ok((await e.calls('remove'))[0].id === 'aaaaaa', 'usuwanie');
  // ---- opcje
  await e.type('opt:poll', '10'); await sleep(200); ok((await e.calls('options')).some((x) => x.poll === 10), 'zmiana odświeżania'); ok(await e.q(() => __el.shadowRoot.querySelector('#batRoot [data-bf="opt:share"]').disabled) && (await e.root()).includes('MQTT'), 'Gateway bez MQTT: wyłączony i mówi dlaczego');
  // ---- dodawanie: kabel
  await e.act('add'); t = await e.root(); ok(t.includes('Krok 1 z 3') && ['Bluetooth', 'Kabel', 'Encje z Home Assistanta', 'Drugi EMS (Remote)'].every((x) => t.includes(x)) && await e.wide(), 'cztery sposoby');
  await e.act('w-src', 'cable'); t = await e.root(); ok(t.includes('Krok 2 z 3') && await e.q(() => __el.shadowRoot.querySelector('[data-bf="w:port"]').value) === '/dev/serial/by-id/usb-1a86-if00', 'wybrany wolny kabel');
  await e.type('w:proto', 'pylontech'); await sleep(200); ok(await e.q(() => __el.shadowRoot.querySelector('[data-bf="w:addr"]').value) === '2' && (await e.root()).includes('A/B-RS485'), 'rodzaj BMS pokazuje instrukcję i numer');
  await e.q(() => { window.__P.probe0 = window.__P.probe; window.__P.probe = { ok: false, why: 'Bateria nie odpowiada <b>x</b>' }; }); await e.act('w-probe'); t = await e.root(); ok(t.includes('nie odpowiada <b>x</b>') && t.includes('Krok 2'), 'nieudana próba: powód, wybór zostaje');
  await e.q(() => { window.__P.probe = window.__P.probe0; }); await e.act('w-probe'); const pr = (await e.calls('probe')).slice(-1)[0]; ok(pr.proto === 'pylontech' && pr.addr === '2' && pr.baud === 115200 && pr.port.includes('1a86'), 'próba z wyborem ' + JSON.stringify(pr));
  t = await e.root(); ok(t.includes('Krok 3 z 3') && t.includes('53,09 V') && (await e.calls('add')).length === 0 && await e.wide(), 'krok 3: wartości, nic jeszcze nie dodano'); await e.type('w:name', 'Nowa'); await e.type('w:kwh', '10,5'); await e.act('w-add'); const ad = (await e.calls('add'))[0]; ok(ad.token === 'tok' && ad.name === 'Nowa' && ad.kwh === '10.5' && ad.total === true, 'dodanie'); await sleep(300); ok((await e.root()).includes('Dodano „Nowa”'), 'wraca lista');
  // konwerter
  await e.act('add'); await e.act('w-src', 'cable'); await e.act('w-via', 'tcp'); ok(!(await e.act('w-probe')), 'bez adresu nie sprawdzi'); await e.type('w:host', '192.168.1.60'); ok(await e.act('w-probe'), 'z adresem sprawdza'); const tc = (await e.calls('probe')).slice(-1)[0]; ok(tc.via === 'tcp' && tc.host === '192.168.1.60' && tc.port === '8899' && tc.proto === '', 'konwerter i wykrywanie'); await e.act('w-back'); await e.act('w-back'); await e.act('w-close');
  // Bluetooth
  await e.act('add'); await e.act('w-src', 'ble'); t = await e.root(); ok(t.includes('xiaoxiang BMS') && t.includes('już dodana') && !t.includes('TV salon') && t.includes('Pokaż inne urządzenia (1)'), 'lista Bluetooth: rozpoznane na wierzchu'); ok(!(await e.act('w-ble', 'C8:47:80:11:22:33')), 'dodanej nie da się wybrać');
  await e.act('w-all'); await e.act('w-ble', '11:22:33:44:55:66'); ok(!(await e.act('w-probe')), 'nieznane: najpierw rodzaj'); await e.type('w:type', 'pro_bms'); await sleep(200); await e.type('w:pin', '4321'); await e.act('w-probe'); const bl = (await e.calls('probe')).slice(-1)[0]; ok(bl.mac === '11:22:33:44:55:66' && bl.type === 'pro_bms' && bl.pin === '4321', 'nieznane urządzenie z PIN-em');
  await e.act('w-back'); await e.act('w-ble', 'A4:C1:38:AA:BB:CC'); ok((await e.calls('probe')).slice(-1)[0].type === 'jbd_bms' && (await e.root()).includes('Krok 3'), 'rozpoznana: od razu próba'); await e.act('w-back'); await e.act('w-back'); await e.act('w-close');
  // puste źródła
  await e.q(() => { window.__P.scan_ha = { src: 'ha', rows: [], why: 'Nie znalazłem w Home Assistancie' }; window.__P.scan_mqtt = { src: 'mqtt', why: '', rows: [{ gw: 'abcdef', bid: 'x1', gw_name: 'Malina', name: 'Zdalna', soc: 55, live: true, added: false }, { gw: 'abcdef', bid: 'x2', gw_name: 'Malina', name: 'Śpi', soc: 5, live: false, added: false }] }; });
  await e.act('add'); await e.act('w-src', 'ha'); ok((await e.root()).includes('Nie znalazłem'), 'encje: pusto z powodem'); await e.act('w-back'); await e.act('w-src', 'mqtt'); ok(!(await e.act('w-mq', 'abcdef|x2')), 'bateria bez odczytu nieaktywna'); await e.act('w-mq', 'abcdef|x1'); const mq = (await e.calls('probe')).slice(-1)[0]; ok(mq.gw === 'abcdef' && mq.bid === 'x1', 'Remote'); await e.act('w-back'); await e.act('w-back'); await e.act('w-close');
  // ---- wykresy
  ok(await e.act('charts'), 'przycisk wykresów'); await sleep(900); ok(await e.q(() => __el._activeTab === 'stats' && __el._statsSub === 'bms' && __el.shadowRoot.querySelectorAll('#btCharts svg').length) === 6 && await e.wide('btCharts'), 'sześć wykresów w zakładce Wykresy');
  ok(await e.q(() => ['st-energy', 'ch-energy', 'ch-radar'].every((x) => getComputedStyle(__el.shadowRoot.querySelector(`[data-tile="${x}"]`)).display === 'none')), 'pozostałe wykresy schowane');
  await e.q(() => { const s = __el.shadowRoot.querySelector('#btCharts [data-ck="soc"] svg'), r = s.getBoundingClientRect(); s.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, composed: true, clientX: r.left + r.width * 0.6, clientY: r.top + 40 })); }); ok(/^\d\d:\d\d · Garaż dół \d+ · Garaż góra \d+ · Stodoła \d+$/.test(await e.q(() => __el.shadowRoot.querySelector('#btCharts [data-ck="soc"] h4 span').textContent)), 'odczyt pod palcem');
  await e.q(() => { const s = [...__el.shadowRoot.querySelectorAll('#btCharts [data-bk="day"] .bt-hit')][20]; s.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, composed: true })); }); ok(/^\d+\.\d\d: \+[\d,]+ \/ −[\d,]+$/.test(await e.q(() => __el.shadowRoot.querySelector('#btCharts [data-bk="day"] h4 span').textContent)), 'odczyt słupka');
  await e.q(() => __el.shadowRoot.querySelector('#btCharts [data-bc="range"][data-v="72"]').click()); await e.q(() => __el.shadowRoot.querySelector('#btCharts [data-bc="pick"][data-v="cccccc"]').click()); ok(await e.q(() => [...__el.shadowRoot.querySelectorAll('#btCharts .bt-seg .on')].map((x) => x.textContent).join()) === '3 dni,Stodoła', 'zakres i wybór baterii');
  await e.q(() => __el.shadowRoot.querySelector('[data-stats-sub="energy"]').click()); await sleep(300); ok(!(await e.shown('stBms')), 'inna część Wykresów: baterie schowane');
  // ---- wyłączenie w trakcie
  await e.open(); await e.q(() => { window.__states['switch.bms_bms_tab'].state = 'off'; window.__el.hass = window.__mk(); }); await sleep(500); ok(!(await e.shown('tabBat')) && await e.q(() => __el._activeTab) === 'main', 'wyłączenie chowa zakładkę i wraca na Główny'); ok(!e.errs.length, 'bez błędów JS ' + JSON.stringify(e.errs)); await e.ctx.close();
  // ---- wrogie nazwy, stany, brak danych, komputer
  const H = copy(P); H.live.bats[0].name = 'A' + BAD; H.live.bats[0].info = { maker: BAD, model: BAD, sw: BAD, serial: BAD }; H.live.bats[1].s.problems = [{ k: 'x', level: 'protect', text: BAD }]; Object.assign(H.live.bats[2], { ok: false, state: 'lost', err: 'Nie widzę ' + BAD, age: 4000 }); H.live.bats.push(Object.assign(copy(P.live.bats[0]), { id: 'dddddd', state: 'connecting', ok: false, s: null, cap_kwh: null, eta: null, weak: null, name: 'Nowa', err: '' })); H.live.mqtt = ''; H.live.opts.share = true; H.live.opts.gw_name = BAD; H.history.bats[0].name = BAD; H.history.bats[1].h = []; H.history.bats[2].h = [[1, null, null, null, null, null]];
  e = await start(b, {}, H); await e.open(); for (const id of ['aaaaaa', 'bbbbbb', 'cccccc', 'dddddd']) await e.act('toggle', id); t = await e.root(); ok(t.includes('Brak połączenia') && t.includes('Ostatni odczyt 67 min temu') && t.includes('Czekam na pierwszy odczyt') && await e.wide(), 'stany bez odczytu'); await e.act('charts'); await sleep(800);
  ok(!(await e.q(() => !!window.__pwn || !!__el.shadowRoot.querySelector('#batRoot img, #btCharts img'))) && !e.errs.length, 'XSS czysto ' + JSON.stringify(e.errs));
  await e.q(() => { window.__fail.live = 'Brak łączności <i>x</i>'; }); await e.open(); await sleep(400); ok((await e.root()).includes('Brak świeżych danych: Brak łączności <i>x</i>'), 'błąd odczytu: stare dane zostają z ostrzeżeniem'); await e.ctx.close();
  // ---- bez baterii i bez uprawnień
  const Z = copy(P); Z.live.bats = []; Z.live.total.n = 0; Z.history.bats = []; e = await start(b, { mobile: true }, Z); await e.open(); t = await e.root(); ok(t.includes('Zobacz wnętrze baterii') && t.includes('tylko czyta') && await e.act('add'), 'bez baterii: zachęta i dodawanie'); await e.ctx.close();
  e = await start(b, { admin: false }); await e.open(); t = await e.root(); await e.act('toggle', 'aaaaaa'); ok(!(await e.shown('hubBat')) && t.includes('Garaż dół') && !t.includes('Dodaj baterię') && !t.includes('Gateway') && !(await e.root()).includes('Ustawienia'), 'zwykły użytkownik tylko ogląda'); await e.ctx.close();
  // ---- wąski telefon 320 px: pasek z 6 zakładkami i ekran
  e = await start(b, { mobile: true }); const pg = e.p || e.page; await pg.setViewportSize({ width: 320, height: 640 }); await e.q(() => { document.getElementById('h').style.width = '320px'; }); await sleep(500); await e.open();
  ok(await e.wide() && await e.q(() => { const nv = __el.shadowRoot.getElementById('tabsNav').getBoundingClientRect(); return [...__el.shadowRoot.querySelectorAll('#tabsNav .tab')].filter((x) => x.offsetParent && getComputedStyle(x).display !== 'none').every((x) => { const r = x.getBoundingClientRect(); return r.width >= 40 && r.left >= nv.left - 1 && r.right <= nv.right + 1; }); }), '320 px: sześć zakładek mieści się w pasku, ekran bez przewijania w bok'); await e.ctx.close();
  await b.close(); console.log(fails ? `FAILS ${fails}` : 'BATERIE OK'); process.exit(fails ? 1 : 0);
})();
