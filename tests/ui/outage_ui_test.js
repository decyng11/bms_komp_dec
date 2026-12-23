// Planowane wyłączenia: baner z pytaniem, podstrona w Ustawieniach, zgoda tylko dla administratora, linia na karcie domowników.
const { chromium, openCard } = require('./ui_env.js');
const { seed, tab, sr } = require('./extras_helpers.js');
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let fails = 0;
const ok = (n, c, d) => { console.log((c ? 'ok   ' : 'FAIL ') + n + (c ? '' : ' ' + JSON.stringify(d))); if (!c) fails++; };
const item = (o) => Object.assign({ id: 'a', key: 'a@x', when: '24.12 10:00–14:00', status: 'ask', uncertain: false, note: '', ready: false, desc: '<img src=x onerror=window.__xss=1>' }, o);
const view = (o) => Object.assign({ enabled: true, operator: 'pge', operator_name: 'PGE Dystrybucja', operator_auto: true, operator_setting: '', operators: [{ key: 'pge', name: 'PGE Dystrybucja' }, { key: 'tauron', name: 'Tauron Dystrybucja' }],
  address: 'Przykładowo, Lipowa 7 (Przykładowo, przykładowy, lubelskie)', address_setting: '', items: [item()], error: '', checked: '2026-12-23T12:00+01:00' }, o);

async function mock(e, start) {
  await e.q((start) => {
    window.__view = start; window.__out = [];
    window.__svc = window.__svc || {};
    const resp = () => ({ response: JSON.parse(JSON.stringify(window.__view)) });
    window.__svc['bms_komp_dec.outage_watch_get'] = () => resp();
    window.__svc['bms_komp_dec.outage_watch_set'] = (m) => { window.__out.push(['set', m.service_data]); if (m.service_data.enabled === true) window.__view.enabled = true; if (m.service_data.enabled === false) { window.__view.enabled = false; window.__view.items = []; } return resp(); };
    window.__svc['bms_komp_dec.outage_decision'] = (m) => { window.__out.push(['decide', m.service_data]); window.__view.items[0].status = m.service_data.approve ? 'yes' : 'no'; return resp(); };
  }, start);
}
const banner = (e) => e.q(() => { const x = __el.shadowRoot.querySelector('#statusBanner'); return x && x.style.display !== 'none' ? x.textContent.replace(/\s+/g, ' ').trim() : ''; });
const clickIn = (e, sel) => e.q((sel) => { const x = __el.shadowRoot.querySelector(sel); if (!x) return false; x.click(); return true; }, sel);
const monitor = (items) => ({ alarms: [], low_soc_active: false, watches: [], outage: items });

(async () => {
  const browser = await chromium.launch();
  // ---------------- administrator: baner i zgoda
  let e = await openCard(browser);
  await mock(e, view({}));
  await seed(e, { monitor: monitor([item()]) });
  await sleep(300);
  ok('baner: termin i pytanie', /24\.12 10:00–14:00/.test(await banner(e)) && /Przygotować baterię/.test(await banner(e)), await banner(e));
  ok('baner: dwa przyciski', await e.q(() => __el.shadowRoot.querySelectorAll('#statusBanner [data-outage]').length === 2));
  await clickIn(e, '#statusBanner [data-outage="yes"]');
  await sleep(300);
  let out = await e.q(() => window.__out);
  ok('„Przygotuj” wysyła zgodę z kluczem', out.length === 1 && out[0][0] === 'decide' && out[0][1].key === 'a@x' && out[0][1].approve === true, out);
  ok('po zgodzie pytanie znika od razu', !/Przygotować baterię\?/.test(await banner(e)) && /zostanie przygotowana|przygotowana/.test(await banner(e)), await banner(e));
  await e.q(() => { window.__el.hass = window.__mk(); });
  await sleep(200);
  ok('stary stan sensora nie przywraca pytania', !/Przygotować baterię\?/.test(await banner(e)), await banner(e));

  // ---------------- podstrona w Ustawieniach
  await tab(e, 'settings');
  ok('Ustawienia: pozycja „Wyłączenia prądu”', !!(await sr(e, '[data-hub="outage"]')));
  await clickIn(e, '[data-hub="outage"]');
  await sleep(500);
  let root = await sr(e, '#outageRoot');
  ok('adres, operator i wyłączenie', /Przykładowo, Lipowa 7/.test(root) && /PGE Dystrybucja/.test(root) && /24\.12 10:00–14:00/.test(root), root);
  ok('opis operatora nie wstrzykuje HTML', await e.q(() => !window.__xss && !__el.shadowRoot.querySelector('#outageRoot img')));
  await e.q(() => { const i = __el.shadowRoot.querySelector('#outageRoot [data-owf="address"]'); i.value = 'Przykładowo, Głębocka 3'; });
  await clickIn(e, '#outageRoot [data-ow="save"]');
  await sleep(300);
  out = await e.q(() => window.__out.filter(x => x[0] === 'set').pop());
  ok('ręczny adres i operator zapisane', out && out[1].address === 'Przykładowo, Głębocka 3' && out[1].operator === '', out);
  await clickIn(e, '#outageRoot [data-ow="off"]');
  await sleep(400);
  root = await sr(e, '#outageRoot');
  ok('wyłączone: wyjaśnienie, co zostanie wysłane, i przycisk „Włącz”', /GUGiK/.test(root) && await e.q(() => !!__el.shadowRoot.querySelector('#outageRoot [data-ow="on"]')), root);
  await clickIn(e, '#outageRoot [data-ow="on"]');
  await sleep(400);
  out = await e.q(() => window.__out.filter(x => x[0] === 'set').pop());
  ok('„Włącz” wysyła enabled', out && out[1].enabled === true, out);
  ok('brak błędów strony', !e.errs.length, e.errs);
  await e.ctx.close();

  // ---------------- domownik (nie-administrator), telefon
  e = await openCard(browser, { admin: false, mobile: true });
  await mock(e, view({}));
  await seed(e, { monitor: monitor([item()]) });
  await sleep(300);
  ok('domownik widzi termin, bez przycisków', /24\.12 10:00–14:00/.test(await banner(e)) && await e.q(() => !__el.shadowRoot.querySelector('#statusBanner [data-outage]')), await banner(e));
  await tab(e, 'settings');
  await clickIn(e, '[data-hub="outage"]');
  await sleep(500);
  ok('domownik: podstrona bez formularza', await e.q(() => !__el.shadowRoot.querySelector('#outageRoot [data-ow]') && !__el.shadowRoot.querySelector('#outageRoot input')), await sr(e, '#outageRoot'));
  ok('telefon: nic nie wystaje w poziomie', await e.q(() => document.documentElement.scrollWidth <= 390), await e.q(() => document.documentElement.scrollWidth));
  ok('brak błędów strony (domownik)', !e.errs.length, e.errs);
  await e.ctx.close();

  // ---------------- karta „Kiedy włączyć?”
  e = await openCard(browser);
  const text = await e.q(async () => {
    window.__states['sensor.bms_home_advice'] = { state: '1', last_updated: new Date().toISOString(), attributes: { advice: { updated: new Date().toISOString(), surplus_kw: 0, spare_kwh: 2, outage: 'Jutro 10:00–14:00 nie będzie prądu (planowane wyłączenie).', items: [{ name: 'Pralka', state: 'now', reason: 'tani prąd' }] } } };
    const el = document.createElement('bms-when-card'); el.setConfig({ type: 'custom:bms-when-card' }); document.body.appendChild(el); el.hass = window.__mk();
    await new Promise(r => setTimeout(r, 500));
    return el.shadowRoot.textContent.replace(/\s+/g, ' ');
  });
  ok('karta domowników pokazuje wyłączenie', /Jutro 10:00–14:00 nie będzie prądu/.test(text) && /Pralka/.test(text), text);
  await e.ctx.close();

  await browser.close();
  console.log(fails ? fails + ' FAIL' : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
