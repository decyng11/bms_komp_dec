// Menu na dole: automatycznie na telefonie i tablecie, wybór w 🎨 Wygląd, animacje, dopasowanie do szerokości i stylów
const fs = require('fs');
const { openCard, chromium } = require('./ui_env');
const { seed, curve } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const nav = (e) => e.q(() => { const r = __el.shadowRoot, n = r.getElementById('tabsNav'), a = r.querySelector('.app').getBoundingClientRect(), b = n.getBoundingClientRect(), t = [...n.querySelectorAll('.tab')].filter((x) => x.offsetWidth > 0), act = n.querySelector('.tab.active'), p = n.querySelector('.tab-pill').getBoundingClientRect(), ar = act.getBoundingClientRect();
  return { pos: n.dataset.pos, nb: n.dataset.nb, mini: n.classList.contains('mini'), gap: Math.round(innerHeight - b.bottom), w: Math.round(b.width), h: Math.round(b.height), mid: Math.abs((b.left + b.right) / 2 - (a.left + a.right) / 2), n: t.length, minH: Math.min(...t.map((x) => x.offsetHeight)), minW: Math.min(...t.map((x) => x.offsetWidth)),
    cut: t.filter((x) => { const l = x.querySelector('.tls'); return l.scrollWidth > l.clientWidth + 1; }).map((x) => x.textContent), pill: Math.round(Math.abs(p.left - ar.left) + Math.abs(p.right - ar.right)), act: act.dataset.tab, lbl: getComputedStyle(t[0].querySelector('.tls')).opacity, sw: document.documentElement.scrollWidth - innerWidth,
    hit: (() => { const x = r.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!(x && x.closest('#tabsNav')); })() }; });
const go = async (e, t) => { await e.q((t) => __el.shadowRoot.querySelector(`.tab[data-tab="${t}"]`).click(), t); await sleep(750); };
(async () => {
  const b = await chromium.launch();
  fs.mkdirSync('shots', { recursive: true });
  for (const [w, h, nb] of [[320, 640, 's'], [390, 844, 's'], [430, 932, 's'], [820, 1180, 'm']]) {
    const e = await openCard(b, { mobile: true }); await e.page.setViewportSize({ width: w, height: h }); await e.q(() => { document.getElementById('h').style.width = 'auto'; }); await seed(e, { curve: curve() }); await sleep(900);
    const T = w + ' px: ';
    for (const t of ['main', 'charts', 'stats', 'log', 'settings']) {
      await go(e, t); const i = await nav(e);
      ok(i.pos === 'bottom' && i.nb === nb && i.gap >= 0 && i.gap < 40 && i.mid < 2 && i.hit, T + t + ': pasek przy dole, na środku ' + JSON.stringify(i));
      ok(i.act === t && i.pill <= 2, T + t + ': podświetlenie pod wybraną zakładką'); ok(!i.cut.length && i.minH >= 44 && i.minW >= 44 && i.sw <= 0, T + t + ': podpisy całe, pola dotyku min. 44 px, bez przewijania w bok');
    }
    await go(e, 'main'); const H = await e.q(() => document.documentElement.scrollHeight - innerHeight);
    if (H > 300) {
      await e.q(() => scrollTo(0, 200)); await sleep(600); let i = await nav(e); ok(i.mini && i.lbl === '0' && i.w < 280 && i.gap < 40 && i.pill <= 2, T + 'przewijanie w dół zmniejsza pasek ' + JSON.stringify(i));
      await e.q(() => scrollTo(0, 120)); await sleep(600); i = await nav(e); ok(!i.mini && i.lbl === '1', T + 'przewijanie w górę przywraca podpisy');
      await e.q(() => scrollTo(0, 1e6)); await sleep(600);
      ok(await e.q(() => { const n = __el.shadowRoot.getElementById('tabsNav').getBoundingClientRect(); return [...__el.shadowRoot.querySelectorAll('[data-tab-content="main"] > *')].every((x) => !x.offsetHeight || x.getBoundingClientRect().bottom <= n.top + 1); }), T + 'na końcu strony pasek niczego nie zasłania');
      await go(e, 'settings'); ok(!(await nav(e)).mini, T + 'zmiana zakładki przywraca pełny pasek'); }
    ok(!e.errs.length, T + 'bez błędów JS ' + JSON.stringify(e.errs)); await e.page.context().close();
  }
  // wybór w Wyglądzie, zapis, powrót
  {
    const e = await openCard(b, { mobile: true }); await seed(e, { curve: curve() }); await sleep(500);
    await go(e, 'settings'); await e.q(() => __el.shadowRoot.querySelector('[data-hub="look"]').click()); await sleep(200);
    ok(await e.q(() => { const x = [...__el.shadowRoot.querySelectorAll('[data-look="nav"]')]; return x.length === 4 && x.filter((q) => q.classList.contains('on')).map((q) => q.dataset.m).join() === 'auto'; }), 'Ustawienia → Wygląd: 4 miejsca menu, domyślnie automatycznie');
    await e.page.screenshot({ path: 'shots/nav_look.png' });
    for (const [m, pos] of [['side', 'side'], ['top', 'top'], ['bottom', 'bottom'], ['auto', 'bottom']]) {
      await e.q((m) => __el.shadowRoot.querySelector(`[data-look="nav"][data-m="${m}"]`).click(), m); await sleep(450);
      const q = await e.q(() => { const r = __el.shadowRoot, n = r.getElementById('tabsNav'); return { pos: n.dataset.pos, on: r.querySelector('[data-look="nav"].on').dataset.m, open: !r.getElementById('lookOv').hidden, sw: document.documentElement.scrollWidth - innerWidth, pill: n.classList.contains('pill-on') }; });
      ok(q.pos === pos && q.on === m && q.open && q.sw <= 0 && q.pill === (pos !== 'top'), `wybór „${m}” działa od razu ` + JSON.stringify(q)); }
    await e.q(() => { __states['switch.bms_tabs_top'] = { state: 'on', attributes: {}, last_updated: new Date().toISOString(), last_changed: new Date().toISOString() }; __el.hass = __mk(); }); await sleep(300);
    ok((await nav(e)).pos === 'bottom', 'wybór użytkownika ważniejszy niż stary przełącznik „na górze”');
    ok(!e.errs.length, 'wybór: bez błędów JS ' + JSON.stringify(e.errs)); await e.page.context().close();
  }
  // komputer
  {
    const e = await openCard(b, {}); await seed(e, { curve: curve() }); await sleep(600); ok((await nav(e)).pos === 'side', 'komputer automatycznie: menu z boku');
    await e.q(() => __el._navSet('bottom')); await sleep(600); let i = await nav(e); ok(i.pos === 'bottom' && i.nb === 'l' && i.gap < 40 && i.lbl === '0' && i.w <= 330 && i.pill <= 2, 'komputer, na dole: mały pasek z ikonami ' + JSON.stringify(i)); await e.page.screenshot({ path: 'shots/nav_pc.png' });
    await e.page.setViewportSize({ width: 700, height: 800 }); await e.q(() => { document.getElementById('h').style.width = 'auto'; __el._navSet('auto'); }); await sleep(500); ok((await nav(e)).pos === 'bottom', 'zwężenie okna: menu schodzi na dół');
    await e.page.setViewportSize({ width: 1200, height: 800 }); await sleep(600); ok((await nav(e)).pos === 'side', 'rozszerzenie okna: menu wraca na bok'); 
    ok(!e.errs.length, 'komputer: bez błędów JS ' + JSON.stringify(e.errs)); await e.page.context().close();
  }
  for (const skin of ['classic', 'm3', 'glass', 'matrix', 'space', 'comfort', 'hero']) for (const th of ['dark', 'light']) {
    const e = await openCard(b, { mobile: true }); await e.q(([s, t]) => { __el._setSkin(s); __el._setTheme(t, true); }, [skin, th]); await seed(e, { curve: curve() }); await sleep(700); ok(await e.q((t) => __el.getAttribute('data-theme') === t, th), `styl ${skin}: motyw ${th}`); const i = await nav(e);
    // kontrast liczony na złożonym tle (kolor paska + podkład), nad białą i nad czarną treścią
    const c = await e.q(() => { const n = __el.shadowRoot.getElementById('tabsNav'), cs = getComputedStyle(n), P = (x) => { const m = x.match(/[\d.]+/g).map(Number); return [m[0], m[1], m[2], m.length > 3 ? m[3] : 1]; };
      const over = (a, b) => [0, 1, 2].map((q) => a[q] * a[3] + b[q] * (1 - a[3])), lum = (x) => { const f = (v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(x[0]) + .7152 * f(x[1]) + .0722 * f(x[2]); };
      const un = P((cs.backgroundImage.match(/rgba?\([^)]*\)/) || ['rgba(0,0,0,0)'])[0]), bg = P(cs.backgroundColor), t = lum(P(getComputedStyle(n.querySelector('.tab[data-tab="log"]')).color));
      return Math.min(...[[0, 0, 0], [255, 255, 255]].map((u) => { const l = lum(over(un, over(bg, u))); return +((Math.max(l, t) + .05) / (Math.min(l, t) + .05)).toFixed(1); })); });
    ok(i.pos === 'bottom' && i.gap >= 0 && i.gap < 40 && !i.cut.length && i.pill <= 2 && c >= 4.5 && !e.errs.length, `styl ${skin} ${th}: pasek czytelny ` + JSON.stringify([i, c, e.errs]));
    await e.page.screenshot({ path: `shots/nav_${skin}_${th}.png` }); await e.page.context().close(); }
  await b.close();
  console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
