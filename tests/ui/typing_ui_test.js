// Pisanie w polu: nowe odczyty nie zabierają kursora (na telefonie znikała klawiatura i migał panel)
const { openCard, chromium } = require('./ui_env'); const { seed, curve } = require('./extras_helpers');
let fails = 0; const ok = (c, m, x) => { if (!c) { fails++; console.log('FAIL', m, x === undefined ? '' : JSON.stringify(x)); } else console.log('ok  ', m); }; const sleep = (ms) => new Promise(r => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch(), e = await openCard(b, { mobile: true }); await seed(e, { curve: curve() }); await sleep(400);
  const poke = () => e.q(() => { __el.hass = { ...__el._hass, states: { ...__el._hass.states } }; });
  await e.q(() => { window.R = 0; const o = __el._renderInner.bind(__el); __el._renderInner = () => { R++; o(); }; const i = document.createElement('input'); i.id = 'proba'; __el.shadowRoot.querySelector('.header').appendChild(i); i.focus(); });
  await e.page.keyboard.type('12'); await poke(); await poke();
  ok(await e.q(() => R === 0 && __el.shadowRoot.activeElement.id === 'proba' && __el.shadowRoot.activeElement.value === '12'), 'w trakcie pisania panel się nie przebudowuje');
  ok(await e.q(() => __el.hasAttribute('data-typing')), 'menu na dole wie o klawiaturze');
  await e.q(() => __el.shadowRoot.activeElement.blur()); await sleep(500); ok(await e.q(() => R === 1 && !__el.hasAttribute('data-typing')), 'po wyjściu z pola panel nadrabia odświeżenie');
  await e.q(() => { const s = document.createElement('select'); s.id = 'lista'; s.append(new Option('a'), new Option('b')); __el.shadowRoot.querySelector('.header').appendChild(s); s.focus(); }); await poke(); ok(await e.q(() => R === 1), 'otwarta lista nie znika');
  await e.q(() => { const s = __el.shadowRoot.getElementById('lista'); s.dispatchEvent(new Event('change', { bubbles: true })); }); await poke(); ok(await e.q(() => R === 2), 'po wyborze z listy odświeżanie wraca');
  await e.q(() => { const c = document.createElement('input'); c.type = 'checkbox'; __el.shadowRoot.querySelector('.header').appendChild(c); c.focus(); }); await poke(); ok(await e.q(() => R === 3), 'przełącznik nie wstrzymuje odczytów');
  await e.q(() => { __el.shadowRoot.getElementById('proba').focus(); __el._typeAt = Date.now() - 121000; }); await poke(); ok(await e.q(() => R === 4), 'zostawiony kursor wstrzymuje najwyżej 2 minuty');
  ok(!e.errs.length, 'bez błędów JS', e.errs); await b.close(); console.log(fails ? 'FAILS ' + fails : 'ALL OK'); process.exit(fails ? 1 : 0);
})();
