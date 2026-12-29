# DecSpec EMS 0.9.6.21

## Poprawki
- **Panel przez chmurę na nowym Home Assistant:** wykresy, konto PGE, licznik operatora i zapis ustawień panelu znowu działają. Wcześniej kończyły się komunikatem „TypeError”. W domu, bezpośrednio w Home Assistant, działały cały czas.
- **Pogoda w panelu przez chmurę** pojawia się także wtedy, gdy Home Assistant wczyta ją później niż EMS.
- **Wykres mocy, baterii i cen:** gdy historia się nie wczyta, panel mówi dlaczego i sam próbuje ponownie. Wcześniej zostawało puste miejsce.
- **Wykres „1D”** pokazuje ostatnią dobę na całej szerokości. Linia planu z poprzednich dni ściskała go do prawego brzegu.

# DecSpec EMS 0.9.6.20

## Nowe
- **Falowniki off-grid przez Wi-Fi:** Axpert / MPP Solar / Voltronic, Anenji / EASUN / PowMr SMG-II, SRNE, MUST, LuxPower SNA / EG4, Growatt SPF, Deye OG i Victron bez ESS (tylko odczyt). Każdy ma na liście marek własną instrukcję krok po kroku. Moduł SmartESS łączy się z EMS prosto w domowej sieci, bez chmury producenta.
- **Falownik, który nie oddaje prądu do sieci:** EMS sam wyłącza przy nim sprzedaż i blokadę ładowania z PV, a w planie nie liczy zysku z nadwyżki. Ładowanie w tanich godzinach i trzymanie baterii na drogie działa. Nowe marki startują w trybie próbnym i nie były jeszcze sprawdzone na prawdziwym falowniku.
- **Aplikacja DecSpec na Androida i iPhone’a**, instalowana prosto z decspec.eu, bez sklepu: ikona, pełny ekran i powiadomienia z EMS na telefon, także bez aplikacji Home Assistant. Rodzaje wybierasz w: Konto → Aplikacja i powiadomienia.

## Poprawki
- **„Serwis i diagnostyka”** (oraz Ochrona, Kopia i Chmura) nie znika już z Ustawień po otwarciu Serwisu i powrocie do panelu.
- **Alarm „Licznik się nie zgadza”** nie włącza się już fałszywie zaraz po starcie ładowania: EMS wie, że licznik falownika pokazuje pełne kWh i nadąża z opóźnieniem.
- **„Doładuj z sieci”** pokazuje, o której bateria dojdzie do wybranego poziomu, a nie limit czasu. Po osiągnięciu celu akcja sama znika.
- **Powiadomienie „Ktoś zmienił ustawienia falownika”** nie przychodzi już przez współczynnik mocy sieci (Grid Power Factor). To pomiar, który zmienia się sam.

# DecSpec EMS 0.9.6.19

## Nowe
- **Klawiatura nie znika podczas pisania.** Nowe odczyty czekają, aż wyjdziesz z pola, więc panel nie miga i nie kasuje wpisywanych danych.
- **Kolorystyka „AMOLED”:** całkiem czarne tło, które na ekranie OLED nie świeci. Ustawienia → Wygląd panelu.
- **Prognoza produkcji PV uczy się na nowo:** EMS codziennie sprawdza wstecz kilka sposobów korekty osobno dla każdego dnia do przodu i bierze ten, który mylił się najmniej. Błąd liczy się od całej produkcji, więc pochmurny dzień z 1 kWh nie waży tyle co słoneczny.
- **Prognoza PV zawsze na 7 dni.** Gdy Twoje źródło podaje tylko dziś i jutro (np. darmowy Forecast.Solar), dni 3–7 liczy EMS: prognoza słońca z Open-Meteo razy to, ile ostatnio dawały Twoje panele. Te dni mają znak „~” i nie wpływają na plan.
- **Ekran główny:** z karty stanu zostały tylko plakietki, czerwone (blokady) i zielone (włączone funkcje). Bez nich karta znika. Zniknęło zdanie o tym, co robi EMS, i czas pracy baterii.
- **Wykres mocy, SOC i cen:** przedziały 7, 30 i 90 dni działają. 30 i 90 dni pokazują energię na dobę.
- **Energia:** dzisiejsze dane są od pierwszych minut doby, samowystarczalność liczy się z poboru z sieci (jak w Home Assistancie), a zamiast emoji są nowe ikony.
- **Słońce i chmury oraz prognoza i wykonanie:** nowe, czytelne wykresy z wyborem dnia i przedziału.
- **Konto PGE i licznik operatora** są razem w jednej zakładce.
- **Instalator w chmurze** widzi przepływ energii instalacji na żywo.
- **Zegar w nagłówku nie przesuwa już panelu.** Przy niektórych sekundach data łamała się na dwie linie i cała strona skakała.
- **Chmura:** domyślny serwer to decspec.eu. Instalator, któremu klient da dostęp „podgląd i sterowanie”, steruje falownikiem zdalnie.

## Bezpieczeństwo
- **Chmura:** limitu prób hasła nie da się już ominąć wysyłaniem wielu żądań naraz ani zmianą adresu IPv6. „Nie pamiętam hasła” nie zdradza, czy konto istnieje. Obca instalacja nie zepsuje listy instalacji ani numerów wydań. Wylogowanie i odebranie dostępu zamyka otwarty podgląd w ciągu 20 sekund.
- **Chmura:** instalator nie widzi konta klienta u sprzedawcy prądu i operatora (kwoty, faktury, numer licznika).
- **Zdalne polecenia:** obcego urządzenia z Home Assistanta (np. bramy) nie da się dopisać do EMS przez chmurę, także ukrytego w kopii ustawień albo zapisanego innymi literami.
- **Wersja bez Home Assistanta:** pobranie kopii z hasłami i wgranie programu lub kopii wymaga hasła. Pierwsze hasło ustawisz tylko pod domowym adresem. Strona nie uruchomi obcego skryptu.
- **Panel:** jednostki i opisy z obcych encji są pokazywane zawsze jako zwykły tekst.

# DecSpec EMS 0.9.6.18

## Nowe
- **Nowa nazwa: DecSpec EMS** (wcześniej EMS komp-dec) i nowe logo. Encje, karty i ustawienia mają te same identyfikatory, więc historia i automatyzacje działają dalej.
- **Baterie BMS** (domyślnie ukryte; włączasz przełącznikiem w Ustawieniach): nowa zakładka z napięciem każdego ogniwa, różnicą ogniw, temperaturami, cyklami i alarmami prosto z baterii. Kilka baterii różnych marek naraz, stan łączny i osobny. **Tylko odczyt.** 56 rodzajów przez Bluetooth, 12 przez kabel USB lub konwerter RS485, a także baterie, które masz już w Home Assistancie. Instrukcja: docs/BATERIE-BMS.md.
- **Baterie BMS: Gateway i Remote.** EMS stojący przy baterii czyta ją w tle i przekazuje do drugiego EMS przez MQTT. Po zerwaniu połączenia łączy się sam.
- **Baterie BMS w Home Assistancie:** osobne urządzenie i encje dla każdej baterii, odświeżane co 3 s, z licznikami do panelu Energia. W Wykresach: stan, moc, różnica ogniw, temperatura oraz energia dzień po dniu i miesiącami.
- **Powiadomienia z BMS:** alarm baterii, gorąca lub zimna bateria, duża różnica ogniw, brak połączenia. Progi zmienisz w konfiguratorze.
- **Trzy nowe kolorystyki:** „Bursztyn i żar”, „Fiolet i róż” oraz „Limonka i turkus”. Wybierasz je w Ustawienia → Wygląd panelu. Działają z każdym stylem, w jasnym i ciemnym motywie, a wybór zapisuje się na Twoim koncie.
- **Menu na dole ekranu** na telefonie i tablecie: animowany pasek z zakładkami, który przy przewijaniu w dół zmniejsza się do ikon. Na komputerze menu zostaje z boku. Miejsce wybierasz w Ustawienia → Wygląd panelu: automatycznie, na dole, z boku albo na górze. Wybór zapisuje się na Twoim koncie i zastępuje dawny przełącznik „Pasek zakładek na górze”.
- **Nowy ekran główny na telefonie:** schemat przepływu energii mieści się na pierwszym ekranie i ma większe napisy, „co robi EMS”, czas baterii i włączone funkcje są w jednej karcie, a poziom baterii i dzisiejsze saldo nie powtarzają się. Zamiast tabeli kwot, która się nie mieściła, jest przełącznik: dziś, wczoraj, tydzień, miesiąc, poprzedni miesiąc, rok. Na komputerze układ jest taki jak dotąd.
- **Ustawienia → Falowniki** zamiast „Floty”. Kolejny falownik dodajesz w 4 krokach: EMS szuka go w sieci, pokazuje odczyty do sprawdzenia, pyta o baterię i nazwę. Czujników nie trzeba wybierać. Działa w Home Assistant, w wersji bez HA i przez chmurę. Dotychczasowe ustawienia floty przechodzą same.
- **Przepływ energii dla 2–10 falowników:** wspólny schemat z sumami, każdy falownik osobno. Falowniki na jednej baterii są pokazane jako zestaw. Wspólny licznik jest liczony raz, a zużycie domu wychodzi z bilansu.
- **Wykresy → Porównanie falowników:** produkcja z 7 i 30 dni, słabszy zaznaczony.
- Dodatkowe falowniki są tylko do odczytu. EMS steruje jednym falownikiem, tak jak dotąd.
- **Sterowanie kilkoma falownikami w trybie testów** (Ustawienia → Falowniki): EMS dzieli sprzedaż i ładowanie między zestawy i pokazuje w panelu oraz dzienniku, co zleciłby każdemu falownikowi. **Nic z tego nie jest wysyłane.** Pilnuje limitów przyłącza, nigdy nie łączy ładowania z sieci ze sprzedażą i zatrzymuje wszystkie zestawy, gdy któryś falownik nie odpowiada.
- **17 nowych marek falowników przez Wi-Fi/LAN (21 profili)** z odczytem i sterowaniem baterią: Huawei, Sungrow, Sigenergy, FoxESS (H1, H3, H3 Pro/Smart), SolaX, GoodWe (także stary moduł Wi-Fi), Growatt (TL-XH, SPH), SolarEdge, Fronius, Kostal, SMA, Solis, Solinteg/M-TEC/Wattsonic/Sunways, SAJ H2, AlphaESS, Solplanet i Victron. EMS steruje nimi pięcioma poleceniami: praca normalna, wstrzymanie baterii, ładowanie z sieci, sprzedaż, blokada ładowania z PV.
- **Dodawanie falownika po marce:** wybierasz markę z listy albo podajesz sam adres IP, a EMS rozpoznaje falownik. Port, numer i profil wpisują się same, obok jest instrukcja krok po kroku. Wszystkie instrukcje: docs/FALOWNIKI.md.
- **Test sterowania falownikiem innej marki** (Diagnostyka → Zaawansowane): EMS po kolei sprzedaje, wstrzymuje, blokuje i ładuje z małą mocą, patrzy na moc baterii i pokazuje wynik krok po kroku. Na końcu wraca do pracy normalnej.
- **Wstrzymanie baterii, przygotowanie do wyłączenia prądu, limit poboru z sieci i moc ładowania z sieci** działają też na nowych markach. Próg odcięcia baterii EMS czyta z falownika, jeśli marka go podaje.
- Sterowanie nowymi markami startuje w trybie próbnym (polecenia tylko w dzienniku), a zapis do falownika jest wyłączony, dopóki sam go nie włączysz.
- **Falownik Deye przez kabel USB-RS485** zamiast Wi-Fi: dodawanie falownika, kreator i „Konfiguruj” przy falowniku. EMS sam wykrywa prędkość i numer Modbus. Zmiana Wi-Fi → kabel zostawia te same encje i ich historię. Obsługuje wszystkie profile Deye z integracji. Po wyjęciu i włożeniu kabla łączy się sam.
- **Przyciski w powiadomieniach** (aplikacja Home Assistant): zatwierdzenie planu, przygotowanie baterii przed wyłączeniem prądu, zmiana ostrożności PV i przywrócenie ustawień falownika. Działają tylko dla administratora, raz i przez 20 godzin.
- **Kopia systemu** (Ustawienia → Kopia systemu): jeden plik pobierany w przeglądarce, z wyborem zawartości. Przywracanie pokazuje najpierw, co się zmieni. Hasła są osobną częścią, domyślnie odznaczoną.
- **Strażnik falownika:** wiadomość, gdy ktoś zmieni ustawienia falownika poza EMS albo gdy falownik dostanie nowe oprogramowanie, z pytaniem o przywrócenie. Zabezpieczeń sieci i napięć baterii EMS nie przywraca.
- **Czarna skrzynka:** odczyty z 15 minut przed awarią i 2 minut po niej, do pobrania dla serwisu.
- **Wykresy → Słońce i chmury:** radar chmur na 2 godziny (domyślnie wyłączony) i mapa cieni, która uczy się z produkcji. Oba tylko do podglądu, dopóki nie włączysz „Uwzględniaj w planie”.
- **Rekordy i serie** w zakładce Zysk.
- **Chmura EMS** (Ustawienia → Chmura): połączenie z własnym serwerem dla wielu instalacji. Ten sam panel w internecie po zalogowaniu mailem, historia na serwerze i nowe wersje z przyciskiem „Zainstaluj”. Domyślnie wyłączone. Plan i sterowanie zostają w domu, a przerwa w działaniu chmury niczego nie zatrzymuje. W Home Assistant chmura widzi tylko EMS, falownik i urządzenia wskazane w EMS.
- **Wersja bez Home Assistanta i chmura:** ustawienia z górnego paska są teraz w menu z boku: Ustawienia → Falownik i serwer. Wyszukiwarka ustawień też je znajduje.
- Chmura dostaje opis instalacji dla serwisu (moc paneli, bateria, model falownika, okolica zaokrąglona do około 5 km), żeby wykrywać awarie i robić raporty.
- Ceny dystrybucji na 2027: Energa G12 i G12w, E.ON (Stoen) G11, G12 i G12w, Tauron G13.

## Poprawki
- Prognoza PV na dziś w schemacie przepływu jest ta sama co w pogodzie i planie dnia (wcześniej były dwie różne liczby).
- Style inne niż klasyczny: napisy w schemacie przepływu nie nachodzą na siebie i nie są ucięte.
- Informacja, że bateria jest na progu odcięcia, pokazuje się także zaraz po otwarciu panelu.
- Gdy sterowanemu falownikowi brakuje encji, EMS nie weźmie zastępczej z dodatkowego falownika.
- Dwa falowniki z pustym numerem seryjnym nie łączą się już w Home Assistant w jedno urządzenie.
- **GoodWe, także przez integrację Home Assistanta:** blokada ładowania z PV mogła zmusić baterię do oddawania energii do sieci. Moc w tym trybie jest teraz zerowa.
- **Zmienione ustawienia nie giną po zaniku prądu:** trafiają na dysk po 10 sekundach, a nie dopiero po 15 minutach.
- **Zmiany zrobione tuż przed zapisaniem ustawień EMS nie giną:** wszystko, co czekało na zapis, trafia na dysk, zanim EMS uruchomi się ponownie.
- Zakończenie ładowania albo sprzedaży na nowych markach działa także wtedy, gdy włączony jest tryb próbny.
- **„Błąd konfiguracji” zamiast panelu:** zdarzało się przy szybkim wczytaniu strony z pamięci przeglądarki. Karta czeka teraz na start strony Home Assistanta.
- **Falownik bez połączenia:** po zmianie jego ustawień łączy się od razu, a nie dopiero przy następnej próbie Home Assistanta. Komunikat błędu pokazuje prawdziwą przyczynę.
- Rozciągnięty wykres po przeniesieniu kafelka na inną zakładkę.
- Menu z boku i pasek edycji nie wchodzą na górny pasek Home Assistanta (komputer i telefon).
- Przepływ energii na telefonie: opis sieci z prognozą mieści się w dwóch wierszach.
- Przecinki zamiast kropek na wykresach i w tabelach cen; oś wykresu zużycia bez powtórzonych liczb.
- Czytelniejsze komunikaty u góry panelu w jasnym motywie; w stylu M3 podpisy pod paskiem baterii nie nachodzą na siebie.

Sprawdzone testami, na testowym Home Assistant 2026.2 i w wersji bez HA na symulatorze falownika (także po symulowanym kablu). Nowe marki falowników sprawdzone tylko na symulatorach: każda przeszła cały scenariusz pracy EMS (tests/system), a rejestry porównano w co najmniej dwóch źródłach. Nie sprawdzone: prawdziwy falownik, prawdziwy kabel, przyciski na prawdziwym telefonie i dane satelitarne radaru na żywo.

# EMS komp-dec 0.9.6.17

## Nowe
- **Menu z boku:** zwinięte do ikon, rozwija się po najechaniu (mysz i klawiatura) albo przyciskiem ☰ (dotyk); podświetlenie przesuwa się na wybraną zakładkę, kafelki wjeżdżają po zmianie zakładki. Przełącznik „Pasek zakładek na górze” nadal działa.
- **Nowa zakładka „Wykresy”** — wszystkie wykresy w jednym miejscu, w trzech widokach:
  - **Energia** — układ jak panel Energia w Home Assistant (dystrybucja, źródła z kosztami, produkcja słoneczna z prognozą, zużycie, przepływ w okresie, urządzenia, gaz i woda, wskaźniki) z takim samym wyborem okresu (dziś, wczoraj, tydzień, miesiąc, kwartał, rok, ostatnie 7/30 dni i 12 miesięcy, własny zakres, porównanie) oraz bilans w złotówkach i okresy rozliczeniowe;
  - **Przebiegi i ceny** — moc, bateria i ceny, plan 24 h, ceny sprzedaży dziś i jutro;
  - **Prognozy** — zużycie domu (wczoraj, dziś, 7 dni), profile godzinowe, porównanie modeli, prognoza i wykonanie z 30 dni.
- **Wykres po najechaniu na przepływ energii** pokazuje tylko bieżący dzień (od 00:00).
- **Ciemny wygląd domyślny** w kolorach granatowych.
- Nowa usługa `energy_dash_get` (złotówki i prognoza PV dla wybranych dni).

## Zmiany
- Usunięte powtórki: stary wykres produkcji PV, osobne wykresy 7 dni prognozy zużycia i 7 dni baterii, słupki w Zysku, w raporcie miesięcznym, w Rachunku i w Analizach (zamiast nich przyciski prowadzące do „Wykresów”).
- Zakładka Plan zawiera plan i sterowanie, bez wykresów.
- **Telefon:** pogoda z prognozą produkcji mieści 5 dni równo na szerokość ekranu (pozostałe po przesunięciu palcem), ceny kupna i sprzedaży stoją obok siebie.
- Przecinek zamiast kropki w kWh pod pogodą i w cenie w opisie działania.

## Poprawki
- **Liczniki „dziś” tuż po północy:** skok licznika falownika zaraz po północy nie dolicza już wczorajszej wartości.

Sprawdzone testami w przeglądarce, na testowym Home Assistant 2026.2 z przykładową historią i w wersji bez HA na symulatorze falownika. Nie sprawdzone na prawdziwym falowniku.

# EMS komp-dec 0.9.6.16

## Poprawki
- **„Kończ ładowanie z sieci po celu”** brało cel ostatniego okna z planu zamiast trwającego (noc kończyła się na celu południa, np. 38%). Cele są teraz pamiętane na każdą godzinę; gdy plan nie zna celu okna, ładowanie trwa do STOP.
- **Bez prognozy zużycia** (mniej niż 5 dni historii) plan ładuje z sieci do ustawionego celu, zamiast zakładać stałe 0,5 kW, i nie proponuje sprzedaży z baterii. Ręcznie ustawione godziny sprzedaży działają jak dotąd.
- **Liczniki „dziś”, gdy falownik zeruje je dopiero po północy** (np. zły zegar w falowniku): wczorajszy stan nie jest już doliczany, a w dzienniku jest podpowiedź o godzinie.

## Nowe
- **„Dlaczego nie naładowało”** (`gcreport.py`): po każdym oknie ładowania z sieci przyczyna w dzienniku, na karcie „Dlaczego?” i w alarmie „poniżej celu”.
- **Ceny 2027** gotowych taryf przełączają się same od 1.01; przypomnienie o nowych opłatach stałych w Rachunku. Bez zmian (brak sprawdzonych stawek): Energa G12/G12w/G12r, statyczne E.ON/Stoen, Tauron G13.
- **Planowane wyłączenia prądu** (domyślnie wyłączone): operator i adres z lokalizacji Home Assistant, pytanie przed ładowaniem do 100%.
- **Fazy:** osobny alarm zaniku L2/L3 i przeciążonej fazy (domyślnie włączone, 5,5 kW przez 3 min).
- **Strażnik pompy ciepła** (domyślnie włączony): pracująca grzałka i doba z nietypowo dużym zużyciem (HeishaMon).
- **Pilnowanie liczników falownika:** alarm, gdy licznik stoi lub odbiega od mocy (tylko ostrzega).
- **Dziennik zaników prądu** do reklamacji (`outage_log_get`).
- **Karta na tablet** „Centrum Energii — tablet na ścianę” (`bms-tablet-card`).
- **Dzień wstecz:** Plan → „Pokaż wykresy”, godziny ładowania / sprzedaży / poboru i komendy EMS (do 62 dni).
- **Telefon do powiadomień z listy**, **pytania głosowe Assist** (tylko odpowiedzi), **licznik gwarancji baterii**, **wyuczona moc ładowania** w planie.
- **Miesięczne dane** z PGE, licznika operatora i Pstryka oraz stare faktury PGE; powiadomienie o nowej fakturze.
- **Flota falowników** w osobnej zakładce: błędy, historia alarmów, porównanie produkcji, wyszukiwanie urządzeń.
- **Prostsze zakładki** Zysk, Plan i Rachunek.

Sprawdzone na testowym Home Assistant 2026.12.3 bez prawdziwego falownika. Strony operatorów, HeishaMon i konta PGE / operatorów nie były sprawdzone na prawdziwych danych.

# EMS komp-dec 0.9.6.15

- **Prostsza zakładka Zysk:** dzisiejszy bilans z wykresem 14 dni, jedna kwota oszczędności z 30 dni, „Co EMS zrobił dziś” i dwa odnośniki. Funkcje automatyczne, rezerwa SOC i porady są w Ustawienia → EMS; cel, prognoza rachunku, raport miesięczny i godziny wg PGE w Ustawienia → Rachunek za prąd; oszczędności, trafność prognoz, symulacja, zanik sieci, rozbudowa, zdrowie baterii i dziennik w nowej pozycji Ustawienia → Analizy i narzędzia. Z panelu usunięte: mapa cieplna i kalendarz cen, tabela arbitrażu, oś decyzji planu, zużycie baterii w zł, warianty „sama bateria” i „zasługa EMS”, drugi wykres dzienny i „co EMS zrobił za Ciebie”; „rok do roku” pojawia się dopiero przy danych sprzed roku.
- **Konto PGE (nieoficjalne API aplikacji mobilnej):** logowanie w Ustawieniach, faktury, kwota i termin płatności, bank energii. Nie sprawdzone na prawdziwym koncie.
- **Licznik operatora (Tauron, Enea) i Pstryk:** godzinowy pobór i oddanie obok pomiaru EMS; zużycie i koszty Pstryka z encji zainstalowanej integracji. Sprawdzone tylko na symulowanych odpowiedziach.
- **Rachunek:** porównanie z fakturą PGE (okres i kWh z faktury wobec liczników EMS).
- **Reguły tygodniowe i strategie:** ładowanie / bez sprzedaży / bez ładowania w wybrane dni i godziny; trzy strategie w profilach pracy.
- **Mini karta „Kiedy włączyć?”** (`bms-when-card`): podpowiedź ręcznego włączenia zmywarki, pralki i suszarki z powodem.
- **Próg napięcia stringu PV** dobierany z typu falownika (HV 3F 950 V, LV 3F 750 V).
- **Domownik bez praw administratora tylko ogląda:** zmiany liczb, przełączników, godzin, przycisków i rejestrów falownika są odrzucane; nie widzi też danych z kont PGE i operatora. Automatyzacje działają bez zmian.
- **STOP sprzedaży i ładowania** jest ponawiany, aż falownik potwierdzi.
- **Odporność:** uszkodzony zapis w `.storage` nie wyłącza funkcji; złe wartości w usługach są odrzucane lub zastępowane domyślnymi; Chart.js tylko z kopii dostarczonej z integracją.

# EMS komp-dec 0.9.6.14

- **Liczniki „dziś” nie zerują się po zerwaniu połączenia:** nowy moduł `daycounters.py` pilnuje sześciu dziennych liczników (PV, zużycie, sieć import/eksport, bateria ładowanie/rozładowanie). Gdy odczyt z falownika spadnie w ciągu doby o więcej niż 0,3 kWh, EMS dolicza wartość sprzed spadku i „dziś” rośnie dalej (też w sensorach `bms_energy_*_today`, panelu i statystykach). Chwilowy błąd (odczyt wraca w 10 minut) jest cofany, zerowanie falownika po północy nie jest uznawane za reset, a korekta przeżywa restart HA. Każda korekta trafia do dziennika decyzji. Test `test_daycounters.py` (16 sprawdzeń, mutacja).
- **Moce nie spadają do 0 W przy utracie źródła:** niedostępna encja mocy (PV, sieć, dom, bateria) dawała dotąd 0 W, co zaniżało sumy, całki i statystyki. Teraz EMS trzyma ostatnią dobrą wartość do 2 minut, po dłuższej przerwie sensor pokazuje „unknown”, a logika wewnętrzna dostaje jak dotąd 0. Każda przerwa w źródłach (moce, SOC, sześć liczników) trafia do dziennika decyzji: „Przerwa w danych z falownika — Moc PV: źródło było niedostępne 3 min 20 s (14:05–14:08)”. Moduł `sourcewatch.py`, test `test_sourcewatch.py` (16 sprawdzeń, mutacja).
- **Ranking taryf na Twoim poborze:** w Zysk i log tabela kosztu rzeczywistego poboru z sieci (ostatnie 30 dób, godzina po godzinie) we wszystkich 27 gotowych taryfach: strefowe z oknami i zasadami weekendów z presetu, dynamiczne jako `a × RCE + b` z godziny. Bez opłat stałych i bez zmiany zachowania EMS (zapisane w uwadze pod tabelą); taryfy dynamiczne pomijane, gdy RCE w danych jest stałe lub brakuje godzin z ceną. Nowa funkcja `analysis.tariff_rank`, pole `rank` w odpowiedzi `analysis_get`.
- **Kalkulator oszczędności i porównania bardziej realne:** domyślne ceny orientacyjne G11 0,65 → 1,10 zł i strefowa 0,80/0,50 → 1,25/0,61 zł (brutto, 2026); po wybraniu gotowej taryfy porównania i „Zwykły dom” używają jej cen zamiast orientacyjnych lub wyliczonych z danych. Symulacja roczna liczy oszczędność z PV z wagą miesięcy pokrytych danymi (grudzień ≈ 2 % rocznej produkcji PV, czerwiec ≈ 14 %), a nie liniowo ×365/dni; zużycie, bateria i EMS zostają liniowe. Zwrot z inwestycji liczy się od tej samej wartości.
- **Deye HV (SG01HP3): liczniki energii nie są już 10× za niskie:** falowniki HV typu 0x0006 („HV 3-Phase Hybrid Inverter”, potwierdzone na SG01HP3 15K: liczniki „dziś” zgadzają się z aplikacją Deye po skali 1) oraz 20–50 kW (0x0008/0x0601) oddają liczniki energii w pełnych kWh, a autodetekcja czytała je ze skalą 0,1 (wariant 1). Efekt: „dziś” PV, zużycie, pobór, oddanie, ładowanie i rozładowanie były 10× za małe, a moce poprawne. Teraz te typy dostają wariant 2 (skala 1) automatycznie; test `test_direct_autodetect.py` (36 sprawdzeń). Licznik ma rozdzielczość 1 kWh.
- Testy: `test_tariff_rank.py` (17 sprawdzeń, oracle godzina po godzinie, mutacja), `test_features.py` (sezonowość PV, ceny z presetu), UI `plain_house_ui_test.js` (tabela rankingu na 320 i 390 px).
- **Falowniki HV: koniec fałszywego „Alarm falownika”:** binarne `battery_1_alarm` i `battery_1_fault` są na Deye HV włączone także przy zdrowym systemie (to flagi statusu BMS), więc przy baterii ≥ 100 V nie są już alarmem w banerze, Diagnostyce ani powiadomieniach. Prawdziwy błąd HV nadal zgłasza kod Fxx. Na falownikach niskonapięciowych bez zmian.

# EMS komp-dec 0.9.6.13

- **Zysk wg PGE (net-billing, bilans godzinowy):** nowe sensory „EMS Zysk wg PGE (dziś)” (zł) i „EMS Wysłano netto wg PGE (dziś)” (kWh). Na każdej pełnej godzinie EMS liczy przyrost liczników skumulowanych (domyślnie `sensor.zamel_mew_01_electricity_meter_total_forward_active_energy` i `..._reverse_active_energy`, albo znalezione po końcówce nazwy), netto = max(0, oddanie − pobór), wartość = netto × cena sprzedaży zapamiętana W TEJ godzinie. Godzina 23–24 należy do swojej doby. Migawka liczników, ceny i godziny są zapisywane trwale; godziny pominięte (restart, przerwa) uzupełnia rejestrator HA. Atrybuty: `brutto_zl`, `brutto_kwh`, `godziny` (godzina, pobór, oddanie, netto, cena, wartość), `luki`. Bilans EMS (brutto) zostaje bez zmian. W Zysk i log kafelki „Zysk wg PGE” i „Wysłano netto” z brutto drobnym drukiem oraz rozwijana tabela godzin.
- **Korekta prognozy PV mniej zaniża:** dolny sufit korekty podniesiony z ×0,12 do ×0,4 (po serii pochmurnych dni potrafiła obciąć prognozę do 0,1 kWh). Prognoza na dziś w kafelku pogody to teraz wyprodukowane do tej pory + reszta dnia po korekcie, czyli ta sama liczba co „dotąd / na cały dzień” na schemacie przepływu, więc nie może być niższa niż już wyprodukowano.
- **Czyszczenie dziennika decyzji:** w Zysk i log pod dziennikiem przyciski „Usuń ostrzeżenia i błędy” i „Wyczyść cały dziennik” (usługa `log_clear`, administrator). Stare błędy dało się wcześniej tylko przeczekać.
- **Kody błędów falowników wysokonapięciowych:** przy baterii ≥ 100 V (np. Deye HP3) kody F42, F46 i F56 są opisywane wg tabeli HV (F46 = zbyt niskie napięcie AC, F56 = zbyt niskie napięcie baterii 1), a nie jako „błąd baterii zapasowej” z serii niskonapięciowych. Dotyczy powiadomień i zakładki Alarmy.
- **Taryfa zakupu do wyboru:** w ustawieniach lista gotowych taryf PGE, Tauron, Enea, Energa i E.ON/Stoen (G11, G12, G12w) oraz Tauron G13, Energa G12r i PGE G12n (PGE G12 przełącza okna sezonowo: latem tania jest strefa 15–17) z cenami końcowymi brutto za 1 kWh (energia + dystrybucja + opłaty + VAT, bez opłat stałych; orientacyjne, cenniki 2026). Wybór ustawia okna szczytu, zasady weekendów/świąt i ceny; przełącznik „Ceny taryfy brutto (z VAT)” pokazuje ceny netto po wyłączeniu. „Własna” = jak dotąd (okna z ustawień, ceny z encji zakupu). Są też taryfy dynamiczne (Tauron, PGE, Enea, Energa, Pstryk w sieci każdego z pięciu operatorów): EMS sam pobiera ceny RCE z PSE i liczy cenę końcową (RCE + marża + akcyza + VAT + dystrybucja) oraz podstawia sprzedaż po RCE, więc nie trzeba ustawiać żadnych encji z cenami (to szacunek: RDN/TGE i RCE nie są identyczne).
- **Ceny z encji jako alternatywa:** przy gotowej taryfie nowe pole „Skąd ceny gotowej taryfy”: z gotowej taryfy i PSE (domyślnie) albo z Twoich encji. Wybór „z encji” zostawia Twoje encje cen zakupu i sprzedaży, a z gotowej taryfy bierze tylko godziny stref (dynamiczna czyta wtedy godzinowe ceny z encji zakupu).
- **Taryfy sezonowe** (PGE G12, Tauron G13) przełączają godziny z porą roku bez restartu (wcześniej okna liczyły się raz przy starcie).
- **Wysokie napięcie stringu PV:** na falowniku wysokonapięciowym (HV) domyślny próg to 950 V zamiast 480 V, więc 484 V nie wywołuje już fałszywego ostrzeżenia (próg nadal można zmienić w powiadomieniach).
- **Taryfa „g12”:** słowo `g12` w oknach szczytu jest teraz rozpoznawane (6–13 i 15–22) jako zwykła G12: weekendy i święta NIE są tańsze. `g12w` ma weekendy i święta całe tanie.
- **Zakładka Ustawienia / „Serwis i diagnostyka”** nie znika, gdy pojedyncza aktualizacja Home Assistant przyjdzie bez informacji o użytkowniku: pamiętana jest ostatnia znana rola, a widoczność jest odświeżana przy każdym wejściu w zakładkę.
- **Znaczniki ładowania przy pełnej baterii:** przy SOC ≥ 99% „Ładowanie (1/2)” i „Ładowanie z sieci” są przerywane i opisane „bateria pełna” (ładowanie dozwolone, ale nic się nie ładuje), zamiast wyglądać jak trwające ładowanie.

# EMS komp-dec 0.9.6.12

- **Plan dnia zamrożony** (przełącznik `day_lock`, domyślnie włączony): okna ładowania z sieci i sprzedaży z baterii zmieniają się tylko o 23:00, gdy stosowany jest plan na następny dzień. W ciągu dnia automat niczego nie przestawia; propozycja z 16:00 czeka na 23:00. Jedyny wyjątek w ciągu dnia: jedna poprawka całego planu o 8:00 (świeże ceny i prognoza PV z rana). Gdy o 23:00 lub 8:00 system jest zajęty (trwa ładowanie lub sprzedaż), ponawia próbę do 23:55. Wyłączenie przełącznika przywraca poprawki na żywo. Zabezpieczenia (awaryjny STOP, straż poranna) działają jak dotąd.
- **Uczenie się na błędach:** po każdej dobie (o 23:00) margines zużycia w planie rośnie o 0,03, gdy wieczorem (od 16:00) bateria była na progu rezerwy i dom pobierał z sieci co najmniej 20 minut, a maleje o 0,02 po dwóch dobach z rzędu, gdy o 23:00 bateria miała ≥ 60%. Zakres 1,00–1,20. Zmiany widać w dzienniku.

- **Nowa zakładka Ustawienia → Monitor sieci i PV:** w jednym miejscu napięcie sieci, monitor PV (stringi PV1 i PV2, tabela dni z oceną) oraz napięcia i temperatury (sieć, bateria, stringi, falownik). Karty nie są już w „Zysk i log”.
- **Plan a obecne ustawienia falownika:** pod wykresem planu koszt najbliższych godzin przy programach Time of Use, które falownik ma wpisane teraz (ładowanie do SOC programu, rozładowanie do progu, bez sprzedaży z baterii), obok kosztu planu EMS. Pokazuje oszczędność w zł albo informację, że obecne ustawienia wychodzą taniej. Bez programów lub przy wyłączonym Time of Use widać powód zamiast liczby.
- **Ostrożność zużycia z cen:** nowy przełącznik `load_price_caution` (domyślnie wyłączony). Docelowy kwantyl prognozy zużycia liczy się z cen: q = Cu / (Cu + Co), gdzie Cu to koszt zaniżenia zużycia (zakup w szczycie zamiast taniej nocy, ze stratami), a Co to koszt zawyżenia (straty cyklu, zużycie baterii). Mnożnik = 1 + z(q) × σ / prognoza z przedziału prognozy, najwyżej ×1,25; reszta dzisiejszej doby dostaje połowę mnożnika. Przy płaskich cenach mnożnik wynosi 1. Podgląd (kwantyl, mnożnik, dodatkowe kWh) jest pod wykresem także przy wyłączonym przełączniku.
- **Monitor napięcia sieci:** średnia 10-minutowa z trzech faz, dobowe maksimum i minuty ≥ 250 V oraz ≥ 253 V (30 dób). Ostrzeżenie raz na dobę, gdy średnia dochodzi do progu (domyślnie 250 V, do ustawienia). Tabela w Ustawienia → Monitor sieci i PV.
- **Monitor PV:** karta „Monitor PV” w Ustawienia → Monitor sieci i PV. Pokazuje energię i szczyt mocy każdego stringa (PV1 i PV2 z napięcia i prądu) oraz szczyt mocy dnia i rekord z zapisanych dni. Tabela ostatnich dób: prognoza, wykonanie, stosunek, szczyt, podział PV1/PV2 i ocena (zgodnie z prognozą, nieco poniżej, wyraźnie poniżej, możliwy śnieg przy mrozie, prawie brak produkcji, ograniczana przez pełną baterię albo limit eksportu). Trzy ostrzeżenia: **string nie produkuje** (`pv_string`: drugi string pracuje powyżej 800 W, a ten daje poniżej 60 W przez 30 minut; tylko dla stringa, który w ostatnich 30 dobach dawał co najmniej 300 W, więc instalacja z jednym stringiem nie dostaje alarmów; raz na dobę, na telefon), **PV nie produkuje mimo słońca** (`pv_dead`: prognoza na tę godzinę co najmniej 1 kW, a moc poniżej 8% prognozy przez 40 minut przy baterii poniżej 95%, bo przy pełnej baterii falownik sam ogranicza PV; raz na dobę, na telefon) oraz **PV poniżej prognozy 3 doby z rzędu** (`pv_under`: poniżej 60% prognozy przy prognozie co najmniej 2,5 kWh; najwyżej raz w tygodniu, do skrzynki).
- **Napięcia i temperatury:** karta w Ustawienia → Monitor sieci i PV. Dla każdej fazy sieci, baterii, stringów PV oraz temperatur baterii i falownika (radiator, DC, AC… wykrywane automatycznie po encjach falownika) widać: wartość teraz, dziś (min–maks.), 7 dni (min–maks.) i rekord z zapisanych dni (45 dób). Dwa nowe ostrzeżenia, do skrzynki, raz na dobę: **wysoka temperatura falownika** (`inverter_temp_high`, próg domyślnie 75 °C) i **wysokie napięcie stringu PV** (`pv_voltage_high`, próg domyślnie 480 V; zimą napięcie paneli rośnie, więc ustaw próg poniżej limitu swojego falownika).

- **Naprawa wyładowania wpisu:** przy przeładowaniu/wyłączeniu integracji HA zgłaszał „TypeError: a coroutine was expected, got <Task>” (callback `restore_on_start` zwracał gotowy Task). Teraz bateria jest puszczana poprawnie także przy wyładowaniu.
- **Mniej powiadomień (nowe ustawienia domyślne):** na telefon tylko to, co wymaga reakcji (14 rodzajów: alarmy, niski SOC, zanik sieci, brak danych, plan dojdzie do progu itd. + podsumowanie dnia); informacje o cenach, prognozach i urządzeniach trafiają do skrzynki (dzwonek); wyłączone domyślnie: wysoka/ujemna cena RCE jutro, auto-stosowanie, profil z kalendarza, straż poranka, podsumowanie tygodnia i miesiąca. Dotyczy rodzajów, których jeszcze nie ruszałeś — zapisane ustawienia zostają.
- **Tabela „Sprzedaż i zakup energii”:** nowa kolumna „Wczoraj” (sprzedałem, kupiłem, saldo, bez PV i baterii, oszczędzam).
- **Taryfa dynamiczna — cała reszta dnia:** najtańszy blok ładowania z sieci jest szukany od następnej godziny, także w dzień (godziny, w których PV i tak nie naładuje baterii mocniej niż połowa mocy ładowania).
- **Plan pod wykresem:** szacunek kosztu planu w zł i oszczędności względem „bez planu”; dwa scenariusze PV (słabe ×0,6 / dobre ×1,2) z ostrzeżeniem, gdy przy słabym PV bateria dojdzie do progu falownika; powód, dla którego bateria nie jest wstrzymywana; ostrzeżenie, gdy cena zakupu z encji różni się o > 0,15 zł od tabeli cen planu.
- **Własne ceny z PSE:** osobne b dla dób wolnych (sobota, niedziela, święta) i roboczych, nachylenie liczone w obrębie godziny i rodzaju doby; prawdziwe ceny zakupu zapamiętywane na stałe (35 dób), więc dopasowanie ma dane także gdy źródłem ceny jest sam feed.
- **Prognoza PV:** korekta „na żywo” bierze pod uwagę cały dzień (gdy zgadza się z ostatnimi godzinami — mocniejsza i wolniej wygasa); współczynnik zależny od poziomu prognozy (dni słabe osobno od mocnych, tylko gdy to poprawia błąd); korekta na śnieg na panelach (mróz dwie doby + wczoraj PV ≤ 35% prognozy → rano do −35%).

# EMS komp-dec 0.9.6.11

- **Taryfa dynamiczna — tania noc po krótkim szczycie od 00:00:** gdy jutro zaczyna się szczytem 0–1 (np. 00:00 po 1,57 zł), a tania noc jest dopiero po nim, okno nocne wychodziło puste i plan ładował w najdroższych godzinach wieczoru (17–23). Teraz tania noc to przerwa po tym szczycie.
- **Raport diagnostyczny:** sekcja „Wstrzymanie baterii” z powodem braku wstrzymania.
- **Autotest:** godzinowa prognoza PV porównywana z surową sumą dzienną (koniec fałszywego ostrzeżenia).
- **Autostosowanie szybsze:** plan na żywo stabilny ≥ 10 min (było 30), odstęp między zmianami 30 min (było 60).

# EMS komp-dec 0.9.6.10

- **Karta:** przełącznik „Wstrzymanie baterii” w Ustawienia → Tryby. Wcześniej nie miał żadnego wejścia w karcie, a od 0.9.6.9 jest domyślnie wyłączony, więc nie dało się go włączyć. Włącz go, żeby plan trzymał baterię w tanich godzinach (np. weekend) do drogiego szczytu.

# EMS komp-dec 0.9.6.9

## Prognozy i wstrzymanie baterii (dopisane przed wydaniem)
- **Wstrzymanie na weekend / święta:** horyzont planu wstrzymania 72 h (wcześniej do końca jutra, więc szczyt w poniedziałek był niewidoczny i ceny wyglądały na stałe), a wybór godzin sprawdza też serie godzin, nie tylko pojedyncze. Przy 48 h tanich cen i słabym PV bateria stoi do szczytu zamiast cyklu rozładuj–doładuj.
- **Przedział ufności prognozy zużycia** z rzeczywistych błędów prognozy (85. percentyl z 30 dni, od 8 dób); wcześniej z rozrzutu samego zużycia.
- **Zespół prognoz PV** (przełącznik „Zespół prognoz PV”, domyślnie wyłączony): średnia ważona Solcast / Forecast.Solar / Open-Meteo; wagi ~ 1/błąd z ostatnich 14 dni (min. 4 doby na źródło). EMS zapisuje teraz prognozy PV per źródło.
- **Model „Uczący się”** jest gotowy od 14 dni (było 21); poniżej 21 dni regularyzacja jest mocniejsza (płynny start).
- **Karta oceny prognoz** (zużycie wydane/retro, kształt godzinowy, PV, SOC) i ostrzeżenie, gdy cena zakupu z encji rozjeżdża się z modelem taryfy.

## Rachunek za prąd — nowa zakładka (Ustawienia → Rachunek za prąd)
Odpowiednik modułu ha-energy-bill, wbudowany w EMS (dane z godzinowych koszyków EMS: pobór, oddanie, ceny zakupu i RCE).
- Prognoza rachunku (zakres 10–90% z 200 symulacji, typowa godzina z ostatnich 14 dni robocze/wolne) i „do zapłaty dotychczas”, rozbicie: energia, dystrybucja, opłaty stałe, pokrycie z depozytu.
- Przedziały taryfy (strefy): nazwa, energia, dystrybucja, miesiące, dni (wszystkie / robocze / wolne), godziny; węższy przedział wygrywa; ostrzeżenie o lukach.
- Net-billing (depozyt wg RCE godzinowego/miesięcznego, współczynnik, wygasanie po N miesiącach ze zwrotem %), net-metering (magazyn kWh 0,8/0,7) lub sam pobór; bilansowanie godzinowe.
- Okres: dzień startu, długość w miesiącach, początek taryfy, odczyty licznika przesuwające granicę okresu; historia okresów; statystyka sprzedaży na RCE (średnia cena vs rynek, zysk z doboru godzin).
- Wszystko konfigurowalne w zakładce (tylko administrator). Zakładkę można ukryć przełącznikiem „Zakładka Rachunek” (Ustawienia → Tryby).
- Import historii z rejestratora HA: wskaż encje liczników (suma kWh) i kliknij „Importuj dni” — dopisuje godziny sprzed EMS (cena sprzedaży dla nich: stała, szacunkowa; godziny EMS nie są nadpisywane).
- Drugi licznik (np. operatora w HA): porównanie poboru/oddania w okresie z pomiarem EMS.
- Czujniki: prognoza, dotychczas, poprzedni okres, depozyt/magazyn, przedział taryfy teraz, cena zakupu teraz, średnia cena sprzedaży; usługi `energybill_get/set/reading/backfill`.
- Prognoza uczy się z ostatnich 14 dób (osobnej integracji z prognozą PV nie ma).

## Wstrzymanie baterii przez programy Time of Use (zamiast zerowania prądu rozładowania)
Zerowanie „Battery Max Discharging Current” zastąpiła jedyna metoda: programy Time of Use. EMS podnosi „SOC” aktywnego programu (i programów startujących w trakcie wstrzymania) do bieżącego SOC baterii — falownik nie ma czego rozładować, a dom jedzie z sieci. Godzin, trybu ładowania i mocy programów nie zmienia.
- Oryginalne SOC programów są zapisywane na dysk PRZED pierwszą zmianą; przywracane tylko wtedy, gdy w falowniku nadal stoi wartość wpisana przez EMS (ręczna zmiana wygrywa).
- Planer dalej widzi oryginalne progi, więc plan nie „skacze” w trakcie wstrzymania.
- Przywrócenie przy: zaniku sieci / braku odczytu napięcia, wyłączeniu przełącznika, wyłączeniu Time of Use (np. okno ładowania z sieci), programie z włączonym ładowaniem, końcu godzin wstrzymania, starym planie, SOC przy progu, restarcie, limicie 14 h.
- Tryb nie startuje bez kompletu 6 programów (czas, SOC, ładowanie) w falowniku. Po 60 s EMS weryfikuje, czy bateria stoi; jeśli dalej oddaje energię — przywraca programy i blokuje tryb na 7 dni.
- Przełącznik „Wstrzymanie baterii” domyślnie WYŁĄCZONY — włącz po sprawdzeniu na swoim falowniku.

## Mądrzejszy model zużycia „Uczący się”
- **Zachmurzenie:** z prognozy pogody (`cloud_coverage`) EMS zapisuje zachmurzenie dnia, a model używa go jako dodatkowej cechy, gdy ma co najmniej 14 dni z danymi (bez nich model liczy jak dotąd).
- **Świeższe dni ważniejsze:** waga dnia uczącego maleje o połowę co 60 dni, więc model szybciej łapie zmianę nawyków.
- **Kształt godzinowy:** do regresji doszły ciepło (CDD) i zależność „dzień wolny × zimno”; potrzeba min. 7 profili.
- **Ta sama doba tygodnia:** model widzi, ile dom zużył tydzień temu o tej samej dobie i średnio w 4 ostatnich takich dobach.
- **Model odniesienia „tydzień temu”** w tabeli porównania i w kafelkach: widać, czy modele w ogóle biją prostą zgadywankę.
- **Przedział niepewności:** pod kartami „Jutro: 10,8 kWh — zwykle 9,8–11,8” (80% ostatnich dni mieściło się w tym zakresie).
- **Nowy tryb „Mieszany”:** ważona średnia klasycznego i uczącego się; udział każdego zależy od jego średniego błędu z 14 dni (20–80%). Wybierasz go ręcznie, tak jak pozostałe.
- **Dni urlopu i anomalie:** EMS zapisuje doby w trybie urlopowym i nie uczy na nich modelu; doby odstające o ponad 40% są pomijane przy uczeniu, a w tabeli oznaczone (🏖 urlop, ⚠ anomalia).
- **Zapis wiatru i wilgotności** z prognozy pogody na zapas (cecha w kolejnej wersji, gdy zbierze się historia).
- Prognozowana temperatura na kolejne dni była już używana (zapisuje ją prognoza pogody).
- Klasyczny model bez zmian.

# EMS komp-dec 0.9.6.8

## Wstrzymanie baterii, gdy szkoda ją zużywać
Do tej pory falownik rozładowywał baterię także w taniej strefie (np. noc po 0,68 zł/kWh), a po godzinie dochodził szczyt po 1,29 zł/kWh przy prawie pustej baterii. Teraz plan symuluje koszt całego horyzontu (ceny godzinowe, PV, zużycie, okna ładowania z sieci, sprawność i koszt zużycia baterii) i wybiera godziny, w których bateria ma stać, a dom jedzie z sieci. Działa przy każdej taryfie: stałej, strefowej i dynamicznej.

- EMS wpisuje do falownika „Battery Max Discharging Current” = 0 A na czas wstrzymania i przywraca poprzednią wartość po nim.
- **Zanik sieci:** tryb sprawdza napięcie sieci co 5 s; poniżej progu (albo bez odczytu napięcia) prąd rozładowania wraca od razu, a bez odczytu napięcia sieci tryb się w ogóle nie włącza. Poprzednia wartość jest zapamiętana także na wypadek restartu HA; przy restarcie i wyłączeniu integracji jest przywracana.
- Wstrzymanie wyłącza się też, gdy: plan jest starszy niż 3 h, SOC jest przy progu falownika, minęła ostatnia godzina wstrzymania albo trwa ponad 14 godzin.
- Nowy przełącznik „Wstrzymanie baterii” (domyślnie WYŁĄCZONY: włącz dopiero po sprawdzeniu na swoim falowniku, że bateria faktycznie przestaje oddawać energię); bez encji maks. prądu rozładowania w falowniku tryb nie działa. Tabela planu pokazuje „Bateria wstrzymana”.

## Czysta prognoza
Nowy przełącznik „Czysta prognoza” (domyślnie wyłączony) wyłącza wszystkie korekty prognoz naraz: korektę PV z historii wraz z ostrożnością, korektę planu o bieżące zużycie domu oraz samokorektę prognozy zużycia (błąd z ostatnich dni i ekstrapolację bieżącego dnia). Plan i karta liczą wtedy z surowych prognoz. Zapasowa prognoza PV z ostatnich dni (gdy brak źródła) nie jest korektą i zostaje.

## Oszczędności wstrzymania baterii
EMS liczy w trakcie wstrzymania energię, którą dom wziął z sieci zamiast z baterii, i wycenia ją różnicą ceny wobec godziny, w której plan wykorzysta ją później (ze sprawnością cyklu). Licznik jest w Zysk i log → Rachunek i cel (dziś, miesiąc, razem; przechowywane 62 dni).

## Modele zużycia: „Klasyczny” i „Uczący się”
Obok dotychczasowej prognozy zużycia jest drugi model, który uczy się na Twojej historii (własna regresja, bez dodatkowych bibliotek): typ dnia, temperatura, poziom ostatnich dni i osobny kształt godzinowy. Działa od 21 dni historii; do tego czasu plan używa klasycznego.
- Zakładka **Modele** (Ustawienia → Modele) jest ukryta; włączasz ją w Ustawieniach → Tryby → „Zakładka Modele”.
- W zakładce: ręczny wybór modelu (przełącznik „Model uczący się”; bez automatu), tabela dzień po dniu (rzeczywiste, klasyczny, uczący się, błąd, który lepszy), podsumowanie 7/14/30 dni i wykres godzinowy na dziś.
- Dni bez zapisanej prognozy są liczone wstecz z wiedzy sprzed tego dnia i oznaczone „retro”.
- Domyślnie nic się nie zmienia: aktywny jest klasyczny model.

## Weryfikacja skutku wstrzymania
Po 60 s od wstrzymania EMS sprawdza, czy bateria faktycznie przestała oddawać energię. Jeśli nadal oddaje >150 W przy zużyciu domu ≥400 W, przywraca prąd rozładowania i blokuje wstrzymanie na 7 dni (falownik nie respektuje tego rejestru).

## Poprawka bezpieczeństwa wstrzymania
Stan wstrzymania (poprzednia wartość prądu rozładowania) jest teraz zapisywany natychmiast przy włączeniu i zakończeniu, a nie z opóźnieniem. Przy nagłej utracie zasilania HA w trakcie wstrzymania po starcie integracja wie, że ma przywrócić prąd.

# EMS komp-dec 0.9.6.7

## Open-Meteo Solar Forecast jako główna prognoza PV
Integracja z HACS „Open-Meteo Solar Forecast” jest teraz obsługiwana tak samo jak Forecast.Solar, razem z profilem godzinowym (z platformy energy). Gdy jako prognozę PV na dziś i jutro ustawisz jej encje (`energy_production_today` / `energy_production_tomorrow`), plan, rezerwa i karta biorą z niej godziny; Forecast.Solar nie jest z nią mieszany. Źródło widać na karcie i w porównaniu źródeł; encje są też rozpoznawane automatycznie, gdy nie ma Solcasta.

# EMS komp-dec 0.9.6.6

## Mądrzejsze ładowanie z sieci przy taryfie dynamicznej
Plan wybiera jeden ciągły blok najtańszych godzin, ale blok bywał dłuższy, niż trzeba, i obejmował drogi wieczór (np. 1,97–2,21 zł przy 1,09 zł o 23:00). Teraz drogie godziny na brzegach bloku (o ponad 20% droższe od najtańszej) są zdejmowane, o ile symulacja pokazuje, że bateria i tak osiągnie cel.

## Miesięczna prognoza zużycia
W Zysk i log → Rachunek i cel: zużycie domu w miesiącu (dotąd + prognoza reszty = suma do końca miesiąca, średnia na dobę, poprzedni miesiąc) oraz tabela doba po dobie z prognozą obok realnego zużycia.

# EMS komp-dec 0.9.6.5

## Rozliczenie oszczędności uwzględnia energię w baterii
Dotąd „Zapłaciłeś” liczyło tylko gotówkę (zakup minus sprzedaż), a stan baterii na koniec dnia był pomijany. Dzień, w którym bateria została doładowana z sieci (np. na zapas na zanik prądu), wychodził więc jako strata, choć energia została w magazynie. Teraz wartość zmiany energii w baterii (po cenie zakupu, ze sprawnością rozładowania) wchodzi do „Oszczędności” i „Zasługi EMS”, a pod „Zapłaciłeś” widać ile energii przybyło lub ubyło. Starsze dni liczą się od nowa z zapisanej historii godzinowej.

## Szybkie akcje w nagłówku
Przycisk ⚡ obok dzwonka otwiera okno z tymi samymi czterema akcjami co kafelek w zakładce Plan (który zostaje). Okno jest dostępne z każdej zakładki, na telefonie wysuwa się od dołu. Gdy coś działa, przycisk ma pomarańczową obwódkę i plakietkę z liczbą uruchomionych akcji.

## Dokładniejsze prognozy w chłodnym listopadzie
Oceny dobowe pokazywały, że surowa prognoza PV bywa zawyżona kilkukrotnie (do ok. 4–5 razy), a prognoza zużycia zaniżona o 30–45% przez kilka dni z rzędu. Poprawki:
- Korekta prognozy PV może zejść niżej (dolny sufit mnożnika 0,12 zamiast 0,25, a korekta „na żywo” w ciągu dnia 0,3 zamiast 0,5), więc plan przestaje liczyć na słońce, którego nie ma.
- Korekta prognozy zużycia: gdy model przez kolejne dni zaniża zużycie, wspólna korekta (bez podziału na dni robocze i wolne) ma większą wagę i sięga do +50% zamiast +25%, tak jak dotąd działało to tylko osobno dla dni wolnych.
Korekty działają z opóźnieniem, bo uczą się z ostatnich dni; pełny efekt widać po 2–3 dniach.

## Sumy dnia „dotąd / prognoza” na schemacie przepływu
Na ekranie głównym (wszystkie style) i na małej karcie przy PV, domu i sieci widać „dziś 3,2 / 5,1 kWh”: ile już było i ile wyjdzie do końca dnia. Prognoza to dotychczasowa suma plus reszta dnia z planu (bieżąca godzina proporcjonalnie). Bez planu zostaje sama suma dotychczasowa.

## Mini karta ze schematem przepływu
Mała karta (`bms-mini-card`) zamiast pierścienia i czterech kafelków pokazuje schemat przepływu jak na ekranie głównym: PV u góry, dom i sieć po bokach, bateria na dole. Przy węzłach widać sumy dnia w postaci „dotąd / prognoza na cały dzień” (prognoza = dotychczasowe + reszta dnia z planu). Pod domem widać urządzenia z zakładki Urządzenia (do czterech, reszta jako „+N”). Pasek planu 24 h, legenda i opis planu zostają bez zmian. Opcja `show_flow: false` zostawia sam pierścień baterii.

## Mapa „Kiedy pracuje” z liczbami
W zakładce Urządzenia każda kratka mapy godzin pokazuje zużycie w kWh, a z prawej strony jest suma doby. Mapa przewija się w bok na wąskich ekranach, a dotknięcie kratki podaje dokładną wartość.

## Wczoraj: plan kontra fakt
W tabeli „Wczoraj” każda godzina ma kropkę: zielona (SOC w granicach 5 pp od planu z rana), żółta (do 12 pp), czerwona (dalej). Nad tabelą podsumowanie „N z M godz.”, w kolumnie SOC „plan→fakt”.

## Alert o rozjechanych prognozach
Nowe powiadomienie „Prognozy stale się rozjeżdżają”: gdy prognoza PV albo zużycia domu była o ponad 25% za wysoka (albo za niska) w co najmniej 4 z 5 ostatnich dób. Najwyżej raz w tygodniu, tylko w panelu.

## Testy CI tylko na main, tagach i PR
Testy na GitHubie nie startują już przy każdym pushu gałęzi roboczych (to wysyłało maile o błędach przed ukończeniem prac); nowy przebieg anuluje poprzedni.

## Porównanie rok do roku
Czytelniejszy komunikat, kiedy porównanie będzie dostępne (data dotyczy dnia, w którym pojawi się porównanie, nie okresu sprzed roku).

# EMS komp-dec 0.9.6.4

## Szybkie akcje w zakładce Plan
Na górze zakładki Plan kafelek „Szybkie akcje” z czterema rozwijanymi wierszami: **Ignoruj plan** (4 / 8 / 12 / 24 h), **Doładuj z sieci** (suwak docelowego %), **Sprzedaj z baterii** (30 min / 1 h / 2 h / 3 h) i **Zablokuj ładowanie z PV** (1 / 2 / 3 / 4 / 6 h). Uruchomiona akcja jest podświetlona, pokazuje godzinę końca i przycisk „Zakończ”. Ignorowanie planu wstrzymuje zapisy z planu i auto-stosowania (plan nadal się liczy, alarmy i zabezpieczenia działają). Sprzedaż i blokada PV wygasają same i przeżywają restart Home Assistant. Usługi: `plan_pause_set` / `plan_pause_clear`, `quick_set` (kind: sell/pv, hours) / `quick_clear`.

## Podpowiedź „zapas na zanik prądu”
Gdy bateria jest na progu falownika, pod komunikatem autonomii pojawia się wskazówka, jak mieć zapas na awarię sieci (podnieść próg SOC w falowniku; EMS sam zaplanuje nocne ładowanie powyżej niego).

## Komunikat autonomii
Komunikat „Bateria starczy na ok. …” przy SOC na progu zastąpiło „Bateria jest na progu X% — dom zasila sieć albo PV”.

## Wczoraj w planie godzina po godzinie
Tabela na karcie Plan zaczyna się teraz od „Wczoraj” (rzeczywiste dane z liczników godzinowych: akcja, ceny, PV, dom, SOC, koszt godziny), potem „Dziś” i „Jutro”. Plan dziś i jutro bez zmian. Sama tabela jest domyślnie zwinięta („Pokaż tabelę godzina po godzinie”), a nad nią zostaje podsumowanie „Co EMS planuje na najbliższe 24 h”; stan zwinięcia pamięta się do odświeżenia karty.

## Dłuższa korekta zużycia przy nietypowo wysokim poborze
Korekta „zużycie na żywo” (przełącznik `live_load_correction`) wygasała po 3 godzinach. Teraz, gdy zużycie jest wyraźnie wyższe od prognozy przez co najmniej 3 godziny z rzędu, podwyżka prognozy sięga do 7 godzin w przód (wagi 1,0 / 0,8 / 0,6 / 0,5 / 0,4 / 0,3 / 0,2), z ostrożniejszym limitem +2,5 kW. Godzina bez odchylenia zeruje serię. Dotyczy tylko zużycia wyższego od prognozy; niższe działa jak dotąd. W atrybutach korekty pojawia się `streak_h`.

## Krótsze powiadomienia
- W panelu (dzwonek): na wierzchu pierwsza linia albo pierwsze zdanie, reszta pod „Szczegóły”; z tytułów zniknęło „EMS:”.
- Na telefonie i w powiadomieniach HA: podsumowanie dnia i tygodnia to jedna linia „Bilans · PV · Dom (zużycie) · SOC” z dopiskiem „Szczegóły: panel → dzwonek”; plan na jutro i nocny pobór pokazują pierwsze zdanie. Alarmy bez zmian. Pełna treść zostaje w skrzynce panelu.

## Usunięty tryb burzowy
Przełącznik „Tryb burzowy”, pole „czas trwania”, profil „Burza”, powiadomienie o trybie i wszystkie reguły planera z nim związane zniknęły (rezerwa 100% i blokada sprzedaży na żądanie). Tryb urlopowy zostaje. Stare encje `switch.bms_storm_mode` i `number.bms_storm_mode_hours` w HA mogą pozostać jako „niedostępne” — można je usunąć ręcznie w Ustawienia → Urządzenia i usługi → Encje.

## Porównania taryf działają od razu
- Ceny orientacyjne zamiast pustych pól: G11 0,65 zł/kWh i strefowa 0,80 / 0,50 zł/kWh (okna 6–13, 15–22). Kolejność: to, co wpiszesz, potem to, co EMS wylicza z Twoich cen, a dopiero potem wartości orientacyjne. Panel ostrzega, gdy używa orientacyjnych.
- Nowa tabela „Zwykły dom bez PV i baterii”: ile kosztowałoby całe Twoje zużycie (godzina po godzinie) w G11, G12, G12w, taryfie dynamicznej i obecnej, obok kosztu z PV, baterią i EMS (zakup − sprzedaż) oraz Twojego zysku na miesiąc.
- W porównaniu poboru z sieci G12 (weekendy bez obniżki) jest osobno od G12w.

# EMS komp-dec 0.9.6.3

## Powiadomienia nie zapychają skrzynki
- Powtórka tego samego komunikatu (ten sam rodzaj, tytuł i poziom, w ciągu 12 h) zlewa się w jeden wpis z licznikiem ×N, a nie dopisuje kolejnych. Przeczytany wpis wraca jako nieprzeczytany dopiero po 6 h ciszy.
- Zamknięcie okienka powiadomień oznacza informacje i ostrzeżenia jako przeczytane. Błędy czekają na odhaczenie.
- Siatka bezpieczeństwa: informacje czytają się same po 6 h, ostrzeżenia po 24 h, błędy po 72 h (powiadomienie w HA znika razem z wpisem).

# EMS komp-dec 0.9.6.2

## Spokojniejsza moc ładowania z sieci
Dopasowany prąd ładowania jest zaokrąglany do pełnych 5 A (ok. 0,25 kW) i zmieniany najwyżej raz na 15 minut. Wyjątki: ostatnie 10 minut okna (pełne maksimum) i osiągnięcie celu (minimum). Redukcja przez limit poboru z sieci działa jak dotąd od razu. W godzinie okna zapisów do falownika jest zwykle 0–2.

## Moc ładowania z sieci dopasowana do celu i czasu okna
Pole „Moc ładowania z sieci” nadal jest maksimum ustawianym przez Ciebie. Poniżej niego EMS co kilkanaście sekund dobiera prąd ładowania (Deye) tak, by bateria osiągnęła cel z planu dokładnie na końcu bieżącego okna: moc = energia do celu ÷ pozostały czas × 1,1. Gdy bateria jest przed planem, moc spada (mniej strat i szczytów), gdy za planem, rośnie do maksimum; w ostatnich 10 minutach okna działa maksimum, po osiągnięciu celu minimum. Poza oknem prąd zostaje na maksimum, a ochrona przyłącza (limit poboru) nadal może go obniżyć. Zmiany tylko przy różnicy większej niż martwa strefa (≥ 2 A) i nie częściej niż co 20 s. Działa zawsze, gdy maksimum jest ustawione (> 0), bez osobnego przełącznika.

## Zwijany opis planu
„Co EMS planuje na najbliższe 24 h” (Plan) zwija się i rozwija kliknięciem nagłówka; stan zapamiętany w przeglądarce.

## Nowy styl „Bohater” (Ustawienia → Wygląd → Styl)
Ciemnozielona karta baterii z miętowym pierścieniem, białe zaokrąglone karty, zielony akcent i pigułkowy dolny pasek; jasny i ciemny motyw. Tylko wygląd: dane i funkcje identyczne jak w pozostałych stylach (test zgodności stylów obejmuje „Bohatera”). Domyślnym nadal jest „Klasyczny”.

## Rok do roku i „Nowości po aktualizacji”
- **Rok do roku** (Zysk i log → Oszczędności): ostatnie 30 dni wobec tych samych 30 dni rok wcześniej: sprzedaż, zakup, saldo, pobór i oddanie energii, z różnicą w zł i procentach. Gdy księga nie sięga jeszcze roku wstecz, panel podaje przybliżoną datę, od której porównanie się pojawi.
- **Nowości po aktualizacji**: po zmianie wersji karty na ekranie głównym pojawia się krótka lista nowych funkcji i miejsc do sprawdzenia. „Rozumiem” zapamiętuje wersję w tej przeglądarce.

## Kopia ustawień (EMS → Kopia ustawień)
- **Pobierz plik / Wczytaj z pliku** (tylko administrator): zapis wszystkich przełączników i liczb EMS, własnych profili oraz ustawień powiadomień i analiz do pliku JSON. Przed wczytaniem widać listę zmian („25% → 40%”), którą trzeba zatwierdzić. Błędne lub nieznane wartości są pomijane, a tryb próbny marki falownika nie jest przenoszony. Usługi: `settings_export`, `settings_import`.

## Podejrzane czujniki i zdanie „plan na dziś”
- **Wykrywanie usterek czujników**: PV na zerze od ponad 90 min w południe mimo słonecznej prognozy albo SOC niezmienny przez 3 h przy realnym przepływie mocy baterii. Pokazuje się w Sprawdzeniu, przychodzi powiadomienie „Podejrzany czujnik”, a plan na czas usterki PV nie ufa bieżącej korekcie prognozy z dzisiejszych godzin.
- **Ekran główny**: jedno zdanie, co plan zrobi do końca dnia, np. „Ładuję 02:00–04:00 do 80%, sprzedaję 18:00–20:00.”
- **Sprawdzenie (GoodWe)**: ostrzeżenie, gdy limit eksportu do sieci w falowniku jest niższy niż moc sprzedaży w EMS (EMS niczego nie zmienia, tylko informuje).
- **Sprawdzenie (Sofar, GoodWe)**: lista kroków wdrożenia nowej marki (encje, próba na sucho, zapis na próbę, odczyt zwrotny).
- Odczyt zwrotny po komendzie z jednym ponowieniem działał już wcześniej dla wszystkich marek.

## Nowa marka falownika: GoodWe (tryby EMS)
EMS steruje teraz także GoodWe (serie ET/EH i pokrewne) przez encje integracji GoodWe: „EMS mode” i „EMS power limit”. Praca normalna = auto, ładowanie z sieci = import_ac (gdy firmware go nie ma: charge_battery), sprzedaż = export_ac, blokada ładowania z PV = discharge_pv. Przed trybem EMS EMS ustawia tryb pracy falownika „general” (tryby EMS działają tylko w nim), a moc zapisuje po zmianie trybu i przycina do zakresu encji. Nazwy opcji są rozpoznawane niezależnie od zapisu („export_ac” = „Export AC”). Marka wykrywa się po opcjach trybu EMS. Kod napisany od zera według dokumentacji trybów EMS integracji (bez kopiowania cudzego kodu). Sterowanie NIE było sprawdzone na prawdziwym falowniku, więc jak przy Sofarze działa tryb próbny („Sofar i GoodWe: tryb próbny”, domyślnie włączony): komendy trafiają tylko do dziennika. Tryby EMS wymagają nowszego oprogramowania falownika; przy starszym „Sprawdzenie” pokaże brakujące opcje.

## Gotowe taryfy: G13 i G12r
W polu „Godziny szczytu taryfy” można wpisać słowo zamiast okien: „g12w” (6-13,15-22), „g12r” (Energa: 7-13 i 16-22) albo „g13” (Tauron: 7-13 oraz 16-21 zimą 1.X–31.III lub 19-22 latem 1.IV–30.IX; przełącza się samo). Godziny sprawdzone w taryfach operatorów. Weekendy i święta nadal ustawiają dwa przełączniki obok (G13 i G12w: włączone; G12r: wyłączone). G13 ma w rzeczywistości trzy strefy cenowe, a EMS liczy szczyt jako jedną strefę (ceny uczy się z Twoich danych). G12n i G13s nie są dodane: godziny G13s nie są publicznie opisane tekstem, a G12n ma sobotę w szczycie i niedzielę całą tanią, czego obecny model (weekend = sobota + niedziela) nie odda.

## Porady do ustawień z jednym kliknięciem
W „Zysk i log → Trafność prognoz” porady mają teraz przycisk „Zastosuj” (administrator) i „Cofnij”. Nowe porady: sprawność cyklu baterii 100% (proponowane 90%) oraz bardzo wysoka rezerwa SOC (proponowane 40%); istniejąca porada o rezerwie też da się zastosować kliknięciem. Nic nie zmienia się samo; cofnięcie działa tylko wtedy, gdy ustawienie nie zostało w międzyczasie zmienione ręcznie. Usługi: advice_apply, advice_revert.

## Zużycie baterii w złotówkach i oś decyzji planu
W „Zysk i log → Oszczędności”: tabela z ostatnich dni (rozładowana energia × koszt zużycia 1 kWh, bilans przed i po zużyciu) oraz oś decyzji planu zapisywana o 6:00, 12:00 i 18:00 wraz z miarą stabilności (ile okien zmieniło godziny w ciągu doby).

## Wyszukiwarka w Ustawieniach
Pole „Szukaj opcji” na liście Ustawień przeszukuje podstronę EMS (sekcje, nazwy przełączników i pól); kliknięcie wyniku otwiera sekcję, przewija do pola i je podświetla.

## Stabilniejsze planowanie (mniej zmian bez sensu)
Nowe godziny okna ładowania z sieci / sprzedaży zastępują poprzednie dopiero wtedy, gdy ma to sens: (1) okno, które trwa albo zaczyna się w ciągu 2 godzin, nie zmienia godzin; (2) inna propozycja musi utrzymać się w 2 kolejnych przeliczeniach planu; (3) wyraźnie lepszy wynik (zysk wyższy o 1 zł) wchodzi od razu; pojawienie się albo pominięcie okna nie czeka. Każda zmiana i każde wstrzymanie zmiany trafia do dziennika („Plan: … zostaje … — powód”). Ustawień użytkownika (sprawność cyklu, rezerwa SOC) nie zmieniono.

## Prognoza PV: korekta dalszych dni tylko tam, gdzie pomaga
Dla dni +1…+6 korekta jest stosowana tylko wtedy, gdy w teście „na przód” (liczona wyłącznie z wcześniejszych dni) zmniejsza średni błąd względem surowej prognozy; w przeciwnym razie współczynnik wynosi 1,0. Przy tabeli błędów dodano miarę WAPE (nie zawyżają jej słabe zimowe dni).

## Ustawienia: lista podstron
Dolny pasek ma tylko: Główny, Plan, Zysk, Ustawienia. „EMS”, „Urządzenia”, „Wygląd panelu” i „Serwis i diagnostyka” (tylko administrator) są podstronami listy w Ustawieniach, z przyciskiem „‹ Ustawienia” do powrotu.

## Wykres produkcji PV z historią (karta: Wykresy → Produkcja PV)
Nad wykresem pojawił się wybór przedziału: „‹ Wczoraj · Dziś · Jutro · 7 dni · 30 dni · wybór daty ›”. Wczoraj i dowolny dzień do 62 dni wstecz pokazuje godziny: rzeczywista produkcja (z zapisów EMS) obok porannej prognozy tamtego dnia. Jutro pokazuje prognozę, której używa planer. 7 i 30 dni to słupki dobowe z sumą, prognozą i średnim błędem prognozy za okres (najeżdżając na słupek, widzisz wartości). Wybór zostaje zapamiętany na urządzeniu; „Dziś” działa jak dotąd. Nowa usługa `pv_chart_get`.

## Opisy w Ustawieniach (Funkcje automatyczne) i przy „Czy opłaca się rozbudowa?”
Pod nazwami wszystkich funkcji automatycznych (rozwijane „Co robi każda funkcja”) i przy każdym polu liczbowym jest opis, co robi i na co wpływa. Narzędzie „Czy opłaca się rozbudowa?” ma instrukcję: co wpisać w każde pole, co oznacza wynik i jakie są ograniczenia szacunku.

## Ładowanie z sieci: wieczór tańszy niż po północy
Przy taryfie dynamicznej okno ładowania zaczynało się dopiero po wieczornym „szczycie” wyliczonym z cen, więc tańsze godziny wieczorem (np. 0,60 zł o 20:00 wobec 0,90 zł po północy) w ogóle nie brały udziału w wyborze. Teraz, gdy PV już nie produkuje, okno obejmuje też wcześniejsze godziny wieczorne i wygrywa najtańszy blok.

## Pełne ładowanie baterii co N dni (kalibracja SOC, wyrównanie ogniw)
Nowy przełącznik „Pełne ładowanie baterii co kilka dni” (Ustawienia → funkcje, domyślnie wyłączony) i pole „co ile dni” (domyślnie 7). EMS zapamiętuje dzień, w którym bateria dobiła do ~100% (z sieci albo z PV, więc słoneczny dzień zalicza cykl bez dopłaty). Gdy od ostatniego pełnego naładowania minie wskazana liczba dni, planer podnosi cel nocnego ładowania do 100% i wybiera najtańszy blok, także gdy zwykły rachunek ładowania się nie spina. Opis okna w Planie mówi, ile dni minęło. Przy braku cen na jutro i w trybie burzowym zachowanie bez zmian.

## Porównanie taryf: stawki wyliczane automatycznie
Pola „strefa: szczyt / poza”, „okna” i „narzut dynamicznej” nie trzeba już wpisywać: puste pola liczą się same z Twoich zapisanych cen (mediana ceny zakupu w godzinach szczytu i poza nim wg okien z konfiguracji; narzut = mediana „cena zakupu − cena sprzedaży/RCE”) i pokazują się w polu jako „auto …”. Wpisana ręcznie wartość ma pierwszeństwo. G11 i nakładów (PV, bateria) nie da się odgadnąć z danych, więc zostają do wpisania.

## Najlepsze okno dla urządzenia (karta: Plan → pod tabelą cen)
Pasek cen zakupu od teraz do końca jutra (zielony = tanio, czerwony = drogo) i przyciski „pracuje przez 1–4 h”: panel pokazuje najtańszy i najdroższy ciągły blok oraz o ile taniej niż średnio. Powiadomienie „plan na jutro” dopisuje przy taryfie dynamicznej zdanie „Najtaniej 12–14 (śr. …), najdrożej 18–20 (…)”.

## Ostrzeżenie o ujemnych cenach jutro
Powiadomienie o niskich/ujemnych cenach sprzedaży już było. Dodano osobne o UJEMNEJ CENIE ZAKUPU jutro (sprzedawca dopłaca do poboru: dobry czas na pralkę, bojler, auto). Pod tabelą cen pojawiają się notatki o ujemnej sprzedaży i zakupie jutro, z podpowiedzią, czy „Reakcja na niskie/ujemne ceny” jest włączona. To tylko informacja i podpowiedź: sterowania nie zmieniono (zakaz ładowania z sieci i sprzedaży z baterii nadal obowiązuje).

## Prognoza kosztu dziś i jutro (Zysk i log → Oszczędności)
„Dziś: dotąd X zł, do końca doby wg planu Y zł, razem ≈ Z zł” oraz „Jutro wg planu: ≈ W zł” (minus = zarabiasz). Szacunek z planu godzina po godzinie, bez strat i opłat stałych. Prognoza do końca miesiąca zostaje w „Rachunek i cel”.

## Czy większa bateria się opłaca (Zysk i log → symulacja roczna)
Tabela „+5 kWh” i „+10 kWh”: ta sama doba godzina po godzinie z prostą strategią (ładowanie z nadwyżki PV, rozładowanie na dom) dla obecnej i powiększonej pojemności, skalowana do roku. To dolna granica, bo EMS z arbitrażem cenowym może zyskać więcej. Po wpisaniu ceny dokupienia baterii (zł za kWh) pokazuje czas zwrotu. Obok istniejącego narzędzia „📐 Czy opłaca się rozbudowa?” (ono liczy na żądanie z dowolną pojemnością).

## Poprawki z przeglądu całego kodu
- **Karta:** metoda `_fx` była zdefiniowana dwa razy, a druga nadpisywała pierwszą i rzucała błąd przy braku liczby (undefined / NaN). Teraz jest jedna: brak liczby daje „—”, `null` zostaje `null`, minus jest typograficzny.
- Posprzątane nieużywane importy i zmienna; reszta uwag analizatorów dotyczy dołączonego kodu z ha-solarman (`direct/`) i jest zamierzona.

## Prognoza zużycia: weekendy nie spóźniają się za trendem
- Baza prognozy dnia wolnego pochodziła z kilku ostatnich weekendów (2–4 tygodnie wstecz), więc przy rosnącym zużyciu (jesienne zimno) systematycznie je zaniżała (na karcie: „dni wolne: błąd 49%, zaniżone o 45%”). Nowy wariant modelu: świeży poziom z ostatnich 7 dni (dowolnego typu, po zdjęciu indeksu dnia roboczego/wolnego) × indeks typu dnia. Wchodzi do samostrojenia (parametr `lvl_w`: 0, 0,5 albo 1) i jest wybierany tylko wtedy, gdy na twojej historii daje ≥3% mniejszy błąd niż standardowy; domyślnie wyłączony, więc na stabilnych danych nic się nie zmienia. Nazwa wybranego wariantu: „świeży poziom z ostatnich 7 dni”. Testy w `test_lftune.py`.

## Prognoza zużycia: zaniżanie nie jest już „zamrożone” sufitem korekty
- Samokorekta (mediana rzeczywiste/model z ostatnich dni danego typu) miała sufit ±25%, więc gdy każdy z ostatnich dni wolnych (albo roboczych) wychodził wyraźnie wyżej niż model, prognoza i tak zostawała zaniżona o kilkadziesiąt procent. Teraz, gdy model **stale zaniża** (co najmniej 3 dni danego typu, każdy ≥5% powyżej modelu), sufit korekty w górę wynosi +50% (`BIAS_MAX_UNDER`); zawyżanie i niestałe błędy zostają przy dawnym ±25%. Test w `test_lftune.py`.

## Prognoza PV: korekta nie jest już zamrożona na ×0,5, a dalekie dni nie uciekają w górę
- Z dwóch instalacji (karta „Trafność prognoz”): prognoza PV zawyżona o 43–70%, a korekta miała dolny sufit ×0,5, więc przy faktycznym stosunku ok. ×0,3 zostawała 2× za wysoka („jutro: ×0,50, błąd po korekcie 234%”). Dolny sufit to teraz ×0,25.
- Współczynniki dalszych dni (po 5–9 par) były szumem: ×1,27–×1,40 dla +4/+5 dni przy ogólnym zawyżeniu, przez co „błąd po korekcie” był gorszy niż surowy. Krótkie szeregi (<10 par) ciągną teraz ku ogólnemu błędowi prognozy ze wszystkich horyzontów razem (mediana), a nie ku 1,0, a podnoszenie prognozy ponad ten poziom ma 60% wagi (zawyżone PV kosztuje więcej niż zaniżone). Testy w `test_pvmodel.py`.

## Własne ceny z PSE: cena zakupu na jutro bez integracji operatora cen
Nowy przełącznik „Własne ceny z PSE (RCE) → cena zakupu dopasowana do taryfy” (domyślnie wyłączony) i sensor `sensor.bms_buy_rce`. EMS sam pobiera publiczne RCE z API PSE (dziś i jutro, jutro zwykle po ok. 13:00) i przelicza je na cenę zakupu wzorem `cena = a × RCE + b(godzina)`. Wartości `a` (np. VAT) i `b` (opłaty, narzut, strefy) EMS uczy się z ostatnich dób na porównaniu z prawdziwą ceną zakupu, którą już zapisuje godzina po godzinie (potrzeba min. 3 dób). Dopasowanie ma własną ocenę (dobre / średnie / słabe, błąd w zł/kWh) widoczną pod tabelą cen. Gdy RCE nie odpowiada Twojemu cennikowi, wyjdzie „słabe” i nie należy na tym polegać. Sensor ma listy `prices_today` i `prices_tomorrow`, więc wystarczy wskazać go jako „encję ceny zakupu”. Planer, tabela „Jutro” i wykresy działają bez zmian. Gdy sensor jest źródłem zakupu, uczenie się zatrzymuje, żeby EMS nie uczył się z własnej prognozy. Przy awarii sieci zostają ostatnie pobrane ceny, a błąd widać w notatce.
Zalecana kolejność: włącz przełącznik, zostaw dotychczasowe źródło ceny zakupu na kilka dób, sprawdź jakość dopasowania, dopiero potem przełącz „encję ceny zakupu” na `sensor.bms_buy_rce`. Wymaga dostępu HA do internetu (api.raporty.pse.pl). Nie sprawdzono na prawdziwych danych PSE ani Pstryka, tylko na odpowiedziach zasymulowanych w formacie PSE.

## Plan i tabela planu na dziś + jutro (do ~47 h), gdy ceny na jutro są znane
Krzywa planu i tabela godzina po godzinie sięgały ok. 30 h do przodu. Gdy znane są już ceny na jutro (min. 20 godzin), obejmują całą resztę dzisiaj i cały jutrzejszy dzień. Bez cen na jutro zostaje 30 h.

## Porównanie taryf: widoczne w panelu i ze scenariuszami „drogie / tanie godziny”
W „Zysk i log” pojawiła się tabela: ile zapłaciłbyś za ten sam pobór z sieci (co do godziny) przy taryfie G11, strefowej i dynamicznej (RCE + narzut), w przeliczeniu na miesiąc, z różnicą względem obecnej taryfy. Obok są pola na stawki do porównania (wcześniej liczyło się to tylko w backendzie, bez miejsca na wpisanie stawek). Dwa nowe wiersze „gdyby”: cały pobór w 6 najdroższych i w 6 najtańszych godzinach doby. Pokazują, ile kosztuje samo przesunięcie poboru w czasie. Nie są taryfą do wyboru, więc nie trafiają do „najlepszej”.

## Podpowiedzi z danymi na każdym wykresie
- Jeden wspólny dymek dla wszystkich wykresów w karcie: na komputerze po najechaniu myszą, na telefonie po dotknięciu (natywne `title` nie działa na telefonie i pojawia się z opóźnieniem). Nie dotyka przycisków, pól i zakładek.
- Cztery wykresy narysowane na canvasie nie miały żadnych podpowiedzi: zużycie domu (wczoraj/dziś/jutro z zakresem), prognoza 7 dni, profil godzinowy (prognoza i rzeczywiste, w Wh) i produkcja PV 24 h (wykonanie i prognoza). Teraz pokazują dane per słupek. Testy: `tip_ui_test.js`, `tip_canvas_test.js`.

## Prognoza zużycia: wysokie weekendy i święta nie są wycinane jako „odstające”
- Przyczyna weekendów prognozowanych na ~7 kWh przy rzeczywistych ~13 (karta Plan: „dni wolne: błąd 49%, zaniżone o 45%”): filtr odstających (MAD) porównywał dni z medianą z 60 dni. Po skoku zużycia (zimno) świeże, prawdziwe weekendy były „daleko od mediany” i wypadały z bazy, a zostawały stare, niskie. Teraz filtr odrzuca wyłącznie dni niskie (niepełne dane, wyjazd); wysokich nie wycina, bo prawdziwe skoki licznika wyłapuje wykrywanie podejrzanych dni. Test w `test_lftune.py` odtwarza dane z karty (weekendy 7,5 → 13 kWh): stary filtr dawał 7,8 kWh, nowy ≥11.

## Ochrona przyłącza: koniec przeskoków prądu 153 ↔ 154 A
- Sufit mocy ładowania z sieci (kW → A przez napięcie baterii) ma teraz martwą strefę (większa z wartości: 2 A albo 2,5% sufitu), więc wahania napięcia o ułamki wolta nie przestawiają prądu co kilkanaście minut. Duże odchylenia nadal są korygowane, a limit poboru z sieci działa jak wcześniej. Test w `test_gridlimit.py`.

## Zmiana wyglądu (bez nowej wersji)
- **„Co dziś nie działa” przeniesione z paska na ekranie głównym do Ustawienia → Diagnostyka → Przegląd.** Lista otwiera się sama, gdy jest ostrzeżenie lub błąd; sama informacja (np. „naprawiono uszkodzone dane przy starcie”) jest zwinięta. Ostrzeżenia i błędy dalej zapalają ⚠ na zakładce Ustawienia. Test: `diag_issues_test.js`.

## Wydanie 0.9.5.8 (EV, CWU, flota)

## Ładowanie EV (uniwersalne) i CWU z regułami
- **Dowolna ładowarka** sterowana przez encje (przełącznik, opcjonalnie `number` z prądem). Tryby: wyłączone, nadwyżka PV, tanie godziny, ceny ujemne, natychmiast. Domyślnie tylko podgląd — sterowanie wymaga włączonego `switch.bms_device_control` i trybu na urządzeniu.
- **Cel sesji:** kWh albo % SOC auta (z czujnika), godzina odjazdu; tanie godziny liczone z brakującej energii. Prąd płynnie 6–16 A (własne granice, 1 lub 3 fazy), **limit przyłącza** zmniejsza prąd albo wstrzymuje ładowanie, dolny próg SOC baterii domu. Osiągnięcie celu i limit przyłącza wyłączają od razu.
- **Koszt sesji** (cena × energia) na kafelku i powiadomienie `ev_session`. Zużycie EV (od 3% mocy) liczone osobno w prognozie zużycia domu.
- **CWU:** reguły ujemnej/niskiej ceny, nadwyżki PV, bufor przed drogimi godzinami, minimum komfortu o wskazanej porze, antylegionella raz w tygodniu (wybrany dzień i temperatura), twardy limit temperatury (wyłącza zawsze); typy: włącz/wyłącz oraz podniesienie temperatury zadanej. Brak czujnika przy ustawionym limicie blokuje grzanie; bez czujnika działają minimalne godziny na dobę.

## Flota: do 10 falowników i 30 baterii (etap 1 — tylko odczyt)
- Klastry, falowniki (master/slave/single) i baterie są niezależnymi listami; każdy element wskazuje klaster, więc kilka baterii na falownik i odwrotnie to zwykły przypadek. SOC klastra i floty to średnia ważona pojemnością.
- Alarmy per klaster: falownik nie odpowiada, różne tryby master/slave, zły podział masterów, bateria odstająca SOC (≥15 pkt), temperatury, brak odczytu SOC; powiadomienie `fleet_alert` raz na dobę dla danego zestawu.
- Panel „🏭 Flota” na karcie Urządzenia: kafelki sum, zwijane klastry, edytor (admin). Usługi `fleet_get` i `fleet_set`. **Niczego nie zapisuje do falowników** — sterowanie (etapy 2–3) dopiero po listach encji z prawdziwych instalacji.
- Testy: `test_evdhw.py`, `test_devctl_evdhw.py`, `test_fleet.py`, `devices_evdhw_ui_test.js`, `fleet_ui_test.js`.

## Wcześniej w tym wydaniu (0.9.5.7)

## Podsumowania w formie tabeli
- **Powiadomienia dzienne, tygodniowe i miesięczne to teraz zwarta tabela** zamiast kilku długich zdań: dzień „dziś / wczoraj”, tydzień jako siedem wierszy z najlepszym (▲) i najsłabszym (▼) dniem oraz wierszami „Razem” i „Poprz. tydz.”, miesiąc obok poprzedniego. Brak danych to „—”. Dodatkowe zdania (oszczędność, plan, zabezpieczenia) zostają pod tabelą. Nowy moduł `summtable.py`. Tabela to zwykły tekst wyrównany spacjami i „│”; na telefonie z czcionką o zmiennej szerokości kolumny mogą się lekko rozjechać.

## Rachunek i cel (karta: Zysk i log → „💰 Rachunek i cel”)
- **Prognoza bilansu z siecią na koniec miesiąca** z przedziałem, liczona ze średniej z ostatnich dób księgi zysków (potrzebne co najmniej 3 pełne doby).
- **Cel miesięczny** (encja `number.bms_monthly_goal_pln`, 0 = wyłączony): pasek postępu i powiadomienie `bill_goal`, gdy tempo wskazuje przekroczenie albo jesteś blisko (raz w tygodniu, dopóki stan się nie zmieni). To szacunek z bilansu z siecią, bez opłat stałych.
- **Rozbicie rachunku** bieżącego miesiąca (zakup, sprzedaż, oszczędność) oraz **skarbonka**: ile już zaoszczędziłeś, jaki to procent nakładu i kiedy przy obecnym tempie się zwróci (nakład z „Symulacji rocznej”).

## Narzędzia (karta: Zysk i log → „🧰 Narzędzia”)
- **Co EMS zrobił za Ciebie:** miesięczne liczniki (zabezpieczenia, korekty planu, sprzedaże i inne) zliczane na bieżąco z dziennika decyzji, więc nie giną po 300 wpisach. Nowy `deeds.py`.
- **Porady do ustawień** (`adviser.py`): rezerwa baterii, której przez 14 dób nigdy nie użyto; pojemność w ustawieniach wyraźnie różna od wyliczonej z cykli; cena baterii równa 0 (plan nie wlicza zużycia cykli). Tylko sugestie, niczego nie zmieniają.
- **Test zaniku sieci** (usługa `grid_outage_test`, tylko odczyt): ile godzin bateria utrzyma dom przy obecnym poborze, bez największego odbiornika, tylko z podstawą domu i przy pełnej baterii. Niczego nie odcina.
- **Ocena opłacalności rozbudowy** (usługa `expand_estimate`): zysk roczny i zwrot z dołożenia baterii albo paneli, z Twoich danych z ostatnich dób (domyślnie 60) i średnich cen zakupu i sprzedaży. Wynik orientacyjny, sezon wpływa na rezultat.
- **Kalendarz drogich dni** (30 dób, średnia cena zakupu; czerwone ≥ 125% mediany, zielone ≤ 80%) i **mapa cieplna cen** (14 dób × 24 godziny).
- **Pierwszy słoneczny dzień:** powiadomienie `sunny_day` wieczorem, gdy po kilku pochmurnych dobach prognoza PV na jutro jest wyraźnie wysoka. Raz na dobę, w skrzynce (priorytet 3).
- Nowe stany: `deeds` w zapisie stanu (zabezpieczone przez `state_guard`).
- Testy: `test_summtable.py`, `test_billing.py`, `test_tools_pure.py`, `test_tools_runtime.py`, `bill_ui_test.js`, `tools_ui_test.js`.

## Wcześniej w tym wydaniu (po 0.9.5.6)
## Utwardzenie po audycie (ataki, awarie, złe zapisy)
- **Usługi zapisujące wymagają administratora.** `apply_schedule_times` (zapis godzin sterujących falownikiem), `auto_apply_now`, `undo_auto_apply`, `test_schedule` i odrzucanie propozycji (`inbox_action` z akcją `reject`) odrzucają zwykłych użytkowników HA. Automatyzacje i skrypty działają jak dotąd. Odczyty, wymuszenie planu na zakładce Zysk i oznaczanie powiadomień jako przeczytanych zostają dla wszystkich.
- **Uszkodzony zapis stanu nie zatrzymuje już startu i nie wyłącza funkcji po cichu.** Nowy `state_guard`: przy wczytaniu znane pola o złym typie wracają do wartości domyślnych, a wpis w dzienniku („Naprawiono uszkodzony zapis stanu”) wymienia pola. Wcześniej śmieci w `battery_sign_votes` przerywały start integracji, a zły typ w innych polach powodował wyjątek w każdym ticku (m.in. harmonogram i nadpisania przestawały działać). Test na 600 uszkodzonych wariantach zapisu: 0 awarii startu i 0 błędów ticka (przedtem 50 awarii startu i dziesiątki błędów).
- **Autotest i kreator wykrywają kolizję okien:** ładowanie z sieci nakładające się na sprzedaż z baterii (również przez północ) to błąd z godzinami obu okien; wyłączenie wszystkich blokad sprzedaży po imporcie (wartości 0) to ostrzeżenie.
- **Walidacja usług:** `monthly_report` z nieskończonym/NaN rokiem i `settings_log_get` ze złym `limit` dają czytelny błąd albo wartość domyślną zamiast surowego wyjątku. `analysis_set` odrzuca absurdalne ceny i nakłady (powyżej 20 zł/kWh, 5 mln zł, ujemne, nieskończone).
- Uwaga: godzina 00:00 w oknach nadal oznacza „nieustawione” (świadoma konwencja); okno ustaw na 00:01 albo później.
- Testy: `test_hardening.py` (52 kontrole), rozszerzony `test_stage2.py`.

- **Ceny zakupu na jutro: karta mówi, dlaczego „Jutro” jest puste.** Przy taryfie dynamicznej (Pstryk) kolumna „Jutro” zostawała samymi „--” bez wyjaśnienia. Na prawdziwych atrybutach `sensor.pstryk_current_buy_price` widać przyczynę: „All prices” zawiera tylko dzisiejsze 24 godziny (`Price count: 24`), choć integracja ma już ceny na jutro (`Tomorrow prices available: true`, `MQTT price count: 48`) — jutro wystawia dopiero opcjonalny sensor JSON. Teraz pod tabelą zakupu pojawia się objaśnienie: ⏳ *jeszcze niepublikowane* (integracja sama zgłasza brak jutra albo jest przed godz. 13; tabela i plan uzupełnią się same), ℹ️ *integracja ma jutro, ale encja wystawia tylko dziś* (z instrukcją: w opcjach integracji Pstryk włącz „Włącz sensory JSON z cenami” — pojawi się `sensor.pstryk_json_buy` z `prices_tomorrow`, a EMS użyje go sam) albo ℹ️ *brak po godzinach publikacji, przyczyny nie widać* (z listą atrybutów, które EMS widzi w encji). Gdy jutro jest, objaśnienia nie ma.
- **Czytnik cen zakupu szuka jutra we wszystkich encjach `sensor.pstryk*`** (poza sprzedażowymi), a nie tylko w trzech znanych nazwach — nazwy zależą od wersji integracji i od włączonych sensorów. Encje sprzedaży Pstryka nadal nigdy nie stają się cenami zakupu.
- **Raport do zgłoszenia ma nową sekcję „Źródła cen”:** encje sprawdzone przez czytniki zakupu i sprzedaży, atrybuty z listami cen (np. `All prices[24]`), źródło użyte dla dziś i jutra oraz stan cen na jutro. Autotest („Taryfa”) dopisuje wyjaśnienie, gdy jutro nie dochodzi mimo godzin publikacji (status bez zmian).
- Plan sam przelicza się, gdy tylko ceny na jutro się pojawią (odczyt reaguje na każdą zmianę encji); do tego czasu na jutro obowiązują okna z konfiguracji.
- Testy: `test_buy_tomorrow.py` (35 kontroli, w tym prawdziwe atrybuty z obu instalacji), rozszerzony `pricetable_test.js` (objaśnienia, brak wstrzykiwania HTML, wąska karta).

## Nowości (po 0.9.5.6)

### Co dziś nie działa — jedna lista na głównym ekranie
- **Baner statusu zbiera wszystkie braki i usterki w jedną rozwijaną listę „🩺 Co dziś nie działa”** (nowy `issues.py`): brak cen RCE na dziś/jutro (z liczbą godzin), brak cen zakupu (taryfa dynamiczna) i informacja, że ceny na jutro jeszcze nie wyszły, brak prognozy PV na dziś/jutro, plan z błędem albo nieodświeżany od ponad 45 min, wyłączony zapis do falownika, kolizja okien ładowania i sprzedaży, niedostępny przełącznik urządzenia, alarm falownika, tryb próbny marki i informacja o naprawionych plikach. Każda pozycja ma poziom (błąd / ostrzeżenie / info), opis i podpowiedź, co zrobić; lista pokazuje też, od kiedy problem trwa. Kontrole są niezależne — wyjątek w jednej nie zasłania pozostałych.
- Ta sama lista jest w sensorze `monitor_status` (atrybut `issues`, poza bazą rekordera) i w raporcie do zgłoszenia (sekcja „Co dziś nie działa”). Nic nie wysyła powiadomień — to widok „stan na teraz” (powiadomienia nadal obsługuje monitor).

### Odporność plików zapisu (księga zysków, statystyki, taryfa, prognoza zużycia, urządzenia)
- **Uszkodzony albo zmieniony ręcznie plik w `.storage` nie zatrzymuje już startu ani nie zatruwa sum.** Nowy `store_guard.py`: zły kształt wpisu, klucz niebędący datą, wartość „nan”/„inf” albo liczba spoza rozsądnego zakresu są pomijane pojedynczo (reszta pliku zostaje). Wcześniej jedno „nan” w księdze zysków psuło wszystkie późniejsze bilanse.
- **Co naprawiono, jest widoczne:** kopia oryginału trafia do `.storage/<klucz>_backup`, w dzienniku pojawia się wpis z listą napraw, jest jedno powiadomienie „Naprawiono uszkodzone dane” (rodzaj `data_repair`, ważne) i pozycja w liście „Co dziś nie działa”.
- Dotyczy: dziennika decyzji, księgi zysków, statystyk baterii (w tym pomiarów pojemności), nauczonych cen taryfy, historii zużycia i prognoz, urządzeń, statystyk prognoz PV i magazynu diagnostyki.

### Urządzenia: ujemne ceny, najtańsze godziny z przerwami, „gotowe do godziny”
- **Nowy tryb „ujemna cena zakupu”:** urządzenie włącza się, gdy energia z sieci kosztuje mniej niż próg (domyślnie 0 zł/kWh, do ustawienia od −5 do 5) — czyli gdy dostawca dopłaca za pobór. Działa też jako dodatkowa flaga przy innych trybach. Cena zakupu ze znakiem (`buy_price_signed`) nie jest już odrzucana jak zwykła cena.
- **Najtańsze godziny „z przerwami”:** przy ładowaniu auta, bojlerze itp. można pozwolić na kilka osobnych okien zamiast jednego ciągłego (np. 4 najtańsze godziny z całej doby). Sterownik nadal pilnuje minimalnego czasu między przełączeniami, więc przekaźnik nie klika.
- **„Gotowe do godziny”:** pole `ctl_ready_h` (0–23) — okno godzin dobierane jest tak, żeby urządzenie skończyło do wskazanej godziny (np. auto naładowane na 7:00); tylko godziny od teraz do terminu, bez wracania do godzin, które już minęły.
- Karta (Urządzenia → edycja): lista trybów z „ujemna cena zakupu”, pola „Gotowe do godziny”, „Próg ujemnej ceny” i przełączniki „z przerwami” oraz „reaguj na ujemną cenę”.

### Ocena planu po dobie
- **Po północy EMS ocenia wczorajszy plan** (nowy `review.py`): porównuje to, co plan zakładał rano, z tym, co się stało — prognozę PV, prognozę zużycia, poziom baterii (średnia różnica SOC w pp) i sprzedaż z baterii (ile z planu wyeksportowano). Każda pozycja dostaje poziom (ok / uwaga / zły), dzień — werdykt „trafny / częściowo trafny / chybiony” i wynik 0–100.
- **Mówi, co zawiodło najbardziej i jaki to miało skutek** („Słońca było o 10 kWh mniej, niż zakładał plan — bateria miała mniej energii…”). Produkcja PV ucięta przez pełną baterię nie jest liczona jako błąd prognozy.
- Karta: Zysk i log → Trafność prognoz → „📋 Ocena planu po dobie” (podsumowanie ostatnich dób, najczęstszy winowajca, rozwijane dni). Jedno zdanie oceny wpada też do podsumowania dnia i dziennika decyzji; ostatnie oceny są w atrybucie `reviews` czujnika trafności i w usłudze `insights_get`. Przechowywane 30 dni, uszkodzone wpisy są pomijane.

### Profile pracy: zima / lato / urlop / burza jednym kliknięciem
- **Nowy kafelek „🎛 Profile pracy” (zakładka EMS):** gotowe zestawy zwykłych ustawień EMS. Zima (większa rezerwa, ostrożniejsza prognoza PV, ładowanie z sieci), Lato (bez dodatkowej ostrożności, mniejsza rezerwa), Urlop (tryb urlopowy, sprzedaż z baterii, powiadomienia włączone), Burza (tryb burzowy, wygasa sam).
- **Najpierw podgląd, potem zmiana:** kliknięcie profilu pokazuje tabelę „teraz → po profilu”, ustawienia już zgodne („bez zmian”) i brakujące encje (pominięte). Zastosowanie robi odczyt zwrotny każdej wartości.
- **Powrót jednym kliknięciem:** EMS zapamiętuje poprzednie wartości. Ustawienia, które po profilu zmienisz ręcznie, zostają, jak są. Zmiana profilu najpierw cofa poprzedni. Gdy ręcznie zmienisz ustawienie z profilu (albo tryb burzowy wygaśnie), profil uznaje się za zakończony, a powrót nadal jest możliwy.
- Usługi: `profiles_get` (odczyt), `profile_apply` i `profile_revert` (administrator). Profil nie rusza godzin, prądów ani mocy falownika.

### Profile: własne i z datami (urlop „od–do”)
- **Własne profile:** w kafelku „🎛 Profile pracy” przycisk „Zapisz obecne ustawienia jako profil” (nazwa i ikona, do 8 własnych). Zapisuje zwykłe ustawienia EMS — nigdy godzin, prądów, mocy falownika ani **zabezpieczeń** (blokada arbitrażu, zakaz sprzedaży po imporcie, dzienny limit importu): tych profil nie ruszy, nawet gdyby ktoś je do niego wpisał. Własny profil można usunąć.
- **Profil z kalendarza:** „od dnia – do dnia” przy dowolnym profilu (np. Urlop 3–10 maja). W dniu startu EMS włącza profil, po ostatnim dniu cofa go i **wraca do profilu, który działał wcześniej**. Po restarcie HA nadrabia spóźniony start; plan, który już minął, jest odrzucany z ostrzeżeniem. Powiadomienie „Profil z kalendarza: start i koniec” (domyślnie włączone, także na telefon).
- Usługi (administrator): `profile_save`, `profile_delete`, `profile_schedule`, `profile_schedule_clear`.

### Ocena planu: dokładny powód, trend, „dlaczego nie sprzedał”
- **„Dlaczego nie sprzedał”:** gdy ocena wykazuje słabą sprzedaż, zamiast ogólnej listy możliwych przyczyn podaje tę, która naprawdę zadziałała — blokada po imporcie z sieci, blokada arbitrażu, SOC poniżej progu, cena poniżej marży albo wyłączone okno (z dziennika decyzji z tej doby).
- **Linia tygodniowa w raporcie:** „plan trafny w 5 z 7 dni, najczęściej zawodziła prognoza PV” — trend zamiast pojedynczego dnia.
- **Autokorekta ostrożności prognozy PV (propozycja):** gdy z ostatnich dób wynika, że prognoza PV jest stale zawyżona (albo wyraźnie zaniżona), w „Zysk i log → Trafność prognoz” pojawia się propozycja zmiany ostrożności („z 20% do 40%”). Nic nie zmienia się samo — zatwierdzasz jednym kliknięciem i jednym kliknięciem cofasz (cofnięcie odmawia, jeśli wartość zmieniłeś już ręcznie). Docelową ostrożność liczy z błędu prognozy, więc nie narasta w kółko; po zmianie ma 3 doby spokoju, „Nie teraz” ucisza na 7 dni, nie proponuje więcej niż 70%. Aktywny profil podąża za zmianą (nie kończy się „fałszywie”). Powiadomienie „Propozycja: ostrożność prognozy PV” (priorytet informacyjny, raz na tydzień).

### Bezpieczeństwo: dowód zakazu arbitrażu
- **Dzienny dowód „nie sprzedajemy prądu z sieci”** (`arbproof.py`, zakładka „Zysk i log”): dla każdej doby trzy liczby — z sieci do baterii, z baterii do sieci i ile z tego mogło pochodzić z sieci (górna granica; ma być 0). Tabela z ostatnich 7 dób; w raporcie tygodniowym jedna linia z werdyktem. Opiera się na istniejącym liczniku energii z sieci w baterii, nic nie zmienia w sterowaniu.

### Prognoza PV: zapasowa, gdy brak Solcast / Forecast.Solar
- **Zamiast „słońca nie będzie” — typowy dzień z ostatnich dób** (`pvfallback.py`): mediana godzinowa z do 5 ostatnich pełnych dób (co najmniej 2, nie starszych niż 10 dni) razy współczynnik ostrożności. Plan nie ładuje już z sieci „na zapas” tylko dlatego, że nie ma prognozy. Przełącznik „Zapasowa prognoza PV z ostatnich dni” (domyślnie włączony). Karta i lista „co dziś nie działa” oznaczają to wprost jako szacunek, nie prognozę.

### Urządzenia: warunek uruchomienia i wykrywanie nocnego poboru
- **Warunek uruchomienia urządzenia:** „działaj tylko, gdy encja X ma stan …” (np. auto podłączone, ktoś w domu, bojler poniżej progu). Pola `ctl_cond_eid` i `ctl_cond_states` (lista stanów po przecinku, domyślnie „on”). Gdy warunek nie jest spełniony, urządzenie się nie włącza, a karta pokazuje dlaczego; brak encji warunku traktowany jest jak niespełniony (bezpieczniej).
- **Nocny pobór wyższy niż zwykle:** rano EMS porównuje średnią moc domu w godz. 1:00–5:00 z medianą ostatnich nocy (min. 4 noce historii; różnica musi być wyraźna procentowo i w watach — dom z 80 W zamiast 50 W nic nie zgłasza). Powiadomienie „Nocny pobór wyższy niż zwykle”, raz na dobę.

### Bateria: „na ile godzin starczy” i plan na jutro
- **Kafelek „Na ile godzin starczy baterii”** na głównym ekranie: energia nad progiem odcięcia falownika ÷ bieżący, wygładzony (5 min) pobór domu — szacunek na najgorszy przypadek, bez PV. Kolor: zielony / pomarańczowy / czerwony. Po zaniku sieci powiadomienie zawiera ten czas i wskazuje największe odbiorniki do wyłączenia.
- **Powiadomienie „Plan na jutro”** (ok. 16:30, po opublikowaniu cen; raz na dobę; domyślnie tylko w skrzynce z dzwonkiem, bez telefonu): jedno–dwa zdania — kiedy ładowanie z sieci, kiedy sprzedaż z baterii (kWh i zysk), ile PV jest prognozowane. Gdy plan niczego nie przewiduje, mówi to wprost. Przy błędzie planu ponawia co 10 minut do 23:00.

### Ceny zakupu na jutro: szacunek (tylko podgląd)
- **Kolumna „Jutro szac.”:** przy taryfie dynamicznej, zanim operator opublikuje ceny na jutro (zwykle 12–14), karta pokazuje szacunek kształtu cen — mediana tej samej godziny z ostatnich dób (dni robocze i weekendy osobno, gdy jest ich dość; min. 3 doby), z tyldą „~” i podpisem „nie ceny z rynku”. **Planer go nie widzi** (osobny atrybut `prices_buy_tomorrow_est`, poza `buy_hourly_for`), a po publikacji prawdziwych cen szacunek znika.

### Narzędzie poza integracją: zbiorczy status instalacji (`tools/fleet_status.py`)
- Samodzielny skrypt (tylko biblioteka standardowa), uruchamiany u Ciebie, nie w Home Assistancie. Odpytuje kolejne instalacje (Twoją i znajomych, przez Tailscale lub sieć prywatną) o dwa czujniki — `sensor.bms_monitor_status` i `sensor.bms_forecast_accuracy` — i pokazuje na jednej liście lub stronie HTML: status 🟢🔵🟠🔴⚫, listę „co dziś nie działa”, alarmy i werdykt ostatniej oceny planu. Tylko zapytania GET.
- Użycie: `python3 tools/fleet_status.py fleet.json [--html strona.html | --json]`; `fleet.json` to lista `{name, url, token}`. **Uwaga o tokenie:** długoterminowy token Home Assistanta nie jest „tylko do odczytu” — ma uprawnienia konta; dla znajomego załóż osobne konto bez uprawnień administratora, plik trzymaj z prawami `chmod 600` (skrypt ostrzega) i łącz się tylko przez sieć prywatną. Cudze dane trafiają do HTML przez escape, tokeny nie pojawiają się w żadnym komunikacie. Wymaga zgody znajomego i jego tokenu; nie zastępuje wstrzymanego planu „Instalacje” (Cloudflare) dla instalacji za routerem bez Tailscale.

### Testy
- Nowe: `test_storeguard.py` (60), `test_devctl_price.py` (48), `test_issues.py` (33), `test_review.py` (79), `test_profiles.py` (79), `profiles_ui_test.js`; `test_review_why.py`, `test_arbproof.py`, `test_pvfallback.py`, `test_devctl_cond.py`, `test_nightdraw.py`, `test_autonomy.py`, `test_tomorrowplan.py` (35), `test_pvcaution.py` (79), `test_profiles_custom.py` (119), `test_buyestimate.py` (38), `test_fleet_status.py` (65), `pvfallback_ui_test.js`, `autonomy_ui_test.js`, `pvcaution_ui_test.js`, `profiles_custom_ui_test.js`, `buyestimate_ui_test.js`; rozszerzone `v085_ui_test.js` (ocena planu), `extras2_test.js` (lista „co dziś nie działa”).

# EMS komp-dec — zmiany w 0.9.5.6 (z 0.9.5.5)

- **Zysk → „Symulacja roczna i zwrot z inwestycji”: tabela mieści się na telefonie.** Miała sztywne minimum 380 px, więc na wąskiej karcie kolumna „Rocznie” była ucięta (trzeba było przewijać w bok). Teraz nazwa scenariusza zawija się do kilku wierszy, kwoty są w pełnych złotych (z odstępem tysięcy), a tabela zawsze mieści się w karcie (sprawdzone od 320 do 390 px we wszystkich sześciu stylach).
- **Chipy z oszczędnościami** pisały „~−2513,89 zł” (tylda i minus obok siebie) i zawsze były zielone, nawet przy wartości ujemnej. Teraz jest „≈ −2 514 zł / rok”, a ujemna wartość jest żółta, nie zielona.
- **Ostrzeżenie, gdy „Samo PV” wychodzi drożej niż „Bez PV”.** To nie może się zdarzyć przy dodatnich cenach, więc panel pisze wprost, że w danych są godziny z ujemną ceną (zakupu lub sprzedaży) albo błędne ceny, i że wynik roczny jest wtedy niewiarygodny — zamiast prezentować „PV oszczędza −2513 zł”.
- Nowy test `sim_table_test.js` (dane z prawdziwego zrzutu, 6 styli × 320/360/390 px).
- **Naprawa: auto-stosowanie nie stosowało okien ładowania nocnego, które przechodzą przez północ.** Zabezpieczenie „maks. przesunięcie godzin” liczyło różnicę godzin na prostej: zmiana startu z 23:00 na 01:00 wychodziła jako „22 h”, a z 01:00 na 19:00 jako „18 h”, choć naprawdę to 2 h i 6 h. Suwak limitu kończy się na 12 h, więc takie okno nie miało szans przejść i propozycja wisiała w „Do decyzji” (widać to w powiadomieniu o propozycji jako „przesunięcie 18.0 h > limit 4 h”). Teraz przesunięcie liczy się krótszą drogą przez północ.
- **Okno ładowania WYMAGANE przez plan** (bateria nie wystarczy do rana; w „Do decyzji” z plakietką „WYMAGANE”) nie podlega już limitowi przesunięcia. To zabezpieczenie, nie decyzja zarobkowa, a jego start wynika z potrzebnej energii i potrafi się zmienić o kilka godzin z dnia na dzień — limit blokował je dokładnie wtedy, gdy było potrzebne. Pozostałe zabezpieczenia działają jak dotąd (trwa ładowanie lub sprzedaż, niska pewność, odrzucone propozycje, spójność pary START/STOP, tryb „tylko podgląd”). Okna „zarobkowe” (np. sprzedaż z baterii) nadal pilnuje limit.
- Nowy test `test_autoapply_shift.py` (odległość przez północ, zrzut „01:00 → 19:00, STOP 03:00”, ścieżka na żywo).
- **„Do decyzji” pokazuje, dlaczego auto-stosowanie nie zadziałało.** Gdy auto-stosowanie jest włączone, a propozycja i tak wisi, karta ma pod godzinami plakietkę „🤖 Auto-stosowanie: …” z konkretnym powodem: przesunięcie ponad limit (z podpowiedzią, którą wartość zmienić), trwająca sprzedaż lub ładowanie, niska pewność, niespójna para START/STOP, tryb „tylko podgląd”, nieudany zapis do falownika, a w ścieżce „na żywo” także „czekam, aż propozycja utrzyma się 30 min”, „poprzednia zmiana była mniej niż godzinę temu” i „okno zaczyna się za mniej niż 10 min”. Wcześniej powód był tylko w dzienniku i w powiadomieniu o propozycji, więc wyglądało to jak „nie działa” bez żadnej wskazówki. Powód dotyczy konkretnej proponowanej godziny — gdy plan zaproponuje inną, stary komunikat znika; po zastosowaniu też. Dane są w atrybucie `auto_skip` czujnika stanu monitora.
- **Ustawienia (Diagnostyka) bez hasła** — na prośbę właściciela hasło jest wyłączone. Zakładka nadal jest widoczna tylko dla administratorów Home Assistant; znika też pasek „tryb instalatora aktywny · wygasa za”. Kod bramki z hasłem został za przełącznikiem `DG_REQUIRE_PW` w `bms-diag.js` (ustawienie `true` ją przywraca).
- **Ustawienia na komputerze: widać wszystkie sekcje.** Pasek sekcji był jednym przewijanym rzędem bez paska przewijania, więc myszą nie dało się dojść do ostatnich pięciu z trzynastu (Powiadomienia, Kopie i profile, Dziennik zmian, Wygląd, Zaawansowane). Teraz pasek zawija się do kilku wierszy. Na telefonie zostaje jeden rząd przewijany palcem, z zanikiem przy prawej krawędzi jako podpowiedzią, a po wyborze sekcji z końca listy pasek zostaje przewinięty tak, żeby ją było widać (wcześniej wracał na początek).
- Nowe testy: `diag_nopw_test.js` (bez hasła, wszystkie sekcje widoczne, telefon, powrót bramki), `inbox_autoskip_test.js` (powód w karcie „Do decyzji”), rozszerzony `test_autoapply_shift.py`.

- **Autotest: grupa „Auto-stosowanie” i historia prób.** Nowa grupa sprawdza, czy auto-stosowanie jest włączone i nie jest w trybie „tylko podgląd”, czy coś czeka na zastosowanie i z jakiego powodu (limit przesunięcia, trwająca sprzedaż, czekanie na stabilność), a także czy przy włączonym auto-stosowaniu nie wisi ładowanie nocne wymagane przez plan. Pod spodem jest historia ostatnich 20 prób (kiedy, skąd: na żywo / codzienna propozycja / ręcznie, co zastosowano albo dlaczego nie); trafia też do raportu do skopiowania. Ma pomóc ustalić, czemu na danej instalacji auto-stosowanie nie działa.
- **Straż poranka.** Gdy plan wymaga nocnego ładowania z sieci (bateria nie wystarczy do rana), a okno ładowania nie jest ustawione na właściwe godziny, EMS wysyła powiadomienie około 2 godziny przed startem okna (raz na okno, z podpowiedzią, co zrobić; przy włączonym auto-stosowaniu z informacją, że spróbuje je ustawić sam). Powiadomienie „Straż poranka” jest w katalogu powiadomień (Ceny i plan) i można je wyłączyć.
- **Ujemne ceny w symulacji rocznej.** Zakładka Zysk liczy godziny z ujemną ceną sprzedaży i zakupu (godziny, kWh, dopłata do eksportu, przychód z poboru, przeliczenie na rok) z godzinowych danych z ostatnich dni. Ostrzeżenie „Samo PV drożej niż Bez PV” wskazuje teraz konkretną przyczynę: ujemne ceny albo (gdy ich nie ma) błędne ceny w danych. Gdy EMS sprzedawał po ujemnej cenie, a „Reakcja na niskie/ujemne ceny RCE” jest wyłączona, panel podpowiada jej włączenie; sama opcja już istniała, więc nie dodano drugiej.
- **Raport do zgłoszenia jednym kliknięciem.** Ustawienia, Autotest, „📨 Raport do zgłoszenia” (nowa usługa `bms_komp_dec.diagnostic_report`, tylko administrator, tylko odczyt): wersja, ustawienia EMS, plan z propozycjami, auto-stosowanie (powody i historia), autotest, ostatnie 100 wpisów dziennika. Kopiuje się do schowka (także przy HA otwartym przez http, gdzie schowek przeglądarki nie działa), można go pobrać jako .txt. Adresy IP, numery seryjne, e-maile, usługa powiadomień i hasło są zamazane, a gotowy tekst dodatkowo przechodzi przez filtr.
- **Autoodczyt powiadomień (mniej spamu, nic nie ucieka).** Skrzynka pod dzwonkiem czyta się sama: informacje (info/ok) stają się „przeczytane” po zamknięciu okna albo po 6 godzinach (i znikają z powiadomień HA), powtórka tego samego komunikatu (z innymi liczbami, np. „Bateria 12%” i „Bateria 9%”) zastępuje starszy, a ostrzeżenie przestaje być nieprzeczytane, gdy sytuacja minie (np. SOC wrócił). **Błędy i nieodhaczone ostrzeżenia nigdy nie czytają się same.** Przy odczytanych automatycznie wpisach widać powód („odczytane automatycznie: po 6 h”). Okno „Do decyzji” wyskakuje samo już tylko przy propozycji, ostrzeżeniu lub błędzie, a nie przy każdej informacji. Wyłączysz to w Ustawieniach, Powiadomienia, „Co ma Ci przerywać dzień”.
- **Poziom powiadomień na telefon: wszystkie / ważne i krytyczne / tylko krytyczne.** Każdy rodzaj ma ważność (krytyczne: bateria, falownik, zabezpieczenia, zagrożony plan, straż poranka; ważne: braki danych, zmiany harmonogramu, podsumowania, ujemne ceny jutro; info: cykle urządzeń, podpowiedzi, ceny „do wiadomości”), widoczną w konfiguratorze. **Domyślny poziom to „ważne i krytyczne”**, więc informacje (np. koniec cyklu pralki, wysoka cena jutro) nie przychodzą już na telefon ani do powiadomień HA, ale zawsze są w dzwonku. Żeby było jak dotąd, wybierz „wszystkie”. Wiadomość testowa omija poziom.
- Nowe testy: `test_morning_guard.py`, `test_negprice.py`, `test_report.py`, `diag_autohist_test.js`, `negprice_ui_test.js`, `diag_report_test.js`; rozszerzone `test_autoapply_shift.py`, `test_selftest.py` i `test_notify.py`; `test_notify_levels.py` i `notify_levels_ui_test.js` (poziom na telefon, autoodczyt, dzwonek).

# EMS komp-dec — zmiany w 0.9.5.5 (z 0.9.5.4)

- **Wszystkie style pokazują na ekranie głównym te same dane.** Wcześniej Material 3, Szkło, Matryca, Przestrzeń i Komfort gubiły część informacji, które miał styl klasyczny, a klasyczny nie miał „Zysku dziś”. Teraz każdy styl pokazuje: „Do rezerwy”, „Przy tym tempie” (także gdy bateria stoi — wtedy liczone z bieżącego zużycia domu), „Straty falownika (szac.)”, dzienne kWh przy PV, domu, sieci i baterii oraz „Zysk dziś”; styl klasyczny dostał „Zysk dziś”. Gdy integracja nie podaje pojemności baterii, pole do jej wpisania jest teraz w każdym stylu. Kliknięcie węzła (PV, dom, sieć, bateria) otwiera mini wykres 24 h we wszystkich stylach, nie tylko w klasycznym. Style różnią się już tylko wyglądem.
- **Liczby z przecinkiem dziesiętnym na całym ekranie głównym** (dzienne kWh, wskaźniki, „Plan dnia”, ceny na pasku u góry) — wcześniej część miała kropkę („12.4 kWh”), a część przecinek.
- **Material 3: moc sieci poniżej 20 W** pokazywała „sieć 0 W”; teraz pokazuje rzeczywistą wartość (jak pozostałe style).
- **Brak czujnika „EMS Bilans dziś”** nie pokazuje już „+0,00 zł” (w stylach i w trybie prostym) — jest „—”.
- Kafelek „Kupno” w stylach usunięty — powielał pasek cen u góry (kupno i sprzedaż).
- **„Ostatnie 14 dni: rzeczywiste vs prognoza” jest domyślnie zwinięte** (czternaście wierszy zajmowało pół ekranu); rozwiniesz je kliknięciem w nagłówek.
- Nowy test pilnujący zgodności danych między stylami.
- **Kafelki można przenosić na inne zakładki.** W trybie edycji układu (🎨 → „Edytuj układ na panelu”) każdy kafelek ma listę „⇄ Przenieś…” z pozostałymi zakładkami (Główny, Plan, EMS, Zysk i log); to samo jest w Ustawienia → Wygląd → Układ panelu. Przeniesiony kafelek ląduje na końcu zakładki docelowej, ma dopisek „z: …” i działa jak na swojej zakładce: schemat przepływu mocy rysuje się i animuje, wykresy mają właściwą szerokość, kafelki Zysku i logu odświeżają się razem z danymi, a sekcje EMS dalej się zwijają. „↺ Ta zakładka”, „Przywróć tę zakładkę” i „Przywróć domyślny” cofają także przeniesienia (kafelki wracają na swoje miejsca). Pusta zakładka (wszystkie kafelki przeniesione) podpowiada, jak przenieść kafelki z powrotem. Pogoda zostaje stałym kafelkiem na górze każdej zakładki. W trybie prostym przeniesienia są ignorowane, po jego wyłączeniu wracają.
- **Styl, motyw i układ zapisują się na koncie użytkownika Home Assistant**, a nie tylko w przeglądarce — ten sam wygląd na każdym urządzeniu, osobny dla każdego domownika (dane użytkownika HA, działa także dla kont bez uprawnień administratora). Przeglądarka trzyma kopię na szybki start; wygrywa nowszy zapis; zmiany z innego urządzenia panel pobiera po wejściu na stronę i po powrocie do karty. Pierwszy kontakt po aktualizacji wysyła na konto dotychczasowe ustawienia z tej przeglądarki. Użytkownik, który loguje się w przeglądarce innej osoby, dostaje własny wygląd, a nie cudzy. Mała karta `bms-mini-card` bierze z konta styl i motyw. Gdy konto jest niedostępne (stary HA, błąd połączenia) wygląd działa lokalnie, a okno 🎨 mówi, że zapis jest tylko w tej przeglądarce.
- Nowe testy: przenoszenie kafelków (`tile_move_test.js`) i zapis wyglądu na koncie użytkownika (`prefs_sync_test.js`).
- **Nagłówek mieści się na wąskich telefonach.** Przy 360 px (a zwłaszcza 320 px) przyciski 🎨 / 🔔 / motyw wystawały poza ekran, a w stylu Komfort (logo 44 px) także na 390 px. Teraz logo i przyciski są odpowiednio mniejsze na wąskich ekranach i nagłówek zawsze mieści się w jednym wierszu, we wszystkich sześciu stylach (390 px w stylach klasycznym, Material 3 i Szkło wygląda jak dotąd). Nowy test `header_narrow_test.js` (6 stylów × 320 / 360 / 375 / 390 px).
- Losowy test układu panelu (`layout_fuzz_test.js`): serie przypadkowych przeniesień, ukryć, zmian kolejności i przywróceń z kontrolą, że każdy kafelek jest dokładnie raz, a DOM zgadza się z zapisem. Przegląd przed wydaniem nie znalazł w układzie ani w zapisie wyglądu na koncie żadnego błędu.
- **Urządzenia na ekranie głównym.** Przy węźle „dom” na schemacie przepływu mocy pojawiają się małe ikony urządzeń — **tylko tych, które już dodałeś w zakładce „Urządzenia”** (nic nie dodano → nic się nie zmienia). Na ikonie widać symbol urządzenia i moc w watach; pracujące mają zielony obrys i animowaną kreskę, pozostałe są wyszarzone. Po dotknięciu (albo najechaniu) pokazuje się okienko z tymi samymi danymi, co kafelek w zakładce „Urządzenia”: nazwa, moc, „pracuje”, dziś kWh i zł oraz pokój; przycisk „Wszystkie urządzenia →” otwiera zakładkę. Na schemacie mieszczą się 4 miejsca — przy większej liczbie urządzeń są 3 (najpierw pracujące, potem o największym dzisiejszym zużyciu) i węzeł „+N”, którego okienko wylicza resztę. Działa we wszystkich sześciu stylach (klasyczny, Material 3, Szkło, Matryca, Przestrzeń, Komfort — w Material 3 jako pigułki), z tym samym zestawem danych.
- Nowy test urządzeń na ekranie głównym (`device_nodes_test.js`: brak urządzeń, 3 / 4 / 6 urządzeń, okienko, zmiana na żywo, usunięcie, znaki specjalne, brak nakładania tekstów na telefonie i szerokim ekranie) oraz blok w teście zgodności stylów.

# EMS komp-dec — zmiany w 0.9.5.4 (z 0.9.5.3)

- **Układ panelu: własna kolejność i ukrywanie kafelków.** Nowy przycisk 🎨 w nagłówku (dostępny dla każdego użytkownika — bez uprawnień administratora i bez hasła) otwiera okno „Wygląd": styl, motyw i układ. „Edytuj układ na panelu" włącza tryb edycji: na każdym kafelku Główny / Plan / EMS / Zysk i log (i na pasku pogody) pojawiają się ⠿ (przeciąganie), ↑ ↓ oraz „Ukryj". Ukryty kafelek zostaje na miejscu jako szary pasek z „Pokaż", więc nic się nie gubi; w trybie edycji zawartość kafelków jest nieklikalna, żeby nic nie przełączyć przez pomyłkę. Układ zapisuje się w tej przeglądarce — każdy użytkownik i urządzenie ma własny, więc nie wpływa na innych domowników. „Przywróć domyślny" cofa zmiany; gdy ukryjesz wszystko na zakładce, panel podpowiada, gdzie to przywrócić. Ukrycie kafelka niczego nie wyłącza w EMS — tylko go nie pokazuje; alerty (cena, próg falownika, status, „dlaczego") nie są kafelkami i zawsze zostają widoczne. Ta sama lista z przyciskami jest też w Ustawienia → Wygląd. Domyślny układ jest taki sam jak dotąd.
- **Tabela „Plan godzina po godzinie" mieści się na telefonie.** Wcześniej wąski ekran ucinał kolumny Dom, SOC i Koszt (trzeba było przewijać w bok). Teraz na telefonie każda godzina to dwa wiersze: godzina, akcja i koszt oraz niżej Kup / Sprz / PV / Dom / SOC. Na szerokim ekranie tabela wygląda jak dotąd.
- **„Co EMS planuje na najbliższe 24 h".** Nad tabelą planu pojawił się opis planu: kiedy EMS planuje ładować z sieci, z PV i sprzedawać z baterii (z godzinami i czasem trwania), najniższy i końcowy SOC oraz szacunkowy koszt / przychód z poborem i oddaniem energii. To szacunek z prognoz — EMS przelicza plan na bieżąco.
- **Nowa mała karta `custom:bms-mini-card` do dashboardu HA.** Pierścień baterii, moce (PV, dom, sieć, bateria), pasek planu na 24 h (wysokość = planowany SOC, kolor = akcja) i ten sam opis „Co EMS planuje na najbliższe 24 h". Korzysta z wybranego stylu i motywu panelu, nie ładuje modułów, historii ani pogody. Opcje (YAML): `title`, `navigation_path` (klik otwiera wskazany widok, np. `/lovelace/ems`), `show_flow`, `show_strip`, `show_summary` (każda `false` chowa część karty). Karta jest w wyborze kart HA jako „Centrum Energii — mała karta".
- **Okna (powiadomienia, „Wygląd") są czytelne także w stylach Szkło i Przestrzeń** — dostały pełne tło pod półprzezroczystą kartą i rozmycie.
- **Zakładka „Diagnostyka" nazywa się teraz „Ustawienia"** (ustawienia panelu, wygląd, autotest, tryby, alarmy i narzędzia serwisowe). Dotychczasowa zakładka „Ustawienia" (sprzedaż, ładowanie, harmonogram) wraca do nazwy „EMS", żeby nie było dwóch zakładek o tej samej nazwie. Teksty podpowiedzi, powiadomień i autotestu odsyłają już do „Ustawień".
- **Z ekranu głównego zniknął wykres „rezerwa N% / rzeczywisty poziom baterii".** Zostają rachunek dnia i znaczniki aktywnych nadpisań; historia baterii jest w zakładce Plan („Historia poziomu baterii (7 dni)").
- **Tryb edycji układu: kafelek po ↑/↓ nie chowa się pod paskiem edycji** — panel sam przewija go w pole widzenia także w przeglądarkach, które ignorują `scroll-margin`.

# EMS komp-dec — zmiany w 0.9.5.3 (z 0.9.5.2)

- **Cztery nowe style wyglądu: „Szkło", „Matryca", „Przestrzeń" i „Komfort".** Diagnostyka → Wygląd (obok klasycznego i Material 3; klasyczny nadal jest domyślny, a każdy styl działa z motywem jasnym i ciemnym). To własne projekty, inspirowane znanymi kierunkami wizualnymi — nie kopie cudzych interfejsów, bez cudzych ikon, logo ani czcionek: **Szkło** (półprzezroczyste rozmyte karty na kolorowym tle, pływający szklany pasek zakładek), **Matryca** (czerń lub papier, kwadratowe „piksele" zamiast linii: pierścień baterii, wartości, pasek planu wg planowanego SOC i kropkowany przepływ; bursztynowy akcent), **Przestrzeń** (duże szklane okno na tle zmierzchu, a na szerokim ekranie pionowy pasek zakładek z boku, rozwijany po najechaniu) i **Komfort** (duży nagłówek, bardzo zaokrąglone płaskie karty, niebieski akcent, płaski dolny pasek). Ekran główny ma w nich własny układ: karta baterii z rezerwą i planowanym celem, schemat przepływu mocy, kafelki zysku / PV / ceny i pasek planu na 24 h; na szerokim ekranie karty układają się w dwie kolumny. W kartach Plan i Ustawienia style zmieniają kolory, zaokrąglenia i pasek zakładek (układ list zostaje). Schemat przepływu w nowych stylach nie ma jeszcze okienek szczegółów po kliknięciu węzła.

- **Nowy styl wyglądu „Material 3".** Diagnostyka → Wygląd: wybór między stylem klasycznym (domyślny) a Material Design 3. Ekran główny dostaje wtedy nowy układ: karta baterii z paskiem rezerwy i planowanego celu, schemat przepływu mocy z „pigułkami", kafelki (zysk dziś, PV, cena) i pasek planu na najbliższe 24 h z kolorami akcji. Reszta panelu dostaje tonalne karty, mocniej zaokrąglone elementy, zielono-morską paletę i dolny pasek zakładek z pigułką za ikoną. Działa z jasnym i ciemnym motywem; wybór jest zapamiętany w danej przeglądarce, a powrót do „Klasyczny" przywraca dotychczasowy wygląd i schemat.

# EMS komp-dec — zmiany w 0.9.5.2 (z 0.9.5.1)

- **Nowy układ kart.** Zakładka „Wykresy" to teraz „Plan": na górze plan 24 h, tabela godzina po godzinie, ręczne nadpisanie i historia baterii, niżej wykresy i prognozy. Zakładka „EMS" nazywa się „Ustawienia", a jej sekcje zwija się kliknięciem w tytuł (stan pamiętany w przeglądarce).
- **Prognoza zużycia:** osobna korekta dla dni roboczych i wolnych/świąt, opóźniona temperatura, diagnostyka błędu wg typu dnia, ostrożna prognoza P75 (tylko informacyjnie — planer jej nie używa).
- Poniżej: zabezpieczenia i dziennik zmian dodane po 0.9.5.1.

- **Skoki licznika dnia.** Dzień z sumą zużycia ponad 2,5× większą niż sąsiednie dni (np. po restarcie czujnika) jest oznaczany jako podejrzany („skok licznika”) i pomijany w modelu prognozy, tak jak dni zdublowane i niepełne.
- **Ostrzeżenie o zawyżonej prognozie PV.** Gdy produkcja PV przez 3 dni z rzędu wynosi poniżej 70% prognozy, pojawia się wpis w dzienniku i powiadomienie (raz dziennie).
- **„Dlaczego?” na stronie głównej** uwzględnia tryb awaryjny i rozjazd oraz podaje właściwy powód ładowania z sieci (okno / wymuszone / włączone ręcznie).
- **Dziennik zmian ustawień EMS** (Diagnostyka → Dziennik zmian): kto i kiedy zmienił ustawienie integracji (godziny okien, progi, przełączniki) w panelu, aplikacji HA albo przez automatyzację, z przyciskiem „Przywróć”. Nowa usługa `settings_log_get` (administrator). Zmiany wewnętrzne integracji nie są zapisywane.

- **Tryb awaryjny przy braku danych.** Gdy brak odczytu SOC trwa ponad 15 minut, EMS kończy to, co sam zlecił (ładowanie z sieci, sprzedaż z baterii — wg własnych znaczników, bo falownik milczy), zgłasza to powiadomieniem i wpisem w dzienniku, a po powrocie danych sam wraca do normalnej pracy.
- **Samokontrola po restarcie.** Kilka minut po starcie jednorazowo porównuje stan falownika ze znacznikami EMS i zostawia w dzienniku wynik („stan zgodny” albo lista rozbieżności); nieaktualne znaczniki są czyszczone. Nieaktualny znacznik ręcznego ładowania jest też czyszczony, gdy ładowanie ktoś wyłączył poza EMS.

- **Strażnik rozjazdu.** Gdy falownik ładuje z sieci, a żadne okno, harmonogram, „Wymuś ładowanie” ani ręczna komenda tego nie zleciły (np. zmiana godzin okna w trakcie albo ustawienie zmienione w aplikacji producenta), po 10 minutach pojawia się wpis w dzienniku i powiadomienie (ponowione najwcześniej po 6 h). Strażnik tylko zgłasza — nie wyłącza ładowania, bo może to być świadoma konfiguracja falownika.

- **Prognoza zużycia: temperatura z opóźnieniem.** Do poprawki temperaturowej liczy się 70% temperatury dnia i 30% średniej z dwóch poprzednich dni (bezwładność budynku, pompa ciepła).
- **Prognoza zużycia: diagnostyka wg typu dnia.** Nowy atrybut `error_by_type` (błąd i obciążenie osobno dla dni roboczych i wolnych, z odniesieniem do „tyle co tydzień temu” i średniej z 5 dni tego typu) oraz wiersz w stopce karty zużycia.
- **Prognoza zużycia: wersja „bezpieczna”.** Atrybuty `tomorrow_forecast_safe` i `safe_factor` (kwantyl P75 niedoszacowań dla typu dnia, 1,0–1,35). Na razie tylko informacyjnie — planer nadal używa zwykłej prognozy.

- **Prognoza zużycia: weekendy i święta.** Korekta błędu liczona osobno dla dni wolnych (weekend, święto) i roboczych — wspólna mediana przykrywała zaniżanie weekendów. Gdy błąd jest stale po jednej stronie, korekta jest mocniejsza. Filtr odstających wartości działa dopiero od 12 dni danego typu (wcześniej wyrzucał prawdziwe, wysokie weekendy z małej próbki).

- **Ekran główny**: usunięta osobna karta „Bateria · ładuje się / do rozładowania” w „Planie dnia” — jej treść (zgromadzona energia, zapas do rezerwy, czas do rezerwy lub pełnego naładowania) jest w pasku wskaźników pod schematem. Pole ręcznego wpisania pojemności baterii (gdy integracja jej nie poda) przeniesione do tego paska. Usunięta też sekcja „Porównanie taryf na Twoim poborze” w zakładce Zysk i log (symulacja roczna zostaje). Znikło przy tym ostrzeżenie „bateria dojdzie do progu przed startem ładowania z sieci” i opis „przed słońcem”.

# EMS komp-dec — zmiany w 0.9.5.1 (z 0.9.5)

## Ekran główny: karta „Magazyn energii” połączona ze schematem
- Bateria na schemacie to większy pierścień SOC (z kreską rezerwy i znacznikiem planu na koniec dnia), a pod schematem jest **pasek czterech wskaźników**: zgromadzone (kWh), ile zostało do rezerwy, „przy tym tempie” (kiedy bateria dojdzie do rezerwy albo będzie pełna) i szacowane straty falownika (z bilansu mocy, nie pomiar). Pod spodem legenda znaczników pierścienia.
- Z „Planu dnia” zniknęły przyciski nadpisań (zostały znaczniki aktywnych nadpisań z krzyżykiem; ustawia się je w zakładce EMS).
- Poprawka `services.yaml`: nazwy usług z dwukropkiem ujęte w cudzysłów (hassfest odrzucał plik).

# EMS komp-dec — zmiany w 0.9.5 (z 0.9.4.3)

## Odświeżony ekran główny
- **Schemat przepływu**: środek przesunięty niżej — linia od PV zaczyna się pod napisami i nie przecina ich. Na pierścieniu baterii **czerwona kreska rezerwy** (próg odcięcia falownika) i **fioletowy znacznik planowanego poziomu na koniec dnia**.
- **„Plan dnia”**: rachunek dnia (oszczędzone dziś, sprzedałem, kupiłem, ile byłoby bez PV i baterii), wykres poziomu baterii — rzeczywisty i plan z rana, z linią rezerwy. Aktywne nadpisania widać jako znaczniki z krzyżykiem (ustawia się je w zakładce EMS).
- **Baner alertów** pokazuje też brak danych z falownika oraz plan nieodświeżany dłużej niż godzinę (poza dotychczasowymi alarmami).
- Moduł dodatków ładuje się teraz także na ekranie głównym (gdy integracja podaje „Widok planu”).

## Bezpieczeństwo: zakaz „ładuj z sieci → sprzedaj”
- **Licznik energii z sieci w baterii**: rośnie, gdy bateria ładuje się przy poborze z sieci, maleje, gdy bateria zasila dom; rozładowanie do sieci go nie zmniejsza i nigdy nie przekracza energii faktycznie zgromadzonej w baterii. Dopóki licznik jest powyżej tolerancji („Blokada arbitrażu”, domyślnie 0,5 kWh; 0 = wył.), sprzedaż z baterii jest zablokowana — z harmonogramu, ręcznie i w trakcie (zabezpieczenie ją zatrzymuje). Zamyka to dwie luki dotychczasowych blokad: nocne doładowanie ≤ 3 kWh przy dużej produkcji PV dzień wcześniej oraz ładowanie zakończone przed północą.
- **Plan** nie proponuje sprzedaży na godzinę, o której w baterii byłaby jeszcze energia z planowanego ładowania z sieci (uwzględnia, ile dom zdąży jej zużyć).
- **Znacznik na ekranie głównym**: „W baterii ~X kWh energii z sieci” z informacją o blokadzie; wartość także w podsumowaniu dnia.
- **Usunięto powiadomienie „Okno arbitrażu jutro”**, które podpowiadało „kup tanio z sieci, sprzedaj drogo”.

## Poprawki
- **Zestaw wyłączony, a godziny bez zmian**: przy wyłączonym „Harmonogramie cyklicznym” STOP wyłącza zestaw po każdym oknie i gdy plan proponował te same godziny, nikt go nie włączał — okno nie startowało. Teraz auto-stosowanie włącza zestaw, gdy plan przewiduje okno o bieżących godzinach (ładowanie z sieci — także z planu na żywo; sprzedaż — tylko w propozycji dziennej i tylko bez zakazu sprzedaży).
- **Plan pomija okno ładowania z sieci**: zestaw, który wcześniej włączył sam EMS, jest wyłączany, żeby okno o starych godzinach nie ładowało wbrew planowi (zestawów włączonych ręcznie EMS nie rusza).
- **Awaryjny STOP**: gdy okno wystartowało z harmonogramu, a jego STOP nie zadziałał w swojej minucie (restart Home Assistanta, przeładowanie integracji), ładowanie z sieci lub sprzedaż są kończone po czasie. Nie dotyczy startów ręcznych ani „Wymuś ładowanie”.
- **Prognoza PV zawsze środkowa**: suma dnia jest liczona z prognozy godzinowej Solcast (pv_estimate), a nie ze stanu encji, który mógł być ustawiony na wariant pesymistyczny (estimate10) — stąd bywała prognoza 1,5 kWh przy produkcji 4 kWh. Diagnostyka ostrzega, gdy encja pokazuje wariant skrajny.
- **Auto-stosowanie z planu na żywo**: odstęp 1 h liczy się tylko od faktycznej zmiany (po „trwa ładowanie” ponawia po 30 min); propozycja odrzucona przez zabezpieczenie nie powtarza wpisu w dzienniku częściej niż co 6 h.
- **Limit przesunięcia** nie blokuje już propozycji dla pustego (wyzerowanego) okna.
- **„Cofnij”** przywraca także wyzerowane godziny sprzedaży.
- **Puste okno** (start = stop) nie wykonuje już STARTU i STOPU w tej samej minucie.
- **00:00 w polu godziny**: panel ostrzega, że oznacza „nie ustawiono” i okno nie zadziała.

## Nowe funkcje (wybrane z listy pomysłów)
- **„Dlaczego?” na ekranie głównym**: jedno zdanie o tym, co EMS teraz robi i z jakiego powodu (np. „nie sprzedaję, bo w baterii jest ~2,1 kWh energii z sieci”), plus powody poboczne i najbliższe okno.
- **Tabela planu godzina po godzinie** (zakładka EMS): akcja, ceny zakupu i sprzedaży, PV, zużycie, SOC i szacunkowy koszt każdej godziny (~30 h do przodu) wraz z sumą.
- **Ręczne nadpisanie planu** (zakładka EMS; administrator): „ładuj z sieci” (do wybranego SOC), „nie sprzedawaj z baterii”, „nie ładuj z sieci” — na 1–48 h, wygasa samo. Zabezpieczenia (zakaz sprzedaży energii z sieci, minimalny SOC) działają nadal; plan nie proponuje w tym czasie zablokowanego rodzaju.
- **Koniec ładowania z sieci po osiągnięciu celu**: gdy bateria dojdzie do poziomu z planu, ładowanie kończy się od razu, a nie dopiero o godzinie STOP (przełącznik „Kończ ładowanie z sieci po celu”, domyślnie włączony; nie dotyczy „Wymuś ładowanie”).
- **Historia poziomu baterii**: wykres 7 dób z zaznaczonymi oknami ładowania z sieci i sprzedaży oraz planem z rana (zakładka EMS).
- **Porównanie taryf** na własnym poborze (zakładka Zysk i log): ten sam pobór z sieci co do godziny przy jednej stawce, taryfie strefowej i dynamicznej (giełda + narzut) — ceny wpisujesz sam.
- **Symulacja roczna i zwrot z inwestycji** (zakładka Zysk i log): koszt energii bez PV i baterii / samo PV / PV + bateria bez planera / z EMS, oszczędność rocznie z podziałem na PV, baterię i EMS oraz zwrot nakładów. Wynik przeliczany na rok — przy mniej niż rocznych danych oznaczony jako ekstrapolacja.
- **Test sterowania falownikiem** (Diagnostyka → Zaawansowane, przycisk i usługa `control_test`): zmienia prąd ładowania o jeden krok, czeka na odczyt zwrotny i zawsze przywraca wartość.
- **Tryb prosty panelu** (Diagnostyka → Tryby; domyślnie wyłączony): zakładki Wykresy / Zysk i log / Urządzenia znikają, a „EMS” zamienia się w „Ustawienia” z trzema pytaniami — wykryta taryfa, sprzedawać z baterii, ładować z sieci — i przyciskiem „Włącz zalecaną automatykę”.
- Nowe przełączniki w Diagnostyce → Tryby: **„Sprzedawaj z baterii”** i **„Ładuj z sieci w tanich godzinach”** (domyślnie włączone; wyłączone = plan nie proponuje, a okna z harmonogramu są blokowane).
- Nowe usługi: `override_set`, `override_clear`, `analysis_get`, `analysis_set`, `control_test`; nowy sensor „EMS Widok planu”.

## Nowości
- **Przełącznik „Auto-włączanie zestawów”** (Diagnostyka → Tryby; domyślnie włączony) — wyłącz, jeśli wolisz włączać zestawy ręcznie.
- **Powiadomienie „Zestaw potrzebny w planie jest wyłączony”**: plan przewiduje okno w ciągu 90 minut, a przełącznik zestawu jest wyłączony.
- **Diagnostyka → Zaawansowane → „Prognoza PV”**: używane źródło, bieżąca korekta, porównanie Solcast / Forecast.Solar na dziś i jutro oraz przycisk **„Wyzeruj naukę korekty PV”** (po zmianie ustawień źródła prognozy stara korekta zawyżałaby nową prognozę).
- **Podsumowanie dnia** uzupełnione o plan kontra wykonanie: prognoza PV i produkcja, plan i wykonanie sprzedaży z baterii, ile razy zadziałały zabezpieczenia i automat.
- **Instrukcja PDF**: dodatek opisujący zmiany od wersji 0.9.4.

# EMS komp-dec — zmiany w 0.9.4.3 (z 0.9.4.2)

## Poprawki
- **Auto-stosowanie okien ładowania z sieci także w ciągu doby**: dotąd auto-stosowanie działało tylko raz dziennie o 16:00, więc propozycja zmiany godzin pojawiająca się o innej porze (nowa prognoza, nowa doba) nie była stosowana, mimo włączonego auto-stosowania. Teraz plan na żywo stosuje zmiany okien ładowania (noc i zestaw 2), gdy propozycja utrzymuje się ≥ 30 min bez zmiany (plan potrafi przeskakiwać np. 11:00 ↔ 12:00), nie częściej niż raz na godzinę i nie dla okna startującego za < 10 min. Obowiązują wszystkie dotychczasowe zabezpieczenia (trwa ładowanie/sprzedaż, limit przesunięcia, odrzucone propozycje, niska pewność, tryb „tylko podgląd”). Sprzedaż z baterii nadal tylko w propozycji dziennej.

# EMS komp-dec — zmiany w 0.9.4.2 (z 0.9.4.1)

## Zmiany
- **Zerowanie godzin sprzedaży bez propozycji**: gdy plan nie przewiduje sprzedaży z baterii (zestaw 1 lub 2), EMS wyłącza zestaw i ustawia stop = start (puste okno), żeby w falowniku nie wisiały stare godziny. Dotyczy tylko okien sprzedaży (nie ładowania z sieci), nie rusza przy niskiej pewności propozycji ani w trybie „tylko podgląd”; gdy plan znów zaproponuje sprzedaż, godziny i zestaw wracają.
- **Wyszarzone godziny w panelu**: godziny zestawu wyłączonego albo z pustym oknem są przygaszone z dopiskiem „· nieaktywne” (dotyczy wszystkich czterech zestawów).

# EMS komp-dec — zmiany w 0.9.4.1 (z 0.9.4)

## Poprawki
- **Pasek zakładek czytelniejszy i niżej**: zamiast paska z emoji na górze — pływająca „wyspa” przyklejona do dołu okna, z pełnym tłem (czytelna na każdej treści), ikonami liniowymi (SVG) i podpisami; aktywna zakładka to wypełniona pastylka, alarm w Diagnostyce — czerwona kropka. Pod wyspą treść łagodnie znika w tło. Na telefonie krótkie podpisy pod ikonami, na komputerze ikony z pełnymi nazwami, wyśrodkowane. Powrót do starego układu: Diagnostyka → Tryby → „Pasek zakładek na górze” (dla wszystkich użytkowników).

# EMS komp-dec — zmiany w 0.9.4 (z 0.9.3)

## Poprawki
- **Zatwierdzone godziny nie uruchamiały okna, gdy przełącznik zestawu był wyłączony**: auto-stosowanie i ręczne zatwierdzenie propozycji zmieniały tylko godziny Start/Stop, a przełączniki „Ładowanie z sieci (zestaw 1/2)” i „Sprzedaż z baterii (zestaw 1/2)” są domyślnie wyłączone — okno nigdy nie startowało. Teraz EMS włącza przełącznik zestawu, którego godziny zapisał (tylko gdy okno jest kompletne). Sprzedaż włączana jest wyłącznie przy braku zakazu sprzedaży (import z sieci, bilans arbitrażu — bateria naładowana więcej niż wyprodukowało PV, tryb burzowy); w razie zakazu EMS pisze to w dzienniku i nie włącza. Cofnięcie auto-stosowania przywraca też wyłączenie tych przełączników.
- **Ładowanie z sieci nie działało przy zablokowanym prądzie ładowania baterii (0 A)**: „Battery Max Charging Current” = 0 (blokada ładowania z PV, np. po oknie eksportu PV) blokuje ładowanie z każdego źródła, także z sieci. EMS przy starcie okna i przy „Wymuś ładowanie z sieci” przywraca prąd ładowania, a zabezpieczenie robi to też w trakcie trwającego okna (z powiadomieniem).
- **Pasek zakładek na dole, same ikony**: zamiast paska z emoji na górze — pasek przyklejony do dołu okna z ikonami liniowymi (SVG), bez tła; treść przy dolnej krawędzi łagodnie znika, więc ikony są czytelne. Aktywna zakładka świeci i ma kropkę, alarm w Diagnostyce — czerwoną kropkę. Na telefonie same ikony (nazwa w podpowiedzi), na komputerze ikony z nazwami, wyśrodkowane. Powrót do starego układu: Diagnostyka → Tryby → „Pasek zakładek na górze” (dla wszystkich użytkowników).
- **Co EMS zrobił dziś** (Zysk i log): lista dzisiejszych ważnych zdarzeń — komendy, blokady i zabezpieczenia, zmiany automatu, rozliczenie sprzedaży — z licznikami; szczegóły dalej w pełnym dzienniku decyzji.
- **Plan vs fakt sprzedaży**: EMS zapamiętuje planowaną sprzedaż (kWh, przychód, zysk netto) i całkuje faktyczny eksport w oknach sprzedaży. Po północy w dzienniku pojawia się podsumowanie („plan ~4,2 kWh / 3,36 zł; wyeksportowano 3,8 kWh / 3,10 zł”), a gdy sprzedano mniej niż połowę planu — ostrzeżenie. Uwaga: w trybie eksportu do sieci idzie też nadwyżka PV, więc „fakt” to eksport w oknach sprzedaży, a nie sama energia z baterii.
- Poprawka drobna: import `date` w `runtime.py` (adnotacja typu).
- **Zysk w złotówkach przy propozycjach**: sprzedaż z baterii, doładowanie w oknie dziennym i blokada PV pokazują szacowany zysk (np. „+1,51 zł”), a okno propozycji — sumę. Nocne ładowanie z sieci ma plakietkę „wymagane do rana” (to zabezpieczenie, nie zysk). Propozycje, których plan nie przewiduje, są zwinięte w „Nie planuję (N)”. Także w dzwonku „Do decyzji”.
- **Ostrzeżenie o wyłączonym zestawie** (zakładka EMS): gdy zestaw ładowania z sieci lub sprzedaży ma ustawione godziny, a przełącznik jest wyłączony, panel mówi, że okno nie wystartuje, i daje przycisk „Włącz”.
- **Plan wyłącza zestaw sprzedaży, gdy sprzedaży nie przewiduje** (przy włączonym auto-stosowaniu): nieopłacalna sprzedaż (np. mało PV) albo zakaz arbitrażu nie wykona się już o starych godzinach. Zestaw włącza się z powrotem, gdy plan znów zaproponuje sprzedaż; nie dotyczy braku danych (niska pewność), podglądu ani trwającej sprzedaży. Zestawy wyłączone ręcznie nie są włączane przez plan. „Cofnij auto-stosowanie” przywraca stan.
- **Mniej, a lepszych propozycji planera**:
  - *Sprzedaż z baterii przy małej produkcji PV*: koszt odtworzenia sprzedanej energii liczony realnie — z PV tylko w tej części, którą PV faktycznie odrobi w ciągu doby (nadwyżka ponad zużycie domu), resztę wyceniamy po cenie zakupu z sieci. Im mniej PV odrobi, tym wyższa wymagana marża (do 2×). Zimą, gdy PV nie uzupełni baterii, sprzedaż „na styk” już się nie pojawia.
  - Minimalna sprzedaż: ≥ 1,5 kWh i zysk ≥ 0,50 zł (drobne okna odpadają). Doładowanie południowe: zysk ≥ 0,30 zł (wcześniej 0,10 zł). Nocne ładowanie „na styk” (< 0,5 kWh do doładowania) jest pomijane.
  - Propozycja różniąca się od bieżących godzin o ≤ 15 min (start i stop) nie wymaga zatwierdzania; propozycje o niskiej pewności nie są proponowane do zastosowania.

# EMS komp-dec — zmiany w 0.9.3 (z 0.9.2)

## Prognozy: codzienne uczenie i samostrojenie
- **Prognoza zużycia**: współczynniki temperatury i sezonu są przeliczane codziennie (wcześniej tylko przy starcie HA). Raz na dobę EMS sprawdza kilkadziesiąt wariantów modelu (waga ostatnich dni, wpływ tego samego dnia tygodnia, siła poprawki temperatury, szybkość korekty błędu) na ostatnich 30 dniach — prognoza dnia X liczona tylko z danych sprzed X — i wybiera wariant, który byłby dokładniejszy o co najmniej 3%. Wynik widać pod tabelą „Ostatnie 14 dni”.
- **Prognoza PV**: okno uczenia współczynnika (7 / 14 / 30 dni, mediana albo średnia ważona wiekiem) jest wybierane osobno dla każdego dnia do przodu tym samym testem wstecz. Notatka pod tabelą trafności w „Zysk i log”.

## Sprzedaż i zakup energii
- Tabela ma kolumny: Dziś, Tydz. (od poniedziałku), Miesiąc, Poprz. m., Rok (zamiast „Razem”). Usunięty wiersz średnich cen. Kwoty w zł podane raz w nagłówku.

## Oszczędności: prostsze opisy
- Kafelki „Oszczędności” mają zrozumiałe nazwy: „Zapłaciłeś”, „Bez baterii zapłaciłbyś”, „Z samą baterią (bez EMS)”, „Zaoszczędziłeś”, „Z tego zasługa EMS”; krótszy opis pod spodem (3 porównywane sytuacje).

## Poprawki
- Ostrzeżenie „okno ładowania trwa, a bateria się nie ładuje” działa tylko w zaplanowanym oknie (nie ostrzega, gdy TOU jest wyłączony na stałe).

# EMS komp-dec — zmiany w 0.9.2 (z 0.9.1)

## Moc ładowania z sieci i ochrona przyłącza
- Dwa nowe ustawienia w zakładce EMS (każdy ustawia własne wartości, domyślnie 0 = wyłączone, EMS niczego wtedy nie zapisuje):
  - **Moc ładowania baterii z sieci (kW)** — sufit. EMS wpisuje do falownika Deye odpowiedni prąd w encji „Battery Grid Charging Current” (kW ÷ napięcie baterii), a plan liczy okna ładowania z tą mocą (niższa moc = dłuższe okno).
  - **Limit poboru z sieci (kW)** — ochrona przyłącza. Gdy dom i ładowanie razem przekraczają limit, EMS co ok. 10 s zmniejsza prąd ładowania z sieci (nie niżej niż 5 A), a gdy jest zapas — przywraca go do sufitu albo do wartości sprzed redukcji. Gdy limit jest przekroczony mimo to (np. samo zużycie domu), dostajesz powiadomienie „Przekroczony limit poboru z sieci”. Reakcja nie jest natychmiastowa, więc krótki szczyt nadal możliwy.
- Działa tylko na Deye. Sufit i limit są zwykłymi encjami `number` (m.in. do użycia w automatyzacjach).

## Urządzenia
- **Oszczędzanie energii przy niskim SOC**: ustawienie „wyłączaj urządzenia poniżej SOC” (EMS → Moc ładowania z sieci i ochrona przyłącza; 0 = wyłączone). Gdy SOC jest poniżej progu przez 5 minut, EMS wyłącza urządzenia z przełącznikiem (przy włączonym „Sterowaniu urządzeniami”), a po odbiciu SOC o 5 punktów włącza z powrotem te, które wyłączył. Przy każdym urządzeniu jest pole „Nie dotyczy oszczędzania energii”. Ręczne włączenie w trakcie oszczędzania jest szanowane do końca dnia. Nowe powiadomienie „Oszczędzanie energii”.
- **Ukrywanie zakładki Urządzenia**: Diagnostyka → Tryby → „Ukryj zakładkę Urządzenia” (dla wszystkich użytkowników; dane i sterowanie działają dalej).

## Poprawki
- **Ładowanie z sieci zatwierdzone w trakcie okna nie włączało się** (np. propozycja 05:00–06:00 zatwierdzona o 05:13): reguły łapały tylko dokładną minutę startu. Teraz start jest nadrabiany raz na okno (także po restarcie HA); gdy okno trwa, a bateria się nie ładuje, przychodzi ostrzeżenie z progiem startu i prądem z falownika.
- Propozycja okna ładowania z sieci przy niemal zerowym doładowaniu („Doładuj ~0.0 kWh”) ma teraz uczciwy opis: okno ma tylko utrzymać SOC przy celu, a nie doładować.
- Odrzucona propozycja jest zapominana, gdy plan przestaje ją proponować, więc ta sama godzina zaproponowana ponownie za kilka dni znów trafi do decyzji (wcześniej mogła zostać ukryta na stałe).

## Dzwonek
- Okno dzwonka wyskakuje samo na środku ekranu, gdy przyjdzie nowe powiadomienie albo plan zaproponuje nową zmianę godzin (raz na dane zdarzenie — przeglądarka pamięta, co już pokazano). Kliknięcie dzwonka nadal otwiera i zamyka okno ręcznie.
- Propozycje oznaczone „POMIJAM” nie są już pokazywane w oknie — widać tylko to, co wymaga decyzji.

# EMS komp-dec — zmiany w 0.9.1 (z 0.9.0)

## Dzwonek: propozycje i powiadomienia w panelu
- W nagłówku karty jest dzwonek 🔔 z licznikiem (propozycje do decyzji + nieprzeczytane powiadomienia). Otwiera arkusz „Do decyzji (N)”.
- Każda propozycja planu (pary START/STOP razem) ma znacznik ZMIENIAM / POMIJAM, zmianę „było → będzie” i rozwijane „Dlaczego”. Przyciski **Potwierdź** (zapisuje godziny) i **Odrzuć** działają osobno dla każdej propozycji — nie ma przycisków zbiorczych.
- Odrzucona propozycja jest zapamiętana po stronie integracji (do czasu, aż plan zaproponuje inną godzinę) — nie wróci w panelu, nie zastosuje jej auto-stosowanie i nie będzie liczona w powiadomieniu o nowej propozycji.
- Pod propozycjami skrzynka powiadomień: podsumowania, alarmy/błędy i informacje (zapamiętywane 14 dni, max 60), z oznaczaniem jako przeczytane, usuwaniem i czyszczeniem. Nowa usługa `bms_komp_dec.inbox_action`.

## Poprawki
- **„Trwa tanie okno do 06:00” w niedzielę o 7:53.** Weekendowa tania taryfa trwa od soboty do poniedziałku do 6:00, a komunikat podawał samą godzinę, więc czytała się jak godzina z przeszłości. Teraz koniec okna ma nazwę dnia („do jutra 06:00”, „do poniedziałku 06:00”) — na karcie i w powiadomieniu o niskim SOC; okno, które zaczyna się i kończy w różne dni, jest opisane jako „od … do …”.

## Prognoza PV: korekta na wszystkie dni
- **Osobny współczynnik dla każdego dnia do przodu (dziś, jutro, za 2…6 dni).** Rano EMS zapisuje prognozę PV na 7 dni i po fakcie porównuje ją z wykonaniem, więc „jutro” i „za 5 dni” mają własne poprawki. Dla horyzontu bez własnych danych używa najbliższego krótszego. Korekta to mediana (odporna na pojedynczy zepsuty dzień) z 30 dni, w granicach 0,5–1,4; pełną wagę ma od 10 dni z danymi, minimum 5 dni.
- **Kształt godzinowy.** Stały wzorzec błędu (zacienienie, kąt paneli, horyzont — np. rano za dużo, po południu za mało) jest uczony osobno dla każdej godziny; suma dnia zostaje zgodna ze współczynnikiem dnia.
- **Poprawka „na żywo” dla dzisiejszego dnia.** Po kilku godzinach produkcji EMS porównuje wykonanie z prognozą z ostatnich 3 godzin i koryguje resztę dnia; wpływ słabnie z odległością godziny.
- **Dni z ucięciem produkcji nie uczą modelu.** Gdy bateria jest pełna i nie ma eksportu, falownik ogranicza PV do zużycia, więc „wykonanie” nie mówi nic o prognozie. Takie godziny i dni są pomijane.
- **Karta pokazuje prognozę po korekcie** (kafelki pogody, paski planu, wykresy godzinowe), z zakresem (Solcast p10–p90 albo typowy błąd z historii) i podpowiedzią z wartością surową.
- **Nowe ustawienie „Ostrożność prognozy PV w planie”** (0–100%, domyślnie 0): planer może liczyć z wartością bliższą wersji pesymistycznej.
- **Zakładka „Zysk i log” → Trafność prognoz:** błąd osobno dla każdego dnia do przodu, także po korekcie (z prognoz faktycznie wydanych po korekcie, więc pokazuje, czy korekta pomaga).
- Model uczy się od zera dla dni +1…+6, bo wcześniej nie zapisywano prognoz na dni przyszłe. Pełna korekta pojawi się po kilkunastu dniach. Prognozy nie da się zrobić „idealną”: błąd pogody rośnie z horyzontem, a zakres na karcie to pokazuje.

## Zabezpieczenia sprzedaży
- **Blokada sprzedaży według energii z całego dnia.** Dotychczasowa blokada patrzyła tylko na chwilową moc importu (domyślnie 2000 W w momencie startu sprzedaży). Nowe ustawienie „Blokada sprzedaży — import z sieci dziś” (domyślnie 3 kWh, 0 = wyłączone): gdy dziś z sieci pobrano więcej, sprzedaż z baterii jest wstrzymana do końca dnia — zarówno start z harmonogramu, jak i przycisk „Sprzedaż 6000W”. Liczy się licznik falownika, a gdy go brak — księga rozliczeń. Plan 24 h oznacza wtedy propozycje sprzedaży jako pominięte z powodem, zamiast obiecywać sprzedaż, której blokada i tak nie wykona. Czujnik „sprzedaż zablokowana importem” zapala się także od tej blokady. Blokada chwilowa (W) zostaje bez zmian i można ją wyłączyć ustawieniem 0.

# EMS komp-dec — zmiany w 0.9.0 (z 0.8.8)

## Powiadomienia
- **Podsumowanie dnia nie przychodziło, bo było domyślnie wyłączone.** Teraz podsumowanie dnia (21:00) i tygodnia (niedziela 20:00) są domyślnie włączone. Kto je wcześniej świadomie ustawił w konfiguratorze, zachowuje swoje ustawienie. Gdy podsumowanie jest wyłączone, w dzienniku EMS pojawia się wpis z przyczyną zamiast ciszy. Telefon dostaje je tylko przy ustawionej usłudze `notify` w konfiguracji EMS, w przeciwnym razie powiadomienie jest tylko w HA.
- **Nowe powiadomienie „Okno arbitrażu jutro”** (domyślnie włączone, raz na dobę): gdy jutro da się kupić tanio i sprzedać drożej po stracie cyklu z zyskiem powyżej progu (domyślnie 0,30 zł/kWh), podaje godziny, ceny i zysk z 1 kWh. Sprzedaż musi wypadać po zakupie.
- **Podsumowanie dnia i tygodnia są bogatsze:** ile kosztowałby prąd bez PV i baterii i ile zaoszczędzono, skąd energia dla domu (PV / bateria / sieć) oraz ile energii pobrano w drogich godzinach.

## Prognoza zużycia: sumy dzienne z licznika falownika
- **Naprawa przepisywania wyniku poprzedniego dnia.** Licznik dzienny falownika resetuje się o godzinie jego zegara, nie zawsze równo o północy. Do resetu pokazuje jeszcze wynik wczorajszy i dalej rośnie, a integracja zapisywała ten odczyt jako dzisiejszy. Realne zużycie rzadko przebijało wczorajszy wynik, więc dzień zostawał z cudzą wartością (w tabeli dwa dni z rzędu z tą samą sumą, np. 32,9). Teraz odczyty sprzed resetu (do 6:00) dopisują się do poprzedniego dnia, a nowy dzień zaczyna się od resetu licznika. Zachowanie przy resecie równo o północy się nie zmienia.
- **Historia z rekordera liczona po cyklach licznika.** Dociąganie historii brało „największą wartość w dobie lokalnej”, co przy resecie po północy przypisywało początkowi doby wynik poprzedniego dnia. Teraz historia dzieli się na cykle licznika (spadek wartości = reset), a do historii trafiają tylko pełne cykle. Niepełne (początek i koniec danych, przerwy w pomiarze) są pomijane.
- **Podejrzane sumy dnia są oznaczane i pomijane.** Dzień z tą samą sumą co dzień wcześniej (do 0,01 kWh, o ile nie jest to stała historia) albo poniżej 25% mediany sąsiednich dni (np. 2,5 kWh przy ok. 28) nie trafia do modelu prognozy, korekty obciążenia, sezonowości ani do średniego błędu. W tabeli „Ostatnie 14 dni” taki wiersz jest przekreślony, z ⚠ i napisem „pominięte”, zamiast absurdalnego „+830%”. Dane nie są kasowane, tylko wyłączone z obliczeń.

## Historia zużycia od zera
- **Świeża instalacja zbiera dane od zera.** Integracja nie importuje już historii zużycia z rekordera HA (wcześniej dociągała do 365 dni, co przy dziwnych licznikach dawało nierealne dni). Pierwsza prognoza zużycia pojawia się po 5 pełnych dniach, profil godzinowy po 3. Do tego czasu planer działa bez prognozy zużycia. Import można przywrócić stałą `BACKFILL_FROM_RECORDER` w `load_forecast.py`. Już zapisane dane zostają bez zmian — można je skasować w karcie: **Diagnostyka → Zaawansowane → „Wyczyść historię zużycia”** (z oknem potwierdzenia; encja `button.bms_wyczysc_historie_zuzycia`: dni, profile godzinowe, historia prognoz i sezonowość; zbieranie startuje od zera).

## Karta
- **Pod tabelką sprzedaży i zakupu:** wiersze „Bez PV i baterii” i „Oszczędzam” (szacunek: zużycie × średnia cena zakupu), pasek „Skąd energia dla domu dziś” (PV bezpośrednio / bateria / sieć) i udział poboru z sieci w drogich godzinach w tym miesiącu. Wszystko to szacunki z dziennych liczników; import ładujący baterię zawyża udział sieci.
- **Tabelka** „Sprzedaż i zakup energii”** pod paskiem „Sieć”: ile sprzedałem i kupiłem w zł (dziś / miesiąc / razem), saldo i średnie ceny sprzedaży i zakupu. Dane z księgi rozliczeń (nowy atrybut `sums` sensora „EMS Bilans dziś”); ze starszą integracją tabelka się nie pokazuje.
- **Logo Komp-Dec** w nagłówku karty zamiast napisu „Centrum Energii” (pliki w `assets/`).
- **Tabela cen zakupu:** kolory odwrócone względem sprzedaży (najtańsza godzina zielona, najdroższa czerwona).
- **Wykresy godzinowe dziś i jutro:** wartości w Wh nad słupkami (poziomo na szerokim ekranie, pionowo na wąskim).

# EMS komp-dec — zmiany w 0.8.8 (z 0.8.7)

## Sprzedaż z baterii
- **Czytelne przyczyny, gdy sprzedaż nie jest planowana.** Planer próbuje okien 3 h, 2 h i 1 h. Dotąd w komunikacie zostawała przyczyna pierwszej (najdłuższej) próby, co bywało mylące. Teraz widać przyczynę najkrótszego okna, a dłuższe są wymienione obok, np. „okno 1 h: po sprzedaży 18–19 (~5,0 kWh przy 5,0 kW) bateria spadłaby do ~12% przed świtem — brakuje ~0,8 kWh (dłuższe okna też odpadły — …)”. W planie na karcie zamiast ogólnego „brak opłacalnych godzin (lub brak pełnych cen RCE)” pojawia się ta konkretna przyczyna.
- **Obniżona moc sprzedaży.** Gdy zapas energii nie wystarcza na pełną moc w najkrótszym oknie, planer nie odrzuca już okna, tylko planuje sprzedaż mniejszą mocą (krok 0,1 kW, minimum 0,5 kW i co najmniej 1 kWh), tak by bateria nie zeszła poniżej progu nocnego przed świtem. Moc jest zapamiętywana z planu i przy starcie sprzedaży komenda używa niższej wartości (nigdy wyższej niż „Moc sprzedaży” z ustawień). Okno z pełną mocą znosi wcześniejsze ograniczenie. Przełącznik „Obniżaj moc sprzedaży do zapasu energii” (domyślnie włączony); po wyłączeniu zostaje dawne zachowanie. Plan na karcie pokazuje dopisek „moc obniżona do X kW”. Nie sprawdzono na prawdziwym falowniku.

## Plan i powiadomienia
- **Jedna kafelka „Bateria”** zamiast „Do pełnego naładowania” i „Do rozładowania”: ładuje się — kiedy będzie pełna; zaplanowane ładowanie z sieci — kiedy startuje i w jakim oknie; rozładowanie — za ile dojdzie do progu falownika, wraz z ostrzeżeniem, gdy dojdzie do niego przed startem ładowania; naładowana — na jak długo wystarczy. Dawna prognoza „do pełna z PV” przy rozładowującej się baterii już się nie wyświetla.
- **Nowe powiadomienie „Plan: bateria dojdzie do progu”.** Gdy plan 24 h przewiduje zejście SOC do progu odcięcia falownika w ciągu 16 godzin (mimo zaplanowanego ładowania i sprzedaży), dostajesz wiadomość z godziną i powodem braku ładowania z sieci. Domyślnie włączone, odstęp 12 h; ustawiasz w Diagnostyka → Powiadomienia.
- **Trafność prognoz.** Integracja zapamiętuje rano prognozę dnia (zużycie, PV), a po 23:00 porównuje ją z faktem. Pod wykresem planu widać średni błąd z ostatnich 7 dni oraz stałe odchylenie („zużycie ±8% (zwykle zawyżona o 5%), PV ±23%”). Dane gromadzą się od pierwszej doby po aktualizacji.
- **Dziennik decyzji planu.** W dzienniku pojawiają się wpisy „Plan: …” za każdym razem, gdy decyzja planu się zmieni (zaplanowano ładowanie / sprzedaż, zmienione godziny, pominięto) wraz z powodem. Bez wpisów przy każdym przeliczeniu.
- **Korekta planu o bieżące zużycie domu** (z wersji roboczej): średnia z ok. 15 minut koryguje bieżącą godzinę i dwie następne (wagi 100/60/30%), z ograniczeniami; przełącznik „Korekta planu o bieżące zużycie domu”.

## Zmiana czasu
- Sprawdzone doby 23 h (28.03.2027) i 25 h (25.10.2026): ceny, prognoza PV i taryfa trafiają na właściwe godziny zegarowe, plan nie zgłasza błędów. W dobie wiosennej nieistniejąca godzina 02:00 nie ma ceny (planer traktuje ją ostrożnie).
- **Poprawka:** reguły harmonogramu o 02:xx nie wykonywały się w wiosenną zmianę czasu (godzina nie istnieje, więc np. STOP ładowania o 02:00 nigdy nie zadziałałby). Teraz wykonują się tuż po skoku (03:00). Jesienią, gdy godzina 02:xx się powtarza, reguła wykonuje się tylko w pierwszym przejściu (wcześniej chroniła przed tym tylko przypadkowa blokada 90 s).

## Testy
- Nowe: test_salefit (26 sprawdzeń), test_planfloor (17), test_accuracy (28), test_plandecisions (16), test_dst_rules (26), battery_tile_test, sale_reason_test, accuracy_ui_test. Każdy sprawdza także, że po celowym uszkodzeniu kodu przestaje przechodzić. Zmieniony test „sprzedaż pominięta, gdy nie starczy do świtu” — dziś dotyczy trybu z wyłączoną obniżoną mocą.

# EMS komp-dec — zmiany po 0.8.7 (opis roboczy, wchodzi do 0.8.8)

- **Jedna kafelka „Bateria” zamiast „Do pełnego naładowania” i „Do rozładowania”.** Pokazuje to, co ważne w danej chwili: gdy bateria się ładuje — kiedy będzie pełna; gdy jest zaplanowane ładowanie z sieci — kiedy startuje (godzina z planu 24 h, czas do startu, okno); gdy się rozładowuje — za ile dojdzie do progu falownika; gdy jest naładowana — na jak długo wystarczy. Jeśli bateria zejdzie do progu przed startem zaplanowanego ładowania, kafelka ostrzega. Dawna prognoza „do pełnego naładowania z PV” (wprowadzająca w błąd przy rozładowującej się baterii) już się nie wyświetla.
- **Plan reaguje na bieżące zużycie domu.** Dotąd planer liczył tylko z profilu godzinowego i tempa dnia. Teraz porównuje zużycie z ostatnich kilkunastu minut (średnia krocząca, więc włączony na chwilę czajnik nic nie zmienia) z tym, czego oczekiwano, i koryguje bieżącą godzinę oraz dwie następne (waga 100%, 60%, 30%). Korekta jest ograniczona (w górę do +4 kW, w dół najwyżej o połowę), działa dopiero po 10 minutach ciągłych pomiarów i pomija odchylenia poniżej 0,3 kW (i 25%). Pod wykresem planu widać, że zużycie zostało skorygowane. Przełącznik „Korekta planu o bieżące zużycie domu” (domyślnie włączony).

# EMS komp-dec — zmiany w 0.8.7 (z 0.8.5; wersja 0.8.6 nie została wydana, jej zmiany są tutaj)

## Falowniki Sofar (eksperymentalne, na start w trybie próbnym)
- **Rozpoznawanie marki** po opcjach trybu pracy: Deye (bez zmian), **Sofar G3** (HYD 5–20KTL-3PH, HYD 3–6K-EP — profile `sofar_g3`, `sofar_g3hyd`) i **Sofar hybrydowy** (HYD 3–6K ES, ME3000SP — profil `sofar_hybrid`). Kreator dobiera encje Sofara z profili ha-solarman jak dotąd.
- **Sofar G3 — tryb pasywny** (Storage Control Mode + moce: sieci, minimalna i maksymalna baterii): praca normalna → Self Use; ładowanie z sieci → Passive, bateria min = max = +moc ładowania; sprzedaż → Passive, bateria min = max = −moc sprzedaży; blokada ładowania z PV → Passive, bateria min = −moc rozładowania, max = 0. Moce najpierw, tryb na końcu.
- **Sofar hybrydowy** — Work Mode Auto / Timed z oknem ładowania lub rozładowania (00:00–23:59) i mocą; blokada ładowania z PV przez maksymalny prąd ładowania 0 (jak w Deye), „odblokuj” przywraca zapamiętany prąd.
- Stan falownika (czy sprzedaje, ładuje z sieci, ma zablokowane ładowanie z PV) jest odczytywany według marki — zabezpieczenia, reakcja na niskie ceny i auto-stosowanie działają tak samo jak przy Deye.
- **Tryb próbny** (`switch.bms_brand_test_mode`, domyślnie włączony): dla Sofara komendy trafiają tylko do dziennika jako „TRYB PRÓBNY … ustawiłbym …”, bez zapisu. Wyłącz go, gdy kroki w dzienniku są właściwe. Sterowanie Sofarem nie było sprawdzone na prawdziwym falowniku; znak mocy w trybie pasywnym (plus = ładowanie) pochodzi z przykładów ha-solarman i evcc, nie z dokumentacji producenta.
- Sprawdzenie (kreator, autotest) pokazuje markę, encje sterujące Sofara, ich opcje i stan trybu próbnego. Sofar stringowy (bez baterii) — tylko odczyty.
- Nie przeniesione na Sofara: odczyt progu odcięcia baterii z falownika (ustaw ręcznie `number.bms_inverter_floor_soc`), opisy kodów alarmów i strony parametrów w Diagnostyce (są pod Deye).

## Poprawki
- **Ceny RCE przesunięte o 15 minut i „cena na jutro”, której nie było.** Integracja RCE PSE podaje w `dtime` koniec kwadransu. BMS brał go za początek, więc ostatni kwadrans doby (23:45–24:00) trafiał do jutra jako godzina 00–01, a każda godzina była liczona z kwadransem poprzedniej. Teraz początek jest brany z `start_dtime` (albo z `business_date` i `period`) — dotyczy tabeli cen i planera.
- **Kafelek „Do rozładowania”:** zamiast niejasnego „wg prognozy z PV: nie w 2 dni” w nocy druga linia mówi, ile zostanie do słońca: „Do słońca (ok. 08:00) zostanie ok. 24%”, a gdy bateria dojdzie do progu wcześniej — „Przed słońcem (ok. 08:00) dojdzie do 20% ok. 05:30”. Słońce = pierwsza godzina, w której prognoza PV pokrywa prognozę zużycia. W dzień linii nie ma.
- **Podsumowanie dnia mogło zniknąć bez śladu.** Znacznik „wysłano dziś” był ustawiany przed policzeniem treści, więc błąd w liczeniu (np. brak jednej wartości w danych) kasował całą wiadomość i nic nie wracało do końca doby. Teraz wiadomość zawsze wychodzi — w razie błędu z krótkim opisem i wpisem w dzienniku.
- **Autotest sprawdza podsumowanie dnia:** czy jest włączone, na którą godzinę, kiedy ostatnio poszło oraz czy coś blokuje wysyłkę (wyłączony przełącznik „Powiadomienia BMS”, brak usługi notify, cisza nocna, wyłączony telefon dla tego rodzaju).
- **Niższe kafelki pogody na telefonie** (ok. 86 px zamiast ok. 135): ikona (nadal animowana), temperatura i kWh w zwartym układzie, bez zawijania „kWh”.
- **„Aktywne funkcje” tylko włączone i zaplanowane:** wyłączone chipy znikają; włączona funkcja z oknem godzin pokazuje je (np. „Ładowanie (1) 05:00–06:00”), trwająca teraz ma pulsującą kropkę i jest pierwsza, zaplanowana na później — obrys przerywany. Ostrzeżenie „Sprzedaż zablokowana (import)” jest osobnym paskiem i widać je tylko, gdy blokada działa.
- **„Trwa tanie okno do 03:00” w weekend.** Wyszukiwanie końca taniego okna miało limit 48 godzin, więc w sobotę o 03:41 (cały weekend jest tani) kończyło się w poniedziałek o 03:00. Teraz szuka do 8 dni naprzód, więc poprawnie pokaże poniedziałek 06:00, a przed długim weekendem ze świętem także kilka dób.
- **Nazwa: BMS → EMS.** W kartach, powiadomieniach, tytułach, nazwach encji, autotestach, README i licencji. Identyfikatory zostają (domena `bms_komp_dec`, identyfikatory encji `…bms_…`, typ karty `custom:bms-panel-card`), więc aktualizacja nie zrywa niczego i nie trzeba nic konfigurować od nowa. „BMS baterii” w parametrach falownika oznacza układ zarządzania baterią i zostaje bez zmian.
- **Plan przy niskim SOC.** Próg odcięcia falownika jest czytany z jego encji (nie zakładamy żadnej stałej), a plan trzyma nad nim margines jak „margines świtu” (domyślnie 10 pkt, u Ciebie 30%): wieczorna sprzedaż skraca się lub odpada, jeśli rano miałaby zejść niżej. Gdy SOC jest nie więcej niż 5 pkt nad progiem falownika w taniej porze, ładowanie z sieci startuje od bieżącej godziny, a nie dopiero w „najlepszej” (z uzasadnieniem w planie). Ładowanie wykona się samo tylko przy włączonym auto-stosowaniu planu.
- **Plan o 05:18 planował „następną noc”.** W ostatniej godzinie taniego okna planer uznawał, że bateria „wystarczy do rana” (np. „SOC 66% o 06:00”), bo liczył do 06:00 **jutra** (po całym dniu z PV), choć bateria miała 25% i do świtu zostały godziny. Teraz przy SOC tuż nad progiem falownika plan ładuje w tej ostatniej godzinie okna (05:00–06:00), a opis „wystarczy do rana” mówi, na którą dobę patrzy („jutro o 06:00”).

# BMS komp-dec — zmiany w 0.8.5 (z 0.8.4)

## Oszczędności (zakładka „Zysk i log”)
- Nowa sekcja **„💡 Oszczędności”**: koszt energii w trzech wariantach — **rzeczywistość** (zakup − sprzedaż z cenami z każdej godziny), **bez baterii** (dom bierze z sieci to, czego nie pokryje PV) i **bateria bez planera** (ładuje się tylko z nadwyżki PV i oddaje do domu, z tą samą pojemnością, sprawnością, progiem i mocami). Do wyboru: dziś, 30 dni, ten miesiąc, ten rok, od początku; wykres oszczędności dzień po dniu.
- Dane zbiera nowy dziennik godzinowy (co 10 s: zużycie, PV, import, eksport, ładowanie i rozładowanie baterii, średnie ceny). Liczy się **od dnia instalacji tej wersji** — wstecz nie ma danych godzinowych.
- Nowy sensor `sensor.bms_savings` (oszczędność w tym miesiącu wobec braku baterii, w atrybutach dzień / rok i „w tym planer”).

## Trafność prognoz i korekta PV
- Nowa sekcja **„🎯 Trafność prognoz”**: średni błąd prognozy PV (zapisywanej rano, od 6:00) i zużycia (wydanej dzień wcześniej), czy prognoza jest zawyżona czy zaniżona, błąd planu SOC godzina po godzinie i wykresy prognoza / wykonanie z 30 dni.
- **Korekta prognozy PV w planerze:** prognoza jest mnożona przez stosunek wykonania do prognozy z ostatnich 14 dni (co najmniej 5 dni z prognozą ≥ 1 kWh, przy małej liczbie dni ściągana do 1, granice 0,7–1,2). Domyślnie **włączona** — przełącznik `switch.bms_pv_forecast_correction`. Widać ją w „Plan zakłada” na karcie; wykresy prognozy PV pokazują nadal surową prognozę.
- Nowy sensor `sensor.bms_forecast_accuracy` (błąd prognozy PV z 30 dni).

## Koszt zużycia baterii w planerze
- Nowe ustawienia `number.bms_battery_price_pln` (cena baterii) i `number.bms_battery_cycles` (liczba cykli, domyślnie 6000). Koszt = cena / (cykle × pojemność) zł na każdą kWh przechodzącą przez baterię.
- Planer dolicza go przy ładowaniu z sieci (noc i południe, taryfy strefowe i dynamiczne), przy sprzedaży z baterii i w ocenie opłacalności sprzedaży; pomija to, co się nie opłaca, i pisze dlaczego. **Domyślnie cena = 0, czyli bez zmian w działaniu**, dopóki jej nie ustawisz.

## Sterowanie urządzeniami
- W edytorze urządzenia nowa część **„🎛 Sterowanie (opcjonalne)”**: przełącznik urządzenia (`switch` / `input_boolean`) i tryb — **przy nadwyżce PV** (moc urządzenia, od jakiego SOC) albo **w najtańszych godzinach planu** (ile godzin) — oraz dzienny limit pracy.
- Zabezpieczenia: stan zmieniany najwyżej co 10 minut, warunek musi trwać 5 minut; BMS wyłącza tylko to, co sam włączył; po ręcznym przełączeniu nie steruje urządzeniem do końca dnia; przy zaniku sieci nic nie włącza, a włączone przez siebie wyłącza; dzienny limit; po wyłączeniu sterowania wyłącza swoje urządzenia; każda akcja w dzienniku.
- Całość działa tylko przy włączonym **„Sterowaniu urządzeniami”** (`switch.bms_device_control`, przełącznik nad listą urządzeń) — **domyślnie wyłączone**. Na kafelku widać tryb, stan i powód.

## Diagnostyka i naprawy
- **🩺 Autotest** (Diagnostyka, za hasłem): sprawdza na żywo dane z falownika, wpisy kreatora i źródło encji sterujących, prognozę PV (Solcast / Forecast.Solar, suma godzinowa vs dzienna), ceny, wykrywanie zaniku sieci po napięciu L1, urządzenia (encje, przełączniki, czy wyszukiwanie nie podsuwa liczników falownika), plan, zapisane ustawienia i zgłoszenia. Tylko odczyt. Przycisk **„Kopiuj raport”** daje tekst do wysłania. Usługa `self_test` (administrator).
- **Naprawy w HA** (Ustawienia → Naprawy): brak danych z falownika > 10 min, brak ceny sprzedaży > 30 min, brak godzinowej prognozy PV > 2 h, auto-stosowanie przy wyłączonym zapisie do falownika. Zgłoszenia znikają same.
- **Pobierz diagnostykę** (Ustawienia → Urządzenia i usługi → BMS komp-dec → ⋮): konfiguracja, stan, plan, wynik sprawdzenia, dziennik, urządzenia, oszczędności. Adres i numer seryjny falownika, usługa powiadomień i hasła są ukryte.

## Naprawione
- **Ustawienia powiadomień znikały po restarcie HA** (także znaczniki wysłanych podsumowań, przez co po restarcie mogło przyjść drugie podsumowanie dnia). Stan integracji zapisywał się, ale przy wczytaniu brane były tylko klucze znane od wersji 0.6 — teraz wszystkie.
- Podpowiedzi przełączników w edytorze urządzenia nie pokazują przełączników falownika.

## Testy w repozytorium
- Testy logiki (29 plików, atrapy HA) i karty w przeglądarce (40 plików, Playwright) są w `tests/` i uruchamiają się na GitHubie przy każdej zmianie (akcja „Testy”). Lokalnie: `python tests/run_python.py`, `node tests/run_ui.js`.

# BMS komp-dec — zmiany w 0.8.4 (z 0.8.3)

## Urządzenia: wyszukiwanie liczników kWh w Home Assistant
- **Nowy przycisk „🔍 Wyszukaj urządzenia”** w zakładce Urządzenia (administrator). Integracja szuka encji z jednostką Wh / kWh / MWh, grupuje je po urządzeniu HA i do każdego dobiera encję mocy (W / kW) tego samego urządzenia. Gdy urządzenie ma kilka liczników, wybiera całkowity (ze statystykami, bez „dziś / miesiąc” w nazwie) — pozostałe są do wyboru na liście.
- **Propozycja dla każdego urządzenia:** nazwa (z urządzenia HA), pomieszczenie (z obszaru HA), kategoria odgadnięta z nazwy (pralka, bojler, pompa ciepła, ładowarka, lodówka…), aktualna moc, oznaczenia „panel Energia”, „niedostępne”, „bez historii” (encja bez `state_class` — historia sprzed dodania nie zostanie uzupełniona). Nazwę, kategorię, pomieszczenie i encje można zmienić przed dodaniem.
- **Urządzenia z panelu Energia** („Urządzenia indywidualne”) są na początku listy i od razu zaznaczone; ich encja mocy z panelu ma pierwszeństwo.
- **Pomijane:** encje BMS i falowników, liczniki domu z panelu Energia (sieć, PV, bateria) razem z ich urządzeniami, encje z konfiguracji BMS, prognozy PV, kopie liczników z Utility Meter, encje wyłączone i urządzenia już dodane. Pod listą widać, ile czego pominięto.
- **„Dodaj zaznaczone”** zapisuje urządzenia z domyślnymi ustawieniami kategorii (próg pracy, cykle, powiadomienia — do zmiany w „Edytuj”); działa limit 40 urządzeń. Wyszukiwanie niczego nie zapisuje samo — nowa usługa `devices_discover` (tylko administrator) zwraca propozycje.

# BMS komp-dec — zmiany w 0.8.3 (z 0.8.2)

- Dołączone lokalne kopie bibliotek wykresów (Chart.js 4.4.1 i chartjs-adapter-date-fns 3.0.0, licencja MIT) w `frontend/vendor/` — wykres „Przebieg mocy, SOC i cen” działa także wtedy, gdy przeglądarka nie ma dostępu do internetu.
- Działanie integracji i karty bez zmian.

# BMS komp-dec — zmiany w 0.8.2 (z 0.8.1)

- Integracja przygotowana do wydania na GitHubie (repozytorium `decyng11/bms_komp_dec`): manifest z adresem dokumentacji i zgłoszeń, plik `hacs.json`, automatyczne sprawdzanie kodu i budowanie paczki `bms_komp_dec.zip` przy każdym wydaniu.
- Działanie integracji i karty bez zmian względem 0.8.1.

# BMS komp-dec — zmiany w 0.8.1 (z 0.8.0)

Karta, rozpoznawanie encji, jeden kreator „wszystko na raz”, prognoza PV z Forecast.Solar i zużycie z dzisiejszego dnia w planie. Sterowanie falownikiem (komendy, zabezpieczenia) bez zmian; planer zmienia się tam, gdzie opisano niżej.

## Urządzenia (nowa zakładka „🔌 Urządzenia”)
- **Dodawanie bezpośrednio w karcie** (administrator): nazwa, ikona, pomieszczenie i **kategoria z 35 pozycji w 9 grupach** (ogrzewanie i chłodzenie, transport, kuchnia, pranie, woda i basen, elektronika, oświetlenie, warsztat i ogród, inne). Encja mocy (W/kW) i/lub energii (Wh/kWh/MWh) — wystarczy jedna: sama moc → integracja liczy kWh, sam licznik → moc z przyrostów (średnia z 5 min). Kategoria ustawia domyślne: od czego zależy zużycie (temperatura / dzień tygodnia / stałe), czy urządzenie jest elastyczne, czy pracuje cyklami, czy liczyć czuwanie, próg pracy, koniec cyklu i limit ciągłej pracy — wszystko do zmiany. Do 40 urządzeń; zapis w integracji (usługi `devices_get`, `devices_set`), wspólny dla wszystkich urządzeń i działający przy zamkniętej karcie. Nowy sensor `sensor.bms_devices` (moc na żywo).
- **Wykresy 1 dzień / 7 dni / 30 dni / 3 / 6 / 12 miesięcy:** słupki z podziałem na urządzenia i „resztę domu” (godzinowo, dziennie, tygodniowo, miesięcznie). Filtr: wszystkie, kategoria, pomieszczenie albo jedno urządzenie. **Historia sprzed dodania urządzenia** jest uzupełniana ze statystyk długoterminowych Home Assistanta (jeśli encja je zapisywała — encje z `state_class`).
- **Ranking i koszty:** kWh i koszt w zakresie, udział w zużyciu domu, średnia cena za kWh, pobór w czuwaniu (najniższa moc 1:00–5:00) i jego koszt roczny, cykle (liczba, średnie kWh, koszt i czas), skąd energia (PV / bateria / sieć — szacunek z bilansu domu), „do zaoszczędzenia” dla urządzeń elastycznych. Koszt liczony po cenie zakupu z sieci.
- **Porównanie miesięcy** (ten / poprzedni / ten sam rok temu, te same dni), **pomieszczenia**, **mapa godzin** (14 dni × 24 h) dla wybranego urządzenia, **eksport CSV**.
- **Plan dla elastycznych urządzeń:** najlepsze okno w planie 24 h — energia z nadwyżki PV liczona po cenie, którą dałaby jej sprzedaż, reszta po cenie zakupu.
- **Prognoza zużycia z podziałem na duże urządzenia** (≥ 15% zużycia domu, po co najmniej 14 dniach danych): „reszta domu” tym samym modelem + każde duże urządzenie własnym modelem (np. pompa ciepła — zależność od stopniodni). **Zastępuje zwykłą prognozę tylko wtedy, gdy na ostatnich 7 dniach była dokładniejsza** — w zakładce widać, czy jest używana i dlaczego.
- **Powiadomienia (nowa grupa „Urządzenia” w konfiguratorze):** koniec cyklu (czas, kWh, koszt), nietypowa praca (ciągła praca dłużej niż limit, zużycie dnia ponad 2× typowe), „uruchom teraz” (nadwyżka PV przy pełnej baterii albo najtańsza godzina taryfy dynamicznej — raz na dobę na urządzenie), wieczorny plan dla elastycznych urządzeń, nierozpoznany odbiornik w „reszcie domu” (raz w tygodniu), duży pobór przy zaniku sieci (z listą urządzeń). Powiadomienie o zaniku sieci pokazuje też, co teraz najwięcej pobiera. Przy każdym urządzeniu można wyłączyć jego powiadomienia.

## Naprawione: prognoza zużycia zawyżona przy zimnej pogodzie
- **Temperatura i pora roku były liczone dwa razy.** Model bierze średnią z ostatnich dni (już zimnych), a potem mnożył ją jeszcze przez poprawkę temperaturową liczoną od „ciepłego” poziomu i przez współczynnik sezonowy. W listopadzie dawało to prognozę wyższą o kilkadziesiąt procent (np. 13,3 kWh przy typowych 8–10). Teraz poprawki są **względne**: prognoza rośnie tylko wtedy, gdy prognozowany dzień jest zimniejszy niż dni, z których policzono średnią (i analogicznie dla miesiąca). Korekta obciążenia modelu (×0,88) przeliczy się sama w ciągu kilku dni.

## Powiadomienia: konfigurator (Diagnostyka → 🔔 Powiadomienia, za hasłem)
- **Każdy rodzaj osobno:** włącz/wyłącz, gdzie trafia (📱 telefon + HA albo 🏠 tylko HA), jak często najwyżej (od „każde” po „co 7 dni”) i czy może przyjść na telefon w ciszy nocnej. Przy części rodzajów jest próg (np. °C, kWh, zł/kWh, %). Przyciski „wszystkie / żadne” dla grupy, „Domyślne”, „Wyślij testowe”.
- **Cisza nocna** (np. 22:00–7:00, także przez północ): w tym czasie powiadomienia trafiają tylko do HA, a na telefon jedynie rodzaje z zaznaczonym „w ciszy” (domyślnie: alarm falownika, brak danych, zanik sieci, wysoka temperatura baterii).
- **Ustawienia zapisują się w integracji** (usługi `notify_settings_get`, `notify_settings_set`, `notify_test` — tylko administrator), więc działają przy zamkniętej karcie. Główny wyłącznik `switch.bms_notifications_enabled` działa jak dotąd.
- **31 rodzajów w 5 grupach** (domyślne ustawienia istniejących powiadomień bez zmian):
  - *Bateria:* niski stan, naładowana do pełna, ładowanie z sieci poniżej celu planu, wysoka i niska temperatura, spadek sprawności cyklu;
  - *Falownik:* alarm (Fxx), brak danych, zanik i powrót sieci, niepotwierdzona komenda, zmiana parametru po zapisie, zadziałanie zabezpieczenia, duży pobór z sieci;
  - *Ceny i plan:* brak cen RCE na jutro, niskie/ujemne ceny jutro, wysoka cena jutro (z planem sprzedaży), brak cen zakupu przy taryfie dynamicznej, brak prognozy PV, słaba prognoza PV (z planowanym ładowaniem z sieci), zużycie dziś ponad prognozę, codzienna propozycja harmonogramu, zmiana przez auto-stosowanie, plan niedostępny, pominięty start harmonogramu;
  - *Działanie:* start/koniec sprzedaży, start/koniec ładowania z sieci, reakcja na niską cenę, tryb burzowy (włączenie i wygaśnięcie);
  - *Podsumowania:* dnia, tygodnia, raport miesięczny.
- **Podsumowania z godzinami do wyboru:** dzienne (domyślnie 21:00: bilans zł, energia, SOC min/max, wykonane komendy, jutro: PV, zużycie i plan), tygodniowe (dzień i godzina; sumy 7 dni, porównanie z poprzednim tygodniem, najlepszy/najsłabszy dzień, sprawność), miesięczne (dzień 1–28 i godzina; raport z porównaniem do poprzedniego miesiąca). Dzienne i tygodniowe są domyślnie wyłączone.
- **Zmienione identyfikatory powiadomień w HA:** `bms_storm_on` → `bms_storm`, `bms_monthly_report` → `bms_summary_monthly`, `bms_schedule_proposal` → `bms_proposal` (ważne tylko, jeśli masz automatyzacje na nie).
- **Kreator instalacji** jest teraz sekcją Diagnostyki widoczną dopiero po podaniu hasła.

## Prognoza PV: Solcast albo Forecast.Solar (uniwersalnie)
- **Forecast.Solar działa w planie i na karcie.** Wcześniej planer i karta czytały prognozę godzinową tylko z atrybutów Solcasta, więc z Forecast.Solar plan liczył tak, jakby nie było słońca (np. „najniższy SOC 20% o 14:00”, pominięta blokada PV). Teraz prognoza godzinowa Forecast.Solar jest pobierana z Home Assistanta (ta sama funkcja, z której korzysta panel Energia), co 10 minut.
- **Kilka połaci** (kilka wpisów Forecast.Solar) jest sumowanych — godzinowo i w sumie dziennej.
- **Solcast ma pierwszeństwo**, gdy jest skonfigurowany; nic się dla niego nie zmienia.
- **Jednostki:** suma dzienna jest przeliczana z Wh / MWh na kWh według jednostki encji.
- **Karty wyglądają tak samo**, ale dane biorą z integracji (atrybuty `pv_hourly_today`, `pv_hourly_tomorrow`, `pv_daily`, `pv_forecast_source` w `sensor.bms_reserve_soc`): kafelki pogody z prognozą PV, „Produkcja PV dziś — rzeczywista vs prognoza”, „Plan dnia”, „Do rozładowania / naładowania”. Napisy „Solcast” zastąpione „prognoza PV” (ze źródłem w nawiasie). Ze starszą integracją karta czyta encje Solcast jak dotąd. Forecast.Solar w darmowej wersji daje tylko dziś i jutro, więc w widoku 7 dni dalsze dni są puste.
- **Diagnostyka:** nowy punkt „Prognoza PV godzinowa” (źródło i dni) z podpowiedzią, gdy jej brak.

## Plan: zużycie z dzisiejszego dnia
- **Godziny do północy liczone z tempa dnia.** Planer brał na każdą godzinę (także dzisiejszy wieczór i noc) prognozę na jutro. Teraz do północy używa tego, co dom zużyje jeszcze dziś: prognoza bieżąca (uwzględnia zużycie od rana) minus zużycie dotychczas, rozłożone według profilu godzinowego. Godziny jutra — jak dotąd z prognozy na jutro. To samo w dynamicznej rezerwie SOC.
- **Profil godzinowy osobno dla dni roboczych i wolnych** (weekendy i święta), gdy jest co najmniej 4 dni danego typu; inaczej profil ze wszystkich dni.
- **Linia „Plan zakłada”** pod wykresem planu: zużycie do północy (z dzisiejszego zużycia albo z profilu), jutro, PV jutro i źródło prognozy. Gdy brak prognozy godzinowej PV na jutro — czerwone ostrzeżenie.

## Karta
- **Nowy wykres bilansu dziennego** w „Bilans w PLN” i w raporcie miesięcznym: słupki z kwotą, daty pod spodem, przerywana linia „narastająco” z sumą w legendzie. Tekst ma stały rozmiar na telefonie i monitorze; przy wielu dniach kwoty są tylko przy najlepszym, najgorszym i ostatnim dniu.

## Ceny Pstryk
- **pstryk-ha-next** (Miosp, `sensor.pstryk_current_price`): czytnik rozumie listy `today_prices` / `tomorrow_prices` z cenami `gross` / `net` (zgodnie z ustawieniem „basis” tej integracji), a wykrywanie znajduje tę encję jako cenę zakupu. Integracje balgerion / kriskomp (`sensor.pstryk_current_buy_price` + `sensor.pstryk_json_buy`) działały i działają — sprawdzone na kształcie danych z ich kodu.

## Kreator „wszystko na raz” (nowe menu: Kreator)
- Jeden przepływ: **falownik → czekanie, aż jego encje się pojawią → dopasowanie encji z walidacją → wpis planera BMS**. Wcześniej trzeba było przejść dwa osobne kreatory.
- **Bezpieczny start:** zapis do falownika wyłączony, automatyczne stosowanie propozycji wyłączone. Włączasz je sam w konfiguracji.
- **Walidacja dopasowania:** sprawdza, że wymagane encje (bateria, PV, sieć, dom, SOC) istnieją, mają właściwą domenę i jednostkę (W / V / A / % / kWh). Błędne pola są wyświetlane z nazwą problemu, a podpowiedzi wskazujące na nieistniejące encje są usuwane zamiast zgadywane.
- Jeśli falownik nie uruchomi się w ciągu 40 s, wpis falownika jest usuwany (nie zostaje martwy wpis), a kreator pokazuje błąd.
- Dotychczasowe wejścia („BMS”, „Falownik”) zostają w menu.

- **Czekanie na prawdziwe odczyty.** Po dodaniu falownika kreator czeka (do 45 s), aż co najmniej 3 główne encje (SOC, PV, dom, bateria, sieć) mają wartość liczbową, a nie `unavailable`/`unknown`. Jeśli falownik jeszcze milczy, pokazuje ekran „Falownik jeszcze nie odpowiada”: „Zatwierdź” sprawdza ponownie (do 20 s) i nie dodaje drugiego wpisu.
- **Pojemność baterii z falownika** (podpowiedź, zawsze do poprawienia): najpierw encja „Battery Capacity” w kWh (działa tak samo dla baterii LV i HV), a gdy jej nie ma — przybliżenie z „Battery Capacity” w Ah × napięcie baterii, wyraźnie oznaczone w opisie jako przybliżenie. Wartości spoza 1–100 kWh są odrzucane.
- **Pole pojemności przyjmuje setne części** (np. 12,56). Wcześniej krok wynosił 0,5 kWh i formularz odrzucał 12,56 jako „Podaj poprawną wartość”.
- **Prognoza PV z Forecast.Solar:** kolejność to Solcast, potem Forecast.Solar (rozpoznawany po integracji i kluczu tłumaczenia, więc działa też z polskimi nazwami encji; warianty „remaining” i „hour” są pomijane). Dotyczy kreatora, nowej instalacji i „Wykryj encje ponownie”, które nie nadpisują prognozy, jeśli wskazana encja istnieje.
- **Diagnostyka:** ostrzeżenie, gdy własny szacunek pojemności z ładowania (co najmniej 3 pomiary) różni się od skonfigurowanej o więcej niż 30%. Pojemność nie jest podmieniana samodzielnie.

## Fazy L1/L2/L3 (falownik 3-fazowy)
- **Wykrywanie wszystkich faz:** napięcie, prąd i moc sieci oraz napięcie, prąd i moc domu dla L1, L2, L3 (18 ról). Wartości są dobierane po jednostce (V / A / W), więc napięcie nie trafia w pole prądu.
- **Poprawione domyślne nazwy L1** (`inverter_grid_l1_current`, `inverter_load_l1_voltage`, `inverter_load_l1_current`) — wcześniej nie pasowały do nazw z profilu Deye, stąd brak rozpoznania nawet L1.
- **Rozstrzyganie 1- i 3-fazowego profilu:** gdy dwa profile mają tyle samo trafień, wygrywa ten, którego liczba faz zgadza się z faktycznie znalezionymi encjami. Wcześniej falownik 3-fazowy bywał opisany jako „Deye hybrydowy 1-fazowy”.
- **Karta pokazuje wszystkie fazy** w szczegółach węzła sieci i domu („Napięcie L1 · L2 · L3” itd.); instalacja 1-fazowa wygląda jak dotąd.
- **Zapasowe liczenie mocy** (gdy łączna moc sieci/domu ≈ 0, a encje faz istnieją): suma mocy faz zamiast iloczynu U×I tylko z L1.

## Naprawione
- **Błąd przy usuwaniu wpisu** (`KeyError: 'bms_komp_dec'` w logu „Error unloading entry”): przy wyładowywaniu wpisu, dla którego dane integracji już nie istniały, wyjątek przerywał usuwanie.

## Karta: „Do rozładowania do X%”
- **Próg z falownika zamiast sztywnych 20%.** Karta bierze próg odcięcia z tego, co integracja już wyznacza: SOC wyłączenia z falownika plus SOC aktywnego programu Time of Use, albo wartość wpisaną ręcznie w „Próg odcięcia baterii w falowniku”. Źródło progu widać w podpowiedzi po najechaniu na nagłówek. Gdy integracja nie podaje progu, karta przyjmuje 20% i pisze „(domyślnie)”.
- **Wynik główny z obecnego poboru.** Czas liczony jest z aktualnego rozładowania baterii; gdy bateria się ładuje, z aktualnego zużycia domu (bez PV). Wcześniej karta liczyła tylko z prognoz, więc przy 631 W zużycia potrafiła pokazać „1 d 17 h”.
- **Prognoza jako druga, mniejsza linia** („wg prognozy z PV: …”), tylko gdy różni się od wyniku głównego. Symulacja uwzględnia zmianę progu w ciągu doby z programami ToU.
- **Nowy atrybut** `inverter_floor_hourly` (24 wartości) w `sensor.bms_reserve_soc`, niezapisywany w historii.

## Czego nie sprawdziłem
- Na prawdziwym HA i falowniku nie uruchamiałem. Testy działają na atrapach Home Assistanta i karty.
- **Forecast.Solar:** dane godzinowe pobieram funkcją `async_get_solar_forecast` z platformy energy Forecast.Solar (sprawdziłem jej kod w aktualnym Home Assistant). Na prawdziwym HA tego nie uruchamiałem; jeśli starsza wersja HA ma inną postać tej funkcji, diagnostyka pokaże „brak prognozy godzinowej”.
- **„Wybrano nieznaną encję”** na ekranie dopasowania: nie znam pewnej przyczyny. Dodane czekanie na odczyty usuwa najbardziej prawdopodobną (kreator szedł dalej przed pierwszym połączeniem z falownikiem), ale nie potwierdziłem tego na prawdziwym HA.
- **Pojemność:** wartość z falownika jest tylko podpowiedzią. Encja w kWh na Twoim falowniku może pokazywać szacunek, który różni się od naklejki baterii — porównaj przed zatwierdzeniem. Przybliżenie Ah × napięcie jest mniej pewne, zwłaszcza dla HV.
- **Kreator:** zakłada, że HA utworzy wpis falownika przez `flow.async_init` i że wpis osiągnie stan „loaded”. Tego nie da się sprawdzić poza prawdziwym HA — to pierwsza rzecz do obejrzenia na serwerze testowym.
- **„Mylenie” encji** zgłoszone przez użytkownika nie zostało odtworzone w całości; poprawiłem to, co znalazłem (jednostki faz, nazwy L1, remis 1-/3-fazowy).
- Pojemność baterii bierze się z `capacity_kwh`; gdy jest zła, wynik ETA będzie zły.

# BMS komp-dec — zmiany w 0.8.0 (z 0.7.0)

Zawiera wszystko z 0.7.0 (falownik dodawany bezpośrednio, eksperymentalnie) i wcześniejszych wersji. **Istniejąca instalacja z taryfą strefową (np. G12w) działa po aktualizacji dokładnie tak samo jak w 0.7.0** — sprawdzone testem porównującym obie wersje na 900 losowych scenariuszach (zero różnic w propozycjach i planie). Nowe funkcje włączasz sam w konfiguracji.

## Ceny zakupu i sprzedaży z innych integracji (Pstryk, RCE PSE, inne)
- **Wspólny czytnik cen** dla sprzedaży i zakupu. Rozumie listy cen godzinowych i 15-minutowych (uśrednia do godziny), w zł/kWh i zł/MWh, ze znacznikami czasu `time` / `start` / `dtime` / `period_start` i cenami `price` / `value` / `rce_pln` / `cena`. Obsługuje m.in. `prices_today` / `prices_tomorrow` / `prices` (obie integracje Pstryk wg ich dokumentacji), `raw_today` / `raw_tomorrow` (Nord Pool) i listy RCE PSE.
- **Ochrona przed pomyleniem stron:** encja, której nazwa wskazuje na zakup (`buy`, `zakup`, `import`, `g12`, `taryf`…), nigdy nie jest zgadywana jako źródło cen sprzedaży. Jeśli sam wskażesz taką encję jako cenę sprzedaży, zostanie użyta.
- **Wykrywanie encji cen:** przy nowej instalacji i przy „Wykryj encje ponownie”, gdy wskazana encja nie istnieje, brana jest pierwsza znana: dla sprzedaży RCE PSE, potem Pstryk; dla zakupu G12w (energy_hub), potem Pstryk.
- **Pstryk (wariant kriskomp):** gdy encja zakupu to `sensor.pstryk_current_buy_price`, pełna lista cen jest brana z `sensor.pstryk_json_buy`. Według dokumentacji Pstryka ta encja jest opcjonalna; jeśli jej nie widzisz, włącz ją w ustawieniach integracji Pstryk.

## Taryfa dynamiczna w planerze
- **Nowe pole „Tryb taryfy”:**
  - **strefowa:** stałe okna szczytu, jak dotąd;
  - **auto:** ceny godzinowe, gdy encja zakupu je podaje i mają w dobie co najmniej 4 różne poziomy; lista G12w z 2 poziomami zostaje strefowa;
  - **dynamiczna:** zawsze ceny godzinowe.
  Istniejące wpisy zostają na „strefowej”, nowe instalacje startują z „auto”. Zmiana: Ustawienia → Urządzenia i usługi → BMS komp-dec → Konfiguruj.
- **Okna szczytu liczone każdego dnia z cen zakupu:** szczyt to godziny droższe niż najtańsze godziny doby po stratach cyklu baterii (+0,05 zł). Drobne skoki ceny (< 10% największego szczytu) są pomijane. Okien jest najwyżej dwa, bo planer ma dwa zestawy sprzedaży i jedno okno południowe. Dzień bez pełnej listy cen (np. jutro przed publikacją) używa okien z konfiguracji.
- **Ładowanie z sieci w najtańszych godzinach przed szczytem**, a nie „tuż przed szczytem”. Cel ładowania uwzględnia zużycie domu między końcem ładowania a początkiem szczytu. Ładowanie jest pomijane, gdy różnica cen nie pokrywa strat cyklu. To samo dotyczy doładowania w południe (zestaw 2).
- **Sprzedaż z baterii:** każdy zestaw bierze okno szczytu z dnia, którego dotyczy, bo jutro okna mogą być inne niż dziś.
- **Bez uczenia „szczyt/noc” z jednej ceny:** przy taryfie dynamicznej planer nie uczy się dwóch cen z bieżącej ceny zakupu; koszty liczy z cen godzinowych.
- **Karta:**
  - tabela cen pokazuje dokładnie te ceny, których używa planer (w zł/kWh), a przy taryfie dynamicznej także drugą tabelę z cenami zakupu;
  - wykres historii używa skonfigurowanej encji ceny sprzedaży zamiast stałej `sensor.rce_pse_cena`;
  - opis decyzji planera mówi, czy taryfa jest dynamiczna.
- **Diagnostyka (kreator):** pokazuje tryb taryfy i źródło cen zakupu. Błąd, gdy tryb jest „dynamiczny”, a encja zakupu nie podaje cen godzinowych.

## Tryb bezpośredni (poprawki do 0.7.0)
- **Odczyt kontrolny po zapisie tylko dla rejestrów czytanych kodem 3.** Około 29 encji w profilach Kstar, Sofar hybrid i Hinen czyta wartość kodem 4 i mogło dostać fałszywe „falownik nie przyjął wartości”. Deye tego nie dotyczyło.
- **Niebezpieczne przyciski z profili** (np. Afore „Factory reset”, „Clear records”, „Restart”; Kstar „Restart”) są domyślnie wyłączone w rejestrze encji. Włączasz je świadomie.
- **Diagnostyka ostrzega** (błąd z instrukcją), gdy encje sterujące planera należą do falownika dodanego bezpośrednio, który ma wyłączony zapis — wtedy komendy BMS nie zmieniają jego ustawień.
- **Odporność na uszkodzone i obce ramki z sieci:** krótkie i błędne ramki są pomijane bez błędów w logu; po powrocie poprawnych odpowiedzi odczyt działa dalej.
- **DNS i listowanie katalogu profili poza pętlą zdarzeń HA** (wcześniej mogły ją na chwilę blokować).
- **Walidacja nazwy profilu** z ustawień wpisu: tylko plik z folderu definicji albo z `custom/`, bez `..` i ścieżek bezwzględnych.

## Poprawki błędów (dotyczą też 0.7.0 i starszych)
- **Stan „nan” / „inf” w encji ceny zakupu** zapisywał się jako nauczona cena taryfy i dawał NaN w planie i na karcie. Teraz takie wartości są odrzucane, także przy wczytywaniu zapisanych cen.

## Bezpieczeństwo — wynik przeglądu
- **Kod:** brak `eval`, `exec`, `pickle`, `subprocess` i podobnych. Pliki YAML są wczytywane bezpiecznie (`safe_load`). Część Python nie łączy się z internetem; w trybie bezpośrednim rozmawia tylko z loggerem (TCP 8899 i rozgłoszenie UDP).
- **Usługi:** magazyn Diagnostyki, kontrola zapisu i kreator wymagają administratora; dane wejściowe są sprawdzane, a magazyn ma limity rozmiaru.
- **Karta:** test ze złośliwym HTML wstrzykniętym we wszystkie encje i odpowiedzi usług przechodzi; nowe tabele cen też.
- **Ryzyka, które zostają (nie da się ich usunąć w samej integracji):**
  - Wykres historii pobiera Chart.js z cdn.jsdelivr.net bez sprawdzania integralności. Diagnostyka ostrzega, dopóki nie wgrasz 2 plików do `frontend/vendor/` (instrukcja w `README.txt` w tym folderze). Nie mogłem ich dołączyć do paczki, bo w moim środowisku pobieranie z npm i CDN jest zablokowane, a nie dołączam plików, których nie potrafię sprawdzić.
  - Hasło Diagnostyki to blokada przed przypadkową zmianą, nie zabezpieczenie: skrót hasła jest w pliku karty, który HA udostępnia bez logowania, a każdy zalogowany użytkownik HA i tak może zmieniać encje falownika. Nie używaj tam hasła, którego używasz gdzie indziej.
  - Protokół Solarman V5 nie ma uwierzytelnienia ani szyfrowania: każde urządzenie w sieci lokalnej może rozmawiać z loggerem. Tak samo jest w ha-solarman.

## Czego nie sprawdziłem
- **Pstryk i RCE PSE:** struktury encji zbudowałem z dokumentacji tych integracji (README), nie z prawdziwych encji. Sprawdź w Diagnostyce wiersz „Taryfa” i tabelę cen na karcie. Jeśli coś się nie zgadza, przyślij atrybuty encji z Narzędzia deweloperskie → Stany.
- **Taryfa dynamiczna:** sprawdzona na danych testowych (ceny podobne do TGE, brak cen jutra, zmiana czasu, dane losowe). Na prawdziwych cenach przez kilka dni nie działała. Zacznij od trybu „auto” z wyłączonym „Auto-stosowaniem”, żeby najpierw oglądać propozycje.
- **Prawdziwe HA, logger i telefon:** nic z tego nie było uruchamiane na prawdziwym sprzęcie. Wszystko sprawdzone na atrapach HA i symulatorze loggera.

## Testy
- **Nowe:**
  - taryfa dynamiczna (56 sprawdzeń, m.in. najtańszy blok ładowania sprawdzany siłowo, SOC o początku szczytu, okna per dzień, dane losowe, wstrzyknięty NaN);
  - równoważność ze starą wersją dla taryfy strefowej (3 × 300 scenariuszy);
  - złośliwy logger (losowe bajty, ucięte ramki, złe sumy, ogromne długości, zalew danych);
  - tabela cen na karcie (w tym próba wstrzyknięcia HTML).
- **Mutacje:** testy wykrywają celowe uszkodzenia nowych funkcji (11 wariantów).
- **Regresja:** planer, karta, tryb bezpośredni, tłumaczenia, fuzz i lint bez nowych błędów. Jedyne znane odstępstwo: „historia alarmów” w `diag_prefix_test`, występuje od wcześniej.

# BMS komp-dec — zmiany w 0.7.0 (z 0.6.8) — EKSPERYMENTALNE

Zawiera wszystko z 0.6.8 (ostrzeżenia o zasobach karty), 0.6.7 (dwa wykresy godzinowe) i wcześniejsze. **Planer BMS i karta działają jak w 0.6.8** — nowością jest opcjonalny tryb, w którym falownik dodajesz bezpośrednio w tej integracji, bez integracji ha-solarman. Jeśli go nie dodasz, nic się u Ciebie nie zmienia (poza dwiema poprawkami z sekcji „Poprawki”).

## Falownik dodawany bezpośrednio (odczyt i zapis)
- **Dodawanie:** Ustawienia → Urządzenia i usługi → Dodaj integrację → BMS komp-dec → menu: „Planer BMS” albo „Falownik połączony bezpośrednio”. Gdy planer BMS już jest, od razu otwiera się formularz falownika. Można dodać kilka falowników (każdy ma własny adres i nazwę), ale planer BMS korzysta z jednego — tego, który najlepiej pasuje do jego ról (SOC, PV, sieć, dom).
- **Formularz:** adres IP loggera (podpowiadany z wyszukiwania UDP w sieci), port (domyślnie 8899), transport (Solarman V5 przez TCP, Modbus TCP, Modbus RTU przez TCP), profil („Auto” albo jeden z 30 dołączonych), „Zezwól na zapis do falownika” oraz zwinięta sekcja opcji dodatkowych (wariant profilu, liczba MPPT, faz i pakietów baterii, napięcie nominalne i żywotność baterii, adres Modbus). Te same pola są w „Konfiguruj” przy wpisie falownika.
- **Wszystkie profile z ha-solarman — 30 plików, bez zmian:** Afore (2MPPT, BNTxxxKTL-2MPPT, hybrid), Anenji hybrid, Astro-Energy micro, Chint CPS SCE-TL, Deye (hybrid, micro, 3-fazowy, string), Hinen hybrid, INVT XD-TL, Kstar hybrid, Maxge string, Megarevo R-3H, Pylontech Force, Renon IFL, Sofar (G3, G3 HYD, hybrid, string), Solarman DTSD422-D3 (licznik), Solis (1P-5G, 3P-4G, 3P-5G, hybrid, S6-GR1P), SRNE ASF, Swatten SIH-TH, TSUN TSOL-MS. Pliki są identyczne z repozytorium ha-solarman (stan z 4.11.2026), własne profile można dodać do `config/custom_components/bms_komp_dec/direct/inverter_definitions/custom/`.
- **Odczyt i zapis przez encje:** sensor, binary_sensor, number, select, switch, time, datetime, button — tak jak w ha-solarman. Dla Deye hybrid to m.in. tryb pracy, prąd ładowania, Time of Use, programy 1–6 (godziny, SOC, ładowanie). Encje mają angielskie nazwy z profilu (jak w ha-solarman po angielsku), więc planer rozpoznaje je tak samo jak encje ha-solarman.
- **Autodetekcja Deye:** typ falownika z rejestru 0x0000 wybiera profil (hybrid / string / micro / 3-fazowy) i ustawia liczbę MPPT, faz i pakietów baterii.
- **Planer:** encje falownika dodanego bezpośrednio są dla wykrywania encji (kreator, „Wykryj encje ponownie”, próg odcięcia baterii) traktowane jak encje ha-solarman.

## Bezpieczeństwo zapisu (różnice względem oryginału ha-solarman)
- **Zapis jest domyślnie wyłączony** i włącza się osobno dla każdego falownika (pole „Zezwól na zapis”). Przy wyłączonym zapisie próba zmiany wartości kończy się czytelnym błędem, a do loggera nie wychodzi żadna ramka zapisu.
- **Odczyt kontrolny po każdym zapisie** (jedno ponowienie po 0,5 s). Jeśli falownik nie przyjął wartości (zakres, tryb, blokada), encja zgłasza błąd z odczytaną i oczekiwaną wartością i **nie pokazuje** wartości, której falownik nie ma.
- **Brak usług „zapisz dowolny rejestr”** — zapis przechodzi wyłącznie przez encje i ich zakresy z profilu.
- **Nic nie zmienia ustawień loggera:** usunięte zostały przełączniki chmury Solarman, trybu pracy loggera, punktu dostępowego i restartu oraz wszystkie żądania HTTP do jego strony. Integracja używa z loggerem tylko portu 8899 i wyszukiwania UDP (adres, MAC, numer seryjny).

## Poprawki (dotyczą też użytkowników bez trybu bezpośredniego)
- **Tłumaczenia kreatora nigdy nie działały:** pliki `en.json`, `pl.json` i `strings.json` leżały obok kodu, a Home Assistant czyta tłumaczenia integracji niestandardowych tylko z folderu `translations/`. Przeniesione tam (po polsku i angielsku); przy okazji dopisane brakujące etykiety 19 pól formularza planera (napięcia, prądy i moce faz, temperatura baterii, PV1/PV2) oraz teksty błędów w oknie „Konfiguruj”. **Po aktualizacji formularze mogą wyglądać inaczej niż dotąd (będą miały opisy zamiast nazw pól).**
- **Sprzątanie starych encji BMS** przy starcie planera usuwałoby każdą encję platformy `bms_komp_dec` bez prefiksu BMS — czyli także encje falownika dodanego bezpośrednio. Teraz je pomija (wykryte przy przeglądzie, zanim trafiło do Ciebie).
- Manifest: dodana zależność `network` (wyszukiwanie loggera po UDP).

## Co musisz wiedzieć przed testem
1. **Logger zwykle przyjmuje jedno połączenie lokalne naraz** (to ogólna wiedza o loggerach Solarman, nie sprawdzona na Twoim egzemplarzu). Na czas testu **wyłącz** wpis ha-solarman dla tego falownika (Ustawienia → Urządzenia i usługi → ha-solarman → ⋮ → Wyłącz), inaczej połączenia będą sobie przeszkadzać.
2. **Nazwij falownik inaczej niż w ha-solarman** (np. „Falownik test”), żeby identyfikatory encji się nie zderzyły (`_2`). Zmieni to ID encji względem Twoich obecnych — ustawienia BMS wskazujące na `sensor.inverter_…` trzeba będzie przestawić (kreator: „Wykryj encje ponownie”).
3. **Kolejność:** najpierw sam odczyt (porównaj kilka wartości z aplikacją falownika), dopiero potem włącz „Zezwól na zapis” i zmień **jedną** mało groźną wartość (np. prąd ładowania baterii), po czym sprawdź ją w falowniku.
4. **Pełny restart Home Assistanta** po wgraniu (zmienił się manifest i dodano nowe pliki).
5. Logi: `logger:` → `logs:` → `custom_components.bms_komp_dec.direct: debug`. Niezgodność po zapisie (falownik nie przyjął wartości) trafia do logu jako ostrzeżenie.
6. Wycofanie: **najpierw usuń wpis falownika**, potem ewentualnie wróć do 0.6.8 — starsza wersja nie zna wpisów falowników i potraktowałaby taki wpis jak drugi planer BMS. Planer BMS nie zależy od wpisu falownika, więc jego usunięcie niczego w planerze nie psuje.

## Czego NIE sprawdziłem (uczciwie)
- **Żadna marka nie była testowana na prawdziwym sprzęcie ani w prawdziwym Home Assistancie.** Warstwa komunikacji została sprawdzona na symulatorze loggera, który napisałem na podstawie kodu klienta ha-solarman — dowodzi, że okablowanie, rejestry, skalowanie i zapis działają zgodnie z tym kodem, ale **nie** że prawdziwy logger i falownik odpowiedzą tak samo. Kreator, rejestr encji i tłumaczenia sprawdziłem na atrapach HA napisanych na podstawie jego kodu.
- Dla wszystkich 30 profili sprawdziłem tylko wartości proste (jeden rejestr × skala; 479 wartości). Listy wyboru, walidację, maski bitów i wartości z kilku rejestrów sprawdzałem dokładniej tylko na profilu Deye hybrid (odczyt SOC; zapis prądu ładowania, trybu pracy i godziny programu 1).
- Nie wiem, jak zachowa się Twój logger przy dwóch połączeniach, ani jak szybko zwraca odpowiedzi przy pełnym profilu.
- Kod klienta, parser i warstwa encji pochodzą z ha-solarman (licencja MIT) i pysolarman (MIT), a dołączony klient Modbus uModbus ma licencję MPL-2.0 — pliki licencji leżą w `direct/`.

## Testy
- Nowe testy (wszystkie przechodzą; celowe uszkodzenia kodu są wykrywane): statyczny import i brak niezdefiniowanych nazw we wszystkich plikach trybu bezpośredniego i wczytanie 30 profili dla trzech zestawów parametrów; klient na symulatorze (V5 i Modbus TCP, odczyt kodów 3/4, zapis 6/16, wyjątek Modbus, jedno połączenie, numer seryjny z odpowiedzi); urządzenie (odczyt wartości prostych ze wszystkich 30 profili, autodetekcja Deye dla każdego typu, blokada zapisu, odczyt kontrolny, odrzucenie zapisu przez falownik, ponowienie po zgubionej odpowiedzi); koordynator i wszystkie platformy encji; kreator (menu, duplikaty, opcje); wykrywanie encji przez planer; sprzątanie encji; tłumaczenia.
- Regresja planera BMS, fuzz, lint i testy karty w przeglądarce bez zmian w wynikach (jedyne znane odstępstwo: test „historia alarmów” w `diag_prefix_test` — występuje od wcześniej i nie dotyczy tej wersji).

# BMS komp-dec — zmiany w 0.6.8 (z 0.6.7)

Zawiera wszystko z 0.6.7 (dwa wykresy godzinowe „dziś” i „jutro”), 0.6.6, 0.6.5 i wcześniejsze. **Ta wersja nie zmienia wyglądu karty ani planera.** Dotyczy wyłącznie tego, jak integracja podaje przeglądarce adres pliku karty — i co zapisuje w logu, gdy to się nie uda.

## Po co ta zmiana
Po wgraniu 0.6.7 na ekranie telefonu zostawał stary wykres. Na liście zasobów dashboardu (Ustawienia → Pulpity → ⋮ → Zasoby) były dwa wpisy: `/bms_komp_dec/bms-panel.js?v=0.6.1.…` (adres z wersji 0.6.1, który nigdy się nie zaktualizował) oraz stara ręczna kopia `/local/bms-panel-final.js`. Ten sam adres = przeglądarka, aplikacja albo Cloudflare mają prawo podać starą kopię z pamięci podręcznej, a przy dwóch kopiach karty wygrywa ta załadowana jako pierwsza (druga jest po cichu ignorowana — `customElements.define` nie zgłasza błędu).

Integracja miała podmieniać adres na `?v=<wersja>.<data pliku>` przy każdej aktualizacji, ale **gdy się to nie udawało, błąd był zapisywany tylko na poziomie debug — czyli niewidoczny**. Dlaczego aktualizacja adresu nie zadziałała u Ciebie, nie wiem; ta wersja ma to ujawnić w logu, nie naprawia przyczyny na ślepo.

## Co się zmieniło
- **Nieudana aktualizacja lub dodanie zasobu → OSTRZEŻENIE w logu** (wcześniej debug), z obecnym adresem, docelowym adresem i przyczyną (razem ze śladem wyjątku). Tak samo nieudane wczytanie listy zasobów.
- **Druga, stara kopia karty na liście zasobów → OSTRZEŻENIE** z jej adresem i podpowiedzią, gdzie ją usunąć. Rozpoznawane są adresy zawierające `bms-panel` lub `bms_panel` (wielkość liter bez znaczenia) inne niż adres integracji. **Integracja niczego sama nie usuwa** — to Twój wpis.
- **Zasób karty wpisany na liście więcej niż raz → OSTRZEŻENIE**; aktualizowany jest pierwszy wpis.
- Tryb YAML (brak zasobów w storage) → komunikat informacyjny, że karta ładuje się przez `add_extra_js_url`.
- Poprawna aktualizacja → komunikat informacyjny „zaktualizowano zasób … → …”.
- **Uwaga o widoczności logu:** domyślnie Home Assistant pokazuje w logu tylko ostrzeżenia i błędy. Komunikaty informacyjne (udana aktualizacja, tryb YAML) zobaczysz dopiero po dodaniu w `configuration.yaml`: `logger:` → `logs:` → `custom_components.bms_komp_dec: info`. Ostrzeżenia z listy wyżej są widoczne zawsze.

## Co musisz zrobić ręcznie (wersja nie zrobi tego za Ciebie)
1. Ustawienia → Pulpity → ⋮ → Zasoby: **usuń `/local/bms-panel-final.js`**, jeśli nadal tam jest.
2. Pełny restart Home Assistanta (nie samo przeładowanie integracji — przeładowanie nie wczytuje na nowo kodu Pythona ani nie podmienia adresu zasobu).
3. Aplikacja: zamknij ją całkiem i otwórz ponownie; w razie potrzeby Ustawienia aplikacji → Rozwiązywanie problemów → Zresetuj pamięć podręczną interfejsu.
4. Po restarcie wpis na liście zasobów powinien mieć `?v=0.6.8.<liczba>`. Jeśli nie ma — poszukaj w logu linii zawierających „BMS” i przyślij je.

## Testy
- Nowy `test_resources`: 34 sprawdzenia na atrapie kolekcji zasobów — dodanie wpisu, aktualizacja ze starego adresu `?v=0.6.1`, aktualny adres bez zmian, nieudana aktualizacja / utworzenie / wczytanie (ostrzeżenie + ślad wyjątku), niewczytana kolekcja, druga kopia karty (kilka wariantów adresu, obce karty i CSS bez ostrzeżenia, brak automatycznego usuwania), duplikat, `lovelace` jako obiekt lub słownik, tryb YAML, błąd przy odczycie listy, rejestracja od razu (HA działa) i po zdarzeniu startu (HA startuje). Celowe uszkodzenia kodu (wyłączone ostrzeżenia, brak aktualizacji, brak wykrywania kopii, brak `exc_info`, brak wczytania kolekcji, rozróżnianie wielkości liter) są wykrywane.
- **Zweryfikowane tylko na atrapie** zasobów Lovelace napisanej na podstawie kodu Home Assistanta (nie uruchamiałem prawdziwego HA). Nie sprawdziłem, czy w Twojej wersji HA nazwy metod kolekcji zasobów są takie same — jeśli nie, w logu pojawi się ostrzeżenie z przyczyną.

# BMS komp-dec — zmiany w 0.6.7 (z 0.6.6)

Zawiera wszystko z 0.6.6 (wykres godzinowy z linią, zmiana czasu, odporność planera), 0.6.5, 0.6.4 i wcześniejsze. **Po wgraniu zrestartuj Home Assistanta (nowy atrybut sensora), a w przeglądarce odśwież kartę (Ctrl+F5); w aplikacji mobilnej: Ustawienia aplikacji → Rozwiązywanie problemów → Zresetuj pamięć podręczną interfejsu.**

## Dwa wykresy godzinowe: „dziś” i „jutro” (Wykresy)
- **Prognoza godzinowa — dziś** (nowy, nad wykresem jutra):
  - słupki: prognoza zużycia na dziś godzina po godzinie (szczyty ≥ 70% maksimum na bursztynowo);
  - miętowa linia: rzeczywiste zużycie zakończonych godzin; bieżąca godzina oznaczona „teraz”; w godzinach bez pełnego pomiaru (np. restart HA) linia jest przerwana;
  - nagłówek: „Dziś do 15:00: 5.1 kWh (prognoza 4.9) · cały dzień: prognoza 9.2 kWh” — porównanie dotyczy **tych samych godzin**; przy lukach w pomiarze: „Dziś (13 godz. z pomiarem): …”;
  - tabela: Godz. / Prog. / Rzecz. / Różn. (w Wh). „Różn.” porównuje teraz rzeczywiste zużycie z prognozą **na ten sam dzień** (w 0.6.6 porównywało z profilem na jutro).
- **Prognoza godzinowa — jutro:** sama prognoza (słupki + tabela Godz. / Jutro), **bez linii „dziś”** — linia jest tylko na wykresie dzisiejszym.
- Wspólne: równe kroki osi, oś godzin co 1 h (szeroki ekran) lub co 2–3 h (wąski), tabela pod wykresem dobiera układ (24 kolumny → 2 × 12 → 3 × 8) i rozmiar czcionki tak, by nic się nie ucinało; jasny i ciemny motyw. Kolumna etykiet w tabeli i lewy margines wykresu mają 46 px (było 40), żeby zmieściło się „Rzecz.”; etykiety „Prog.” i „Rzecz.” są skrótami — wyjaśnia je legenda.
- **Backend:** nowy atrybut `hourly_forecast_today` w `sensor.bms_load_forecast` = średni profil godzinowy × prognoza „wydana” na dziś (ta sama liczba co pozycja „Dziś” w tabeli prognoz; stała w ciągu dnia). Gdy nie ma wpisu wydanej prognozy, używany jest model bez korekty na żywo.
- **Czego ten wykres nie robi:** słupki dzisiejsze **nie** uwzględniają „tempa dnia” (korekty na podstawie zużycia do tej pory) — to celowe, żeby porównanie z rzeczywistością było uczciwe. Po północy do średniego profilu dochodzi profil z wczoraj, więc kształt słupków „dziś” może się nieznacznie różnić od tego, co wczoraj pokazywał wykres „jutro”.

## Testy
- `hourly_chart_test`: 86 sprawdzeń (w 0.6.6: 77) — oba wykresy na jednej stronie, brak linii na wykresie jutra (sprawdzane na pikselach), niezależność danych dziś/jutro, tabela pod słupkami, luki, śmieci w danych, ponowne rysowanie (zmiana godziny rysuje tylko „dziś”; zmiana szerokości i motywu — oba), brak ucinania komórek 300–1100 px. Cztery nowe celowe uszkodzenia kodu są wykrywane (linia na jutrze, prognoza jutra na wykresie dziś, reset pamięci podręcznej, suma prognozy dla tych samych godzin).
- `test_hourly_today`: 25 sprawdzeń (7 nowych dla `hourly_forecast_today`: suma = prognoza wydana, kształt z profilu, niezależność od prognozy na jutro, zmiana wydanej prognozy, brak profili, JSON).
- **Zweryfikowane tylko w środowisku testowym** (Chromium z atrapą HA), nie w prawdziwym HA ani w aplikacji mobilnej; wygląd z Twoimi danymi i czcionkami telefonu zobaczysz dopiero po wgraniu.

# BMS komp-dec — zmiany w 0.6.6 (z 0.6.5)

Zawiera wszystko z 0.6.5 (Diagnostyka: ładowanie modułów), 0.6.4 (planer: ładowanie na noc), 0.6.3, 0.6.2 i 0.6.1. **Po wgraniu zrestartuj Home Assistanta (zmiany w Pythonie i nowy atrybut sensora), a w przeglądarce odśwież kartę (Ctrl+F5); w aplikacji mobilnej: Ustawienia aplikacji → Rozwiązywanie problemów → Zresetuj pamięć podręczną interfejsu.**

## Wykres „Prognoza godzinowa” (Wykresy → Profil godzinowy jutra) — wersja C z linią „dziś”
- **Słupki:** prognoza zużycia na jutro, godzina po godzinie; godziny szczytu (≥ 70% maksimum) bursztynowe.
- **Linia „dziś”:** rzeczywiste zużycie dziś dla zakończonych godzin, rysowana na słupkach jutra (miętowa, z ciemnym obrysem, czytelna w obu motywach). Bieżąca godzina jest podświetlona i opisana „teraz”. Linia jest **przerwana tam, gdzie nie było pełnego pomiaru** (np. HA był zrestartowany w tej godzinie) — zamiast pokazywać zaniżoną wartość.
- **Czytelność:** oś pionowa ma równe kroki (np. 0,2 / 0,4 / 0,6 / 0,8) zamiast przypadkowych wartości; liczby nad słupkami usunięte (zasłaniały się); oś godzin co 1 h na szerokim ekranie, co 2–3 h na wąskim.
- **Tabela pod wykresem (Wh):** Godz. / Jutro / Dziś / Różn. Na szerokim ekranie 24 kolumny dokładnie pod słupkami. Układ jest dobierany do szerokości i najdłuższej liczby tak, żeby nic się nie ucinało: 24 kolumny → 2 bloki po 12 → 3 bloki po 8. **Na typowym telefonie wychodzą 3 bloki po 8 (nie 2 × 12 jak w makiecie)**, bo wartości czterocyfrowe, jak „+110” lub „1200”, nie mieściły się w 12 kolumnach. Gdy liczby są krótkie, na telefonie jest 2 × 12. Blok bez żadnych danych z dziś nie pokazuje pustych wierszy.
- **Nagłówek:** „Jutro: 9.2 kWh · dziś do 15:00: 5.1 kWh”; przy lukach w pomiarze: „dziś (13 godz. z pomiarem): …”.
- **Uwaga co do „Różn.”:** porównuje rzeczywiste zużycie dziś z **profilem godzinowym prognozy na jutro** (nie z prognozą wydaną na dziś), więc to orientacyjna miara „czy dziś jest podobnie jak zakładam na jutro”.
- Gdy nie ma danych „dziś” (np. tuż po północy), wykres wygląda jak wcześniej — same słupki, bez linii i bez wierszy „Dziś/Różn.”.
- **Backend:** `sensor.bms_load_forecast` ma nowe atrybuty `hourly_today` (24 wartości w kWh; `null` dla godziny bieżącej, przyszłych i tych bez pełnego pomiaru) oraz `hourly_today_hour`. Pokrycie pomiaru (ile sekund każdej godziny faktycznie zmierzono) jest zapisywane razem z akumulatorem; zapis sprzed 0.6.6 nie zna pokrycia, więc przyjmowane są pełne godziny — **pierwszego dnia po aktualizacji godzina, w której HA był restartowany, może wyjść zaniżona**. W dniu jesiennej zmiany czasu godzina 02:00 (występuje dwa razy) pokazywana jest jako średnia z obu.

## Planer i monitor: zmiana czasu (23 / 25 godzin)
- **Objaw potencjalny:** w dni zmiany czasu ceny RCE mają 23 lub 25 wartości zamiast 24, a lista cen przypisana „po kolei” przesuwała godziny o 1 po 02:00 (cena z 03:00 trafiała na 02:00 itd.); kontrola „ceny RCE na jutro” w monitorze i w Diagnostyce uznawała 23 godziny za brak danych.
- **Naprawa:** pozycje na liście są mapowane na godziny lokalne według faktycznych przesunięć UTC (wiosną dzień ma 23 godziny, jesienią 25, a podwójna godzina 02:00 jest uśredniana); kontrola oczekuje 23 / 24 / 25 godzin zależnie od dnia. Najbliższa zmiana czasu: 28 marca 2027; ta z 25 października 2026 już minęła, więc nie miałem jak sprawdzić na prawdziwych danych.

## Planer: odporność na dziwne wartości z czujników
Test losowy (setki scenariuszy: „nan”, „inf”, tekst, ujemne wartości, zerowa pojemność baterii, urwane listy cen, dzień zmiany czasu) znalazł te miejsca:
- stan **„nan” / „inf”** w czujniku (zdarza się w czujnikach szablonowych) przechodził przez `float()` jako liczba: SOC baterii, cena RCE, prognoza PV (suma i godziny), prognoza zużycia, liczby z encji `number` — teraz są ignorowane jak „niedostępne”. Wcześniej NaN w cenie dawał krzywą planu, której nie da się zapisać jako JSON;
- **SOC** spoza 0–100 jest przycinany do tego zakresu (dawniej krzywa mogła pokazywać np. −3,5%);
- **pojemność baterii = 0** (lub błędna) w konfiguracji dawała `ZeroDivisionError` w planerze — teraz używana jest wartość domyślna; to samo dla mocy ładowania/rozładowania i docelowego SOC.
- Część scenariuszy testu losowego jest celowo bardziej złośliwa niż realny HA (np. tekst w polu konfiguracji liczbowej, którego formularz i tak nie przyjmie); realne ryzyko to głównie „nan” z czujników szablonowych i zerowa pojemność.

## Testy
- Nowe: `test_dst` (18 sprawdzeń), `test_hourly_today` (18; w tym sprawdzane przez celowe uszkodzenie kodu: ignorowanie pokrycia, bieżąca godzina widoczna, brak zerowania po północy, stary zapis bez pokrycia, podwójna godzina), `test_fuzz` (w regresji 3 ziarna × 150 scenariuszy; przed poprawkami ok. połowa z 250 scenariuszy kończyła się wyjątkiem, NaN lub SOC poza zakresem, po poprawkach 0 z 1250 w pięciu ziarnach), `hourly_chart_test` (77 sprawdzeń w Chromium: kolor i położenie punktów linii na pikselach, wyrównanie tabeli ze słupkami, luki, śmieci w danych, ponowne rysowanie przy zmianie szerokości, brak ucinania komórek dla szerokości 300–1100 px, jasny/ciemny motyw; 5 celowych uszkodzeń kodu jest wykrywanych).
- **Zweryfikowane tylko w środowisku testowym** (Chromium z atrapą HA i symulowany falownik) — nie w prawdziwym HA, aplikacji mobilnej ani na falowniku. Wykres wygląda tak, jak na zrzutach z testu, ale jego wygląd z Twoimi danymi i czcionkami telefonu zobaczysz dopiero po wgraniu.

# BMS komp-dec — zmiany w 0.6.5 (z 0.6.4)

Zawiera wszystko z 0.6.4 (planer: ładowanie na noc), 0.6.3, 0.6.2 i 0.6.1. **Po wgraniu zrestartuj Home Assistanta, a w przeglądarce odśwież kartę (Ctrl+F5); w aplikacji mobilnej: Ustawienia aplikacji → Rozwiązywanie problemów → Zresetuj pamięć podręczną interfejsu.**

## Diagnostyka: „Ładowanie modułu Diagnostyki…” i brak Trybów
- **Objaw:** w zakładce Diagnostyka widać tylko napis „Ładowanie modułu Diagnostyki…”, a „Tryby i powiadomienia” zniknęły z EMS i nie ma ich w Diagnostyce.
- **Przyczyna (odtworzona w testach):** karta pobiera Diagnostykę z osobnego pliku (`bms-diag.js`). Gdy rdzeń karty nie potrafił ustalić własnego adresu (zdarza się, gdy HA działa długo i przeglądarka ma pełny bufor zasobów), moduł był pobierany pod adresem **bez numeru wersji**. Taki adres jest identyczny w każdej wersji, a HA nie wysyła dla niego nagłówków pamięci podręcznej, więc przeglądarka mogła podać **starą kopię modułu** sprzed aktualizacji. Stary moduł zostawia napis „Ładowanie…” i nie zawiera Trybów, a nowy rdzeń już nie pokazuje ich w EMS — dokładnie ten zestaw objawów. Na Twojej instalacji nie mogłem tego potwierdzić; to najlepiej pasujące wyjaśnienie.
- **Naprawa:**
  - adres modułu zawsze niesie numer wersji karty;
  - rdzeń i moduły mają teraz wbudowany numer wersji i porównują go — przy niezgodności moduł jest pobierany jeszcze raz pod unikalnym adresem (omija pamięć podręczną), bez udziału użytkownika;
  - jeśli i to nie pomoże, zamiast samego napisu „Ładowanie…” pojawia się komunikat z przyczyną, wersjami (karta · integracja · moduł) i przyciskiem „Spróbuj ponownie”;
  - to samo przy wyjątku w otwieraniu Diagnostyki, przy module, który niczego nie narysował, i przy pobieraniu, które wisi dłużej niż 20 s;
  - to samo dotyczy modułu dodatków (plan 24 h, raport, kreator).
- **Wersje widoczne w Diagnostyce:** u dołu ekranu blokady i w trybie instalatora jest linia „Karta X · integracja Y”. Jeśli wersje się różnią (pliki zaktualizowane, ale HA nie zrestartowany), pojawia się ostrzeżenie.
- Tryby i powiadomienia: Diagnostyka → odblokuj hasłem → zakładka „🛡️ Tryby”.

## Testy
- Nowy `stale_module_test` (20 sprawdzeń): stara kopia modułu z pamięci podręcznej (leczona automatycznie), stara kopia wszędzie (komunikat + ponowienie), wyjątek w `_dgOpen`, moduł bez widoku, wiszące pobieranie (20 s), niezgodność wersji integracji i karty, stara kopia modułu dodatków. Trzy celowe uszkodzenia kodu są wykrywane przez te testy.
- Zweryfikowane tylko w środowisku testowym (Chromium z atrapą HA), nie w prawdziwym HA ani w aplikacji mobilnej.

# BMS komp-dec — zmiany w 0.6.4 (z 0.6.3)

Zawiera wszystko z 0.6.3 (ponawianie planu z błędem po 20 s), 0.6.2 i 0.6.1. **Po wgraniu zrestartuj Home Assistanta.** Karta bez zmian (odświeżenie Ctrl+F5 nie jest konieczne).

## Planer: „bateria wystarczy do rana” nie wystarczała
- **Przyczyna:** przy decyzji, czy planować ładowanie z sieci na noc, planer porównywał SOC z godziny 22:00 z SOC potrzebnym o 06:00 — **nie wliczając zużycia domu w nocy**. Przykład: o 22:00 bateria 45%, potrzeba 41% → „pomiń, wystarczy”, a przez noc dom zużywał kolejne kilkanaście procent i bateria schodziła do progu falownika przed świtem. Krzywa planu pokazywała to wprost, a propozycja ładowania mimo to była pomijana.
- **Naprawa:** planer symuluje teraz noc bez ładowania i porównuje przewidywany SOC **na końcu okna nocnego** (o 06:00) z potrzebnym. Ładowanie jest pomijane tylko wtedy, gdy bateria faktycznie dotrwa do rana. Powód pominięcia podaje liczby: „przewidywany SOC X% o 06:00 bez ładowania, potrzeba ok. Y%”.
- Prawdopodobnie to też przyczyna wcześniejszego zgłoszenia „bateria zeszła do progu i nie zaproponowano ładowania z sieci”.
- **Uwaga:** blok ładowania jest planowany pod koniec okna nocnego (np. 05:00–06:00), więc w środku nocy SOC nadal może dojść do progu falownika (25%). Taryfa nocna jest tania, więc to świadomy wybór planera; jeśli wolisz ładować wcześniej i nie schodzić do progu w nocy, to osobna zmiana.

## Testy
- Nowy `test_night_plan`: scenariusze SOC 45/60/50% przy 10–14 kWh/d (dawniej pomijane), siatka 90 kombinacji pora × SOC × zużycie — o 06:00 SOC musi być > próg + 5 pp; kontrola, że przy wysokim SOC ładowanie jest nadal pomijane. Na starym kodzie test oblewa (5 niepowodzeń), na nowym przechodzi.
- `test_floor`: jedna asercja kodowała dawne błędne pomijanie — zmieniona na porównanie celów SOC.
- Zweryfikowane tylko w środowisku testowym (symulowany falownik), nie na prawdziwym HA i falowniku.

# BMS komp-dec — zmiany w 0.6.3 (z 0.6.2)

Zawiera wszystko z 0.6.2 (poprawka cen RCE na jutro, Tryby w Diagnostyce — opis niżej). **Po wgraniu zrestartuj Home Assistanta i odśwież kartę (Ctrl+F5).**

## Plan 24 h: „Plan niedostępny: SOC niedostępny” nie zostaje na 15 minut
- **Przyczyna:** gdy odczyt SOC jest chwilowo niedostępny (typowo po restarcie Home Assistanta, zanim falownik odpowie), plan z błędem był zapamiętywany tak samo jak poprawny — na 15 minut. Karta pokazywała błąd jeszcze długo po powrocie odczytu.
- **Naprawa:** plan z błędem jest ponawiany po 20 s (poprawny plan nadal co 15 min), więc po powrocie SOC plan wraca w ciągu kilkudziesięciu sekund.
- Jeśli komunikat utrzymuje się dłużej niż minutę lub dwie po restarcie, to znaczy, że SOC naprawdę jest niedostępny — sprawdź encję baterii (np. `sensor.inverter_battery`) i połączenie z falownikiem (Solarman).

# BMS komp-dec — zmiany w 0.6.2 (z 0.6.1)

**Po wgraniu zrestartuj Home Assistanta i odśwież kartę (Ctrl+F5).**

## Ceny RCE: fałszywy alarm „brak cen RCE na jutro (0/24 godzin)”
- **Przyczyna:** integracja czytała ceny na jutro tylko z dwóch nazw encji i tylko z atrybutów o nazwach `prices` / `raw_today` / `today` / `forecast`. Karta szuka cen „jutro” szerzej (m.in. `sensor.cena_pradu_jutro`, `sensor.rce_prices_tomorrow`, `sensor.energy_price_tomorrow` i każda encja o nazwie pasującej do wzorca), więc na ekranie ceny były, a plan i monitor ich nie widziały. Dotyczyło to też planowania, nie tylko powiadomienia.
- **Naprawa:** czytnik cen używa teraz tych samych nazw i wzorców co karta, rozpoznaje atrybuty `raw_tomorrow` / `tomorrow` / `prices_tomorrow` / `tomorrow_prices` oraz dowolną listę ze znacznikami czasu, a dla każdego dnia wybiera źródło z największym pokryciem godzin. Lista z encji „jutro” nigdy nie jest brana za ceny „dziś”, a dwa identyczne dni nadal są traktowane jak kopia.
- **Alarm mówi, co zobaczył:** treść powiadomienia podaje odczytane encje i listy w atrybutach (np. `sensor.x: prices[96]`), więc ewentualny kolejny fałszywy alarm da się zdiagnozować bez zgadywania. To samo widać w zakładce EMS → kreator → „Sprawdź konfigurację” (pozycje „Ceny RCE dziś/jutro”).
- **Alarm sam znika**, gdy ceny na jutro pojawią się w komplecie (wcześniej powiadomienie zostawało).

## Tryby i powiadomienia przeniesione do Diagnostyki
- Sekcja (tryb burzowy, urlopowy, powiadomienia, „Auto-stosowanie: tylko podgląd”, czas trybu burzowego, zużycie w trybie urlopowym) jest teraz w **Diagnostyka → 🛡️ Tryby** i zniknęła z zakładki EMS. Wymaga konta administratora i odblokowania hasłem, tak jak reszta Diagnostyki.
- Działa tak samo jak wcześniej, z dodatkami: przyciski „Zapisz” przy polach liczbowych (też klawisz Enter), sprawdzanie zakresu z encji przed zapisem i odświeżanie, które nie kasuje wpisywanej wartości.
- Pasek statusu na stronie głównej nadal pokazuje aktywny tryb burzowy i urlopowy, a kafelek „Rezerwa” — informację o trybie burzowym.

## Drobne
- Po załadowaniu Diagnostyki znika napis „Ładowanie modułu Diagnostyki…”, który zostawał nad panelem (błąd z 0.6.0).

## Czego nie sprawdzono
- Formatu Twojej encji z cenami RCE nie widziałem; poprawka obejmuje typowe formaty (RCE PSE, Nord Pool, listy liczb, osobna encja „jutro”). Jeśli alarm się powtórzy, jego treść wskaże, co dokładnie odczytano.

# BMS komp-dec — zmiany w 0.6.1 (z 0.6.0)

Przegląd bezpieczeństwa i odporności na błędne dane. Zmiany tylko po stronie integracji (karta bez zmian). **Po wgraniu zrestartuj Home Assistanta.**

## Poprawki
- **`bms_komp_dec.monthly_report`:** rok i miesiąc są teraz sprawdzane (rok 2000–2100, miesiąc 1–12, oba albo żadne). Wcześniej miesiąc 13, 0 albo tekst kończyły się surowym wyjątkiem (`IllegalMonthError`, `ValueError`, `TypeError`) zamiast czytelnego komunikatu.
- **`bms_komp_dec.auto_apply_now`:** `dry_run: "false"` podane jako tekst (zdarza się w automatyzacjach i szablonach) było traktowane jako prawda, więc zamiast zastosowania zmian zrobiłby się tylko podgląd. Teraz „false / 0 / off / nie” znaczy fałsz.
- **`bms_komp_dec.watch_write`:** `label`, `expected`, `previous` i `entity_id` mają limit długości (120 / 80 / 80 / 120 znaków), więc wywołanie z gigantycznym tekstem nie rozdmie zapisanego stanu. Lista kontroli nadal trzyma ostatnie 30 pozycji.

## Sprawdzone i bez zmian (testy dodane do regresji)
- Karta nie wykonuje HTML wstrzykniętego w dane z Home Assistanta: nazwy encji, stany, opcje list, atrybuty czujników BMS, komunikaty błędów oraz odpowiedzi usług (kontrola zapisu, zdrowie, raport, magazyn Diagnostyki) zawierały `<img onerror>`, `<svg onload>` i `<script>` — we wszystkich zakładkach, popupach i sekcjach Diagnostyki nic się nie wykonało, a tekst był widoczny jako zwykły tekst.
- Usługi z danymi Diagnostyki i kontroli zapisu są tylko dla administratora; zwykły użytkownik dostaje `Unauthorized`.
- `apply_schedule_times` przyjmuje tylko znane klucze i format `GG:MM`; reszta jest pomijana z komunikatem.
- Magazyn Diagnostyki: lista dozwolonych kluczy i limity rozmiaru (400 KB na wartość, 1,5 MB łącznie).

## Czego to NIE jest (uczciwie)
- **Hasło Diagnostyki w karcie to zabezpieczenie przed przypadkowym kliknięciem, nie zabezpieczenie przed atakiem.** Plik karty jest serwowany przez Home Assistanta bez logowania, a w nim jest skrót hasła — słabe hasło da się odgadnąć offline. Prawdziwą barierą jest konto administratora HA i sprawdzanie uprawnień w usługach.
- Usługi sterujące harmonogramem (`apply_schedule_times`, `auto_apply_now`, `undo_auto_apply`, `get_plan`) mogą wywołać wszyscy zalogowani użytkownicy HA — tak samo jak encje `time.*` / `switch.*`, którymi sterują. Jeśli w domu są konta, którym nie ufasz, ogranicz im dostęp na poziomie HA (konta nie-administratorskie i ukrycie panelu).
- Nadal nie sprawdzono na prawdziwym Home Assistancie i falowniku: dostarczanie powiadomień, prawdziwe uprawnienia użytkowników, rzeczywisty Chart.js i nazwy usług Modbus w Twojej wersji Solarmana.

# BMS komp-dec — zmiany w 0.6.0 (z 0.5.0)

Wydanie „przenośność, bezpieczeństwo i powiadomienia”. **Po wgraniu zrestartuj Home Assistanta i odśwież kartę (Ctrl+F5).**
Wszystko poniżej sprawdzono w testach z atrapami Home Assistanta i przeglądarki (Playwright); nie testowano na prawdziwym falowniku — patrz „Czego nie sprawdzono”.

## Przenośność (działa też u innych niż my)
- **Brak zaszytych nazw encji i wartości falownika.** Encje sterujące (tryb pracy, prąd ładowania, moc eksportu, TOU) są brane z konfiguracji albo wykrywane po prefiksie sąsiednich encji; nazwy opcji select (np. „Export First” / „Selling First”) dobierane z listy opcji encji; wartości przycinane do `min`/`max` encji (mały falownik z limitem 37 A nie dostanie 170 A). Gdy się nie da — czytelny błąd z podpowiedzią („Zmień konfigurację → Wykryj encje ponownie”).
- **Znak mocy baterii** (ładowanie = + czy −) wykrywany automatycznie z zachowania SOC i mocy, z ręcznym nadpisaniem (`number.bms_battery_charge_sign`: 0 = auto, ±1). Strzałki na schemacie i bilanse korzystają z tej samej wartości.
- **Taryfa konfigurowalna:** godziny szczytu (np. `6-13,15-22`, „brak” = taryfa jednostrefowa), weekendy i święta w strefie taniej — w konfiguracji integracji. Planowanie nocne i południowe (okno 13–15) wynika z taryfy, nie z liczb w kodzie.
- **Próg odcięcia falownika** (u Ciebie 25%) odczytywany z falownika; `number.bms_inverter_floor_soc` pozwala go ustawić ręcznie (0 = auto). Po instalacji sprawdź, czy karta pokazuje 25%.
- **Plan nocny uwzględnia doładowanie południowe 13–15** (gdy zestaw 2 jest włączony) — noc nie kupuje energii „na zapas”, którą pokryłoby tanie okno w ciągu dnia.

## Powiadomienia (nowe)
- Powiadomienie w HA (dzwonek) i opcjonalnie na telefon (`notify_service`, np. `notify.mobile_app_telefon`) dla: niskiego SOC przy progu odcięcia, alarmu/błędu falownika (z opisem kodu Fxx), zmiany parametru po zapisie, braku cen RCE na jutro (od 18:00), utraty łączności z falownikiem (10 min). Każde zdarzenie ma własny „cooldown”, a czasy wysyłek przeżywają restart HA. Wyłącznik: `switch.bms_notifications_enabled`.
- **Opisy kodów F dotyczą hybryd niskonapięciowych Deye (SG01LP1 / SG03LP1 / SG04LP3 / SG05LP1).** W innych seriach znaczenia bywają inne (np. HP3: F42, F46, F56) — powiadomienia, baner i Diagnostyka mają o tym zastrzeżenie.

## Kontrola po zapisie parametru — po stronie integracji
- Usługa `bms_komp_dec.watch_write` rejestruje zapis, a integracja sama sprawdza wartość po 1, 3 i 6 min — **także gdy karta jest zamknięta**. Rozbieżność = powiadomienie + wpis w dzienniku + alarm w karcie. Rozpoznaje przepełnienie rejestru U16 (np. −20 W → 65 516 W). Przywrócenie poprzedniej wartości zostaje decyzją użytkownika.
- Diagnostyka zgłasza każdy zapis do tej kontroli; gdy usługa jest niedostępna, działa dotychczasowa kontrola lokalna (przy otwartej karcie) z czytelnym komunikatem.

## Diagnostyka
- **Dziennik zmian, kopie automatyczne, profile i alarmy zapisują się w Home Assistant** (a nie tylko w localStorage przeglądarki): te same dane na każdym urządzeniu, przeżywają czyszczenie danych przeglądarki. Jednorazowa migracja z przeglądarki, dane z HA mają pierwszeństwo, przy błędzie zapisu ostrzeżenie i automatyczna ponowna próba. Usługi `diag_store_*` tylko dla administratora (limity: 400 KB/wartość, 1,5 MB łącznie).
- **Odczyt/zapis rejestrów Modbus naprawiony:** dwie popularne integracje Solarman mają różne nazwy usług i pól (`read_holding_register` + `register` albo `read_holding_registers` + `address`; `write_holding_register` + `value` albo `write_multiple_registers` + `values`; pole `device`). Karta czyta rejestr usług HA i dobiera właściwe; gdy usługa nie zwraca odpowiedzi — mówi o tym zamiast pokazywać puste pole. Zapis walidowany (0–65535).
- Znacznik ⚠ na zakładce także od alarmów z integracji.

## Karta
- **Podział na moduły:** rdzeń (`bms-panel.js`) jest o ponad jedną trzecią mniejszy; Diagnostyka (`bms-diag.js`) i dodatki (`bms-extras.js`) ładują się przy pierwszym użyciu, z parametrem wersji (po aktualizacji nie zostaje stara kopia w pamięci podręcznej) i kontrolą zgodności. Awaria pobrania pokazuje komunikat z przyciskiem „Spróbuj ponownie”, a reszta karty działa.
- **Baner statusu** na górze: alarm falownika (z opisem kodu), dryf parametru po zapisie (6 h), tryb burzowy (do kiedy), tryb urlopowy.
- **EMS → 📈 Plan na najbliższe 24 h:** przewidywany SOC godzina po godzinie z progiem odcięcia, godzinami ładowania z sieci i sprzedaży, szczytem taryfy, paskami cen kupna/sprzedaży, podpowiedzią po najechaniu/dotknięciu i zmianami harmonogramu, które plan zakłada. Przycisk „Przelicz teraz”.
- **EMS → 🛡️ Tryby i powiadomienia:** tryb burzowy (rezerwa 100%, bez sprzedaży, wyłącza się sam po `storm_mode_hours`), tryb urlopowy (stałe zużycie `vacation_load_w`), powiadomienia, **auto-stosowanie tylko jako podgląd** (`auto_apply_dry_run` — liczy i zapisuje w dzienniku, nic nie wysyła do falownika).
- **EMS → 🧭 Kreator instalacji:** sprawdza encje sterujące, ceny RCE, prognozę PV, powiadomienia i pokazuje, co zrobiłby każdy przycisk — bez zapisu do falownika. „Kopiuj raport” do wklejenia znajomemu.
- **Zysk i log → 📅 Raport miesięczny** (bilans z siecią, sprzedaż/zakup, autokonsumpcja, samowystarczalność, bateria, najlepszy/najsłabszy dzień; nawigacja po miesiącach) i **🔋 Zdrowie i sprawność baterii** (sprawność cyklu 7/30/90 dni, trend, szacunek pojemności). Oszczędności i pojemność to **szacunki orientacyjne**, nie pomiary.

## Nowe encje i usługi
- Przełączniki: `notifications_enabled`, `storm_mode`, `vacation_mode`, `auto_apply_dry_run`. Liczby: `storm_mode_hours`, `vacation_load_w`, `inverter_floor_soc`, `battery_charge_sign`. Sensory: `plan_curve`, `battery_health`, `monthly_report`, `monitor_status`.
- Usługi: `watch_write`, `watch_status`, `watch_clear`, `health_check`, `monthly_report`, `get_plan`, `diag_store_get_all`, `diag_store_set`, `diag_store_delete`.

## Czego nie sprawdzono (bez prawdziwego Home Assistanta i falownika)
- Faktycznej dostawy powiadomień (HA, usługa `notify` na telefon) i działania uprawnień administratora na prawdziwych kontach.
- Zachowania prawdziwego falownika po zapisie, wykrywania progu odcięcia i znaku baterii na rzeczywistych danych.
- Wykresu historii na prawdziwej bibliotece Chart.js (w testach atrapa; konfiguracja jest zgodna z API Chart.js 4).
- Nazw usług Modbus dla Twojej wersji integracji Solarman (karta wykrywa je sama; przetestowane na schematach obu integracji z dokumentacji).

# BMS komp-dec — zmiany w 0.4.4

Dokładniejsza prognoza zużycia domu:
- **Typ dnia zamiast samego dnia tygodnia.** Dni robocze i dni wolne (weekendy oraz polskie święta ustawowe, także te w środku tygodnia) mają osobną bazę. Prognoza na poniedziałek po święcie czy na święto w środę liczy się już jak dzień wolny — wcześniej tylko dzień bieżący był rozpoznawany z sensora „workday”. Dla jednakowego typu liczą się też „ten sam dzień tygodnia” i przedział ufności.
- **Szybsza reakcja na zmianę nawyków.** Gdy dwa ostatnie dni tego samego typu odbiegają w tę samą stronę o ponad 25% od wcześniejszej średniej, waga ostatnich dni rośnie (alfa 0,3 → 0,6).
- **Samokorekta obciążenia.** Mediana stosunku (rzeczywiste / model liczony wstecz) z 14 dni, połowa różnicy, ograniczenie ±25% (potrzeba min. 6 dni). Dotyczy prognozy na dziś i przyszłość; wartości wstecz w tabeli są bez korekty. Atrybut `forecast_bias` w `sensor.bms_load_forecast`, widoczny w tabeli „Ostatnie 14 dni”.
- Zmieniono `load_forecast.py`, `sensor.py`, `bms-panel.js` — po wgraniu zrestartuj HA.

# BMS komp-dec — zmiany w 0.4.3

- **Tabela „Ostatnie 14 dni: rzeczywiste vs prognoza”** pod wykresem Porównanie: dzień tygodnia i święta, zużycie rzeczywiste, prognoza wydana dzień wcześniej, różnica w kWh i %, temperatura. Podsumowanie: średni błąd (kWh), obciążenie (czy model zawyża/zaniża) i liczba trafień ±20%. Dni bez zapisanej prognozy pokazują model liczony wstecz (oznaczony gwiazdką, poza podsumowaniem).
- Nowy atrybut `history_14d` w `sensor.bms_load_forecast`.
- Zmieniono `load_forecast.py`, `sensor.py`, `bms-panel.js` — po wgraniu zrestartuj HA.

# BMS komp-dec — zmiany w 0.4.2

- **Prognoza zużycia — realne dane, bez skoków o północy.** Słupek prognozy dla „Wczoraj” i „Dziś” to teraz prognoza wydana dzień wcześniej (ta, którą widać jako „Jutro”), stała w ciągu dnia i po północy. Wcześniej „Dziś” było mieszane z dotychczasowym zużyciem (np. 5,9), a po północy ten sam dzień dostawał prognozę samego modelu (9,6).
- **Tempo dnia:** szacunek na koniec doby (model + zużycie dotychczas) pokazuje pomarańczowa przerywana kreska „≈ X” przy dzisiejszym słupku; legenda pod wykresem uzupełniona. Atrybut `days[].nowcast` w `sensor.bms_load_forecast`.
- Zmieniono `load_forecast.py` i `bms-panel.js` — po wgraniu zrestartuj HA.

# BMS komp-dec — zmiany w 0.4.1

- **Diagnostyka: wykrywanie falownika niezależne od nazw encji.** Zakładka bierze encje przypisane przez HA do integracji Solarman i sama ustala prefiks (np. `inverter`, `deye_sg04`, `mojdeye`). Gdy w HA jest kilka urządzeń Solarman (np. falownik i licznik), wybierany jest ten z największą liczbą ustawień, a lista wykrytych jest w „Zaawansowane”. Prefiks nadal można ustawić ręcznie.
- **Inne falowniki:** parametry spoza słownika Deye dostają nazwę z definicji, grupę dobraną po słowach kluczowych i są traktowane jak ryzykowne (dodatkowe potwierdzenie przy zapisie).
- Zmieniono tylko `bms-panel.js`.

# BMS komp-dec — zmiany w 0.4.0

- **Nowa zakładka 🛠️ Diagnostyka (instalator).** Widoczna tylko dla administratorów HA, dodatkowo za hasłem (odblokowanie na 15 min). Hasło jest blokadą przed przypadkową zmianą, a nie prawdziwym zabezpieczeniem — realną barierą jest konto administratora HA.
  - **Przegląd:** stan falownika na żywo (moce, PV1/PV2, bateria, sieć, temperatury, tryb pracy, alarmy, komunikacja) i wyszukiwarka wszystkich odczytów.
  - **Konfiguracja:** wszystkie parametry falownika (number/select/switch/time/button) wykrywane automatycznie, w sekcjach, z polskimi nazwami i opisami, zakresem z encji, wyszukiwarką. Zapis z oknem „było → będzie”, dodatkowym potwierdzeniem dla parametrów ryzykownych (⚠), weryfikacją odczytem i wpisem do dziennika.
  - **Strefy czasowe:** edytor programów 1–6 (godzina, moc, napięcie, SOC, źródło ładowania) z osią 24 h i podglądem przed zapisem.
  - **Wykresy:** zakresy 1h / 1d / 7d / 30d / 90d / 365d, dowolne serie, osie według jednostek, zestawy gotowe, porównanie z poprzednim okresem, min/średnia/maks., eksport CSV.
  - **Alarmy:** czujniki błędów z opisem kodów Fxx, historia z 30 dni.
  - **Kopie i profile:** eksport/import konfiguracji (JSON), profile (np. zima/lato), automatyczna kopia przed każdą zmianą z przywracaniem.
  - **Dziennik zmian** z przyciskiem „Przywróć”; **Zaawansowane:** prefiks encji, odczyt/zapis rejestrów Modbus (usługi Solarman).
- Pasek zakładek na telefonie przewija się zamiast skracać nazwy do „…”.
- Zmieniono tylko `bms-panel.js`.

# BMS komp-dec — zmiany w 0.3.21 (z 0.3.20)

- **Wykres „Przebieg mocy, SOC i cen”:** nowy, sekwencyjny loader Chart.js — najpierw lokalne pliki z `frontend/vendor/`, a gdy ich nie ma albo są błędne, CDN. Eliminuje wyścig ładowania biblioteki i adaptera dat. Instrukcja pobrania dwóch plików: `frontend/vendor/README.txt` (po wgraniu: restart HA i Ctrl+F5).
- **Pogoda:** animowane ikony (własne SVG: słońce, chmury, deszcz, śnieg, burza, mgła, wiatr, księżyc), wyłączane przy ustawieniu systemowym „ogranicz ruch”. Przy prognozie produkcji dopisane „kWh”.
- **Tryb jasny przygaszony:** tło i karty to teraz złamana biel (`#e4e4e9` / `#f0f0f4`) zamiast czystej bieli, łagodniejszy cień — mniej oślepia.
- **Plan dnia — bateria:** dwa paski „Ładowanie/Rozładowanie baterii” zastąpione jednym: „W baterii teraz” (np. 8,5 kWh · 67%) w skali 0–pojemność; dzienne naładowanie i oddanie jako opis pod paskiem.
- **Plan dnia — moc PV teraz:** nowy pasek z aktualną mocą (kW), białą kreską z prognozą Solcast na bieżącą godzinę i oceną „% prognozy” (zielony ≥90%, pomarańczowy ≥60%, czerwony poniżej). Skala to szczyt prognozy (dziś/jutro).
- Zmieniono `bms-panel.js` i `__init__.py` (rejestracja `/bms_komp_dec/vendor/`).

# BMS komp-dec — zmiany w 0.3.19

- **Telefon: okno z wykresem i danymi po dotknięciu ikony nie jest już ucinane.** Na wąskim ekranie (do 600 px) karta schematu wydłuża się tak, żeby okno mieściło się w całości (wszystkie wejścia PV1–PV4, napięcia, prądy), a po zamknięciu wraca do swojej wysokości. Na komputerze bez zmian.
- Tylko `bms-panel.js`.

# BMS komp-dec — zmiany w 0.3.18

- **„Do rozładowania” i „Do pełnego naładowania”:** podpis dnia liczony z kalendarza (dziś / jutro / pojutrze / dzień tygodnia). Wcześniej każdy dzień poza dzisiejszym był opisany jako „jutro”, np. 31 h 57 min wyświetlało „jutro 05:17” zamiast „pojutrze 05:18”.
- Czas trwania od doby wzwyż w dniach: „1 d 7 h” zamiast „31 h 57 min”.
- Tylko `bms-panel.js`.

# BMS komp-dec — zmiany w 0.3.17

- **Wykresy:** wartości nad słupkami także w „Prognoza godzinowa” i „Produkcja PV” (na wąskim ekranie co druga lub co trzecia godzina i szczyty, żeby się nie nakładały).
- **Legendy** pod wykresami „Porównanie” (zielony = rzeczywiste, niebieski = prognoza, żółty = jutro), „Najbliższe 7 dni” i „Prognoza godzinowa”.
- **Zakładka EMS:** zamiast nazw encji (np. `time.bms_bateria_sprzedaz_start [ok]`) krótkie opisy po polsku, co dane ustawienie robi. Nazwa encji pojawia się tylko, gdy encji brakuje lub jest niedostępna.
- Tylko `bms-panel.js`.

# BMS komp-dec — zmiany w 0.3.16

- **Usunięto własny styl ekranu logowania HA** (middleware, `login.css`, `login.js` i opcja w konfiguracji). Integracja nie dotyka już strony logowania. Wymaga restartu HA.

# BMS komp-dec — zmiany w 0.3.15

- Ekran logowania: „Nie wylogowuj mnie” wyśrodkowane, mniejsze i stonowane, z niebieskim akcentem pola wyboru (nadal działa jak dawniej).

# BMS komp-dec — zmiany w 0.3.14

**Ekran logowania HA: wariant A (słońce za panelami PV), bez karty, „Witaj”**
- Formularz bez „kwadratu”: pola loginu i hasła leżą bezpośrednio na tle.
- Logo HA podmieniane na ilustrację: panel PV ze słońcem. Tytuł „Witaj w domu!” → „Witaj”.
- Ukryte: wybór języka, „Pomoc” i „Zapomniałeś hasła?”. Zostają pola, „Nie wylogowuj mnie”, oko i „Zaloguj się”.
- Mały skrypt (`frontend/login.js`) nie dotyka pól ani haseł, nie łączy się z siecią, a przy jakimkolwiek błędzie nic nie zmienia. Gdy nie znajdzie logo, po 6 s wstawia ilustrację na górze.
- Wyłączanie: Konfiguruj → „Własny styl ekranu logowania…”. Wymaga **restartu HA**.

# BMS komp-dec — zmiany w 0.3.13

**Styl ekranu logowania Home Assistanta pod Centrum Energii** (opcjonalny, domyślnie włączony)
- Do strony `/auth/authorize` dokładany jest wyłącznie blok CSS (`frontend/login.css`): akcent `#0a84ff`, karta i pola jak w karcie BMS, zaokrąglenia, poświata w tle i podpis „Centrum Energii · BMS” u góry. Wersja ciemna i jasna zależy od ustawienia systemu. Układ strony i logo HA zostają oryginalne.
- Działa niezależnie od drogi dostępu (adres lokalny, Cloudflare, Tailscale), bo zmiana jest w samym HA, nie w serwerze pośredniczącym.
- Bez skryptów i bez dotykania formularza. Każdy błąd (brak pliku, inny układ strony, wyjątek) oznacza oddanie oryginalnej strony.
- Wyłączanie: Ustawienia → Urządzenia i usługi → BMS komp-dec → Konfiguruj → odznacz „Własny styl ekranu logowania…”.
- Wymaga **restartu HA** (middleware wpina się przed startem serwera HTTP).

# BMS komp-dec — zmiany w 0.3.12

**Inteligentny harmonogram tłumaczy swoje decyzje**
- Na górze opis danych, na których oparto plan: SOC, wschód/zachód, prognoza PV dziś/jutro, zużycie jutro, ceny RCE (z informacją, gdy jutrzejszych jeszcze nie ma) i ceny G12w, oraz wynik („zmieniam 1, pomijam 4”).
- Pary START/STOP połączone w jedną kartę decyzji: werdykt (Zmieniam / Bez zmian / Pomijam), godziny „było → będzie” i czytelne „Dlaczego tak” / „Dlaczego pomijam” (wcześniej drobny, wyszarzony tekst powtórzony przy START i STOP).
- Jedno pole wyboru na kartę zapisuje obie godziny.
- Rozwijana sekcja „Jak podejmuję decyzje” z zasadami działania; widoczna też przed kliknięciem „Zaproponuj”.
- Tylko `bms-panel.js`.

# BMS komp-dec — zmiany w 0.3.11

- Napięcia, prądy, częstotliwość i temperatura baterii przeniesione z kafelków do okna po najechaniu/kliknięciu — pojawiają się **pod wykresem 24 h** jako lista (np. PV1 312 V · 5,2 A; bateria: napięcie · prąd, temperatura). Kafelki znów pokazują tylko moc. Tylko `bms-panel.js`.

# BMS komp-dec — zmiany w 0.3.10

- **Mini wykres 24 h nie jest już ucinany** — okno wykresu jest układane w granicach karty: pod kafelkiem, a gdy się nie mieści, nad nim albo przy dolnej krawędzi.
- **Dodatkowe parametry przy kafelkach** (z encji falownika ha-solarman, bez ustawień): PV — napięcie i prąd każdego wejścia (PV1, PV2…), dom — napięcie, częstotliwość i prąd, sieć — napięcie, częstotliwość i prąd, bateria — napięcie, prąd i temperatura. Kafelek bez czujnika po prostu nie pokazuje danej linii. Tylko `bms-panel.js`.

# BMS komp-dec — zmiany w 0.3.9

**Inteligentny harmonogram uwzględnia wschód i zachód słońca**
- Wschód/zachód brane z HA (lokalizacja domu). PV poza przedziałem wschód–zachód liczy się jako 0, więc Solcast o zmierzchu/świcie nie wpływa na plan. Gdy HA nie poda słońca, granice wynikają z godzin dodatniej prognozy.
- Stały próg „PV ≥ 1 kWh/h” zastąpiony progiem względnym (3% szczytu prognozy dnia, min. 0,05 kWh). W listopadzie stary próg odrzucał prawie wszystkie godziny, więc blokada PV i koszt alternatywny sprzedaży były liczone błędnie.
- **Sprzedaż z baterii nie zostawi domu bez energii do świtu.** Okno sprzedaży jest skracane, aż SOC po drodze do świtu (pierwszej godziny, w której PV pokrywa dom) nie spadnie poniżej progu. W uzasadnieniu jest godzina świtu i minimalny SOC.
- Ładowanie nocne: o 05:00–05:59 planuje nadchodzącą noc (wcześniej pisało „propozycja pojawi się po południu”). Przy słabej prognozie PV cel obejmuje także drogi szczyt taryfy 6–22, o ile szczyt jest droższy od ładowania nocnego.
- Blokada PV: SOC po blokadzie uwzględnia, że dom jedzie z baterii (wcześniej martwy kod zakładał brak zużycia).

**Poprawka cen RCE „jutro”**
- Gdy encja RCE nie ma znaczników czasu na wpisach, „jutro” było kopią „dziś” (identyczne średnie na zrzucie: 0,925 / 0,925). Teraz taka lista służy tylko do „dziś”, rozpoznawany jest też klucz `dtime`, a identyczne dwa dni są traktowane jako brak cen jutra.

Karta: w nagłówku harmonogramu godziny wschodu i zachodu oraz prognoza PV dziś/jutro.

# BMS komp-dec — zmiany w 0.3.8

- **Mini wykres mocy z ostatnich 24 h** w widoku węzłów: najedź kursorem (lub kliknij/stuknij) w PV, dom, sieć albo baterię. Wykres pokazuje przebieg mocy, energię (kWh), szczyt i średnią; dla sieci import/eksport, dla baterii ładowanie/rozładowanie z przerywaną linią SOC.
- Po kliknięciu wykres zostaje przypięty: przesuwanie kursora/palca po wykresie pokazuje godzinę i moc; zamykanie przez ×, Esc albo kliknięcie obok.
- Dane z historii HA (recorder), pobierane przy pierwszym otwarciu i trzymane 5 min w pamięci karty. Tylko `bms-panel.js`.

# BMS komp-dec — zmiany w 0.3.7

- Gdy integracja nie podaje pojemności baterii (np. nie podmieniono sensor.py), karta pozwala wpisać ją ręcznie (zapamiętywane w przeglądarce) — czasy do pełna i do 20% działają od razu.

# BMS komp-dec — zmiany w 0.3.6

- **Automatyczne wykrywanie encji na podstawie definicji ha-solarman v25.08.16** (30 definicji: Deye, Solis, Sofar, Afore, KSTAR, Anenji, CHINT, Hinen, INVT, SRNE i inne). Dopasowanie po `translation_key` z rejestru encji, więc działa też przy tłumaczonych nazwach i innym prefiksie urządzenia. Przy kilku falownikach wybiera urządzenie z baterią.
- W „Konfiguruj” / „Zmień konfigurację” nowe pole **Wykryj encje ponownie**.
- Uwaga: sterowanie (tryb pracy, prąd ładowania, Time of Use) jest nadal napisane pod Deye — dla innych marek wykrywane są głównie encje pomiarowe.

# BMS komp-dec — zmiany w 0.3.5

- **Rekonfiguracja bez usuwania integracji**: przycisk „Konfiguruj” (opcje) oraz „Zmień konfigurację” (⋮ przy integracji) — zmiana encji, pojemności baterii, mocy, cen i prognoz. Po zapisie integracja przeładowuje się sama.
- Ustawienia z opcji zastępują dane początkowe w całości (wyczyszczone pole = wartość domyślna).

# BMS komp-dec — zmiany w 0.3.4

- Czas do pełnego naładowania i do rozładowania do 20% przeniesiono do „Planu dnia”.
- Gdy bateria akurat się nie ładuje (np. w nocy), czas liczony jest z prognozy PV (Solcast) i prognozy zużycia, a nie pokazuje „nie ładuje się”.
- Osobne paski ładowania i rozładowania baterii w „Planie dnia”.

# BMS komp-dec — zmiany w 0.3.3

- Usunięto „Bilans dnia” i duży kafelek baterii z głównej zakładki.
- Nowe kafelki nad przepływem: czas do pełnego naładowania i czas do rozładowania do 20% (szacunek przy bieżącej mocy; bez ładowania/rozładowania liczony przy aktualnym zużyciu domu).
- Sensor rezerwy SOC udostępnia pojemność baterii (`capacity_kwh`).

# BMS komp-dec — zmiany w 0.3.2

- Główna zakładka: zamiast diagramu Sankeya widok węzłów (PV, dom, sieć, bateria z pierścieniem SOC) z animowanym przepływem; animacja w CSS, więc bez ciągłego przerysowywania.
- Nowa sekcja „Plan dnia”: PV vs prognoza Solcast, zużycie vs prognoza BMS, ładowanie/rozładowanie baterii, eksport/import.
- Wykres historii w kontenerze o stałej wysokości (koniec „rozjeżdżania w dół”).

# BMS komp-dec — zmiany w 0.3.1

## 0.5.0
- **Planer zna rzeczywisty próg odcięcia baterii w falowniku** (wcześniej zakładał 10–15% i liczył na energię, której falownik nie oddaje — dom przechodził na sieć przy ~25%). Próg = większy z „SOC wyłączenia” i SOC aktywnego programu Time of Use (godzina po godzinie), wykrywany po encjach Solarman; nowa encja `number.bms_inverter_floor_soc` (0 = auto) pozwala ustawić go ręcznie. Uwzględniony w: ładowaniu nocnym, sprzedaży z baterii, blokadzie PV, rezerwie dynamicznej.
- Ładowanie nocne celuje w próg odcięcia + potrzeba do świtu + margines (`number.bms_dawn_margin_soc`, domyślnie 10 pkt %) zamiast „rezerwa + 5”.
- Nowa propozycja: **ładowanie dzienne 13–15** w dni robocze G12w (zestaw 2 ładowania z sieci), gdy bateria zeszłaby do progu przed końcem szczytu 15–22; z szacunkiem zysku. Wymaga włączonego przełącznika „Ładowanie z sieci (zestaw 2)” — propozycja o tym informuje.
- Karta: alert „Bateria blisko progu odcięcia” z najbliższym tanim oknem, znacznik progu i dostępna energia (kWh) na pasku baterii.
- Atrybuty sensora rezerwy SOC: `inverter_floor`, `inverter_floor_source`, `usable_kwh`, `cheap_start`, `cheap_end`, `cheap_now`.

## 0.4.9
- Schemat przepływu na telefonie (szerokość < 520 px): przycięte puste marginesy, schemat ok. 20% większy. PC bez zmian.

## 0.4.8
- Schemat przepływu: strzałki sum dziennych baterii zgodne z kierunkiem względem kółka (↓ ładowanie, ↑ rozładowanie); sieć bez zmian (↓ import, ↑ eksport).

## 0.4.7
- Diagnostyka — poprawka po incydencie „Zero Export Power = −20 W” (rejestr jest bez znaku, odczyt wracał jako 65 515 W):
  - zablokowane wartości ujemne (poza kompensacją temperaturową), 0–100 % dla parametrów w %, ostrzeżenia przy nietypowo dużych wartościach i skokach ≥10×; te same reguły dla importu/profili/cofania; zapis rejestru Modbus tylko 0–65535;
  - kontrola odczytu po zapisie po 1, 3 i 6 min — czerwony alarm z przyciskiem „Przywróć poprzednią”, znacznik ⚠ na zakładce, status w dzienniku zmian;
  - komunikat po zapisie nie twierdzi już, że „falownik potwierdził” (HA widzi wartość — resztę sprawdza kontrola);
  - ostrzeżenie w wierszu, gdy odczyt jest poza zakresem encji lub podejrzanie duży;
  - usunięta nieprawdziwa podpowiedź „wartość ujemna = lekki eksport”; Zero Export Power: zalecane 20–100 W (instrukcja Deye);
  - podpowiedzi: ryzyko przy każdym parametrze, 💡 rekomendacje i domyślne wartości z instrukcji Deye SG01LP1 (SOC wyłączenia/restartu/alarmu, prądy baterii, Time of Use, peak shaving), oznaczenie „✓ wg instrukcji” / „opis ogólny”, rozbudowany opis parametrów nierozpoznanych, ściągawka „Co można ustawiać” z uwagami o różnych modelach falowników.

## 0.4.6
- Schemat przepływu mocy: sumy dzienne pod każdym kółkiem (PV, dom, sieć ↓import/↑eksport, bateria ↑ładowanie/↓oddanie, kWh).
- Pasek cen: usunięty kafelek z godziną.

## 0.4.5
- Strona główna: pasek z aktualną ceną kupna i sprzedaży (zł/kWh) i godziną (atrybuty `price_buy`/`price_sell` sensora rezerwy).
- Harmonogram: poprawny powód pominięcia sprzedaży z baterii, gdy do końca szczytu zostaje mniej niż 2 h (wcześniej mylące „Brak pełnych cen RCE"). „Brak cen" tylko przy faktycznym braku, z listą godzin.

## Inteligentny harmonogram (przepisany)
- **Ładowanie z sieci**: SOC liczony na moment startu (symulacja zużycia i PV), cel = tyle, ile dom potrzebuje do rana (dynamiczna rezerwa), okno kończy się o 06:00 przed szczytem; bez „00:00”; przechodzi przez północ.
- **Sprzedaż**: okna tylko w przyszłości i w szczycie G12w, liczba godzin z dostępnej energii i mocy rozładowania, SOC prognozowany na start okna, bramka opłacalności (cena × sprawność − koszt alternatywny ≥ marża), uwzględnienie bilansu 2-dniowego (zakaz arbitrażu) i planowanego ładowania z sieci.
- **Blokada PV**: tylko gdy cena przewyższa średnią cenę godzin PV o marżę i zostanie dość nadwyżki PV na dopełnienie baterii.
- Każda pominięta propozycja ma czytelny powód. Ceny jutra czytane także z atrybutów encji „dziś”.
- Auto-stosowanie akceptuje pary ładowania z sieci przechodzące przez północ.

## Interfejs
- Nowy wygląd „Nordic” z przełącznikiem motywu jasny/ciemny (☀️/🌙 w nagłówku, zapamiętywany w przeglądarce; domyślnie zgodnie z motywem HA).

# BMS komp-dec — zmiany w 0.3.0

## Naprawione błędy
- **Pusty wykres „Historia energii i cen”** — przy `minimal_response` HA podaje czas w polu `lu`; kod go nie czytał (wszystkie punkty = NaN).
- **Profil godzinowy „1/3 dni” w nieskończoność** — akumulator żył tylko w pamięci i każdy restart HA go zerował. Teraz jest zapisywany, a brakujące dni są odtwarzane ze statystyk rekordera.
- **Zapisy na dysk nigdy nie następowały** — `Store.async_delay_save` przesuwa termin przy każdym wywołaniu (a wołaliśmy co kilka sekund). Nowy `ThrottledStore` (taryfa, prognoza, dziennik, księga).
- **Losowy „Błąd konfiguracji” karty** — karta jest teraz rejestrowana także jako zasób dashboardu (ładowany przed renderem), ochrona przed podwójnym wykonaniem skryptu, odporny render (błąd jednej sekcji nie psuje całej karty), czekanie na adapter dat Chart.js.
- **Formularz konfiguracji** — pusty `default=""` w `EntitySelector` blokował zapis; teraz `suggested_value`. Dodane etykiety pól.
- **Nieużywane ustawienia** — `Min SOC do przejścia w auto`, `Min SOC do stopu eksportu PV` oraz `min_sell_margin` nic nie robiły; teraz działają.
- **Bilans 2-dniowy (arbitraż)** — „wczoraj” ginęło po restarcie (snapshot 23:59:30); teraz bieżący zapis dobowy.
- **Propozycje przy nieznanym SOC** liczone były jak dla 0% — teraz zwracają błąd.
- **Ceny RCE w PLN/MWh** są normalizowane do PLN/kWh.
- **Dzienna propozycja** przeniesiona z 14:00 na 16:00 (ceny na jutro nie były jeszcze opublikowane).
- G12w: święta traktowane jak dzień pozaszczytowy.
- Sprzedaż z harmonogramu nie startuje, gdy nie ma odczytu mocy z sieci.

## Nowe funkcje
1. **Reakcja na niskie/ujemne ceny RCE** — wstrzymuje eksport (Zero Export), po powrocie ceny (+histereza 0,02) wznawia sprzedaż.
2. **Sprawdzanie opłacalności** — `cena × sprawność − koszt alternatywny ≥ min. marża`.
3. **Dynamiczna rezerwa SOC** — energia potrzebna domowi do czasu, aż PV pokryje zużycie.
4. **Dziennik decyzji + odczyt zwrotny** — sensor `sensor.bms_decision_log`, weryfikacja komend po 20 s, jedno ponowienie.
5. **Bilans w PLN** — dziś / miesiąc / łącznie, wykres 31 dni.
6. **Auto-stosowanie propozycji** — z limitem przesunięcia, kontrolą par start/stop, wstrzymaniem w trakcie pracy i cofnięciem.
7. **Dni tygodnia + polskie święta** oraz tryb cykliczny harmonogramu.

Wszystkie nowe funkcje automatyczne są domyślnie **wyłączone** (przełączniki w zakładce „💰 Zysk i log”).
Wyjątki włączone domyślnie: dni tygodnia, „święta jak niedziela”, odczyt zwrotny komend.
