REPO = __import__("pathlib").Path(__file__).resolve().parents[2].as_posix()
"""Autodetekcja profilu Deye 3-fazowego: wariant (mod) zależny od typu falownika w rejestrze 0x0000.
LV → 0, HV hybrydowy 0x0006 → 2 (potwierdzone na SG01HP3 15K), HV 6–15 kW 0x0007/0x0600 → 1, HV 20–50 kW (0x0601/0x0008) → 2: liczniki energii w pełnych kWh (skala 1, nie 0,1)."""
import asyncio, importlib, sys
sys.path.insert(0, "."); import direct_env; direct_env.install()
sys.path.insert(0, REPO + "")
PKG = "custom_components.bms_komp_dec.direct"
common = importlib.import_module(PKG + ".common"); const = importlib.import_module(PKG + ".const")
parser = importlib.import_module(PKG + ".parser")
PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    if cond: PASS += 1
    else: FAIL += 1; print("FAIL:", name, extra)

def detect(device_type, packs=1):
    """Udaje falownik: rejestry 0x0000..0x0016 (0x0016 = kod mocy/MPPT) i licznik pakietów baterii."""
    async def request(requests):
        start = requests[const.REQUEST_START]
        if start == const.AUTODETECTION_REGISTERS_DEYE[0]:
            regs = [0] * 23; regs[0] = device_type; regs[8] = 3; regs[0x16] = 0x0412
            return {(3, 0): regs}
        return {(3, start): [packs]}
    p = {const.PARAM_[k]: int(const.DEFAULT_[k]) for k in const.PARAM_}
    f = asyncio.run(common.lookup_profile(request, p))
    return f, p[const.PARAM_[const.CONF_MOD]]

for typ, name, want in [(0x0005, "LV 0x0005", 0), (0x0500, "LV 0x0500", 0), (0x0006, "HV hybrydowy 0x0006 (SG01HP3 15K, potwierdzone)", 2), (0x0007, "HV 0x0007", 1),
                        (0x0600, "HV 6–15 kW 0x0600", 1), (0x0008, "HV 20–50 kW 0x0008", 2), (0x0601, "HV 20–50 kW 0x0601", 2)]:
    f, mod = detect(typ)
    check(f"{name}: profil deye_p3", f == "deye_p3.yaml", f)
    check(f"{name}: wariant {want}", mod == want, mod)

# ręcznie wybrany wyższy wariant nie jest obniżany przez autodetekcję
async def req_lv(requests):
    start = requests[const.REQUEST_START]
    regs = [0] * 23; regs[0] = 0x0005; regs[0x16] = 0x0412
    return {(3, 0): regs} if start == 0 else {(3, start): [1]}
p = {const.PARAM_[k]: int(const.DEFAULT_[k]) for k in const.PARAM_}; p[const.PARAM_[const.CONF_MOD]] = 2
asyncio.run(common.lookup_profile(req_lv, p))
check("ręczny wariant 2 zostaje przy LV", p[const.PARAM_[const.CONF_MOD]] == 2)

# profil: liczniki dzienne w wariancie 2 mają skalę 1, moce nadal ×10, wariant 1 nadal 0,1
import yaml
raw = yaml.safe_load(open(REPO + "/custom_components/bms_komp_dec/direct/inverter_definitions/deye_p3.yaml"))
def scale_of(name, mod):
    for g in raw["parameters"]:
        for it in g["items"]:
            if it["name"] == name:
                s = dict(scale=it.get("scale")); common.unwrap(s, "scale", mod); return s["scale"]
for mod, want in [(0, 0.1), (1, 0.1), (2, 1)]:
    for n in ("Today Production", "Today Energy Export", "Today Energy Import", "Today Load Consumption", "Today Battery Charge", "Today Battery Discharge"):
        check(f"{n}: skala w wariancie {mod} = {want}", scale_of(n, mod) == want, scale_of(n, mod))
for mod in (0, 1, 2):
    check(f"PV Power: skala wariantu {mod} = {1 if mod == 0 else 10}", scale_of("PV Power", mod) == (1 if mod == 0 else 10), scale_of("PV Power", mod))
print(f"{PASS}/{PASS+FAIL}"); sys.exit(1 if FAIL else 0)
