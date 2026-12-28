// Ustawienia → Licznik operatora (Tauron, Enea): logowanie websocketem, wybór licznika, stan; porównanie i Pstryk w Rachunku
const { openCard, chromium } = require('./ui_env');
const { billHist, seed, tab } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const PASS = 'Tajne-haslo-123!';
const OFF = { connected: false, provider: null, user: '', meters: [], meter_id: null, meter: null, tariff: '', days: 0, last_day: null, last_ok: null, next: null, busy: false, error: '', need_login: false };
const M = [{ id: '111_1', label: '<img src=x onerror="window.__xss=1">' }, { id: '222_1', label: '590322400000000002 - Sklep' }];
const TWO = Object.assign({}, OFF, { connected: true, provider: 'tauron', user: 'ja•••@dom.pl', meters: M });
const ON = Object.assign({}, TWO, { meter_id: '222_1', meter: '590322400000000002 - Sklep', tariff: 'G12w', days: 35, last_day: '2026-12-20', last_ok: '2026-12-22T07:30+01:00', next: '2026-12-23T08:10+01:00' });
const BILL = { ok: false, configured: true, reason: 'brak', cfg: { zones: [], readings: [] }, invoices: [], pge: null,
  osd: { provider: 'Tauron', tariff: 'G12w', last_day: '2026-12-20', fetched: '2026-12-22T07:30+01:00', periods: [
    { start: '2026-12-01', end: '2027-01-01', meter_days: 20, days: 18, imp_meter: 100, imp_ems: 104.5, imp_diff: 4.5, imp_pct: 4.5, exp_meter: 50, exp_ems: 48, exp_diff: -2, exp_pct: -4, bal_imp: 90, bal_exp: 40 },
    { start: '2026-11-01', end: '2026-12-01', meter_days: 17, days: 0, imp_meter: null, imp_ems: null, imp_diff: null, imp_pct: null, exp_meter: null, exp_ems: null, exp_diff: null, exp_pct: null, bal_imp: null, bal_exp: null }] },
  pstryk: { source: 'Pstryk Energy', today: { bought_kwh: 8.4, sold_kwh: 4.1, cost: 5.25, revenue: 1.75, balance: -3.5 }, month: { bought_kwh: 90, sold_kwh: null, cost: 60, revenue: null, balance: null } } };

const fake = (e) => e.q(() => {
  window.__osdCalls = []; window.__osd = { status: null, fail: {} };
  const orig = window.__mk;
  window.__mk = () => {
    const h = orig(); const base = h.callWS;
    h.callWS = async (m) => {
      if (!String(m.type).startsWith('bms_komp_dec/osd_')) return base(m);
      window.__osdCalls.push(JSON.parse(JSON.stringify(m)));
      const name = m.type.split('/')[1];
      if (window.__osd.fail[name]) throw { code: 'account', message: window.__osd.fail[name] };
      return JSON.parse(JSON.stringify((window.__osd.next && window.__osd.next[name]) || window.__osd.status));
    };
    return h;
  };
  window.__el.hass = window.__mk();
});

(async () => {
  const b = await chromium.launch();
  const e = await openCard(b, { mobile: true });
  await seed(e, {});
  await fake(e);
  await e.q((s) => { window.__osd.status = s; }, OFF);
  const val = (k) => e.q((k) => { const i = __el.shadowRoot.querySelector('#osdRoot [data-osf="' + k + '"]'); return i ? i.value : null; }, k);
  const txt = () => e.q(() => __el.shadowRoot.getElementById('osdRoot').textContent.replace(/\s+/g, ' '));
  const type = (k, v) => e.q(([k, v]) => { const i = __el.shadowRoot.querySelector('#osdRoot [data-osf="' + k + '"]'); i.value = v; i.dispatchEvent(new Event(i.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true })); }, [k, v]);
  const click = async (a) => { await e.q((a) => __el.shadowRoot.querySelector('#osdRoot [data-os="' + a + '"]').click(), a); await sleep(300); };
  const calls = (n) => e.q((n) => window.__osdCalls.filter((c) => c.type === 'bms_komp_dec/' + n), n);

  await tab(e, 'settings');
  ok(await e.q(() => { const x = __el.shadowRoot.getElementById('hubPge'); return x ? x.style.display : 'brak'; }) === '', 'w Ustawieniach jest „Konto PGE i licznik operatora” dla administratora');
  await e.q(() => __el.shadowRoot.getElementById('hubPge').click()); await sleep(2000);
  let t = await txt();
  ok(/Tauron/.test(t) && /Enea/.test(t) && !/Stoen/.test(t) && /nieoficjaln/i.test(t) && /kopi(i|ach) zapasow/i.test(t), 'formularz z wyborem operatora i uczciwym opisem: ' + t.slice(0, 200));
  ok(await e.q(() => __el.shadowRoot.querySelector('#osdRoot [data-osf="password"]').type) === 'password', 'pole hasła zakryte');

  await type('provider', 'enea'); await type('user', 'jan@dom.pl'); await type('password', PASS);
  await e.q(() => { const r = __el.shadowRoot.getElementById('osdRoot'); r.dataset.key = ''; __el._exOsd(); });
  ok(await val('provider') === 'enea' && await val('user') === 'jan@dom.pl' && await val('password') === PASS, 'wybór i pola przetrwały odświeżenie');

  await e.q(() => { window.__osd.fail.osd_login = 'Enea odrzucił logowanie — sprawdź login i hasło.'; });
  await click('login');
  t = await txt();
  ok(/odrzucił logowanie/.test(t) && await val('password') === '' && await val('user') === 'jan@dom.pl', 'błąd: komunikat, hasło wyczyszczone, login zostaje');

  await e.q((s) => { window.__osd.fail = {}; window.__osd.next = { osd_login: s }; }, TWO);
  await type('provider', 'tauron'); await type('password', PASS); await click('login');
  const sent = await calls('osd_login');
  ok(sent.length === 2 && sent[1].provider === 'tauron' && sent[1].user === 'jan@dom.pl' && sent[1].password === PASS, 'logowanie komendą websocket: ' + sent.length);
  ok(await e.q((p) => !window.__calls.some((c) => JSON.stringify(c).includes(p)) && !__el.shadowRoot.innerHTML.includes(p) && !JSON.stringify(__el._ex.osd).includes(p), PASS), 'hasło nie zostaje w karcie i nie idzie usługą');
  ok(await e.q(() => __el.shadowRoot.querySelectorAll('#osdRoot [data-osf="meter"] option').length) === 2 && !await e.q(() => window.__xss), 'wybór licznika, nazwy zacytowane');
  await type('meter', '222_1');
  await e.q((s) => { window.__osd.next = { osd_meter: s }; }, Object.assign({}, ON, { busy: true, days: 0, last_day: null, last_ok: null }));
  await click('meter');
  ok((await calls('osd_meter'))[0].meter_id === '222_1' && /Pobieram dane/.test(await txt()), 'wybrany licznik; widać, że trwa pobieranie');

  await e.q((s) => { window.__osd.status = s; window.__osd.next = null; __el._ex.osd.at = Date.now() - 8000; __el._exOsd(); }, ON); await sleep(500);
  t = await txt();
  ok(/Połączono/.test(t) && /Sklep/.test(t) && /G12w/.test(t) && /20\.12\.2026/.test(t) && !/Pobieram dane/.test(t), 'w trakcie pobierania odświeża się sam: ' + t.slice(0, 200));
  if (process.env.SHOT) await (await e.page.$('bms-panel-card')).screenshot({ path: process.env.SHOT });

  await e.q(() => { window.__osd.fail.osd_refresh = 'Dane pobrano przed chwilą — spróbuj za 10 minut'; });
  await click('refresh');
  ok((await calls('osd_refresh')).length === 1 && /za 10 minut/.test(await txt()), '„Pobierz teraz” pokazuje odpowiedź');
  await click('out');
  ok((await calls('osd_disconnect')).length === 0 && /usunięt|usuń/i.test(await txt()), 'rozłączenie wymaga potwierdzenia');
  await e.q((s) => { window.__osd.fail = {}; window.__osd.next = { osd_disconnect: s }; }, OFF);
  await click('outyes');
  ok((await calls('osd_disconnect')).length === 1 && /Zaloguj/.test(await txt()), 'po potwierdzeniu rozłączone');

  await e.q((bill) => {
    window.__svc = window.__svc || {};
    window.__svc['bms_komp_dec.energybill_get'] = () => ({ response: bill });
    window.__states['switch.bms_bill_tab'] = { state: 'on', attributes: {}, last_updated: new Date().toISOString() };
    window.__el.hass = window.__mk();
  }, BILL);
  await sleep(1200);
  await tab(e, 'bill'); await sleep(2000); await billHist(e);
  t = await e.q(() => __el.shadowRoot.getElementById('billRoot').textContent.replace(/\s+/g, ' '));
  ok(/Licznik operatora \(Tauron\)/.test(t) && /01\.12\.2026/.test(t) && /31\.12\.2026/.test(t) && /100,00 kWh/.test(t) && /104,50 kWh/.test(t) && /\+4,50 kWh \(\+4,5%\)/.test(t) && /−2,00 kWh \(−4,0%\)/.test(t), 'Rachunek: licznik obok EMS z różnicą: ' + t.slice(0, 400));
  ok(/18 z 20/.test(t) && /90,00 kWh/.test(t) && /nic do porównania/.test(t), 'ile dób porównano, po bilansowaniu, pusty okres');
  ok(/Pstryk \(z integracji Pstryk Energy\)/.test(t) && /8,40 kWh/.test(t) && /5,25 zł/.test(t) && /−3,50 zł/.test(t) && /90,00 kWh/.test(t) && !/null|NaN|undefined/.test(t), 'Rachunek: Pstryk bez pustych wartości');
  if (process.env.SHOT_BILL) await (await e.page.$('bms-panel-card')).screenshot({ path: process.env.SHOT_BILL });
  ok(!e.errs.length, 'bez błędów strony: ' + e.errs.join(' | '));
  await e.ctx.close();

  const g = await openCard(b, { admin: false });
  await seed(g, {});
  await tab(g, 'settings');
  ok(await g.q(() => __el.shadowRoot.getElementById('hubPge').style.display) === 'none', 'domownik bez praw administratora nie widzi „Licznika operatora”');
  await b.close();
  console.log('OSD-UI fails=' + fails); process.exit(fails ? 1 : 0);
})();
