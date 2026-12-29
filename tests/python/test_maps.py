REPO = __import__("pathlib").Path(__file__).resolve().parents[2].as_posix()  # katalog główny repozytorium
"""Falowniki opisane mapą: każda marka na symulatorze Modbus — odczyt (znaki i jednostki), cztery tryby, przywrócenie ustawień, blokada zapisu.

Rejestry w symulatorze są wpisane ręcznie według opisów producentów, a nie wyliczone z mapy, więc test łapie zły adres, znak i kolejność słów."""
import asyncio, importlib, sys, types
sys.path.insert(0, "."); import direct_env; direct_env.install()
import stubs
sys.path.insert(0, REPO)
from modbus_sim import ModbusSim, sunspec, s16, be32, le32, be64, f32be, f32le, text
class Disk(stubs.Store):                        # plik, który przeżywa restart
    files = {}
    async def async_load(self): return Disk.files.get(self.key)
    async def async_save(self, data): Disk.files[self.key] = __import__("json").loads(__import__("json").dumps(data))
sys.modules["homeassistant.helpers.storage"].Store = Disk
PKG = "custom_components.bms_komp_dec.direct"
maps = importlib.import_module(PKG + ".maps"); mbnet = importlib.import_module(PKG + ".mbnet"); prov = importlib.import_module(PKG + ".provider")
HAE = sys.modules["homeassistant.exceptions"].HomeAssistantError
PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    if cond: PASS += 1
    else: FAIL += 1; print("FAIL:", name, extra)
async def no_discover(hass, address=None):
    async def gen():
        return
        yield
    return gen()
prov.discover = no_discover
_load = maps.load
def quick(f):                                   # bez przerw, których wymagają prawdziwe moduły
    m = _load(f); m.connect.update(wait=0, gap=0); return m
maps.load = quick

class Entry:
    def __init__(self, sim, profile, slave, transport="modbus_tcp", **o):
        self.title, self.entry_id, self.data = "Falownik", "e-" + profile, {"kind": "inverter"}
        self.options = {"host": "127.0.0.1", "port": sim.port, "transport": transport, "lookup_file": profile + ".yaml", "allow_write": True, "additional_options": {"mb_slave_id": slave}, **o}

def fill(sim, u, kind, d):
    for a, w in d.items(): sim.put(u, kind, a, w)
def meter(p, sf=0, wh_imp=1000, wh_exp=2000):        # model 203 (int + wykładnik)
    w = [0] * 105
    w[6:9] = [2301, 2302, 2303]; w[13] = s16(-1); w[16] = s16(p); w[17:20] = [s16(p // 2), s16(p // 4), s16(p - p // 2 - p // 4)]; w[20] = s16(sf)
    w[36:38] = be32(wh_exp); w[44:46] = be32(wh_imp); w[52] = 0
    return w

# Stan w każdym falowniku: bateria 55%, ładuje się 1500 W, PV 4000 W, do sieci idzie 800 W.
def huawei(s):
    fill(s, 1, "H", {30000: text("SUN2000-10KTL-M1", 15), 37046: be32(5000), 37048: be32(5000), 37760: 550, 37765: be32(1500), 37113: be32(800), 32064: be32(4000),
        32108: be32(123456), 37119: be32(5000), 37121: be32(7000), 37784: be32(310), 37786: be32(120), 47075: be32(4800), 47077: be32(4900), 47082: 120, 47083: 0, 47087: 0, 47100: 0, 47246: 0, 47247: be32(0), 47249: be32(0)})
    return {}
def sungrow(s):
    fill(s, 1, "I", {4989: text("A2331234567", 10), 5000: 100, 5016: le32(4000), 5627: 100, 13000: 0b10, 13001: 123, 13007: le32(1700), 13009: le32(800), 13019: 2000, 13020: 75, 13021: 1500,
        13022: 550, 13023: 990, 13024: 251, 13025: 12, 13035: 34, 13039: 56, 13044: 78})
    fill(s, 1, "H", {13049: 0, 13050: 0xCC, 13051: 0, 33046: 900, 33047: 1000, 13058: 120})
    return {"pv_today": 12.3, "charge_today": 5.6, "export_today": 7.8, "import_today": 3.4, "discharge_today": 1.2, "load_power": 1700}
def sigen(s):
    fill(s, 247, "H", {30003: 0, 30005: be32(-800), 30014: 550, 30035: be32(4000), 30037: be32(1500), 30068: be32(8000), 30070: be32(8800), 30087: 1000, 30088: be64(100), 30092: be32(900),
        30200: be64(10), 30204: be64(10), 30216: be64(10), 30220: be64(10), 30272: be32(1250), 30286: 250, 40029: 0, 40031: 2, 40032: be32(8000), 40034: be32(8000), 40048: 120, 30298: [*be32(23010), *be32(23020), *be32(23030)]})
    return {"pv_today": 12.5, "load_today": 9.0}
def fox(prefix, soc, bat, rem, cur):
    def f(s):
        fill(s, 247, "H", {30000: text(prefix, 16), 31000: 4000, 31001: 50, 31002: 2500, 31003: 4000, 31004: 40, 31005: 1500, soc: 55, bat: s16(-1500), 32002: 125, 32005: 31, 32008: 12, 32011: 78, 32014: 34})
        if prefix.startswith("H3"): fill(s, 247, "H", {41011: 12, 31006: 2301, 31007: 2302, 31008: 2303, cur + 1: 260, 31026: 300, 31027: 300, 31028: 200, rem: 0, rem + 1: 0, rem + 2: [0, 0], cur: 260})
        else: fill(s, 247, "H", {41011: 12, 31006: 2301, cur + 1: 350, 31014: 800, rem: 0, rem + 1: 0, rem + 2: 0, cur: 350})
        return {"pv_today": 12.5, "charge_today": 3.1, "discharge_today": 1.2, "export_today": 7.8, "import_today": 3.4}
    return f
def foxsmart(s):
    fill(s, 247, "H", {30000: text("H3-10.0-Smart", 16), 37612: 55, 39237: be32(-1500), 38816: be32(3000), 38818: be32(3000), 38820: be32(2000), 39279: be32(2500), 39281: be32(1500), 39283: be32(0), 39285: be32(0), 39287: be32(0), 39289: be32(0),
        39603: be32(1250), 39607: be32(310), 39611: be32(120), 39615: be32(780), 39619: be32(340), 46001: 0, 46002: 0, 46003: be32(0), 46607: 500, 46608: 500, 46611: 12, 39123: [2301, 2302, 2303]})
    return {"pv_today": 12.5, "import_today": 3.4}
def solax(s):
    fill(s, 1, "I", {3: [4000, 4000, 60, 40], 10: [2500, 1500], 20: [2000, 75, 1500, 0, 25], 28: 55, 32: 12, 35: 31, 70: le32(800), 150: 125, 202: [2301, 2302, 2303], 256: 0})
    fill(s, 1, "H", {7: text("solax", 7), 139: 0, 0x93: 12 * 256 + 100})
    return {"pv_today": 12.5, "charge_today": 3.1, "discharge_today": 1.2}
def goodwe(s):
    fill(s, 247, "H", {35001: 10000, 35011: text("GW10K-ET", 5), 35103: [4000, 60, *be32(2500), 4000, 40, *be32(1500), 0, 0, *be32(0), 0, 0, *be32(-1)], 35121: 2301, 35126: 2302, 35131: 2303, 35140: 9999, 35174: 300,
        35180: [2000, s16(-75), *be32(-1500)], 35193: be32(125), 35199: 78, 35202: 34, 35205: 90, 35208: 31, 35211: 12, 36025: be32(800), 37003: 250, 37007: 55, 45356: 88, 47511: 1, 47512: 0})
    return {"pv_today": 12.5, "export_today": 7.8, "import_today": 3.4, "load_today": 9.0, "charge_today": 3.1, "discharge_today": 1.2}
def growatt(s):
    fill(s, 1, "I", {3003: [4000, 60, *be32(25000), 4000, 40, *be32(15000), 0, 0, *be32(0), 0, 0, *be32(0)], 3026: 2301, 3030: 2302, 3034: 2303, 3041: be32(0), 3043: be32(8000), 3045: be32(17000), 3053: be32(99999), 3067: be32(34), 3071: be32(78),
        3125: be32(12), 3129: be32(31), 3171: 55, 3178: be32(0), 3180: be32(15000)})
    fill(s, 1, "H", {3037: 12, 3067: 0, 30016: be32(100000), 30026: be32(80000), 30099: 201, 30100: 0, 30407: [0, 0, 0, 0]})
    return {"load_power": 1700, "charge_today": 3.1, "export_today": 7.8}
def growatt_sph(s):
    fill(s, 1, "I", {1: be32(40000), 3: [4000, 60], 7: [4000, 40], 38: 2301, 42: 2302, 46: 2303, 59: be32(65), 63: be32(60), 1009: be32(0), 1011: be32(15000), 1014: 55, 1021: be32(0), 1029: be32(8000), 1037: be32(17000), 1044: be32(34), 1048: be32(78), 1052: be32(12), 1056: be32(31), 1060: be32(90)})
    fill(s, 1, "H", {608: 12, 30016: be32(60000), 30026: be32(60000), 30099: 201, 30100: 1, 30407: [0, 0, 0, 0]})
    return {"load_power": 1700, "pv_today": 12.5}
def solaredge(s):
    inv = [0] * 50; inv[29], inv[30] = 2500, 0                  # DC z falownika = PV minus ładowanie baterii
    sunspec(s, 1, [(1, text("SolarEdge", 16) + [0] * 49), (103, inv), (1, [0] * 65), (203, meter(800))])
    fill(s, 1, "H", {0xE144: f32le(5000), 0xE146: f32le(5000), 0xE16C: f32le(25), 0xE170: f32le(400), 0xE174: f32le(1500), 0xE176: be64(5000)[::-1], 0xE17A: be64(9000)[::-1], 0xE184: f32le(55),
        0xE008: f32le(12), 0xE004: 1, 0xE005: 0, 0xE00A: 0, 0xE00B: le32(3600), 0xE00D: 0, 0xE00E: f32le(5000), 0xE010: f32le(5000)})
    return {"grid_l1_voltage": 230.1}
def fronius(verto):
    def f(s):
        n = 5 if verto else 4; mppt = [s16(-2), s16(-2), 0, 0, 0, 0, n, 0]        # SF: A V W Wh, zdarzenia, N, TmsPer
        pv = [2000, 1500, 500] if verto else [2500, 1500]
        for p in (*pv, 1500, 0): mppt += [0] * 9 + [0, 0][:0] + [0, 0] + [p, *be32(5000), *be32(0), 0, 0, *be32(0)]
        st = [0] * 24; st[0], st[1], st[2], st[5], st[6], st[15] = 5000, 100, 100, 1200, 5500, 0
        st[10], st[11] = 10000, 10000; st[16], st[19], st[20], st[23] = 0, s16(-2), s16(-2), s16(-2)
        global FRO; FRO = sunspec(s, 1, [(1, text("Fronius", 16) + [0] * 49), (113, [0] * 60), (160, mppt), (124, st)])
        if verto:
            w = [0] * 124; w[26:28] = f32be(-800); w[66:68] = f32be(1000); w[58:60] = f32be(2000); w[10:12] = f32be(230.1); sunspec(s, 200, [(1, [0] * 65), (213, w)])
        else: sunspec(s, 200, [(1, [0] * 65), (203, meter(-800))])
        return {"grid_l1_voltage": 230.1}
    return f
def kostal(s):
    mppt = [0, 0, 0, 0, 0, 0, 3, 0]
    for p in (2500, 1500, 0): mppt += [0] * 9 + [0, 0] + [p, 0, 0, 0, 0, 0, 0, 0, 0]
    sunspec(s, 71, [(1, text("KOSTAL Solar Electric", 16) + [0] * 49), (160, mppt)])
    fill(s, 71, "H", {5: 0, 158: f32le(230.1), 164: f32le(230.2), 170: f32le(230.3), 190: f32le(-7.5), 210: f32le(55), 214: f32le(25), 216: f32le(200), 252: f32le(-800), 582: s16(-1500), 1034: f32le(0), 1038: f32le(5000), 1040: f32le(5000), 1056: f32le(1e6), 1066: f32le(4000), 1076: f32le(6000), 1080: 2})
    return {}
def sma(s):
    fill(s, 3, "H", {30051: be32(8009), 30581: be32(1000), 30583: be32(2000), 30773: be32(2500), 30783: be32(23010), 30785: be32(23020), 30787: be32(23030), 30843: be32(-7500), 30845: be32(55), 30849: be32(250), 30851: be32(20000), 30961: be32(1500), 30967: [0x8000, 0], 40189: be32(9000), 40191: be32(8000)})
    fill(s, 3, "I", {30865: be32(0), 30867: be32(800)})
    return {}
def solis(s):
    fill(s, 1, "I", {33000: 0x2030, 33035: 125, 33057: be32(4000), 33130: be32(9), 33133: 512, 33134: 293, 33135: 0, 33139: 55, 33147: 1700, 33149: be32(1500), 33163: 31, 33167: 12, 33171: 34, 33175: 78, 33179: 90, 33263: be32(800)})
    fill(s, 1, "H", {43011: 12, 43117: 700, 43118: 700, 43129: 0, 43135: 0, 43136: 0, 43282: 5})
    return {"load_power": 1700, "pv_today": 12.5, "charge_today": 3.1, "discharge_today": 1.2}
def solinteg(unit, bat, soc, en):
    def f(s):
        fill(s, unit, "H", {10994: be32(300), 10996: be32(300), 10998: be32(200), 11000: be32(800), 11028: be32(4000), bat: be32(-1500), soc: 5500, en + 2: be32(10), en + 4: be32(10), en + 8: be32(10), en + 10: be32(10), en + 12: be32(10), 50000: 0x101, 50207: 0, 52503: 120, 52601: 500, 52603: 500, 11009: 2301, 11011: 2302, 11013: 2303})
        return {}
    return f
def saj(s):
    fill(s, 1, "H", {0x40A5: [4000, s16(-1500)], 0x40AD: s16(-800), 0x40C5: be32(100), 0x40D5: be32(100), 0xA00C: 5500, 0x406F: 0, 0x8F01: 10000, 0x3636: 0, 0x3637: [0, 0, 0, 0], 0x3647: 0, 0x364D: 1000, 0x364E: 1000, 0x4031: 2301, 0x4038: 2302, 0x403F: 2303})
    return {}
def alpha(s):
    fill(s, 85, "H", {16: be32(1000), 18: be32(1000), 33: be32(-800), 161: be32(0), 256: [2000, s16(-75), 550], 288: be32(10), 290: be32(10), 294: s16(-1500), 1055: be32(2500), 1059: be32(1500), 1086: be32(10), 0x850: 12, 20: [230, 231, 232], 2176: [0] * 11})
    return {}
def solplanet(s):
    fill(s, 1, "I", {1027: be32(10000), 1600: be32(4000), 1604: be32(10), 1618: be32(-1500), 1621: 55}); fill(s, 1, "H", {6433: be32(-800), 1103: 2, 1152: 0})
    return {}
def victron(s):
    fill(s, 100, "I", {800: text("c0619ab12345", 6), 808: [0] * 6, 817: [600, 600, 500, s16(-300), s16(-300), s16(-200)], 840: [512, 293, 1500, 55], 850: 4000}); fill(s, 100, "H", {2700: 30, 2704: 0xFFFF, 2705: s16(-1), 2901: 120})
    return {"load_power": 1700}

# (mapa, urządzenie, wypełnienie, po „Import 3000 W”, po „Export 2000 W”, po „Discharge PV”); słowniki: adres → słowa
P = lambda a: {a + k: 0 for k in range(0)}
CASES = [
 ("ems_huawei_sun2000", 1, huawei, {47100: 1, 47247: be32(3000), 47087: 1, 47083: 5, 47246: 0, 47075: be32(4800)}, {47100: 2, 47249: be32(2000), 47083: 5}, {47100: 0, 47075: be32(0)}, {47100: 0, 47075: be32(4800), 47077: be32(0)}),
 ("ems_sungrow_sh", 1, sungrow, {13049: 2, 13050: 0xAA, 13051: 3000}, {13049: 2, 13050: 0xBB, 13051: 2000}, {13049: 0, 13050: 0xCC, 33046: 1}, {13049: 0, 13050: 0xCC, 33046: 900, 33047: 1}),
 ("ems_sigenergy", 247, sigen, {40029: 1, 40031: 4, 40032: be32(3000)}, {40029: 1, 40031: 5, 40034: be32(2000)}, {40029: 1, 40031: 2, 40032: be32(0), 40034: be32(8800)}, {40029: 1, 40031: 2, 40032: be32(8000), 40034: be32(0)}),
 ("ems_foxess_h3", 247, fox("H3-10.0-E", 31038, 31036, 44000, 41007), {44000: 1, 44001: 90, 44002: be32(-3000)}, {44000: 1, 44002: be32(2000)}, {44000: 0, 41007: 0}, {44000: 0, 41007: 260, 41008: 0}),
 ("ems_foxess_h3_smart", 247, foxsmart, {46001: 1, 46002: 90, 46003: be32(-3000)}, {46001: 1, 46003: be32(2000)}, {46001: 0, 46607: 0}, {46001: 0, 46607: 500, 46608: 0}),
 ("ems_foxess_h1", 247, fox("H1-5.0-E", 31024, 31022, 44000, 41007), {44000: 1, 44002: s16(-3000)}, {44000: 1, 44002: 2000}, {44000: 0, 41007: 0}, {44000: 0, 41007: 350, 41008: 0}),
 ("ems_solax_hybrid", 1, solax, {0x7C: [1, 1, *le32(3000), 0, 0, 60, 0, 0, 0, 0, 0, 0]}, {0x7C: [1, 1, *le32(-2000), 0, 0, 60]}, {0x7C: [0, 0], 0x1F: 1}, {0x7C: [7, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 60, 0, 0]}),
 ("ems_goodwe_et", 247, goodwe, {47511: 2, 47512: 3000}, {47511: 5, 47512: 2000}, {47511: 3, 47512: 0}, {47511: 2, 47512: 0}),
 ("ems_growatt_tlxh", 1, growatt, {30100: 1, 30410: 1, 30407: 1, 30408: 5, 30409: 30}, {30407: 1, 30409: s16(-20)}, {30407: 1, 30409: 0}, {30407: 1, 30409: 0}),
 ("ems_growatt_sph", 1, growatt_sph, {30407: 1, 30409: 50}, {30407: 1, 30409: s16(-33)}, {30407: 1, 30409: 0}, {30407: 1, 30409: 0}),
 ("ems_solaredge", 1, solaredge, {0xE004: 4, 0xE005: 1, 0xE00A: 7, 0xE00B: le32(180), 0xE00D: 3, 0xE00E: f32le(3000)}, {0xE00D: 4, 0xE010: f32le(2000), 0xE00E: f32le(5000)}, {0xE00D: 7, 0xE00E: f32le(0), 0xE010: f32le(5000)}, {0xE00D: 7, 0xE00E: f32le(5000), 0xE010: f32le(0)}),
 ("ems_fronius_gen24", 1, fronius(False), {"S5": 2, "S12": s16(-6000), "S13": 10000, "S17": 1}, {"S5": 1, "S13": s16(-4000), "S12": 10000}, {"S5": 1, "S13": 0}, {"S5": 2, "S12": 0}),
 ("ems_fronius_gen24", 1, fronius(True), {"S5": 2, "S12": s16(-6000)}, {"S5": 1, "S13": s16(-4000)}, {"S5": 1, "S13": 0}, {"S5": 2, "S12": 0}),
 ("ems_kostal_plenticore", 71, kostal, {1034: f32le(-3000)}, {1034: f32le(2000)}, {1038: f32le(0)}, {1040: f32le(0)}),
 ("ems_sma_hybrid", 3, sma, {40236: be32(2289), 40793: be32(3000), 40795: be32(3000), 40797: be32(0), 40799: be32(0), 40801: be32(0)}, {40236: be32(2290), 40793: be32(0), 40797: be32(2000), 40799: be32(2000)}, {40236: be32(2424), 40795: be32(0), 40799: be32(8000)}, {40236: be32(2424), 40795: be32(9000), 40799: be32(0)}),
 ("ems_solis_hybrid", 1, solis, {43135: 1, 43136: 300, 43282: 5}, {43135: 2, 43129: 200}, {43135: 0, 43117: 0}, {43135: 0, 43117: 700, 43118: 0}),
 ("ems_solinteg_gen3", 255, solinteg(255, 30258, 33000, 31100), {50000: 771, 50207: s16(-300)}, {50000: 771, 50207: 200}, {50000: 257, 52601: 0}, {50000: 257, 52601: 500, 52603: 0}),
 ("ems_solinteg_gen2", 247, solinteg(247, 40258, 43000, 41100), {50000: 771, 50207: s16(-300)}, {50000: 771, 50207: 200}, {50000: 257, 52601: 0}, {50000: 257, 52601: 500, 52603: 0}),
 ("ems_saj_h2", 1, saj, {0x3647: 3, 0x3636: 2, 0x3637: 300, 0x3639: 300}, {0x3647: 3, 0x3636: 1, 0x3638: 200, 0x363A: 200}, {0x3647: 0, 0x364D: 0}, {0x3647: 0, 0x364D: 1000, 0x364E: 0}),
 ("ems_alphaess_smile", 85, alpha, {2176: 1, 2177: be32(29000), 2179: be32(32000), 2181: 2, 2182: 250, 2183: be32(180), 2185: 255, 2186: 0}, {2176: 1, 2177: be32(34000), 2182: 25}, {2176: 1, 2181: 19, 2177: be32(32000)}, {2176: 1, 2181: 1, 2177: be32(22000)}),
 ("ems_solplanet_ash", 1, solplanet, {1103: 4, 1152: s16(-3000)}, {1103: 4, 1152: 2000}, {1103: 4, 1152: 0}, {1103: 4, 1152: 0}),
 ("ems_victron_gx", 100, victron, {2700: 700, 2705: s16(-1)}, {2700: s16(-2000)}, {2700: 30, 2705: 0}, {2700: 30, 2705: s16(-1), 2704: 0}),
]
NO_FLOOR = {"ems_kostal_plenticore", "ems_sma_hybrid", "ems_saj_h2", "ems_solplanet_ash"}      # marki, które nie podają progu odcięcia (użytkownik wpisuje go sam)
TIMED = {"ems_kostal_plenticore"}          # wraca do normy przez zaniechanie poleceń, nie przez zapis
NO_READBACK = {"ems_kostal_plenticore", "ems_sma_hybrid"}
STICKY = {"ems_huawei_sun2000": {47087, 47083, 47246, 47247, 47248, 47249, 47250}, "ems_sungrow_sh": {13051}, "ems_sigenergy": {40031, 40032, 40033, 40034, 40035},      # ustawienia bez znaczenia, gdy tryb wyłączony
          "ems_growatt_tlxh": {30100, 30408, 30409, 30410}, "ems_growatt_sph": {30408, 30409, 30410}, "ems_solis_hybrid": {43129, 43136}, "ems_saj_h2": {0x3637, 0x3638, 0x3639, 0x363A}, "ems_solplanet_ash": {1152}, "ems_solinteg_gen3": {50207}, "ems_solinteg_gen2": {50207}}

def expect(sim, unit, want):
    t, bad = sim.h[unit], {}
    for a, w in want.items():
        a = FRO[124] + int(a[1:]) if isinstance(a, str) else a
        got = [t.get(a + k) for k in range(len(w) if isinstance(w, list) else 1)]
        if got != (w if isinstance(w, list) else [w]): bad[a] = (got, w)
    return bad

async def poll(dev, clock, sec=60):
    clock[0] += sec
    await dev.get(clock[0])

async def brand(name, unit, prepare, imp, exp, blk, hold):
    tag = name + ("+" if prepare.__qualname__.startswith("fronius") and "213" in str(prepare.__closure__) else "")
    sim = await ModbusSim().start(); extra = prepare(sim)
    if name not in TIMED | {"ems_sma_hybrid"}: pass
    hass = stubs.FakeHass(); hass.config = types.SimpleNamespace(path=lambda p: p, time_zone="Europe/Warsaw")
    entry = Entry(sim, name, unit); clock = [0]
    dev = maps.MapDevice(prov.ConfigurationProvider(hass, entry)); await dev.setup()
    first = await dev.get(0); v = dev.values
    want = {"soc": 55, "battery_power": -1500, "pv_power": 4000, "grid_power": -800, "load_power": 1700, **({"min_soc": 12} if name not in NO_FLOOR else {}), **extra}
    bad = {k: (v.get(k), w) for k, w in want.items() if not isinstance(v.get(k), (int, float)) or abs(v[k] - w) > 0.05}
    check(f"{tag}: odczyt (znaki, jednostki, kolejność słów)", not bad, bad)
    keys = {d["key"] for d in dev.profile.parser.get_entity_descriptions("sensor")}
    check(f"{tag}: encje dla każdego odczytu", set(first) <= keys and {"battery_sensor", "today_production_sensor", "load_power_sensor"} <= set(first), set(first) - keys)
    ic = v.get("battery_current")          # planer liczy z niego moc zapasową, więc znak musi być taki jak w mocy
    check(f"{tag}: prąd baterii ma ten sam znak co moc (ładowanie = minus)", ic is None or ic < 0, ic)
    check(f"{tag}: odczyt niczego nie zapisuje", not sim.writes(), sim.writes())
    c = dev.control; check(f"{tag}: na początku tryb Auto", c.mode == "Auto", c.mode)
    before = {u: dict(t) for u, t in sim.h.items()}
    fake = [1000.0]; maps.time = types.SimpleNamespace(monotonic=lambda: fake[0], time=lambda: fake[0])
    try:
        for mode, w, exp_regs in (("Import AC", 3000, imp), ("Export AC", 2000, exp), ("Discharge PV", 5000, blk), ("No Discharge", 5000, hold)):
            await c.set_power(w); await c.set_mode(mode)
            check(f"{tag}: {mode} zapisuje właściwe rejestry", not (b := expect(sim, unit, exp_regs)), b)
            if c.repeat:                                 # podtrzymanie polecenia, gdy falownik sam wraca do normy
                n = len(sim.writes()); fake[0] += c.repeat + 1; await poll(dev, clock)
                check(f"{tag}: {mode} jest podtrzymywany", name == "ems_victron_gx" or name in ("ems_foxess_h3", "ems_foxess_h3_smart", "ems_foxess_h1", "ems_huawei_sun2000", "ems_solax_hybrid", "ems_solis_hybrid") and (mode == "Discharge PV" or mode == "No Discharge" and name != "ems_solax_hybrid") or len(sim.writes()) > n)
            fake[0] += 30; 
            if name == "ems_solax_hybrid": fill(sim, 1, "I", {256: {"Discharge PV": 0, "No Discharge": 7}.get(mode, 1)}); fill(sim, 1, "H", {139: sim.h[1].get(0x1F, 0)})
            await poll(dev, clock); check(f"{tag}: {mode} odczytany z falownika", c.mode == mode, c.mode)
            await c.set_mode("Auto"); fake[0] += 30
            if name == "ems_solax_hybrid": fill(sim, 1, "I", {256: 0}); fill(sim, 1, "H", {139: sim.h[1].get(0x1F, 0)})
            await poll(dev, clock); check(f"{tag}: po {mode} wraca Auto", c.mode == "Auto" and c.wanted == "Auto", (c.mode, c.wanted))
            n = len(sim.writes()); fake[0] += 500; await poll(dev, clock)
            check(f"{tag}: w Auto nic nie jest pisane w kółko", len(sim.writes()) == n)
        if name not in TIMED | {"ems_sma_hybrid", "ems_solax_hybrid", "ems_solaredge", "ems_fronius_gen24"}:
            diff = {a for a, x in before[unit].items() if sim.h[unit][a] != x} - STICKY.get(name, set()) - ({44001, 44002, 44003, 46002, 46003, 46004} | set(range(2177, 2187)))
            check(f"{tag}: ustawienia właściciela wróciły", not diff, diff)
    finally:
        maps.time = __import__("time")
    await dev.shutdown()
    # bez zgody na zapis nic nie wychodzi
    n = len(sim.writes()); dev = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, name, unit, allow_write=False))); await dev.setup(); await dev.get(0)
    try: await dev.control.set_mode("Import AC"); check(f"{tag}: blokada zapisu", False)
    except HAE: check(f"{tag}: blokada zapisu", len(sim.writes()) == n)
    await dev.shutdown(); sim.stop()

async def main():
    names = {p.stem for p in maps.FOLDER.glob("ems_*.yaml")}
    off = {n for n in names if n.startswith("ems_offgrid_")}            # te mają osobny test (test_offgrid.py): bez sprzedaży i blokady PV
    check("każda mapa ma test", names - off == {c[0] for c in CASES} and all(n in open("test_offgrid.py", encoding="utf-8").read() for n in off), names ^ {c[0] for c in CASES})
    cat = maps.catalog()
    check("katalog: instrukcja, port i numer dla każdej marki", len(cat) >= 26 and all(c["guide"] and c["models"] and 0 < c["port"] < 65536 and 0 < c["slave"] < 256 for c in cat), len(cat))
    check("katalog: identyfikatory się nie powtarzają", len({c["id"] for c in cat}) == len(cat))
    import ast
    for n in sorted(names):                    # każde wyrażenie z każdej mapy musi się dać policzyć, także to, którego symulator nie używa
        m = _load(n + ".yaml"); c = m.control; ex = [*(c.get("detect") or {}).values(), *(c.get("power") or {}).values(), *(str(x) for x in (c.get("keep") or {}).values()), str(c.get("limit", 0))]
        ex += [c["needs"]["if"]] if c.get("needs") else []; ex += [x for l in m.steps.values() for s in l for x in [s.when, *(e for _k, e in s.parts)] if x]; ex += [i.expr for g in (m.read, m.raw, m.rare) for i in g.values() if i.expr]
        bad = []
        for e in ex:
            try: ast.parse(str(e).strip(), mode="eval")
            except SyntaxError: bad.append(e)
        check(f"{n}: wszystkie wyrażenia są poprawne", not bad, bad); check(f"{n}: komplet trybów", set(m.steps) == ({"Auto", "Import AC", "No Discharge"} if n in off else set(maps.MODES)), set(m.steps))
    for c in CASES:
        try: await brand(*c)
        except Exception as e:  # noqa: BLE001
            check(c[0] + ": bez wyjątku", False, repr(e)); import traceback; traceback.print_exc(limit=-3)

    # --- ten sam GoodWe przez stary moduł Wi-Fi (UDP), pocięte odpowiedzi, RTU przez TCP
    for mode, tr in (("udp", "goodwe_udp"), ("rtu", "modbus_rtu"), ("tcp", "modbus_tcp")):
        sim = ModbusSim(mode); sim.chunk = 7; await sim.start(); goodwe(sim); hass = stubs.FakeHass()
        dev = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, "ems_goodwe_et", 247, tr))); await dev.setup(); await dev.get(0); await dev.control.set_power(3000); await dev.control.set_mode("Import AC")
        check(f"{tr}: odczyt i zapis z odpowiedzią w kawałkach", dev.values["soc"] == 55 and sim.h[247][47511] == 2 and sim.h[247][47512] == 3000, dev.values.get("soc"))
        await dev.shutdown(); sim.stop()
    # --- Solis przez logger Solarman (V5)
    from logger_sim import LoggerSim
    ls = await LoggerSim().start(); tmp = ModbusSim(); solis(tmp); ls.regs.update(tmp.i[1]); ls.regs.update(tmp.h[1])
    dev = maps.MapDevice(prov.ConfigurationProvider(stubs.FakeHass(), Entry(ls, "ems_solis_hybrid", 1, "tcp"))); await dev.setup(); await dev.get(0); await dev.control.set_power(3000); await dev.control.set_mode("Import AC")
    check("Solis przez logger Solarman: odczyt i sterowanie", dev.values["battery_power"] == -1500 and ls.regs[43135] == 1 and ls.regs[43136] == 300, dev.values.get("battery_power")); await dev.shutdown(); await ls.stop()

    # --- restart EMS w trakcie ładowania: falownik dalej ładuje, EMS przejmuje polecenie i umie je zakończyć
    sim = await ModbusSim().start(); huawei(sim); hass = stubs.FakeHass()
    dev = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, "ems_huawei_sun2000", 1))); await dev.setup(); await dev.get(0); await dev.control.set_power(3000); await dev.control.set_mode("Import AC"); await dev.control.set_mode("Discharge PV"); await dev.shutdown()
    dev = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, "ems_huawei_sun2000", 1))); await dev.setup(); await dev.get(0)
    check("restart: EMS widzi blokadę sprzed restartu", dev.control.mode == "Discharge PV", dev.control.mode)
    await dev.control.set_mode("Auto"); check("restart: prąd właściciela przywrócony z pamięci (4800 W, nie moc znamionowa)", expect(sim, 1, {47075: be32(4800)}) == {}, sim.h[1][47076]); await dev.shutdown()
    # --- falownik odrzuca polecenie: wracamy do Auto i mówimy o tym
    dev = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, "ems_huawei_sun2000", 1))); await dev.setup(); await dev.get(0); sim.readonly = {47083}; sim.h[1][47083] = 0
    try: await dev.control.set_mode("Import AC"); check("odrzucone polecenie zgłasza błąd", False)
    except HAE as e: check("odrzucone polecenie zgłasza błąd i wraca do Auto", "odrzucił" in str(e) and dev.control.wanted == "Auto" and sim.h[1][47100] == 0, e)
    # --- ktoś inny uparcie zmienia tryb: po trzech próbach EMS odpuszcza
    sim.readonly = set(); await dev.control.set_mode("Import AC"); fake = [5000.0]; maps.time = types.SimpleNamespace(monotonic=lambda: fake[0], time=lambda: fake[0]); dev.control.wrote = 0; clock = [0]
    for _ in range(40): sim.h[1][47100] = 0; fake[0] += 10; await poll(dev, clock, 10)
    n = len(sim.writes())
    for _ in range(20): fake[0] += 10; await poll(dev, clock, 10)
    maps.time = __import__("time")
    check("dwa sterowniki: EMS nie walczy bez końca", dev.control.wanted == "Auto" and len(sim.writes()) == n, dev.control.wanted); await dev.shutdown()
    # --- zerwane połączenie: ponowne łączenie samo, a po długiej ciszy błąd zamiast zawieszenia
    dev = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, "ems_huawei_sun2000", 1))); await dev.setup(); await dev.get(0); await dev.modbus._drop(); await dev.get(60); check("po zerwaniu połączenia czyta dalej", sim.connections >= 2 and dev.values["soc"] == 55); await dev.shutdown()
    # --- zła marka: jasny komunikat
    try: d2 = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, "ems_solis_hybrid", 1))); await d2.setup(); await d2.get(0); check("zła marka wykryta", False)
    except HAE as e: check("zła marka: komunikat zamiast pustych encji", "to nie jest" in str(e), e)
    sim.stop()
    # --- Kostal: zła kolejność bajtów i brak zgody instalatora; Growatt bez VPP
    sim = await ModbusSim().start(); kostal(sim); sim.h[71][5] = 1
    try: d2 = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, "ems_kostal_plenticore", 71))); await d2.setup(); check("Kostal: kolejność bajtów", False)
    except HAE as e: check("Kostal: podpowiada kolejność bajtów", "little-endian" in str(e), e)
    sim.h[71][5] = 0; sim.h[71][1080] = 0; d2 = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, "ems_kostal_plenticore", 71))); await d2.setup(); await d2.get(0)
    try: await d2.control.set_mode("Import AC"); check("Kostal: zgoda instalatora", False)
    except HAE as e: check("Kostal: mówi, że sterowanie włącza instalator", "Instalator" in str(e), e)
    await d2.shutdown(); sim.stop()
    sim = await ModbusSim().start(); growatt(sim); del sim.h[1][30099]; d2 = maps.MapDevice(prov.ConfigurationProvider(hass, Entry(sim, "ems_growatt_tlxh", 1))); await d2.setup(); await d2.get(0)
    try: await d2.control.set_mode("Import AC"); check("Growatt bez VPP", False)
    except HAE as e: check("Growatt bez VPP: odczyt działa, sterowanie mówi dlaczego nie", "VPP" in str(e) and d2.values["soc"] == 55 and not sim.writes(), e)
    await d2.shutdown(); sim.stop()

    # --- rozpoznanie marki po adresie: każda mapa z „identify” trafia dokładnie w siebie
    for name, unit, prepare, *_ in CASES:
        m = maps.load(name + ".yaml")
        if not m.data.get("identify"): continue
        sim = await ModbusSim().start(); prepare(sim); real = maps.load
        def fake_load(f, port=sim.port):
            x = real(f)
            if x.connect["transport"] == "modbus_tcp": x.connect["port"] = port
            x.connect["wait"] = 0; return x
        maps.load = fake_load
        try: got = [g["id"] for g in await maps.identify("127.0.0.1")]
        finally: maps.load = real
        check(f"rozpoznanie: {name}", got == [name], got); sim.stop()

    # --- liczniki dzienne
    d = maps.DayCounters(); own = {"pv_total"}
    d.update({"pv_total": 100.0, "grid_power": 1000}, own, "2026-12-26", 0); o = d.update({"pv_total": 101.5, "grid_power": 1000}, own, "2026-12-26", 60)
    check("licznik dzienny z całkowitego i z mocy", o["pv_today"] == 1.5 and abs(o["import_today"] - 0.0167) < 0.001 and "charge_today" not in o, o)
    e = maps.DayCounters(); e.restore(d.export()); o = e.update({"pv_total": 103.0, "grid_power": 0}, own, "2026-12-26", 999); check("po restarcie dzień trwa dalej", o["pv_today"] == 3.0 and o["import_today"] > 0.016, o)
    o = e.update({"pv_total": 103.2, "grid_power": 0}, own, "2026-12-27", 1059); check("o północy od zera, bez gubienia przyrostu", o["pv_today"] == 0.2 and o["import_today"] == 0, o)
    # --- wyrażenia z pliku nie uruchomią kodu
    for bad in ("__import__('os')", "a.b", "[1]", "open('x')", "(lambda: 1)()"):
        try: maps.evaluate(bad, {"a": 1}); check("niebezpieczne wyrażenie", False, bad)
        except (ValueError, KeyError, SyntaxError): check("niebezpieczne wyrażenie odrzucone", True)
    print(f"PASS={PASS} FAIL={FAIL}")
asyncio.run(main())
