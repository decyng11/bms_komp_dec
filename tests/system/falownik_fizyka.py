"""Falowniki z „fizyką”: moc baterii i sieci wynika z rejestrów sterujących według opisów producentów (napisane osobno, bez map EMS)."""
import os
REPO=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PI=os.environ.get('EMS_PI') or os.path.join(os.path.dirname(REPO),'ems-pi')      # folder wersji samodzielnej (paczka ems-pi)
TMP=os.environ.get('EMS_E2E_TMP','/tmp/ems-e2e')

import sys, asyncio, json, time, struct
sys.path.insert(0,REPO+'/tests/python')
import re
src=open(REPO+'/tests/python/test_maps.py',encoding='utf-8').read()
from modbus_sim import ModbusSim, sunspec, s16, be32, le32, be64, f32be, f32le, text
import modbus_sim
# wypełnienia początkowe (same rejestry) z testu
a=src.index('def fill(s, u, kind, d)') if 'def fill(s, u, kind, d)' in src else src.index('def fill('); b=src.index('# (mapa, urządzenie')
exec(src[a:b]); exec(src[src.index('CASES = ['):src.index('NO_FLOOR')])
S=lambda v:v-65536 if v>32767 else v
def S32(h,l): v=h<<16|l; return v-(1<<32) if v>>31 else v
F=lambda lo,hi: struct.unpack('>f',struct.pack('>HH',hi,lo))[0]
class W: pv=0; load=900; soc=55.0
AUTO=lambda c=5000,d=5000:('auto',c,d)
def ctl(n,s,u,age):
    """Zwraca zamiar: ('auto', maks. ładowanie, maks. rozładowanie) | ('bat', W; + ładuje) | ('ac', W; + pobór falownika z sieci) | ('grid', W na liczniku)"""
    h=s.h[u]
    if n=='ems_huawei_sun2000':
        c=h[47075]<<16|h[47076]; d=h[47077]<<16|h[47078]
        if h[47100]==1: return ('bat',(h[47247]<<16|h[47248]) if h[47087] else W.pv)
        if h[47100]==2: return ('bat',-min(d,h[47249]<<16|h[47250]))
        return AUTO(c,d)
    if n=='ems_sungrow_sh':
        c,d=h[33046]*10,h[33047]*10
        if h[13049]==2 and h[13050]==0xAA: return ('bat',min(c,h[13051]))
        if h[13049]==2 and h[13050]==0xBB: return ('bat',-min(d,h[13051]))
        return AUTO(c,d)
    if n=='ems_sigenergy':
        c=h[40032]<<16|h[40033]; d=h[40034]<<16|h[40035]
        if h[40029]!=1: return AUTO()
        return {3:('bat',c),4:('bat',c),5:('bat',-d),6:('bat',-d),2:AUTO(c,d),1:('bat',0)}[h[40031]]
    if n.startswith('ems_foxess'):
        e,p,l,sz={'ems_foxess_h3':(44000,44002,41007,2),'ems_foxess_h1':(44000,44002,41007,1),'ems_foxess_h3_smart':(46001,46003,46607,2)}[n]
        c,d=h[l]*20,h[l+1]*20; pw=S32(h[p],h[p+1]) if sz==2 else S(h[p])
        if h[e]==1 and age(e)<h[e+1]: return ('ac',-pw,c,d)
        return AUTO(c,d)
    if n=='ems_solax_hybrid':
        r=[h.get(0x7C+k,0) for k in range(15)]; t={1:r[6],7:r[12]}.get(r[0],0); on=r[0] and age(0x7C)<(t or 1)
        s.put(1,'I',256,r[0] if on else 0); s.put(1,'H',139,h.get(0x1F,0))
        if on and r[0]==1: return ('ac',S32(r[3],r[2]),9e9,9e9)
        if on and r[0]==7: return AUTO(5000,0)
        return AUTO(0 if h.get(0x1F,0)==1 else 5000,5000)
    if n=='ems_goodwe_et':
        m,p=h[47511],h[47512]
        return {1:AUTO(),2:('bat',p+W.pv),3:('bat',-p),4:('bat',p+W.pv),5:('bat',-p),8:('bat',0)}[m]
    if n.startswith('ems_growatt'):
        if h[30407]==1 and h[30100]==1 and age(30407)<h[30408]*60:
            pc=S(h[30409]); r=(h[30016]<<16|h[30017])/10; w=pc*r/100
            return ('bat',w if w<=0 or h[30410]==1 else min(w,W.pv))
        return AUTO()
    if n=='ems_solaredge':
        c,d=F(h[0xE00E],h[0xE00F]),F(h[0xE010],h[0xE011])
        if h[0xE004]!=4 or age(0xE00D)>(h[0xE00C]<<16|h[0xE00B]): return AUTO()
        return {3:('bat',c if h[0xE005]==1 else min(c,W.pv)),4:('bat',-d),7:AUTO(c,d),0:('bat',0)}[h[0xE00D]]
    if n=='ems_fronius_gen24':
        b=FRO[124]; mx=h[b+2]; m=h[b+5]; o=S(h[b+12])/10000 if m&2 else 1; i=S(h[b+13])/10000 if m&1 else 1
        if o<0: return ('bat',-o*mx if h[b+17] else W.pv)
        if i<0: return ('bat',i*mx)
        return AUTO(i*mx,o*mx)
    if n=='ems_kostal_plenticore':
        if age(1034)<30: return ('bat',-F(h[1034],h[1035]))
        return AUTO(F(h[1038],h[1039]) if age(1038)<30 else 5000, F(h[1040],h[1041]) if age(1040)<30 else 5000)
    if n=='ems_sma_hybrid':
        if age(40236)>60 or 40236 not in h: return AUTO()
        g=lambda a:h[a]<<16|h[a+1]
        return {2289:('bat',g(40795)),2290:('bat',-g(40799)),2424:AUTO(g(40795),g(40799))}[g(40236)]
    if n=='ems_solis_hybrid':
        if h[43135] and age(43135)<h[43282]*60: return ('bat',h[43136]*10 if h[43135]==1 else -h[43129]*10)
        return AUTO(h[43117]*5,h[43118]*5)
    if n.startswith('ems_solinteg'):
        c,d=h[52601]*10,h[52603]*10
        if h[50000]==771: return ('bat',max(-d,min(c,-S(h[50207])*10)))
        assert h[50000] in (257,258,259),h[50000]
        return AUTO(c,d)
    if n=='ems_saj_h2':
        r=h[0x8F01]; c,d=h[0x364D]*r/1000,h[0x364E]*r/1000
        if h[0x3647]==3: return {0:('bat',0),1:('bat',-min(d,h[0x363A]*r/1000)),2:('bat',min(c,h[0x3639]*r/1000,h[0x3637]*r/1000+W.pv))}[h[0x3636]]
        return AUTO(c,d)
    if n=='ems_alphaess_smile':
        ap=32000-(h[2177]<<16|h[2178])
        if h[2176]!=1 or age(2176)>(h[2183]<<16|h[2184]): return AUTO()
        return {2:('bat',ap),1:AUTO(ap,0),19:AUTO(0,5000)}[h[2181]]
    if n=='ems_solplanet_ash': return ('bat',-S(h[1152])) if h[1103]==4 else AUTO()
    if n=='ems_victron_gx':
        mc,md=S(h[2705]),h[2704]
        return ('grid',S(h[2700]),5000 if mc<0 else mc*50,5000 if md==65535 else md*10)
def flow(it):
    P=5000
    if it[0]=='auto': x=W.pv-W.load; b=min(x,it[1]) if x>0 else max(x,-it[2])
    elif it[0]=='bat': b=it[1]
    elif it[0]=='ac': b=max(-it[3],min(it[2],it[1]+W.pv))
    else: b=max(-it[3],min(it[2],it[1]-W.load+W.pv))
    b=max(-P,min(P,b))
    if W.soc>=100: b=min(0,b)
    if W.soc<=12: b=max(0,b)
    return round(b), round(W.load+b-W.pv)          # bateria (+ ładuje), sieć (+ pobór)
STR={'ems_huawei_sun2000':[('H',32017,100),('H',32019,100)],'ems_sungrow_sh':[('I',5011,10),('I',5013,10)],'ems_foxess_h3':[('H',31001,10),('H',31004,10)],'ems_foxess_h1':[('H',31001,10),('H',31004,10)],'ems_foxess_h3_smart':[('H',39071,100),('H',39073,100)],
 'ems_solax_hybrid':[('I',5,10),('I',6,10)],'ems_goodwe_et':[('H',35104,10),('H',35108,10)],'ems_growatt_tlxh':[('I',3004,10),('I',3008,10)],'ems_growatt_sph':[('I',4,10),('I',8,10)]}
BC={'ems_goodwe_et':('H',35181,-1/20),'ems_solax_hybrid':('I',21,1/20),'ems_foxess_h1':('H',31021,-1/20),'ems_foxess_h3':('H',31035,-1/20),'ems_alphaess_smile':('H',257,-1/20),'ems_victron_gx':('I',841,1/5.12)}
def show(n,s,u,b,g):
    if n in BC: s.put(u,BC[n][0],BC[n][1],s16(round(b*BC[n][2])))
    if n=='ems_solis_hybrid': s.put(u,'I',33134,abs(round(b/5.12)))
    if n=='ems_kostal_plenticore': s.put(u,'H',190,f32le(-b/200))
    for k,(kd,ad,sc) in enumerate(STR.get(n,())): s.put(u,kd,ad,round(W.pv/400*sc) if k==0 else 0)
    pv,load,soc=W.pv,W.load,round(W.soc); H=lambda a,w:s.put(u,'H',a,w); I=lambda a,w:s.put(u,'I',a,w); up=lambda x:max(0,round(x))
    if n=='ems_huawei_sun2000': H(37760,soc*10);H(37765,be32(b));H(37113,be32(-g));H(32064,be32(pv))
    elif n=='ems_sungrow_sh': I(13022,soc*10);I(13021,s16(abs(b)));I(13020,s16(-b//200));I(13000,2 if b>0 else 4);I(13009,le32(-g));I(5016,le32(pv));I(13007,le32(load))
    elif n=='ems_sigenergy': H(30014,soc*10);H(30037,be32(b));H(30005,be32(g));H(30035,be32(pv))
    elif n in('ems_foxess_h3','ems_foxess_h1'):
        a=(31038,31036) if n.endswith('h3') else (31024,31022); H(a[0],soc);H(a[1],s16(-b));H(31002,pv);H(31005,0)
        if n.endswith('h3'): H(31026,[s16(-g),0,0])
        else: H(31014,s16(-g))
    elif n=='ems_foxess_h3_smart': H(37612,soc);H(39237,be32(-b));H(38816,[*be32(-g*10),0,0,0,0]);H(39279,[*be32(pv),0,0])
    elif n=='ems_solax_hybrid': I(28,soc);I(22,s16(b));I(70,le32(-g));I(10,[pv,0]);I(292,0)
    elif n=='ems_goodwe_et': H(37007,soc);H(35182,be32(-b));H(36025,be32(-g));H(35105,be32(pv));H(35109,be32(0))
    elif n=='ems_growatt_tlxh': I(3171,soc);I(3178,[*be32(up(-b)*10),*be32(up(b)*10)]);I(3041,[*be32(up(g)*10),*be32(up(-g)*10)]);I(3005,be32(pv*10));I(3009,be32(0));I(3045,be32(load*10))
    elif n=='ems_growatt_sph': I(1014,soc);I(1009,[*be32(up(-b)*10),*be32(up(b)*10)]);I(1021,be32(up(g)*10));I(1029,be32(up(-g)*10));I(1,be32(pv*10));I(1037,be32(load*10))
    elif n=='ems_solaredge': H(0xE184,f32le(soc));H(0xE174,f32le(b));k=SE;H(k[103]+31,s16(pv-b));H(k[203]+18,s16(-g))
    elif n=='ems_fronius_gen24':
        k=FRO;H(k[124]+8,soc*100);H(k[160]+21,pv);H(k[160]+41,0);H(k[160]+61,up(b));H(k[160]+81,up(-b)); s.put(200,'H',FM[203]+18,s16(g))
    elif n=='ems_kostal_plenticore': H(210,f32le(soc));H(582,s16(-b));H(252,f32le(g));H(1066,f32le(pv))
    elif n=='ems_sma_hybrid': H(30845,be32(soc));H(30843,be32(-b*5));H(30773,be32(pv));H(30961,be32(0));I(30865,be32(up(g)));I(30867,be32(up(-g)))
    elif n=='ems_solis_hybrid': I(33139,soc);I(33149,be32(abs(b)));I(33135,0 if b>0 else 1);I(33263,be32(-g));I(33057,be32(pv));I(33147,load)
    elif n.startswith('ems_solinteg'):
        a=(43000,40258) if n.endswith('2') else (33000,30258); H(a[0],soc*100);H(a[1],be32(-b));H(11000,be32(-g));H(11028,be32(pv))
    elif n=='ems_saj_h2': H(0xA00C,soc*100);H(0x40A6,s16(-b));H(0x40AD,s16(g));H(0x40A5,pv)
    elif n=='ems_alphaess_smile': H(258,soc*10);H(294,s16(-b));H(33,be32(g));H(1055,be32(pv));H(1059,be32(0))
    elif n=='ems_solplanet_ash': I(1621,soc);I(1618,be32(-b));H(6433,be32(g));I(1600,be32(pv))
    elif n=='ems_victron_gx': I(843,soc);I(842,s16(b));I(820,[s16(g),0,0]);I(817,[load,0,0]);I(850,pv)
async def main(name,dirp):
    global SE,FM
    case=next(c for c in CASES if c[0]==name); u=case[1]; s=await ModbusSim().start(); 
    _ss=globals()['sunspec']; rec=[]
    def ss(*a,**k): r=_ss(*a,**k); rec.append(r); return r
    globals()['sunspec']=ss; case[2](s); SE=rec[0] if rec else None; FM=rec[-1] if rec else None
    IM={'ems_sungrow_sh':('I',13035,1),'ems_foxess_h3':('H',32014,1),'ems_foxess_h1':('H',32014,1),'ems_foxess_h3_smart':('H',39619,2),'ems_goodwe_et':('H',35202,1),'ems_growatt_tlxh':('I',3067,2),'ems_growatt_sph':('I',1044,2),'ems_solis_hybrid':('I',33171,1)}.get(name)
    if IM: s.put(u,IM[0],IM[1],[0]*IM[2])
    CH={'ems_huawei_sun2000':('H',37784,2),'ems_sungrow_sh':('I',13039,1),'ems_foxess_h3':('H',32005,1),'ems_foxess_h1':('H',32005,1),'ems_foxess_h3_smart':('H',39607,2),'ems_solax_hybrid':('I',35,1),'ems_goodwe_et':('H',35208,1),'ems_growatt_tlxh':('I',3129,2),'ems_growatt_sph':('I',1056,2),'ems_solis_hybrid':('I',33163,1)}.get(name)
    if CH: s.put(u,CH[0],CH[1],[0]*CH[2])      # dziś jeszcze nic nie ładowano
    t0=time.time(); last={}; seen=0; bad=0
    json.dump({"port":s.port,"unit":u},open(dirp+'/port','w'))
    grid_in=0.0; sold=0.0
    while True:
        for fc,un,ad,v in [x for x in s.log[seen:] if x[0] in(6,16)]:
            for k in range(len(v)): last[ad+k]=time.time()
        seen=len(s.log)
        try: w=json.load(open(dirp+'/world')); W.pv,W.load=w['pv'],w['load']; W.soc=w.get('soc',W.soc); s.mute=w.get('mute',False)
        except Exception: pass
        it=ctl(name,s,u,lambda a:time.time()-last.get(a,-1e9)); b,g=flow(it); show(name,s,u,b,g)
        json.dump({"it":[str(x) for x in it],"bat":b,"grid":g,"writes":len(s.writes())},open(dirp+'/st.tmp','w')); import os; os.replace(dirp+'/st.tmp',dirp+'/st')
        await asyncio.sleep(0.5)
if __name__=='__main__': asyncio.run(main(sys.argv[1],sys.argv[2]))
