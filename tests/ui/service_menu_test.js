// „Serwis i diagnostyka” nie znika z Ustawień po wczytaniu modułu Diagnostyki i powrocie do panelu (nowa karta na tej samej stronie)
const { openCard, chromium } = require('./ui_env');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), ADMIN = ['diag', 'guard', 'backup', 'cloud'];
(async () => {
  const b = await chromium.launch();
  for (const admin of [true, false]) {
    const e = await openCard(b, { admin, mobile: true }); await sleep(500);
    const hub = () => e.q(() => { const r = __el.shadowRoot; r.querySelector('.tab[data-tab="settings"]').click(); return [...r.querySelectorAll('#setHub .hub-item')].filter((x) => x.style.display !== 'none').map((x) => x.id || x.dataset.hub); });
    const first = await hub(); ok(first.includes('hubDiag') === admin, `na początku: ${first}`);
    if (admin) { await e.q(() => __el.shadowRoot.querySelector('#hubDiag').click()); await sleep(1500); } else { await e.q(() => __el._dgOpen && 0); }
    await e.q(() => { const o = __el, n = document.createElement(o.tagName); n.setConfig(o._config || {}); o.replaceWith(n); window.__el = n; n.hass = window.__mk(); }); await sleep(900);
    const again = await hub(); ok(JSON.stringify(again) === JSON.stringify(first), `po powrocie do panelu to samo menu: ${again}`);
    await e.q(() => { const h = window.__mk(); delete h.user; window.__el.hass = h; }); await sleep(300);
    const noUser = await hub(); ok(JSON.stringify(noUser) === JSON.stringify(first), `odświeżenie bez danych użytkownika: ${noUser}`);
    ok(!e.errs.length, 'brak błędów ' + JSON.stringify(e.errs)); await e.page.context().close();
  }
  console.log(fails ? `FAILS ${fails}` : 'ALL OK'); await b.close(); process.exit(fails ? 1 : 0);
})();
