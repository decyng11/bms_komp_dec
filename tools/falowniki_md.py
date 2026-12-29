"""Składa docs/FALOWNIKI.md z map falowników, żeby dokument i formularz w programie mówiły to samo: python3 tools/falowniki_md.py"""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "custom_components/bms_komp_dec/direct/inverter_definitions"
KIND = {"modbus_tcp": "Modbus TCP", "tcp": "logger Solarman", "goodwe_udp": "GoodWe Wi-Fi (UDP)", "modbus_rtu": "konwerter (TCP Server)",
        "eybond": "moduł SmartESS", "luxpower": "moduł LuxPower"}
brands = []
for p in sorted(D.glob("ems_*.yaml")):
    brands.append({**yaml.safe_load(p.read_text(encoding="utf-8")), "profile": p.name})
brands += yaml.safe_load((D / "marki.yaml").read_text(encoding="utf-8"))["marki"]
brands.sort(key=lambda b: b["label"].lower())
con = lambda b: {"transport": "modbus_tcp", "port": 502, "slave": 1, **(b.get("connect") or {})}  # noqa: E731
out = ["# Falowniki w DecSpec EMS: jak dodać każdy z nich", "",
       "Ten dokument powstaje z tych samych plików, z których korzysta formularz w programie.", "",
       "## Wspólne kroki", "",
       "**Home Assistant:** Ustawienia → Urządzenia i usługi → Dodaj integrację → DecSpec EMS → „Falownik przez Wi-Fi: wybierz markę”. Przy pierwszej instalacji: „Kreator”.", "",
       "**Wersja bez Home Assistanta (Raspberry, Proxmox):** Ustawienia → Falownik i serwer → „1. Falownik”.", "",
       "1. Przygotuj falownik według opisu jego marki (niżej).",
       "2. Podaj adres IP i użyj rozpoznawania po adresie (w Home Assistant pozycja „Rozpoznaj sam po adresie IP”) albo wybierz markę z listy. Port, rodzaj połączenia i numer urządzenia wpiszą się same.",
       "3. Zapisz i porównaj odczyty z aplikacją producenta: bateria na minusie = ładowanie, sieć na minusie = oddawanie.",
       "4. Włącz zapis do falownika, ale przełącznik „Falownik inny niż Deye: tryb próbny” zostaw włączony. Uruchom Diagnostyka → Zaawansowane → „Test sterowania falownikiem”. EMS przez kilka minut wydaje krótkie polecenia i sprawdza, co naprawdę robi bateria. Zrób to raz wieczorem i raz w słoneczny dzień, przy baterii naładowanej w 30–90%. Sofar i Azzurro nie mają jeszcze tego testu: porównaj wpisy w Dzienniku i sprawdź jedno polecenie ręcznie.",
       "5. Gdy test pokaże ✅ przy każdym poleceniu, wyłącz tryb próbny. Przy ❌ zostaw go włączony: odczyty i wykresy działają bez zmian. Pierwszego dnia EMS może wstrzymać sprzedaż, bo nie zna jeszcze całego dnia.",
       "6. Falownik off-grid nie oddaje prądu do sieci: EMS sam wyłącza przy nim sprzedaż i blokadę ładowania z PV, a test sterowania je pomija.",
       "7. Wyłącz inne programy, które sterują tym samym falownikiem. Dwa sterowniki naraz to pewny kłopot.", "",
       "Nazwy w menu falownika mogą się różnić zależnie od wersji aplikacji i języka.", "",
       "## Lista", "", "| Falownik | Połączenie | Port | Numer |", "|---|---|---|---|"]
# ta sama mapa bywa podłączana na kilka sposobów; sposób z własną instrukcją dostaje własny rozdział
rows = []
for b in brands:
    c = con(b)
    rows.append({**b, "c": c, "full": True})
    rows += [{**b, **x, "c": {**c, **{k: x[k] for k in ("transport", "port") if k in x}}, "full": "guide" in x} for x in b.get("also") or []]
rows.sort(key=lambda b: b["label"].lower())
for b in rows:
    out.append(f"| {b['label']} | {KIND[b['c']['transport']]} | {b['c']['port']} | {b['c']['slave']} |")
for b in (r for r in rows if r["full"]):
    c = b["c"]
    out += ["", f"## {b['label']}", "", f"Modele: {b['models']}.", "", f"Połączenie: {KIND[c['transport']]}, port {c['port']}, numer urządzenia {c['slave']}.", ""]
    out += [f"{i}. {s}" for i, s in enumerate(b["guide"], 1)]
    if b.get("notes"):
        out += ["", "Warto wiedzieć:", "", *[f"- {n}" for n in b["notes"]]]
out += ["", "## Tylko odczyt", "",
        "Te profile czytają falownik przez logger Solarman, ale EMS nie steruje przez nie baterią: Afore, Anenji (hybrydowe), Astro-Energy, CHINT, Hinen, INVT, Kstar, Maxge, Megarevo, Pylontech, Renon, Swatten, TSUN, Solis stringowe i Sofar stringowe. Znajdziesz je w ustawieniach ręcznych, w polu „Profil”.", "",
        "## Nie dodane", "",
        "- **SAJ H1, SolaX G2/G3 (z wbudowanym LAN), KACO NH3:** inne albo tylko częściowe sterowanie przez Modbus.",
        "- **Afore, CHINT ECH, IBC HomeOne:** znane rejestry odczytu, brak potwierdzonych rejestrów sterowania.",
        "- **RCT Power, E3/DC, SENEC, sonnen, LG ESS, Varta, Tesla, Enphase:** własne protokoły albo brak lokalnego sterowania mocą.",
        "- **Hypontech, Hoymiles hybrydowe, Dyness, Kehua:** nie znalazłem dwóch niezależnych opisów rejestrów.",
        "- Falowniki bez baterii: EMS nie ma czym sterować.", ""]
(ROOT / "docs/FALOWNIKI.md").write_text("\n".join(out), encoding="utf-8")
print(len(brands), "marek")
