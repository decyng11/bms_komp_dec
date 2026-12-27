// Rejestracja kart: w Home Assistant dopiero po starcie jego strony (inaczej „Błąd konfiguracji” przy wczytaniu z pamięci), poza HA od razu.
const path = require('path'); const { chromium } = require('playwright');
const FILE = path.join(__dirname, '../../custom_components/bms_komp_dec/frontend/bms-panel.js');
const CARDS = ['bms-panel-card', 'bms-mini-card', 'bms-tablet-card', 'bms-when-card'];
let bad = 0; const ok = (c, n) => { if (!c) bad++; console.log((c ? 'ok   ' : 'FAIL ') + n); };
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage(); await p.setContent('<home-assistant></home-assistant>'); await p.addScriptTag({ path: FILE });
  const have = () => p.evaluate((c) => c.filter((n) => customElements.get(n)).length, CARDS);
  ok(await have() === 0, 'strona HA jeszcze nie wystartowała: karta czeka');
  // tak robi HA: nowy rejestr zastępuje stary, a swoje elementy zgłasza dalej do przeglądarki
  await p.evaluate(() => { const nat = window.customElements, defs = new Map(); const reg = { define: (n, c) => { defs.set(n, c); if (!nat.get(n)) nat.define(n, c); }, get: (n) => defs.get(n), whenDefined: (n) => nat.whenDefined(n) };
    Object.defineProperty(window, 'customElements', { value: reg, configurable: true }); customElements.define('home-assistant', class extends HTMLElement {}); });
  await p.waitForTimeout(100);
  ok(await have() === 4, 'po starcie HA wszystkie 4 karty są w nowym rejestrze');
  const q = await b.newPage(); await q.setContent('<div></div>'); await q.addScriptTag({ path: FILE });
  ok(await q.evaluate((c) => c.every((n) => customElements.get(n)), CARDS), 'poza HA (wersja samodzielna): od razu');
  ok(await q.evaluate((c) => c.every((n) => window.customCards.some((x) => x.type === n)), CARDS), 'lista „Dodaj kartę” bez zmian');
  await b.close(); console.log(bad ? `${bad} niepowodzeń` : 'wszystko ok'); process.exit(bad ? 1 : 0);
})();
