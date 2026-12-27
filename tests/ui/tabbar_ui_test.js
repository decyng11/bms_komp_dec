// Menu z boku: zwinięte (same ikony), rozwija się po najechaniu (komputer) albo przyciskiem ☰ (telefon), przyklejone, przełącznik „na górze”
const { openCard, chromium } = require('./ui_env');
const { seed, curve } = require('./extras_helpers');
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch();
  for (const mobile of [true, false]) {
    const tag = mobile ? 'telefon: ' : 'komputer: ';
    const e = await openCard(b, { mobile });
    await seed(e, { curve: curve() });
    await e.q(() => __el._navSet('side')); await sleep(400);
    const nav = () => e.q(() => {
      const r = __el.shadowRoot, n = r.getElementById('tabsNav'), app = r.querySelector('.app'), rc = n.getBoundingClientRect();
      return { side: n.classList.contains('side'), open: n.classList.contains('open'), first: app.firstElementChild === n, width: rc.width, left: rc.left, appLeft: app.getBoundingClientRect().left,
        svgs: [...n.querySelectorAll('.tab .ti svg')].length, tabs: n.querySelectorAll('.tab').length, lblOp: getComputedStyle(n.querySelector('.tab[data-tab="charts"] .tl')).opacity,
        pos: getComputedStyle(n).position, sw: document.documentElement.scrollWidth, vw: innerWidth };
    });
    let i = await nav();
    ok(i.side && i.first && i.left - i.appLeft < 30, tag + 'menu z lewej strony ' + JSON.stringify(i));
    ok(i.svgs === i.tabs && i.tabs >= 5, tag + 'każda zakładka ma ikonę SVG: ' + i.svgs + '/' + i.tabs);
    ok(i.pos === 'sticky', tag + 'menu przyklejone (sticky)');
    ok(!i.open && i.width < 75 && i.lblOp === '0', tag + 'na start zwinięte — same ikony (szerokość ' + i.width + ')');
    ok(i.sw <= i.vw, tag + 'bez przewijania w bok');
    // rozwinięcie
    if (mobile) await e.q(() => __el.shadowRoot.querySelector('[data-rail="toggle"]').click());
    else await e.page.mouse.move(i.left + 30, 300);
    await sleep(700);
    i = await nav();
    ok(i.open && i.width > 180 && i.lblOp === '1', tag + (mobile ? '☰' : 'najechanie') + ' rozwija menu z nazwami (szerokość ' + i.width + ')');
    if (mobile) { await e.q(() => __el.shadowRoot.querySelector('.tab[data-tab="charts"]').click()); }
    else { await e.q(() => __el.shadowRoot.querySelector('.tab[data-tab="charts"]').click()); await e.page.mouse.move(700, 300); }
    await sleep(900);
    i = await nav();
    ok(!i.open, tag + (mobile ? 'po wyborze zakładki menu się zwija' : 'po zjechaniu myszą menu się zwija'));
    ok(await e.q(() => __el.shadowRoot.querySelector('.tab[data-tab="charts"]').classList.contains('active')), tag + 'kliknięcie ikony przełącza zakładkę');
    // przyklejenie przy przewijaniu
    const h = await e.q(() => document.documentElement.scrollHeight - innerHeight);
    if (h > 250) {
      await e.q(() => window.scrollTo(0, 250)); await sleep(250);
      const top = await e.q(() => __el.shadowRoot.getElementById('tabsNav').getBoundingClientRect().top);
      ok(top >= 0 && top < 30, tag + 'przy przewinięciu menu zostaje w oknie (top=' + Math.round(top) + ')');
      await e.q(() => window.scrollTo(0, 0));
    }
    // stary przełącznik „na górze” działa, dopóki użytkownik nie wybrał miejsca menu
    await e.q(() => { try { localStorage.removeItem('bms_panel_nav'); } catch (x) {} __el._navMem = null; __states['switch.bms_tabs_top'] = { state: 'on', attributes: {}, last_updated: new Date().toISOString(), last_changed: new Date().toISOString() }; __el.hass = __mk(); });
    await sleep(500);
    const top = await e.q(() => { const r = __el.shadowRoot, n = r.getElementById('tabsNav'); return { side: n.classList.contains('side'), before: n.nextElementSibling && n.nextElementSibling.id, sw: document.documentElement.scrollWidth, vw: innerWidth }; });
    ok(!top.side && top.before === 'priceBar' && top.sw <= top.vw, tag + 'przełącznik „na górze”: pasek nad treścią (' + JSON.stringify(top) + ')');
    await e.q(() => { __states['switch.bms_tabs_top'].state = 'off'; __el.hass = __mk(); }); await sleep(500);
    i = await nav();
    ok(mobile ? !i.side && i.pos === 'sticky' : i.side && i.first, tag + 'wyłączony → układ automatyczny');
    ok(e.errs.length === 0, tag + 'brak błędów JS ' + JSON.stringify(e.errs));
    await e.page.context().close();
  }
  await b.close();
  console.log(fails ? `FAILS ${fails}` : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
