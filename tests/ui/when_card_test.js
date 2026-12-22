// Mini karta „Kiedy włączyć?” (bms-when-card): podpowiedzi dla domowników, bez przycisków
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, { mobile: true, admin: false });
  const q = (f, a) => e.q(f, a);
  await q(() => {
    __el.style.display = 'none';
    const at = (d, h) => { const x = new Date(); x.setDate(x.getDate() + d); x.setHours(h, 0, 0, 0); return x.toISOString(); };
    window.__adv = { surplus_kw: 1.8, spare_kwh: 2.0, cheap_now: false, plan: true, updated: new Date().toISOString(), items: [
      { id: 'a', name: 'Zmywarka <img src=x onerror="window.__xss=1">', state: 'now', source: 'pv', reason: 'ze słońca', from: null },
      { id: 'b', name: 'Pralka', state: 'running', source: null, reason: 'pracuje', from: null },
      { id: 'c', name: 'Suszarka', state: 'wait', source: 'cheap', reason: 'za mało zapasu w baterii, potem tani prąd', from: at(0, 23) },
      { id: 'd', name: 'Druga', state: 'wait', source: 'cheap', reason: 'x', from: at(1, 13) },
      { id: 'e', name: 'Trzecia', state: 'wait', source: null, reason: 'brak planu EMS', from: null }] };
    window.__put = (adv) => { const t0 = new Date().toISOString(); __states['sensor.bms_home_advice'] = { state: '1', attributes: { advice: adv }, last_updated: t0, last_changed: t0 }; if (window.__w) __w.hass = __mk(); };
    __put(__adv);
    const w = document.createElement('bms-when-card'); w.setConfig({}); document.getElementById('h').appendChild(w); w.hass = __mk(); window.__w = w;
  });
  await sleep(400);
  const txt = () => q(() => __w.shadowRoot.getElementById('miniBox').textContent.replace(/\s+/g, ' ').trim());
  let t = await txt();
  ok(await q(() => !!customElements.get('bms-when-card') && window.customCards.some(c => c.type === 'bms-when-card')), 'karta zarejestrowana w HA');
  ok(/Kiedy włączyć\?/.test(t) && /słońce \+1,8 kW · bateria 2,0 kWh/.test(t), 'nagłówek i stan: ' + t.slice(0, 80));
  ok(/ze słońca ?Teraz/.test(t), 'można teraz, z powodem');
  ok(/pracuje ?Pracuje/i.test(t), 'pracujące urządzenie');
  ok(/od 23:00/.test(t) && /jutro 13:00/.test(t) && /brak planu EMS ?Poczekaj/.test(t), 'godziny oczekiwania: dziś, jutro, bez godziny');
  ok(await q(() => __w.shadowRoot.querySelectorAll('button, input, select, a').length === 0), 'żadnych przycisków');
  ok(await q(() => !window.__xss), 'nazwa urządzenia nie wykonuje kodu');
  ok(await q(() => __w.shadowRoot.querySelector('.when-row').getBoundingClientRect().width <= window.innerWidth), 'mieści się na telefonie');
  await q(() => __put(Object.assign({}, __adv, { updated: new Date(Date.now() - 20 * 60000).toISOString(), surplus_kw: 0 })));
  await sleep(200); t = await txt();
  ok(/nieaktualne/.test(t) && !/ ?Teraz/.test(t), 'stare dane: ostrzeżenie zamiast „Teraz”: ' + t);
  await q(() => __put(null)); await sleep(200); t = await txt();
  ok(/Brak danych/.test(t), 'brak danych: komunikat');
  await b.close();
  console.log('WHENCARD fails=' + fails); process.exit(fails ? 1 : 0);
})();
