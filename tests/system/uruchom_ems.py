"""Uruchamia wersję samodzielną z udawanymi serwerami pogody i cen oraz krótszymi czasami oczekiwania (tylko do prób)."""
import os
REPO=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PI=os.environ.get('EMS_PI') or os.path.join(os.path.dirname(REPO),'ems-pi')      # folder wersji samodzielnej (paczka ems-pi)
TMP=os.environ.get('EMS_E2E_TMP','/tmp/ems-e2e')
import os
MP=int(os.environ['MOCKP'])
# Udawane serwery PSE, forecast.solar i Open-Meteo tylko na czas testu
import sys, json, asyncio, runpy
from datetime import datetime, timedelta, date
from aiohttp import web
sys.path[:0]=[PI+'/shim',PI+'/app',PI]
async def pse(r):
    import re
    m=re.search(r"\d{4}-\d\d-\d\d",r.query_string); d=m.group(0) if m else date.today().isoformat()
    base=datetime.fromisoformat(d)
    return web.json_response({"value":[{"business_date":d,"dtime":(base+timedelta(minutes=15*(i+1))).strftime('%Y-%m-%d %H:%M:%S'),"period":f"{i//4:02d}:{i%4*15:02d} - {(i+1)//4:02d}:{(i+1)%4*15:02d}","rce_pln":200+600*(17<=i//4<21)} for i in range(96)]})
async def fs(r):
    out={}
    for off in (0,1):
        d=(date.today()+timedelta(days=off)).isoformat()
        for h in range(8,16): out[f"{d} {h:02d}:00:00"]=1500
    return web.json_response({"result":out})
async def om(r):
    days=[(date.today()+timedelta(days=i)).isoformat() for i in range(7)]
    return web.json_response({"current":{"temperature_2m":-2,"weather_code":3,"cloud_cover":80},"daily":{"time":days,"weather_code":[0,3,61,71,2,45,95],"temperature_2m_max":[1]*7,"temperature_2m_min":[-5]*7,"precipitation_sum":[0]*7,"cloud_cover_mean":[50]*7}})
async def serve():
    a=web.Application(); a.router.add_get('/pse',pse); a.router.add_get('/fs/{t:.*}',fs); a.router.add_get('/om',om)
    r=web.AppRunner(a); await r.setup(); await web.TCPSite(r,'127.0.0.1',MP).start()
import threading
def bg():
    loop=asyncio.new_event_loop(); loop.run_until_complete(serve()); loop.run_forever()
threading.Thread(target=bg,daemon=True).start()
from homeassistant.components.forecast_solar import energy; energy.BASE_URL=f'http://127.0.0.1:{MP}/fs'
import app.weather; app.weather.URL=f'http://127.0.0.1:{MP}/om'
import custom_components.bms_komp_dec.pricefeed as pf; pf.PSE_URL=f'http://127.0.0.1:{MP}/pse'
for k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy'):
    import os; os.environ.pop(k,None)

import custom_components.bms_komp_dec.ctltest as ct, custom_components.bms_komp_dec.batteryhold as bh, custom_components.bms_komp_dec.direct.maps as mp
ct.MAP_POLL_S, ct.MAP_WAIT_S, ct.MAP_CHARGE_WAIT_S, ct.MAP_SETTLE_S = 1.0, 30.0, 30.0, 8.0
bh.MIN_WRITE_GAP_S = 3.0
HF=os.environ['HOLDF']
bh.hold_now = lambda plan, now: os.path.exists(HF)
_l=mp.load
def load(f):
    m=_l(f); m.connect.update(wait=0, gap=0, poll=5); return m
mp.load=load
runpy.run_module('app',run_name='__main__')
