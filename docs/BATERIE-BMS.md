# Baterie BMS: co działa i jak podłączyć

Zakładka „Baterie BMS” pokazuje napięcie każdego ogniwa, temperatury, prąd, moc, stan naładowania, kondycję, cykle i alarmy prosto z baterii.
**EMS tylko czyta.** Niczego w BMS-ie nie zapisuje i nie steruje falownikiem na podstawie tych danych.

## Włączenie
Ustawienia → przełącznik **Baterie BMS**. Zakładka pojawi się w menu, a w Wykresach część „Baterie BMS”.

## Zasady bezpieczeństwa
- Nie odłączaj kabla między baterią a falownikiem. Użyj wolnego gniazda RS485/RS232/UART albo Bluetooth.
- Sprawdź opis pinów swojej baterii. Na niektórych gniazdach JK jest pełne napięcie baterii: nie podłączaj tego pinu.
- Na jednym kablu RS485 może pracować tylko jeden pytający. Gdy bateria „master” sama odpytuje pozostałe, użyj innego gniazda.

## Sposób 1: Bluetooth (56 rodzajów)
Home Assistant z adapterem Bluetooth albo bramką ESPHome (Bluetooth proxy), wersja samodzielna z Bluetooth w Raspberry Pi lub adapterem USB.
1. Zamknij aplikację BMS w telefonie: bateria przyjmuje jedno połączenie.
2. Baterie BMS → Dodaj baterię → Bluetooth. Rozpoznane baterie są na górze listy.
3. Wybierz baterię, porównaj odczyty, nadaj nazwę.

Gdy chcesz użyć aplikacji w telefonie: Szczegóły → **Zwolnij Bluetooth na 10 min**. Na stałe: Ustawienia baterii → „Zwalniaj Bluetooth między odczytami”.

Wersja samodzielna zainstalowana wcześniej potrzebuje raz: `sudo apt install bluez python3-bleak`, a potem ponowne uruchomienie.

| Rodzina | Marki i nazwy w Bluetooth |
|---|---|
| JK (Jikong) | sprzęt od wersji 6, także PB (Inverter BMS) |
| JBD / Jiabaida / Xiaoxiang | `JBD-…`, wiele baterii 12/24/48 V z tym BMS-em |
| Daly | `DL-…`, `JHB-…` |
| ANT | `ANT-BLE…`, także starsze |
| Seplos | V2 (`BP…`), V3 (`SP…B…`, `CSY…`) |
| Pace / PaceEX, Gobel Power | `PC-…`, `BMS-…` |
| Pylontech | seria RT (`RT12…`, `RT24…`, `RT48…`) |
| Daren (Docan) | `DWF…` |
| Felicity ESS, FLB | `F10…`, `F07…` |
| EG4 LL, TianPower, TDT, Topband (Ective, Startcraft), KS48x00 | `TP_…`, `$PFLAC…`, `NWJ20…`, `ZM20…`, `BL-…`, `KS-…` |
| Redodo / LiTime / Power Queen, Eco-Worthy, Renogy, Renogy Pro, Rolls, RoyPow, Vatrer, HumsiENK | |
| Pozostałe | ABC/SOK, ACES, AG, Allpowers, BraunPower, Buknuwo/Meyulmol, C4S, CBT Power/Creabest, D-powercore, Dometic, E&J, E&J Pro, Eleksol, Epoch Pro, Greenway, LiPower, Lithionics, myVolta, NEEY (balanser), Offgridtec, Pro BMS, PowerBoozt, PowerXtreme, Saftkiste, Saihang, Super-B, Wattstunde, 123SmartBMS |

## Sposób 2: kabel (12 protokołów)
USB-RS485, USB-UART 3,3 V albo konwerter RS485 → Wi-Fi/LAN w trybie przezroczystym (TCP Server, bez „Modbus TCP”).
Gdy nie znasz rodzaju, zostaw „Nie wiem, wykryj sam”.

| BMS | Gniazdo | Prędkość | Numer |
|---|---|---|---|
| JK PB / Inverter BMS | RS485-1 | 115200 | 1–15 z przełączników; 0 to „master”, po kablu nie odpowiada |
| JK BD/B | GPS (UART-TTL) albo przejściówka RS485 | 115200 | — |
| JBD | UART albo RS485 | 9600 | — |
| Daly (ramki A5) | UART/485 | 9600 | — |
| Daly nowsze (Modbus: K, M, S, ESS) | UART/485 | 9600 | — |
| Pylontech US2000/3000/5000, UP i zgodne | A/B-RS485 | 115200 lub 9600 | pierwszy moduł 2, następne 3, 4… |
| Seplos V2 (10E, Mason) | RS485 | 19200 lub 9600 | z przełączników, zwykle 0 |
| Seplos V3 | RS485 | 19200 | od 0 |
| Pace (protokół 25) | RS232 (RJ11) | 9600 | 1 |
| Pace Modbus | RS485 | 9600 | 1–15 |
| Renogy Smart Lithium | RS485 | 9600 | 48 albo 247 |
| ANT starsze | UART | 19200 | — |

Przewody: A do A, B do B. Gdy cisza, zamień A z B. Przy kilku bateriach na jednym kablu każda musi mieć inny numer.

## Sposób 3: encje z Home Assistanta
Każda bateria, która jest już w Home Assistancie (ESPHome, BMS_BLE, inne integracje) i ma napięcie, prąd lub moc, SOC oraz ogniwa albo pojemność.
Tędy podłączysz też BMS-y, których nie ma wyżej. Gdy ładowanie widać jako rozładowanie, zaznacz „Odwróć znak prądu”.

## Sposób 4: Gateway i Remote (bateria daleko)
1. Przy baterii stoi EMS (np. Raspberry Pi) i czyta ją przez Bluetooth lub kabel. Włącz tam **Gateway**. Pracuje w tle i sam się łączy po przerwie.
2. Oba EMS podłącz do tego samego brokera MQTT.
3. W drugim EMS: Dodaj baterię → **Drugi EMS (Remote)**.

Wersja samodzielna wysyła też baterie do Home Assistanta przez MQTT: każda jest tam osobnym urządzeniem.

## Encje
Każda bateria to osobne urządzenie „BMS nazwa”: SOC, napięcie, prąd, moc, różnica ogniw, najniższe i najwyższe ogniwo, temperatury, kondycja, cykle, kWh dziś / miesiąc / łącznie, połączenie i alarm.
Napięcia pojedynczych ogniw są domyślnie wyłączone (włączysz je w urządzeniu). Suma to urządzenie „BMS razem”.
Encje odświeżają się co 3 s przy istotnej zmianie i co minutę przy drobnej, żeby nie zapychać bazy. Zmienisz to na dole zakładki.
Liczniki „łącznie” nadają się do panelu Energia.

## Czego brakuje i dlaczego
Kabel: EG4 LL, EG4/LifePower, Daren, KS48100, Felicity, Heltec, ECS, MNB, SinoWealth, Revov. Jest dla nich tylko jedno źródło opisu albo źródła podają różne wartości, więc odczyt mógłby być błędny. Większość z nich działa przez Bluetooth albo encje Home Assistanta.
Battery-Box BYD, Huawei LUNA, Tesla Powerwall i podobne nie udostępniają ogniw na zwykłym kablu. Ich dane widać w falowniku.

## Co jest sprawdzone
Protokoły sprawdzono na ramkach zapisanych z prawdziwych urządzeń (JK PB, JK UART, JBD, Daly, Seplos V2 i V3, Renogy, ANT) i na przykładach z oficjalnych dokumentów (Pylontech). Daly UART, Pace i rejestry JK PB odtworzono z dokumentacji.
Nie sprawdzono ich na żywej baterii. Przy dodawaniu porównaj odczyty z ekranem baterii lub aplikacją BMS.
