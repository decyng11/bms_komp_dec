"""Kilka falowników w całym EMS (wersja samodzielna) na udawanych loggerach Deye: python3 tests/system/kilka_falownikow.py [--zostaw | --reczne]
Dodanie, zestawy, sumy, tylko odczyt, zmiana adresu, awaria, restart i usunięcie. Z --zostaw serwer działa dalej (do obejrzenia panelu); --reczne zatrzymuje się na jednym falowniku (dodawanie w przeglądarce)."""
import asyncio, http.cookiejar, json, os, shutil, signal, subprocess, sys, threading, time, urllib.request
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PI = os.environ.get('EMS_PI') or os.path.join(os.path.dirname(REPO), 'ems-pi')
D = os.environ.get('EMS_E2E_TMP', '/tmp/ems-e2e') + '/kilka'; shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
os.chdir(REPO + '/tests/python'); sys.path.insert(0, '.')
import direct_env; direct_env.install()
from logger_sim import LoggerSim
PORT = 21900; ENV = {**{k: v for k, v in os.environ.items() if 'proxy' not in k.lower()}, 'MOCKP': '22900', 'HOLDF': D + '/hold'}
# PV [W], ładowanie [W], SOC, sieć [W], dom [W], dziś [0,1 kWh]
STAN = {'f1': (6200, 1500, 80, -5900, 3400, 205), 'f2': (5800, 1200, 80, -5900, 100, 191), 'f3': (6000, 2000, 68, -2000, 2000, 198), 'f4': (5500, 1400, 68, 0, 0, 182)}
SIM, LOOP = {}, asyncio.new_event_loop()


def regs(s, pv, chg, soc, grid, load, day):
    s.regs.update({0: 5, 20: 0xD4C0, 21: 1, 672: pv // 2, 673: pv - pv // 2, 588: soc, 590: (-chg) & 0xFFFF, 625: grid & 0xFFFF, 690: 0xFFFF if grid < 0 else 0, 636: load, 529: day, 540: 1410, 587: 5200})


async def start():
    for k, v in STAN.items():
        SIM[k] = await LoggerSim(serial=2712345670 + int(k[1])).start(os.environ.get('SIM_HOST', '127.0.0.1')); regs(SIM[k], *v)
threading.Thread(target=LOOP.run_forever, daemon=True).start(); asyncio.run_coroutine_threadsafe(start(), LOOP).result(10)
op = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def api(p, d=None, t=95):
    rq = urllib.request.Request(f'http://127.0.0.1:{PORT}/api/{p}', data=json.dumps(d).encode() if d is not None else None, headers={'Content-Type': 'application/json'})
    try:
        with op.open(rq, timeout=t) as r: return json.loads(r.read() or b'null')
    except urllib.error.HTTPError as e: return {'http': e.code, 'body': e.read()[:400].decode()}


def call(srv, **data):
    r = api('ws', {'type': 'call_service', 'domain': 'bms_komp_dec', 'service': srv, 'service_data': data, 'return_response': True})
    return (r.get('result') or r).get('response', r) if isinstance(r, dict) else r


def states():
    with op.open(f'http://127.0.0.1:{PORT}/api/events', timeout=10) as r:
        line = b''
        while b'{' not in line: line = r.readline()
    d = json.loads(line[line.index(b'{'):]); return d.get('states') or d


def live(): return (states().get('sensor.bms_inverters') or {}).get('attributes') or {}


def until(f, t=30):
    t0, v = time.time(), None
    while time.time() - t0 < t:
        try: v = f()
        except Exception: v = None
        if v: return v
        time.sleep(1)
    return v


BAD = []
def check(n, ok, x=''):
    if not ok: BAD.append(n)
    print(('OK   ' if ok else 'FAIL ') + n + ('' if ok else '  ' + str(x)[:900]), flush=True)


def app():
    p = subprocess.Popen([sys.executable, REPO + '/tests/system/uruchom_ems.py', '--port', str(PORT), '--data', D + '/data'], cwd=PI, env=ENV, stdout=open(D + '/app.log', 'a'), stderr=subprocess.STDOUT)
    until(lambda: api('status') is not None, 40); return p


def writes(k): return [x for x in SIM[k].log if x[0] in (6, 16)]
def add(k, name, **kw):
    p = call('inverters_probe', host='127.0.0.1', port=SIM[k].port, brand='deye')
    return p, call('inverters_add', token=p.get('token'), name=name, **kw)


A = app()
try:
    api('setup', {'password': 'testtest1'}); r = api('inverter', {'host': '127.0.0.1', 'port': SIM['f1'].port, 'slave': 1, 'transport': 'tcp', 'profile': 'Auto'})
    api('location', {'lat': 51.28, 'lon': 22.21, 'planes': [{'kwp': 6, 'tilt': 35, 'azimuth': 0}]}); api('planner', {'tariff': 'pge_g12w', 'capacity': 10, 'charge_w': 3000, 'discharge_w': 5000})
    g = until(lambda: (lambda x: x if isinstance(x, dict) and x.get('main') and x['totals']['pv_kw'] else None)(call('fleet_get')), 60) or {}
    check('jeden falownik: jest na liście jako sterowany, schemat zwykły', g.get('main') == 'f1' and g['totals']['inverters'] == 1 and live().get('inverters') == [], (r, g))
    if '--reczne' in sys.argv:
        json.dump({k: v.port for k, v in SIM.items()}, open(D + '/porty.json', 'w')); print('GOTOWE', flush=True)
        while not os.path.exists(D + '/stop'): time.sleep(1)
        check('dodatkowe falowniki: żadnego zapisu', not any(writes(k) for k in SIM if k != 'f1')); raise SystemExit
    s = call('inverters_scan'); check('wyszukiwanie działa bez sieci: marki i kable', len(s.get('brands') or []) > 20 and isinstance(s.get('ports'), list), s)
    p, r = add('f2', 'Dach zachód', battery='shared', mate='f1', lead='old', kwp='7,2')
    check('drugi: próbne odczyty i wykryty ten sam licznik', p.get('values', {}).get('pv') == 5.8 and p['values']['charge'] == 1.2 and p.get('same_meter') == 'f1', p); check('drugi: dodany', r.get('id') == 'f2', r)
    p, r = add('f3', 'Garaż', battery='own', capacity_kwh='15', meter=''); check('trzeci: własna bateria i licznik', r.get('id') == 'f3' and p.get('same_meter') == '', (p, r))
    p, r = add('f4', 'Stodoła', battery='shared', mate='f3', lead='old'); check('czwarty: wspólna bateria z trzecim', r.get('id') == 'f4', (p, r))
    L = until(lambda: (lambda a: a if len(a.get('inverters') or []) == 4 else None)(live()), 40) or live(); t = L.get('totals') or {}
    check('sumy: PV 23,5 kW, ładowanie 6,1 kW, sieć −7,9 kW, dom z bilansu 9,5 kW', (t.get('pv_kw'), t.get('charge_kw'), t.get('grid_kw'), t.get('load_kw')) == (23.5, 6.1, -7.9, 9.5), t)
    check('dwa zestawy, SOC 80 i 68%', [(x['name'], x['soc'], x['shared']) for x in L.get('sets') or []] == [('Zestaw A', 80.0, True), ('Zestaw B', 68.0, True)], L.get('sets'))
    check('role i sterowanie', [(i['role'], i['main']) for i in L['inverters']] == [('master', True), ('slave', False), ('master', False), ('slave', False)], L['inverters'])
    ids = {i['id']: i['pv_eid'] for i in call('fleet_get')['config']['inverters']}; check('encje mają nazwy swoich falowników', ids == {'f1': 'sensor.inverter_pv_power', 'f2': 'sensor.dach_zachod_pv_power', 'f3': 'sensor.garaz_pv_power', 'f4': 'sensor.stodola_pv_power'}, ids)
    check('dodany drugi raz: odmowa', 'już dodany' in str(call('inverters_probe', host='127.0.0.1', port=SIM['f2'].port, brand='deye')))
    check('zajęta nazwa: odmowa', 'już jest' in str(add('f1', 'x', battery='own')[1]) or 'już dodany' in str(call('inverters_probe', host='127.0.0.1', port=SIM['f1'].port, brand='deye')))
    st = api('status'); check('ustawienia serwera dalej pokazują falownik sterowany', st['inverter']['port'] == SIM['f1'].port, st['inverter'])
    r = api('write', {'allow': True, 'confirm': True, 'password': 'testtest1'}); time.sleep(8); con = call('fleet_get').get('connections') or {}
    check('zgoda na zapis dotyczy tylko falownika sterowanego', con['f1']['write'] is True and not any(con.get(k, {}).get('write') for k in ('f2', 'f3', 'f4')), (r, con))
    e = str(api('ws', {'type': 'call_service', 'domain': 'number', 'service': 'set_value', 'service_data': {'entity_id': next(k for k in states() if k.startswith('number.garaz')), 'value': 10}})); time.sleep(2)
    check('dodatkowy falownik: polecenie wprost odrzucone, zero zapisów', 'wyłączony' in e and not any(writes(k) for k in ('f2', 'f3', 'f4')), (e, {k: writes(k)[:2] for k in SIM}))
    # tryb testów: polecenia dla wszystkich zestawów, nic nie wychodzi
    tr = lambda: call('fleet_get').get('trial') or {}
    before = {k: len(writes(k)) for k in SIM}; v = tr(); check('tryb testów: dwa zestawy', v.get('on') is True and [x['name'] for x in v['sets']] == ['Zestaw A', 'Zestaw B'], v)
    sw = lambda e, on: api('ws', {'type': 'call_service', 'domain': 'switch', 'service': 'turn_on' if on else 'turn_off', 'service_data': {'entity_id': e}})
    tm = lambda e, t: api('ws', {'type': 'call_service', 'domain': 'time', 'service': 'set_value', 'service_data': {'entity_id': e, 'time': t}})
    f = lambda t: time.strftime('%H:%M:00', time.localtime(t)); t0 = time.time(); before = {k: len(writes(k)) for k in SIM}
    val = lambda v: {i['name']: [x['value'] for x in i['steps']] for x in v['sets'] for i in x['inverters']}
    v = until(lambda: (lambda v: v if v.get('kind') == 'sell' else None)(tr()), 5) or tr()
    check('tryb testów, sprzedaż: 5 kW i 5,4 kW, tempo wspólne, moc z falowników', [(x['action'], x['w']) for x in v['sets']] == [('sell', 5000), ('sell', 5400)] and val(v)['Garaż'] == ['Export First', '5400 W'], v)
    check('tryb testów: podrzędny bez własnego polecenia', val(v)['Stodoła'] == [] and 'Garaż' in v['sets'][1]['inverters'][1]['note'], v)
    call('inverters_trial', export_kw='8'); v = tr(); check('tryb testów: limit oddawania obejmuje panele', v['export_kw'] == 8.0 and v['sets'][0]['action'] != 'grid' and 'limi' in v['sets'][0]['why'].lower(), v); call('inverters_trial', export_kw='')
    sw('switch.bms_bateria_sprzedaz_1', False); tm('time.bms_start_grid_charge', f(t0 - 1800)); tm('time.bms_stop_grid_charge', f(t0 + 3600)); sw('switch.bms_ladowanie_z_sieci_1', True)
    v = until(lambda: (lambda v: v if v.get('kind') == 'grid' else None)(tr()), 10) or tr(); check('tryb testów, ładowanie z sieci: oba zestawy, nikt nie sprzedaje', [x['action'] for x in v['sets']] == ['grid', 'grid'] and val(v)['Garaż'] == [f"{v['sets'][1]['w'] // 52} A", 'Disabled'], v)
    SIM['f4'].drop_next = 10 ** 9; v = until(lambda: (lambda v: v if v.get('stop') else None)(tr()), 150) or tr(); check('tryb testów: podrzędny zamilkł, wszystkie zestawy stają', 'Zestaw B' in v['stop'] and {x['action'] for x in v['sets']} == {'normal'}, v); SIM['f4'].drop_next = 0
    until(lambda: not tr().get('stop'), 90); sw('switch.bms_ladowanie_z_sieci_1', False)
    check('tryb testów: wpisy w dzienniku i zero nowych zapisów do dodatkowych', any('sieci' in e['text'] for e in tr()['log']) and {k: len(writes(k)) for k in SIM if k != 'f1'} == {k: n for k, n in before.items() if k != 'f1'}, (tr()['log'], before))
    api('planner', {'tariff': 'pge_g12w', 'capacity': 10, 'charge_w': 3000, 'discharge_w': 5000}); time.sleep(6)
    check('ponowny zapis ustawień planera nie bierze innego falownika', call('fleet_get').get('main') == 'f1')
    # awaria i powrót
    SIM['f4'].drop_next = 10 ** 9                      # logger przestaje odpowiadać
    async def nowy():
        n = LoggerSim(serial=2712345674); await n.start(); regs(n, *STAN['f4']); return n
    SIM['f4x'] = asyncio.run_coroutine_threadsafe(nowy(), LOOP).result(10)
    p = call('inverters_probe', host='127.0.0.1', port=SIM['f4x'].port, brand='deye', replace='f4'); r = call('inverters_edit', id='f4', token=p.get('token')); time.sleep(6)
    c = call('fleet_get'); check('zmiana adresu: ten sam falownik pod nowym portem, dalej czyta', r.get('id') == 'f4' and next(i for i in c['config']['inverters'] if i['id'] == 'f4')['name'] == 'Stodoła' and until(lambda: live()['totals']['pv_kw'] == 23.5, 90), (p, r, live().get('totals')))
    r = call('inverters_edit', id='f2', name='Dach północ', kwp='8', meter='f1'); c = call('fleet_get')
    check('zmiana nazwy i mocy paneli', next(i for i in c['config']['inverters'] if i['id'] == 'f2')['name'] == 'Dach północ' and next(i for i in c['config']['inverters'] if i['id'] == 'f2')['kwp'] == 8.0, r)
    # restart
    A.send_signal(signal.SIGTERM); A.wait(30); A = app(); api('login', {'password': 'testtest1'})
    L = until(lambda: (lambda a: a if (a.get('totals') or {}).get('pv_kw') == 23.5 else None)(live()), 90) or live()
    check('po restarcie wszystkie falowniki wracają same', len(L.get('inverters') or []) == 4 and L['totals'].get('load_kw') == 9.5, L.get('totals'))
    b = call('backup_make', parts=['settings', 'config']); check('kopia obejmuje dodatkowe falowniki', 'extra' in json.dumps(b) or b.get('data') or b.get('file') or b.get('name'), str(b)[:300])
    if '--zostaw' not in sys.argv:
        check('głównego nie da się usunąć', 'steruje EMS' in str(call('inverters_remove', id='f1')))
        r = call('inverters_remove', id='f3'); time.sleep(3); L = live(); check('usunięcie głównego w zestawie B: zostaje jeden samodzielny, bez śladu encji', r.get('ok') and [i['id'] for i in L['inverters']] == ['f1', 'f2', 'f4'] and not [k for k in states() if '.garaz_' in k], (r, L.get('inverters')))
        call('inverters_remove', id='f2'); call('inverters_remove', id='f4'); time.sleep(12); check('po usunięciu wszystkich wraca zwykły schemat', live().get('inverters') == [], live())
        check('przez cały czas żadnego zapisu do dodatkowych falowników', not any(writes(k) for k in SIM if k != 'f1'), {k: writes(k)[:2] for k in SIM})
    log = open(D + '/app.log').read(); tb = 'Traceback' in log; check('dziennik bez wyjątków', not tb, log[log.find('Traceback') - 300:][:1500] if tb else '')
    print(f'\n{"WSZYSTKO OK" if not BAD else "BŁĘDY: " + ", ".join(BAD)}', flush=True)
    if '--zostaw' in sys.argv:
        print('GOTOWE', flush=True)
        while not os.path.exists(D + '/stop'): time.sleep(1)
finally:
    A.send_signal(signal.SIGTERM)
    try: A.wait(20)
    except Exception: A.kill()
sys.exit(1 if BAD else 0)
