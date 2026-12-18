"""Każda gotowa taryfa zakupu przez prawdziwy kod: okna (niezależna wyrocznia ze źródeł), ceny, tłumaczenia,
planista (strefowe i dynamiczne), odczyt cen z czujników własnych (zakup dynamiczny i sprzedaż RCE)."""
import asyncio, json, pathlib, sys
from datetime import date, datetime, timedelta
sys.path.insert(0, ".")
exec(open("test_dynamic_tariff.py").read().split("async def main():")[0])
from custom_components.bms_komp_dec import tariff_presets as TP, pricefeed as PF

fails = 0
def ck(c, m):
    global fails
    if not c:
        fails += 1
        print("FAIL " + m)

DAYS = {"zima pn-pt": date(2026, 12, 16), "zima pt": date(2026, 12, 18), "zima sob": date(2026, 12, 19), "zima nd": date(2026, 12, 20),
        "święto 25.12": date(2026, 12, 25), "lato śr": date(2026, 7, 15), "lato sob": date(2026, 7, 18), "lato nd": date(2026, 7, 19)}
def inw(h, spans): return any(a <= h < b for a, b in spans)
STD = ((6, 13), (15, 22))
def oracle(key, d, h):
    """Czy godzina h dnia d jest w drogiej strefie — wg opisów taryf operatorów (źródła w tariff_presets.py)."""
    wd, sat, sun = d.weekday() < 5, d.weekday() == 5, d.weekday() == 6
    hol = d == date(2026, 12, 25)
    summer = 4 <= d.month <= 9
    op, kind = key.split("_", 1)
    if kind == "g11": return False
    if key == "pge_g12": return inw(h, ((6, 15), (17, 22)) if summer else STD)
    if kind == "g12": return inw(h, STD)
    if key == "enea_g12w": return wd and not hol and 6 <= h < 21
    if key == "eon_g12w": return wd and not hol and 6 <= h < 22
    if kind == "g12w": return wd and not hol and inw(h, STD)
    if key == "energa_g12r": return inw(h, ((7, 13), (16, 22)))
    if key == "pge_g12n": return not (sun or hol) and not (1 <= h < 5)
    if key == "tauron_g13": return wd and not hol and inw(h, ((7, 13), (19, 22)) if summer else ((7, 13), (16, 21)))
    raise KeyError(key)

async def main():
    pl = json.load(open("../../custom_components/bms_komp_dec/translations/pl.json", encoding="utf-8"))["selector"]["tariff_preset"]["options"]
    en = json.load(open("../../custom_components/bms_komp_dec/translations/en.json", encoding="utf-8"))["selector"]["tariff_preset"]["options"]
    ck(set(pl) == set(TP.options()) and set(en) == set(TP.options()), "tłumaczenia pl/en pokrywają wszystkie opcje")
    keys = [k for k, v in TP.PRESETS.items() if not v.get("dynamic")]
    dyn = [k for k, v in TP.PRESETS.items() if v.get("dynamic")]
    print(f"strefowe: {len(keys)}, dynamiczne: {len(dyn)}")
    # ---- A+B: dane i okna
    for k in keys:
        v = TP.PRESETS[k]
        ck(0.2 < v["off"] <= v["peak"] < 2.0, f"{k}: sensowne ceny {v['off']}/{v['peak']}")
        ck(v["label"] and pl[k].startswith(v["label"]), f"{k}: etykieta w tłumaczeniu")
        prof = T.profile_from_config({"tariff_preset": k})
        for dn, d in DAYS.items():
            for h in range(24):
                got = prof.is_peak(datetime(d.year, d.month, d.day, h))
                ck(got == oracle(k, d, h), f"{k} {dn} {h}:00 — szczyt={got}, oczekiwano {oracle(k, d, h)}")
        pr = TP.prices_for({"tariff_preset": k})
        ck(pr and pr["peak"] == v["peak"] and pr["off_peak"] == v["off"], f"{k}: ceny brutto z presetu")
        ck(abs(TP.prices_for({"tariff_preset": k, "tariff_prices_gross": False})["peak"] - v["peak"] / 1.23) < 1e-3, f"{k}: netto = brutto/1,23")
    # ---- C: planista, strefowe
    for k in keys:
        for now in ((2026, 12, 18, 11, 5), (2026, 7, 15, 11, 5)):
            cfg_extra = {"tariff_preset": k}
            hass, c, sch, rt, d0, d1 = await env(now, soc=25, mode="zone", buy=None, cfg_extra=cfg_extra, pv=0.3, load=14.0)
            TP.apply_to_config(sch.config)
            T.set_profile(T.make_profile(sch.config, prices_fn=sch.buy_hourly_for, eff_fn=lambda: 0.9, source="test"))
            sch.tariff.set_fixed(TP.prices_for(sch.config))
            v = TP.PRESETS[k]
            ck(sch.config["tariff_mode"] == "zone" and sch.config["price_sell_entity"] == TP.SELL_ENTITY, f"{k}: konfiguracja po apply")
            for h in range(24):
                dt = datetime(now[0], now[1], now[2], h, tzinfo=TZ)
                exp = v["peak"] if oracle(k, d0, h) else v["off"]
                ck(abs(sch.tariff.get_price(dt) - exp) < 1e-9, f"{k} {d0} {h}:00 cena {sch.tariff.get_price(dt)} ≠ {exp}")
            try:
                res = await sch.suggest()
                ck(isinstance(res, dict) and "proposals" in res, f"{k} {d0}: planista zwraca propozycje")
            except Exception as e:  # noqa: BLE001
                ck(False, f"{k} {d0}: planista rzucił {type(e).__name__}: {e}")
    # ---- D: taryfy dynamiczne: zakup z modelu + RCE, sprzedaż = RCE
    rce_day = [0.30, 0.28, 0.27, 0.27, 0.29, 0.35, 0.50, 0.70, 0.75, 0.60, 0.40, 0.25, 0.15, 0.12, 0.20, 0.40, 0.65, 0.95, 1.10, 0.90, 0.70, 0.55, 0.42, 0.35]
    for k in dyn:
        cfgp = {"tariff_preset": k}
        fit = TP.dynamic_fit(cfgp)
        ck(fit and abs(fit["a"] - 1.23) < 1e-9, f"{k}: model a=VAT")
        pred = PF.predict(rce_day, fit)
        ck(pred and len(pred) == 24 and all(0.3 < x < 3.5 for x in pred), f"{k}: ceny godzinowe w rozsądnym zakresie")
        d_ = TP.DYNAMIC[k]
        exp = round(1.23 * rce_day[18] + (d_["mark_net"] + TP.AKCYZA) * 1.23 + d_["dist"], 4)
        ck(abs(pred[18] - exp) < 1e-3, f"{k}: cena 18:00 {pred[18]} ≠ {exp}")
        now = (2026, 12, 18, 12, 10)
        hass, c, sch, rt, d0, d1 = await env(now, soc=30, mode="zone", buy=None, cfg_extra=cfgp, pv=0.3, load=14.0)
        TP.apply_to_config(sch.config)
        ck(sch.config["tariff_mode"] == "dynamic" and sch.config["price_buy_entity"] == TP.BUY_ENTITY and sch.config["price_sell_entity"] == TP.SELL_ENTITY, f"{k}: konfiguracja po apply")
        S = hass.states
        tz = "+01:00"
        buy0, buy1 = PF.predict(rce_day, fit), PF.predict([x + 0.01 for x in rce_day], fit)
        S.set(TP.BUY_ENTITY, buy0[12], {"prices_today": PF.series(d0, buy0, tz), "prices_tomorrow": PF.series(d1, buy1, tz)})
        S.set(TP.SELL_ENTITY, rce_day[12], {"prices_today": PF.series(d0, rce_day, tz), "prices_tomorrow": PF.series(d1, [x + 0.01 for x in rce_day], tz)})
        T.set_profile(T.make_profile(sch.config, prices_fn=sch.buy_hourly_for, eff_fn=lambda: 0.9, source="test"))
        got = sch.buy_hourly_for(d0)
        ck(got and len(got) == 24 and all(abs(a - b) < 1e-3 for a, b in zip(got, buy0)), f"{k}: odczyt godzinowych cen zakupu z czujnika własnego")
        ck(sch.buy_hourly_for(d1) is not None, f"{k}: ceny zakupu na jutro")
        rr = sch._read_rce_arrays()
        ck(rr.get(d0.isoformat()) and abs(rr[d0.isoformat()][18] - rce_day[18]) < 1e-3, f"{k}: odczyt cen sprzedaży RCE z czujnika własnego")
        ck(T.get_profile().dynamic_for(d0), f"{k}: profil dynamiczny aktywny")
        dt = datetime(2026, 12, 18, 3, tzinfo=TZ)
        ck(abs(sch.tariff.get_price(dt) - buy0[3]) < 1e-3, f"{k}: get_price = cena godzinowa")
        try:
            res = await sch.suggest()
            ck(isinstance(res, dict) and "proposals" in res, f"{k}: planista (dynamiczna) zwraca propozycje")
        except Exception as e:  # noqa: BLE001
            ck(False, f"{k}: planista (dynamiczna) rzucił {type(e).__name__}: {e}")
    # ---- E: „ceny z encji” jako alternatywa: preset daje tylko okna
    for k in keys + dyn:
        cfg = {"tariff_preset": k, "tariff_price_source": "entity", "price_buy_entity": "sensor.moja_cena", "price_sell_entity": "sensor.moja_sprzedaz"}
        TP.apply_to_config(cfg)
        ck(cfg["price_buy_entity"] == "sensor.moja_cena" and cfg["price_sell_entity"] == "sensor.moja_sprzedaz", f"{k}: encje użytkownika zostają")
        ck(TP.prices_for(cfg) is None and TP.dynamic_fit(cfg) is None and not TP.feeds(cfg) and TP.from_entities(cfg), f"{k}: bez cen z presetu")
        ck(cfg["tariff_mode"] == ("auto" if TP.PRESETS[k].get("dynamic") else "zone"), f"{k}: tryb {cfg['tariff_mode']}")
        if k in keys:
            prof = T.profile_from_config(cfg)
            ck(all(prof.is_peak(datetime(2026, 12, 16, h)) == oracle(k, date(2026, 12, 16), h) for h in range(24)), f"{k}: okna z presetu także przy cenach z encji")
    print("ALL PRESETS FAILS", fails)
    sys.exit(1 if fails else 0)
asyncio.run(main())
