// Ustawienia → Konto PGE: logowanie z panelu (websocket, nie usługa), stan konta, wybór konta, rozłączenie; dane z PGE w Rachunku
const { openCard, chromium } = require('./ui_env');
const { billHist, seed, tab } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const PASS = 'Tajne-haslo-123!';
const OFF = { connected: false, email: '', accounts: [], account: null, account_id: null, amount: null, due: null, bank_kwh: null, invoices: 0, last_ok: null, next: null, error: '', need_login: false };
const ON = { connected: true, email: 'ja•••@dom.pl', accounts: [{ id: 11, label: 'Polna 1, Przykładowo · konto 5001 · prosument' }], account: 'Polna 1, Przykładowo · konto 5001 · prosument', account_id: 11,
  amount: 99, due: '2026-12-24', bank_kwh: 120, invoices: 2, last_ok: '2026-12-22T12:00+01:00', next: '2026-12-23T12:20+01:00', error: '', need_login: false };
const TWO = Object.assign({}, ON, { accounts: [{ id: 11, label: '<img src=x onerror="window.__xss=1">' }, { id: 12, label: 'Konto 5002' }], account: null, account_id: null, amount: null, due: null, bank_kwh: null, invoices: 0, last_ok: null, next: null });

// podmienia callWS karty: komendy pge_* obsługuje window.__pge (stan i błędy ustawia test)
const fake = (e) => e.q(() => {
  window.__pgeCalls = []; window.__pge = { status: null, fail: {} };
  const orig = window.__mk;
  window.__mk = () => {
    const h = orig(); const base = h.callWS;
    h.callWS = async (m) => {
      if (!String(m.type).startsWith('bms_komp_dec/pge_')) return base(m);
      window.__pgeCalls.push(JSON.parse(JSON.stringify(m)));
      const name = m.type.split('/')[1];
      if (window.__pge.fail[name]) throw { code: 'pge', message: window.__pge.fail[name] };
      return JSON.parse(JSON.stringify((window.__pge.next && window.__pge.next[name]) || window.__pge.status));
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
  await e.q((s) => { window.__pge.status = s; }, OFF);
  const root = (sel) => e.q((sel) => { const x = __el.shadowRoot.querySelector('#pgeRoot ' + sel); return x ? (x.value !== undefined && x.tagName === 'INPUT' ? x.value : x.textContent.replace(/\s+/g, ' ').trim()) : null; }, sel);
  const txt = () => e.q(() => __el.shadowRoot.getElementById('pgeRoot').textContent.replace(/\s+/g, ' '));
  const type = (k, v) => e.q(([k, v]) => { const i = __el.shadowRoot.querySelector('#pgeRoot [data-pgf="' + k + '"]'); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); }, [k, v]);
  const click = async (a) => { await e.q((a) => __el.shadowRoot.querySelector('#pgeRoot [data-pg="' + a + '"]').click(), a); await sleep(300); };
  const calls = (n) => e.q((n) => window.__pgeCalls.filter((c) => c.type === 'bms_komp_dec/' + n), n);

  await tab(e, 'settings');
  const hub = () => e.q(() => { const x = __el.shadowRoot.getElementById('hubPge'); return x ? x.style.display : 'brak'; });
  ok(await hub() === '', 'w Ustawieniach jest „Konto PGE” dla administratora: ' + await hub());
  await e.q(() => __el.shadowRoot.getElementById('hubPge').click()); await sleep(2000);
  let t = await txt();
  ok(/E-mail/.test(t) && /Hasło/.test(t) && /nieoficjaln/i.test(t) && /kopi(i|ach) zapasow/i.test(t), 'formularz z uczciwym opisem: ' + t.slice(0, 160));
  ok(await e.q(() => __el.shadowRoot.querySelector('#pgeRoot [data-pgf="password"]').type) === 'password', 'pole hasła zakryte');
  if (process.env.SHOT_FORM) await (await e.page.$('bms-panel-card')).screenshot({ path: process.env.SHOT_FORM });

  const before = (await calls('pge_status')).length;
  const same = await e.q(async () => { const i = __el.shadowRoot.querySelector('#pgeRoot [data-pgf="email"]'); const real = Date.now; Date.now = () => real() + 120000; __el._exPge(); await new Promise((r) => setTimeout(r, 400)); Date.now = real; return i === __el.shadowRoot.querySelector('#pgeRoot [data-pgf="email"]'); });
  ok(same && (await calls('pge_status')).length === before, 'formularz logowania nie przebudowuje się sam w trakcie pisania');

  await type('email', 'jan@dom.pl'); await type('password', PASS);
  await e.q(() => { const r = __el.shadowRoot.getElementById('pgeRoot'); r.dataset.key = ''; __el._exPge(); });
  ok(await root('[data-pgf="email"]') === 'jan@dom.pl' && await root('[data-pgf="password"]') === PASS, 'wpisane pola przetrwały odświeżenie');

  await e.q(() => { window.__pge.fail.pge_login = 'PGE odrzuciło logowanie — sprawdź e-mail i hasło.'; });
  await click('login');
  t = await txt();
  ok(/PGE odrzuciło logowanie/.test(t) && await root('[data-pgf="password"]') === '' && await root('[data-pgf="email"]') === 'jan@dom.pl', 'błąd: komunikat, hasło wyczyszczone, e-mail zostaje');

  await e.q((s) => { window.__pge.fail = {}; window.__pge.next = { pge_login: s }; }, ON);
  await type('password', PASS);
  await click('login');
  const sent = await calls('pge_login');
  ok(sent.length === 2 && sent[1].email === 'jan@dom.pl' && sent[1].password === PASS, 'logowanie komendą websocket');
  ok(await e.q((p) => !window.__calls.some((c) => JSON.stringify(c).includes(p)) && !__el.shadowRoot.innerHTML.includes(p) && !JSON.stringify(__el._ex.pge).includes(p), PASS), 'hasło nie zostaje w karcie i nie idzie usługą');
  t = await txt();
  ok(/Połączono/.test(t) && /99,00 zł/.test(t) && /24\.12\.2026/.test(t) && /120,00 kWh/.test(t) && /konto 5001/.test(t) && !await e.q(() => !!__el.shadowRoot.querySelector('#pgeRoot [data-pgf="password"]')), 'po zalogowaniu stan konta: ' + t.slice(0, 200));

  await e.q(() => { window.__pge.fail.pge_refresh = 'Dane pobrano przed chwilą — spróbuj za 10 minut'; });
  await click('refresh');
  ok((await calls('pge_refresh')).length === 1 && /za 10 minut/.test(await txt()), '„Pobierz teraz” pokazuje odpowiedź');

  await click('out');
  ok((await calls('pge_disconnect')).length === 0 && /usunięt|usuń/i.test(await txt()), 'rozłączenie wymaga potwierdzenia');
  await e.q((s) => { window.__pge.next = { pge_disconnect: s }; }, OFF);
  await click('outyes');
  ok((await calls('pge_disconnect')).length === 1 && /Zaloguj/.test(await txt()), 'po potwierdzeniu rozłączone');

  await e.q((s) => { window.__pge.fail = {}; window.__pge.next = { pge_login: s, pge_account: Object.assign({}, s, { account_id: 12, account: 'Konto 5002' }) }; }, TWO);
  await type('email', 'jan@dom.pl'); await type('password', PASS); await click('login');
  ok(await e.q(() => __el.shadowRoot.querySelectorAll('#pgeRoot [data-pgf="account"] option').length) === 2 && !await e.q(() => window.__xss), 'wybór konta, nazwy z PGE zacytowane');
  await e.q(() => { const s = __el.shadowRoot.querySelector('#pgeRoot [data-pgf="account"]'); s.value = '12'; s.dispatchEvent(new Event('input', { bubbles: true })); });
  await e.q(() => __el.shadowRoot.querySelector('#pgeRoot [data-pgf="account"]').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })));
  ok(!/Podaj e-mail/.test(await txt()), 'Enter na liście kont nie udaje logowania');
  await click('account');
  const acc = await calls('pge_account');
  ok(acc.length === 1 && acc[0].account_id === 12, 'wybrane konto wysłane jako liczba: ' + JSON.stringify(acc));

  await e.q((s) => { window.__pge.status = s; window.__pge.next = null; __el._ex.pge.at = 0; __el._exPge(); }, Object.assign({}, ON, { need_login: true, error: 'PGE odrzuciło logowanie.' }));
  await sleep(500);
  ok(/PGE odrzuciło logowanie/.test(await txt()) && await e.q(() => !!__el.shadowRoot.querySelector('#pgeRoot [data-pgf="password"]')), 'po odrzuconym logowaniu znów formularz');

  await e.q((s) => { window.__pge.status = s; __el._ex.pge.at = 0; __el._exPge(); }, ON); await sleep(500);
  if (process.env.SHOT) await (await e.page.$('bms-panel-card')).screenshot({ path: process.env.SHOT });

  // Rachunek: kwota, termin i bank z PGE, faktury oznaczone
  await e.q(() => {
    window.__svc = window.__svc || {};
    window.__svc['bms_komp_dec.energybill_get'] = () => ({ response: { ok: false, configured: true, reason: 'brak', cfg: { zones: [], readings: [] },
      pge: { amount: 99, due: '2026-12-24', bank_kwh: 120, fetched: '2026-12-22T12:00+01:00' },
      invoices: [{ from: '2026-10-01', to: '2026-11-30', import_kwh: 410.5, export_kwh: 120, src: 'pge', hours: 0, expected: 1464 }] } });
    window.__states['switch.bms_bill_tab'] = { state: 'on', attributes: {}, last_updated: new Date().toISOString() };
    window.__el.hass = window.__mk();
  });
  await sleep(1200);
  await tab(e, 'bill'); await sleep(2000); await billHist(e);
  const bill = await e.q(() => __el.shadowRoot.getElementById('billRoot').textContent.replace(/\s+/g, ' '));
  ok(/Z konta PGE/.test(bill) && /99,00 zł/.test(bill) && /24\.12\.2026/.test(bill) && /120,00 kWh/.test(bill) && /pobrana z PGE/.test(bill), 'Rachunek pokazuje dane z PGE: ' + bill.slice(0, 300));
  ok(!e.errs.length, 'bez błędów strony: ' + e.errs.join(' | '));
  await e.ctx.close();

  const g = await openCard(b, { admin: false });
  await seed(g, {});
  await tab(g, 'settings');
  ok(await g.q(() => __el.shadowRoot.getElementById('hubPge').style.display) === 'none', 'domownik bez praw administratora nie widzi „Konto PGE”');
  await b.close();
  console.log('PGE-UI fails=' + fails); process.exit(fails ? 1 : 0);
})();
