/**
 * DecSpec EMS — moduł „Więcej”: kopia systemu, strażnik falownika (zmiany poza EMS, czarna skrzynka), słońce i chmury, rekordy.
 * Ładowany na żądanie przez bms-panel.js (kontrakt modułu: 1). Nie dodawaj tego pliku do zasobów dashboardu ręcznie.
 * Dane i wszystkie decyzje liczy integracja (usługi backup_*, inverter_watch_*, blackbox_*, solar_sense_*, records_get).
 */
(function () {
  'use strict';
  const install = function (BmsPanel, shared) {
    void shared;
    const CLOUD = 'https://decspec.eu';          // serwer właściciela systemu; inny można wpisać pod „Inny serwer”
    const esc = (v) => String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const num = (v) => { const n = Number(v); return v === null || v === undefined || v === '' || !isFinite(n) ? null : n; };
    const nf = (v, d) => (num(v) === null ? '—' : Number(v).toLocaleString('pl-PL', { minimumFractionDigits: d, maximumFractionDigits: d }));
    const pad = (n) => String(n).padStart(2, '0');
    const when = (ts) => { const d = new Date(ts * 1000); return `${pad(d.getDate())}.${pad(d.getMonth() + 1)} ${pad(d.getHours())}:${pad(d.getMinutes())}`; };
    const hm = (ts) => { const d = new Date(ts * 1000); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
    const day = (k) => { const m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(String(k || '')); return m ? `${Number(m[3])}.${m[2]}.${m[1]}` : ''; };
    const plural = (n, a, b, c) => (n === 1 ? a : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? b : c));
    const errText = (e) => String((e && (e.message || e.code)) || e || 'nieznany błąd').slice(0, 240);
    const btn = (act, label, main, dis, data) => `<button type="button" class="btn mo-btn${main ? ' mo-main' : ''}" data-mo="${act}"${data || ''}${dis ? ' disabled' : ''}>${label}</button>`;
    const check = (group, key, on, name, desc, dis) => `<label class="mo-check"><input type="checkbox" data-mo-${group}="${esc(key)}"${on ? ' checked' : ''}${dis ? ' disabled' : ''}><span><b>${esc(name)}</b>${desc ? `<small>${esc(desc)}</small>` : ''}</span></label>`;

    const CSS = `
      .mo-card { background:var(--card); border-radius:var(--mo-r, 20px); padding:16px; margin-bottom:12px; }
      .mo-card h3 { margin:0 0 6px; font-size:16px; font-weight:700; }
      .mo-card p { margin:0 0 10px; font-size:13px; line-height:1.5; color:var(--text2); overflow-wrap:anywhere; }
      .mo-check { display:flex; gap:12px; align-items:flex-start; padding:10px 0; border-top:1px solid var(--line); cursor:pointer; min-height:24px; }
      .mo-check input { flex:none; width:20px; height:20px; margin:1px 0 0; accent-color:var(--accent); }
      .mo-check span { min-width:0; } .mo-check b { font-size:14px; font-weight:600; }
      .mo-check small { display:block; font-size:12px; line-height:1.4; color:var(--muted); margin-top:2px; overflow-wrap:anywhere; }
      .mo-acts { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center; }
      .mo-btn { padding:10px 16px; min-height:44px; background:var(--surface); border:1px solid var(--line); color:var(--text); box-shadow:none; } .mo-btn[disabled] { opacity:.5; }
      .mo-btn.mo-main { background:var(--mo-main, #ffb52e); color:#1c1300; font-weight:700; border-color:transparent; }
      .mo-msg { margin-top:10px; padding:10px 12px; border-radius:12px; background:var(--surface); font-size:13px; line-height:1.5; overflow-wrap:anywhere; }
      .mo-msg.bad { color:var(--red); } .mo-msg.ok { color:var(--green); }
      .mo-row { display:flex; justify-content:space-between; gap:12px; align-items:center; padding:9px 0; border-top:1px solid var(--line); font-size:13px; }
      .mo-row > div { min-width:0; overflow-wrap:anywhere; } .mo-row small { display:block; color:var(--muted); font-size:12px; margin-top:2px; }
      .mo-row .r { text-align:right; flex:none; max-width:55%; font-variant-numeric:tabular-nums; }
      .mo-field { display:block; margin:0 0 12px; } .mo-field span { display:block; font-size:12px; color:var(--muted); margin-bottom:4px; }
      .mo-field input { width:100%; box-sizing:border-box; min-height:44px; padding:10px 12px; border-radius:12px; border:1px solid var(--line); background:var(--input-bg, var(--surface)); color:var(--text); font:inherit; font-size:16px; } a.mo-btn { display:inline-flex; align-items:center; text-decoration:none; }
      .mo-ico { flex:none; display:flex; gap:6px; } .mo-ico .mo-btn { padding:8px 12px; }
      .mo-now { display:grid; grid-template-columns:repeat(9, minmax(0, 1fr)); gap:4px; height:150px; margin-top:12px; }
      .mo-now > div { display:flex; flex-direction:column; justify-content:flex-end; align-items:center; min-width:0; }
      .mo-now i { display:block; width:100%; border-radius:6px 6px 2px 2px; background:var(--orange); min-height:3px; transition:height .5s ease; }
      .mo-now b { font-size:11px; font-weight:600; margin-bottom:3px; font-variant-numeric:tabular-nums; } .mo-now small { font-size:10px; color:var(--muted); margin-top:4px; }
      .mo-sky { display:grid; grid-template-columns:repeat(11, 1fr); gap:2px; margin-top:6px; } .mo-sky i { height:16px; border-radius:4px; }
      .mo-axis { display:flex; justify-content:space-between; font-size:11px; color:var(--muted); margin-top:4px; }
      .mo-h { font-size:17px; font-weight:700; line-height:1.35; } .mo-sub { font-size:14px; font-weight:700; margin:18px 0 6px; } .mo-p { margin:0 0 4px; font-size:13px; line-height:1.5; color:var(--text2); }
      .mo-hrs > div { display:grid; grid-template-columns:44px 1fr 72px; gap:10px; align-items:center; padding:4px 0; font-size:13px; font-variant-numeric:tabular-nums; } .mo-hrs .t { display:flex; gap:2px; height:14px; border-radius:7px; overflow:hidden; background:var(--surface); } .mo-hrs .t i { display:block; height:100%; } .mo-hrs b { text-align:right; font-size:12.5px; }
      .mo-map { width:100%; height:auto; display:block; margin-top:8px; }
      .mo-leg { display:flex; flex-wrap:wrap; gap:6px 14px; font-size:12px; color:var(--muted); margin-top:8px; } .mo-leg i { display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:6px; vertical-align:-2px; }
      .mo-recs { display:grid; grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); gap:10px; }
      .mo-rec { background:var(--surface); border-radius:14px; padding:12px; min-width:0; } .mo-rec .l { font-size:12px; color:var(--muted); line-height:1.3; } .mo-rec .v { font-size:22px; font-weight:700; margin-top:4px; font-variant-numeric:tabular-nums; } .mo-rec .d { font-size:12px; color:var(--muted); margin-top:2px; }
      @media (max-width:420px) { .mo-now b { font-size:10px; } .mo-now { gap:3px; } }
    `;

    Object.assign(BmsPanel.prototype, {
      _moS() {
        if (!this._mo) this._mo = { info: null, make: null, file: null, plan: null, pick: null, msg: null, busy: '', d: {}, at: {}, err: {}, load: {} };
        return this._mo;
      },
      _moCss() {
        const r = this.shadowRoot; if (!r || r.getElementById('moStyle')) return;
        const s = document.createElement('style'); s.id = 'moStyle'; s.textContent = CSS; r.appendChild(s);
      },
      async _moCall(service, data) {
        const r = await this._hass.callWS({ type: 'call_service', domain: 'bms_komp_dec', service, service_data: data || {}, return_response: true });
        return r && r.response !== undefined ? r.response : r;
      },
      // odczyt z pamięcią na `ttl` ms; po wczytaniu przerysowuje widoczne fragmenty
      _moGet(name, service, ttl) {
        const s = this._moS();
        if (!s.load[name] && Date.now() - (s.at[name] || 0) > ttl) {
          s.load[name] = true;
          this._moCall(service).then((d) => { s.d[name] = d; s.err[name] = ''; }, (e) => { s.err[name] = errText(e); })
            .finally(() => { s.load[name] = false; s.at[name] = Date.now(); this._safe(() => this._moRender()); });
        }
        return s.d[name] || null;
      },
      _moPaint(id, html, key) {
        const el = this._el(id); if (!el) return null;
        const k = key || html;
        if (el._moKey === k || this._typing(el)) return null;       // w trakcie pisania nie ruszamy formularza
        el._moKey = k; el.innerHTML = html;
        el.querySelectorAll('[data-mo]').forEach((b) => b.addEventListener('click', () => this._moAct(b)));
        return el;
      },
      _moRender() {
        if (!this._hass) return;
        this._moCss();
        if (this._activeTab === 'backup') this._safe(() => this._moBackup());
        if (this._activeTab === 'guard') this._safe(() => this._moGuard());
        if (this._activeTab === 'cloud') this._safe(() => this._moCloud());
        if (this._tileOn('ch-radar')) this._safe(() => this._moRadar());
        if (this._tileOn('ch-shade')) this._safe(() => this._moShade());
        if (this._tileOn('log-records')) this._safe(() => this._moRecords());
      },

      // ------------------------------------------------------------ Kopia systemu
      _moBackup() {
        const s = this._moS();
        if (!this._dgIsAdmin()) { this._moPaint('backupRoot', '<div class="mo-card"><p>Kopię systemu robi administrator.</p></div>'); return; }
        const info = this._moGet('info', 'backup_info', 600000);
        if (!info) { this._moPaint('backupRoot', `<div class="chart-empty">${s.err.info ? '⚠ ' + esc(s.err.info) : 'Ładowanie…'}</div>`); return; }
        if (!s.make) { s.make = {}; info.parts.forEach((p) => { s.make[p.key] = !!p.on; }); }
        const busy = s.busy, any = info.parts.some((p) => s.make[p.key]);
        const last = info.last ? `Ostatnia: ${day(String(info.last).slice(0, 10))}, ${String(info.last).slice(11, 16)}.` : 'Nie było jeszcze żadnej kopii.';
        const msg = (m) => (m ? `<div class="mo-msg ${m.bad ? 'bad' : 'ok'}" role="status">${m.html}</div>` : '');
        let h = `<div class="mo-card"><h3>Zapisz kopię</h3><p>Wybierz, co ma się znaleźć w pliku. ${last}</p>`
          + info.parts.map((p) => check('make', p.key, s.make[p.key], p.name, p.desc, busy)).join('')
          + `<div class="mo-acts">${btn('make', busy === 'make' ? 'Przygotowuję…' : 'Pobierz kopię', true, busy || !any)}</div>${msg(s.msg && s.msg.at === 'make' ? s.msg : null)}</div>`;
        h += '<div class="mo-card"><h3>Przywróć z kopii</h3><p>Najpierw zobaczysz, co jest w pliku i co się zmieni. Nic nie zapisze się bez Twojego potwierdzenia.</p>'
          + `<input type="file" id="moFile" hidden><div class="mo-acts">${btn('pick', busy === 'check' ? 'Sprawdzam…' : (s.plan ? 'Wybierz inny plik' : 'Wybierz plik'), !s.plan, busy)}</div>`;
        if (s.plan) {
          const p = s.plan, chosen = p.parts.some((x) => s.pick[x.key]);
          h += `<div class="mo-msg"><b>${esc(s.file.name)}</b><br>Z dnia ${day(String(p.made_at).slice(0, 10))}, ${esc(String(p.made_at).slice(11, 16))}, wersja EMS ${esc(p.version)}.</div>`
            + p.parts.map((x) => check('pick', x.key, s.pick[x.key], x.name, x.info, busy)).join('');
          if (s.pick.inverter && p.inverter.length) h += '<p style="margin-top:10px;">Zmiany w falowniku:</p>' + p.inverter.map((i) => `<div class="mo-row"><div>${esc(i.name)}</div><div class="r">${esc(i.now)} → <b>${esc(i.to)}</b></div></div>`).join('');
          h += s.sure ? `<div class="mo-msg">Obecne dane w zaznaczonych częściach zostaną zastąpione. Tego nie da się cofnąć, więc najpierw pobierz bieżącą kopię.</div><div class="mo-acts">${btn('restore', busy === 'restore' ? 'Przywracam…' : 'Tak, przywróć', true, busy)}${btn('unsure', 'Anuluj', false, busy)}</div>`
            : `<div class="mo-acts">${btn('sure', 'Przywróć zaznaczone', true, busy || !chosen)}</div>`;
        }
        h += msg(s.msg && s.msg.at === 'restore' ? s.msg : null) + '</div>';
        const el = this._moPaint('backupRoot', h); if (!el) return;
        const bind = (attr, store) => el.querySelectorAll(`[data-mo-${attr}]`).forEach((c) => c.addEventListener('change', () => { store[c.getAttribute(`data-mo-${attr}`)] = c.checked; s.sure = false; this._moBackup(); }));
        bind('make', s.make); if (s.pick) bind('pick', s.pick);
        const f = el.querySelector('#moFile'); f.addEventListener('change', () => { if (f.files && f.files[0]) this._moFile(f.files[0]); });
      },
      async _moBusy(name, fn, at) {
        const s = this._moS(); if (s.busy) return;
        s.busy = name; s.msg = null; this._moRender();
        try { await fn(s); } catch (e) { s.msg = { at, bad: true, html: '⚠ ' + esc(errText(e)) }; }
        s.busy = ''; this._moRender();
      },
      _moDownload(name, blob) {
        const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.style.display = 'none';
        document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
      },
      _moMake() {
        return this._moBusy('make', async (s) => {
          const r = await this._moCall('backup_make', { parts: Object.keys(s.make).filter((k) => s.make[k]) });
          const raw = atob(r.data), u8 = new Uint8Array(raw.length); for (let i = 0; i < raw.length; i++) u8[i] = raw.charCodeAt(i);
          this._moDownload(r.name, new Blob([u8], { type: 'application/octet-stream' }));
          s.at.info = 0;
          s.msg = { at: 'make', html: `Plik ${esc(r.name)} (${nf(r.size / 1024, 0)} kB) jest w pobranych. Przechowuj go poza serwerem.` };
        }, 'make');
      },
      _moFile(file) {
        return this._moBusy('check', async (s) => {
          s.plan = null; s.sure = false;
          if (file.size > 3000000) throw new Error('Plik jest za duży na kopię EMS');
          const u8 = new Uint8Array(await file.arrayBuffer()); let bin = '';
          for (let i = 0; i < u8.length; i += 32768) bin += String.fromCharCode.apply(null, u8.subarray(i, i + 32768));
          const data = btoa(bin);
          s.plan = await this._moCall('backup_check', { data }); s.file = { name: file.name, data };
          s.pick = {}; s.plan.parts.forEach((p) => { s.pick[p.key] = !!p.on; });
        }, 'restore');
      },
      _moRestore() {
        return this._moBusy('restore', async (s) => {
          const r = await this._moCall('backup_restore', { data: s.file.data, parts: Object.keys(s.pick).filter((k) => s.pick[k]) });
          s.plan = null; s.sure = false;
          s.msg = { at: 'restore', html: `Przywrócono: ${esc(r.done.join(', ') || 'nic')}.${r.reload ? ' EMS uruchamia się ponownie, za chwilę panel wróci.' : ''}${r.notes.length ? '<br>Uwagi: ' + r.notes.slice(0, 8).map(esc).join('; ') + '.' : ''}` };
          this._mo.at = {}; this._mo.d = { info: s.d.info };
        }, 'restore');
      },

      // ------------------------------------------------------------ Chmura
      _moCloud() {
        const s = this._moS();
        if (!this._dgIsAdmin()) { this._moPaint('cloudRoot', '<div class="mo-card"><p>Połączeniem z chmurą zarządza administrator.</p></div>'); return; }
        const c = this._moGet('cloud', 'cloud_get', s.d.cloud && s.d.cloud.code ? 4000 : 20000), busy = s.busy;
        if (!c) { this._moPaint('cloudRoot', `<div class="chart-empty">${s.err.cloud ? '⚠ ' + esc(s.err.cloud) : 'Ładowanie…'}</div>`); return; }
        if (c.code) { clearTimeout(this._moCloudT); this._moCloudT = setTimeout(() => this._safe(() => this._moRender()), 4200); }
        const f = s.cloud || (s.cloud = { url: c.url || CLOUD, name: c.name || '' });
        const msg = s.msg && s.msg.at === 'cloud' ? `<div class="mo-msg ${s.msg.bad ? 'bad' : 'ok'}" role="status">${s.msg.html}</div>` : '';
        const warn = c.error ? `<div class="mo-msg bad" role="status">${esc(c.error)}</div>` : '';
        let h = '<div class="mo-card">';
        if (c.owner) {
          const st = { on: ['Połączono', 'Panel działa też na stronie chmury.'], down: ['Chmura jest teraz niedostępna', 'EMS pracuje normalnie, a historia dośle się sama.'] }[c.state === 'on' ? 'on' : 'down'];
          h += `<h3>${st[0]}</h3><p>${st[1]}</p>`
            + [['Adres', c.url.replace(/^https?:\/\//, '')], ['Konto', c.owner], ['Nazwa', c.name || '—'], ['Połączono od', c.since ? when(c.since) : '—']].map((r) => `<div class="mo-row"><div>${r[0]}</div><div class="r">${esc(r[1])}</div></div>`).join('')
            + (c.state === 'on' ? '' : warn)
            + (s.cloudOff ? `<div class="mo-msg">Odłączyć od chmury? Zdalny dostęp zniknie od razu. Dane na serwerze usuniesz na swoim koncie w chmurze.</div><div class="mo-acts">${btn('cloud-off', busy === 'cloud' ? 'Odłączam…' : 'Tak, odłącz', true, busy)}${btn('cloud-keep', 'Anuluj', false, busy)}</div>`
              : `<div class="mo-acts"><a class="btn mo-btn" href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">Otwórz chmurę</a>${btn('cloud-ask', 'Odłącz', false, busy)}</div>`);
        } else if (c.code) {
          h += `<h3>Wpisz ten kod w chmurze</h3><p>Zaloguj się na <b>${esc(c.url.replace(/^https?:\/\//, ''))}</b>, kliknij „Dodaj instalację” i wpisz kod. Działa do ${hm(c.code.until)}.</p>`
            + `<div style="font-size:34px;font-weight:700;letter-spacing:4px;text-align:center;padding:14px 0;font-variant-numeric:tabular-nums;" aria-label="Kod połączenia">${esc(c.code.code)}</div>${warn}`
            + `<div class="mo-acts">${btn('cloud-off', 'Przerwij', false, busy)}</div>`;
        } else {
          h += '<h3>Połącz z chmurą</h3><p>Zobaczysz ten sam panel w internecie, z historią na serwerze i nowymi wersjami. Plan i sterowanie falownikiem zostają tutaj, więc awaria chmury niczego nie zatrzyma.</p>'
            + `<div class="mo-row"><div>Serwer</div><div class="r">${esc(f.url.replace(/^https?:\/\//, ''))}</div></div><details${f.url !== CLOUD ? ' open' : ''}><summary>Inny serwer</summary><label class="mo-field"><span>Adres chmury</span><input type="url" inputmode="url" autocapitalize="none" spellcheck="false" data-mo-in="url" placeholder="decspec.eu" value="${esc(f.url)}"></label></details>`
            + `<label class="mo-field"><span>Nazwa instalacji</span><input type="text" maxlength="40" data-mo-in="name" placeholder="np. Dom" value="${esc(f.name)}"></label>`
            + `<p>Do chmury trafią odczyty i ustawienia EMS oraz falownika. ${c.standalone ? '' : 'Innych urządzeń z Home Assistanta chmura nie widzi. '}Właściciel konta będzie mógł sterować tą instalacją przez internet.</p>${warn}`
            + `<div class="mo-acts">${btn('cloud-on', busy === 'cloud' ? 'Łączę…' : 'Połącz z chmurą', true, busy)}</div>`;
        }
        h += msg + '</div>';
        if (c.owner) {
          h += `<div class="mo-card"><h3>Wersja programu</h3>${c.release ? `<p>Jest nowa wersja <b>${esc(c.release.version)}</b>, masz ${esc(c.version)}.</p>${c.release.notes ? `<p style="white-space:pre-line;">${esc(c.release.notes)}</p>` : ''}` : `<p>Masz najnowszą wersję: ${esc(c.version)}.</p>`}`
            + (!c.release ? '' : s.cloudUp ? `<div class="mo-msg">${c.standalone ? 'EMS uruchomi się ponownie. Panel wróci za około 2 minuty.' : 'Home Assistant uruchomi się ponownie. Automatyzacje nie będą działać przez 2–3 minuty.'}</div><div class="mo-acts">${btn('cloud-install', busy === 'up' ? 'Pobieram i sprawdzam…' : 'Tak, zainstaluj', true, busy)}${btn('cloud-later', 'Anuluj', false, busy)}</div>` : `<div class="mo-acts">${btn('cloud-up', 'Zainstaluj', true, busy)}</div>`)
            + (s.msg && s.msg.at === 'up' ? `<div class="mo-msg ${s.msg.bad ? 'bad' : 'ok'}" role="status">${s.msg.html}</div>` : '') + '</div>';
        }
        const el = this._moPaint('cloudRoot', h); if (!el) return;
        el.querySelectorAll('[data-mo-in]').forEach((i) => i.addEventListener('input', () => { f[i.dataset.moIn] = i.value; }));
      },
      _moCloudDo(service, data) {
        return this._moBusy('cloud', async (s) => { s.d.cloud = await this._moCall(service, data); s.at.cloud = Date.now(); s.cloudOff = false; if (service === 'cloud_unpair') s.cloud = null; }, 'cloud');
      },
      _moCloudInstall() {
        return this._moBusy('up', async (s) => { const r = await this._moCall('cloud_update'); s.cloudUp = false; s.msg = { at: 'up', html: esc(r.text) }; }, 'up');
      },

      // ------------------------------------------------------------ Strażnik falownika
      _moGuard() {
        const s = this._moS();
        if (!this._dgIsAdmin()) { this._moPaint('guardRoot', '<div class="mo-card"><p>Tę stronę widzi administrator.</p></div>'); return; }
        const w = this._moGet('watch', 'inverter_watch_get', 30000), b = this._moGet('box', 'blackbox_get', 30000), busy = s.busy;
        const err = s.err.watch || s.err.box;
        if (!w || !b) { this._moPaint('guardRoot', `<div class="chart-empty">${err ? '⚠ ' + esc(err) : 'Ładowanie…'}</div>`); return; }
        const can = w.pending.filter((x) => !x.why_not).length;
        let h = '<div class="mo-card"><h3>Kto zmienił falownik</h3>';
        if (!w.watched) h += '<p>Nie widzę ustawień falownika. Sprawdź połączenie z falownikiem.</p>';
        else if (!w.pending.length) h += `<p>Bez zmian. EMS pilnuje ${w.watched} ${plural(w.watched, 'ustawienia', 'ustawień', 'ustawień')} i da znać, gdy ktoś zmieni je na ekranie falownika, w aplikacji producenta albo innym sterownikiem.</p>`;
        else {
          h += '<p>Te ustawienia zmieniły się poza EMS:</p>'
            + w.pending.map((x) => `<div class="mo-row"><div>${esc(x.name)}<small>${when(x.ts)}${x.why_not ? ' · ' + esc(x.why_not) : ''}</small></div><div class="r">${esc(x.from)} → <b>${esc(x.to)}</b></div></div>`).join('')
            + `<div class="mo-acts">${can ? btn('undo', busy === 'undo' ? 'Przywracam…' : 'Przywróć poprzednie', true, busy) : ''}${btn('keep', can ? 'Zostaw nowe' : 'Rozumiem', !can, busy)}</div>`;
        }
        if (s.msg && s.msg.at === 'guard') h += `<div class="mo-msg ${s.msg.bad ? 'bad' : 'ok'}" role="status">${s.msg.html}</div>`;
        if (w.history.length) h += `<details style="margin-top:12px;"${s.histOpen ? ' open' : ''} data-mo-hist><summary>Historia (${w.history.length})</summary>${w.history.slice(0, 30).map((x) => `<div class="mo-row"><div>${esc(x.name)}<small>${when(x.ts)} · ${esc(x.what)}</small></div><div class="r">${esc(x.from)} → ${esc(x.to)}</div></div>`).join('')}</details>`;
        h += '</div>';
        if (w.firmware.length) h += '<div class="mo-card"><h3>Oprogramowanie falownika</h3><p>Gdy wersja się zmieni, EMS sprawdzi, czy nadal widzi ustawienia, którymi steruje.</p>' + w.firmware.map((f) => `<div class="mo-row"><div>${esc(f.name)}</div><div class="r">${esc(f.version)}</div></div>`).join('') + '</div>';
        h += '<div class="mo-card"><h3>Czarna skrzynka</h3><p>Przy alarmie, zaniku prądu lub utracie łączności EMS zachowuje odczyty z 15 minut przed zdarzeniem i 2 minut po nim. Plik możesz wysłać do serwisu.</p>'
          + (b.items.length ? b.items.map((x) => `<div class="mo-row"><div>${esc(x.title)}<small>${when(x.ts)} · ${x.open ? 'jeszcze zapisuje' : x.n + ' ' + plural(x.n, 'odczyt', 'odczyty', 'odczytów')}${x.events.length > 1 ? ` · zdarzenia: ${x.events.length}` : ''}</small></div><div class="mo-ico">${btn('box-get', 'Pobierz', false, busy || x.open, ` data-id="${x.id}"`)}${btn('box-del', 'Usuń', false, busy || x.open, ` data-id="${x.id}" aria-label="Usuń zapis ${esc(x.title)}"`)}</div></div>`).join('') : '<p>Nie ma jeszcze żadnego zapisu.</p>')
          + `<div class="mo-acts">${btn('box-save', busy === 'box' ? 'Zapisuję…' : 'Zapisz ostatnie 15 minut', false, busy)}</div>`
          + (s.msg && s.msg.at === 'box' ? `<div class="mo-msg ${s.msg.bad ? 'bad' : 'ok'}" role="status">${s.msg.html}</div>` : '') + '</div>';
        const el = this._moPaint('guardRoot', h); if (!el) return;
        const d = el.querySelector('[data-mo-hist]'); if (d) d.addEventListener('toggle', () => { s.histOpen = d.open; });
      },
      _moDecide(restore) {
        return this._moBusy('undo', async (s) => {
          s.d.watch = await this._moCall('inverter_watch_decide', { restore }); s.at.watch = Date.now();
          s.msg = { at: 'guard', html: esc(s.d.watch.text) };
        }, 'guard');
      },
      _moBox(action, id) {
        return this._moBusy('box', async (s) => {
          const r = await this._moCall('blackbox_action', id ? { action, id } : { action });
          if (action === 'export') { this._moDownload(r.name, new Blob([r.text], { type: 'text/csv;charset=utf-8' })); s.msg = { at: 'box', html: `Plik ${esc(r.name)} jest w pobranych.` }; } else { s.d.box = r; s.at.box = Date.now(); if (action === 'save') s.msg = { at: 'box', html: 'Zapisuję. Plik będzie gotowy za 2 minuty.' }; }
        }, 'box');
      },

      // ------------------------------------------------------------ Słońce i chmury (podgląd)
      _moSwitch(key, on, name, desc) { return this._dgIsAdmin() ? check('sun', key, on, name, desc, this._moS().busy) : ''; },
      _moSunBind(el) {
        if (!el) return;
        el.querySelectorAll('[data-mo-sun]').forEach((c) => c.addEventListener('change', () => this._moSun({ [c.getAttribute('data-mo-sun')]: c.checked })));
      },
      _moSun(data) {
        return this._moBusy('sun', async (s) => { s.d.sun = await this._moCall('solar_sense_set', data); s.at.sun = Date.now(); }, 'sun');
      },
      _moRadar() {
        const s = this._moS(), d = this._moGet('sun', 'solar_sense_get', 60000);
        if (!d) { this._moPaint('moRadar', `<div class="chart-empty">${s.err.sun ? '⚠ ' + esc(s.err.sun) : 'Ładowanie…'}</div>`); return; }
        const r = d.radar, admin = this._dgIsAdmin();
        const bad = s.msg && s.msg.at === 'sun' ? `<div class="mo-msg bad">${s.msg.html}</div>` : '';
        let h = '';
        if (!d.place) h = '<p style="font-size:13px;">Najpierw ustaw położenie domu w Home Assistancie: Ustawienia → System → Ogólne.</p>';
        else if (r.state === 'off') {
          h = '<p style="margin:0 0 10px;font-size:13px;line-height:1.5;color:var(--text2);">Radar patrzy na chmury z satelity i przesuwa je z wiatrem, żeby przewidzieć produkcję na najbliższe 2 godziny.</p>'
            + (admin ? `<p style="margin:0;font-size:12px;line-height:1.5;color:var(--muted);">Po włączeniu przybliżone położenie domu trafia do serwisu pogodowego Open-Meteo.</p><div class="mo-acts">${btn('radar-on', s.busy === 'sun' ? 'Włączam…' : 'Włącz radar', true, s.busy)}</div>` : '<p style="margin:0;font-size:12px;color:var(--muted);">Włączyć może administrator.</p>') + bad;
        } else {
          h = `<div class="mo-h">${esc(r.text || 'Czekam na pierwszy odczyt.')}</div>` + (r.state === 'ok' ? '' : this._moSunDay(d));
          if (r.state === 'ok') {
            const top = Math.max(200, ...r.points.map((p) => p.w));
            h += `<div class="mo-now" role="img" aria-label="Prognoza mocy paneli co 15 minut: ${r.points.map((p) => hm(p.t) + ' ' + nf(p.w / 1000, 1) + ' kW').join(', ')}">`
              + r.points.map((p) => `<div><b>${nf(p.w / 1000, 1)}</b><i style="height:${Math.max(2, Math.round(p.w / top * 100))}px;opacity:${(0.35 + 0.65 * p.sky).toFixed(2)}"></i><small>${hm(p.t)}</small></div>`).join('') + '</div><div class="mo-axis"><span>moc paneli, kW</span></div>';
          }
          if (Array.isArray(r.track)) {
            const DIR = ['północy', 'północnego wschodu', 'wschodu', 'południowego wschodu', 'południa', 'południowego zachodu', 'zachodu', 'północnego zachodu'];
            const far = Math.round((r.track.length - 1) * r.step_km);
            h += `<p style="margin:14px 0 0;font-size:12px;color:var(--muted);">Niebo w stronę, z której idą chmury. Wiatr z ${DIR[Math.round(r.from / 45) % 8]}, ${nf(r.wind * 3.6, 0)} km/h, zdjęcie z ${hm(r.at)}.</p>`
              + `<div class="mo-sky">${r.track.map((k) => `<i style="background:${k === null ? 'var(--surface)' : `color-mix(in srgb, #7dd3fc ${Math.round(Math.min(1, k) * 100)}%, #64748b)`}" title="${k === null ? 'brak danych' : 'przejrzystość ' + Math.round(k * 100) + '%'}"></i>`).join('')}</div>`
              + `<div class="mo-axis"><span>dom</span><span>${far} km dalej</span></div><div class="mo-leg"><span><i style="background:#7dd3fc"></i>czysto</span><span><i style="background:#64748b"></i>chmury</span></div>`;
          }
          if (d.radar_acc.length) h += '<p style="margin:14px 0 8px;font-size:13px;">Średni błąd do tej pory:</p>' + d.radar_acc.map((x) => `<div class="mo-row"><div>${x.lead >= 60 ? 'za ' + nf(x.lead / 60, 0) + ' h' : 'za ' + x.lead + ' min'}<small>${x.n} ${plural(x.n, 'sprawdzenie', 'sprawdzenia', 'sprawdzeń')}</small></div><div class="r">radar <b>${nf(x.radar / 1000, 2)} kW</b><small>dotychczasowa prognoza ${nf(x.fc / 1000, 2)} kW</small></div></div>`).join('');
          h += bad + this._moSwitch('radar', true, 'Radar włączony', 'Dane: Open-Meteo (DWD, EUMETSAT), co 10 minut.') + this._moSwitch('radar_plan', d.cfg.radar_plan, 'Uwzględniaj w planie', 'Teraz to tylko podgląd. Włącz, gdy radar myli się mniej niż dotychczasowa prognoza.');
        }
        this._moSunBind(this._moPaint('moRadar', h));
      },
      // gdy radar nie ma czego śledzić (noc, zmierzch): kiedy słońce wróci i czego się spodziewać godzina po godzinie
      _moSunDay(d) {
        const a = this._pvAttrs(), now = new Date(), path = (d.shade.path || []).map((p) => p[1]), last = path.reduce((x, e, i) => (e > 0 ? i : x), -1), tom = now.getHours() > last;
        const v = (tom ? a.pv_hourly_tomorrow_adj || a.pv_hourly_tomorrow : a.pv_hourly_today_adj || a.pv_hourly_today) || [], sun = v.map((x, i) => [i, num(x) || 0]).filter((x) => x[1] > 0.02);
        if (sun.length < 2) return '';
        const top = Math.max(...sun.map((x) => x[1])), sum = sun.reduce((x, y) => x + y[1], 0), best = sun.reduce((x, y) => (y[1] > x[1] ? y : x)), hi = Math.max(...path);
        return `<div class="mo-sub">${tom ? 'Jutro' : 'Dzisiaj'}: ok. ${nf(sum, 1)} kWh ze słońca</div><div class="mo-now" style="grid-template-columns:repeat(${sun.length}, minmax(0, 1fr));" role="img" aria-label="Prognoza produkcji godzina po godzinie, kWh">`
          + sun.map((x) => `<div><b>${nf(x[1], 1)}</b><i style="height:${Math.max(3, Math.round(x[1] / top * 100))}px"></i><small>${x[0]}</small></div>`).join('') + `</div><div class="mo-axis"><span>godzina, kWh</span></div>`
          + `<div class="mo-row" style="margin-top:10px;"><div>Najlepsza godzina</div><div class="r"><b>${best[0]}:00–${best[0] + 1}:00</b><small>${nf(best[1], 1)} kWh</small></div></div>` + (hi > 0 ? `<div class="mo-row"><div>Słońce najwyżej</div><div class="r"><b>${nf(hi, 0)}° nad horyzontem</b><small>${hi < 20 ? 'nisko, więc cienie są długie' : ''}</small></div></div>` : '');
      },
      _moShade() {
        const s = this._moS(), d = this._moGet('sun', 'solar_sense_get', 60000);
        if (!d) { this._moPaint('moShade', `<div class="chart-empty">${s.err.sun ? '⚠ ' + esc(s.err.sun) : 'Ładowanie…'}</div>`); return; }
        const m = d.shade, today = Array.isArray(m.today) ? m.today : [], hrs = m.hours || [];
        let h;
        if (!d.place) h = '<p style="font-size:13px;">Najpierw ustaw położenie domu w Home Assistancie: Ustawienia → System → Ogólne.</p>';
        else {
          const spans = []; hrs.forEach((x) => { const l = spans[spans.length - 1]; if (l && l[1] === x) l[1] = x + 1; else spans.push([x, x + 1]); });
          const loss = hrs.length ? Math.round((1 - hrs.reduce((a, x) => a + today[x], 0) / hrs.length) * 100) : 0;
          const sunny = today.map((f, x) => ({ f, x, el: ((m.path || [])[x] || [0, 0])[1] })).filter((o) => o.el > 2);
          h = `<div class="mo-h">${!m.known ? 'Mapa dopiero się uczy.' : hrs.length ? `Dziś cień w godz. ${spans.map((x) => `${x[0]}–${x[1]}`).join(', ')}, zabiera wtedy ok. ${loss}% mocy.` : 'O tej porze roku nie widać cienia na panelach.'}</div>`;
          if (sunny.length) h += '<div class="mo-sub">Dziś godzina po godzinie</div><div class="mo-hrs">' + sunny.map((o) => { const lost = o.f === null ? null : Math.max(0, Math.round((1 - o.f) * 100)), sh = lost !== null && lost >= 12; return `<div><span>${pad(o.x)}:00</span><div class="t"><i style="width:${lost === null ? 0 : 100 - lost}%;background:${sh ? 'var(--orange)' : 'var(--green)'}"></i>${sh ? `<i style="width:${lost}%;background:var(--red);opacity:.55"></i>` : ''}</div><b style="color:${lost === null ? 'var(--muted)' : sh ? 'var(--red)' : 'var(--green)'}">${lost === null ? 'uczy się' : sh ? '−' + lost + '%' : 'bez cienia'}</b></div>`; }).join('') + '</div>';
          // mapa: tylko ta część nieba, którą EMS już widział i przez którą idzie dziś słońce
          const all = m.cells.filter((c) => c.az >= 45 && c.az < 315 && c.el < 65), way = (m.path || []).map((p, x) => [p[0], p[1], x]).filter((p) => p[1] > 0 && p[0] >= 45 && p[0] <= 315);
          const A0 = Math.min(120, ...all.map((c) => c.az), ...way.map((p) => Math.floor(p[0] / 10) * 10)), A1 = Math.max(240, ...all.map((c) => c.az + 10), ...way.map((p) => Math.ceil(p[0] / 10) * 10)), E1 = Math.max(15, ...all.map((c) => c.el + 5), ...way.map((p) => Math.ceil(p[1] / 5) * 5));
          const L = 26, W = 340, cw = (W - L) / ((A1 - A0) / 10), ch = Math.max(20, Math.min(30, 210 / (E1 / 5))), H = ch * E1 / 5 + 34, X = (az) => L + (az - A0) / 10 * cw, Y = (el) => 14 + ch * (E1 - el) / 5;
          const cells = all.map((c) => {
            const lost = c.f === null ? null : Math.max(0, Math.round((1 - c.f) * 100)), sh = lost !== null && lost >= 12, on = s.cell === c.az + ':' + c.el;
            return `<g data-mo-cell="${c.az}:${c.el}" style="cursor:pointer;"><rect x="${(X(c.az) + 1).toFixed(1)}" y="${(Y(c.el + 5) + 1).toFixed(1)}" width="${(cw - 2).toFixed(1)}" height="${(ch - 2).toFixed(1)}" rx="4" fill="${lost === null ? 'var(--surface)' : sh ? 'var(--red)' : 'var(--green)'}" fill-opacity="${lost === null ? 1 : sh ? (0.35 + 0.55 * Math.min(1, lost / 80)).toFixed(2) : 0.45}" stroke="${on ? 'var(--text)' : 'none'}" stroke-width="2"/>${lost !== null && cw > 17 ? `<text x="${(X(c.az) + cw / 2).toFixed(1)}" y="${(Y(c.el + 5) + ch / 2 + 3.5).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="600" fill="var(--text)">${sh ? lost : '✓'}</text>` : ''}</g>`;
          }).join('');
          const elev = []; for (let e = 0; e <= E1; e += E1 > 35 ? 20 : 10) elev.push(`<line x1="${L}" x2="${W}" y1="${Y(e)}" y2="${Y(e)}" stroke="var(--line)"/><text x="${L - 5}" y="${Y(e) + 3.5}" text-anchor="end" font-size="9.5" fill="var(--muted)">${e}°</text>`);
          const dirs = [[90, 'wschód'], [135, 'płd.-wsch.'], [180, 'południe'], [225, 'płd.-zach.'], [270, 'zachód']].filter((q) => q[0] >= A0 && q[0] <= A1).map(([az, n]) => `<text x="${Math.min(W - 22, Math.max(L + 22, X(az))).toFixed(1)}" y="${H - 5}" text-anchor="middle" font-size="10" fill="var(--muted)">${n}</text>`).join('');
          const dots = way.map((p) => `<circle cx="${X(p[0]).toFixed(1)}" cy="${Y(p[1]).toFixed(1)}" r="3" fill="var(--orange)" stroke="var(--card)"/>${p[2] % 2 ? '' : `<text x="${X(p[0]).toFixed(1)}" y="${(Y(p[1]) - 7).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--orange)" stroke="var(--card)" stroke-width="2.5" paint-order="stroke">${p[2]}:30</text>`}`).join('');
          const known = all.filter((c) => c.f !== null), sel = all.find((c) => s.cell === c.az + ':' + c.el), nm = (az) => ['północ', 'północny wschód', 'wschód', 'południowy wschód', 'południe', 'południowy zachód', 'zachód', 'północny zachód'][Math.round((az + 5) / 45) % 8];
          const worst = known.filter((c) => c.f < 0.88).sort((a, b) => a.f - b.f)[0];
          h += `<div class="mo-sub">Mapa nieba nad Twoim dachem</div><p class="mo-p">Każde pole to miejsce, w którym bywa słońce. Liczba mówi, ile procent mocy zabiera tam cień. Pomarańczowa linia to dzisiejsza droga słońca.</p>`
            + `<svg class="mo-map" viewBox="0 0 ${W} ${H.toFixed(0)}" role="img" aria-label="Mapa cieni: kierunek i wysokość słońca">${elev.join('')}${cells}<polyline points="${way.map((p) => X(p[0]).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join(' ')}" fill="none" stroke="var(--orange)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>${dots}${dirs}</svg>`
            + '<div class="mo-leg"><span><i style="background:var(--green);opacity:.5"></i>bez cienia</span><span><i style="background:var(--red);opacity:.75"></i>cień</span><span><i style="background:var(--surface);border:1px solid var(--line);box-sizing:border-box"></i>jeszcze się uczy</span></div>'
            + `<div class="mo-row" style="margin-top:8px;"><div>${sel ? `Słońce: ${nm(sel.az)}, ${sel.el}–${sel.el + 5}° nad horyzontem` : 'Najwięcej cienia'}<small>${sel ? `${sel.n} ${plural(sel.n, 'pomiar', 'pomiary', 'pomiarów')}` : 'dotknij pola na mapie, żeby zobaczyć szczegóły'}</small></div><div class="r"><b>${sel ? (sel.f === null ? 'za mało pomiarów' : sel.f < 0.88 ? 'cień zabiera ' + Math.round((1 - sel.f) * 100) + '%' : 'bez cienia') : worst ? `${nm(worst.az)}, −${Math.round((1 - worst.f) * 100)}%` : 'nie widać'}</b></div></div>`
            + `<div class="mo-row"><div>Rozpoznane niebo<small>${known.length < all.length ? 'uczą tylko pogodne dni, żeby nie pomylić chmur z cieniem' : 'wszystkie dotychczasowe pozycje słońca'}</small></div><div class="r"><b>${known.length} z ${all.length}</b><small>pól</small></div></div>`;
          if (m.err_map !== undefined) h += `<div class="mo-row" style="margin-top:8px;"><div>Średni błąd godziny<small>${m.days} ${plural(m.days, 'pogodny dzień', 'pogodne dni', 'pogodnych dni')}</small></div><div class="r">mapa <b>${nf(m.err_map, 2)} kWh</b><small>dotychczasowa prognoza ${nf(m.err_now, 2)} kWh</small></div></div>`;
          h += this._moSwitch('shade_plan', d.cfg.shade_plan, 'Uwzględniaj w planie', 'Teraz to tylko podgląd. Włącz, gdy błąd mapy jest mniejszy.');
        }
        const el = this._moPaint('moShade', h); this._moSunBind(el);
        if (el) el.querySelectorAll('[data-mo-cell]').forEach((c) => c.addEventListener('click', () => { s.cell = s.cell === c.dataset.moCell ? '' : c.dataset.moCell; this._moShade(); }));
      },

      // ------------------------------------------------------------ Rekordy i serie (Zysk)
      _moRecords() {
        const s = this._moS(), d = this._moGet('rec', 'records_get', 900000);
        if (!d) { this._moPaint('moRecords', `<div class="chart-empty">${s.err.rec ? '⚠ ' + esc(s.err.rec) : 'Ładowanie…'}</div>`); return; }
        if (!d.ready) { this._moPaint('moRecords', `<div class="chart-empty">Rekordy pojawią się po tygodniu danych (masz ${d.days} ${plural(d.days, 'dzień', 'dni', 'dni')}).</div>`); return; }
        const rec = d.records.map((r) => `<div class="mo-rec"><div class="l">${esc(r.name)}</div><div class="v">${nf(r.value, r.unit === 'zł' ? 2 : 1)} <small style="font-size:13px;font-weight:600;">${esc(r.unit)}</small></div><div class="d">${day(r.date)}</div></div>`);
        const ser = d.streaks.map((r) => `<div class="mo-rec"><div class="l">🔥 ${esc(r.name)}</div><div class="v">${r.now}</div><div class="d">${r.now >= r.best && r.now > 0 ? 'to Twój rekord' : `najdłużej ${r.best}`}</div></div>`);
        this._moPaint('moRecords', `<div style="font-size:16px;font-weight:700;margin-bottom:10px;">Rekordy i serie</div><div class="mo-recs">${ser.join('')}${rec.join('')}</div>`);
      },

      _moAct(b) {
        const s = this._moS(), a = b.dataset.mo, f = this._typing(); if (f) f.blur();      // iPhone zostawia kursor w polu po dotknięciu przycisku
        if (a === 'make') this._moMake();
        else if (a === 'pick') { const f = this._el('moFile'); if (f) f.click(); }
        else if (a === 'sure' || a === 'unsure') { s.sure = a === 'sure'; this._moRender(); }
        else if (a === 'restore') this._moRestore();
        else if (a === 'undo' || a === 'keep') this._moDecide(a === 'undo');
        else if (a === 'box-save') this._moBox('save');
        else if (a === 'box-get') this._moBox('export', Number(b.dataset.id));
        else if (a === 'box-del') this._moBox('delete', Number(b.dataset.id));
        else if (a === 'radar-on') this._moSun({ radar: true });
        else if (a === 'cloud-on') this._moCloudDo('cloud_pair', { url: (s.cloud || {}).url || CLOUD, name: (s.cloud || {}).name || '' });
        else if (a === 'cloud-off') this._moCloudDo('cloud_unpair');
        else if (a === 'cloud-ask' || a === 'cloud-keep') { s.cloudOff = a === 'cloud-ask'; this._moRender(); }
        else if (a === 'cloud-up' || a === 'cloud-later') { s.cloudUp = a === 'cloud-up'; this._moRender(); }
        else if (a === 'cloud-install') this._moCloudInstall();
      },
    });
    BmsPanel._moTest = { plural, day };
  };
  install.contract = 1;
  install.version = '0.9.6.19';
  window.__bmsMoreInstall = install;
})();
