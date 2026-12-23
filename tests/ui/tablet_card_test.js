// Widok na tablet na ścianie (bms-tablet-card): bateria, plan jednym zdaniem, co można teraz włączyć.
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch();
  for (const mobile of [false, true]) {
    const who = mobile ? 'telefon: ' : '';
    const e = await openCard(b, mobile ? { mobile: true, admin: false } : { admin: false });
    const q = (f, a) => e.q(f, a);
    await q(() => {
      __el.style.display = 'none';
      const x = new Date(); x.setHours(23, 0, 0, 0);
      window.__adv = { surplus_kw: 1.8, spare_kwh: 2.0, updated: new Date().toISOString(), items: [
        { id: 'a', name: 'Zmywarka <img src=x onerror="window.__xss=1">', state: 'now', reason: 'ze słońca', from: null },
        { id: 'b', name: 'Pralka', state: 'running', reason: 'pracuje', from: null },
        { id: 'c', name: 'Suszarka', state: 'wait', reason: 'potem tani prąd', from: x.toISOString() }] };
      window.__why = { kind: 'grid', text: 'Ładuję baterię z sieci, bo teraz prąd jest tani — do 80%.', details: [] };
      window.__set = (adv, why, today) => {
        const t0 = new Date().toISOString(), mk = (s, a) => ({ state: s, attributes: a, last_updated: t0, last_changed: t0 });
        __states['sensor.bms_home_advice'] = mk('1', { advice: adv });
        const cur = __states['sensor.bms_plan_view'] || { attributes: {} };
        __states['sensor.bms_plan_view'] = mk('ok', Object.assign({}, cur.attributes, { why, today_text: today }));
        if (window.__w) __w.hass = __mk();
      };
      __set(__adv, __why, 'Ładuję 02:00–04:00 do 80%, sprzedaję 18:00–20:00.');
      const w = document.createElement('bms-tablet-card'); w.setConfig({}); document.getElementById('h').appendChild(w); w.hass = __mk(); window.__w = w;
    });
    await sleep(500);
    const txt = () => q(() => __w.shadowRoot.getElementById('miniBox').textContent.replace(/\s+/g, ' ').trim());
    let t = await txt();
    ok(await q(() => !!customElements.get('bms-tablet-card') && window.customCards.some(c => c.type === 'bms-tablet-card')), who + 'karta zarejestrowana w HA');
    ok(/\d{2}:\d{2}/.test(t), who + 'zegar');
    ok(await q(() => !!__w.shadowRoot.querySelector('.tb-soc svg')), who + 'pierścień baterii');
    ok(/Ładuję baterię z sieci, bo teraz prąd jest tani/.test(t), who + 'co teraz robi EMS');
    ok(/Ładuję 02:00–04:00 do 80%, sprzedaję 18:00–20:00/.test(t), who + 'plan na dziś jednym zdaniem');
    ok(/Zmywarka.*Teraz/.test(t) && /Pralka.*Pracuje/.test(t) && /Suszarka.*od 23:00/.test(t), who + 'trzy urządzenia: teraz, pracuje, od której: ' + t);
    ok(/PV/.test(t) && /Dom/.test(t) && /Sieć/.test(t), who + 'moce');
    ok(await q(() => !window.__xss && !__w.shadowRoot.querySelector('img')), who + 'nazwa urządzenia nie wykonuje kodu');
    ok(await q(() => __w.shadowRoot.getElementById('miniBox').scrollWidth <= window.innerWidth), who + 'nic nie wystaje w poziomie');
    ok(await q(() => __w.shadowRoot.querySelectorAll('input, select, a').length === 0 && __w.shadowRoot.querySelectorAll('button').length === 1), who + 'tylko przycisk pełnego ekranu');
    await q(() => __set(Object.assign({}, __adv, { updated: new Date(Date.now() - 20 * 60000).toISOString(), outage: 'Zapowiedziane wyłączenie jutro 10–14' }), __why, ''));
    await sleep(200); t = await txt();
    ok(/nieaktualne/.test(t) && !/Teraz(?!:)/.test(t.split('włączyć')[1] || ''), who + 'stare dane: bez zielonego „Teraz”: ' + t);
    ok(/Zapowiedziane wyłączenie jutro 10–14/.test(t), who + 'zapowiedziane wyłączenie widoczne');
    await q(() => { Object.keys(__states).forEach((k) => delete __states[k]); __w.hass = __mk(); });
    await sleep(200); t = await txt();
    ok(/Brak danych EMS/.test(t), who + 'brak jakichkolwiek danych: komunikat: ' + t.slice(0, 120));
    await e.page.close().catch(() => {});
  }
  await b.close();
  console.log('TABLETCARD fails=' + fails); process.exit(fails ? 1 : 0);
})();
