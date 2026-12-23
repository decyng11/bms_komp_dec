// Plan → Pokaż wykresy → „Dzień wstecz”: wybór daty, strzałki, streszczenie i tabela godzin, telefon.
const { chromium, openCard } = require('./ui_env.js');
const { tab } = require('./extras_helpers.js');
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let fails = 0;
const ok = (n, c, d) => { console.log((c ? 'ok   ' : 'FAIL ') + n + (c ? '' : ' ' + JSON.stringify(d))); if (!c) fails++; };
const row = (h, action, label, o) => Object.assign({ h, action, label, import_kwh: 0, export_kwh: 0, pv: 0, load: 1, soc: 50, cost: 0, match: null, soc_plan: null }, o);
const DAYS = {
  '2026-12-20': { date: '2026-12-20', days: ['2026-12-20', '2026-12-22'], totals: { import_kwh: 10, export_kwh: 3, cost: 4.2 }, events: [{ time: '02:00', msg: 'Włączono ładowanie z sieci <img src=x onerror=window.__xss=1>' }],
    rows: [row(2, 'grid', 'Ładuj z sieci', { import_kwh: 12.4, load: 10.6, pv: 11.2, soc: 100 }), row(3, 'grid', 'Ładuj z sieci', { import_kwh: 4 }), row(18, 'sell', 'Sprzedaj z baterii', { export_kwh: 3 }), row(21, 'gridhome', 'Dom z sieci', { import_kwh: 1 })] },
  '2026-12-22': { date: '2026-12-22', days: ['2026-12-20', '2026-12-22'], totals: { import_kwh: 0, export_kwh: 0, cost: 0 }, events: [], rows: [row(12, 'pv', 'Ładuj z PV', { pv: 2 })] },
};

(async () => {
  const browser = await chromium.launch();
  for (const mobile of [false, true]) {
    const who = mobile ? 'telefon: ' : '';
    const e = await openCard(browser, mobile ? { mobile: true } : undefined);
    await e.q((DAYS) => {
      window.__asked = []; window.__svc = window.__svc || {};
      window.__svc['bms_komp_dec.day_history_get'] = (m) => { window.__asked.push(m.service_data.date || null); if (window.__fail) { window.__fail = false; throw new Error('chwilowy błąd'); } return { response: JSON.parse(JSON.stringify(DAYS[m.service_data.date] || DAYS['2026-12-22'])) }; };
    }, DAYS);
    await e.q(() => { window.__fail = true; });
    await tab(e, 'charts');
    await e.q(() => { const p = __el.shadowRoot.querySelector('[data-tab-content="charts"]'); p.setAttribute('data-view', 'charts'); __el._exPlus(); });
    await sleep(600);
    const txt = () => e.q(() => __el.shadowRoot.querySelector('#exDayBox').textContent.replace(/\s+/g, ' ').trim());
    let t = await txt();
    ok(who + 'błąd pobrania widać w sekcji', /chwilowy błąd/.test(t), t);
    await e.q(() => { __el._exPx().day.at -= 61000; __el._exPlus(); });
    await sleep(600); t = await txt();
    ok(who + 'po minucie próbuje ponownie', !/chwilowy błąd/.test(t) && /Ładuj z PV/.test(t), t);
    await e.q(() => { window.__asked.splice(0, window.__asked.length - 1); });
    ok(who + 'domyślnie wczoraj (bez daty w zapytaniu)', (await e.q(() => window.__asked[0])) === null, await e.q(() => window.__asked));
    ok(who + 'pole daty z zakresem', await e.q(() => { const i = __el.shadowRoot.querySelector('#exDayBox input[type=date]'); return i && i.value === '2026-12-22' && i.min === '2026-12-20' && i.max === '2026-12-22'; }), t);
    ok(who + '„dalej” nieaktywne na ostatnim dniu', await e.q(() => __el.shadowRoot.querySelector('#exDayBox [data-daystep="1"]').disabled));
    await e.q(() => __el.shadowRoot.querySelector('#exDayBox [data-daystep="-1"]').click());
    await sleep(400); t = await txt();
    ok(who + 'strzałka wstecz pobiera poprzedni dzień z danymi', (await e.q(() => window.__asked.slice(-1)[0])) === '2026-12-20', await e.q(() => window.__asked));
    ok(who + 'streszczenie: ładowanie i sprzedaż w godzinach', /Ładowanie z sieci: 02:00–04:00/.test(t) && /Sprzedaż: 18:00–19:00/.test(t), t);
    ok(who + 'dom z sieci i sumy', /Dom z sieci: 21:00–22:00/.test(t) && /10,0 kWh/.test(t) && /3,0 kWh/.test(t), t);
    ok(who + 'tabela godzin', await e.q(() => __el.shadowRoot.querySelectorAll('#exDayBox tbody tr:not(.tot)').length === 4));
    ok(who + 'żadna liczba w tabeli nie jest obcięta', await e.q(() => [...__el.shadowRoot.querySelectorAll('#exDayBox tbody td:not(:nth-child(2))')].every((c) => c.scrollWidth <= c.clientWidth + 1)));
    ok(who + 'komendy EMS', /02:00.*Włączono ładowanie z sieci/.test(t), t);
    ok(who + 'nic nie wstrzykuje HTML', await e.q(() => !window.__xss && !__el.shadowRoot.querySelector('#exDayBox img')));
    ok(who + 'mieści się w szerokości', await e.q(() => { const r = __el.shadowRoot.querySelector('#exDayBox'); return r.scrollWidth <= r.clientWidth + 1; }));
    await e.q(() => { const i = __el.shadowRoot.querySelector('#exDayBox input[type=date]'); i.value = '2026-12-22'; i.dispatchEvent(new Event('change', { bubbles: true })); });
    await sleep(400); t = await txt();
    ok(who + 'wybór daty z kalendarza', /Ładuj z PV/.test(t) && /Bez ładowania z sieci i sprzedaży/.test(t), t);
    await e.q(() => __el.shadowRoot.querySelector('[data-tab-content="charts"]').setAttribute('data-view', 'words'));
    ok(who + 'w widoku „słowami” sekcja ukryta', await e.q(() => getComputedStyle(__el.shadowRoot.querySelector('[data-tile="ch-day"]')).display === 'none'));
  }
  await browser.close();
  console.log(fails ? `FAIL ${fails}` : 'PASS'); process.exit(fails ? 1 : 0);
})();
