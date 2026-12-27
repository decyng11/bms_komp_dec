"""Cały EMS (wersja samodzielna) na jednym udawanym falowniku: python3 tests/system/scenariusz.py ems_goodwe_et 1  (ok. 6 minut)"""
import os
REPO=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PI=os.environ.get('EMS_PI') or os.path.join(os.path.dirname(REPO),'ems-pi')      # folder wersji samodzielnej (paczka ems-pi)
TMP=os.environ.get('EMS_E2E_TMP','/tmp/ems-e2e')
import sys, os, json, time, subprocess, http.cookiejar, urllib.request, shutil, signal
NAME, IDX = sys.argv[1], int(sys.argv[2])
D=f'{TMP}/{NAME}'; shutil.rmtree(D,ignore_errors=True); os.makedirs(D)
PORT=21000+IDX; ENV={**os.environ,'MOCKP':str(22000+IDX),'HOLDF':D+'/hold'}
for k in list(ENV):
    if 'proxy' in k.lower(): ENV.pop(k)
op=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(p,d=None,t=95):
    rq=urllib.request.Request(f'http://127.0.0.1:{PORT}/api/{p}',data=json.dumps(d).encode() if d is not None else None,headers={'Content-Type':'application/json'})
    try:
        with op.open(rq,timeout=t) as r: return json.loads(r.read() or b'null')
    except urllib.error.HTTPError as e: return {'http':e.code,'body':e.read()[:300].decode()}
def states():
    with op.open(f'http://127.0.0.1:{PORT}/api/events',timeout=10) as r:
        line=b''
        while b'{' not in line: line=r.readline()
    d=json.loads(line[line.index(b'{'):]); return d.get('states') or d
def st(e): return (states().get(e) or {})
def call(dom,srv,data): return api('ws',{"type":"call_service","domain":dom,"service":srv,"service_data":data})
def world(**k):
    global WO; WO={**WO,**k}; json.dump(WO,open(D+'/w.tmp','w')); os.replace(D+'/w.tmp',D+'/world')
def ph():
    for _ in range(10):
        try: return json.load(open(D+'/st'))
        except Exception: time.sleep(0.1)
WO={'pv':0,'load':900,'soc':55}; world()
R=[]
def check(n,ok,x=''):
    R.append((n,bool(ok))); print(('OK   ' if ok else 'FAIL ')+n+('' if ok else '  '+str(x)[:600]),flush=True)
def until(f,t=30):
    t0=time.time(); v=None
    while time.time()-t0<t:
        try: v=f()
        except Exception as e: v=None
        if v: return v
        time.sleep(1)
    return v
phys=subprocess.Popen([sys.executable,REPO+'/tests/system/falownik_fizyka.py',NAME,D],stdout=open(D+'/phys.log','w'),stderr=subprocess.STDOUT)
def app():
    p=subprocess.Popen([sys.executable,REPO+'/tests/system/uruchom_ems.py','--port',str(PORT),'--data',D+'/data'],cwd=PI,env=ENV,stdout=open(D+'/app.log','a'),stderr=subprocess.STDOUT)
    until(lambda: api('status') is not None,40); return p
until(lambda: os.path.exists(D+'/port')); time.sleep(1); P=json.load(open(D+'/port'))
A=app()
try:
    api('setup',{"password":"testtest1"})
    r=api('inverter',{"host":"127.0.0.1","port":P['port'],"slave":P['unit'],"transport":"modbus_tcp","profile":NAME+".yaml"})
    api('location',{"lat":51.28,"lon":22.21,"planes":[{"kwp":6,"tilt":35,"azimuth":0}]}); api('planner',{"tariff":"pge_g12w","capacity":10,"charge_w":3000,"discharge_w":5000})
    S0=until(lambda: (lambda s: s if (s.get('select.inverter_ems_mode') or {}).get('state')=='Auto' and 'button.bms_test_sterowania' in s else None)(states()),60) or states()
    g=lambda k:(S0.get(k) or {}).get('state')
    ok=g('select.inverter_ems_mode')=='Auto' and float(g('sensor.inverter_battery') or 0)==55
    check('uruchomienie: falownik widoczny, tryb Auto, SOC 55%',ok,(g('select.inverter_ems_mode'),g('sensor.inverter_battery'),r))
    time.sleep(8); s=states(); f=lambda k:float(s[k]['state'])
    check('odczyt: bateria oddaje 900 W, sieć 0, dom 900',abs(f('sensor.inverter_battery_power')-900)<40 and abs(f('sensor.inverter_grid_power'))<40 and abs(f('sensor.inverter_load_power')-900)<30,[s[k]['state'] for k in('sensor.inverter_battery_power','sensor.inverter_grid_power','sensor.inverter_load_power')])
    check('odczyt niczego nie zapisał',ph()['writes']==0,ph())
    press=lambda n:call('button','press',{'entity_id':'button.bms_'+n})
    press('wlacz_ladowanie_siec'); time.sleep(3); check('tryb próbny: polecenie tylko w dzienniku',ph()['writes']==0,ph())
    r=api('write',{"allow":True,"confirm":True,"password":"testtest1"}); until(lambda: st('select.inverter_ems_mode').get('state')=='Auto',40); time.sleep(6)
    attr=lambda:next((x['attributes'].get('control_test') for x in states().values() if 'control_test' in (x.get('attributes') or {})),None) or {}
    # --- test sterowania: noc
    n0=ph()['writes']; r=call('bms_komp_dec','control_test',{}); until(lambda: attr().get('running') is True,40); T=until(lambda: (lambda a:a if a.get('running') is False else None)(attr()),220) or attr()
    x={s['name']:s['ok'] for s in T.get('steps',[])}
    check('test sterowania w nocy: sprzedaż, wstrzymanie i ładowanie działają',T.get('ok') is True and x.get('Sprzedaż z baterii') and x.get('Wstrzymanie baterii') and x.get('Ładowanie z sieci') and x.get('Powrót do pracy normalnej'),T)
    # --- test sterowania: dzień
    world(pv=4000); time.sleep(20); call('bms_komp_dec','control_test',{}); until(lambda: attr().get('running') is True,40); T=until(lambda: (lambda a:a if a.get('running') is False else None)(attr()),220) or attr()
    x={s['name']:s['ok'] for s in T.get('steps',[])}; check('test sterowania w dzień: blokada ładowania z PV działa',x.get('Blokada ładowania z PV') is True and T.get('ok') is True,T)
    # --- prawdziwe polecenia
    world(pv=0); call('switch','turn_off',{'entity_id':'switch.bms_brand_test_mode'}); time.sleep(7)
    r=press('wlacz_ladowanie_siec'); v=until(lambda:(lambda p:p if p['bat']>=2500 else None)(ph()),15); check('ładowanie z sieci 3 kW',v,(r,ph()))
    # --- ochrona przyłącza
    call('number','set_value',{'entity_id':'number.bms_grid_import_limit_kw','value':2.5}); v=until(lambda:(lambda p:p if 0<p['bat'] and p['grid']<=2550 else None)(ph()),75); check('ochrona przyłącza: pobór zjechał poniżej 2,5 kW, bateria dalej się ładuje',v,(ph(),st('number.inverter_ems_power_limit').get('state')))
    call('number','set_value',{'entity_id':'number.bms_grid_import_limit_kw','value':0}); 
    # --- nagłe wyłączenie EMS w trakcie ładowania i powrót
    time.sleep(11); A.send_signal(signal.SIGKILL); A.wait(); time.sleep(2); A=app(); api('login',{"password":"testtest1"}); time.sleep(12)
    m=until(lambda: st('select.inverter_ems_mode').get('state') in('Import AC','Auto') and st('select.inverter_ems_mode')['state'],40); check('po awarii EMS zna prawdziwy stan falownika',(m=='Import AC' and ph()['bat']>0) or (m=='Auto' and ph()['it'][0]=='auto' and 'foxess' in NAME),(m,ph()))
    r=press('wylacz_ladowanie_siec'); v=until(lambda:(lambda p:p if -945<=p['bat']<=-855 else None)(ph()),40); check('STOP po awarii: dom znowu z baterii, limity przywrócone',v,(r,ph()))
    r=press('sprzedaz_6000w'); v=until(lambda:(lambda p:p if p['bat']<=-2000 else None)(ph()),15); check('sprzedaż: polecenie wykonane albo zablokowane zakazem arbitrażu',v or 'zablokowana' in json.dumps(r,ensure_ascii=False).lower(),(r,ph())); print('     sprzedaż:',('wykonana' if v else json.dumps(r,ensure_ascii=False)[:160]))
    press('nadwyzka_9700w'); v=until(lambda:(lambda p:p if -945<=p['bat']<=-855 else None)(ph()),40); check('koniec sprzedaży',v,ph())
    # --- wstrzymanie baterii przez plan
    call('switch','turn_on',{'entity_id':'switch.bms_battery_hold'}); open(D+'/hold','w').close(); v=until(lambda:(lambda p:p if abs(p['bat'])<=60 and p['grid']>=800 else None)(ph()),40); check('wstrzymanie: bateria stoi, dom z sieci',v,(ph(),st('select.inverter_ems_mode').get('state')))
    world(pv=3000); v=until(lambda:(lambda p:p if p['bat']>=2000 else None)(ph()),40); check('wstrzymanie: nadwyżka PV dalej ładuje baterię',v,ph())
    world(pv=0); v=until(lambda:(lambda p:p if abs(p['bat'])<=60 else None)(ph()),40); check('wstrzymanie: po zachodzie bateria znowu czeka',v,ph())
    r=press('wlacz_ladowanie_siec'); v=until(lambda:(lambda p:p if p['bat']>=2500 else None)(ph()),15); time.sleep(12); check('ważniejsze polecenie (ładowanie) wygrywa ze wstrzymaniem',v and ph()['bat']>=2500,ph())
    press('wylacz_ladowanie_siec'); v=until(lambda:(lambda p:p if abs(p['bat'])<=60 else None)(ph()),40); check('po ładowaniu wstrzymanie wraca',v,ph())
    os.remove(D+'/hold'); v=until(lambda:(lambda p:p if -945<=p['bat']<=-855 else None)(ph()),40); check('koniec wstrzymania: dom z baterii',v,ph())
    # --- blokada PV i zerwana łączność
    world(pv=4000); press('zablokuj_ladowanie'); v=until(lambda:(lambda p:p if p['bat']<=60 and p['grid']<=-2500 else None)(ph()),15); check('blokada: PV do sieci, bateria nie oddaje do sieci',v and ph()['bat']>=-60,ph())
    world(mute=True); time.sleep(4); r=press('odblokuj_ladowanie'); time.sleep(25); world(mute=False)
    v=until(lambda:(lambda p:p if p['bat']>=2500 else None)(ph()),200); check('STOP w czasie przerwy w łączności: ponowiony sam',v,(ph(),st('select.inverter_ems_mode').get('state')))
    world(pv=0); time.sleep(12); a=ph()['writes']; time.sleep(20); check('w pracy normalnej nic nie jest zapisywane w kółko',ph()['writes']==a,(a,ph()))
    log=open(D+'/app.log').read(); tb=[x for x in log.split('Traceback (most')[1:] if 'HomeAssistantError: Sprzedaż zablokowana' not in x and 'Timeout' not in x and 'CancelledError' not in x and 'nie odpowiada' not in x]; check('bez wyjątków w dzienniku programu',not tb,tb[:1])
except Exception as e:
    import traceback; traceback.print_exc(); check('scenariusz bez wyjątku',False,repr(e))
finally:
    for q in (A,phys): q.kill()
bad=[n for n,o in R if not o]; print(f'WYNIK {NAME}: {len(R)-len(bad)}/{len(R)}')
