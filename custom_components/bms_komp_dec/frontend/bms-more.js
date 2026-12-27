/**
 * EMS Centrum Energii — moduł „Więcej”: kopia systemu, strażnik falownika (zmiany poza EMS, czarna skrzynka), słońce i chmury, rekordy.
 * Ładowany na żądanie przez bms-panel.js (kontrakt modułu: 1). Nie dodawaj tego pliku do zasobów dashboardu ręcznie.
 * Dane i wszystkie decyzje liczy integracja (usługi backup_*, inverter_watch_*, blackbox_*, solar_sense_*, records_get).
 */
(function () {
  'use strict';
  const install = function (BmsPanel, shared) {
    void shared;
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
        if (el._moKey === k) return null;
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
        const f = s.cloud || (s.cloud = { url: c.url || '', name: c.name || '' });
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
            + `<label class="mo-field"><span>Adres chmury</span><input type="url" inputmode="url" autocapitalize="none" spellcheck="false" data-mo-in="url" placeholder="ems.twojadomena.pl" value="${esc(f.url)}"></label>`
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
          h = `<div style="font-size:15px;font-weight:600;line-height:1.4;">${esc(r.text || 'Czekam na pierwszy odczyt.')}</div>`;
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
      _moShade() {
        const s = this._moS(), d = this._moGet('sun', 'solar_sense_get', 60000);
        if (!d) { this._moPaint('moShade', `<div class="chart-empty">${s.err.sun ? '⚠ ' + esc(s.err.sun) : 'Ładowanie…'}</div>`); return; }
        const m = d.shade, today = Array.isArray(m.today) ? m.today : [], hrs = m.hours || [];
        let h;
        if (!d.place) h = '<p style="font-size:13px;">Najpierw ustaw położenie domu w Home Assistancie: Ustawienia → System → Ogólne.</p>';
        else {
          const spans = []; hrs.forEach((x) => { const l = spans[spans.length - 1]; if (l && l[1] === x) l[1] = x + 1; else spans.push([x, x + 1]); });
          const loss = hrs.length ? Math.round((1 - hrs.reduce((a, x) => a + today[x], 0) / hrs.length) * 100) : 0;
          h = `<div style="font-size:15px;font-weight:600;line-height:1.4;">${!m.known ? 'Mapa dopiero się uczy.' : hrs.length ? `Dziś cień w godz. ${spans.map((x) => `${x[0]}–${x[1]}`).join(', ')}, zabiera ok. ${loss}% mocy.` : 'O tej porze roku nie widać cienia na panelach.'}</div>`
            + `<p style="margin:6px 0 0;font-size:12px;line-height:1.5;color:var(--muted);">${m.known ? 'Kolor pokazuje, ile mocy znika przy danej pozycji słońca. Linia to dzisiejsza droga słońca.' : 'Potrzebuje kilku pogodnych dni. Pochmurne pomija, żeby nie pomylić chmur z cieniem.'}</p>`;
          const maxEl = Math.min(65, Math.max(20, ...m.cells.map((c) => c.el + 5), ...(m.path || []).map((p) => p[1] + 3)));
          const H = Math.round(maxEl * 2) + 2, X = (az) => (az - 45) * 2, Y = (el) => H - 2 - el * 2;      // 45–315°, tylko tyle wysokości, ile trzeba
          const cells = m.cells.filter((c) => c.az >= 45 && c.az < 315 && c.el < 65).map((c) => {
            const lost = c.f === null ? null : 1 - c.f;
            const fill = lost === null ? 'none' : lost < 0.12 ? 'var(--green)' : 'var(--red)';
            return `<rect x="${X(c.az)}" y="${Y(c.el + 5)}" width="19" height="9" rx="2" fill="${fill}" fill-opacity="${lost === null ? 0 : lost < 0.12 ? 0.25 : (0.3 + 0.7 * Math.min(1, lost)).toFixed(2)}" stroke="var(--line)"><title>${lost === null ? 'jeszcze za mało pogodnych dni' : 'strata ' + Math.round(lost * 100) + '%'}</title></rect>`;
          }).join('');
          const pts = (m.path || []).filter((p) => p[1] > 0 && p[0] >= 45 && p[0] <= 315).map((p) => `${X(p[0]).toFixed(0)},${Y(p[1]).toFixed(0)}`).join(' ');
          h += `<svg class="mo-map" viewBox="0 0 540 ${H}" role="img" aria-label="Mapa cieni: kierunek i wysokość słońca">${cells}<polyline points="${pts}" fill="none" stroke="var(--orange)" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><line x1="0" x2="540" y1="${H - 1}" y2="${H - 1}" stroke="var(--line)" stroke-width="2"/></svg>`
            + '<div class="mo-axis"><span>wschód</span><span>południe</span><span>zachód</span></div><div class="mo-leg"><span><i style="background:var(--green);opacity:.4"></i>bez cienia</span><span><i style="background:var(--red);opacity:.7"></i>cień</span><span><i style="background:var(--orange)"></i>dzisiaj</span></div>';
          if (m.err_map !== undefined) h += `<div class="mo-row" style="margin-top:8px;"><div>Średni błąd godziny<small>${m.days} ${plural(m.days, 'pogodny dzień', 'pogodne dni', 'pogodnych dni')}</small></div><div class="r">mapa <b>${nf(m.err_map, 2)} kWh</b><small>dotychczasowa prognoza ${nf(m.err_now, 2)} kWh</small></div></div>`;
          h += this._moSwitch('shade_plan', d.cfg.shade_plan, 'Uwzględniaj w planie', 'Teraz to tylko podgląd. Włącz, gdy błąd mapy jest mniejszy.');
        }
        this._moSunBind(this._moPaint('moShade', h));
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
        const s = this._moS(), a = b.dataset.mo;
        if (a === 'make') this._moMake();
        else if (a === 'pick') { const f = this._el('moFile'); if (f) f.click(); }
        else if (a === 'sure' || a === 'unsure') { s.sure = a === 'sure'; this._moRender(); }
        else if (a === 'restore') this._moRestore();
        else if (a === 'undo' || a === 'keep') this._moDecide(a === 'undo');
        else if (a === 'box-save') this._moBox('save');
        else if (a === 'box-get') this._moBox('export', Number(b.dataset.id));
        else if (a === 'box-del') this._moBox('delete', Number(b.dataset.id));
        else if (a === 'radar-on') this._moSun({ radar: true });
        else if (a === 'cloud-on') this._moCloudDo('cloud_pair', { url: (s.cloud || {}).url || '', name: (s.cloud || {}).name || '' });
        else if (a === 'cloud-off') this._moCloudDo('cloud_unpair');
        else if (a === 'cloud-ask' || a === 'cloud-keep') { s.cloudOff = a === 'cloud-ask'; this._moRender(); }
        else if (a === 'cloud-up' || a === 'cloud-later') { s.cloudUp = a === 'cloud-up'; this._moRender(); }
        else if (a === 'cloud-install') this._moCloudInstall();
      },
    });
    BmsPanel._moTest = { plural, day };
  };
  install.contract = 1;
  install.version = '0.9.6.18';
  window.__bmsMoreInstall = install;
})();
