# Falowniki w EMS komp-dec: jak dodać każdy z nich

Ten dokument powstaje z tych samych plików, z których korzysta formularz w programie.

## Wspólne kroki

**Home Assistant:** Ustawienia → Urządzenia i usługi → Dodaj integrację → EMS komp-dec → „Falownik przez Wi-Fi: wybierz markę”. Przy pierwszej instalacji: „Kreator”.

**Wersja bez Home Assistanta (Raspberry, Proxmox):** Ustawienia → Falownik i serwer → „1. Falownik”.

1. Przygotuj falownik według opisu jego marki (niżej).
2. Podaj adres IP i użyj rozpoznawania po adresie (w Home Assistant pozycja „Rozpoznaj sam po adresie IP”) albo wybierz markę z listy. Port, rodzaj połączenia i numer urządzenia wpiszą się same.
3. Zapisz i porównaj odczyty z aplikacją producenta: bateria na minusie = ładowanie, sieć na minusie = oddawanie.
4. Włącz zapis do falownika, ale przełącznik „Falownik inny niż Deye: tryb próbny” zostaw włączony. Uruchom Diagnostyka → Zaawansowane → „Test sterowania falownikiem”. EMS przez kilka minut wydaje krótkie polecenia i sprawdza, co naprawdę robi bateria. Zrób to raz wieczorem i raz w słoneczny dzień, przy baterii naładowanej w 30–90%. Sofar i Azzurro nie mają jeszcze tego testu: porównaj wpisy w Dzienniku i sprawdź jedno polecenie ręcznie.
5. Gdy test pokaże ✅ przy każdym poleceniu, wyłącz tryb próbny. Przy ❌ zostaw go włączony: odczyty i wykresy działają bez zmian. Pierwszego dnia EMS może wstrzymać sprzedaż, bo nie zna jeszcze całego dnia.
6. Wyłącz inne programy, które sterują tym samym falownikiem. Dwa sterowniki naraz to pewny kłopot.

Nazwy w menu falownika mogą się różnić zależnie od wersji aplikacji i języka.

## Lista

| Falownik | Połączenie | Port | Numer |
|---|---|---|---|
| AlphaESS SMILE | Modbus TCP | 502 | 85 |
| Deye (hybrydowe) | logger Solarman | 8899 | 1 |
| FoxESS H1 / AC1 / AIO-H1 (jednofazowy) | Modbus TCP | 502 | 247 |
| FoxESS H3 (trójfazowy) | Modbus TCP | 502 | 247 |
| FoxESS H3 Pro / H3 Smart | Modbus TCP | 502 | 247 |
| Fronius Symo/Primo GEN24 Plus i Verto Plus | Modbus TCP | 502 | 1 |
| GoodWe ET / EH / BT / BH / ESA (Modbus TCP) | Modbus TCP | 502 | 247 |
| GoodWe ET / EH / BT / BH (starszy moduł Wi-Fi) | GoodWe Wi-Fi (UDP) | 8899 | 247 |
| Growatt MIN / MOD / MID TL-XH | Modbus TCP | 502 | 1 |
| Growatt SPH / SPA | Modbus TCP | 502 | 1 |
| Huawei SUN2000 z baterią LUNA2000 | Modbus TCP | 502 | 1 |
| Kostal Plenticore plus / G2 / G3 | Modbus TCP | 1502 | 71 |
| SAJ H2 / HS2 (także Ampere.StoragePro, EKD) | Modbus TCP | 502 | 1 |
| Sigenergy SigenStor | Modbus TCP | 502 | 247 |
| SMA Smart Energy (STP SE, SB SE) i Sunny Boy Storage | Modbus TCP | 502 | 3 |
| Sofar HYD 3–6K-ES i ME3000SP (starsze) | logger Solarman | 8899 | 1 |
| Sofar HYD 5–20KTL-3PH i HYD 3–6K-EP (G3) | logger Solarman | 8899 | 1 |
| SolarEdge Home Hub / StorEdge | Modbus TCP | 1502 | 1 |
| SolaX X1/X3 Hybrid G4 i nowsze (także Qcells Q.VOLT HYB-G3-3P) | Modbus TCP | 502 | 1 |
| Solinteg / M-TEC / Wattsonic / Sunways Gen2 | Modbus TCP | 502 | 247 |
| Solinteg / M-TEC / Wattsonic / Sunways Gen3 | Modbus TCP | 502 | 255 |
| Solis RHI / S5 / S6 hybrydowe (sterowanie baterią) | Modbus TCP | 502 | 1 |
| Solis hybrydowe przez logger Solarman (port 8899) | logger Solarman | 8899 | 1 |
| Solplanet (AISWEI) ASW hybrydowe z portem Modbus TCP | Modbus TCP | 502 | 1 |
| Sungrow SH (hybrydowe) | Modbus TCP | 502 | 1 |
| Sunsynk / Sol-Ark (to samo co Deye) | logger Solarman | 8899 | 1 |
| Victron z Cerbo GX / Venus OS (ESS) | Modbus TCP | 502 | 100 |
| ZCS Azzurro 3PH HYD i 1PH HYD-ZSS-HP (to samo co Sofar G3) | logger Solarman | 8899 | 1 |

## AlphaESS SMILE

Modele: SMILE5, SMILE-Hi, SMILE-G3, SMILE-T10, SMILE-B3, SMILE-M5; gniazdo LAN.

Połączenie: Modbus TCP, port 502, numer urządzenia 85.

1. Podłącz AlphaESS kablem LAN do routera (Modbus TCP nie działa przez Wi-Fi producenta w każdym modelu; w razie kłopotów użyj kabla albo mostka Wi-Fi–LAN).
2. W menu urządzenia albo u instalatora włącz Modbus TCP, port 502, numer urządzenia 85 (0x55).
3. W aplikacji AlphaESS nic nie trzeba zmieniać. Okna ładowania i rezerwa zostają, jak były.
4. W routerze zarezerwuj stały adres IP i wpisz go w EMS.

Warto wiedzieć:

- EMS ponawia polecenie co minutę. Gdy EMS zamilknie, AlphaESS sam wróci do pracy normalnej po 3 minutach.
- Sprzedaż z baterii zatrzymuje się najpóźniej przy 10% naładowania.

## Deye (hybrydowe)

Modele: SUN-3…50K-SG (1- i 3-fazowe, LV i HV) z loggerem Solarman LSW-3 / LSE-3.

Połączenie: logger Solarman, port 8899, numer urządzenia 1.

1. Połącz logger (moduł Wi-Fi lub LAN w falowniku) z domową siecią aplikacją Deye Cloud albo Solarman.
2. W routerze znajdź logger (nazwa zwykle zaczyna się od „LSW” lub „WIFI”), zarezerwuj stały adres IP i wpisz go w EMS.
3. Profil zostaw „Auto”: EMS sam rozpozna model.
4. Gdy Wi-Fi zawodzi, użyj kabla USB-RS485 (Połączenie: kabel).

Warto wiedzieć:

- Logger przyjmuje jedno połączenie naraz. Usuń albo wyłącz integrację ha-solarman dla tego falownika.

## FoxESS H1 / AC1 / AIO-H1 (jednofazowy)

Modele: H1-3.0-E … H1-6.0-E, AC1, AIO-H1; gniazdo LAN albo konwerter RS485 → Wi-Fi.

Połączenie: Modbus TCP, port 502, numer urządzenia 247.

1. Zaktualizuj falownik w aplikacji FoxCloud.
2. Podłącz gniazdo LAN falownika do routera. Moduł Wi-Fi FoxESS nie udostępnia Modbus.
3. Pełne sterowanie (także blokada ładowania) działa przez konwerter RS485 → Wi-Fi/LAN na zaciskach RS485, 9600 b/s, 8N1, tryb „Modbus TCP”, port 502. Przez samo gniazdo LAN część modeli pozwala tylko ładować i sprzedawać.
4. Numer urządzenia Modbus zostaw 247.

Warto wiedzieć:

- Gdy EMS zamilknie, falownik sam wróci do swojego trybu po 90 s.

## FoxESS H3 (trójfazowy)

Modele: H3-5.0-E … H3-12.0-E, AC3, AIO-H3; gniazdo LAN falownika albo konwerter RS485 → Wi-Fi.

Połączenie: Modbus TCP, port 502, numer urządzenia 247.

1. Zaktualizuj falownik (Master i Manager) w aplikacji FoxCloud. Sterowanie działa na oprogramowaniu Manager 1.20 lub nowszym.
2. Podłącz gniazdo LAN falownika do routera. Moduł Wi-Fi FoxESS nie udostępnia Modbus.
3. Gdy falownik nie ma gniazda LAN albo nie odpowiada: konwerter RS485 → Wi-Fi/LAN (np. Elfin EW11, Waveshare) na zaciski RS485 A/B falownika, 9600 b/s, 8N1, tryb „Modbus TCP”, port 502.
4. Numer urządzenia Modbus w falowniku zostaw 247.
5. W routerze zarezerwuj stały adres IP i wpisz go w EMS.

Warto wiedzieć:

- Podczas zdalnego ładowania i sprzedaży EMS ponawia polecenie co 30 s. Gdy EMS zamilknie, falownik sam wróci do swojego trybu po 90 s.

## FoxESS H3 Pro / H3 Smart

Modele: H3-Pro 15–30 kW, H3-5.0…15.0-Smart, P3, A-Tronix AX Plus; Wi-Fi/LAN falownika (Smart) albo konwerter RS485.

Połączenie: Modbus TCP, port 502, numer urządzenia 247.

1. Zaktualizuj falownik w aplikacji FoxCloud.
2. H3 Smart: połącz falownik z domową siecią (Wi-Fi lub LAN) i w aplikacji włącz Modbus TCP (Ustawienia → Komunikacja), port 502.
3. H3 Pro: konwerter RS485 → Wi-Fi/LAN (np. Elfin EW11, Waveshare) na zaciski RS485 falownika, 9600 b/s, 8N1, tryb „Modbus TCP”, port 502.
4. Numer urządzenia Modbus w falowniku zostaw 247.
5. W routerze zarezerwuj stały adres IP i wpisz go w EMS.

Warto wiedzieć:

- Podczas zdalnego ładowania i sprzedaży EMS ponawia polecenie co 30 s. Gdy EMS zamilknie, falownik sam wróci do swojego trybu po 90 s.

## Fronius Symo/Primo GEN24 Plus i Verto Plus

Modele: Symo GEN24 Plus, Primo GEN24 Plus, Verto Plus z baterią BYD/Fronius Reserva i licznikiem Fronius Smart Meter.

Połączenie: Modbus TCP, port 502, numer urządzenia 1.

1. Wejdź przeglądarką na adres falownika i zaloguj się jako technik (technician).
2. Komunikacja → Modbus: włącz „Slave as Modbus TCP”, port 502, „Sterowanie falownikiem przez Modbus” (Inverter control via Modbus) włączone.
3. Adres licznika (Meter address) zostaw 200, typ modelu SunSpec „int + SF” albo „float” (EMS rozpozna oba).
4. Zarządzanie energią: licznik w punkcie zasilania (feed-in point). Bateria: „Ładowanie z sieci publicznej” dozwolone.
5. W Solar.web wyłącz „Asystenta kosztów energii” (Energy Cost Assistant), bo sam zmienia pracę baterii.

Warto wiedzieć:

- Fronius ogranicza moc w procentach mocy baterii, więc ustawiona moc jest zaokrąglana.

## GoodWe ET / EH / BT / BH / ESA (Modbus TCP)

Modele: GW5K–30K-ET, EH, BT, BH, ESA; moduł WiFi/LAN Kit-20 albo gniazdo LAN.

Połączenie: Modbus TCP, port 502, numer urządzenia 247.

1. Połącz falownik z domową siecią aplikacją SolarGo albo SEMS.
2. Nowszy moduł (WiFi/LAN Kit-20 lub gniazdo LAN): w aplikacji SolarGo → Ustawienia → Komunikacja włącz Modbus TCP, port 502.
3. Starszy moduł Wi-Fi: wybierz w EMS „GoodWe … (starszy moduł Wi-Fi)”. Nic nie trzeba włączać, moduł odpowiada na porcie 8899 (UDP).
4. Tryb pracy falownika ustaw na „Ogólny” (General).
5. W routerze zarezerwuj stały adres IP i wpisz go w EMS.

Warto wiedzieć:

- „Blokada ładowania z PV” zatrzymuje baterię całkowicie: nie ładuje się i nie zasila domu, a nadwyżka PV idzie do sieci.
- Tryby EMS wymagają nowszego oprogramowania falownika (ARM). Gdy EMS zgłosi, że falownik odrzucił polecenie, poproś serwis GoodWe o aktualizację.
- Masz już w Home Assistant integrację GoodWe? Nie dodawaj falownika drugi raz, EMS umie sterować także przez nią.

## Growatt MIN / MOD / MID TL-XH

Modele: MIN 2500–6000TL-XH(2), MOD 3–15KTL3-XH, MID XH z baterią APX/ARK; moduł ShineWiLan-X2 albo konwerter RS485.

Połączenie: Modbus TCP, port 502, numer urządzenia 1.

1. Potrzebny jest moduł ShineWiLan-X2 (ma Modbus TCP na porcie 502). Zwykły ShineWiFi-X działa tylko z oprogramowaniem 3.1.1.1 lub nowszym (port 502 albo 1502).
2. Bez tego modułu: konwerter RS485 → Wi-Fi/LAN na złącze RS485 falownika, 9600 b/s, 8N1, tryb „Modbus TCP”, port 502.
3. Połącz moduł z domową siecią aplikacją ShinePhone, numer urządzenia zostaw 1.
4. Poproś instalatora o najnowsze oprogramowanie falownika: sterowanie wymaga protokołu VPP 2.0.

Warto wiedzieć:

- „Blokada ładowania z PV” zatrzymuje baterię całkowicie: nie ładuje się i nie zasila domu, a nadwyżka PV idzie do sieci.
- Gdy EMS zamilknie, falownik sam wróci do pracy normalnej po 5 minutach.

## Growatt SPH / SPA

Modele: SPH 3000–6000 (1-fazowe), SPH 4000–10000TL3 BH-UP, SPA; moduł ShineWiLan-X2 albo konwerter RS485.

Połączenie: Modbus TCP, port 502, numer urządzenia 1.

1. Potrzebny jest moduł ShineWiLan-X2 (Modbus TCP, port 502) albo konwerter RS485 → Wi-Fi/LAN na złącze RS485 falownika, 9600 b/s, 8N1, tryb „Modbus TCP”, port 502.
2. Połącz moduł z domową siecią aplikacją ShinePhone, numer urządzenia zostaw 1.
3. Poproś instalatora o najnowsze oprogramowanie falownika: sterowanie wymaga protokołu VPP 2.0.

Warto wiedzieć:

- „Blokada ładowania z PV” zatrzymuje baterię całkowicie: nie ładuje się i nie zasila domu, a nadwyżka PV idzie do sieci.
- Gdy EMS zamilknie, falownik sam wróci do pracy normalnej po 5 minutach.

## Huawei SUN2000 z baterią LUNA2000

Modele: SUN2000 KTL-L1 i M1/MAP0/MB0 (hybrydowe) z LUNA2000 i licznikiem DDSU666-H lub DTSU666-H, moduł SDongleA-05 (Wi-Fi/LAN).

Połączenie: Modbus TCP, port 502, numer urządzenia 1.

1. Potrzebny jest moduł SDongleA-05 (WLAN-FE) podłączony do domowej sieci oraz licznik Huawei (Smart Power Sensor). Bez licznika falownik nie poda mocy sieci.
2. Zaktualizuj falownik i SDongle do najnowszego oprogramowania (robi to instalator albo aplikacja FusionSolar).
3. Modbus TCP włącza konto instalatora: aplikacja FusionSolar → Ja → Uruchamianie urządzenia → połącz się z falownikiem → zaloguj jako installer → Ustawienia → Konfiguracja komunikacji → Dongle ustawienia parametrów → Modbus TCP → „Włącz (bez ograniczeń)”.
4. W tym samym menu sprawdź numer urządzenia Modbus falownika (zwykle 1).
5. W routerze zarezerwuj stały adres IP dla SDongle i wpisz go w EMS.

Warto wiedzieć:

- SDongle przyjmuje jedno połączenie naraz. Wyłącz inne programy, które czytają falownik (np. evcc, inna integracja).
- EMS włącza w falowniku „Ładowanie z sieci”, gdy pierwszy raz ładuje z sieci. Falownik może zacząć ładować dopiero po kilku–kilkunastu minutach.

## Kostal Plenticore plus / G2 / G3

Modele: PLENTICORE plus, G2, G3 i PLENTICORE BI z baterią i licznikiem Kostal Smart Energy Meter.

Połączenie: Modbus TCP, port 1502, numer urządzenia 71.

1. Podłącz falownik do domowej sieci (LAN, G3 także Wi-Fi).
2. Na stronie falownika: Ustawienia → Modbus / SunSpec (TCP) → włącz Modbus, port 1502, Unit-ID 71, kolejność bajtów „little-endian (CDAB)”.
3. Instalator (konto z kodem serwisowym): Menu serwisowe → Ustawienia baterii → Sterowanie baterią → „Zewnętrzne przez protokół (Modbus TCP)”. Bez tego odczyt działa, a sterowanie nie.
4. Falownik musi mieć licznik Kostal (KSEM) w punkcie przyłączenia, żeby podać moc sieci.

Warto wiedzieć:

- Falownik nie podaje EMS progu, przy którym przestaje rozładowywać baterię. Wpisz go sam w ustawieniach EMS: „Próg odcięcia baterii w falowniku”.
- EMS ponawia polecenie co 15 s. Gdy EMS zamilknie, falownik sam wróci do pracy normalnej po ok. 30 s.

## SAJ H2 / HS2 (także Ampere.StoragePro, EKD)

Modele: H2-3…10K, HS2, Ampere.StoragePro, EKD-Solar; moduł eSolar AIO3 (Wi-Fi).

Połączenie: Modbus TCP, port 502, numer urządzenia 1.

1. Połącz moduł eSolar AIO3 z domową siecią aplikacją Elekeeper (eSAJ Home). Modbus TCP na porcie 502 jest w nim od razu otwarty.
2. W routerze znajdź urządzenie AIO3, zarezerwuj stały adres IP i wpisz go w EMS.
3. Gdy moduł nie odpowiada: konwerter RS485 → Wi-Fi/LAN na złącze RS485 falownika, 115200 b/s, 8N1, tryb „Modbus TCP”, port 502.

Warto wiedzieć:

- Falownik nie podaje EMS progu, przy którym przestaje rozładowywać baterię. Wpisz go sam w ustawieniach EMS: „Próg odcięcia baterii w falowniku”.
- AIO3 przyjmuje niewiele połączeń naraz. Wyłącz inne programy, które czytają falownik.
- SAJ H1 ma inne rejestry sterowania, więc EMS go nie obsługuje.
- Falownik nie wraca sam do pracy normalnej, gdy EMS zamilknie w trakcie ładowania albo sprzedaży. Pilnuje tego EMS po ponownym starcie.

## Sigenergy SigenStor

Modele: SigenStor EC, Sigen Hybrid (1- i 3-fazowe), także z bramką Sigen Gateway.

Połączenie: Modbus TCP, port 502, numer urządzenia 247.

1. Podłącz SigenStor do domowej sieci (Wi-Fi albo kabel).
2. Modbus TCP włącza instalator w aplikacji mySigen na swoim koncie: instalacja → Ustawienia → Modbus TCP Server → włącz. Na koncie klienta tej opcji nie ma.
3. Poproś instalatora, żeby zostawił numer urządzenia instalacji 247 (domyślny).
4. W routerze zarezerwuj stały adres IP i wpisz go w EMS.

Warto wiedzieć:

- Podczas ładowania, sprzedaży i blokady EMS przejmuje sterowanie („Remote EMS”). W pracy normalnej oddaje je aplikacji Sigen.

## SMA Smart Energy (STP SE, SB SE) i Sunny Boy Storage

Modele: Sunny Tripower Smart Energy 5.0–10.0, Sunny Boy Smart Energy 3.6–6.0, Sunny Boy Storage 3.7/5.0/6.0.

Połączenie: Modbus TCP, port 502, numer urządzenia 3.

1. Połącz falownik z domową siecią (LAN albo Wi-Fi).
2. Na stronie falownika zaloguj się jako instalator: Parametry → Komunikacja zewnętrzna → Modbus → Serwer TCP → włączony, port 502, Unit-ID 3.
3. W Sunny Portal / ennexOS wyłącz „Ładowanie na podstawie prognozy”, bo sam zmienia pracę baterii.
4. Falownik musi mieć licznik (Sunny Home Manager 2.0 albo SMA Energy Meter), żeby podać moc sieci.

Warto wiedzieć:

- Falownik nie podaje EMS progu, przy którym przestaje rozładowywać baterię. Wpisz go sam w ustawieniach EMS: „Próg odcięcia baterii w falowniku”.
- EMS ponawia polecenie co 30 s. Gdy EMS zamilknie, falownik sam wróci do pracy normalnej po minucie.

## Sofar HYD 3–6K-ES i ME3000SP (starsze)

Modele: HYD 3000–6000-ES, ME3000SP z loggerem LSW-3.

Połączenie: logger Solarman, port 8899, numer urządzenia 1.

1. Połącz logger z domową siecią aplikacją SolarMAN.
2. W routerze zarezerwuj stały adres IP loggera i wpisz go w EMS.

Warto wiedzieć:

- Do ładowania i sprzedaży EMS używa trybu „Timed”, a potem przywraca „Auto”.

## Sofar HYD 5–20KTL-3PH i HYD 3–6K-EP (G3)

Modele: HYD 5…20KTL-3PH, HYD 3…6K-EP, PowerAll (ESI) z loggerem LSW-3 / LSE-3.

Połączenie: logger Solarman, port 8899, numer urządzenia 1.

1. Połącz logger z domową siecią aplikacją SolarMAN albo SOFAR Monitor.
2. Falownik musi mieć licznik albo przekładniki prądowe w punkcie przyłączenia.
3. W falowniku: Ustawienia zaawansowane → Protokół „RS485” z numerem 1.
4. W routerze zarezerwuj stały adres IP loggera i wpisz go w EMS.

Warto wiedzieć:

- Do ładowania i sprzedaży EMS używa trybu pasywnego (Passive), a potem przywraca „Self Use”.

## SolarEdge Home Hub / StorEdge

Modele: SE…H i SE…K-RWS z baterią SolarEdge Home Battery / LG RESU i licznikiem SolarEdge.

Połączenie: Modbus TCP, port 1502, numer urządzenia 1.

1. Połącz falownik z domową siecią (LAN albo Wi-Fi).
2. W aplikacji SetApp (konto instalatora) albo na stronie falownika: Site Communication → Modbus TCP → włącz, port 1502 (starsze: 502).
3. Po włączeniu połącz EMS w ciągu 2 minut. Później port otwiera się tylko dla aktywnego połączenia, więc w razie kłopotów wyłącz i włącz Modbus TCP jeszcze raz.
4. Falownik musi mieć licznik energii SolarEdge, inaczej nie poda mocy sieci.

Warto wiedzieć:

- Falownik przyjmuje tylko jedno połączenie Modbus TCP. Wyłącz inne programy, które go czytają.
- Przy pierwszym poleceniu EMS przełącza sterowanie baterią na „Remote Control”. W pracy normalnej ustawia tam maksymalną autokonsumpcję.
- Gdy EMS zamilknie, falownik sam wróci do autokonsumpcji po 3 minutach.

## SolaX X1/X3 Hybrid G4 i nowsze (także Qcells Q.VOLT HYB-G3-3P)

Modele: X1-Hybrid G4, X3-Hybrid G4, X3-IES, X3-Ultra, X1-VAST, Qcells Q.VOLT HYB-G3-3P; moduł Pocket WiFi 3.0 / WiFi+LAN.

Połączenie: Modbus TCP, port 502, numer urządzenia 1.

1. Potrzebny jest moduł Pocket WiFi 3.0 (3.0-P) albo Pocket WiFi+LAN. Starszy Pocket LAN nie udostępnia Modbus.
2. Połącz moduł z domową siecią aplikacją SolaX Cloud i zaktualizuj moduł oraz falownik (robi to serwis SolaX na prośbę).
3. Modbus TCP (port 502) działa po aktualizacji sam, nie trzeba go włączać.
4. Gdy moduł nie odpowiada: konwerter RS485 → Wi-Fi/LAN na złącze COM/RS485 falownika, 19200 b/s, 8N1, tryb „Modbus TCP”, port 502.
5. W routerze zarezerwuj stały adres IP i wpisz go w EMS.

Warto wiedzieć:

- Podczas ładowania i sprzedaży EMS używa zdalnego sterowania (VPP) i ponawia je co 30 s. Gdy EMS zamilknie, falownik sam wróci do swojego trybu po minucie.
- Starsze G2/G3 z wbudowanym LAN podają odczyty, ale nie mają zdalnego sterowania mocą, więc EMS nimi nie posteruje.

## Solinteg / M-TEC / Wattsonic / Sunways Gen2

Modele: Solinteg MHT/MHS, M-TEC Energy Butler Gen2, Wattsonic Gen2, Sunways STH-KTL.

Połączenie: Modbus TCP, port 502, numer urządzenia 247.

1. Połącz falownik z domową siecią (moduł Wi-Fi/LAN producenta).
2. Modbus TCP: port 502, numer urządzenia 247. W części M-TEC Energy Butler jest to port 5743 i numer 252.
3. Gdy moduł nie odpowiada: konwerter RS485 → Wi-Fi/LAN na złącze RS485 falownika, 9600 b/s, 8N1, tryb „Modbus TCP”, port 502, numer 247.
4. Nie wiesz, czy masz Gen2 czy Gen3? Wybierz Gen3. Gdy EMS napisze, że to nie ten falownik, wybierz Gen2.

Warto wiedzieć:

- Starsze Sunways STT/STH używają innych kodów sterowania. EMS je tylko odczytuje i powie o tym przy pierwszym poleceniu.
- Podczas ładowania i sprzedaży EMS przełącza falownik na tryb „EMS BattCtrl”, a potem przywraca poprzedni.

## Solinteg / M-TEC / Wattsonic / Sunways Gen3

Modele: Solinteg Integ ONE Gen3, M-TEC Energy Butler Gen3, Wattsonic Gen3, Sunways STH Gen3.

Połączenie: Modbus TCP, port 502, numer urządzenia 255.

1. Połącz falownik z domową siecią (moduł Wi-Fi/LAN producenta).
2. Modbus TCP: port 502, numer urządzenia 255. W części M-TEC Energy Butler jest to port 5743 i numer 252.
3. Gdy moduł nie odpowiada: konwerter RS485 → Wi-Fi/LAN na złącze RS485 falownika, 9600 b/s, 8N1, tryb „Modbus TCP”, port 502, numer 247.
4. Nie wiesz, czy masz Gen2 czy Gen3? Wybierz Gen3. Gdy EMS napisze, że to nie ten falownik, wybierz Gen2.

Warto wiedzieć:

- Starsze Sunways STT/STH używają innych kodów sterowania. EMS je tylko odczytuje i powie o tym przy pierwszym poleceniu.
- Podczas ładowania i sprzedaży EMS przełącza falownik na tryb „EMS BattCtrl”, a potem przywraca poprzedni.

## Solis RHI / S5 / S6 hybrydowe (sterowanie baterią)

Modele: RHI-1P/3P, S5-EH1P, S5-EH3P, S6-EH1P, S6-EH3P, S6-EO1P, Axitec AXIhycon; moduł S2-WL-ST albo S3-WIFI-ST.

Połączenie: Modbus TCP, port 502, numer urządzenia 1.

1. Moduł S2-WL-ST: połącz go z domową siecią i zaktualizuj w SolisCloud. Na stronie modułu (adres modułu, konto admin) włącz tryb Modbus TCP, port 502.
2. Starszy moduł Wi-Fi (LSW/DLS, port 8899): wybierz w EMS „Solis hybrydowe przez logger Solarman”.
3. Inny moduł: konwerter RS485 → Wi-Fi/LAN na złącze COM falownika, 9600 b/s, 8N1, tryb „Modbus TCP”, port 502.
4. W falowniku: Tryb pracy „Self-Use”, „Allow Grid Charging” (ładowanie z sieci) włączone.
5. W SolisCloud wyłącz całkowicie „Solis AI” i „Smart Strategy”, bo same zmieniają ustawienia baterii.

Warto wiedzieć:

- Na starszym oprogramowaniu modułu S2-WL-ST włączenie Modbus TCP odłącza go od SolisCloud.

## Solplanet (AISWEI) ASW hybrydowe z portem Modbus TCP

Modele: ASW05–12kH-T1/T2/T3, ASW-TH z własnym gniazdem Modbus TCP (złącze eth 5&6).

Połączenie: Modbus TCP, port 502, numer urządzenia 1.

1. Sprawdź, czy falownik ma własne gniazdo Modbus TCP (złącze „eth 5&6”) i oprogramowanie od kwietnia 2025. Starsze modele tego nie mają i EMS ich nie obsłuży.
2. Połącz to gniazdo kablem z routerem (Wi-Fi modułu Solplanet nie udostępnia Modbus).
3. W routerze zarezerwuj stały adres IP i wpisz go w EMS.

Warto wiedzieć:

- Falownik nie podaje EMS progu, przy którym przestaje rozładowywać baterię. Wpisz go sam w ustawieniach EMS: „Próg odcięcia baterii w falowniku”.
- „Blokada ładowania z PV” zatrzymuje baterię całkowicie: nie ładuje się i nie zasila domu, a nadwyżka PV idzie do sieci.
- Falownik nie wraca sam do pracy normalnej, gdy EMS zamilknie w trakcie ładowania albo sprzedaży. Pilnuje tego EMS po ponownym starcie.

## Sungrow SH (hybrydowe)

Modele: SH5.0–10RT, SH3.0–6.0RS, SH5–25T z baterią SBR/SBH; port LAN falownika albo moduł WiNet-S/S2 (Wi-Fi).

Połączenie: Modbus TCP, port 502, numer urządzenia 1.

1. Najpewniejsze jest gniazdo LAN w samym falowniku (pod pokrywą, seria RT/RS): kabel do routera, Modbus działa od razu.
2. Przez Wi-Fi: moduł WiNet-S lub WiNet-S2 podłączony do domowej sieci, z najnowszym oprogramowaniem (starsze nie podaje mocy i naładowania baterii).
3. W WiNet-S włącz port 502: wejdź przeglądarką na adres modułu (konto admin) → System → Port Parameter → Modbus → włącz „Modbus TCP 502 port”, szyfrowanie SSL wyłączone. W iSolarCloud ta sama opcja jest w ustawieniach komunikacji.
4. W routerze zarezerwuj stały adres IP i wpisz go w EMS.

Warto wiedzieć:

- Gdy sterowanie przez WiNet-S nie działa, a odczyt tak, użyj gniazda LAN falownika: część wersji modułu nie przekazuje zapisów.
- EMS nie może działać równocześnie z VPP ani z „External EMS” w iSolarCloud.

## Sunsynk / Sol-Ark (to samo co Deye)

Modele: Sunsynk 3.6–16K, Sol-Ark 5–15K z loggerem Solarman (numer seryjny 17…, 21…, 23…, 27…).

Połączenie: logger Solarman, port 8899, numer urządzenia 1.

1. Połącz logger z domową siecią aplikacją Sunsynk Connect albo Solarman.
2. W routerze zarezerwuj stały adres IP loggera i wpisz go w EMS. Profil zostaw „Auto”.
3. Moduł, który nie odpowiada na porcie 8899 (np. serii E47), nie ma połączenia lokalnego: użyj kabla USB-RS485.

Warto wiedzieć:

- Logger przyjmuje jedno połączenie naraz.

## Victron z Cerbo GX / Venus OS (ESS)

Modele: MultiPlus(-II), Quattro, EasySolar-II GX z Cerbo GX, Ekrano GX lub Raspberry z Venus OS i licznikiem sieci.

Połączenie: Modbus TCP, port 502, numer urządzenia 100.

1. Połącz urządzenie GX z domową siecią (Wi-Fi albo LAN).
2. Na ekranie GX lub w Remote Console: Ustawienia → Usługi → Modbus TCP → włącz (port 502). W nowym interfejsie: Ustawienia → Integracje → Modbus TCP Server.
3. Ustawienia → ESS: tryb „Zoptymalizowany” (bez Keep batteries charged), licznik sieci podłączony.
4. Ustawienia → DVCC: włącz DVCC (potrzebne do blokady ładowania).
5. Żeby sprzedawać z baterii i oddawać nadwyżkę PV: ESS → Grid feed-in włączone (AC i DC).

Warto wiedzieć:

- Victron steruje mocą na przyłączu: przy ładowaniu EMS dolicza dom i odejmuje PV (poprawia to co 2 minuty), a przy sprzedaży ustawia moc oddawaną do sieci.
- Falownik nie wraca sam do pracy normalnej, gdy EMS zamilknie w trakcie ładowania albo sprzedaży. Pilnuje tego EMS po ponownym starcie.

## ZCS Azzurro 3PH HYD i 1PH HYD-ZSS-HP (to samo co Sofar G3)

Modele: 3PH HYD5000…20000-ZSS, 1PH HYD3000…6000-ZSS-HP z loggerem ZSM-WIFI (Solarman).

Połączenie: logger Solarman, port 8899, numer urządzenia 1.

1. Połącz logger z domową siecią aplikacją Azzurro.
2. W routerze zarezerwuj stały adres IP loggera i wpisz go w EMS.

Warto wiedzieć:

- Do ładowania i sprzedaży EMS używa trybu pasywnego (Passive), a potem przywraca „Self Use”.

## Tylko odczyt

Te profile czytają falownik przez logger Solarman, ale EMS nie steruje przez nie baterią: Afore, Anenji, Astro-Energy, CHINT, Hinen, INVT, Kstar, Maxge, Megarevo, Pylontech, Renon, SRNE, Swatten, TSUN, Solis stringowe i Sofar stringowe. Znajdziesz je w ustawieniach ręcznych, w polu „Profil”.

## Nie dodane

- **SAJ H1, SolaX G2/G3 (z wbudowanym LAN), KACO NH3:** inne albo tylko częściowe sterowanie przez Modbus.
- **Afore, CHINT ECH, IBC HomeOne:** znane rejestry odczytu, brak potwierdzonych rejestrów sterowania.
- **RCT Power, E3/DC, SENEC, sonnen, LG ESS, Varta, Tesla, Enphase:** własne protokoły albo brak lokalnego sterowania mocą.
- **Hypontech, Hoymiles hybrydowe, Dyness, Kehua:** nie znalazłem dwóch niezależnych opisów rejestrów.
- Falowniki bez baterii: EMS nie ma czym sterować.
