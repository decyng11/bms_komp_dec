"""Konfigurator powiadomień: katalog rodzajów, ustawienia użytkownika (włącz, telefon, odstęp, cisza nocna, progi)
i harmonogram podsumowań. Ustawienia trzyma runtime (rt.state["notify_cfg"]) — działają bez otwartej karty."""
from __future__ import annotations

import math
import re
from typing import Any

# Odstępy do wyboru (minuty): ile najkrócej między dwoma powiadomieniami tego samego rodzaju. 0 = bez limitu.
COOLDOWNS = (0, 5, 15, 30, 60, 180, 360, 720, 1200, 1440, 10080)

# key: (grupa, nazwa, opis, domyślnie włączone, domyślnie na telefon, odstęp [min], przez ciszę nocną, próg)
# próg: (etykieta, jednostka, domyślna, min, max, krok) albo None
CATALOG: dict[str, tuple] = {
    # --- bateria
    "low_soc": ("Bateria", "Niski stan baterii", "SOC spadł do progu odcięcia falownika (+3%).", True, True, 360, False, None),
    "battery_full": ("Bateria", "Bateria naładowana do pełna", "SOC osiągnął 100% (raz na dobę).", False, True, 1440, False, None),
    "grid_charge_target": ("Bateria", "Ładowanie z sieci poniżej celu", "Po końcu ładowania z sieci SOC jest niższy niż cel planu.", True, True, 720, False,
                           ("tolerancja", "pkt %", 5.0, 1.0, 30.0, 1.0)),
    "battery_temp_high": ("Bateria", "Wysoka temperatura baterii", "Temperatura baterii powyżej progu.", True, True, 180, True,
                          ("próg", "°C", 45.0, 30.0, 70.0, 1.0)),
    "battery_temp_low": ("Bateria", "Niska temperatura baterii", "Temperatura baterii poniżej progu (ładowanie LiFePO4 poniżej 0 °C szkodzi).", True, True, 360, False,
                         ("próg", "°C", 3.0, -20.0, 15.0, 1.0)),
    "battery_health": ("Bateria", "Spadek sprawności baterii", "Sprawność cyklu z 30 dni spadła względem 90 dni o więcej niż próg.", True, True, 10080, False,
                       ("spadek", "pkt %", 3.0, 1.0, 20.0, 0.5)),
    "bms_alarm": ("Bateria", "BMS: alarm baterii", "BMS baterii dodanej w zakładce „Baterie BMS” zgłasza ostrzeżenie, zabezpieczenie albo awarię.", True, True, 60, True, None),
    "bms_delta": ("Bateria", "BMS: duża różnica napięć ogniw", "Różnica między najwyższym i najniższym ogniwem trzyma się powyżej progu przez 5 minut. Przy końcu ładowania większa różnica bywa normalna.", True, False, 720, False,
                  ("próg", "mV", 150.0, 20.0, 1000.0, 10.0)),
    "bms_temp_high": ("Bateria", "BMS: gorąca bateria", "Czujnik w baterii (z BMS) powyżej progu przez minutę.", True, True, 180, True,
                      ("próg", "°C", 50.0, 30.0, 80.0, 1.0)),
    "bms_temp_low": ("Bateria", "BMS: zimna bateria", "Czujnik w baterii (z BMS) poniżej progu przez 5 minut. Ładowanie LiFePO4 poniżej 0 °C szkodzi.", True, False, 360, False,
                     ("próg", "°C", 2.0, -20.0, 15.0, 1.0)),
    "bms_lost": ("Bateria", "BMS: brak połączenia z baterią", "Od 10 minut nie ma odczytu z BMS (Bluetooth, kabel albo drugi EMS). Nie wpływa na sterowanie.", True, False, 720, False, None),
    # --- falownik
    "alarm": ("Falownik", "Alarm falownika", "Kod błędu/ostrzeżenia z falownika (z opisem Fxx).", True, True, 60, True, None),
    "comm_loss": ("Falownik", "Brak danych z falownika", "Od 10 min brak odczytu SOC i mocy sieci.", True, True, 180, True, None),
    "planned_outage": ("Falownik", "Planowane wyłączenie prądu", "Operator zapowiedział wyłączenie pod Twoim adresem: EMS pyta, czy przygotować baterię (po włączeniu w ustawieniach).", True, True, 0, False, None),
    "grid_outage": ("Falownik", "Zanik i powrót sieci", "Zanik i powrót napięcia: cała sieć albo pojedyncza faza (L2, L3).", True, True, 15, True,
                    ("próg napięcia", "V", 100.0, 50.0, 200.0, 5.0)),
    "phase_overload": ("Falownik", "Przeciążona faza", "Jedna faza pobiera z sieci ponad próg przez 3 min (bezpiecznik 25 A to ok. 5,7 kW, 20 A to 4,6 kW).", True, True, 60, True,
                       ("próg mocy", "kW", 5.5, 2.0, 30.0, 0.5)),
    "command_unconfirmed": ("Falownik", "Falownik nie potwierdził komendy", "Po komendzie i jej ponowieniu stan falownika się nie zgadza.", True, True, 60, False, None),
    "sensor_fault": ("Falownik", "Podejrzany czujnik", "PV stoi na zerze mimo słonecznej prognozy albo SOC nie zmienia się mimo przepływu mocy baterii. Plan wtedy nie ufa bieżącej korekcie PV.", True, True, 360, False, None),
    "counter_fault": ("Falownik", "Licznik falownika się nie zgadza", "Licznik „dziś” stoi albo mocno odbiega od energii policzonej z mocy (ostatnie 3 h).", True, True, 1440, False, None),
    "drift": ("Falownik", "Parametr zmienił wartość po zapisie", "Wartość zapisana do falownika zmieniła się po kilku minutach.", True, True, 30, False, None),
    "inverter_changed": ("Falownik", "Ktoś zmienił ustawienia falownika", "Ustawienie zmieniło się poza EMS i Home Assistantem (ekran falownika, aplikacja producenta, serwis, drugi sterownik). Z pytaniem, czy przywrócić.", True, True, 0, False, None),
    "inverter_firmware": ("Falownik", "Nowe oprogramowanie falownika", "Zmieniła się wersja oprogramowania. EMS sprawdza, czy nadal widzi ustawienia, którymi steruje.", True, True, 0, False, None),
    "guard_action": ("Falownik", "Zadziałało zabezpieczenie", "Zabezpieczenie zatrzymało sprzedaż albo odblokowało ładowanie z PV.", True, True, 60, False, None),
    "grid_charge_stalled": ("Falownik", "Okno ładowania trwa, a bateria się nie ładuje", "Trwa zaplanowane ładowanie z sieci, SOC jest poniżej celu planu, ale bateria nie przyjmuje energii (np. próg startu SOC albo prąd ładowania w falowniku).", True, True, 180, False, None),
    "grid_limit": ("Falownik", "Przekroczony limit poboru z sieci", "Pobór z sieci przekracza ustawiony limit przyłącza mimo ograniczenia mocy ładowania.", True, True, 60, False, None),
    "high_import": ("Falownik", "Duży pobór z sieci", "Pobór z sieci powyżej progu przez 5 minut.", False, True, 60, False,
                    ("próg", "kW", 7.0, 1.0, 30.0, 0.5)),
    # --- ceny i plan
    "pge_due": ("Podsumowania", "Rachunek PGE: zbliża się termin płatności", "Po połączeniu konta PGE: do 3 dni przed terminem, raz na rachunek.", True, True, 0, False, None),
    "pge_invoice": ("Podsumowania", "Rachunek PGE: nowa faktura", "Po połączeniu konta PGE: gdy pojawi się nowa faktura (sprawdzane raz na dobę, wysyłane między 9 a 21).", True, True, 0, False, None),
    "rce_missing": ("Ceny i plan", "Brak cen RCE na jutro", "Po 18:00 nadal brak pełnych cen RCE na jutro.", True, True, 1200, False, None),
    "rce_negative": ("Ceny i plan", "Niskie / ujemne ceny RCE jutro", "Jutro są godziny z ceną sprzedaży ≤ progu — lepiej ładować baterię niż eksportować.", True, True, 1440, False,
                     ("próg", "zł/kWh", 0.0, -1.0, 1.0, 0.01)),
    "set_off": ("Ceny i plan", "Zestaw potrzebny w planie jest wyłączony", "Plan przewiduje okno (ładowanie z sieci albo sprzedaż) w ciągu 90 minut, a przełącznik zestawu jest wyłączony — okno nie wystartuje.", True, True, 720, False, None),
    "rce_high": ("Ceny i plan", "Wysoka cena sprzedaży jutro", "Jutro cena RCE przekracza próg; podaje godzinę i plan sprzedaży.", True, True, 1440, False,
                 ("próg", "zł/kWh", 1.0, 0.1, 5.0, 0.05)),
    "plan_tomorrow": ("Ceny i plan", "Plan na jutro", "Po opublikowaniu cen na jutro (ok. 16:30): kiedy ładowanie z sieci, kiedy sprzedaż z baterii, ile na tym zarobisz i ile PV jest prognozowane — jedno krótkie zdanie, raz na dobę. Domyślnie tylko w skrzynce (dzwonek).", True, False, 1440, False, None),
    "sunny_day": ("Ceny i plan", "Pierwszy słoneczny dzień", "Po kilku pochmurnych dniach z rzędu wieczorem informuje, że jutro ma być słonecznie (prognoza PV wyraźnie powyżej zwykłego poziomu). Najwyżej raz na dobę.", True, False, 1440, True, None),
    "forecast_drift": ("Ceny i plan", "Prognozy stale się rozjeżdżają", "Przez kilka ostatnich dób prognoza PV albo zużycia domu była stale za wysoka (albo za niska) o ponad 25% — plan może przez to źle ładować baterię. Najwyżej raz w tygodniu, tylko w panelu.", True, False, 10080, False, None),
    "bill_goal": ("Ceny i plan", "Cel miesięczny: ostrzeżenie", "Ustawiłeś cel miesięczny (najwyżej tyle wydam na prąd) i przy obecnym tempie go przekroczysz albo już przekroczyłeś. Raz w tygodniu, dopóki sytuacja się nie zmieni. Tylko szacunek z bilansu z siecią — bez opłat stałych.", True, True, 10080, False, None),
    "pv_caution": ("Ceny i plan", "Propozycja: ostrożność prognozy PV", "Z ocen dobowych wynika, że prognoza PV bywa stale zawyżona (albo zaniżona) — EMS proponuje zmianę ostrożności planu. Nic nie zmienia sam; zatwierdzasz jednym kliknięciem (Zysk i log → Trafność prognoz). Najwyżej raz w tygodniu.", True, False, 10080, False, None),
    "buy_prices_missing": ("Ceny i plan", "Brak cen zakupu (taryfa dynamiczna)", "Taryfa dynamiczna, a encja zakupu nie podaje cen godzinowych na dziś.", True, True, 1440, False, None),
    "pv_forecast_missing": ("Ceny i plan", "Brak prognozy PV", "Po 18:00 brak godzinowej prognozy PV na jutro (Solcast / Forecast.Solar).", True, True, 1440, False, None),
    "weak_pv": ("Ceny i plan", "Słaba prognoza PV na jutro", "Prognoza PV na jutro poniżej progu (z informacją o planowanym ładowaniu z sieci).", True, True, 1440, False,
                ("próg", "kWh", 3.0, 0.5, 50.0, 0.5)),
    "load_above": ("Ceny i plan", "Zużycie dziś ponad prognozę", "Prognoza bieżąca zużycia (tempo dnia) wyższa niż prognoza dnia o więcej niż próg.", True, True, 1440, False,
                   ("próg", "%", 30.0, 10.0, 200.0, 5.0)),
    "proposal": ("Ceny i plan", "Codzienna propozycja harmonogramu", "Propozycja z 16:00 (co by się zmieniło w godzinach).", True, False, 0, False, None),
    "plan_decision": ("Ceny i plan", "Plan czeka na zatwierdzenie", "Przy wyłączonym auto-stosowaniu: nowe godziny z planu z 16:00. W aplikacji Home Assistant ma przyciski Zatwierdź i Odrzuć.", True, True, 0, False, None),
    "morning_guard": ("Ceny i plan", "Straż poranka: wymagane ładowanie nocne nie jest ustawione", "Plan wymaga okna ładowania z sieci (bateria nie wystarczy do rana), a godziny w falowniku nie są takie jak w planie — na ok. 2 godziny przed startem okna.", True, True, 720, False, None),
    "auto_apply": ("Ceny i plan", "Auto-stosowanie zmieniło harmonogram", "Które godziny zmieniono (z możliwością cofnięcia).", True, True, 0, False, None),
    "plan_floor": ("Ceny i plan", "Plan: bateria dojdzie do progu", "Plan 24 h przewiduje zejście SOC do progu odcięcia falownika w ciągu 16 h (dom pobierałby z sieci), mimo zaplanowanego ładowania i sprzedaży.", True, True, 720, False, None),
    "plan_error": ("Ceny i plan", "Plan niedostępny", "Planer nie mógł policzyć planu (np. brak SOC).", True, True, 360, False, None),
    "schedule_skipped": ("Ceny i plan", "Pominięty start harmonogramu", "Start sprzedaży/ładowania pominięty (SOC, cena, zabezpieczenie).", False, True, 60, False, None),
    # --- działanie
    "sale": ("Działanie", "Sprzedaż z baterii: start i koniec", "Harmonogram rozpoczął albo zakończył sprzedaż.", False, True, 0, False, None),
    "grid_charge": ("Działanie", "Ładowanie z sieci: start i koniec", "Harmonogram włączył albo wyłączył ładowanie z sieci.", False, True, 0, False, None),
    "price_reaction": ("Działanie", "Reakcja na niską cenę", "Eksport wstrzymany przy niskiej/ujemnej cenie RCE i wznowiony.", False, True, 0, False, None),
    "data_repair": ("Działanie", "Naprawiono uszkodzone dane", "Plik zapisu (księga zysków, statystyki, historia zużycia…) był uszkodzony — EMS go naprawił przy starcie i zachował kopię oryginału.", True, True, 0, False, None),
    "update_available": ("Działanie", "Nowa wersja EMS", "Chmura EMS ma nowszą wersję. Sama się nie instaluje. Tylko przy połączeniu z chmurą.", True, False, 0, False, None),
    "record": ("Działanie", "Pobity rekord", "Rano, gdy wczoraj padł rekord produkcji, zysku albo najmniejszego poboru. Od 30 dni historii.", True, False, 0, False, None),
    "night_draw": ("Działanie", "Nocny pobór wyższy niż zwykle", "Rano: średni pobór domu w nocy (1:00–5:00) jest wyraźnie wyższy niż zwykle — coś zostało włączone na noc. Raz na dobę.", True, True, 1440, False,
                   ("ile razy więcej niż zwykle", "×", 1.6, 1.2, 5.0, 0.1)),
    "profile_plan": ("Działanie", "Profil z kalendarza: start i koniec", "Profil zaplanowany na daty (np. urlop) włączył się albo się skończył, i co przywrócono.", True, True, 0, False, None),
    # --- urządzenia (zakładka „Urządzenia”; przy każdym urządzeniu można też wyłączyć jego powiadomienia)
    "device_cycle": ("Urządzenia", "Koniec cyklu urządzenia", "Pralka, zmywarka, suszarka… skończyła — czas, kWh i koszt cyklu.", True, True, 0, False, None),
    "fleet_alert": ("Falownik", "Kilka falowników: alarm", "Falownik nie odpowiada, rozjazd trybu master/slave, bateria odstająca od reszty zestawu, wysoka temperatura. Raz na dobę dla każdego zestawu alarmów.", True, True, 0, True, None),
    "ev_session": ("Urządzenia", "Koniec sesji ładowania EV", "Po odłączeniu auta albo zakończeniu ładowania: ile kWh poszło i ile to szacunkowo kosztowało. Krótsze niż 0,2 kWh pomijamy.", True, False, 0, True, None),
    "device_anomaly": ("Urządzenia", "Nietypowa praca urządzenia", "Ciągła praca dłużej niż limit urządzenia albo zużycie dnia ponad 2× typowe.", True, True, 360, False, None),
    "device_shed": ("Urządzenia", "Oszczędzanie energii: urządzenia wyłączone", "Przy SOC poniżej progu EMS wyłączył sterowalne urządzenia, a po odbiciu SOC włączył je z powrotem.", True, True, 180, False, None),
    "device_hint": ("Urządzenia", "Uruchom teraz (urządzenia elastyczne)", "Nadwyżka PV albo najtańsza godzina — dobry moment na pralkę, bojler, auto… (raz na dobę na urządzenie).", True, True, 0, False, None),
    "device_plan": ("Urządzenia", "Plan dla elastycznych urządzeń", "Wieczorem: najlepsze okno na jutro dla każdego elastycznego urządzenia.", True, False, 0, False, None),
    "devices_unknown": ("Urządzenia", "Nierozpoznany odbiornik", "Powtarzalny pobór w „reszcie domu” o tej samej godzinie — warto dodać takie urządzenie.", True, False, 10080, False, None),
    "grid_voltage_high": ("Falownik", "Wysokie napięcie sieci", "Średnia 10-minutowa napięcia sieci zbliża się do progu odłączenia falownika (253 V) — produkcja PV może być ucinana. Raz na dobę.", True, False, 1440, False,
                          ("próg", "V", 250.0, 240.0, 256.0, 1.0)),
    "pv_string": ("Falownik", "Jeden ze stringów PV nie produkuje", "String PV1 albo PV2 daje prawie zero, a drugi pracuje normalnie (ponad 30 minut). Tylko dla stringa, który w ostatnich 30 dobach realnie produkował. Raz na dobę.", True, True, 1440, False, None),
    "pv_dead": ("Falownik", "PV nie produkuje mimo słońca", "Prognoza na tę godzinę to co najmniej 1 kW, a PV daje prawie zero od ponad 40 minut (bateria nie jest pełna). Śnieg, wyłączony rozłącznik DC, awaria falownika. Raz na dobę.", True, True, 1440, False, None),
    "inverter_temp_high": ("Falownik", "Wysoka temperatura falownika", "Któraś z temperatur falownika (radiator, DC, AC) przekracza próg — falownik może ograniczać moc. Raz na dobę.", True, False, 1440, False,
                           ("próg", "°C", 75.0, 50.0, 100.0, 1.0)),
    "pv_voltage_high": ("Falownik", "Wysokie napięcie stringu PV", "Napięcie stringu PV zbliża się do limitu falownika (mrozy podnoszą napięcie paneli). Raz na dobę. Przy wartości 480 V próg dobiera się z typu falownika (trójfazowy HV 950 V, trójfazowy LV 750 V); inna wartość zastępuje ten dobór.", True, False, 1440, False,
                        ("próg", "V", 480.0, 100.0, 1000.0, 10.0)),
    "pv_under": ("Falownik", "PV poniżej prognozy kilka dni z rzędu", "Przez 3 kolejne doby produkcja PV była poniżej 60% prognozy (śnieg, zabrudzenie, zacienienie, awaria stringu?). Najwyżej raz w tygodniu.", True, False, 10080, False, None),
    "island_overload": ("Urządzenia", "Duży pobór przy zaniku sieci", "W czasie zaniku sieci pobór domu przekracza próg — lista urządzeń, które obciążają baterię.", True, True, 15, True,
                        ("próg", "kW", 5.0, 0.5, 30.0, 0.5)),
    "heat_pump_watch": ("Urządzenia", "Pompa ciepła: grzałka i duże zużycie", "Włączyła się grzałka albo pompa zużyła wyraźnie więcej niż zwykle przy podobnej temperaturze.", True, True, 720, False,
                        ("więcej niż zwykle o", "%", 35.0, 10.0, 200.0, 5.0)),
    # --- podsumowania (godziny w części „Harmonogram podsumowań”)
    "summary_daily": ("Podsumowania", "Podsumowanie dnia", "Bilans zł, energia, SOC min/max, plan kontra wykonanie (prognoza PV, sprzedaż), zabezpieczenia, co zrobił harmonogram, jutro: PV i plan.", True, True, 0, False, None),
    "summary_weekly": ("Podsumowania", "Podsumowanie tygodnia", "Sumy tygodnia, porównanie z poprzednim, najlepszy/najgorszy dzień, sprawność.", True, True, 0, False, None),
    "summary_monthly": ("Podsumowania", "Raport miesięczny", "Raport za poprzedni miesiąc z porównaniem do wcześniejszego.", True, True, 0, False, None),
}

# Domyślne ustawienia po przeglądzie (0.9.6.12): na telefon tylko to, co wymaga reakcji; reszta w skrzynce (dzwonek) albo wyłączona.
# Zapisane ustawienia użytkownika mają pierwszeństwo — zmiana dotyczy tylko rodzajów, których jeszcze nie ruszał.
_PHONE = ("low_soc alarm comm_loss grid_outage grid_limit command_unconfirmed battery_temp_high plan_floor plan_error "
          "grid_charge_stalled data_repair fleet_alert island_overload planned_outage phase_overload heat_pump_watch").split()
_BELL = ("rce_missing buy_prices_missing pv_forecast_missing set_off weak_pv load_above night_draw device_hint device_anomaly "
         "device_shed battery_temp_low battery_health bill_goal drift sensor_fault counter_fault grid_charge_target guard_action device_cycle").split()
_OFF = "rce_high rce_negative auto_apply profile_plan morning_guard summary_weekly summary_monthly".split()
for _keys, _on, _ph in ((_PHONE, True, True), (_BELL, True, False), (_OFF, False, False)):
    for _k in _keys:
        _row = list(CATALOG[_k])
        _row[3], _row[4] = _on, _ph
        CATALOG[_k] = tuple(_row)
GROUPS = ("Bateria", "Falownik", "Ceny i plan", "Działanie", "Urządzenia", "Podsumowania")

# Ważność rodzaju: 1 = krytyczne (zawsze przerywa: bateria, falownik, zabezpieczenia, plan zagrożony), 2 = ważne (braki danych, zmiany
# harmonogramu, podsumowania), 3 = informacyjne (cykle urządzeń, podpowiedzi, ceny „do wiadomości”). Poziom „na telefon” wybiera, od jakiej
# ważności wysyłamy na telefon i do powiadomień HA; skrzynka panelu (dzwonek) dostaje ZAWSZE wszystko, więc nic nie ginie.
PRIORITY: dict[str, int] = {
    "low_soc": 1, "alarm": 1, "comm_loss": 1, "grid_outage": 1, "island_overload": 1, "battery_temp_high": 1, "battery_temp_low": 1, "bms_alarm": 1, "bms_temp_high": 1, "bms_temp_low": 2, "bms_delta": 2, "bms_lost": 2,
    "command_unconfirmed": 1, "sensor_fault": 1, "counter_fault": 2, "drift": 1, "inverter_changed": 1, "inverter_firmware": 2, "guard_action": 1, "grid_limit": 1, "grid_charge_stalled": 1, "plan_floor": 1, "set_off": 1,
    "morning_guard": 1, "grid_charge_target": 1, "planned_outage": 2, "plan_decision": 2,
    "pge_due": 2, "pge_invoice": 2, "rce_missing": 2, "data_repair": 2, "buy_prices_missing": 2, "pv_forecast_missing": 2, "plan_error": 2, "auto_apply": 2, "battery_health": 2,
    "device_anomaly": 2, "device_shed": 2, "phase_overload": 2, "heat_pump_watch": 2, "profile_plan": 2, "night_draw": 2, "weak_pv": 2, "rce_negative": 2, "summary_daily": 2, "summary_weekly": 2, "summary_monthly": 2,
    "bill_goal": 2, "forecast_drift": 3, "sunny_day": 3, "rce_high": 3, "plan_tomorrow": 3, "pv_caution": 3, "load_above": 3, "high_import": 3, "battery_full": 3, "proposal": 3, "schedule_skipped": 3, "sale": 3, "grid_charge": 3,
    "price_reaction": 3, "record": 3, "update_available": 3, "grid_voltage_high": 2, "pv_under": 2, "pv_string": 2, "pv_dead": 2, "inverter_temp_high": 2, "pv_voltage_high": 2, "device_cycle": 3, "ev_session": 3, "fleet_alert": 2, "device_hint": 3, "device_plan": 3, "devices_unknown": 3,
}
PRIO_LABELS = {1: "krytyczne", 2: "ważne", 3: "info"}
PHONE_LEVELS = ("all", "important", "critical")           # wszystkie / ważne i krytyczne / tylko krytyczne
PHONE_LEVEL_MAX = {"all": 3, "important": 2, "critical": 1}
DEFAULT_PHONE_LEVEL = "important"
DEFAULT_AUTO_READ = True
DEFAULT_SCHED = {
    "quiet": {"on": False, "start": "22:00", "end": "07:00"},
    "daily": {"time": "21:00"},
    "weekly": {"weekday": 6, "time": "20:00"},        # 0 = poniedziałek … 6 = niedziela
    "monthly": {"day": 1, "time": "08:00"},
}
_HM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _kind_default(key: str) -> dict[str, Any]:
    g, _n, _d, on, phone, cd, quiet_ok, thr = CATALOG[key]
    out = {"on": on, "phone": phone, "cooldown": cd, "quiet_ok": quiet_ok}
    if thr:
        out["thr"] = thr[2]
    return out


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _hm(v: Any, default: str) -> str:
    s = str(v or "").strip()[:5]
    return s if _HM.match(s) else default


SERVICE_RE = re.compile(r"notify\.[a-z0-9_]+")
_NOT_PHONES = ("persistent_notification", "send_message")     # tylko HA albo wymaga wskazania encji — nie da się na nie wysłać jak na telefon


def phone_services(hass) -> list[str]:
    """Usługi notify z Home Assistanta do wyboru w panelu; aplikacje w telefonie na początku."""
    try:
        names = hass.services.async_services().get("notify", {})
    except Exception:  # noqa: BLE001
        return []
    return [f"notify.{n}" for n in sorted(names, key=lambda n: (not n.startswith("mobile_app_"), n)) if n not in _NOT_PHONES]


def service(rt) -> str | None:
    """Usługa, na którą idą powiadomienia na telefon: wybrana w panelu, a bez wyboru ta z konfiguracji integracji."""
    saved = rt.state.get("notify_cfg")
    chosen = saved.get("notify_service") if isinstance(saved, dict) else None
    if isinstance(chosen, str) and SERVICE_RE.fullmatch(chosen):
        return chosen
    return str(rt.cfg.get("notify_service") or "").strip() or None


def effective(raw: dict | None) -> dict[str, Any]:
    """Ustawienia użytkownika nałożone na domyślne; śmieci i nieznane klucze są pomijane."""
    raw = raw if isinstance(raw, dict) else {}
    kinds_raw = raw.get("kinds") if isinstance(raw.get("kinds"), dict) else {}
    kinds: dict[str, dict] = {}
    for key, spec in CATALOG.items():
        k = _kind_default(key)
        r = kinds_raw.get(key) if isinstance(kinds_raw.get(key), dict) else {}
        for b in ("on", "phone", "quiet_ok"):
            if isinstance(r.get(b), bool):
                k[b] = r[b]
        cd = _num(r.get("cooldown"))
        if cd is not None and int(cd) in COOLDOWNS:
            k["cooldown"] = int(cd)
        thr = spec[7]
        if thr:
            t = _num(r.get("thr"))
            if t is not None:
                k["thr"] = min(thr[4], max(thr[3], t))
        kinds[key] = k
    sched_raw = raw.get("sched") if isinstance(raw.get("sched"), dict) else {}
    q = sched_raw.get("quiet") if isinstance(sched_raw.get("quiet"), dict) else {}
    d = sched_raw.get("daily") if isinstance(sched_raw.get("daily"), dict) else {}
    w = sched_raw.get("weekly") if isinstance(sched_raw.get("weekly"), dict) else {}
    m = sched_raw.get("monthly") if isinstance(sched_raw.get("monthly"), dict) else {}
    wd = _num(w.get("weekday"))
    md = _num(m.get("day"))
    sched = {
        "quiet": {"on": bool(q.get("on")) if isinstance(q.get("on"), bool) else DEFAULT_SCHED["quiet"]["on"],
                  "start": _hm(q.get("start"), DEFAULT_SCHED["quiet"]["start"]),
                  "end": _hm(q.get("end"), DEFAULT_SCHED["quiet"]["end"])},
        "daily": {"time": _hm(d.get("time"), DEFAULT_SCHED["daily"]["time"])},
        "weekly": {"weekday": int(wd) if wd is not None and 0 <= wd <= 6 else DEFAULT_SCHED["weekly"]["weekday"],
                   "time": _hm(w.get("time"), DEFAULT_SCHED["weekly"]["time"])},
        "monthly": {"day": int(md) if md is not None and 1 <= md <= 28 else DEFAULT_SCHED["monthly"]["day"],
                    "time": _hm(m.get("time"), DEFAULT_SCHED["monthly"]["time"])},
    }
    pl = raw.get("phone_level")
    ar = raw.get("auto_read")
    svc = raw.get("notify_service")                 # telefon wybrany w panelu; "" = usługa z konfiguracji integracji
    return {"kinds": kinds, "sched": sched,
            "notify_service": svc if isinstance(svc, str) and SERVICE_RE.fullmatch(svc) else "",
            "phone_level": pl if pl in PHONE_LEVELS else DEFAULT_PHONE_LEVEL,
            "auto_read": ar if isinstance(ar, bool) else DEFAULT_AUTO_READ}


def priority(key: str) -> int:
    """Ważność rodzaju (1 krytyczne … 3 info); nieznany rodzaj traktujemy jako „ważny”, żeby go nie gubić."""
    return PRIORITY.get(key, 2)


def phone_allows(cfg: dict, key: str) -> bool:
    """Czy rodzaj przechodzi przez wybrany poziom „na telefon” (poziom nie dotyczy skrzynki panelu — ta dostaje wszystko)."""
    return priority(key) <= PHONE_LEVEL_MAX.get(cfg.get("phone_level"), PHONE_LEVEL_MAX[DEFAULT_PHONE_LEVEL])


def kind(cfg: dict, key: str) -> dict[str, Any]:
    """Ustawienia jednego rodzaju (nieznany rodzaj, np. „test” → włączony, na telefon, bez limitu)."""
    k = (cfg.get("kinds") or {}).get(key)
    if k is None:
        return _kind_default(key) if key in CATALOG else {"on": True, "phone": True, "cooldown": 0, "quiet_ok": True}
    return k


def threshold(cfg: dict, key: str) -> float | None:
    k = kind(cfg, key)
    spec = CATALOG.get(key)
    return k.get("thr", spec[7][2] if spec and spec[7] else None)


def in_quiet(cfg: dict, hour: int, minute: int) -> bool:
    """Czy godzina hh:mm wypada w ciszy nocnej (okno może przechodzić przez północ)."""
    q = (cfg.get("sched") or {}).get("quiet") or {}
    if not q.get("on"):
        return False
    s = int(q["start"][:2]) * 60 + int(q["start"][3:5])
    e = int(q["end"][:2]) * 60 + int(q["end"][3:5])
    t = hour * 60 + minute
    if s == e:
        return False
    return s <= t < e if s < e else (t >= s or t < e)


def catalog_payload() -> list[dict[str, Any]]:
    """Opis rodzajów dla karty (kolejność = kolejność wyświetlania)."""
    out = []
    for key, (g, n, d, on, phone, cd, quiet_ok, thr) in CATALOG.items():
        item = {"key": key, "group": g, "name": n, "desc": d, "prio": priority(key),
                "default": {"on": on, "phone": phone, "cooldown": cd, "quiet_ok": quiet_ok}}
        if thr:
            item["thr"] = {"label": thr[0], "unit": thr[1], "default": thr[2], "min": thr[3], "max": thr[4], "step": thr[5]}
        out.append(item)
    return out
