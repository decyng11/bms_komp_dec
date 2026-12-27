<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg"><img src="assets/logo.svg" width="360" alt="DecSpec EMS"></picture></p>

# DecSpec EMS

Integracja Home Assistanta, która pilnuje, kiedy falownik Deye ma ładować baterię z sieci, kiedy ją oddawać i kiedy blokować ładowanie z paneli. Plan na najbliższą dobę powstaje z cen prądu, prognozy produkcji z paneli i tego, ile dom zwykle zużywa. Do tego jest karta na pulpit: przepływ energii na żywo, plan, bilans w złotych, powiadomienia i dodatkowe urządzenia.

<p align="center"><img src="assets/screens/glowny.png" width="760" alt="Karta: ekran główny"></p>

## Spis możliwości

- [Ekran główny](#ekran-główny)
- [Plan na dobę i harmonogram](#plan-na-dobę-i-harmonogram)
- [Prognoza produkcji z paneli](#prognoza-produkcji-z-paneli)
- [Prognoza zużycia](#prognoza-zużycia)
- [Ceny i taryfy](#ceny-i-taryfy)
- [Dzwonek: propozycje i powiadomienia](#dzwonek-propozycje-i-powiadomienia)
- [Rozliczenia, oszczędności i zdrowie baterii](#rozliczenia-oszczędności-i-zdrowie-baterii)
- [Dodatkowe urządzenia](#dodatkowe-urządzenia)
- [Zabezpieczenia](#zabezpieczenia)
- [Ustawienia (dawniej Diagnostyka) i autotest](#ustawienia-dawniej-diagnostyka-i-autotest)

## Ekran główny

Na górze są bieżące ceny kupna i sprzedaży oraz prognoza pogody i produkcji paneli na 7 dni (z zakresem niepewności). Niżej przepływ energii na żywo (panele, dom, sieć, bateria), kafelka „Bateria” z informacją, kiedy będzie pełna albo kiedy dojdzie do progu odcięcia falownika, paski produkcji i zużycia oraz tabela „Sprzedaż i zakup energii” (dziś, miesiąc, razem) z szacunkiem, ile prądu kosztowałoby bez paneli i baterii.

Karta działa tak samo na telefonie, ma jasny i ciemny motyw. Styl wyglądu (Klasyczny — domyślny, Material 3, Szkło, Matryca, Przestrzeń, Komfort, Bohater) wybierasz przyciskiem 🎨 w nagłówku (każdy użytkownik, bez hasła) albo w Ustawienia → Wygląd.

**Własny układ.** W oknie 🎨 „Edytuj układ na panelu” włącza tryb edycji: kafelki wykresów, planów i ustawień przestawiasz przeciągnięciem (⠿) albo przyciskami ↑ ↓, zbędne ukrywasz („Ukryj”; ukryty kafelek zostaje jako pasek z „Pokaż”), a listą „⇄ Przenieś…” przenosisz kafelek na inną zakładkę — ląduje na jej końcu i działa tak samo jak na swojej (np. schemat przepływu mocy na zakładce Plan albo „Bilans w PLN” na Głównym). To samo zrobisz w Ustawienia → Wygląd → Układ panelu. Kafelek przeniesiony z innej zakładki ma dopisek „z: Plan”; „Przywróć tę zakładkę” i „Przywróć domyślny” cofają także przeniesienia. W trybie prostym przeniesienia są ignorowane (wracają po jego wyłączeniu). Pogoda zostaje na górze każdej zakładki. Alerty zawsze zostają widoczne.

**Urządzenia na ekranie głównym.** Urządzenia dodane w zakładce „Urządzenia” pojawiają się jako małe ikony pod węzłem „dom” na schemacie przepływu mocy (we wszystkich stylach): symbol i moc, a po dotknięciu okienko z nazwą, stanem „pracuje”, dzisiejszym zużyciem (kWh i zł) i pokojem — te same dane co w zakładce. Mieszczą się cztery miejsca; przy większej liczbie urządzeń widać trzy (pracujące mają pierwszeństwo) i węzeł „+N” z resztą w okienku. Bez dodanych urządzeń schemat wygląda jak dotąd.

**Wygląd jest per użytkownik Home Assistant.** Styl, motyw (jasny / ciemny) i układ panelu zapisują się na koncie zalogowanego użytkownika HA (dane użytkownika HA — dla każdego, nie tylko administratora), więc ten sam wygląd widzisz na telefonie, tablecie i komputerze, a pozostali domownicy mają własny. Przeglądarka trzyma kopię na szybki start; nowszy zapis wygrywa, a zmianę z innego urządzenia panel pobiera po wejściu na stronę i po powrocie do karty. Pierwsze uruchomienie po aktualizacji wysyła na konto to, co masz już ustawione w tej przeglądarce. Dwóch użytkowników na jednej przeglądarce nie dziedziczy swoich wyglądów. Gdy konto jest niedostępne (np. bardzo stary HA albo chwilowy błąd), wygląd działa i zapisuje się lokalnie — okno 🎨 uczciwie to zaznacza.

**Mała karta do dashboardu.** Obok pełnego panelu możesz dodać małą kartę `custom:bms-mini-card` (w wyborze kart: „DecSpec EMS — mała karta”): bateria, moce, pasek planu na 24 h i opis, co EMS planuje na najbliższą dobę (ładowanie z sieci i z PV, sprzedaż, SOC, szacunkowy koszt).

```yaml
type: custom:bms-mini-card
title: DecSpec EMS        # opcjonalnie
navigation_path: /lovelace/ems  # opcjonalnie: klik otwiera ten widok
show_flow: true               # moce PV / dom / sieć / bateria
show_strip: true              # pasek planu 24 h
show_summary: true            # opis „Co EMS planuje na najbliższe 24 h”
```

<p align="center"><img src="assets/screens/glowny_tel.png" width="300" alt="Karta na telefonie"></p>

## Plan na dobę i harmonogram

Plan na 24 godziny ładuje baterię z sieci w najtańszych godzinach, oddaje ją, gdy prąd jest drogi, i blokuje ładowanie z paneli, gdy opłaca się eksportować. Jeśli podasz cenę baterii i liczbę cykli, planer dolicza koszt jej zużycia i nie ładuje ani nie sprzedaje, gdy to się nie opłaca. Bierze pod uwagę próg odcięcia falownika, zapas na noc i bieżące zużycie domu.

W zakładce EMS widać wykres planu (SOC, ceny kupna i sprzedaży godzina po godzinie, ładowanie, sprzedaż, szczyt taryfy), zmiany, które plan zakłada w harmonogramie, i przełączniki sprzedaży, ładowania z sieci oraz blokady ładowania z paneli. „Inteligentny harmonogram” po kliknięciu „Zaproponuj” pokazuje każdą decyzję z uzasadnieniem.

<p align="center"><img src="assets/screens/ems_plan.png" width="680" alt="Zakładka Plan"></p>

Plan sprawdza też sprzedaż w oknach 3, 2 i 1 godziny, planuje mniejszą moc, gdy energii jest mało, i przy każdej zmianie decyzji zapisuje w dzienniku powód. Poprawnie przechodzi zmianę czasu (doby 23 h i 25 h).

## Prognoza produkcji z paneli

Źródłem jest Solcast albo Forecast.Solar. EMS rano zapisuje prognozę na 7 dni i po fakcie porównuje ją z wykonaniem, więc uczy się osobnej poprawki dla każdego dnia do przodu: dziś, jutro, za 2 dni i dalej. Do tego dochodzi stały wzorzec godzinowy (np. cień rano) i poprawka „na żywo” dla dzisiejszego dnia. Dni, w których falownik ucinał produkcję, bo bateria była pełna, nie uczą modelu.

Karta pokazuje prognozę po korekcie z zakresem i podpowiedzią z wartością surową. W „Ustawienia” → „Analizy i narzędzia” → „Trafność prognoz” jest błąd osobno dla każdego dnia do przodu, także po korekcie, więc widać, czy korekta pomaga. Ustawienie „Ostrożność prognozy PV w planie” pozwala liczyć plan z wartością bliższą wersji pesymistycznej. Prognoza nigdy nie będzie idealna, bo błąd pogody rośnie z odległością dnia, a zakres na karcie to pokazuje. Pełna korekta pojawia się po kilkunastu dniach zbierania danych.

## Prognoza zużycia

Zużycie domu jest liczone z historii zbieranej od zera, osobno dla dni powszednich i weekendów, z poprawką na temperaturę i sezon. Pierwsza prognoza pojawia się po 5 pełnych dniach, profil godzinowy po 3. Podejrzane sumy dnia (np. powtórzony wynik z poprzedniej doby) są oznaczane i pomijane. Tabela „Ostatnie 14 dni” pokazuje rzeczywiste zużycie i prognozę.

**Samostrojenie.** Raz na dobę (po 6:00) EMS przelicza współczynniki temperatury i sezonu oraz sprawdza kilkadziesiąt wariantów modelu na Twojej historii: dla każdego z ostatnich 30 dni liczy prognozę tylko z danych sprzed tego dnia i porównuje z wynikiem. Wariant zmienia się tylko wtedy, gdy jest o co najmniej 3% dokładniejszy od standardowego. Wynik widać pod tabelą „Ostatnie 14 dni”. Tak samo EMS dobiera okno uczenia (7, 14 albo 30 dni) dla prognozy PV.

## Ceny i taryfy

Obsługiwane są taryfy strefowe (np. G12w, z weekendami i świętami) oraz ceny dynamiczne godzinowe z RCE i Pstryka. Tabele cen sprzedaży i zakupu pokazują dziś i jutro, najtańsze i najdroższe godziny są zaznaczone kolorem. Ceny w planie są godzinowe.

<p align="center"><img src="assets/screens/wykresy_ceny.png" width="680" alt="Wykresy: przebiegi i ceny"></p>

## Dzwonek: propozycje i powiadomienia

W nagłówku karty jest dzwonek z licznikiem. Okno „Do decyzji” wyskakuje samo na środku ekranu, gdy przyjdzie nowa propozycja albo ostrzeżenie lub błąd (informacje czekają pod dzwonkiem; okno można też otworzyć dzwonkiem). Pokazywane są tylko propozycje, które coś zmieniają: każda ma znacznik ZMIENIAM, zmianę „było → będzie”, rozwijane „Dlaczego” i osobne przyciski **Potwierdź** i **Odrzuć**. Odrzuconą propozycję integracja zapamiętuje do czasu, aż plan zaproponuje inną godzinę, a auto-stosowanie jej nie wykona. Pod propozycjami jest skrzynka powiadomień: podsumowania, alarmy i informacje z ostatnich 14 dni. Skrzynka czyta się sama (autoodczyt, można wyłączyć): informacje stają się przeczytane po zamknięciu okna albo po 6 godzinach, powtórka tego samego komunikatu zastępuje starszy, a ostrzeżenie znika z nieprzeczytanych, gdy sytuacja minie. Błędy i nieodhaczone ostrzeżenia zostają nieprzeczytane, dopóki ich nie odhaczysz, więc nic ważnego nie ucieka.

<p align="center"><img src="assets/screens/dzwonek.png" width="560" alt="Dzwonek: propozycje i powiadomienia"></p>

Powiadomień jest ponad trzydzieści rodzajów (bateria, falownik, ceny i plan, działanie, urządzenia, podsumowania). Każdy włączasz osobno, wybierasz, czy trafia na telefon, jak często może przyjść, i czy może przyjść w ciszy nocnej. Są podsumowania dzienne, tygodniowe i miesięczne, w tym ile prądu kosztowałoby bez PV i baterii i skąd była energia dla domu. Jest też powiadomienie o oknie arbitrażu na jutro. Przy ustawieniach jest wybór poziomu „na telefon”: wszystkie, ważne i krytyczne (domyślnie) albo tylko krytyczne. Krytyczne to bateria, falownik, zabezpieczenia, zagrożony plan i straż poranka; ważne to braki danych, zmiany harmonogramu, podsumowania i ujemne ceny jutro; reszta to informacje (cykle urządzeń, podpowiedzi). Rodzaje pominięte przez wybrany poziom nie idą na telefon ani do powiadomień Home Assistanta, ale zawsze trafiają do dzwonka w panelu. Ustawienia są w Diagnostyce i działają także przy zamkniętej karcie.

<p align="center"><img src="assets/screens/powiadomienia_ustawienia.png" width="560" alt="Konfigurator powiadomień"></p>

## Rozliczenia, oszczędności i zdrowie baterii

Zakładka „Zysk” to krótki przegląd: bilans dziś, w tym miesiącu i łącznie z wykresem z 14 dni, jedna kwota oszczędności za 30 dni (wobec domu z tym samym PV, ale bez baterii) i lista „Co EMS zrobił dziś”. „Rachunek za prąd” (Ustawienia) ma bieżący rachunek, cel miesięczny, godziny wg PGE i raport miesięczny z wykresem dni na plus i na minus. „Analizy i narzędzia” (Ustawienia) mają oszczędności za wybrany okres, symulację roczną i porównanie taryf, trafność prognoz, test zaniku sieci, ocenę rozbudowy, sprawność cyklu baterii z trendem z 7, 30 i 90 dni oraz dziennik decyzji. Funkcje automatyczne (reakcja na niskie i ujemne ceny, dynamiczna rezerwa SOC, auto-stosowanie propozycji z możliwością cofnięcia) i porady do ustawień są w „Ustawienia” → „EMS”. W symulacji rocznej widać licznik godzin z ujemną ceną sprzedaży i zakupu oraz ich koszt; jeśli „Samo PV” wychodzi drożej niż „Bez PV”, panel mówi, czy to wina ujemnych cen, czy błędnych cen w danych.

<p align="center"><img src="assets/screens/zysk_raport.png" width="680" alt="Zakładka Zysk"></p>

## Dodatkowe urządzenia

Integracja potrafi sama znaleźć w Home Assistancie liczniki kWh (pralka, pompa ciepła, bojler) i pokazuje ich zużycie, koszty, ranking, porównanie miesięcy, zużycie według pomieszczeń i mapę godzin pracy. Wskazuje najlepszą godzinę dla urządzeń elastycznych i niezidentyfikowane odbiorniki. Wybrane urządzenia (np. bojler) EMS może sam włączać przy nadwyżce z paneli albo w najtańszych godzinach, jeśli na to pozwolisz.

<p align="center"><img src="assets/screens/urzadzenia.png" width="680" alt="Zakładka Urządzenia"></p>

## Zabezpieczenia

- Po instalacji zapis do falownika i automatyczne stosowanie planu są wyłączone. Przełącznik „Auto-stosowanie: tylko podgląd” pokazuje, co plan by zrobił, bez zapisu.
- Auto-stosowanie ma limit przesunięcia godzin (liczony krótszą drogą przez północ; nie dotyczy okna ładowania wymaganego przez plan), pilnuje spójności par START/STOP, nie rusza trwających operacji i można je cofnąć.
- Komendy są weryfikowane odczytem zwrotnym, a wartość, która zmieniła się po zapisie, wywołuje powiadomienie.
- Ochrona przyłącza (Deye): w zakładce EMS ustawiasz własny limit poboru z sieci (kW) i opcjonalnie sufit mocy ładowania z sieci. Gdy dom i ładowanie baterii go przekraczają, EMS zmniejsza prąd ładowania, a gdy jest zapas, przywraca go. Domyślnie wyłączone.
- Blokada sprzedaży z baterii, gdy chwilowy import z sieci albo import z całego dnia jest za duży.
- Tryb urlopowy, reakcja na niskie i ujemne ceny, zabezpieczenie przed niskim SOC.
- Inne marki niż Deye (Huawei, Sungrow, FoxESS, SolaX, GoodWe, Growatt, SolarEdge, Fronius, Kostal, SMA, Solis, Sigenergy, SAJ, AlphaESS, Victron, Sofar i inne) są obsługiwane eksperymentalnie: na start EMS tylko zapisuje w dzienniku, co by ustawił. Lista i instrukcje: docs/FALOWNIKI.md.
- Baterie BMS (zakładka domyślnie ukryta, włączasz ją w Ustawieniach): odczyt ogniw, temperatur i alarmów przez Bluetooth, kabel, encje Home Assistanta albo drugi EMS. Tylko odczyt. Opis i lista baterii: [docs/BATERIE-BMS.md](docs/BATERIE-BMS.md).

## Ustawienia (dawniej Diagnostyka) i autotest

Parametry falownika, strefy czasowe, alarmy, kopie ustawień, tryby i kreator instalacji są w Diagnostyce (widocznej tylko dla administratorów Home Assistant, bez dodatkowego hasła). Autotest sprawdza na żywo dane z falownika, prognozę, ceny i urządzenia i daje raport do skopiowania. Ma też grupę „Auto-stosowanie” (czy działa, co czeka na zastosowanie i dlaczego) oraz historię ostatnich 20 prób: kiedy, skąd (na żywo, codzienna propozycja, ręcznie) i co zastosowano albo dlaczego nie. Przycisk „📨 Raport do zgłoszenia” zbiera w jednym kliknięciu wersję, ustawienia, plan, auto-stosowanie, autotest i dziennik, kopiuje je do schowka i pozwala pobrać jako .txt; adresy, numery seryjne, e-maile i usługa powiadomień są zamazane, a hasła nie trafiają do raportu. Problemy, które trwają dłużej (brak danych z falownika, brak ceny, brak prognozy), pojawiają się też w Ustawienia, Naprawy.

Szczegółowa instrukcja obsługi z opisem każdej zakładki jest w pliku [Instrukcja_DecSpec_EMS.pdf](docs/Instrukcja_DecSpec_EMS.pdf).

## Status kilku instalacji naraz (opcjonalnie)

Jeśli prowadzisz EMS u siebie i u znajomych, skrypt [tools/fleet_status.py](tools/fleet_status.py) pokaże na jednej liście lub stronie HTML, co u kogo „dziś nie działa” i jak wypadła ostatnia ocena planu. Działa poza Home Assistantem (sama biblioteka standardowa Pythona), tylko odczytuje dwa czujniki EMS przez sieć prywatną (np. Tailscale) i niczego nie zmienia. Wymaga zgody znajomego i jego tokenu — token Home Assistanta nie jest „tylko do odczytu”, więc dla znajomego załóż osobne konto bez uprawnień administratora. Szczegóły i przykład pliku konfiguracyjnego są na początku skryptu.

## Czego potrzebujesz

Home Assistanta w wersji 2024.11 lub nowszej (tyle wpisałem w `hacs.json`, na starszych nie sprawdzałem) i hybrydowego falownika Deye z loggerem Solarman. Falowniki Sofar z magazynem (G3 i hybrydowe) są obsługiwane eksperymentalnie: na start EMS tylko zapisuje w dzienniku, co by ustawił, a zapis włączasz sam, gdy to sprawdzisz. Falownik możesz podłączyć przez integrację ha-solarman albo bezpośrednio do loggera, ale to drugie jest na razie eksperymentalne. Reszta jest opcjonalna: ceny z RCE lub Pstryka, prognoza PV i encja pogody.

## Instalacja

Przez HACS, jeśli repozytorium jest publiczne (HACS nie pobiera z prywatnych):

1. W HACS otwórz menu ⋮ i wybierz „Niestandardowe repozytoria”.
2. Wklej adres tego repozytorium i jako typ wybierz „Integracja”.
3. Znajdź „DecSpec EMS” i kliknij „Pobierz”.
4. Zrestartuj Home Assistanta.

Ręcznie, co działa także z prywatnego repozytorium:

1. W zakładce Releases pobierz `bms_komp_dec.zip` z najnowszego wydania.
2. Rozpakuj go do `/config/custom_components/bms_komp_dec/`. W archiwum od razu są pliki integracji, bez dodatkowego folderu.
3. Zrestartuj Home Assistanta.

## Pierwsze uruchomienie

1. Wejdź w Ustawienia, Urządzenia i usługi, Dodaj integrację i wybierz „DecSpec EMS”.
2. Wybierz „Kreator: falownik + planer w jednym”. Doda falownik (albo użyje tego z ha-solarman), poczeka na pierwsze odczyty i dopasuje encje. Przez pierwsze kilkadziesiąt sekund falownik może jeszcze nie odpowiadać, to normalne.
3. Po instalacji zapis do falownika i automatyczne stosowanie planu są wyłączone. Włączasz je sam, kiedy będziesz gotowy. Przełącznik „Auto-stosowanie: tylko podgląd” pokazuje, co plan by zrobił, bez zapisu do falownika.
4. Dodaj kartę na pulpit: tryb edycji, „Dodaj kartę”, „DecSpec EMS” (typ `custom:bms-panel-card`). Zasób z kodem karty integracja dodaje sama.

## Aktualizacja

W HACS pojawi się powiadomienie o nowej wersji. Ręcznie zrób kopię zapasową, usuń stary folder `bms_komp_dec`, rozpakuj nową wersję i zrestartuj Home Assistanta. Potem odśwież przeglądarkę (Ctrl+F5, w aplikacji na telefonie wyczyść pamięć podręczną), żeby nie została stara karta.

Co się zmieniło w kolejnych wersjach, jest w [CHANGELOG.md](CHANGELOG.md).

## Gdy coś nie działa

Najprościej: w Ustawieniach, Autotest kliknij „📨 Raport do zgłoszenia” i wklej raport w zgłoszeniu. Możesz też uruchomić autotest i skopiować jego raport. Możesz też pobrać plik diagnostyczny: Ustawienia, Urządzenia i usługi, DecSpec EMS, menu ⋮, „Pobierz diagnostykę”. Adres i numer seryjny falownika oraz usługa powiadomień są w nim ukryte.

## Uwaga

Integracja steruje falownikiem i magazynem energii. Używasz jej na własną odpowiedzialność, więcej w pliku [LICENSE](LICENSE). Na początek zostaw zapis do falownika wyłączony i zobacz, co proponuje plan.

## Licencja

Wszelkie prawa zastrzeżone. Możesz zainstalować integrację u siebie do użytku osobistego, ale bez zgody autora nie wolno jej kopiować, przerabiać na dalsze udostępnianie ani używać komercyjnie.

Kod w `custom_components/bms_komp_dec/direct/` pochodzi z projektów ha-solarman i pysolarman (MIT) oraz umodbus (MPL-2.0) i ma własne licencje, które leżą obok w plikach `LICENSE-*.txt`. Biblioteki Chart.js 4.4.1 i chartjs-adapter-date-fns 3.0.0 (MIT) są dołączone w `frontend/vendor/`, dzięki czemu wykresy działają bez dostępu przeglądarki do internetu.
