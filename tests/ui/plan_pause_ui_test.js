// Kafelek „Ignoruj plan” w zakładce Plan: wybór 4 / 8 / 12 / 24 godz., stan aktywny z godziną końca, „Wznów plan teraz”
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const seed = (pause) => {
  const t0 = new Date().toISOString();
  __states['sensor.bms_plan_view'] = { state: 'pv', attributes: { table: [], pause, generated_at: t0 }, last_updated: t0, last_changed: t0 };
  __el.hass = __mk(); __el.shadowRoot.querySelector('.tab[data-tab="charts"]').click();
};
(async () => {
  const b = await chromium.launch();
  const m = await openCard(b, { mobile: true, admin: true });
  await m.q(() => { window.__sv = []; window.__svc = { 'bms_komp_dec.plan_pause_set': (x) => { window.__sv.push(['set', x.service_data]); return { response: {} }; }, 'bms_komp_dec.plan_pause_clear': (x) => { window.__sv.push(['clear', x.service_data]); return { response: {} }; } }; });
  await m.q(seed, { active: false, options: [4, 8, 12, 24] }); await sleep(1200);
  const g = await m.q(() => { const s = __el.shadowRoot.querySelector('[data-tile="ch-pause"]'); const b = s ? [...s.querySelectorAll('[data-pz-h]')].map(x => x.textContent.trim()) : []; const first = __el.shadowRoot.querySelector('[data-tab-content="charts"] [data-tile]'); return { has: !!s, b, firstTile: first && first.dataset.tile, act: !!(s && s.querySelector('.px-pz-act')) }; });
  ok(g.has, 'jest kafelek „Ignoruj plan” w zakładce Plan');
  ok(g.firstTile === 'ch-pause', 'kafelek jest na górze zakładki Plan: ' + g.firstTile);
  ok(JSON.stringify(g.b) === JSON.stringify(['4 godz.', '8 godz.', '12 godz.', '24 godz.']), 'cztery wybory czasu: ' + JSON.stringify(g.b));
  ok(!g.act, 'bez pauzy: brak ramki „Plan ignorowany do”');
  await m.q(() => __el.shadowRoot.querySelector('[data-pz-h="8"]').click()); await sleep(500);
  const sv = await m.q(() => window.__sv);
  ok(sv.length === 1 && sv[0][0] === 'set' && String(sv[0][1].hours) === '8', 'klik „8 godz.” woła plan_pause_set z hours=8: ' + JSON.stringify(sv));
  const until = new Date(Date.now() + 8 * 3600e3);
  await m.q(seed, { active: true, until: until.getTime() / 1000, until_hm: String(until.getHours()).padStart(2, '0') + ':' + String(until.getMinutes()).padStart(2, '0'), next_day: false, options: [4, 8, 12, 24] }); await sleep(1200);
  const a = await m.q(() => { const s = __el.shadowRoot.querySelector('[data-tile="ch-pause"] .px-pz-act'); return s ? s.textContent.replace(/\s+/g, ' ') : ''; });
  ok(/Plan ignorowany do \d\d:\d\d/.test(a) && /Wznów plan teraz/.test(a) && /Alarmy i zabezpieczenia działają dalej/.test(a), 'aktywna pauza: godzina końca, opis i przycisk wznowienia: ' + a);
  await m.q(() => __el.shadowRoot.querySelector('[data-pz-end]').click()); await sleep(500);
  const sv2 = await m.q(() => window.__sv);
  ok(sv2.length === 2 && sv2[1][0] === 'clear', 'klik „Wznów plan teraz” woła plan_pause_clear: ' + JSON.stringify(sv2));
  const ov = await m.q(() => { const x = __el.shadowRoot.querySelector('[data-tile="ch-pause"]'); return x.scrollWidth <= x.clientWidth + 1; });
  ok(ov, 'telefon: kafelek nie wychodzi poza ekran');
  ok(m.errs.length === 0, 'brak błędów w konsoli: ' + JSON.stringify(m.errs));
  await b.close();
  console.log(fails ? `\n${fails} niepowodzeń` : '\nOK'); process.exit(fails ? 1 : 0);
})();
