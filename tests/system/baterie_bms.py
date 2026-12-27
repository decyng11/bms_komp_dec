"""Baterie BMS w całym EMS (wersja samodzielna) na udawanych BMS-ach: python3 tests/system/baterie_bms.py
Dwa serwery i broker MQTT: Gateway czyta dwie baterie po kablu (pseudoterminal) i przez konwerter, Remote odbiera jedną z nich.
Sprawdza próbę, dodanie, encje i osobne urządzenia w MQTT, zerwanie i powrót, restart serwera i brokera, usunięcie."""
import asyncio, http.cookiejar, json, os, shutil, signal, subprocess, sys, threading, time, urllib.request
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PI = os.environ.get('EMS_PI') or os.path.join(os.path.dirname(REPO), 'ems-pi')
D = os.environ.get('EMS_E2E_TMP', '/tmp/ems-e2e') + '/baterie'; shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
os.chdir(REPO + '/tests/python'); sys.path.insert(0, '.')
import direct_env; direct_env.install()
from bms_sim import Bms, Bus
from logger_sim import LoggerSim
MQ = 21883; ENV = {**{k: v for k, v in os.environ.items() if 'proxy' not in k.lower()}, 'HOLDF': D + '/hold'}
LOOP = asyncio.new_event_loop(); threading.Thread(target=LOOP.run_forever, daemon=True).start()
def on(c, t=10): return asyncio.run_coroutine_threadsafe(c, LOOP).result(t)
X = {'jbd': Bms('jbd'), 'pyl': Bms('pylontech', 2), 'pyl3': Bms('seplos_v2', 0)}
BUS = on(Bus(X['jbd']).pty()); BUS2 = on(Bus(X['pyl']).tcp())
LOG = on(LoggerSim(serial=2712345671).start('127.0.0.1'))
LOG.regs.update({0: 5, 20: 0xD4C0, 21: 1, 672: 1000, 673: 1000, 588: 66, 590: 0, 625: 0, 636: 500, 529: 50, 587: 5200, 142: 1, 145: 1, 146: 255})
BAD = []
def check(n, ok, x=''):
    if not ok: BAD.append(n)
    print(('OK   ' if ok else 'FAIL ') + n + ('' if ok else '  ' + str(x)[:900]), flush=True)
def until(f, t=30):
    t0, v = time.time(), None
    while time.time() - t0 < t:
        try: v = f()
        except Exception: v = None
        if v: return v
        time.sleep(0.5)
    return v

class Srv:
    def __init__(self, name, port):
        self.name, self.port = name, port; self.op = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())); self.start()
        self.api('setup', {'password': 'testtest1'})
        self.api('inverter', {'host': '127.0.0.1', 'port': LOG.port, 'slave': 1, 'transport': 'tcp', 'profile': 'Auto'}); self.api('location', {'lat': 51.28, 'lon': 22.21, 'planes': []})
        self.api('planner', {'tariff': 'pge_g12w', 'capacity': 10, 'charge_w': 3000, 'discharge_w': 5000})
    def start(self):
        self.p = subprocess.Popen([sys.executable, REPO + '/tests/system/uruchom_ems.py', '--port', str(self.port), '--data', f'{D}/{self.name}'], cwd=PI, env={**ENV, 'MOCKP': str(self.port + 900)}, stdout=open(f'{D}/{self.name}.log', 'a'), stderr=subprocess.STDOUT); until(lambda: self.api('status') is not None, 40)
    def stop(self): self.p.send_signal(signal.SIGTERM); self.p.wait(60)
    def api(self, p, d=None, t=130):
        rq = urllib.request.Request(f'http://127.0.0.1:{self.port}/api/{p}', data=json.dumps(d).encode() if d is not None else None, headers={'Content-Type': 'application/json'})
        try:
            with self.op.open(rq, timeout=t) as r: return json.loads(r.read() or b'null')
        except urllib.error.HTTPError as e: return {'http': e.code, 'body': e.read()[:400].decode()}
    def bat(self, op, **d):
        r = self.api('ws', {'type': 'call_service', 'domain': 'bms_komp_dec', 'service': 'batteries', 'service_data': {'op': op, **d}, 'return_response': True}); return (r.get('result') or r).get('response', r)
    def states(self):
        with self.op.open(f'http://127.0.0.1:{self.port}/api/events', timeout=10) as r:
            line = b''
            while b'{' not in line: line = r.readline()
        d = json.loads(line[line.index(b'{'):]); return d.get('states') or d
def broker(): return subprocess.Popen(['mosquitto', '-c', D + '/mq.conf'], stdout=open(D + '/mq.log', 'a'), stderr=subprocess.STDOUT)
open(D + '/mq.conf', 'w').write(f'listener {MQ} 127.0.0.1\nallow_anonymous true\npersistence false\n')
def topics(sec=4):
    out = subprocess.run(['mosquitto_sub', '-p', str(MQ), '-t', '#', '-v', '-W', str(sec)], capture_output=True, text=True).stdout
    return dict(x.split(' ', 1) for x in out.splitlines() if ' ' in x)

mq = broker(); time.sleep(1); A = B = None
try:
    A = Srv('gateway', 21981)
    check('EMS działa', until(lambda: 'switch.bms_bms_tab' in A.states(), 60))
    check('zakładka domyślnie wyłączona', A.states()['switch.bms_bms_tab']['state'] == 'off'); L = A.bat('live'); check('bez baterii', L['bats'] == [] and L['total']['n'] == 0, L)
    s = A.bat('scan', src='ble'); check('Bluetooth: czytelny powód', s['rows'] == [] and 'Bluetooth' in s['why'], s); print('   ', s['why'])
    p = A.bat('probe', src='cable', via='serial', port=BUS.path, proto=''); check('kabel: BMS wykryty sam', p.get('ok') and p['cfg']['proto'] == 'jbd', p); g = A.bat('add', token=p['token'], name='Garaż', kwh='')['id']
    p = A.bat('probe', src='cable', via='tcp', host='127.0.0.1', port=BUS2.port, proto='pylontech', addr='2'); check('konwerter: Pylontech', p.get('ok') and len(p['s']['cells']) == 15, p); y = A.bat('add', token=p['token'], name='Pylon', kwh='3.5')['id']
    check('obie na żywo', until(lambda: A.bat('live')['total']['live'] == 2)); st = until(lambda: (lambda s: s if s.get('sensor.bateria_bms_garaz_stan_naladowania', {}).get('state') == '100.0' else None)(A.states()), 20) or A.states()
    ids = sorted(k for k in st if 'bateria_bms_' in k); check('encje', 'sensor.bateria_bms_razem_stan_naladowania' in ids and 'sensor.bateria_bms_pylon_napiecie' in ids and not any('_ogniwo_0' in i for i in ids), ids); print('   ', len(ids), 'encji')
    check('odczyt encji', st['sensor.bateria_bms_garaz_stan_naladowania']['state'] in ('100', '100.0') and st['sensor.bateria_bms_pylon_napiecie']['state'] == '50.98' and st['binary_sensor.bateria_bms_pylon_polaczenie']['state'] == 'on', {k: st[k]['state'] for k in ids})
    # MQTT
    check('Gateway bez MQTT odmawia', 'MQTT' in str(A.bat('options', share=True))); r = A.api('mqtt', {'enabled': True, 'host': '127.0.0.1', 'port': MQ, 'user': '', 'password': '', 'control': False}); check('MQTT włączone', until(lambda: A.api('status')['mqtt']['status'] == 'połączone'), r)
    o = A.bat('options', share=True, gw_name='Malina'); check('Gateway włączony', o.get('ok'), o); time.sleep(4); T = topics(); raw = [k for k in T if k.startswith('ems_bms/')]; json.dump(T, open(D + '/tematy.json', 'w')); check('Gateway nadaje', len(raw) == 1 and len(json.loads(T[raw[0]])['bats']) == 2, raw)
    cf = {k: json.loads(v) for k, v in T.items() if k.endswith('/config') and v.startswith('{')}; dev = {json.dumps(v['device'].get('identifiers')): v['device']['name'] for v in cf.values()}; check('w Home Assistancie: osobne urządzenie na baterię', {'BMS Garaż', 'BMS Pylon', 'BMS razem'} <= set(dev.values()), dev)
    # Remote
    B = Srv('remote', 21982); until(lambda: 'switch.bms_bms_tab' in B.states(), 60)
    B.api('mqtt', {'enabled': True, 'host': '127.0.0.1', 'port': MQ, 'user': '', 'password': '', 'control': False}); until(lambda: B.api('status')['mqtt']['status'] == 'połączone')
    s = B.bat('scan', src='mqtt'); check('Remote widzi obie', sorted(r['name'] for r in s['rows']) == ['Garaż', 'Pylon'] and all(r['live'] and r['gw_name'] == 'Malina' for r in s['rows']), s); row = next(r for r in s['rows'] if r['name'] == 'Pylon')
    p = B.bat('probe', src='mqtt', gw=row['gw'], bid=row['bid']); check('Remote czyta', p.get('ok') and p['s']['voltage'] == 50.98, p); z = B.bat('add', token=p['token'], name='Zdalna')['id']; check('Remote na żywo', until(lambda: B.bat('live')['total']['live'] == 1))
    # awarie
    X['pyl'].mute = True; check('zamilkła: Gateway to widzi', until(lambda: not next(b for b in A.bat('live')['bats'] if b['id'] == y)['ok'], 60)); check('zamilkła: Remote też', until(lambda: not B.bat('live')['bats'][0]['ok'], 60), B.bat('live')['bats'][0]); print('   ', B.bat('live')['bats'][0]['err'])
    check('encje niedostępne', until(lambda: A.states()['sensor.bateria_bms_pylon_napiecie']['state'] == 'unavailable', 10)); X['pyl'].mute = False; check('wraca sama w obu', until(lambda: B.bat('live')['total']['live'] == 1 and A.bat('live')['total']['live'] == 2, 90), A.bat('live')['bats'])
    mq.terminate(); mq.wait(); check('broker padł: Remote mówi o tym', until(lambda: not B.bat('live')['bats'][0]['ok'], 90)); mq = broker(); check('broker wrócił: znów na żywo', until(lambda: B.bat('live')['total']['live'] == 1, 60), B.bat('live')['bats'][0])
    e0 = A.bat('live')['bats']; A.stop(); A.start(); A.api('login', {'password': 'testtest1'}); check('po restarcie serwera czyta sam', until(lambda: A.bat('live')['total']['live'] == 2, 60)); check('Remote przeżył restart Gatewaya', until(lambda: B.bat('live')['total']['live'] == 1, 60))
    h = A.bat('history'); check('historia', all(len(b['h']) >= 1 for b in h['bats']), h)
    A.bat('remove', id=y); time.sleep(5); check('usunięta znika z encji', not any('_pylon_' in k for k in A.states())); T = topics(); base = next(iter(cf)).split('/')[2]; left = [k for k in T if f'/{base}/' in k and 'bateria_bms_pylon' in k]; check('i z Home Assistanta (MQTT)', any(f'/{base}/' in k and 'bateria_bms_garaz' in k for k in T) and not left, left[:4]); check('Remote wie, że jej nie ma', until(lambda: 'nie ma już' in B.bat('live')['bats'][0]['err'], 60), B.bat('live')['bats'][0])
    check('do falownika nic nie zapisano', not [x for x in LOG.log if x[0] in (6, 16)])
    for s in (A, B):
        t = open(f'{D}/{s.name}.log').read(); check(f'dziennik {s.name} bez błędów', 'Traceback' not in t and ' ERROR ' not in t, t[-1500:])
finally:
    for s in (A, B):
        if s and s.p.poll() is None: s.stop()
    mq.terminate()
print('BŁĘDY:', BAD) if BAD else print('BATERIE BMS SYSTEM OK'); os._exit(bool(BAD))
