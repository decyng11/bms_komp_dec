// Ustawienia → Pytania głosowe: przykłady, włącznik tylko dla administratora, błąd zapisu widoczny.
const { chromium, openCard } = require('./ui_env.js');
const { seed, tab, sr } = require('./extras_helpers.js');
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let fails = 0;
const ok = (n, c, d) => { console.log((c ? 'ok   ' : 'FAIL ') + n + (c ? '' : ' ' + JSON.stringify(d))); if (!c) fails++; };
const monitor = (voice) => ({ alarms: [], low_soc_active: false, watches: [], voice });
const box = (e) => e.q(() => { const x = __el.shadowRoot.querySelector('#voiceRoot'); return x ? x.textContent.replace(/\s+/g, ' ').trim() : ''; });

(async () => {
  const browser = await chromium.launch();
  let e = await openCard(browser);
  await e.q(() => { window.__out = []; window.__svc = window.__svc || {}; window.__svc['bms_komp_dec.voice_set'] = (m) => { window.__out.push(m.service_data); return { response: m.service_data.enabled ? { enabled: true, error: '' } : { enabled: false, error: '' } }; }; });
  await seed(e, { monitor: monitor({ enabled: false, error: '' }) });
  await tab(e, 'settings');
  ok('Ustawienia: pozycja „Pytania głosowe”', !!(await sr(e, '[data-hub="voice"]')));
  await e.q(() => __el.shadowRoot.querySelector('[data-hub="voice"]').click());
  await sleep(500);
  let t = await box(e);
  ok('przykłady i informacja, że nic nie steruje', /ile mam w baterii/.test(t) && /czy mogę włączyć pralkę/.test(t) && /niczym nie steruje/.test(t) && /Wyłączone/.test(t), t);
  const styled = await e.q(() => getComputedStyle(__el.shadowRoot.querySelector('#voiceRoot [data-voice]')).borderTopStyle);
  ok('przycisk w stylu panelu (nie surowy przeglądarki)', styled !== 'outset', styled);
  await e.q(() => __el.shadowRoot.querySelector('#voiceRoot [data-voice]').click());
  await sleep(300);
  t = await box(e);
  const out = await e.q(() => window.__out);
  ok('„Włącz” wysyła voice_set i pokazuje stan', out.length === 1 && out[0].enabled === true && /Włączone/.test(t) && /Wyłącz/.test(t), { out, t });
  await e.q(() => { window.__el.hass = window.__mk(); });
  await sleep(200);
  ok('stary stan sensora nie cofa widoku', /Włączone/.test(await box(e)), await box(e));
  await e.q(() => { const st = window.__states['sensor.bms_monitor_status']; st.attributes = Object.assign({}, st.attributes, { voice: { enabled: false, error: 'Plik już istnieje <b>x</b>' } }); st.last_updated = new Date().toISOString(); __el.hass = __mk(); __el._exRender(); });
  await sleep(300);
  t = await box(e);
  ok('błąd z integracji widoczny i bez wstrzyknięcia HTML', /Plik już istnieje <b>x<\/b>/.test(t) && !(await e.q(() => !!__el.shadowRoot.querySelector('#voiceRoot b b'))), t);
  ok('brak błędów strony', e.errs.length === 0, e.errs);
  await e.ctx.close();

  e = await openCard(browser, { admin: false, mobile: true });
  await seed(e, { monitor: monitor({ enabled: true, error: '' }) });
  await tab(e, 'settings');
  await e.q(() => __el.shadowRoot.querySelector('[data-hub="voice"]').click());
  await sleep(500);
  ok('domownik widzi przykłady, bez włącznika', /ile mam w baterii/.test(await box(e)) && !(await e.q(() => !!__el.shadowRoot.querySelector('#voiceRoot [data-voice]'))), await box(e));
  ok('telefon: bez przewijania w bok', await e.q(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  ok('brak błędów strony (domownik)', e.errs.length === 0, e.errs);
  await browser.close();
  console.log(fails ? `FAILS ${fails}` : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
