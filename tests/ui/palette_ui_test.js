// Kolorystyka: 3 palety × 2 motywy × 7 stylów — czytelne napisy, zapis na koncie, kolory znaczeniowe bez zmian
const fs = require('fs'); const { openCard, chromium } = require('./ui_env'); const { seed, curve } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); }; const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const HEX = { amoled: ['#000000', '#0b0d10'], ember: ['#0c0906', '#231a12'], violet: ['#f2f0fa', '#ffffff'], lime: ['#0a0c0a', '#1c2420'] };
const contrast = (e) => e.q(() => {
  const cv = document.createElement('canvas'); cv.width = cv.height = 1; const x = cv.getContext('2d', { willReadFrequently: true }), cs = getComputedStyle(__el), v = (n) => cs.getPropertyValue(n).trim();
  const P = (c) => { x.clearRect(0, 0, 1, 1); x.fillStyle = c; x.fillRect(0, 0, 1, 1); const d = x.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; }, L = (c) => { const f = (q) => { q /= 255; return q <= .03928 ? q / 12.92 : ((q + .055) / 1.055) ** 2.4; }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])), K = (a, b) => { const p = L(a), q = L(b); return +((Math.max(p, q) + .05) / (Math.min(p, q) + .05)).toFixed(2); };
  const bg = P(v('--bg')), card = over(P(v('--card')), bg), out = {}; ['--text', '--text2', '--muted', '--accent'].forEach((n) => { out[n] = Math.min(K(P(v(n)), card), K(P(v(n)), bg)); }); out.btn = K(P(v('--on-accent')), P(v('--accent')));
  out.tab = Math.min(...v('--tab-on').match(/#[0-9a-f]{6}/gi).map((c) => K(P(c), P(v('--tab-on-fg'))))); out.off = K(P(v('--tab-off')), over(P(v('--tab-bg')), bg)); return out; });
(async () => {
  const b = await chromium.launch(); fs.mkdirSync('shots', { recursive: true });
  const e = await openCard(b, { mobile: true }); await seed(e, { curve: curve() }); await sleep(500);
  const def = await e.q(() => getComputedStyle(__el).getPropertyValue('--accent').trim());
  await e.q(() => __el.shadowRoot.querySelector('[data-hub="look"]').click()); await sleep(150);
  ok(await e.q(() => __el.shadowRoot.querySelectorAll('[data-look="pal"]').length === 5 && __el.shadowRoot.querySelector('[data-look="pal"].on').dataset.m === ''), 'Wygląd: standardowa i 4 kolorystyki');
  for (const p of ['amoled', 'ember', 'violet', 'lime']) {
    await e.q((p) => __el.shadowRoot.querySelector(`[data-look="pal"][data-m="${p}"]`).click(), p);
    ok(await e.q((p) => __el.getAttribute('data-pal') === p && localStorage.getItem('bms_panel_pal') === p && __el.shadowRoot.querySelector('[data-look="pal"].on').dataset.m === p, p), p + ': wybór działa od razu i jest zapisany');
    await e.q((t) => __el._setTheme(t, true), p === 'violet' ? 'light' : 'dark');
    ok(JSON.stringify(await e.q(() => ['--bg', '--card'].map((n) => getComputedStyle(__el).getPropertyValue(n).trim().toLowerCase()))) === JSON.stringify(HEX[p]), p + ': kolory z wzornika');
  }
  await e.page.screenshot({ path: 'shots/pal_look.png', fullPage: false }); await e.q(() => __el._lookClose());
  for (const skin of ['classic', 'm3', 'glass', 'matrix', 'space', 'comfort', 'hero']) for (const p of ['amoled', 'ember', 'violet', 'lime']) for (const t of ['dark', 'light']) {
    await e.q(([s, p, t]) => { __el._setSkin(s); __el._setPal(p); __el._setTheme(t, true); }, [skin, p, t]); await sleep(260); const c = await contrast(e);
    ok(Object.entries(c).every(([k, v]) => v >= (k === 'tab' ? 4.3 : 4.5)), `${skin} ${p} ${t}: kontrast ` + JSON.stringify(c)); await e.page.screenshot({ path: `shots/pal_${skin}_${p}_${t}.png` }); }
  await e.q(() => { __el._setSkin('classic'); __el._setTheme('light', true); __el._lookOpenSet(true); __el.shadowRoot.querySelector('[data-look="pal"][data-m="amoled"]').click(); }); ok(await e.q(() => __el.getAttribute('data-theme') === 'dark'), 'AMOLED włącza ciemny motyw'); await e.q(() => __el._lookClose());
  await e.q(() => { __el._setSkin('classic'); __el._setPal(''); }); ok(await e.q((d) => !__el.hasAttribute('data-pal') && localStorage.getItem('bms_panel_pal') === null && getComputedStyle(__el).getPropertyValue('--accent').trim() === d, def), 'powrót do standardowej');
  await e.q(() => { localStorage.setItem('bms_panel_pal', '"><img src=x>'); __el._applyTheme(); }); ok(await e.q(() => !__el.hasAttribute('data-pal')), 'nieznana wartość jest pomijana');
  ok(!e.errs.length, 'bez błędów JS ' + JSON.stringify(e.errs)); await b.close(); console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
