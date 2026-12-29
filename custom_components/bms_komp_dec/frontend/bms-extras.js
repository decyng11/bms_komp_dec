/**
 * DecSpec EMS — moduł dodatków (plan 24 h, raport, zdrowie baterii, kreator)
 * Ładowany na żądanie przez bms-panel.js (kontrakt modułu: 1). Nie dodawaj tego pliku do zasobów dashboardu ręcznie.
 */
(function () {
  'use strict';
  const install = function (BmsPanel, shared) {
    const TC = shared.TC;
    const BMS_INFO = { card: shared.version || '', url: shared.urlVersion || '' };
    // Co nowego po aktualizacji: pokazywane raz na przeglądarkę, po zmianie wersji karty. Dopisuj nową wersję na górze.
    const WHATS_NEW = {
      '0.9.6.21': {
        items: [
          ['Panel przez chmurę', 'Na nowym Home Assistant znowu działają wykresy, konto PGE i licznik operatora.'],
          ['Wykres mocy', 'Gdy historia się nie wczyta, zobaczysz powód, a panel sam spróbuje ponownie.'],
        ]
      },
      '0.9.6.20': {
        items: [
          ['Falowniki off-grid', 'Axpert, MPP Solar, Anenji, EASUN, PowMr, SRNE, MUST, LuxPower i Growatt SPF, z instrukcją przy każdej marce. Nie były jeszcze sprawdzone na prawdziwym falowniku, więc startują w trybie próbnym.'],
          ['Aplikacja na telefon', 'Android i iPhone, instalowana prosto z decspec.eu, z powiadomieniami. Najpierw połącz EMS z chmurą: Ustawienia → Chmura.'],
          ['Doładuj z sieci', 'Pokazuje, o której bateria dojdzie do wybranego poziomu.'],
          ['Poprawki', '„Serwis i diagnostyka” nie znika z Ustawień, a alarmy o liczniku i o zmianie ustawień falownika nie włączają się fałszywie.'],
        ]
      },
      '0.9.6.19': {
        items: [
          ['Bezpieczeństwo', 'System przeszedł próby włamania, a znalezione luki są usunięte. Szczegóły w opisie zmian.'],
          ['Prognoza PV na 7 dni', 'Gdy źródło podaje tylko dziś i jutro, dalsze dni liczy EMS i oznacza je „~”. Korekta uczy się osobno dla każdego dnia do przodu.'],
          ['Wykresy', 'Przedziały 7, 30 i 90 dni działają. Słońce i chmury oraz prognoza i wykonanie są narysowane od nowa.'],
          ['Pisanie bez migania', 'Klawiatura nie znika podczas wpisywania danych.'],
          ['Kolorystyka AMOLED', 'Całkiem czarne tło. Ustawienia → Wygląd panelu.'],
        ]
      },
      '0.9.6.18': {
        items: [
          ['Nowy ekran na telefonie i menu na dole', 'Przepływ energii mieści się na pierwszym ekranie. Miejsce menu, styl i trzy nowe kolorystyki wybierzesz w Ustawienia → Wygląd panelu.'],
          ['Baterie BMS', 'Ogniwa, temperatury i alarmy prosto z baterii: przez Bluetooth, kabel albo z Home Assistanta. Tylko odczyt. Włączysz to w Ustawieniach przełącznikiem „Baterie BMS”.'],
          ['17 nowych marek falowników', 'Huawei, Sungrow, FoxESS, SolaX, GoodWe, Growatt i inne przez Wi-Fi albo sieć, z instrukcją przy każdej marce. Zapis jest wyłączony, a sterowanie zaczyna w trybie próbnym.'],
          ['Kilka falowników', 'Ustawienia → Falowniki: dodawanie w 4 krokach i wspólny przepływ energii. Dodatkowe falowniki EMS tylko odczytuje.'],
          ['Kopia systemu i chmura', 'Jeden plik z ustawieniami i historią do pobrania oraz połączenie z własnym serwerem dla wielu instalacji.'],
        ]
      },
      '0.9.6.17': {
        items: [
          ['Menu z boku', 'Zakładki są teraz z lewej strony. Menu rozwija się po najechaniu, a na telefonie przyciskiem ☰.'],
          ['Zakładka Wykresy', 'Wszystkie wykresy w jednym miejscu, w tym widok Energia jak w Home Assistant z wyborem dnia, tygodnia, miesiąca, roku i porównaniem. Powtarzające się wykresy zostały usunięte.'],
          ['Przepływ energii', 'Wykres po najechaniu na element przepływu pokazuje tylko dzisiejszy dzień.']
        ]
      },
      '0.9.6.16': {
        items: [
          ['Ładowanie z sieci poprawione', '„Kończ ładowanie z sieci po celu” bierze teraz cel trwającego okna, a nie ostatniego z planu. Na nowym serwerze bez prognozy zużycia EMS ładuje do ustawionego celu i nie proponuje sprzedaży z baterii. Po każdym oknie jedno zdanie, dlaczego nie naładowało do celu. Jeśli wyłączyłeś przełącznik „Kończ ładowanie z sieci po celu”, możesz go włączyć.'],
          ['Ceny 2027 i planowane wyłączenia', 'Nowe ceny gotowych taryf przełączają się same od 1.01.2027. Po włączeniu EMS sprawdza planowane wyłączenia prądu i pyta, czy przed nimi naładować baterię.'],
          ['Nowe alarmy i dzienniki', 'Zanik pojedynczej fazy, przeciążona faza, grzałka i duże zużycie pompy ciepła, licznik falownika, który stoi, oraz dziennik zaników prądu do reklamacji.'],
          ['Karta na tablet i dzień wstecz', 'Nowa karta „DecSpec EMS — tablet na ścianę” oraz w zakładce Plan przegląd wybranego dnia godzina po godzinie.'],
          ['Więcej w Ustawieniach', 'Telefon do powiadomień z listy, pytania głosowe do Assist, licznik gwarancji baterii, miesięczne dane od operatora, kilka falowników i prostsze zakładki Zysk, Plan i Rachunek.'],
        ]
      },
      '0.9.6.15': {
        items: [
          ['Prostsza zakładka Zysk', 'Zysk pokazuje tylko dzisiejszy bilans, oszczędność z 30 dni, to, co EMS zrobił dziś, i dwa odnośniki. Funkcje automatyczne i porady są w Ustawienia → EMS, cel i raport miesięczny w Ustawienia → Rachunek za prąd, a oszczędności, trafność prognoz, symulacja, bateria i pełny dziennik w Ustawienia → Analizy i narzędzia.'],
          ['Konto PGE i licznik operatora', 'W Ustawieniach można zalogować się do PGE (faktury, kwota, termin, bank energii) oraz do licznika Tauron i Enea; Rachunek pokazuje też dane z integracji Pstryk. Połączenia nie były jeszcze sprawdzone na prawdziwych kontach.'],
          ['Reguły tygodniowe, strategie i mini karta', 'Reguły na wybrane dni i godziny (ładowanie, bez sprzedaży, bez ładowania), trzy strategie w profilach pracy oraz mini karta „Kiedy włączyć?” dla domowników.'],
          ['Domownicy tylko oglądają', 'Użytkownik Home Assistant bez praw administratora nie zmieni już ustawień EMS ani falownika i nie zobaczy danych z kont PGE i operatora.'],
          ['Pewniejszy STOP i zapis danych', 'STOP sprzedaży i ładowania jest ponawiany po przerwie w łączności, aż falownik potwierdzi. Uszkodzony zapis nie wyłącza funkcji, a wykresy nie pobierają nic z internetu.'],
        ]
      },
      '0.9.6.14': {
        items: [
          ['Ranking taryf na Twoim poborze', 'W Ustawienia → Analizy i narzędzia jest tabela: koszt Twojego poboru z sieci (ostatnie 30 dób, godzina po godzinie) w każdej z 27 gotowych taryf, w tym dynamicznych, z różnicą do Twojej taryfy.'],
          ['Kalkulator oszczędności bez dziwnych liczb', 'Ceny orientacyjne G11 i strefowej są aktualne (około 1,10 i 1,25/0,61 zł brutto), a po wybraniu gotowej taryfy porównania używają jej cen. Roczny zysk z PV uwzględnia porę roku, więc kilka zimowych dni nie zawyża ani nie zaniża wyniku liniowym ×365.'],
          ['Koniec fałszywego alarmu na falownikach HV', 'Na Deye HV flagi „battery_1_alarm” i „battery_1_fault” są włączone także przy zdrowym systemie, więc nie pokazują już czerwonego alarmu. Kody błędów Fxx działają jak dotąd.'],
        ]
      },
      '0.9.6.13': {
        items: [
          ['Zysk wg PGE', 'W Zysk i log nowe kafelki „Zysk wg PGE (dziś)” i „Wysłano netto (dziś)”. PGE rozlicza godzinami: pobór odejmuje się od oddania, a do rozliczenia trafia tylko nadwyżka wyceniona ceną z tej godziny. Brutto jest pod spodem drobnym drukiem, a tabela godzin pod kafelkami.'],
          ['Znaczniki ładowania przy pełnej baterii', 'Gdy bateria ma 100%, znaczniki „Ładowanie” i „Ładowanie z sieci” nie sugerują już, że coś się ładuje. Są przerywane i opisane „bateria pełna”: ładowanie jest tylko dozwolone.'],
          ['Taryfa zakupu do wyboru', 'W ustawieniach wybierasz gotową taryfę: PGE, Tauron, Enea, Energa, E.ON/Stoen (G11, G12, G12w, G13, G12r, G12n) albo dynamiczną (Tauron, PGE, Enea, Energa, Pstryk). Ustawia godziny stref i ceny końcowe brutto; ceny z PSE (RCE) EMS pobiera sam, więc nie trzeba ustawiać encji. Pole „Skąd ceny” pozwala wrócić do własnych encji.'],
          ['Czyszczenie dziennika i błędy HV', 'W Zysk i log są przyciski „Usuń ostrzeżenia i błędy” i „Wyczyść cały dziennik”. Falowniki wysokonapięciowe (np. Deye HP3) mają własne opisy kodów błędów, a 484 V na stringu PV nie jest już ostrzeżeniem (próg HV 950 V).'],
        ]
      },
      '0.9.6.12': {
        items: [
          ['Plan dnia zamrożony', 'Okna ładowania i sprzedaży zmieniają się tylko o 23:00, kiedy system stosuje plan na następny dzień. Jedyny wyjątek to jedna poprawka całego planu o 8:00 rano, na świeżych cenach i prognozie PV. Przełącznik „Plan dnia zamrożony” jest domyślnie włączony; wyłączony przywraca dotychczasowe poprawki w ciągu dnia.'],
          ['Uczenie się na błędach', 'Po każdej dobie system sprawdza, czy wieczorem zabrakło energii (bateria na progu i pobór z sieci) albo został duży nadmiar. Margines zużycia w planie rośnie o 3 punkty procentowe po niedoborze i maleje o 2 po dwóch dobach nadmiaru, w granicach 1,00–1,20. Zmiany są w dzienniku.'],
          ['Plan a obecne ustawienia falownika', 'Pod wykresem planu widać koszt najbliższych godzin przy programach Time of Use, które falownik ma wpisane teraz, obok kosztu planu EMS. Od razu wiadomo, ile daje plan i czy ręczny program nie jest gorszy.'],
          ['Ostrożność zużycia z cen', 'Nowy przełącznik (domyślnie wyłączony): plan liczy z zużyciem wyższym o margines wynikający z różnicy cen szczyt i noc oraz z błędów prognozy. Przy płaskich cenach nic się nie zmienia. Pod wykresem widać podgląd także przy wyłączonym przełączniku.'],
          ['Napięcie sieci', 'W Ustawienia → Monitor sieci i PV tabela napięcia sieci z ostatnich dni (maksimum, minuty powyżej 250 V i 253 V). Ostrzeżenie o wysokim napięciu raz na dobę, do skrzynki.'],
          ['Napięcia i temperatury', 'W Ustawienia → Monitor sieci i PV: napięcie każdej fazy sieci, baterii i stringów PV oraz temperatury baterii i falownika. Wartość teraz, dziś, 7 dni i rekord. Ostrzeżenia o gorącym falowniku i zbyt wysokim napięciu stringu (progi w ustawieniach powiadomień).'],
          ['Monitor PV', 'W Ustawienia → Monitor sieci i PV: moc i energia stringów PV1 i PV2, szczyt mocy, tabela dni z oceną (zgodnie z prognozą, słabo, śnieg, ograniczanie). Ostrzeżenia na telefon, gdy string przestaje produkować albo PV daje zero mimo słońca, oraz do skrzynki, gdy PV jest poniżej prognozy 3 doby z rzędu.'],
          ['Plan na dziś: najtańsze godziny', 'Taryfa dynamiczna: ładowanie z sieci szuka najtańszego bloku w całej reszcie dnia, także w dzień (gdy PV i tak nie naładuje baterii).'],
          ['Plan: koszt i scenariusze', 'Pod wykresem planu: szacunek kosztu w zł wobec „bez planu”, scenariusze słabego i dobrego PV, powód braku wstrzymania baterii oraz ostrzeżenie o rozjechanej cenie.'],
          ['Własne ceny z PSE', 'Osobne dopasowanie dla dni roboczych i wolnych (weekend, święta); prawdziwe ceny zapamiętywane na stałe, więc nauka trwa także po przełączeniu źródła na feed.'],
          ['Prognoza PV: dzień, poziom, śnieg', 'Korekta na żywo uwzględnia cały dotychczasowy dzień, dni słabe i mocne mają osobne współczynniki, a po mrozie i słabym wczoraj prognoza rano jest obcinana (śnieg na panelach).'],
          ['Mniej powiadomień', 'Nowe ustawienia domyślne: na telefon tylko to, co wymaga reakcji (alarmy, niski SOC, zanik sieci, plan dojdzie do progu); ceny, prognozy i wskazówki trafiają do skrzynki, część jest wyłączona. Twoje zapisane ustawienia zostają.'],
          ['Tabela: kolumna Wczoraj', 'W tabeli „Sprzedaż i zakup energii” jest nowa kolumna z wczorajszym dniem.'],
          ['Naprawa wyładowania wpisu', 'Koniec błędu „a coroutine was expected” w logu HA przy przeładowaniu integracji.'],
        ],
      },
      '0.9.6.11': {
        items: [
          ['Taryfa dynamiczna: tania noc', 'Gdy jutro zaczyna się krótkim szczytem od 00:00, plan wyznacza tanią noc po nim i ładuje tam, a nie w drogich godzinach wieczoru.'],
          ['Raport: Wstrzymanie baterii', 'Raport diagnostyczny ma sekcję z powodem, dla którego bateria nie jest wstrzymywana (brak programów Time of Use, ładowanie w aktywnym programie, brak godzin w planie).'],
          ['Autotest PV', 'Koniec fałszywego ostrzeżenia o sumie godzinowej prognozy PV (porównanie surowej z surową).'],
          ['Autostosowanie szybsze', 'Plan na żywo jest wpisywany do falownika, gdy jest stabilny ≥ 10 min (było 30), a kolejna zmiana najwcześniej po 30 min (było 60).'],
        ],
      },
      '0.9.6.10': {
        items: [
          ['Wstrzymanie baterii w Trybach', 'Przełącznik „Wstrzymanie baterii” jest teraz w Ustawienia → Tryby (wcześniej nie miał wejścia w karcie, a domyślnie jest wyłączony). Włącz go, żeby bateria stała w tanich godzinach do drogiego szczytu, np. w weekend.'],
        ],
      },
      '0.9.6.9': {
        items: [
          ['Wstrzymanie baterii na weekend', 'Plan wstrzymania patrzy teraz 72 h w przód i widzi poniedziałkowy szczyt: przy 48 h tanich cen (G12w) bateria stoi do szczytu, zamiast rozładować się i doładować po tej samej cenie.'],
          ['Prognozy: ocena i zespół', 'Karta oceny prognoz (zużycie, kształt dnia, PV, SOC), przedział ufności z rzeczywistych błędów oraz nowy przełącznik „Zespół prognoz PV” (średnia ważona źródeł wg ich błędów). Model „Uczący się” startuje od 14 dni.'],
          ['Nowa zakładka „Rachunek”', 'Prognoza rachunku za prąd i „do zapłaty dotychczas”: strefy taryfy, depozyt prosumenta (net-billing) lub magazyn kWh, opłaty stałe, odczyty licznika, historia okresów. Wszystko ustawisz w zakładce; schowasz ją w Ustawieniach → Tryby.'],
          ['Mądrzejszy model „Uczący się”', 'Model zużycia bierze teraz pod uwagę zachmurzenie z prognozy pogody, mocniej liczy świeże dni (starsze tracą wagę co ~60 dni) i inaczej układa dobę w dzień wolny zimą niż latem. Prognozowaną temperaturę na jutro uwzględniał już wcześniej.'],
          ['Modele: tydzień temu, przedział, Mieszany', 'W zakładce Modele: model odniesienia „tydzień temu”, przedział niepewności na jutro, nowy tryb „Mieszany” (średnia obu modeli) oraz oznaczanie dni urlopu i anomalii, które nie uczą modelu.'],
        ],
      },
      '0.9.6.8': {
        items: [
          ['Wstrzymanie baterii', 'W taniej strefie (przy każdej taryfie) plan zostawia baterię na droższe godziny: dom jedzie wtedy z sieci, a w tabeli widać „Bateria wstrzymana”. EMS podnosi SOC aktywnego programu Time of Use do bieżącego SOC baterii (falownik nie ma czego rozładować) i przywraca go po tych godzinach; przy zaniku sieci robi to od razu. Wyłączysz to przełącznikiem „Wstrzymanie baterii”.'],
          ['Czysta prognoza', 'Nowy przełącznik „Czysta prognoza” wyłącza jednym kliknięciem wszystkie korekty: PV z historii i ostrożność, korektę zużycia na żywo oraz samokorektę prognozy zużycia. Plan liczy wtedy z surowych prognoz.'],
          ['Oszczędności wstrzymania baterii', 'W Zysk i log → Rachunek i cel pojawia się licznik: ile godzin bateria stała, ile energii dom wziął wtedy z sieci i ile złotych zostało dzięki temu na droższe godziny.'],
          ['Modele zużycia', 'Drugi model prognozy zużycia: „Uczący się” (regresja na Twojej historii). Włącz zakładkę w Ustawienia → Tryby → „Zakładka Modele”: wybierasz model ręcznie, widzisz tabelę porównania z klasycznym i wykres godzinowy.'],
        ],
      },
      '0.9.6.7': {
        items: [
          ['Open-Meteo Solar Forecast', 'Prognoza PV z integracji Open-Meteo Solar Forecast (HACS) działa jako główna, także godzinowo: ustaw jej encje „energy_production_today / tomorrow” w Ustawieniach jako prognozę PV na dziś i jutro.'],
        ],
      },
      '0.9.6.6': {
        items: [
          ['Miesięczna prognoza zużycia', 'W Zysk i log → Rachunek i cel: zużycie domu w miesiącu (dotąd + prognoza reszty), a w rozwijanej tabeli doba po dobie prognoza obok realnego zużycia.'],
          ['Mądrzejsze ładowanie z sieci', 'Plan nie kupuje już prądu w najdroższych godzinach na brzegu okna ładowania (np. 2,21 zł wieczorem przy 1,09 zł o 23:00), jeśli bateria i tak osiągnie cel w tańszych godzinach.'],
        ],
      },
      '0.9.6.5': {
        items: [
          ['Rozliczenie oszczędności', 'Oszczędność uwzględnia teraz energię, która została w baterii na koniec dnia (albo z niej ubyła). Dzień z doładowaniem baterii z sieci nie wychodzi już sztucznie na minus.'],
          ['Szybkie akcje w nagłówku', 'Przycisk ⚡ obok dzwonka otwiera okno z szybkimi akcjami z każdej zakładki; plakietka pokazuje, ile ich działa.'],
          ['Sumy dnia z prognozą', 'Przy PV, domu i sieci widać „dziś 3,2 / 5,1 kWh”: ile już było i ile wyjdzie do końca dnia (na ekranie głównym i małej karcie).'],
          ['Mini karta ze schematem', 'Mała karta pokazuje schemat przepływu jak na ekranie głównym (PV, dom, sieć, bateria). Pasek planu i opis planu bez zmian.'],
          ['Mapa „Kiedy pracuje”', 'W każdej kratce widać zużycie w kWh, a z prawej sumę doby.'],
          ['Wczoraj: plan kontra fakt', 'W tabeli „Wczoraj” każda godzina ma kropkę (zielona, żółta, czerwona): czy bateria zrobiła to, co zaplanowano. Nad tabelą widać, ile godzin się zgadzało, a w kolumnie SOC „plan→fakt”.'],
          ['Alert o rozjechanych prognozach', 'Gdy prognoza PV albo zużycia przez kilka dób z rzędu była stale za wysoka lub za niska, dostaniesz jedno powiadomienie w tygodniu (do wyłączenia w ustawieniach powiadomień).'],
          ['Porównanie rok do roku', 'Czytelniejszy opis, kiedy porównanie będzie dostępne.'],
        ],
      },
      '0.9.6.4': {
        items: [
          ['Szybkie akcje', 'Zakładka Plan: ignoruj plan, doładuj z sieci, sprzedaj z baterii i zablokuj ładowanie z PV na wybrany czas. Uruchomione akcje są podświetlone.'],
          ['Dłuższa korekta zużycia', 'Gdy dom bierze wyraźnie więcej niż w prognozie od 3 godzin z rzędu, podwyżka prognozy wygasa wolniej (do 7 godzin, max +2,5 kW) zamiast po 3 godzinach.'],
          ['Krótsze powiadomienia', 'W panelu pierwsza linia i „Szczegóły”; na telefon jedna linia (podsumowanie z zużyciem domu).'],
          ['Porównania taryf od razu', 'Ceny orientacyjne G11 i G12, tabela „Zwykły dom bez PV i baterii”, G12 osobno od G12w.'],
          ['Bez trybu burzowego', 'Tryb burzowy usunięty; tryb urlopowy zostaje.'],
          ['Powiadomienia nie zapychają', 'Powtarzający się komunikat zlewa się w jeden wpis z licznikiem ×N; zamknięcie okienka oznacza informacje i ostrzeżenia jako przeczytane.'],
          ['Spokojniejsza moc ładowania', 'Dopasowana moc ładowania z sieci zmienia się co najwyżej co 15 minut i w krokach po 5 A.'],
          ['Nowy styl „Bohater”', 'Ustawienia → Wygląd → Styl: ciemnozielona karta baterii i białe zaokrąglone karty.'],
          ['Kopia ustawień', 'EMS → Kopia ustawień: zapis do pliku i wczytanie z podglądem zmian.'],
        ],
      },
      '0.9.6.3': {
        items: [
          ['Powiadomienia nie zapychają', 'Powtarzający się komunikat zlewa się w jeden wpis z licznikiem ×N, zamiast dodawać kolejne.'],
          ['Same się czytają', 'Zamknięcie okienka oznacza informacje i ostrzeżenia jako przeczytane; ostrzeżenia czytają się też same po 24 h, błędy po 72 h.'],
          ['Spokojniejsza moc ładowania', 'Dopasowana moc ładowania z sieci zmienia się co najwyżej co 15 minut i w krokach po 5 A.'],
          ['Dopasowanie mocy do celu', 'Ty ustalasz maksimum, a w oknie ładowania EMS dobiera niższą moc, żeby cel wypadł na końcu okna.'],
          ['Nowy styl „Bohater”', 'Ustawienia → Wygląd → Styl: ciemnozielona karta baterii i białe zaokrąglone karty.'],
          ['Kopia ustawień', 'EMS → Kopia ustawień: zapis do pliku i wczytanie z podglądem zmian.'],
        ],
      },
      '0.9.6.2': {
        items: [
          ['Spokojniejsza moc ładowania', 'Dopasowana moc ładowania z sieci zmienia się co najwyżej co 15 minut i w krokach po 5 A, więc falownik nie dostaje ciągłych zmian.'],
          ['Dopasowanie mocy do celu', 'Ty ustalasz maksimum, a w oknie ładowania EMS dobiera niższą moc, żeby cel wypadł na końcu okna.'],
          ['Zwijany opis planu', 'Plan → „Co EMS planuje na najbliższe 24 h”: klik w nagłówek zwija i rozwija opis.'],
          ['Nowy styl „Bohater”', 'Ustawienia → Wygląd → Styl: ciemnozielona karta baterii i białe zaokrąglone karty.'],
          ['Kopia ustawień', 'EMS → Kopia ustawień: zapis do pliku i wczytanie z podglądem zmian.'],
        ],
        check: 'Warto zajrzeć: Ustawienia → EMS → „Moc ładowania z sieci” (maksimum; poniżej niego EMS dobiera moc sam).',
      },
      '0.9.6.0': {
        items: [
          ['Stabilniejszy plan', 'Plan nie zmienia decyzji bez wyraźnego zysku. Zmiany widać na osi decyzji w Zysk i log.'],
          ['Porady z jednym kliknięciem', 'Zysk i log → Porady: „Zastosuj” i „Cofnij” przy ustawieniach, które warto zmienić.'],
          ['Kopia ustawień', 'EMS → Kopia ustawień: zapis do pliku i wczytanie z podglądem zmian.'],
          ['Nowa marka: GoodWe', 'Domyślnie w trybie próbnym (komendy tylko w dzienniku). Sprawdź kroki w Sprawdzeniu, zanim wyłączysz tryb próbny.'],
          ['Czujniki pod kontrolą', 'EMS ostrzega, gdy PV stoi na zerze w słoneczny dzień albo SOC się zawiesił.'],
          ['Rok do roku', 'Zysk i log → Oszczędności: ostatnie 30 dni wobec tego samego okresu rok temu.'],
        ],
        check: 'Warto zajrzeć: Ustawienia → Sprawdzenie (nowe pozycje) oraz Wyszukiwarka w Ustawieniach.',
      },
    };
    const WN_KEY = 'bms_whatsnew_seen';
    // =====================================================================
    //  DODATKI: wspólne narzędzia, style i rysowanie (plan 24 h, raport, zdrowie baterii, kreator instalacji)
    //  Dane liczy integracja (sensory plan_curve / monthly_report / battery_health, usługi health_check,
    //  monthly_report, get_plan) — ten moduł tylko je wyświetla, niczego nie zapisuje do falownika.
    // =====================================================================
    const exEsc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const exNum = (v) => (v === null || v === undefined || v === '' || isNaN(Number(v))) ? null : Number(v);
    const exFmt = (v, d, unit) => { const n = exNum(v); return n === null ? '—' : n.toFixed(d == null ? 1 : d).replace('.', ',') + (unit || ''); };
    const exMoney = (v) => { const n = exNum(v); return n === null ? '—' : (n >= 0 ? '+' : '−') + Math.abs(n).toFixed(2).replace('.', ',') + ' zł'; };
    const exErr = (e) => String((e && (e.message || e.code)) || e || 'błąd').slice(0, 200);
    const exCall = (card, service, data) => card._hass.callWS({ type: 'call_service', domain: 'bms_komp_dec', service, service_data: data || {}, return_response: true });
    const exResp = (res) => (res && res.response !== undefined ? res.response : res);
    const exHH = (n) => String(((n % 24) + 24) % 24).padStart(2, '0');

    const EX_CSS = `
      .ex-sum { display:flex; flex-wrap:wrap; gap:8px; margin:0 0 10px; }
      #outageRoot .sb-act button { border:0; min-height:0; }
      #voiceRoot ul { margin:8px 0; padding-left:20px; }
      #exWarrBox summary { cursor:pointer; margin-top:10px; font-weight:600; }
      #exWarrBox .wf { display:flex; gap:10px; flex-wrap:wrap; align-items:flex-end; margin-top:8px; }
      #exWarrBox label { display:flex; flex-direction:column; gap:4px; font-size:12px; color:var(--muted); min-width:0; }
      #exWarrBox input { background:var(--input-bg); color:var(--text); border:1px solid var(--line); border-radius:10px; padding:8px 10px; font:inherit; width:150px; max-width:100%; box-sizing:border-box; }
      #outageRoot input, #outageRoot select { background:var(--input-bg); color:var(--text); border:1px solid var(--line); border-radius:10px; padding:8px 12px; font:inherit; min-width:0; width:min(260px,100%); box-sizing:border-box; }
      #osdRoot input, #osdRoot select { background:var(--input-bg); color:var(--text); border:1px solid var(--line); border-radius:10px; padding:8px 12px; font:inherit; min-width:0; width:min(230px,62%); box-sizing:border-box; }
      #osdRoot select[data-osf="meter"] { flex:1; }
      #pgeRoot input, #pgeRoot select { background:var(--input-bg); color:var(--text); border:1px solid var(--line); border-radius:10px; padding:8px 12px; font:inherit; min-width:0; width:min(230px,62%); box-sizing:border-box; }
      #pgeRoot select { flex:1; }
      .ex-chip { padding:4px 10px; border-radius:999px; font-size:11px; background:var(--surface); color:var(--text2); }
      .ex-chip.warn { background:rgba(255,159,10,.16); color:var(--orange); }
      .ex-chip.bad { background:rgba(255,69,58,.16); color:var(--red); }
      .ex-chip.ok { background:rgba(48,209,88,.16); color:var(--green); }
      .ex-plan { position:relative; }
      .ex-plan canvas { width:100%; height:250px; display:block; touch-action:pan-y; }
      .ex-tip { position:absolute; z-index:3; pointer-events:none; background:var(--card); color:var(--text); border:1px solid var(--line); border-radius:10px; padding:8px 10px; font-size:11px; line-height:1.5; box-shadow:0 6px 18px rgba(0,0,0,.35); white-space:nowrap; }
      .ex-pill { border:1px solid var(--line); background:var(--surface); color:var(--text2); border-radius:999px; padding:0 14px; min-height:36px; font:inherit; font-size:13px; font-weight:600; cursor:pointer; } .ex-pill.on { background:var(--accent,#0a84ff); color:var(--on-accent,#fff); border-color:transparent; }
      .ex-leg { display:flex; flex-wrap:wrap; gap:6px 14px; font-size:11px; color:var(--muted); margin-top:8px; }
      .ex-leg i { display:inline-block; width:12px; height:8px; border-radius:2px; margin-right:5px; vertical-align:middle; }
      .ex-leg i.line { height:2px; border-radius:0; }
      .ex-leg i.dash { height:0; border-top:2px dashed var(--red); background:none; }
      .ex-lines { margin-top:10px; font-size:12px; color:var(--text2); line-height:1.6; }
      .ex-lines div { padding:2px 0; }
      .ex-prop { display:flex; justify-content:space-between; gap:10px; padding:5px 0; border-bottom:1px solid var(--line); font-size:12px; }
      .ex-prop:last-child { border-bottom:none; }
      .ex-prop .skip { color:var(--muted); }
      .ex-tiles { display:flex; gap:10px; flex-wrap:wrap; }
      .ex-tile { flex:1 1 130px; min-width:120px; background:var(--surface); border-radius:14px; padding:12px 14px; }
      .ex-tile .l { font-size:11px; color:var(--muted); text-transform:uppercase; letter-spacing:.5px; }
      .ex-tile .v { font-size:20px; font-weight:700; margin-top:4px; }
      .ex-tile .s { font-size:11px; color:var(--muted); margin-top:2px; }
      .ex-nav { display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:12px; }
      .ex-nav b { font-size:15px; }
      .ex-bars { display:flex; align-items:center; gap:2px; height:80px; margin-top:12px; }
      .ex-note { font-size:11px; color:var(--muted); margin-top:10px; line-height:1.5; }
      .ex-note.bad { color:var(--red); }
      .ex-chk { display:flex; gap:10px; padding:8px 0; border-bottom:1px solid var(--line); font-size:12px; line-height:1.45; }
      .ex-chk:last-child { border-bottom:none; }
      .ex-chk .ic { flex:none; width:18px; text-align:center; }
      .ex-chk .fix { color:var(--muted); margin-top:2px; }
      .ex-cmd { background:var(--surface); border-radius:12px; padding:8px 12px; margin-top:8px; font-size:12px; }
      .ex-cmd summary { cursor:pointer; list-style:none; display:flex; gap:8px; align-items:center; }
      .ex-cmd summary::-webkit-details-marker { display:none; }
      .ex-cmd code { font-size:11px; color:var(--muted); word-break:break-all; }
      .ex-cmd .st { padding:3px 0 3px 26px; }
    `;

    Object.assign(BmsPanel.prototype, {
      _exS() {
        if (!this._ex) this._ex = { ins: { data: null, at: 0, loading: false, err: '', period: 'last30', cbusy: false, cmsg: '' }, planOverride: null, rep: { year: null, month: null, data: null, loading: false, err: '' }, wiz: { state: 'idle', data: null, err: '' }, prof: { data: null, at: 0, loading: false, err: '', sel: null, busy: false, msg: '', name: '', icon: '', dFrom: '', dTo: '' }, keys: {} };
        return this._ex;
      },
      _exCss() {
        const root = this.shadowRoot;
        if (!root || root.getElementById('exStyle')) return;
        const st = document.createElement('style'); st.id = 'exStyle'; st.textContent = EX_CSS; root.appendChild(st);
      },
      // wywoływane co ~10 s oraz po zmianie zakładki: każdy fragment sam pilnuje, czy jest widoczny i czy dane się zmieniły
      _exRender() {
        if (!this._hass) return;
        this._exCss();
        this._safe(() => this._exPlan());
        this._safe(() => this._exLog());
        this._safe(() => this._exWiz());
        this._safe(() => this._exProf());
        this._safe(() => this._exBackup());
        this._safe(() => this._exPlus());
        this._safe(() => this._exModels());
        this._safe(() => this._exBill());
        this._safe(() => this._exPge());
        this._safe(() => this._exOsd());
        this._safe(() => this._exOutage());
        this._safe(() => this._exVoice());
        this._safe(() => this._exMonitor());
        this._safe(() => this._exScore());
      },
      // ------------------------------------------------------------ Ustawienia → Pytania głosowe (stan z monitor_status)
      _exVoice() {
        if (this._activeTab !== 'voice') return;
        const root = this._el('voiceRoot'); if (!root) return;
        const st = this._hass.states[this._eid('sensor', 'monitor_status')];
        const attr = st && st.attributes && st.attributes.voice;
        if (!attr) { root.innerHTML = '<div class="chart-empty">Zaktualizuj integrację i zrestartuj Home Assistant.</div>'; root.dataset.key = ''; return; }
        const ex = this._exS(), s = ex.voice || (ex.voice = { saved: null, seen: '', busy: false, err: '' });
        const raw = JSON.stringify(attr);
        if (s.saved && raw !== s.seen) s.saved = null;            // sensor dogonił zapis
        s.seen = raw;
        const v = s.saved || attr, admin = this._dgIsAdmin();
        const key = JSON.stringify([v, admin, s.busy, s.err]);
        if (root.dataset.key === key) return;
        root.dataset.key = key;
        const ask = ['ile mam w baterii?', 'czy mogę włączyć pralkę?', 'ile dziś wyprodukowaliśmy prądu?', 'ile teraz kosztuje prąd?', 'czy będzie wyłączenie prądu?'];
        let h = `<div class="px-sec" style="font-weight:600;">Pytania głosowe (Assist)</div>
          <div class="ex-note">Asystent Home Assistant odpowie po polsku na pytania o dom. EMS tylko odpowiada — niczym nie steruje.</div>
          <ul>${ask.map((q) => `<li>„${q}”</li>`).join('')}</ul>
          <div style="margin:8px 0;">Stan: <b>${v.enabled ? 'Włączone' : 'Wyłączone'}</b></div>`;
        const err = s.err || v.error;
        if (err) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(err)}</span></div>`;
        if (admin) h += `<button type="button" class="btn" style="padding:8px 18px;" data-voice="${v.enabled ? 'off' : 'on'}"${s.busy ? ' disabled' : ''}>${v.enabled ? 'Wyłącz' : 'Włącz'}</button>
          <div class="ex-note">Włączenie tworzy plik custom_sentences/pl/bms_komp_dec.yaml w konfiguracji Home Assistanta. W Assist wybierz język polski. Pytać można pisząc; do mówienia potrzebne jest rozpoznawanie mowy w Home Assistant.</div>`;
        root.innerHTML = h;
        const b = root.querySelector('[data-voice]');
        if (b) b.addEventListener('click', async () => {
          s.busy = true; s.err = ''; this._exVoice();
          try {
            const res = exResp(await exCall(this, 'voice_set', { enabled: b.dataset.voice === 'on' }));
            if (res && typeof res.enabled === 'boolean') s.saved = res;
          } catch (e) { s.err = exErr(e); }
          s.busy = false; this._exVoice();
        });
      },
      // ------------------------------------------------------------ Ustawienia → Wyłączenia prądu (dane z usług outage_watch_*)
      async _exOutageCall(service, data) {
        const ex = this._exS(), s = ex.outage || (ex.outage = { data: null, at: 0, loading: false, err: '' });
        if (s.loading) return;
        s.loading = true; s.err = '';
        this._exOutage();
        try { s.data = exResp(await exCall(this, service, data)); }
        catch (e) { s.err = exErr(e); }
        finally { s.loading = false; s.at = Date.now(); this._exOutage(); }
      },
      _exOutage() {
        if (this._activeTab !== 'outage') return;
        const root = this._el('outageRoot'); if (!root) return;
        const ex = this._exS(), s = ex.outage || (ex.outage = { data: null, at: 0, loading: false, err: '' }), admin = this._dgIsAdmin();
        const lg = ex.outlog || (ex.outlog = { items: null, at: 0, loading: false, err: '' });
        if (!lg.loading && Date.now() - lg.at > 60000) this._exOutLogLoad();
        if (!s.loading && Date.now() - s.at > 60000) { this._exOutageCall('outage_watch_get'); return; }
        const key = JSON.stringify([s.at, s.err, s.loading, admin, lg.at, lg.err]);
        if (root.dataset.key === key) return;
        const typing = root.querySelector('[data-owf="address"]');
        if (typing && this.shadowRoot.activeElement === typing && !s.err) return;       // nie przebudowujemy pola pod palcami
        root.dataset.key = key;
        root.innerHTML = this._exOutageHtml(s, admin) + this._exOutLogHtml(lg);
        const copy = root.querySelector('[data-olcopy]');
        if (copy) copy.addEventListener('click', () => this._exOutLogCopy());
        root.querySelectorAll('[data-ow]').forEach((b) => b.addEventListener('click', () => {
          const a = b.dataset.ow;
          if (a === 'on' || a === 'off') this._exOutageCall('outage_watch_set', { enabled: a === 'on' });
          else if (a === 'save') {
            const addr = root.querySelector('[data-owf="address"]'), op = root.querySelector('[data-owf="operator"]');
            this._exOutageCall('outage_watch_set', { address: addr ? addr.value : '', operator: op ? op.value : '' });
          } else if (a === 'yes' || a === 'no') {
            (this._outageSaid || (this._outageSaid = {}))[b.dataset.key] = a;
            this._exOutageCall('outage_decision', { key: b.dataset.key, approve: a === 'yes' });
          }
        }));
      },
      _exOutageHtml(s, admin) {
        const d = s.data, dis = s.loading ? ' disabled' : '';
        let h = '<div class="px-sec" style="font-weight:600;">Planowane wyłączenia prądu</div>';
        if (s.err) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(s.err)}</span></div>`;
        if (!d) return h + '<div class="chart-empty">Ładowanie…</div>';
        if (!d.enabled) {
          h += '<div class="px-note">EMS sam ustali adres z lokalizacji Home Assistant i operatora, a o zapowiedzianym wyłączeniu zapyta, czy przygotować baterię. Bez Twojej zgody nic nie przełączy.</div>'
            + '<div class="px-note">Po włączeniu lokalizacja domu trafia do państwowego geoportalu (GUGiK), a miejscowość i ulica do strony operatora.</div>';
          return h + (admin ? `<div class="ex-sum"><button class="btn" data-ow="on" style="padding:8px 18px;"${dis}>${s.loading ? 'Sprawdzam…' : 'Włącz'}</button></div>` : '<div class="px-note">Włączyć może administrator.</div>');
        }
        if (d.error) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(d.error)}</span></div>`;
        const line = (l, v) => `<div class="ex-prop"><span>${l}</span><span style="text-align:right;"><b>${v}</b></span></div>`;
        const when = d.checked ? `${d.checked.slice(8, 10)}.${d.checked.slice(5, 7)} ${d.checked.slice(11, 16)}` : '—';
        h += '<div class="ex-lines">' + line('Adres', exEsc(d.address || 'jeszcze nieustalony'))
          + line('Operator', exEsc(d.operator_name || 'jeszcze nieustalony') + (d.operator_name && d.operator_auto ? ' <small style="color:var(--muted);">(wykryty)</small>' : ''))
          + line('Ostatnie sprawdzenie', exEsc(when)) + '</div>';
        const items = Array.isArray(d.items) ? d.items : [];
        h += '<div class="px-sec" style="font-weight:600;margin-top:12px;">Zapowiedziane (7 dni)</div>';
        if (!items.length) h += `<div class="px-note">${d.checked && !d.error ? 'Operator nie zapowiada wyłączeń pod tym adresem.' : 'Brak danych.'}</div>`;
        items.forEach((i) => {
          const state = i.status === 'yes' ? (i.ready ? '✅ przygotowuję baterię' : '✅ bateria zostanie przygotowana') : i.status === 'no' ? 'nie przygotowuję' : 'czeka na Twoją decyzję';
          const btn = (a, label, main) => `<button class="btn${main ? '' : ' ghost'}" data-ow="${a}" data-key="${exEsc(i.key)}" style="padding:6px 12px;"${dis}>${label}</button>`;
          h += `<div class="px-row"><div class="nm"><b>${exEsc(i.when)}</b><small>${exEsc(state)}${i.uncertain ? ' · nie wiadomo na pewno, czy obejmuje Twój numer' : ''}${i.note ? ' · ' + exEsc(i.note) : ''}</small>${i.desc ? `<small>${exEsc(i.desc)}</small>` : ''}</div>`
            + (admin ? '<span class="sb-act">' + (i.status !== 'yes' ? btn('yes', 'Przygotuj baterię', true) : '') + (i.status !== 'no' ? btn('no', i.status === 'yes' ? 'Zrezygnuj' : 'Nie teraz', false) : '') + '</span>' : '') + '</div>';
        });
        h += '<div class="px-note">Po zgodzie: ładowanie z sieci do 100% w najtańszych godzinach (najwyżej 14 h przed wyłączeniem), bez sprzedaży z baterii, a na falownikach Deye także bez rozładowania aż do wyłączenia.</div>';
        if (!admin) return h;
        const ops = (Array.isArray(d.operators) ? d.operators : []).map((o) => `<option value="${exEsc(o.key)}"${o.key === d.operator_setting ? ' selected' : ''}>${exEsc(o.name)}</option>`).join('');
        h += '<div class="px-sec" style="font-weight:600;margin-top:12px;">Gdy wykrycie się myli</div>'
          + `<div class="px-row"><div class="nm">Operator</div><select data-owf="operator"><option value="">wykryj sam</option>${ops}</select></div>`
          + `<div class="px-row"><div class="nm">Adres<small>puste = z lokalizacji Home Assistant</small></div><input data-owf="address" type="text" maxlength="120" placeholder="Miejscowość, ulica numer" value="${exEsc(d.address_setting || '')}"/></div>`
          + `<div class="ex-sum" style="margin-top:8px;"><button class="btn" data-ow="save" style="padding:7px 14px;"${dis}>${s.loading ? 'Sprawdzam…' : 'Zapisz i sprawdź'}</button><button class="btn ghost" data-ow="off" style="padding:7px 14px;"${dis}>Wyłącz</button></div>`;
        return h;
      },
      // ---------------- dziennik zaników (usługa outage_log_get) — pod zapowiedziami, działa też przy wyłączonych zapowiedziach
      async _exOutLogLoad() {
        const lg = this._exS().outlog;
        lg.loading = true;
        try { const r = exResp(await exCall(this, 'outage_log_get', {})); lg.items = r && Array.isArray(r.items) ? r.items : []; lg.err = ''; }
        catch (e) { lg.err = exErr(e); }
        finally { lg.loading = false; lg.at = Date.now(); this._exOutage(); }
      },
      // czas jak zapisany przez HA (strefa domu) — bez przeliczania na strefę przeglądarki
      _exOutLogParts(i) {
        const d = (v) => { const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(String(v || '')); return m ? { day: m[3] + '.' + m[2], year: m[1], hm: m[4] } : null; };
        const a = d(i.start), b = d(i.end);
        const dur = (n) => (n === null || n === undefined ? '' : n < 60 ? `${n} min` : `${Math.floor(n / 60)} h ${n % 60} min`);
        const ph = String(i.phases || '');
        const where = i.full ? 'cała sieć' : (ph.includes(',') ? 'fazy ' : 'faza ') + ph;
        return { a, b, dur: dur(i.minutes), where, end: b ? (b.day === (a && a.day) ? b.hm : `${b.day} ${b.hm}`) : (i.ongoing ? 'trwa' : 'koniec niezapisany') };
      },
      _exOutLogHtml(lg) {
        let h = '<div class="px-sec" style="font-weight:600;margin-top:16px;">Dziennik zaników prądu</div>';
        if (lg.err) return h + `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(lg.err)}</span></div>`;
        if (!lg.items) return h + '<div class="chart-empty">Ładowanie…</div>';
        const note = '<div class="px-note">Zapisywane są zaniki trwające co najmniej minutę i tylko wtedy, gdy Home Assistant w tym czasie działa (wyjście awaryjne falownika lub UPS).</div>';
        if (!lg.items.length) return h + '<div class="px-note">Nie zapisano żadnego zaniku.</div>' + note;
        const n = lg.items.length, total = lg.items.reduce((t, i) => t + (Number(i.minutes) || 0), 0);
        const word = n === 1 ? 'zanik' : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 10 || n % 100 >= 20) ? 'zaniki' : 'zaników');
        h += `<div class="ex-sum"><span class="ex-chip">${n} ${word} · łącznie ${this._exOutLogParts({ minutes: total }).dur}</span><button class="btn ghost" data-olcopy="1" style="padding:6px 12px;">Kopiuj (do reklamacji)</button></div>`;
        lg.items.slice(0, 30).forEach((i) => {
          const p = this._exOutLogParts(i);
          if (!p.a) return;
          const more = [p.where, exNum(i.kwh) !== null ? `z baterii ok. ${exFmt(i.kwh, 1, ' kWh')}` : '', exNum(i.soc0) !== null && exNum(i.soc1) !== null ? `SOC ${Math.round(i.soc0)}% → ${Math.round(i.soc1)}%` : ''].filter(Boolean).join(' · ');
          h += `<div class="px-row"><div class="nm"><b>${exEsc(p.a.day)} ${exEsc(p.a.hm)}${p.b ? '–' : ' · '}${exEsc(p.end)}</b><small>${exEsc(more)}</small></div><span>${exEsc(p.dur)}</span></div>`;
        });
        if (n > 30) h += `<div class="px-note">Pokazane 30 najnowszych z ${n}; „Kopiuj” bierze wszystkie.</div>`;
        return h + note;
      },
      async _exOutLogCopy() {
        const lg = this._exS().outlog; if (!lg || !lg.items || !lg.items.length) return;
        const out = ['Zaniki zasilania zapisane przez EMS (Home Assistant):'];
        lg.items.forEach((i) => {
          const p = this._exOutLogParts(i);
          if (!p.a) return;
          const from = `${p.a.day}.${p.a.year} ${p.a.hm}`, to = p.b ? `${p.b.day}.${p.b.year} ${p.b.hm}` : p.end;
          out.push(`- ${from} – ${to}${p.dur ? ', ' + p.dur : ''}, ${p.where}${i.full ? ' (' + i.phases + ')' : ''}`);
        });
        try {
          if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error('schowek niedostępny');
          await navigator.clipboard.writeText(out.join('\n'));
          this._showToast('✅ Skopiowano listę zaników');
        } catch (e) {
          this._showToast('❌ Nie udało się skopiować — ' + exErr(e), true);
        }
      },
      // ------------------------------------------------------------ Ustawienia → Konto PGE (logowanie komendą websocket: usługa trafiłaby z hasłem do historii HA)
      _exPgeState() {
        const ex = this._exS();
        if (!ex.pge) ex.pge = { data: null, at: 0, loading: false, busy: false, err: '', form: {}, ask: false };   // hasło nigdy nie trafia do tego obiektu
        return ex.pge;
      },
      async _exPgeCall(cmd, data) {
        const s = this._exPgeState();
        if (s.busy || s.loading) return;
        const quiet = cmd === 'status';
        if (quiet) s.loading = true; else { s.busy = true; s.err = ''; s.ask = false; }
        this._exPge();
        try { s.data = await this._hass.callWS(Object.assign({ type: 'bms_komp_dec/pge_' + cmd }, data || {})); s.err = ''; if (!quiet) { const b = this._exS().bill; if (b) b.at = 0; } }
        catch (e) { s.err = exErr(e); }
        finally { s.loading = false; s.busy = false; s.at = Date.now(); this._exPge(); }
      },
      _exPge() {
        if (this._activeTab !== 'pge') return;
        const root = this._el('pgeRoot'); if (!root) return;
        const s = this._exPgeState(), admin = this._dgIsAdmin();
        // sam odświeża tylko stan połączonego konta — formularza logowania nie wolno przebudować pod palcami
        const live = !s.data || (s.data.connected && !s.data.need_login);
        if (admin && !s.loading && !s.busy && live && Date.now() - s.at > 60000) { this._exPgeCall('status'); return; }
        const key = JSON.stringify([s.at, s.err, s.busy, s.ask, admin, !!s.data]);
        if (root.dataset.key === key) return;
        root.dataset.key = key;
        const pw = root.querySelector('[data-pgf="password"]'), typed = pw && !s.drop ? pw.value : '';   // hasło żyje tylko w polu
        s.drop = false;
        root.innerHTML = this._exPgeHtml(s, admin);
        const np = root.querySelector('[data-pgf="password"]'); if (np && typed) np.value = typed;
        this._exPgeBind(root);
      },
      _exPgeHtml(s, admin) {
        if (!admin) return '<div class="px-note">Konto PGE ustawia administrator.</div>';
        const d = s.data;
        const day = (v) => (v ? String(v).slice(8, 10) + '.' + String(v).slice(5, 7) + '.' + String(v).slice(0, 4) : '—');
        const when = (v) => (v ? day(v) + ' ' + String(v).slice(11, 16) : '—');
        const dis = s.busy ? ' disabled' : '';
        let h = '<div class="px-sec" style="font-weight:600;">Konto PGE (eBOK)</div>';
        if (s.err) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(s.err)}</span></div>`;
        if (!d) return h + (s.err ? `<div class="ex-sum"><button class="btn" data-pg="reload" style="padding:7px 14px;">Spróbuj ponownie</button></div>` : '<div class="chart-empty">Ładowanie…</div>');
        if (d.error) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(d.error)}</span></div>`;
        if (!d.connected || d.need_login) {
          h += '<div class="px-note">EMS będzie raz na dobę pobierał faktury, kwotę do zapłaty, termin i bank energii. To <b>nieoficjalne</b> połączenie (interfejs aplikacji mobilnej PGE): PGE może je zmienić albo zablokować.</div>'
            + '<div class="px-note">Hasło zostaje tylko w Twoim Home Assistant, zapisane bez szyfrowania — jest też w jego kopiach zapasowych. Nie trafia do diagnostyki ani eksportu ustawień EMS.</div>'
            + `<div class="px-row"><div class="nm">E-mail</div><input data-pgf="email" type="email" autocomplete="off" autocapitalize="off" spellcheck="false" value="${exEsc(s.form.email || '')}"/></div>`
            + '<div class="px-row"><div class="nm">Hasło</div><input data-pgf="password" type="password" autocomplete="new-password"/></div>'
            + `<div class="ex-sum"><button class="btn" data-pg="login" style="padding:8px 18px;"${dis}>${s.busy ? 'Łączę z PGE…' : 'Zaloguj'}</button>${d.connected ? `<button class="btn ghost" data-pg="out" style="padding:8px 14px;"${dis}>Rozłącz</button>` : ''}</div>`;
        } else {
          const line = (l, v) => `<div class="ex-prop"><span>${l}</span><span><b>${v}</b></span></div>`;
          h += `<div class="ex-sum"><span class="ex-chip ok">Połączono</span><span class="ex-chip">${exEsc(d.email)}</span></div>`;
          if (!d.account) {
            h += '<div class="px-note">Na tym koncie jest kilka rachunków. Wybierz, który dotyczy tej instalacji.</div>'
              + `<div class="px-row"><select data-pgf="account">${d.accounts.map((a) => `<option value="${exEsc(a.id)}"${String(a.id) === String(s.form.account) ? ' selected' : ''}>${exEsc(a.label)}</option>`).join('')}</select><button class="btn" data-pg="account" style="padding:7px 14px;"${dis}>Wybierz</button></div>`;
          } else {
            h += `<div class="px-note">${exEsc(d.account)}</div><div class="ex-lines">`
              + line('Do zapłaty', d.amount == null ? '—' : exFmt(d.amount, 2, ' zł'))
              + line('Termin płatności', exEsc(day(d.due)))
              + line('Bank energii', d.bank_kwh == null ? '—' : exFmt(d.bank_kwh, 2, ' kWh'))
              + line('Faktury w porównaniu (Rachunek)', exEsc(d.invoices))
              + '</div>'
              + `<div class="px-note">Ostatnie pobranie: ${exEsc(when(d.last_ok))}${d.next ? ' · następne ok. ' + exEsc(when(d.next)) : ''}</div>`;
          }
          h += '<div class="ex-sum">' + (d.account ? `<button class="btn" data-pg="refresh" style="padding:7px 14px;"${dis}>${s.busy ? 'Pobieram…' : 'Pobierz teraz'}</button>` : '') + `<button class="btn ghost" data-pg="out" style="padding:7px 14px;"${dis}>Rozłącz</button></div>`;
        }
        if (s.ask) h += `<div class="px-note">Rozłączyć? Zapisane hasło i dane konta zostaną usunięte, pobrane faktury zostaną w porównaniu.</div><div class="ex-sum"><button class="btn" data-pg="outyes" style="padding:7px 14px;">Tak, usuń hasło</button><button class="btn ghost" data-pg="outno" style="padding:7px 14px;">Anuluj</button></div>`;
        return h;
      },
      _exPgeBind(root) {
        if (root.dataset.bound) return;
        root.dataset.bound = '1';
        root.addEventListener('input', (ev) => {
          const k = ev.target && ev.target.dataset && ev.target.dataset.pgf;
          if (k && k !== 'password') this._exPgeState().form[k] = ev.target.value;
        });
        const login = () => {
          const s = this._exPgeState(), pw = root.querySelector('[data-pgf="password"]');
          const email = String((root.querySelector('[data-pgf="email"]') || {}).value || '').trim(), password = pw ? pw.value : '';
          s.form.email = email;
          if (!email || !password) { s.err = 'Podaj e-mail i hasło'; s.at = Date.now(); this._exPge(); return; }
          if (s.busy || s.loading) return;
          pw.value = ''; s.drop = true;
          this._exPgeCall('login', { email, password });
        };
        root.addEventListener('keydown', (ev) => { const k = ev.target && ev.target.dataset && ev.target.dataset.pgf; if (ev.key === 'Enter' && (k === 'email' || k === 'password')) login(); });
        root.addEventListener('click', (ev) => {
          const t = ev.target && ev.target.closest ? ev.target.closest('[data-pg]') : null; if (!t || !this._dgIsAdmin()) return;
          const s = this._exPgeState(), a = t.dataset.pg;
          if (a === 'login') login();
          else if (a === 'refresh') this._exPgeCall('refresh');
          else if (a === 'reload') this._exPgeCall('status');
          else if (a === 'account') { const el = root.querySelector('[data-pgf="account"]'); if (el) this._exPgeCall('account', { account_id: Number(el.value) }); }
          else if (a === 'out' || a === 'outno') { s.ask = a === 'out'; this._exPge(); }
          else if (a === 'outyes') { s.form = {}; this._exPgeCall('disconnect'); }
        });
      },
      // ------------------------------------------------------------ Ustawienia → Licznik operatora (Tauron, Enea), jak Konto PGE: komendy websocket
      _exOsdState() {
        const ex = this._exS();
        if (!ex.osd) ex.osd = { data: null, at: 0, loading: false, busy: false, err: '', form: {}, ask: false };   // hasło nigdy nie trafia do tego obiektu
        return ex.osd;
      },
      async _exOsdCall(cmd, data) {
        const s = this._exOsdState();
        if (s.busy || s.loading) return;
        const quiet = cmd === 'status';
        const was = !!(s.data && s.data.busy);
        if (quiet) s.loading = true; else { s.busy = true; s.err = ''; s.ask = false; }
        this._exOsd();
        try {
          s.data = await this._hass.callWS(Object.assign({ type: 'bms_komp_dec/osd_' + cmd }, data || {})); s.err = '';
          if (!quiet || (was && !s.data.busy)) { const b = this._exS().bill; if (b) b.at = 0; }   // nowe dane → Rachunek do odświeżenia
        } catch (e) { s.err = exErr(e); }
        finally { s.loading = false; s.busy = false; s.at = Date.now(); this._exOsd(); }
      },
      _exOsd() {
        if (this._activeTab !== 'pge') return;
        const root = this._el('osdRoot'); if (!root) return;
        const s = this._exOsdState(), admin = this._dgIsAdmin();
        const live = !s.data || (s.data.connected && !s.data.need_login);   // formularza logowania nie przebudowujemy pod palcami
        if (admin && !s.loading && !s.busy && live && Date.now() - s.at > (s.data && s.data.busy ? 5000 : 60000)) { this._exOsdCall('status'); return; }
        const key = JSON.stringify([s.at, s.err, s.busy, s.ask, admin, !!s.data]);
        if (root.dataset.key === key) return;
        root.dataset.key = key;
        const pw = root.querySelector('[data-osf="password"]'), typed = pw && !s.drop ? pw.value : '';
        s.drop = false;
        root.innerHTML = this._exOsdHtml(s, admin);
        const np = root.querySelector('[data-osf="password"]'); if (np && typed) np.value = typed;
        this._exOsdBind(root);
      },
      _exOsdHtml(s, admin) {
        if (!admin) return '<div class="px-note">Licznik operatora ustawia administrator.</div>';
        const d = s.data;
        const day = (v) => (v ? String(v).slice(8, 10) + '.' + String(v).slice(5, 7) + '.' + String(v).slice(0, 4) : '—');
        const when = (v) => (v ? day(v) + ' ' + String(v).slice(11, 16) : '—');
        const dis = s.busy ? ' disabled' : '';
        const names = { tauron: 'Tauron Dystrybucja (eLicznik)', enea: 'Enea Operator (Portal Odbiorcy)' };
        let h = '<div class="px-sec" style="font-weight:600;">Licznik operatora sieci</div>';
        if (s.err) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(s.err)}</span></div>`;
        if (!d) return h + (s.err ? `<div class="ex-sum"><button class="btn" data-os="reload" style="padding:7px 14px;">Spróbuj ponownie</button></div>` : '<div class="chart-empty">Ładowanie…</div>');
        if (d.error) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(d.error)}</span></div>`;
        if (!d.connected || d.need_login) {
          const pick = s.form.provider || d.provider || 'tauron';
          h += '<div class="px-note">EMS będzie raz na dobę pobierał godzinowy pobór i oddanie z licznika operatora i porównywał je ze swoim pomiarem (zakładka Rachunek). To <b>nieoficjalne</b> połączenie: operator może je zmienić albo zablokować. Enea: tylko liczniki zdalnego odczytu.</div>'
            + '<div class="px-note">Hasło zostaje tylko w Twoim Home Assistant, zapisane bez szyfrowania — jest też w jego kopiach zapasowych. Nie trafia do diagnostyki ani eksportu ustawień EMS.</div>'
            + `<div class="px-row"><div class="nm">Operator</div><select data-osf="provider">${Object.entries(names).map(([k, l]) => `<option value="${k}"${k === pick ? ' selected' : ''}>${l}</option>`).join('')}</select></div>`
            + `<div class="px-row"><div class="nm">Login lub e-mail</div><input data-osf="user" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" value="${exEsc(s.form.user || '')}"/></div>`
            + '<div class="px-row"><div class="nm">Hasło</div><input data-osf="password" type="password" autocomplete="new-password"/></div>'
            + `<div class="ex-sum"><button class="btn" data-os="login" style="padding:8px 18px;"${dis}>${s.busy ? 'Łączę…' : 'Zaloguj'}</button>${d.connected ? `<button class="btn ghost" data-os="out" style="padding:8px 14px;"${dis}>Rozłącz</button>` : ''}</div>`;
        } else {
          const line = (l, v) => `<div class="ex-prop"><span>${l}</span><span><b>${v}</b></span></div>`;
          h += `<div class="ex-sum"><span class="ex-chip ok">Połączono</span><span class="ex-chip">${exEsc(names[d.provider] || d.provider)}</span><span class="ex-chip">${exEsc(d.user)}</span></div>`;
          if (d.meter_id == null) {
            h += '<div class="px-note">Na tym koncie jest kilka liczników. Wybierz ten z tej instalacji.</div>'
              + `<div class="px-row"><select data-osf="meter">${d.meters.map((m) => `<option value="${exEsc(m.id)}"${String(m.id) === String(s.form.meter) ? ' selected' : ''}>${exEsc(m.label)}</option>`).join('')}</select><button class="btn" data-os="meter" style="padding:7px 14px;"${dis}>Wybierz</button></div>`;
          } else {
            h += `<div class="px-note">${exEsc(d.meter || '')}</div>`
              + (d.busy ? '<div class="ex-sum"><span class="ex-chip">Pobieram dane — przy pierwszym połączeniu trwa to do kilku minut…</span></div>' : '')
              + '<div class="ex-lines">' + line('Taryfa', exEsc(d.tariff || '—')) + line('Ostatni dzień z danymi', exEsc(day(d.last_day))) + line('Pobranych dób', exEsc(d.days)) + '</div>'
              + `<div class="px-note">Ostatnie pobranie: ${exEsc(when(d.last_ok))}${d.next && !d.busy ? ' · następne ok. ' + exEsc(when(d.next)) : ''}. Porównanie z pomiarem EMS jest w zakładce Rachunek.</div>`;
          }
          h += '<div class="ex-sum">' + (d.meter_id != null ? `<button class="btn" data-os="refresh" style="padding:7px 14px;"${dis || (d.busy ? ' disabled' : '')}>Pobierz teraz</button>` : '') + `<button class="btn ghost" data-os="out" style="padding:7px 14px;"${dis}>Rozłącz</button></div>`;
        }
        if (s.ask) h += `<div class="px-note">Rozłączyć? Zapisane hasło i pobrane dane licznika zostaną usunięte.</div><div class="ex-sum"><button class="btn" data-os="outyes" style="padding:7px 14px;">Tak, usuń hasło</button><button class="btn ghost" data-os="outno" style="padding:7px 14px;">Anuluj</button></div>`;
        return h;
      },
      _exOsdBind(root) {
        if (root.dataset.bound) return;
        root.dataset.bound = '1';
        const keep = (ev) => {
          const k = ev.target && ev.target.dataset && ev.target.dataset.osf;
          if (k && k !== 'password') this._exOsdState().form[k] = ev.target.value;
        };
        root.addEventListener('input', keep);
        root.addEventListener('change', keep);
        const login = () => {
          const s = this._exOsdState(), get = (k) => root.querySelector('[data-osf="' + k + '"]');
          const pw = get('password'), provider = (get('provider') || {}).value, user = String((get('user') || {}).value || '').trim(), password = pw ? pw.value : '';
          Object.assign(s.form, { provider, user });
          if (!user || !password) { s.err = 'Podaj login i hasło'; s.at = Date.now(); this._exOsd(); return; }
          if (s.busy || s.loading) return;
          pw.value = ''; s.drop = true;
          this._exOsdCall('login', { provider, user, password });
        };
        root.addEventListener('keydown', (ev) => { const k = ev.target && ev.target.dataset && ev.target.dataset.osf; if (ev.key === 'Enter' && (k === 'user' || k === 'password')) login(); });
        root.addEventListener('click', (ev) => {
          const t = ev.target && ev.target.closest ? ev.target.closest('[data-os]') : null; if (!t || !this._dgIsAdmin()) return;
          const s = this._exOsdState(), a = t.dataset.os;
          if (a === 'login') login();
          else if (a === 'refresh') this._exOsdCall('refresh');
          else if (a === 'reload') this._exOsdCall('status');
          else if (a === 'meter') { const el = root.querySelector('[data-osf="meter"]'); if (el) this._exOsdCall('meter', { meter_id: el.value }); }
          else if (a === 'out' || a === 'outno') { s.ask = a === 'out'; this._exOsd(); }
          else if (a === 'outyes') { s.form = {}; this._exOsdCall('disconnect'); }
        });
      },
      // ------------------------------------------------------------ zakładka Monitor (Ustawienia → Monitor sieci i PV): napięcie sieci, stringi PV, napięcia i temperatury
      _exMonitor() {
        if (this._activeTab !== 'monitor') return;
        const root = this._el('monitorRoot'); if (!root) return;
        const s = this._exS().ins;
        if (!s.loading && Date.now() - s.at > 120000) this._exInsLoad();
        const key = JSON.stringify([s.at, s.err, !!s.data, s.loading]);
        if (root.dataset.key === key) return;
        root.dataset.key = key;
        root.innerHTML = this._exMonitorHtml(s);
      },
      _exMonitorHtml(s) {
        if (!s.data) {
          if (s.err) return `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać: ${exEsc(s.err)}</div>`;
          return '<div class="chart-empty">Ładowanie…</div>';
        }
        const gw = s.data.grid_watch && typeof s.data.grid_watch === 'object' ? s.data.grid_watch : null;
        let gridHtml = '';
        if (gw && Array.isArray(gw.rows) && gw.rows.length) {
          const rowsG = (gw.rows || []).slice(0, 7).map((r) => `<tr><td>${exEsc(String(r.date).slice(5))}</td><td style="text-align:right;">${exEsc(exFmt(r.max10, 0))} V</td><td style="text-align:right;">${exEsc(exFmt(r.max, 0))} V</td><td style="text-align:right;color:${r.m250 > 0 ? 'var(--red)' : 'inherit'}">${exEsc(String(r.m250))} min</td><td style="text-align:right;color:${r.m253 > 0 ? 'var(--red)' : 'inherit'}">${exEsc(String(r.m253))} min</td></tr>`).join('');
          gridHtml = `<div data-role="grid-watch" style="margin:8px 0;"><div style="font-size:12px;font-weight:600;margin-bottom:2px;">⚡ Napięcie sieci</div>`
            + (rowsG ? `<div class="ex-note">${exEsc(gw.note || '')}</div><div style="overflow-x:auto;"><table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:4px;"><thead><tr style="color:var(--muted);text-align:right;"><th style="text-align:left;font-weight:600;">Dzień</th><th style="font-weight:600;">Maks. (średnia 10 min)</th><th style="font-weight:600;">Maks.</th><th style="font-weight:600;">≥ ${exEsc(exFmt(gw.warn_v, 0))} V</th><th style="font-weight:600;">≥ ${exEsc(exFmt(gw.limit_v, 0))} V</th></tr></thead><tbody>${rowsG}</tbody></table></div>` : '')
            + '</div>';
        }
        const pw = s.data.pv_watch && typeof s.data.pv_watch === 'object' ? s.data.pv_watch : null;
        let pvHtml = '';
        if (pw && ((Array.isArray(pw.rows) && pw.rows.length) || pw.pv_under)) {
          const ICON = { ok: '✅', mid: '🟡', low: '⚠️', dead: '⛔', snow: '❄️', limited: '🔒', none: '·' };
          const tdp = pw.today || {};
          const pct = (r) => (exNum(r) === null ? '—' : exFmt(Number(r) * 100, 0) + '%');
          const rowsP = (pw.rows || []).slice(0, 10).map((r) => `<tr><td>${exEsc(String(r.date).slice(5))}</td><td style="text-align:right;">${exNum(r.forecast) === null ? '—' : exFmt(r.forecast, 1)}</td><td style="text-align:right;">${exNum(r.actual) === null ? '—' : exFmt(r.actual, 1)}</td><td style="text-align:right;">${pct(r.ratio)}</td><td style="text-align:right;">${exNum(r.peak_w) === null ? '—' : exFmt(Number(r.peak_w) / 1000, 1) + ' kW'}</td><td style="text-align:right;">${exNum(r.share1) === null ? '—' : r.share1 + '/' + (100 - r.share1)}</td><td title="${exEsc(r.text || '')}">${ICON[r.status] || '·'} ${exEsc(r.text || '')}</td></tr>`).join('');
          const strTxt = exNum(tdp.e1) !== null && (Number(tdp.e1) + Number(tdp.e2)) > 0.1
            ? `Dziś: PV1 ${exFmt(tdp.e1, 1)} kWh (szczyt ${exNum(tdp.p1_peak) === null ? '—' : exFmt(tdp.p1_peak, 0) + ' W'}), PV2 ${exFmt(tdp.e2, 1)} kWh (szczyt ${exNum(tdp.p2_peak) === null ? '—' : exFmt(tdp.p2_peak, 0) + ' W'}).` : '';
          const pu = pw.pv_under;
          pvHtml = `<div data-role="pv-watch" style="margin:8px 0;"><div style="font-size:12px;font-weight:600;margin-bottom:2px;">☀️ Monitor PV</div>`
            + `<div class="ex-note">${strTxt ? exEsc(strTxt) + ' ' : ''}${exNum(tdp.peak_w) === null ? '' : 'Szczyt mocy dziś ' + exFmt(Number(tdp.peak_w) / 1000, 1) + ' kW. '}${exNum(pw.best_peak_w) === null ? '' : 'Rekord z zapisanych dni ' + exFmt(Number(pw.best_peak_w) / 1000, 1) + ' kW. '}${exNum(pw.avg_ratio) === null ? '' : 'Średnio ' + pct(pw.avg_ratio) + ' prognozy z ostatnich dni.'}</div>`
            + (rowsP ? `<div style="overflow-x:auto;"><table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:4px;"><thead><tr style="color:var(--muted);text-align:right;"><th style="text-align:left;font-weight:600;">Dzień</th><th style="font-weight:600;">Prognoza kWh</th><th style="font-weight:600;">Wykonanie kWh</th><th style="font-weight:600;">Stosunek</th><th style="font-weight:600;">Szczyt</th><th style="font-weight:600;">PV1/PV2 %</th><th style="text-align:left;font-weight:600;">Ocena</th></tr></thead><tbody>${rowsP}</tbody></table></div>` : '')
            + (pu ? `<div class="ex-note" style="margin-top:4px;color:var(--red);">☀️ PV poniżej prognozy ${pu.days.length} doby z rzędu (łącznie ${exEsc(exFmt(Number(pu.ratio) * 100, 0))}% prognozy). Sprawdź śnieg, zabrudzenie, zacienienie i oba stringi.</div>` : '')
            + '</div>';
        }
        const vw = s.data.vt_watch && typeof s.data.vt_watch === 'object' ? s.data.vt_watch : null;
        let vtHtml = '';
        if (vw && Array.isArray(vw.rows) && vw.rows.length) {
          const f1 = (v, u) => (exNum(v) === null ? '—' : exFmt(v, u === '°C' ? 1 : 0) + ' ' + exEsc(u));
          const rng = (a, u) => (Array.isArray(a) && a.length === 2 ? (Number(a[0]) === Number(a[1]) ? f1(a[0], u) : `${exFmt(a[0], u === '°C' ? 1 : 0)}–${f1(a[1], u)}`) : '—');
          const rowsV = vw.rows.map((r) => `<tr><td>${exEsc(r.label)}</td><td style="text-align:right;"><b>${f1(r.now, r.unit)}</b></td><td style="text-align:right;">${rng(r.today, r.unit)}</td><td style="text-align:right;">${rng(r.week, r.unit)}</td><td style="text-align:right;">${f1(r.record, r.unit)}</td></tr>`).join('');
          vtHtml = `<div data-role="vt-watch" style="margin:8px 0;"><div style="font-size:12px;font-weight:600;margin-bottom:2px;">🌡 Napięcia i temperatury</div>`
            + '<div class="ex-note">Napięcia sieci (każda faza), baterii i stringów PV oraz temperatury baterii i falownika. „Rekord” to największa wartość z zapisanych dni (do 45).</div>'
            + `<div style="overflow-x:auto;"><table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:4px;"><thead><tr style="color:var(--muted);text-align:right;"><th style="text-align:left;font-weight:600;"></th><th style="font-weight:600;">Teraz</th><th style="font-weight:600;">Dziś (min–maks.)</th><th style="font-weight:600;">7 dni (min–maks.)</th><th style="font-weight:600;">Rekord</th></tr></thead><tbody>${rowsV}</tbody></table></div></div>`;
        }
        const body = gridHtml + pvHtml + vtHtml;
        const hint = '<div class="ex-note">Progi ostrzeżeń (napięcie sieci, napięcie stringu PV, temperatura falownika, PV poniżej prognozy) ustawisz w Ustawienia → Tryby i powiadomienia. Dane zbierają się od uruchomienia wersji 0.9.6.12.</div>';
        return body ? hint + body : hint + '<div class="chart-empty">Dane pojawią się po kilku minutach pracy: napięcia i moc stringów EMS czyta z encji falownika.</div>';
      },

      _exLog() {
        const t = this._activeTab;
        this._exInsights();
        if (t === 'bill' || t === 'tools') this._exReport();   // raport: Rachunek za prąd (albo Analizy, gdy Rachunek wyłączony)
        if (t === 'tools') { this._exHealth(); this._safe(() => this._exWarranty()); }
      },

      // ------------------------------------------------------------ ocena prognoz na historii (Ustawienia → Modele → dół)
      _exScore() {
        if (this._activeTab !== 'models') return;
        const root = this._el('scoreRoot'); if (!root) return;
        const st = this._exS(); const sc = st.score || (st.score = { data: null, busy: false, err: '' });
        const key = JSON.stringify([sc.busy, sc.err, sc.data && sc.data.date, sc.data ? JSON.stringify(sc.data).length : 0]);
        if (root.dataset.key === key) return;
        root.dataset.key = key;
        const E = exEsc, f = (v, d = 1, u = '') => (v === null || v === undefined || isNaN(v) ? '—' : Number(v).toFixed(d).replace('.', ',') + u);
        const sk = (v) => (v === null || v === undefined ? '—' : `<b style="color:${v > 0.05 ? 'var(--green)' : v < -0.05 ? 'var(--red)' : 'var(--muted)'};">${v > 0 ? '+' : ''}${Number(v).toFixed(2).replace('.', ',')}</b>`);
        let h = '<div class="card"><h3 style="margin:0 0 6px;">Ocena prognoz na historii</h3><div class="ex-note">Skill = 1 − błąd modelu / błąd prostego odniesienia („tyle co tydzień temu / wczoraj”). Powyżej 0 model coś dodaje; poniżej 0 jest gorszy od naiwnego.</div>';
        h += `<div style="margin:10px 0;"><button type="button" class="btn" data-sc="run" style="padding:8px 16px;"${sc.busy ? ' disabled' : ''}>${sc.busy ? 'Liczę…' : (sc.data ? 'Przelicz ponownie' : 'Oceń prognozy')}</button></div>`;
        if (sc.err) h += `<div class="ex-note" style="color:var(--red);">${E(sc.err)}</div>`;
        const d = sc.data;
        if (d) {
          const names = { classic: 'Klasyczny', learned: 'Uczący się', mixed: 'Mieszany' };
          const lr = [];
          Object.keys(d.load || {}).forEach((m) => ['issued', 'retro'].forEach((k) => { const a = (d.load[m] || {})[k]; if (a) lr.push(`<tr><td>${names[m]}</td><td>${k === 'issued' ? 'wydane' : 'retro'}</td><td>${a.n}</td><td>${f(a.mae)} kWh</td><td>${f(a.wape, 1, '%')}</td><td>${f(a.bias, 1, '%')}</td><td>${sk(a.skill)}</td></tr>`); }));
          h += '<h4 style="margin:12px 0 4px;">Zużycie dobowe</h4>' + (lr.length ? `<div style="overflow-x:auto;"><table class="mdl-t"><thead><tr><th>Model</th><th>Prognozy</th><th>Dni</th><th>Błąd</th><th>WAPE</th><th>Bias</th><th>Skill</th></tr></thead><tbody>${lr.join('')}</tbody></table></div><div class="ex-note">„retro” jest optymistyczne (liczone wstecz, bez niepewności pogody) — porównuj tylko wiersze „wydane”.</div>` : '<div class="ex-note">Za mało dni z zapisaną prognozą.</div>');
          const vv = (d.shape || {}).variants || {}, vn = { avg_type: 'Średnia dni tego typu (obecny)', recent3: '3 ostatnie dni tego typu', similar_temp: '3 dni o podobnej temperaturze' };
          h += `<h4 style="margin:12px 0 4px;">Kształt godzinowy doby (${(d.shape || {}).days || 0} dni)</h4>`;
          h += Object.keys(vv).length ? `<div style="overflow-x:auto;"><table class="mdl-t"><thead><tr><th>Wariant</th><th>Błąd (pp doby/godz.)</th><th>Błąd 17–23</th><th>Skill</th></tr></thead><tbody>${Object.keys(vv).map((k) => `<tr><td>${vn[k] || k}</td><td>${f(vv[k].mae_pp, 3)}</td><td>${f(vv[k].mae_evening_pp, 3)}</td><td>${k === 'avg_type' ? '—' : sk(vv[k].skill)}</td></tr>`).join('')}</tbody></table></div>` : '<div class="ex-note">Za mało profili godzinowych.</div>';
          const pv = d.pv || [];
          h += '<h4 style="margin:12px 0 4px;">Produkcja PV wg horyzontu</h4>' + (pv.length ? `<div style="overflow-x:auto;"><table class="mdl-t"><thead><tr><th>Horyzont</th><th>Dni</th><th>WAPE surowa</th><th>Bias</th><th>WAPE po korekcie</th><th>Skill korekty</th></tr></thead><tbody>${pv.map((r) => `<tr><td>+${r.h} d</td><td>${r.raw.n}</td><td>${f(r.raw.wape, 1, '%')}</td><td>${f(r.raw.bias, 1, '%')}</td><td>${r.adj ? f(r.adj.wape, 1, '%') : '—'}</td><td>${sk(r.skill_adj)}</td></tr>`).join('')}</tbody></table></div><div class="ex-note">Skill względem „tyle co wczoraj”.</div>` : '<div class="ex-note">Za mało zapisanych prognoz PV.</div>');
          const so = d.soc;
          h += '<h4 style="margin:12px 0 4px;">Plan SOC z rana vs rzeczywistość</h4>' + (so ? `<div class="ex-tiles"><div class="ex-tile"><div class="l">Śr. błąd doby</div><div class="v">${f(so.mae, 1)} pp</div><div class="s">${so.days} dni</div></div><div class="ex-tile"><div class="l">Śr. błąd 17–23</div><div class="v">${f(so.mae_evening, 1)} pp</div><div class="s">przesunięcie ${f(so.bias_evening, 1)} pp</div></div></div>` : '<div class="ex-note">Brak zapisanych planów SOC.</div>');
        }
        root.innerHTML = h + '</div>';
        if (!root.dataset.bound) {
          root.dataset.bound = '1';
          root.addEventListener('click', async (ev) => {
            const b = ev.target && ev.target.closest ? ev.target.closest('[data-sc="run"]') : null; if (!b) return;
            const s2 = this._exS().score; if (s2.busy) return;
            s2.busy = true; s2.err = ''; root.dataset.key = ''; this._exScore();
            try { s2.data = exResp(await exCall(this, 'forecast_scorecard', {})) || null; }
            catch (e) { s2.err = exErr(e); }
            s2.busy = false; root.dataset.key = ''; this._exScore();
          });
        }
      },
      // ------------------------------------------------------------ zakładka Rachunek (Ustawienia → Rachunek): prognoza rachunku za prąd
      _exBillState() {
        const ex = this._exS();
        if (!ex.bill) ex.bill = { data: null, at: 0, loading: false, err: '', view: 'forecast', sub: 'main', edit: false, zones: [], busy: false };
        return ex.bill;
      },
      async _exBillLoad(force) {
        const s = this._exBillState();
        if (s.loading || s.edit) return;
        if (!force && s.data && Date.now() - s.at < 300000) return;
        s.loading = true;
        try { s.data = exResp(await exCall(this, 'energybill_get', {})) || {}; s.err = ''; }
        catch (e) { s.err = exErr(e); }
        finally { s.loading = false; s.at = Date.now(); }
        const r = this._el('billRoot'); if (r) r.dataset.key = '';
        this._exBill();
      },
      _exBill() {
        if (this._activeTab !== 'bill') return;
        const root = this._el('billRoot'); if (!root) return;
        const s = this._exBillState();
        const admin = this._dgIsAdmin();
        if (!s.data && !s.loading && !s.err) { this._exBillLoad(true); }
        else if (!s.edit && Date.now() - s.at > 300000) this._exBillLoad(false);
        const view = s.edit ? 'edit' : s.sub === 'hist' ? 'hist' : 'main';
        if (root.parentElement) root.parentElement.dataset.sub = view;   // raport miesięczny i kafelki PGE tylko pod „Historia i faktury”
        const key = JSON.stringify([s.at, s.err, s.view, view, s.busy, admin, s.edit ? s.zones : 0, s.allInv]);
        if (root.dataset.key === key) return;
        const keepScroll = s.edit && root.dataset.bound ? 1 : 0;
        root.dataset.key = key;
        root.innerHTML = this._exRcHtml(s, admin);
        void keepScroll;
        this._exBillBind(root);
      },
      _exBillBind(root) {
        if (root.dataset.bound) return;
        root.dataset.bound = '1';
        root.addEventListener('input', (ev) => {   // wpisywana faktura przetrwa odświeżenie zakładki
          const k = ev.target && ev.target.dataset && ev.target.dataset.inv; if (!k) return;
          const s = this._exBillState(); (s.inv || (s.inv = {}))[k] = ev.target.value;
        });
        root.addEventListener('click', async (ev) => {
          const t = ev.target && ev.target.closest ? ev.target.closest('[data-bl]') : null; if (!t) return;
          const s = this._exBillState(), a = t.dataset.bl;
          const refresh = () => { root.dataset.key = ''; this._exBill(); };
          if (a === 'view') { s.view = t.dataset.v; refresh(); return; }
          if (a === 'chart') { this._statsGo('energy'); return; }
          if (a === 'sub') { s.sub = t.dataset.v; refresh(); if (s.sub === 'hist') this._safe(() => this._exEnsure()); return; }
          if (a === 'allinv') { s.allInv = !s.allInv; refresh(); return; }
          if (!this._dgIsAdmin()) return;
          if (a === 'edit') { s.edit = true; s.zones = JSON.parse(JSON.stringify((((s.data || {}).cfg || {}).zones) || [])); refresh(); return; }
          if (a === 'cancel') { s.edit = false; refresh(); return; }
          if (a === 'zadd') { this._exBillReadZones(root, s); s.zones.push({ name: 'Nowy przedział', energy: 0, dist: 0, months: [], days: 'all', hours: '' }); refresh(); return; }
          if (a === 'zdel') { this._exBillReadZones(root, s); s.zones.splice(Number(t.dataset.i), 1); refresh(); return; }
          if (a === 'radd' || a === 'rdel') {
            const el = a === 'radd' ? this._el('blRd') : null;
            const day = a === 'radd' ? (el && el.value) : t.dataset.d;
            if (!day) { this._showToast('❌ Podaj datę odczytu', true); return; }
            try { s.busy = true; refresh(); s.data = exResp(await exCall(this, 'energybill_reading', { date: day, remove: a === 'rdel' })) || s.data; s.at = Date.now(); this._showToast('✅ Zapisano odczyt'); }
            catch (e) { this._showToast('❌ ' + exErr(e), true); }
            s.busy = false; refresh(); return;
          }
          if (a === 'iadd' || a === 'idel') {
            const v = s.inv || {};
            const q = a === 'idel' ? { from: t.dataset.f, to: t.dataset.t, remove: true } : { from: v.from, to: v.to };
            if (a === 'iadd') {
              if (String(v.imp || '').trim()) q.import_kwh = Number(String(v.imp).replace(',', '.'));
              if (String(v.exp || '').trim()) q.export_kwh = Number(String(v.exp).replace(',', '.'));
              if (!q.from || !q.to || (q.import_kwh === undefined && q.export_kwh === undefined) || Number.isNaN(q.import_kwh) || Number.isNaN(q.export_kwh)) { this._showToast('❌ Podaj okres od–do i kWh z faktury', true); return; }
            }
            try { s.busy = true; refresh(); s.data = exResp(await exCall(this, 'energybill_invoice', q)) || s.data; s.at = Date.now(); if (a === 'iadd') s.inv = {}; this._showToast('✅ Zapisano'); }
            catch (e) { this._showToast('❌ ' + exErr(e), true); }
            s.busy = false; refresh(); return;
          }
          if (a === 'backfill') {
            const dd = this._el('blDays'); const days = Math.max(1, Math.min(800, Number(dd && dd.value) || 365));
            try { s.busy = true; refresh(); const r = exResp(await exCall(this, 'energybill_backfill', { days })) || {}; s.data = r; s.at = Date.now(); this._showToast('✅ Zaimportowano godzin: ' + (r.backfilled || 0)); }
            catch (e) { this._showToast('❌ ' + exErr(e), true); }
            s.busy = false; refresh(); return;
          }
          if (a === 'save') {
            const v = (id) => { const e = this._el(id); return e ? String(e.value).trim() : ''; };
            const n = (id, d) => { const x = Number(v(id).replace(',', '.')); return v(id) === '' || isNaN(x) ? d : x; };
            const ck = (id) => { const e = this._el(id); return !!(e && e.checked); };
            this._exBillReadZones(root, s);
            const d = {
              start_day: n('blSd', 1), months: n('blMo', 1), tariff_start: v('blTs') || null,
              mode: v('blMode'), gross: v('blGross') === '1', vat: n('blVat', 23), fixed_month: n('blFix', 0), extra_kwh: n('blExt', 0), start_balance: n('blSb', 0),
              rce: v('blRce'), deposit_factor: n('blDf', 1.23), return_pct: n('blRp', 30), expiry_months: n('blEm', 12), bank_factor: n('blBf', 0.8),
              hourly_balance: ck('blHb'), zones: s.zones,
              import_entity: v('blIe'), export_entity: v('blEe'), backfill_sell: n('blBs', 0.25), compare_import: v('blCi'), compare_export: v('blCe'),
            };
            try { s.busy = true; refresh(); s.data = exResp(await exCall(this, 'energybill_set', { config: d })) || s.data; s.at = Date.now(); s.edit = false; this._showToast('✅ Zapisano ustawienia rachunku'); }
            catch (e) { this._showToast('❌ ' + exErr(e), true); }
            s.busy = false; refresh();
          }
        });
      },
      _exBillReadZones(root, s) {
        const rows = root.querySelectorAll('[data-blz]');
        const out = [];
        rows.forEach((r) => {
          const g = (k) => { const e = r.querySelector('[data-f="' + k + '"]'); return e ? String(e.value).trim() : ''; };
          const num = (k) => { const x = Number(g(k).replace(',', '.')); return isNaN(x) ? 0 : x; };
          const months = g('months').split(/[ ,;]+/).map(Number).filter((m) => m >= 1 && m <= 12);
          out.push({ name: g('name') || 'Przedział', energy: num('energy'), dist: num('dist'), months, days: g('days') || 'all', hours: g('hours') });
        });
        if (rows.length) s.zones = out;
      },
      _exRcLink(attrs, label) {
        return `<button type="button" ${attrs} style="display:flex;justify-content:space-between;align-items:center;gap:10px;width:100%;background:none;border:none;border-top:1px solid var(--line);color:var(--text);font:inherit;font-size:13px;text-align:left;padding:12px 2px;cursor:pointer;"><span>${label}</span><span style="color:var(--muted);">›</span></button>`;
      },
      // wierzch zakładki: paragon bieżącego okresu i pobór wg stref — nic więcej
      _exRcMain(s, admin) {
        const d = s.data, cfg = (d && d.cfg) || {};
        const zl = (v) => { const n = exNum(v); return n === null ? '—' : n.toFixed(2).replace('.', ',').replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + ' zł'; };
        const card = (inner, pad) => `<div class="chart-card full" style="padding:${pad || '14px 16px'};margin-bottom:10px;">${inner}</div>`;
        const links = card(this._exRcLink('data-bl="sub" data-v="hist"', 'Historia i faktury')
          + (admin && d && d.configured ? this._exRcLink('data-bl="edit"', 'Ustawienia taryfy') : ''), '0 16px');
        if (!d) return (s.err ? `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać: ${exEsc(s.err)}</div>` : '<div class="chart-empty">Ładowanie…</div>') + (s.err ? links : '');
        let h = '';
        if (Array.isArray(d.gaps) && d.gaps.length) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(d.gaps.join(' · '))}</span></div>`;
        if (admin && d.fee_notice) h += '<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ Od 1.01.2027 wzrosły opłaty stałe (sieciowa i abonament). Przepisz nową kwotę z faktury w „Ustawienia taryfy” i zapisz.</span></div>';
        const cur = d.current;
        if (!d.ok || !cur) {
          h += card(`<div class="px-note">${exEsc(d.reason || 'Brak danych.')} Rachunek liczy się z godzinowych koszyków EMS (pobór/oddanie i ceny) — od włączenia modułu.</div>`
            + (admin ? '<button class="btn" data-bl="edit" style="padding:8px 16px;">Skonfiguruj rachunek</button>' : '<div class="px-note">Ustawienia rachunku zmienia administrator.</div>'));
          return h + links;
        }
        const fc = d.forecast, src = fc || cur;
        const names = ['Styczeń', 'Luty', 'Marzec', 'Kwiecień', 'Maj', 'Czerwiec', 'Lipiec', 'Sierpień', 'Wrzesień', 'Październik', 'Listopad', 'Grudzień'];
        const a = String(cur.start || '').split('-'), b = String(cur.end || '').split('-');
        const period = a[2] === '01' && a[1] === b[1] ? names[Number(a[1]) - 1] : `Rachunek ${a[2]}.${a[1]} – ${b[2]}.${b[1]}`;
        const line = (label, value, style) => `<div style="display:flex;justify-content:space-between;gap:10px;padding:5px 0;font-size:14px;${style || ''}"><span>${label}</span><b style="white-space:nowrap;">${value}</b></div>`;
        const covered = Number(src.covered) || 0;
        h += card(`<div style="font-size:13px;color:var(--muted);margin-bottom:6px;">${exEsc(period)}, ${fc ? 'prognoza' : 'dotychczas'}</div>`
          + line('Prąd', zl(src.energy)) + line('Przesył', zl(src.dist)) + line('Opłaty stałe', zl(src.fixed))
          + (cfg.mode === 'net_billing' && covered > 0 ? line('Z depozytu', '−' + zl(covered), 'color:var(--green);') : '')
          + line('<b>Do zapłaty</b>', zl(src.total), 'border-top:2px dashed var(--line);margin-top:6px;padding-top:10px;font-size:20px;'));
        const bz = cur.by_zone || {}, zones = Object.keys(bz);
        if (zones.length) {
          const max = Math.max(1e-9, ...zones.map((k) => Number(bz[k].kwh) || 0));
          h += card('<div style="font-size:13px;color:var(--muted);margin-bottom:4px;">Kiedy bierzesz prąd (do dziś)</div>'
            + zones.map((k) => line(`${exEsc(k)}, ${exFmt(bz[k].kwh, 1)} kWh`, zl(bz[k].cost))
              + `<div style="height:6px;border-radius:3px;background:var(--line);overflow:hidden;margin-bottom:4px;"><div style="width:${((Number(bz[k].kwh) || 0) / max * 100).toFixed(1)}%;height:100%;background:var(--accent,#0a84ff);"></div></div>`).join(''));
        }
        return h + links;
      },
      _exRcHtml(s, admin) {
        const d = s.data;
        if (!s.edit && s.sub !== 'hist') return this._exRcMain(s, admin);
        const back = (attrs) => `<button type="button" class="set-back" ${attrs}>‹ Rachunek</button>`;
        if (s.edit && d) return back('data-bl="cancel"') + '<div class="px-sec" style="margin-top:6px;font-weight:600;">Ustawienia taryfy</div>' + this._exBillForm(d.cfg || {}, s);
        const hb = back('data-bl="sub" data-v="main"');
        if (!d) return hb + (s.err ? `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać: ${exEsc(s.err)}</div>` : '<div class="chart-empty">Ładowanie…</div>');
        const cfg = d.cfg || {};
        const zl = (v) => { const n = exNum(v); return n === null ? '—' : n.toFixed(2).replace('.', ',').replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + ' zł'; };
        const kwh = (v) => exFmt(v, 1) + ' kWh';
        const dm = (iso) => { const p = String(iso || '').split('-'); return p.length === 3 ? p[2] + '.' + p[1] : '—'; };
        const dmy = (iso) => { const p = String(iso || '').split('-'); return p.length === 3 ? p[2] + '.' + p[1] + '.' + p[0] : '—'; };
        const unit = cfg.mode === 'net_metering' ? 'kWh' : 'zł';
        let h = hb;
        h += `<div class="ex-sum"><span class="ex-chip">${cfg.gross ? 'ceny brutto' : 'ceny netto (+VAT ' + exFmt(cfg.vat, 0) + '%)'}</span><span class="ex-chip">${cfg.mode === 'net_billing' ? 'net-billing (depozyt)' : cfg.mode === 'net_metering' ? 'net-metering (magazyn kWh)' : 'bez rozliczenia prosumenckiego'}</span>`
          + (d.zone_now ? `<span class="ex-chip ok">teraz: ${exEsc(d.zone_now)}</span>` : '') + (d.since ? `<span class="ex-chip">dane od ${exEsc(dmy(d.since))}</span>` : '') + '</div>';
        if (Array.isArray(d.gaps) && d.gaps.length) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(d.gaps.join(' · '))}</span></div>`;
        const cur = d.current;
        if (!d.ok || !cur) {
          h += `<div class="px-note">${exEsc(d.reason || 'Brak danych.')} Rachunek liczy się z godzinowych koszyków EMS (pobór/oddanie i ceny) — od włączenia modułu.</div>`;
        } else {
          const fc = d.forecast;
          const showFc = s.view === 'forecast' && fc;
          const big = showFc ? fc.total : cur.total;
          h += `<div class="ex-sum"><button class="btn${showFc ? '' : ' ghost'}" data-bl="view" data-v="forecast" style="padding:6px 12px;">Prognoza</button><button class="btn${showFc ? ' ghost' : ''}" data-bl="view" data-v="sofar" style="padding:6px 12px;">Dotychczas</button></div>`;
          h += `<div class="ex-tile" style="margin-bottom:10px;"><div class="l">${showFc ? 'Prognoza rachunku' : 'Do zapłaty dotychczas'} · ${exEsc(dm(cur.start))} – ${exEsc(dm(cur.end))}</div><div class="v" style="font-size:30px;">${zl(big)}</div>`
            + (showFc ? `<div class="s">zakres 10–90%: ${zl(fc.low)} – ${zl(fc.high)}${fc.est_kwh != null ? ' · szac. pobór ' + exFmt(fc.est_kwh, 0) + ' kWh' : ''}</div>` : `<div class="s">upłynęło ${exFmt((cur.elapsed || 0) * 100, 0)}% okresu (${exEsc(String(cur.days))} dni)</div>`)
            + `<div style="height:6px;border-radius:3px;background:var(--line);margin-top:8px;overflow:hidden;"><div style="width:${Math.min(100, (cur.elapsed || 0) * 100).toFixed(1)}%;height:100%;background:var(--accent,#0a84ff);"></div></div></div>`;
          const lots = Array.isArray(d.lots) ? d.lots : [];
          const lotSum = lots.reduce((a, l) => a + (Number(l.amount) || 0), 0);
          h += '<div class="ex-tiles" style="margin-bottom:10px;">'
            + `<div class="ex-tile"><div class="l">Pobór z sieci</div><div class="v">${kwh(cur.import_kwh)}</div><div class="s">${showFc && fc ? 'prognoza ' + exFmt(fc.import_kwh, 0) + ' kWh' : 'w okresie do teraz'}</div></div>`
            + `<div class="ex-tile"><div class="l">Oddanie do sieci</div><div class="v">${kwh(cur.export_kwh)}</div><div class="s">${showFc && fc ? 'prognoza ' + exFmt(fc.export_kwh, 0) + ' kWh' : 'w okresie do teraz'}</div></div>`
            + (cfg.mode === 'net_billing' ? `<div class="ex-tile"><div class="l">Depozyt prosumenta</div><div class="v">${zl(lotSum)}</div><div class="s">wartość sprzedaży w okresie ${zl(cur.sales_value)}</div></div>` : '')
            + (cfg.mode === 'net_metering' ? `<div class="ex-tile"><div class="l">Magazyn energii</div><div class="v">${kwh(lotSum)}</div><div class="s">rozliczono ${kwh(cur.settled_kwh)}</div></div>` : '')
            + '</div>';
          const src = showFc ? { energy: fc.energy, dist: fc.dist, fixed: fc.fixed, covered: fc.covered, total: fc.total } : cur;
          h += '<div class="ex-lines" style="margin-bottom:6px;">'
            + `<div class="ex-prop"><span>Energia czynna</span><b>${zl(src.energy)}</b></div>`
            + `<div class="ex-prop"><span>Dystrybucja (zmienna + opłaty za kWh)</span><b>${zl(src.dist)}</b></div>`
            + `<div class="ex-prop"><span>Opłaty stałe</span><b>${zl(src.fixed)}</b></div>`
            + (cfg.mode === 'net_billing' ? `<div class="ex-prop"><span>Pokryte z depozytu</span><b>−${zl(src.covered)}</b></div>` : '')
            + `<div class="ex-prop"><span><b>Do zapłaty</b></span><b>${zl(src.total)}</b></div></div>`;
          if (cur.refund > 0 || cur.expired > 0) h += `<div class="px-note">Wygasło z depozytu ${zl(cur.expired)}; zwrot ${exFmt(cfg.return_pct, 0)}% = ${zl(cur.refund)}.</div>`;
          const bz = cur.by_zone || {}, names = Object.keys(bz);
          if (names.length) {
            const tot = names.reduce((a, k) => a + (bz[k].kwh || 0), 0) || 1;
            h += '<div class="px-sec" style="margin-top:12px;font-weight:600;">Pobór w przedziałach</div><div class="ex-lines">'
              + names.map((k) => `<div class="ex-prop"><span>${exEsc(k)} <small style="color:var(--muted);">${exFmt((bz[k].kwh / tot) * 100, 0)}%</small></span><span>${kwh(bz[k].kwh)} · ${zl(bz[k].cost)}</span></div>`).join('') + '</div>';
          }
          const sl = cur.sell;
          if (sl) {
            h += '<div class="px-sec" style="margin-top:12px;font-weight:600;">Sprzedaż na RCE</div><div class="ex-lines">'
              + `<div class="ex-prop"><span>Średnia cena Twojej sprzedaży (ważona)</span><b>${exFmt(sl.avg_price, 3)} zł/kWh</b></div>`
              + `<div class="ex-prop"><span>Średnia cena RCE w okresie</span><span>${exFmt(sl.period_avg_price, 3)} zł/kWh</span></div>`
              + `<div class="ex-prop"><span>Zysk z wyboru godzin sprzedaży</span><b style="color:${(sl.timing_gain || 0) >= 0 ? 'var(--green)' : 'var(--red)'};">${exMoney(sl.timing_gain)}</b></div>`
              + (Array.isArray(sl.best_hours) && sl.best_hours.length ? `<div class="ex-prop"><span>Najdroższe sprzedane godziny</span><span>${sl.best_hours.map((b) => exEsc(String(b.hour).slice(5, 10).replace('-', '.') + ' ' + String(b.hour).slice(11, 13) + ':00') + ' ' + exFmt(b.price, 2) + ' zł').join(' · ')}</span></div>` : '') + '</div>';
          }
        }
        h += this._exBillMonths(d);
        const hist = Array.isArray(d.history) ? d.history.slice() : [];
        if (hist.length || d.forecast) {
          h += '<div class="px-sec" style="margin-top:12px;font-weight:600;">Historia okresów</div>';
          h += '<div class="ex-lines">' + hist.slice().reverse().map((r) => `<div class="ex-prop"><span>${exEsc(dm(r.start))} – ${exEsc(dm(r.end))}${r.complete ? '' : ' <small style="color:var(--muted);">(niepełne dane)</small>'}</span><span>${kwh(r.import_kwh)} · <b>${zl(r.total)}</b></span></div>`).join('') + '</div>';
          if (hist.length) h += '<button type="button" class="btn" data-bl="chart" style="margin-top:8px;padding:10px 14px;">📈 Wykres okresów — w zakładce Wykresy</button>';
        }
        const cmp = d.compare;
        if (cmp) {
          const df = (v) => (v == null ? '—' : (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(2).replace('.', ',') + ' kWh');
          h += '<div class="px-sec" style="margin-top:12px;font-weight:600;">Porównanie z drugim licznikiem</div><div class="ex-lines">'
            + (cmp.import_meter != null ? `<div class="ex-prop"><span>Pobór: licznik ${kwh(cmp.import_meter)} · EMS ${kwh(cmp.import_ems)}</span><b>${df(cmp.import_diff)}</b></div>` : '')
            + (cmp.export_meter != null ? `<div class="ex-prop"><span>Oddanie: licznik ${kwh(cmp.export_meter)} · EMS ${kwh(cmp.export_ems)}</span><b>${df(cmp.export_diff)}</b></div>` : '')
            + '<div class="px-note">Różnica = EMS − licznik. Duża rozbieżność oznacza, że rachunek liczony z pomiaru EMS będzie odbiegał od faktury.</div></div>';
        }
        h += this._exBillOsd(d, dmy) + this._exBillPstryk(d);
        h += this._exBillInvoices(d, s, admin, dmy);
        // odczyty
        const reads = Array.isArray(cfg.readings) ? cfg.readings : [];
        h += '<div class="px-sec" style="margin-top:12px;font-weight:600;">Odczyty licznika / rozliczenia</div>'
          + '<div class="px-note">Data odczytu przesuwa granicę okresu rozliczeniowego (jeśli leży do 15 dni od regularnej granicy).</div>';
        if (reads.length) h += '<div class="ex-lines">' + reads.slice().reverse().map((r) => `<div class="ex-prop"><span>${exEsc(dmy(r))}</span>${admin ? `<button class="btn ghost" data-bl="rdel" data-d="${exEsc(r)}" style="padding:2px 10px;">Usuń</button>` : ''}</div>`).join('') + '</div>';
        if (admin) h += `<div class="px-row"><input type="date" id="blRd" /><button class="btn" data-bl="radd" style="padding:7px 14px;"${s.busy ? ' disabled' : ''}>Dodaj odczyt</button></div>`;
        // ustawienia
        h += '<div class="px-sec" style="margin-top:14px;font-weight:600;">Konfiguracja</div>';
        if (!admin) h += '<div class="px-note">Ustawienia rachunku zmienia administrator.</div>';
        else h += (cfg.import_entity ? `<div class="px-row"><div class="nm">Import historii z rejestratora<small>dopisuje godziny sprzed EMS (nie nadpisuje danych EMS)</small></div><input type="text" inputmode="numeric" id="blDays" value="365" style="width:70px" /><button class="btn" data-bl="backfill" style="padding:7px 14px;"${s.busy ? ' disabled' : ''}>Importuj dni</button></div>` : '') + `<button class="btn" data-bl="edit" style="padding:8px 16px;">${d.configured ? 'Edytuj ustawienia' : 'Skonfiguruj rachunek'}</button>` + (d.configured ? '' : '<div class="px-note">Na razie liczone są ceny EMS bez taryfy. Dodaj przedziały taryfy (strefy), opłaty i tryb rozliczenia.</div>');
        return h;
      },
      _exBillMonths(d) {
        const list = Array.isArray(d.months) ? d.months : [];
        if (!list.length) return '';
        const names = ['styczeń', 'luty', 'marzec', 'kwiecień', 'maj', 'czerwiec', 'lipiec', 'sierpień', 'wrzesień', 'październik', 'listopad', 'grudzień'];
        const num = (v) => (v == null ? '—' : exFmt(v, 0));
        const zl = (v) => (v == null ? '—' : (v < 0 ? '−' : '') + exFmt(Math.abs(v), 2, ' zł'));
        const cell = 'style="padding:6px 4px;text-align:right;vertical-align:top;white-space:nowrap;"';
        const rows = list.map((r) => {
          const p = String(r.month).split('-');
          const notes = [r.ongoing ? 'trwa' : null, r.src === 'meter' ? 'licznik operatora' : 'pomiar EMS', r.partial ? 'niepełne dane' : null];
          const ps = r.pstryk && r.pstryk.cost != null ? `<br>Pstryk: ${exEsc(zl(r.pstryk.cost))}` : '';
          return `<tr style="border-top:1px solid var(--line);"><td style="padding:6px 4px;">${exEsc((names[Number(p[1]) - 1] || p[1]) + ' ' + p[0])}`
            + `<small style="display:block;color:var(--muted);">${exEsc(notes.filter(Boolean).join(' · '))}${ps}</small></td>`
            + `<td ${cell}>${num(r.import_kwh)}</td><td ${cell}>${num(r.export_kwh)}</td><td ${cell}><b>${zl(r.cost)}</b></td></tr>`;
        }).join('');
        const th = (t, a) => `<th style="padding:4px;text-align:${a};font-weight:500;color:var(--muted);">${t}</th>`;
        return '<div class="px-sec" style="margin-top:12px;font-weight:600;">Miesiąc po miesiącu</div>'
          + `<table data-role="months" style="width:100%;border-collapse:collapse;font-size:13px;"><thead><tr>${th('Miesiąc', 'left')}${th('Pobrane kWh', 'right')}${th('Oddane kWh', 'right')}${th('Koszt wg EMS', 'right')}</tr></thead><tbody>${rows}</tbody></table>`
          + '<div class="px-note">Koszt to szacunek EMS dla miesiąca kalendarzowego (ceny z konfiguracji rachunku), nie kwota z faktury.</div>';
      },
      _exBillPgeList(pg, s, dmy) {
        const list = Array.isArray(pg.history) ? pg.history : [];
        const c = pg.counts;
        const info = c ? `<div class="px-note">Dokumenty z PGE: ${exEsc(c.docs)} · faktury: ${exEsc(c.invoices)}${c.no_kwh ? ' · bez odczytu kWh: ' + exEsc(c.no_kwh) + ' (tych nie ma w porównaniu z EMS)' : ''}</div>` : '';
        if (!list.length) return info;
        const zl = (v) => (v == null ? '—' : (v < 0 ? '−' : '') + exFmt(Math.abs(v), 2, ' zł'));
        const names = { faktura: 'faktura', prognoza: 'faktura prognozowa', korekta: 'korekta' };
        const rows = (s.allInv ? list : list.slice(0, 6)).map((x) => {
          const when = x.from && x.to ? `${dmy(x.from)} – ${dmy(x.to)}` : `wystawiona ${dmy(x.issued)}`;
          const bits = [names[x.kind] || 'faktura', x.number, x.import_kwh == null ? null : `pobrane ${exFmt(x.import_kwh, 0)} kWh`, x.export_kwh == null ? null : `oddane ${exFmt(x.export_kwh, 0)} kWh`];
          return `<div class="ex-prop"><span style="min-width:0;overflow-wrap:anywhere;">${exEsc(when)}<small style="display:block;color:var(--muted);">${exEsc(bits.filter(Boolean).join(' · '))}</small></span><b style="white-space:nowrap;">${exEsc(zl(x.amount))}</b></div>`;
        }).join('');
        return '<div class="px-sec" style="margin-top:12px;font-weight:600;">Faktury z PGE</div>'
          + `<div class="ex-lines" data-role="pge-inv">${rows}</div>`
          + (list.length > 6 ? `<div class="ex-sum"><button class="btn ghost" data-bl="allinv" style="padding:6px 12px;">${s.allInv ? 'Pokaż mniej' : 'Pokaż wszystkie (' + list.length + ')'}</button></div>` : '')
          + info;
      },
      _exBillOsd(d, dmy) {
        const o = d.osd;
        if (!o) return '';
        const kwh = (v) => exFmt(v, 2, ' kWh');
        const sign = (v) => (v > 0 ? '+' : v < 0 ? '−' : '');
        const df = (v, p) => (v == null ? '—' : sign(v) + exFmt(Math.abs(v), 2, ' kWh') + (p == null ? '' : ' (' + sign(p) + exFmt(Math.abs(p), 1) + '%)'));
        const lastOf = (iso) => { const x = new Date(iso + 'T12:00:00Z'); x.setUTCDate(x.getUTCDate() - 1); return x.toISOString().slice(0, 10); };   // koniec okresu jest wyłączny
        let h = `<div class="px-sec" style="margin-top:12px;font-weight:600;">Licznik operatora (${exEsc(o.provider)})</div>`;
        if (!o.periods.length) return h + `<div class="px-note">Brak danych operatora za bieżący i poprzedni okres${o.last_day ? ' (ostatni dzień: ' + exEsc(dmy(o.last_day)) + ')' : ''}.</div>`;
        for (const p of o.periods) {
          h += `<div class="ex-lines" style="margin-bottom:10px;"><div class="ex-prop"><span><b>${exEsc(dmy(p.start))} – ${exEsc(dmy(lastOf(p.end)))}</b></span><span><small style="color:var(--muted);">porównane doby: ${exEsc(p.days)} z ${exEsc(p.meter_days)}</small></span></div>`;
          if (!p.days) h += '<div class="px-note">Brak dób z pełnymi danymi i operatora, i EMS — nic do porównania.</div>';
          else {
            for (const [name, k] of [['Pobór', 'imp'], ['Oddanie', 'exp']]) {
              if (p[k + '_meter'] == null) continue;
              h += `<div class="ex-prop"><span>${name}: licznik <b>${kwh(p[k + '_meter'])}</b> · EMS ${kwh(p[k + '_ems'])}</span><b>${df(p[k + '_diff'], p[k + '_pct'])}</b></div>`;
            }
            if (p.bal_imp != null) h += `<div class="ex-prop"><span><small style="color:var(--muted);">U operatora po bilansowaniu godzinowym: pobór ${kwh(p.bal_imp)}, oddanie ${kwh(p.bal_exp)}</small></span><span></span></div>`;
          }
          h += '</div>';
        }
        return h + `<div class="px-note">Różnica = EMS − licznik operatora. Liczone są tylko doby pełne po obu stronach${o.fetched ? ' · pobrano ' + exEsc(dmy(String(o.fetched).slice(0, 10))) : ''}.</div>`;
      },
      _exBillPstryk(d) {
        const p = d.pstryk;
        if (!p) return '';
        const zl = (v) => (v < 0 ? '−' : '') + exFmt(Math.abs(v), 2, ' zł');
        const part = (label, kwh, money) => {
          const bits = [kwh == null ? null : exFmt(kwh, 2, ' kWh'), money == null ? null : zl(money)].filter(Boolean);
          return bits.length ? `<div class="ex-prop"><span>&nbsp;&nbsp;${label}</span><span><b>${bits.join(' · ')}</b></span></div>` : '';
        };
        let h = `<div class="px-sec" style="margin-top:12px;font-weight:600;">Pstryk (z integracji ${exEsc(p.source)})</div><div class="ex-lines">`;
        for (const [name, r] of [['Dziś', p.today], ['Ten miesiąc', p.month]]) {
          if (!r) continue;
          h += `<div class="ex-prop"><span><b>${name}</b></span><span></span></div>` + part('Kupione', r.bought_kwh, r.cost) + part('Sprzedane', r.sold_kwh, r.revenue) + part('Saldo', null, r.balance);
        }
        return h + '</div>';
      },
      _exBillInvoices(d, s, admin, dmy) {
        const f2 = (v) => exFmt(v, 2) + ' kWh';
        const df = (v, p) => (v == null ? '' : (v > 0 ? '+' : v < 0 ? '−' : '') + exFmt(Math.abs(v), 2) + ' kWh' + (p == null ? '' : ' (' + (p > 0 ? '+' : p < 0 ? '−' : '') + exFmt(Math.abs(p), 1) + '%)'));
        const list = Array.isArray(d.invoices) ? d.invoices : [];
        const pg = d.pge;
        let h = pg ? '<div class="px-sec" style="margin-top:12px;font-weight:600;">Z konta PGE</div><div class="ex-lines">'
          + `<div class="ex-prop"><span>Do zapłaty</span><span><b>${pg.amount == null ? '—' : exFmt(pg.amount, 2, ' zł')}</b></span></div>`
          + (pg.due ? `<div class="ex-prop"><span>Termin płatności</span><span><b>${exEsc(dmy(pg.due))}</b></span></div>` : '')
          + (pg.bank_kwh == null ? '' : `<div class="ex-prop"><span>Bank energii</span><span><b>${f2(pg.bank_kwh)}</b></span></div>`)
          + `<div class="ex-prop"><span><small style="color:var(--muted);">stan z ${exEsc(dmy(String(pg.fetched || '').slice(0, 10)))}</small></span><span></span></div></div>` : '';
        if (pg) h += this._exBillPgeList(pg, s, dmy);
        h += '<div class="px-sec" style="margin-top:12px;font-weight:600;">Porównanie z fakturą PGE</div>'
          + '<div class="px-note">Przepisz okres i kWh z faktury. „Po bilansowaniu” = w każdej godzinie pobór odjęty od oddania. Porównaj z tą liczbą, która odpowiada opisowi na fakturze.</div>';
        for (const r of list) {
          const side = (name, k) => (r[k + '_kwh'] == null ? '' : `<div class="ex-prop"><span>${name}: faktura <b>${f2(r[k + '_kwh'])}</b></span><span></span></div>`
            + (r.hours ? `<div class="ex-prop"><span>&nbsp;&nbsp;EMS po bilansowaniu ${f2(r['bal_' + k])}</span><b>${df(r['diff_bal_' + k], r['pct_bal_' + k])}</b></div>`
              + `<div class="ex-prop"><span>&nbsp;&nbsp;EMS bez bilansowania ${f2(r['ems_' + k])}</span><b>${df(r['diff_' + k], r['pct_' + k])}</b></div>` : ''));
          h += `<div class="ex-lines bl-inv" style="margin-bottom:10px;"><div class="ex-prop"><span><b>${exEsc(dmy(r.from))} – ${exEsc(dmy(r.to))}</b>${r.src === 'pge' ? ' <small style="color:var(--muted);">pobrana z PGE</small>' : ''}</span>${admin ? `<button class="btn ghost" data-bl="idel" data-f="${exEsc(r.from)}" data-t="${exEsc(r.to)}" style="padding:2px 10px;">Usuń</button>` : ''}</div>`
            + side('Pobrane', 'import') + side('Oddane', 'export')
            + (!r.hours ? '<div class="px-note">⚠ EMS nie ma danych z tego okresu.</div>'
              : r.hours < r.expected * 0.98 ? `<div class="px-note">⚠ EMS ma dane tylko z ${exEsc(String(r.hours))} z ${exEsc(String(r.expected))} godzin — różnica wynika częściowo z braków.</div>` : '')
            + '</div>';
        }
        if (admin) {
          const v = s.inv || (s.inv = {});
          const inp = (k, label, type) => `<div class="px-row"><div class="nm">${label}</div><input data-inv="${k}" ${type === 'date' ? 'type="date"' : 'type="text" inputmode="decimal"'} value="${exEsc(v[k] || '')}" style="width:150px"/></div>`;
          h += inp('from', 'Okres od', 'date') + inp('to', 'Okres do', 'date') + inp('imp', 'Pobrane z faktury (kWh)') + inp('exp', 'Oddane z faktury (kWh)')
            + `<div class="ex-sum"><button class="btn" data-bl="iadd" style="padding:7px 14px;"${s.busy ? ' disabled' : ''}>Porównaj i zapisz</button></div>`;
        }
        return h;
      },
      _exBillForm(cfg, s) {
        const inp = (id, v, w, extra) => `<input type="text" inputmode="decimal" id="${id}" value="${v == null ? '' : exEsc(String(v))}" style="width:${w || 90}px" ${extra || ''}/>`;
        const sel = (id, v, opts) => `<select id="${id}">${opts.map(([k, l]) => `<option value="${k}"${String(v) === String(k) ? ' selected' : ''}>${exEsc(l)}</option>`).join('')}</select>`;
        const row = (nm, sm, ctl) => `<div class="px-row"><div class="nm">${nm}<small>${sm}</small></div>${ctl}</div>`;
        let h = '<div class="bl-form">';
        h += '<div class="px-note"><b>Okres rozliczeniowy</b></div>';
        h += row('Dzień początku okresu', '1–28, np. dzień odczytu', inp('blSd', cfg.start_day, 60));
        h += row('Długość okresu (miesiące)', '1 = miesięczny, 2 = dwumiesięczny…', inp('blMo', cfg.months, 60));
        h += row('Początek taryfy (data)', 'od kiedy liczyć okresy; puste = od pierwszych danych', `<input type="date" id="blTs" value="${exEsc(cfg.tariff_start || '')}" />`);
        h += '<div class="px-note"><b>Rozliczenie prosumenckie</b></div>';
        h += row('Tryb', 'net-billing = depozyt w zł wg RCE; net-metering = magazyn kWh', sel('blMode', cfg.mode, [['net_billing', 'Net-billing (depozyt)'], ['net_metering', 'Net-metering (magazyn kWh)'], ['none', 'Brak (sam pobór)']]));
        h += row('Ceny sprzedaży RCE', 'godzinowe z EMS albo średnia miesięczna z danych', sel('blRce', cfg.rce, [['hourly', 'Godzinowe'], ['monthly', 'Miesięczne (średnia)']]));
        h += row('Współczynnik depozytu', 'net-billing: mnożnik wartości sprzedaży (np. 1,23)', inp('blDf', cfg.deposit_factor, 70));
        h += row('Zwrot z wygasłego depozytu (%)', 'np. 30 dla RCE godzinowego, 20 dla miesięcznego', inp('blRp', cfg.return_pct, 70));
        h += row('Ważność depozytu/magazynu (mies.)', 'standardowo 12', inp('blEm', cfg.expiry_months, 60));
        h += row('Współczynnik magazynu', 'net-metering: 0,8 (do 10 kW) lub 0,7', inp('blBf', cfg.bank_factor, 70));
        h += row('Bilansowanie godzinowe', 'pobór i oddanie w tej samej godzinie się nie sumują', `<label><input type="checkbox" id="blHb"${cfg.hourly_balance ? ' checked' : ''}/> włączone</label>`);
        h += row('Stan początkowy depozytu/magazynu', 'zł (net-billing) albo kWh (net-metering)', inp('blSb', cfg.start_balance, 80));
        h += '<div class="px-note"><b>Ceny i opłaty</b></div>';
        h += row('Ceny w taryfie', 'czy stawki poniżej są brutto czy netto', sel('blGross', cfg.gross ? '1' : '0', [['1', 'Brutto (z VAT)'], ['0', 'Netto (+VAT)']]));
        h += row('VAT (%)', 'używany przy cenach netto', inp('blVat', cfg.vat, 60));
        h += row('Opłaty stałe (zł/mies.)', 'handlowa, sieciowa, mocowa, abonament…', inp('blFix', cfg.fixed_month, 80));
        h += row('Opłaty za kWh poza strefami (zł)', 'np. OZE, kogeneracyjna, jakościowa — doliczane do poboru', inp('blExt', cfg.extra_kwh, 80));
        h += '<div class="px-note"><b>Dane z rejestratora HA i drugi licznik</b> — encje liczników energii (kWh, suma rosnąca, z statystykami długoterminowymi)</div>';
        h += row('Licznik energii pobranej', 'np. sensor.licznik_energia_pobrana', `<input type="text" id="blIe" value="${exEsc(cfg.import_entity || '')}" style="width:210px" />`);
        h += row('Licznik energii oddanej', 'np. sensor.licznik_energia_oddana', `<input type="text" id="blEe" value="${exEsc(cfg.export_entity || '')}" style="width:210px" />`);
        h += row('Cena sprzedaży dla importowanych godzin', 'zł/kWh — szacunek dla godzin sprzed EMS (net-billing)', inp('blBs', cfg.backfill_sell, 70));
        h += row('Drugi licznik: pobór (porównanie)', 'np. licznik operatora w HA; porównywany z pomiarem EMS', `<input type="text" id="blCi" value="${exEsc(cfg.compare_import || '')}" style="width:210px" />`);
        h += row('Drugi licznik: oddanie (porównanie)', 'opcjonalnie', `<input type="text" id="blCe" value="${exEsc(cfg.compare_export || '')}" style="width:210px" />`);
        h += '<div class="px-note"><b>Przedziały taryfy (strefy)</b> — węższy przedział wygrywa; miesiące np. „11 12 1 2”; dni: all / work / free; godziny np. „7-13,16-21”</div>';
        h += (s.zones || []).map((z, i) => `<div class="bl-z" data-blz="${i}" style="border:1px solid var(--line);border-radius:12px;padding:10px;margin:8px 0;">`
          + `<div class="px-row"><div class="nm">Nazwa</div><input type="text" data-f="name" value="${exEsc(z.name)}" style="width:150px"/><button class="btn ghost" data-bl="zdel" data-i="${i}" style="padding:4px 10px;">Usuń</button></div>`
          + `<div class="px-row"><div class="nm">Energia czynna<small>zł/kWh</small></div><input type="text" inputmode="decimal" data-f="energy" value="${exEsc(String(z.energy))}" style="width:90px"/></div>`
          + `<div class="px-row"><div class="nm">Dystrybucja zmienna<small>zł/kWh</small></div><input type="text" inputmode="decimal" data-f="dist" value="${exEsc(String(z.dist))}" style="width:90px"/></div>`
          + `<div class="px-row"><div class="nm">Miesiące<small>puste = cały rok</small></div><input type="text" data-f="months" value="${exEsc((z.months || []).join(' '))}" style="width:150px"/></div>`
          + `<div class="px-row"><div class="nm">Dni</div><select data-f="days">${[['all', 'Wszystkie'], ['work', 'Robocze'], ['free', 'Weekendy i święta']].map(([k, l]) => `<option value="${k}"${z.days === k ? ' selected' : ''}>${l}</option>`).join('')}</select></div>`
          + `<div class="px-row"><div class="nm">Godziny<small>puste = całą dobę</small></div><input type="text" data-f="hours" value="${exEsc(z.hours || '')}" style="width:150px"/></div></div>`).join('');
        h += '<div class="ex-sum"><button class="btn ghost" data-bl="zadd" style="padding:6px 12px;">+ Dodaj przedział</button></div>';
        h += `<div class="ex-sum"><button class="btn" data-bl="save" style="padding:8px 18px;"${s.busy ? ' disabled' : ''}>Zapisz</button><button class="btn ghost" data-bl="cancel" style="padding:8px 18px;">Anuluj</button></div></div>`;
        return h;
      },
      // ------------------------------------------------------------ zakładka Modele (Ustawienia → Modele): wybór modelu i porównanie
      _exModels() {
        if (this._activeTab !== 'models') return;
        const root = this._el('modelsRoot'); if (!root) return;
        const st = this._hass.states['sensor.bms_load_forecast'] || this._hass.states[this._eid('sensor', 'load_forecast')];
        const m = st && st.attributes && st.attributes.models;
        const sw = (k) => { const s2 = this._hass.states[this._eid('switch', k)]; return !!s2 && s2.state === 'on'; };
        const admin = this._dgIsAdmin();
        if (this._mdlWin === undefined) this._mdlWin = 14;
        const key = JSON.stringify([m, sw('load_model_learned'), sw('load_model_mixed'), this._mdlWin, admin]);
        if (root.dataset.key === key) return;
        root.dataset.key = key;
        if (!root.dataset.bound) {
          root.dataset.bound = '1';
          root.addEventListener('click', (ev) => {
            const t = ev.target && ev.target.closest ? ev.target.closest('[data-mdl]') : null; if (!t) return;
            const a = t.dataset.mdl, call = (svc, eid) => this._hass.callService('switch', svc, { entity_id: eid });
            if (a === 'win') { this._mdlWin = Number(t.dataset.v); root.dataset.key = ''; this._exModels(); return; }
            if (a === 'chart') { this._statsGo('forecast'); return; }
            if (!this._dgIsAdmin()) return;
            if (a === 'pick') {
              const v = t.dataset.v;
              call(v === 'learned' ? 'turn_on' : 'turn_off', this._eid('switch', 'load_model_learned'));
              call(v === 'mixed' ? 'turn_on' : 'turn_off', this._eid('switch', 'load_model_mixed'));
            }
          });
        }
        if (!m) { root.innerHTML = '<div class="card"><div class="ex-note">Brak danych modeli — prognoza zużycia jeszcze się nie policzyła.</div></div>'; return; }
        const fmt = (v, d) => (v === null || v === undefined || isNaN(v)) ? '—' : Number(v).toFixed(d === undefined ? 1 : d).replace('.', ',');
        const pc = (v) => (v === null || v === undefined) ? '—' : (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1).replace('.', ',') + '%';
        const w = (m.windows && m.windows[String(this._mdlWin)]) || { n: 0 };
        const active = m.active;
        const dis = (!admin) ? ' style="opacity:.55;cursor:default;"' : ' style="cursor:pointer;"';
        const card = (id, name, desc, extra) => {
          const on = active === id;
          return `<div data-mdl="pick" data-v="${id}" class="mdl-card${on ? ' on' : ''}"${dis} role="button" aria-pressed="${on}">`
            + `<div style="display:flex;justify-content:space-between;align-items:center;"><b>${name}</b>${on ? '<span class="ex-chip ok">aktywny</span>' : ''}</div>`
            + `<div class="ex-note" style="margin-top:6px;">${desc}</div>${extra || ''}</div>`;
        };
        const notReady = !m.ready ? `<div class="ex-note warn" style="margin-top:6px;color:var(--orange);">Uczy się: ${m.days || 0} z min. ${m.need} dni — do tego czasu działa klasyczny.</div>` : '';
        const ivd = m.interval || {};
        const iv = ivd.value != null ? `<div class="ex-note" data-role="mdl-interval" style="margin-top:10px;font-size:12px;">Jutro: <b>${fmt(ivd.value, 1)} kWh</b>${ivd.pct != null ? ` — zwykle ${fmt(ivd.low, 1)}–${fmt(ivd.high, 1)} kWh (80% dni mieści się w ±${fmt(ivd.pct)}%)` : ' — przedział pojawi się po ok. tygodniu porównań'}</div>` : '';
        const wb = [7, 14, 30].map(n => `<button type="button" class="${n === this._mdlWin ? 'mdl-w on' : 'mdl-w'}" data-mdl="win" data-v="${n}">${n} dni</button>`).join('');
        const tile = (l, v, s2) => `<div class="ex-tile"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s2 || ''}</div></div>`;
        const tiles = w.n ? tile('Śr. błąd — klasyczny', fmt(w.mape_c) + '%', 'z ' + w.n + ' dni')
          + tile('Śr. błąd — uczący się', fmt(w.mape_l) + '%', 'z ' + w.n + ' dni')
          + (w.mape_b !== null && w.mape_b !== undefined ? tile('Śr. błąd — mieszany', fmt(w.mape_b) + '%', 'z ' + w.n + ' dni') : '')
          + (w.mape_n !== null && w.mape_n !== undefined ? tile('Śr. błąd — tydzień temu', fmt(w.mape_n) + '%', 'prosty model odniesienia') : '')
          + tile('Wygrane dni', `${w.wins_c} : ${w.wins_l}`, 'klasyczny : uczący')
          + tile('Odchylenie', `<span style="font-size:.8em;white-space:nowrap;">${pc(w.bias_c)} / ${pc(w.bias_l)}</span>`, 'klasyczny / uczący') : '<div class="ex-note">Za mało dni do porównania.</div>';
        const wd = ['pn', 'wt', 'śr', 'cz', 'pt', 'so', 'nd'];
        const rows = (m.rows || []).slice(0, this._mdlWin).map(r => {
          const d = r.date.slice(8, 10) + '.' + r.date.slice(5, 7);
          const cell = (v, e, src, best) => `<span${best ? ' class="best"' : ''}>${fmt(v, 1)}</span> <small style="color:var(--muted);">${e === null || e === undefined ? '' : pc(e)}${src === 'retro' ? ' ·retro' : ''}</small>`;
          const flag = r.away ? ' <small title="tryb urlopowy: dzień nie uczy modelu">🏖</small>' : (r.anomaly ? ' <small title="anomalia: oba modele pomyliły się o ponad 40%" style="color:var(--orange);">⚠</small>' : '');
          return `<tr data-row="${r.date}"><td>${wd[r.weekday] || ''} ${d}${flag}</td><td>${fmt(r.actual, 1)}</td><td>${cell(r.classic, r.err_c, r.src_c, r.better === 'classic')}</td><td>${cell(r.learned, r.err_l, r.src_l, r.better === 'learned')}</td><td>${cell(r.mixed, r.err_b, r.src_b)}</td><td>${cell(r.naive, r.err_n)}</td></tr>`;
        }).join('');
        root.innerHTML = `<style>.mdl-card{background:var(--surface);border-radius:14px;padding:12px 14px;border:2px solid transparent;flex:1 1 220px}.mdl-card.on{border-color:var(--green)}.mdl-w{border:0;background:var(--surface);color:var(--text2);border-radius:999px;padding:5px 12px;margin-right:6px;cursor:pointer}.mdl-w.on{background:var(--green);color:#fff}.mdl-t{width:100%;border-collapse:collapse;font-size:12px}.mdl-t th,.mdl-t td{text-align:left;padding:6px 4px;border-bottom:1px solid var(--line)}.mdl-t .best{color:var(--green);font-weight:700}.mdl-t small{display:block}@media (max-width:560px){.mdl-t{table-layout:fixed;font-size:12px}.mdl-t th{font-size:10.5px;font-weight:600;overflow-wrap:anywhere;hyphens:auto}.mdl-t th,.mdl-t td{padding:7px 2px}}</style>`
          + `<div class="chart-card full" style="padding:16px;margin-bottom:12px;"><h3 style="margin:0 0 8px;">Model prognozy zużycia</h3>`
          + `<div style="display:flex;gap:10px;flex-wrap:wrap;" data-role="mdl-cards">`
          + card('classic', 'Klasyczny', 'Średnia z podobnych dni, korekta o temperaturę i poziom ostatnich dni. Działa od pierwszego dnia.', `<div class="ex-note">Dni w historii: ${m.classic_days || 0}</div>`)
          + card('learned', 'Uczący się', 'Regresja na własnej historii: typ dnia, temperatura, zachmurzenie, poziom ostatnich dni i ta sama doba tygodnia; osobny kształt godzinowy. Dni urlopu i anomalie go nie uczą.', notReady)
          + card('mixed', 'Mieszany', 'Ważona średnia obu modeli: lepszy z ostatnich 14 dni ma większy udział' + (m.weight !== undefined ? ' (teraz uczący się: ' + Math.round(m.weight * 100) + '%)' : '') + '.', notReady)
          + `</div>`
          + iv
          + (admin ? '' : '<div class="ex-note">Zmiana modelu: tylko administrator.</div>') + `</div>`
          + `<div class="chart-card full" style="padding:16px;margin-bottom:12px;"><h3 style="margin:0 0 8px;">Porównanie</h3><div style="margin-bottom:10px;">${wb}</div><div class="ex-tiles" data-role="mdl-tiles">${tiles}</div>`
          + `<div style="overflow-x:auto;margin-top:12px;"><table class="mdl-t" data-role="mdl-table"><thead><tr><th>Dzień</th><th>Zużycie</th><th>Klasycz.</th><th>Uczący</th><th>Mieszany</th><th>Tydz. temu</th></tr></thead><tbody>${rows || '<tr><td colspan="6">Brak dni do porównania.</td></tr>'}</tbody></table></div>`
          + `<div class="ex-note">Zielony = bliżej prawdy (klasyczny albo uczący się). Wszystkie wartości w kWh. „retro” = prognoza policzona wstecz z wiedzy sprzed tego dnia (nie była wcześniej wydana). Błąd = (prognoza − rzeczywiste) / rzeczywiste.</div></div>`
          + `<div class="chart-card full" style="padding:16px;margin-bottom:12px;"><button type="button" class="btn" data-mdl="chart" style="padding:10px 14px;">📈 Wykres dzisiejszych godzin — w zakładce Wykresy</button></div>`;
      },
      // wykres „dziś godzina po godzinie” obu modeli (zakładka Wykresy → Prognozy)
      _statsModels() {
        const box = this._el('statsModelsBox'); if (!box || !this._hass) return;
        const st = this._hass.states['sensor.bms_load_forecast'] || this._hass.states[this._eid('sensor', 'load_forecast')];
        const m = st && st.attributes && st.attributes.models;
        const h = (m && m.hourly) || {};
        const key = JSON.stringify([h, !!m]);
        if (box.dataset.key === key) return;
        box.dataset.key = key;
        const series = [['actual', 'var(--text)', 'Rzeczywiste', ''], ['classic', 'var(--blue,#0a84ff)', 'Klasyczny', '4 3'], ['learned', 'var(--green)', 'Uczący się', ''], ['mixed', 'var(--orange)', 'Mieszany', '2 2']];
        let mx = 0.1;
        series.forEach(([k]) => (h[k] || []).forEach((v, i) => { if (v !== null && v !== undefined && (k !== 'actual' || i <= h.hour)) mx = Math.max(mx, v); }));
        const X = (i) => 30 + i * (280 / 23), Y = (v) => 110 - (v / mx) * 100;
        const lines = series.map(([k, col, nm, dash]) => {
          const a = h[k]; if (!a) return '';
          const pts = a.map((v, i) => (v === null || v === undefined || (k === 'actual' && i > h.hour)) ? null : [X(i), Y(v)]).filter(Boolean);
          if (pts.length < 2) return '';
          return `<polyline data-line="${k}" fill="none" stroke="${col}" stroke-width="2" ${dash ? `stroke-dasharray="${dash}"` : ''} points="${pts.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ')}"><title>${nm}</title></polyline>`;
        }).join('');
        if (!lines) { box.innerHTML = '<div class="chart-empty">Porównanie pojawi się, gdy EMS zbierze dość historii dla obu modeli.</div>'; return; }
        const fx = (v) => v.toFixed(mx < 3 ? 1 : 0).replace('.', ',');
        const grid = [0, 0.5, 1].map((p) => `<line x1="30" y1="${Y(mx * p)}" x2="310" y2="${Y(mx * p)}" stroke="var(--line)"/><text x="26" y="${Y(mx * p) + 3}" text-anchor="end" font-size="8" fill="var(--muted)">${fx(mx * p)}</text>`).join('');
        const axis = [0, 6, 12, 18, 23].map((i) => `<text x="${X(i)}" y="121" text-anchor="middle" font-size="8" fill="var(--muted)">${String(i).padStart(2, '0')}:00</text>`).join('');
        const leg = series.map(([k, col, nm]) => `<span><i class="line" style="background:${col};"></i>${nm}</span>`).join('');
        box.innerHTML = `<svg viewBox="0 0 322 124" style="width:100%;max-height:260px;" data-role="mdl-chart" role="img" aria-label="Zużycie domu dziś: rzeczywiste i prognozy modeli, kWh na godzinę">${grid}${axis}${lines}</svg><div class="ex-leg">${leg}</div>`;
      },
    });

    // =====================================================================
    //  PLAN 24 h — przewidywana krzywa SOC z zaplanowanym ładowaniem z sieci i sprzedażą (liczy integracja)
    // =====================================================================
    const exRanges = (flags) => {
      const out = []; let st = -1;
      for (let i = 0; i <= flags.length; i++) {
        const on = i < flags.length && !!flags[i];
        if (on && st < 0) st = i;
        if (!on && st >= 0) { out.push([st, i]); st = -1; }
      }
      return out;
    };
    const exStartHour = (c) => {
      const m = /T(\d\d):/.exec(String(c.start || ''));
      if (m) return parseInt(m[1], 10);
      const d = new Date(c.start); return isNaN(d) ? 0 : d.getHours();
    };

    Object.assign(BmsPanel.prototype, {
      _exPlanData() {
        const s = this._exS();
        const st = this._hass.states[this._eid('sensor', 'plan_curve')];
        if (!st) return { missing: true };
        const a = st.attributes || {};
        let plan = { mode: a.mode, generated_at: a.generated_at, error: a.error, curve: a.curve, proposals: a.proposals, assumptions: a.assumptions, state: st.state };
        const ov = s.planOverride;
        if (ov && ov.generated_at && (!plan.generated_at || String(ov.generated_at) > String(plan.generated_at))) plan = Object.assign({ state: '' }, ov);
        return { plan };
      },

      _exPlan() {
        const box = this._el('exPlanBox');
        if (!box || (!this._tabNeeds('ems') && !this._tabNeeds('stats'))) return;
        const s = this._exS();
        if (!box.dataset.exBound) {
          box.dataset.exBound = '1';
          box.addEventListener('click', (ev) => {
            const b = ev.target && ev.target.closest ? ev.target.closest('[data-ex="plan-refresh"]') : null;
            if (b) this._exPlanRefresh();
          });
        }
        const d = this._exPlanData();
        const msg = (t, bad) => {
          const k = 'msg:' + t; if (s.keys.plan === k) return; s.keys.plan = k;
          box.innerHTML = `<div class="chart-empty"${bad ? ' style="color:var(--red);"' : ''}>${t}</div>`;
        };
        if (d.missing) { msg('Brak sensora planu — zaktualizuj integrację do wersji z planem 24 h i zrestartuj Home Assistant.', true); return; }
        const p = d.plan, c = p.curve;
        if (p.error) { msg('Plan niedostępny: ' + exEsc(p.error), true); return; }
        if (p.state === 'brak' && !c) { msg('Plan jeszcze nie został policzony — pojawi się w ciągu kilku minut po starcie integracji.'); return; }
        if (!c || !Array.isArray(c.soc) || !c.soc.length) { msg('Plan niedostępny — brak danych (SOC, prognoz PV lub zużycia).', true); return; }

        const key = JSON.stringify([p.generated_at, p.mode, Math.round(box.clientWidth), TC('text'), c.soc.length, c.start]);
        const cv0 = box.querySelector('canvas');
        if (s.keys.plan === key && cv0) { if (s.hover == null) return; }
        else {
          s.keys.plan = key; s.hover = null;
          box.innerHTML = this._exPlanHtml(p, c);
          const cv = box.querySelector('canvas');
          const move = (ev) => {
            const r = cv.getBoundingClientRect(); const n = c.soc.length;
            const padL = this._exPlanPad().l, padR = this._exPlanPad().r;
            const x = ev.clientX - r.left;
            const i = Math.floor((x - padL) / Math.max(1, (r.width - padL - padR) / n));
            s.hover = (i >= 0 && i < n) ? i : null;
            this._exPlanPaint(box, c);
          };
          cv.addEventListener('pointermove', move);
          cv.addEventListener('pointerdown', move);
          cv.addEventListener('pointerleave', () => { s.hover = null; this._exPlanPaint(box, c); });
        }
        this._exPlanPaint(box, c);
      },

      _exPlanPad() { return { l: 34, r: 8, t: 10 }; },

      _exPlanHtml(p, c) {
        const n = c.soc.length, h0 = exStartHour(c);
        const hm = (i) => exHH(h0 + i) + ':00';
        const gen = p.generated_at ? new Date(p.generated_at) : null;
        const genTxt = gen && !isNaN(gen) ? gen.toLocaleTimeString('pl-PL', { hour: '2-digit', minute: '2-digit' }) : '—';
        const chips = [`<span class="ex-chip">Policzono ${exEsc(genTxt)}</span>`, `<span class="ex-chip">SOC teraz ${exFmt(c.soc_now, 0, '%')}</span>`];
        if (p.mode === 'vacation') chips.push('<span class="ex-chip">🏖 tryb urlopowy</span>');

        const soc = c.soc.map(Number), fl = (c.floor || []).map(Number);
        let mi = 0; soc.forEach((v, i) => { if (v < soc[mi]) mi = i; });
        const lines = [];
        const as = p.assumptions;
        if (as && typeof as === 'object') {
          const kwh = (v) => (exNum(v) === null ? '?' : exFmt(v, 1)) + ' kWh';
          const pvSrc = as.pv_source ? ` (${exEsc(as.pv_source)})` : '';
          const parts = [`zużycie do północy ~<b>${kwh(as.load_rest_today_kwh)}</b> (${/^tempo dnia/.test(String(as.load_today_source || '')) ? 'z dzisiejszego zużycia' : 'z profilu'})`];
          if (as.load_live && exNum(as.load_live.live_kw) !== null) parts.push(`teraz dom bierze <b>${exFmt(as.load_live.live_kw, 1)} kW</b> (oczekiwano ${exFmt(as.load_live.expected_kw, 1)}) — najbliższe godziny skorygowane`);
          if (exNum(as.load_tomorrow_kwh) !== null) parts.push(`jutro <b>${kwh(as.load_tomorrow_kwh)}</b>`);
          if (exNum(as.pv_tomorrow_kwh) !== null) parts.push(`PV jutro <b>${kwh(as.pv_tomorrow_kwh)}</b>${pvSrc}`);
          const pf = exNum(as.pv_factor);
          if (pf !== null && Math.abs(pf - 1) > 0.004) parts.push(`prognoza PV × <b>${exFmt(pf, 2)}</b> (korekta z historii)`);
          if (exNum(as.wear_cost) > 0) parts.push(`zużycie baterii <b>${exFmt(as.wear_cost, 2)} zł/kWh</b>`);
          lines.push(`<div>📋 Plan zakłada: ${parts.join(' · ')}.</div>`);
          if (as.price_warning) lines.push(`<div style="color:var(--red);">⚠ ${exEsc(as.price_warning)}</div>`);
          const pcs = as.plan_cost;
          if (pcs && exNum(pcs.saving) !== null) {
            const sv = exNum(pcs.saving);
            lines.push(`<div>💵 Szacunek na ${exFmt(pcs.hours, 0)} h: z planem <b>${exFmt(pcs.cost_plan, 2)} zł</b>, bez planu <b>${exFmt(pcs.cost_base, 2)} zł</b> — ${sv >= 0.01 ? `plan oszczędza ok. <b>${exFmt(sv, 2)} zł</b>` : 'plan nie zmienia kosztu'} (z wyceną energii zostającej w baterii; SOC na końcu ${exFmt(pcs.end_soc_plan, 0, '%')} wobec ${exFmt(pcs.end_soc_base, 0, '%')} bez planu).</div>`);
          }
          const ic = as.inverter_cmp;
          if (ic && ic.available) {
            const sv = exNum(ic.saving);
            lines.push(`<div>🔌 Plan a obecne ustawienia falownika (${exFmt(ic.hours, 0)} h): z planem <b>${exFmt(ic.cost_plan, 2)} zł</b>, przy programach z falownika <b>${exFmt(ic.cost_inv, 2)} zł</b> — ${sv !== null && sv >= 0.01 ? `plan jest lepszy o ok. <b>${exFmt(sv, 2)} zł</b>` : (sv !== null && sv <= -0.01 ? `<span style="color:var(--red);">obecne ustawienia wychodzą taniej o ok. ${exFmt(-sv, 2)} zł</span>` : 'bez różnicy (plan prawdopodobnie już jest zastosowany)')}. Falownik liczony bez sprzedaży z baterii; SOC na końcu: plan ${exFmt(ic.end_soc_plan, 0, '%')}, falownik ${exFmt(ic.end_soc_inv, 0, '%')}.</div>`);
          } else if (ic && ic.reason) {
            lines.push(`<div style="color:var(--muted);">🔌 ${exEsc(ic.reason)}</div>`);
          }
          const lcn = as.load_caution;
          if (lcn && exNum(lcn.q) !== null && exNum(lcn.mult) > 1.001) {
            lines.push(`<div>🛡 Ostrożność zużycia z cen: kwantyl <b>${exFmt(Number(lcn.q) * 100, 0)}%</b> (szczyt ${exFmt(lcn.price_hi, 2)} zł, noc ${exFmt(lcn.price_lo, 2)} zł), zużycie × <b>${exFmt(lcn.mult, 2)}</b> = +${exFmt(lcn.extra_kwh, 1)} kWh jutro — ${lcn.applied ? 'plan to uwzględnia' : 'tylko podgląd, przełącznik „Ostrożność zużycia z cen” jest wyłączony'}.</div>`);
          }
          const scn = as.scenarios;
          if (scn && scn.weak && scn.good) {
            const w = scn.weak, g = scn.good;
            const wtxt = w.hits_floor && !as.base_hits_floor
              ? `<span style="color:var(--red);">⚠ przy słabym PV (×${exFmt(w.k, 1)}) SOC spadnie do <b>${exFmt(w.min_soc, 0, '%')}</b> o ${String(Number(w.min_hour) || 0).padStart(2, '0')}:00 — do progu falownika</span>`
              : `przy słabym PV (×${exFmt(w.k, 1)}) najniższy SOC <b>${exFmt(w.min_soc, 0, '%')}</b> o ${String(Number(w.min_hour) || 0).padStart(2, '0')}:00`;
            lines.push(`<div>🌥 Scenariusze: ${wtxt} · przy dobrym PV (×${exFmt(g.k, 1)}) na końcu <b>${exFmt(g.end_soc, 0, '%')}</b>.</div>`);
          }
          if (as.hold_reason) lines.push(`<div>⏸ ${exEsc(as.hold_reason)}</div>`);
          const acc = (this._hass.states[this._eid('sensor', 'monitor_status')] || {}).attributes;
          const ac = acc && acc.accuracy;
          const accTxt = (st, what) => {
            if (!st || exNum(st.mae_pct) === null) return null;
            const b = exNum(st.bias_pct);
            return `${what} ±<b>${exFmt(st.mae_pct, 0)}%</b>${b !== null && Math.abs(b) >= 3 ? ` (zwykle ${b > 0 ? 'zawyżona' : 'zaniżona'} o ${exFmt(Math.abs(b), 0)}%)` : ''}`;
          };
          const accParts = ac ? [accTxt(ac.load, 'zużycie'), accTxt(ac.pv, 'PV')].filter(Boolean) : [];
          if (accParts.length) lines.push(`<div>🎯 Trafność prognoz (ostatnie dni: ${exFmt(Math.max((ac.load || {}).n || 0, (ac.pv || {}).n || 0), 0)}): ${accParts.join(' · ')}.</div>`);
          if (!as.pv_hourly_tomorrow) lines.push(`<div style="color:var(--red);">⚠ Brak godzinowej prognozy PV na jutro — plan liczy tak, jakby jutro nie było słońca. Wskaż encję prognozy Solcast albo Forecast.Solar w konfiguracji.</div>`);
        }
        const lowTxt = `Najniższy SOC w planie: <b>${exFmt(soc[mi], 0, '%')}</b> o ${hm(mi + 1)}`;
        const nearFloor = fl[mi] > 0 && soc[mi] <= fl[mi] + 2;
        lines.push(`<div>${nearFloor ? '⚠ ' : ''}${lowTxt}${nearFloor ? ` — blisko progu odcięcia falownika (${exFmt(fl[mi], 0, '%')}): bateria przestaje zasilać dom, falownik pobiera prąd z sieci.` : ` (próg falownika ${exFmt(fl[mi], 0, '%')}).`}</div>`);
        const gr = exRanges(c.grid || []);
        if (gr.length) {
          lines.push('<div>🔌 Ładowanie z sieci: ' + gr.map((r) => {
            const tg = (c.target || []).slice(r[0], r[1]).map(Number).filter((x) => isFinite(x) && x > 0);
            return `<b>${hm(r[0])}–${hm(r[1])}</b>${tg.length ? ` (do ${Math.round(Math.max(...tg))}%)` : ''}`;
          }).join(', ') + '</div>');
        } else lines.push('<div>🔌 Ładowanie z sieci: <b>nie jest potrzebne</b> w tym horyzoncie.</div>');
        const sr = exRanges(c.sale || []);
        if (sr.length) lines.push('<div>💰 Sprzedaż z baterii: ' + sr.map((r) => {
          const w = ((as && as.sale_windows) || []).find((x) => `${String(x.start).padStart(2, '0')}:00` === hm(r[0]) && exNum(x.power_w) > 0);
          return `<b>${hm(r[0])}–${hm(r[1])}</b>${w ? ` (moc obniżona do ${exFmt(exNum(w.power_w) / 1000, 1)} kW — sprzedaję tylko zapas energii)` : ''}`;
        }).join(', ') + '</div>');
        else {
          // przyczyna z planera (zestaw 1 i 2 mogą mieć różne); bez niej — stary, ogólny opis
          const why = ['bateria_sprzedaz_start', 'bateria_sprzedaz_start_2'].map((k) => (p.proposals || {})[k])
            .filter((x) => x && x.skip && x.reason).map((x) => String(x.reason).replace(/^Pomiń\s*[—-]\s*/, '').trim());
          const uniq = why.filter((x, i) => why.indexOf(x) === i);
          lines.push(uniq.length
            ? `<div>💰 Sprzedaż z baterii: <b>nie planuję</b> — ${uniq.map((x) => exEsc(x.charAt(0).toLowerCase() + x.slice(1))).join('<br>oraz ')}</div>`
            : '<div>💰 Sprzedaż z baterii: <b>brak opłacalnych godzin</b> (lub brak pełnych cen RCE).</div>');
        }
        const sell = (c.sell || []).map(exNum);
        const buy = (c.buy || []).map(exNum);
        if (sell.some((v) => v !== null)) {
          let bi = -1; sell.forEach((v, i) => { if (v !== null && (bi < 0 || v > sell[bi])) bi = i; });
          lines.push(`<div>📈 Najwyższa cena sprzedaży: <b>${exFmt(sell[bi], 2)} zł/kWh</b> o ${hm(bi)}.</div>`);
        } else lines.push('<div>📈 Brak cen RCE w horyzoncie planu — sprzedaż nie jest planowana.</div>');
        if (buy.some((v) => v !== null)) {
          let ci = -1; buy.forEach((v, i) => { if (v !== null && (ci < 0 || v < buy[ci])) ci = i; });
          lines.push(`<div>🛒 Najtańszy zakup: <b>${exFmt(buy[ci], 2)} zł/kWh</b> o ${hm(ci)}.</div>`);
        }

        const props = Object.keys(p.proposals || {}).map((k) => p.proposals[k]).filter((x) => x && !x.skip && x.proposed != null && String(x.proposed) !== String(x.current));
        const propHtml = props.length
          ? `<div class="ex-note" style="margin-top:12px;">Zmiany w harmonogramie, które plan zakłada:</div>` + props.map((x) => `<div class="ex-prop"><span>${exEsc(x.label || '')}</span><span>${exEsc(x.current || '—')} → <b>${exEsc(x.proposed)}</b></span></div>`).join('')
          : '<div class="ex-note" style="margin-top:12px;">Obecny harmonogram jest zgodny z planem — nie trzeba niczego zmieniać.</div>';
        return `
          <div class="ex-sum">${chips.join('')}</div>
          <div class="ex-plan"><canvas id="exPlanCv" role="img" aria-label="Wykres planu SOC na najbliższe ${n} godzin"></canvas><div class="ex-tip" id="exPlanTip" hidden></div></div>
          <div class="ex-leg">
            <span><i class="line" style="background:#0a84ff;"></i>SOC (plan)</span>
            <span><i class="dash"></i>próg odcięcia falownika</span>
            <span><i style="background:rgba(10,132,255,.35);"></i>ładowanie z sieci</span>
            <span><i style="background:rgba(48,209,88,.4);"></i>sprzedaż z baterii</span>
            <span><i style="background:rgba(255,159,10,.28);"></i>szczyt taryfy</span>
          </div>
          <div class="ex-lines">${lines.join('')}</div>
          ${propHtml}
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:12px;">
            <button type="button" class="btn" data-ex="plan-refresh" style="padding:8px 14px;flex-direction:row;gap:8px;"><span>🔄</span><span class="label">Przelicz teraz</span></button>
            <span id="exPlanMsg" style="font-size:11px;color:var(--muted);"></span>
          </div>
          <div class="ex-note">To prognoza, nie gwarancja: opiera się na prognozie PV, historii zużycia, cenach RCE i taryfie. Pasek pod wykresem pokazuje ceny kupna (górny) i sprzedaży (dolny) dla każdej godziny; dotknij wykresu, aby zobaczyć szczegóły.</div>`;
      },

      async _exPlanRefresh() {
        const msg = this._el('exPlanMsg'); const s = this._exS();
        if (s.planBusy) return;
        s.planBusy = true;
        if (msg) msg.textContent = 'Liczę…';
        try {
          const res = exResp(await exCall(this, 'get_plan', { force: true }));
          const plan = res && res.plan;
          if (plan && (plan.curve || plan.error)) { s.planOverride = plan; s.keys.plan = null; this._exPlan(); const m2 = this._el('exPlanMsg'); if (m2) m2.textContent = 'Plan przeliczony.'; }
          else if (msg) msg.textContent = 'Nie udało się przeliczyć planu (brak danych).';
        } catch (e) { if (msg) msg.textContent = 'Błąd: ' + exErr(e); }
        finally { s.planBusy = false; }
      },

      _exPlanPaint(box, c) {
        const cv = box.querySelector('#exPlanCv'); if (!cv) return;
        const s = this._exS();
        const dpr = window.devicePixelRatio || 1;
        const w = cv.clientWidth || 360, h = cv.clientHeight || 250;
        this._watchCanvas(cv, () => this._exPlanPaint(box, c));
        if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
        const ctx = cv.getContext('2d');
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, w, h);
        const n = c.soc.length, h0 = exStartHour(c);
        const pad = this._exPlanPad();
        const stripH = 11, labH = 16, gap = 5;
        const plotL = pad.l, plotR = w - pad.r, plotT = pad.t;
        const plotB = h - labH - 2 * stripH - gap - 8;
        const plotW = plotR - plotL, plotH = plotB - plotT;
        const cw = plotW / n;
        const xAt = (i) => plotL + i * cw;
        const yAt = (v) => plotT + (1 - Math.max(0, Math.min(100, v)) / 100) * plotH;
        const FONT = '-apple-system, "Segoe UI", sans-serif';

        // tło kolumn: szczyt taryfy, ładowanie z sieci, sprzedaż
        for (let i = 0; i < n; i++) {
          if (c.peak && c.peak[i]) { ctx.fillStyle = 'rgba(255,159,10,0.10)'; ctx.fillRect(xAt(i), plotT, cw, plotH); }
          if (c.grid && c.grid[i]) { ctx.fillStyle = 'rgba(10,132,255,0.22)'; ctx.fillRect(xAt(i), plotT, cw, plotH); }
          if (c.sale && c.sale[i]) { ctx.fillStyle = 'rgba(48,209,88,0.26)'; ctx.fillRect(xAt(i), plotT, cw, plotH); }
        }
        // siatka i oś SOC
        ctx.lineWidth = 1; ctx.font = '10px ' + FONT; ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
        for (let g = 0; g <= 4; g++) {
          const v = g * 25, y = yAt(v);
          ctx.strokeStyle = TC('grid'); ctx.beginPath(); ctx.moveTo(plotL, y); ctx.lineTo(plotR, y); ctx.stroke();
          ctx.fillStyle = TC('muted'); ctx.fillText(v + '%', plotL - 5, y);
        }
        // granica doby
        for (let i = 0; i < n; i++) {
          if ((h0 + i) % 24 === 0 && i > 0) {
            ctx.strokeStyle = TC('line'); ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(xAt(i), plotT); ctx.lineTo(xAt(i), plotB + labH - 4); ctx.stroke(); ctx.setLineDash([]);
            ctx.fillStyle = TC('muted'); ctx.textAlign = 'left'; ctx.textBaseline = 'top'; ctx.fillText('jutro', xAt(i) + 3, plotT + 2);
          }
        }
        // próg odcięcia falownika (schodkowo)
        const fl = (c.floor || []).map(Number);
        if (fl.length) {
          ctx.strokeStyle = '#ff453a'; ctx.lineWidth = 1.5; ctx.setLineDash([5, 4]); ctx.beginPath();
          for (let i = 0; i < n; i++) { const y = yAt(isFinite(fl[i]) ? fl[i] : 0); if (i === 0) ctx.moveTo(xAt(i), y); else ctx.lineTo(xAt(i), y); ctx.lineTo(xAt(i + 1), y); }
          ctx.stroke(); ctx.setLineDash([]);
        }
        // krzywa SOC: punkt 0 = teraz (początek pierwszej godziny planu), potem SOC na koniec każdej godziny
        const pts = [[xAt(0), yAt(Number(c.soc_now))]];
        for (let i = 0; i < n; i++) pts.push([xAt(i + 1), yAt(Number(c.soc[i]))]);
        const grad = ctx.createLinearGradient(0, plotT, 0, plotB);
        grad.addColorStop(0, 'rgba(10,132,255,0.30)'); grad.addColorStop(1, 'rgba(10,132,255,0.02)');
        ctx.beginPath(); ctx.moveTo(pts[0][0], plotB); pts.forEach((q) => ctx.lineTo(q[0], q[1])); ctx.lineTo(pts[pts.length - 1][0], plotB); ctx.closePath(); ctx.fillStyle = grad; ctx.fill();
        ctx.beginPath(); pts.forEach((q, i) => { if (i === 0) ctx.moveTo(q[0], q[1]); else ctx.lineTo(q[0], q[1]); });
        ctx.strokeStyle = '#0a84ff'; ctx.lineWidth = 2.5; ctx.lineJoin = 'round'; ctx.stroke();
        // najniższy punkt
        let mi = 0; for (let i = 1; i < n; i++) if (Number(c.soc[i]) < Number(c.soc[mi])) mi = i;
        const mp = pts[mi + 1];
        ctx.fillStyle = '#0a84ff'; ctx.beginPath(); ctx.arc(mp[0], mp[1], 3.5, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = TC('text2'); ctx.font = 'bold 10px ' + FONT; ctx.textAlign = mp[0] > plotR - 30 ? 'right' : 'center'; ctx.textBaseline = 'top';
        ctx.fillText(Math.round(Number(c.soc[mi])) + '%', mp[0], Math.min(plotB - 11, mp[1] + 5));

        // etykiety godzin
        const step = cw >= 24 ? 1 : (cw >= 12 ? 2 : 3);
        ctx.fillStyle = TC('muted'); ctx.font = '10px ' + FONT; ctx.textAlign = 'center'; ctx.textBaseline = 'top';
        for (let i = 0; i < n; i += step) ctx.fillText(exHH(h0 + i), xAt(i) + cw / 2, plotB + 4);

        // paski cen: kupno (górny), sprzedaż (dolny)
        const buy = (c.buy || []).map(exNum), sell = (c.sell || []).map(exNum);
        const maxBuy = Math.max(0.01, ...buy.filter((v) => v !== null)), maxSell = Math.max(0.01, ...sell.filter((v) => v !== null && v > 0));
        const y1 = plotB + labH, y2 = y1 + stripH + 2;
        ctx.font = '9px ' + FONT; ctx.textAlign = 'right'; ctx.textBaseline = 'middle'; ctx.fillStyle = TC('muted');
        ctx.fillText('kup.', plotL - 5, y1 + stripH / 2); ctx.fillText('sprz.', plotL - 5, y2 + stripH / 2);
        for (let i = 0; i < n; i++) {
          const b = buy[i], sv = sell[i];
          ctx.fillStyle = b === null ? 'rgba(128,128,128,0.15)' : `rgba(255,159,10,${(0.18 + 0.72 * Math.min(1, b / maxBuy)).toFixed(2)})`;
          ctx.fillRect(xAt(i) + 0.5, y1, Math.max(1, cw - 1), stripH);
          ctx.fillStyle = sv === null ? 'rgba(128,128,128,0.15)' : (sv < 0 ? 'rgba(255,69,58,0.85)' : `rgba(48,209,88,${(0.18 + 0.72 * Math.min(1, sv / maxSell)).toFixed(2)})`);
          ctx.fillRect(xAt(i) + 0.5, y2, Math.max(1, cw - 1), stripH);
        }

        // podświetlenie i podpowiedź
        const tip = box.querySelector('#exPlanTip');
        const hv = s.hover;
        if (hv != null && hv >= 0 && hv < n) {
          ctx.strokeStyle = TC('text2'); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(xAt(hv) + cw / 2, plotT); ctx.lineTo(xAt(hv) + cw / 2, y2 + stripH); ctx.stroke();
          const q = pts[hv + 1]; ctx.fillStyle = '#fff'; ctx.strokeStyle = '#0a84ff'; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(q[0], q[1], 4, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
          if (tip) {
            const flags = [];
            if (c.grid && c.grid[hv]) { const t = exNum((c.target || [])[hv]); flags.push('🔌 ładowanie z sieci' + (t ? ` do ${Math.round(t)}%` : '')); }
            if (c.sale && c.sale[hv]) flags.push('💰 sprzedaż z baterii');
            if (c.peak && c.peak[hv]) flags.push('szczyt taryfy');
            tip.innerHTML = `<b>${exHH(h0 + hv)}:00–${exHH(h0 + hv + 1)}:00</b><br>SOC na koniec: <b>${exFmt(c.soc[hv], 0, '%')}</b> (próg ${exFmt(fl[hv], 0, '%')})<br>PV ${exFmt((c.pv || [])[hv], 1)} kWh · dom ${exFmt((c.load || [])[hv], 1)} kWh<br>kupno ${exFmt(buy[hv], 2)} · sprzedaż ${exFmt(sell[hv], 2)} zł/kWh${flags.length ? '<br>' + flags.join(' · ') : ''}`;
            tip.hidden = false;
            const tw = tip.offsetWidth || 160;
            let left = xAt(hv) + cw / 2 + 10; if (left + tw > w - 2) left = xAt(hv) + cw / 2 - tw - 10; if (left < 2) left = 2;
            tip.style.left = left + 'px'; tip.style.top = (plotT + 4) + 'px';
          }
        } else if (tip) tip.hidden = true;
      },
    });

    // =====================================================================
    //  RAPORT MIESIĘCZNY (Rachunek za prąd) i ZDROWIE BATERII (Analizy i narzędzia)
    // =====================================================================
    const exPct = (v, d) => { const n = exNum(v); return n === null ? '—' : n.toFixed(d == null ? 0 : d).replace('.', ',') + '%'; };
    const exTile = (l, v, s) => `<div class="ex-tile"><div class="l">${l}</div><div class="v">${v}</div>${s ? `<div class="s">${s}</div>` : ''}</div>`;
    const EX_MONTHS = ['styczeń', 'luty', 'marzec', 'kwiecień', 'maj', 'czerwiec', 'lipiec', 'sierpień', 'wrzesień', 'październik', 'listopad', 'grudzień'];
    const exMonthTitle = (y, m) => { const n = EX_MONTHS[m - 1] || ''; return n ? n.charAt(0).toUpperCase() + n.slice(1) + ' ' + y : '…'; };
    const exMonthShift = (year, month, delta) => { const t = year * 12 + (month - 1) + delta; return [Math.floor(t / 12), (t % 12) + 1]; };

    Object.assign(BmsPanel.prototype, {
      _exReport() {
        const box = this._el('exReportBox'); if (!box) return;
        const s = this._exS(), r = s.rep;
        if (!box.dataset.exBound) {
          box.dataset.exBound = '1';
          box.addEventListener('click', (ev) => {
            const b = ev.target && ev.target.closest ? ev.target.closest('[data-ex]') : null;
            if (!b) return;
            const a = b.dataset.ex;
            if (a === 'rep-prev' || a === 'rep-next' || a === 'rep-now') this._exRepGo(a);
            if (a === 'rep-chart') this._statsMonth(b.dataset.ym);
          });
        }
        const st = this._hass.states[this._eid('sensor', 'monthly_report')];
        const cur = st && st.attributes && st.attributes.year ? st.attributes : null;
        const rep = r.year == null ? cur : r.data;
        const key = JSON.stringify([r.year, r.month, r.loading, r.err, rep ? [rep.year, rep.month, rep.net, rep.days_with_data, rep.export_kwh, rep.import_kwh, rep.pv_kwh, rep.saving_estimate] : null, TC('text')]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        if (!rep && !r.loading && !r.err) {
          box.innerHTML = st ? '<div class="chart-empty">Raport jeszcze się nie policzył — pojawi się po kilku minutach pracy integracji.</div>'
            : '<div class="chart-empty" style="color:var(--red);">Brak sensora raportu — zaktualizuj integrację i zrestartuj Home Assistant.</div>';
          return;
        }
        const isCur = r.year == null;
        const title = rep ? rep.title : (r.year != null ? exMonthTitle(r.year, r.month) : '…');
        const nav = `<div class="ex-nav">
          <button type="button" class="btn" data-ex="rep-prev" style="padding:6px 12px;" ${r.loading ? 'disabled' : ''} aria-label="Poprzedni miesiąc">◀</button>
          <div style="text-align:center;"><b>${exEsc(title)}</b>${rep ? `<div class="ex-note" style="margin:2px 0 0;">${rep.complete ? 'pełny miesiąc' : `dane z ${rep.days_with_data} z ${rep.days_in_month} dni`}${isCur ? ' · bieżący' : ''}</div>` : ''}</div>
          <button type="button" class="btn" data-ex="rep-next" style="padding:6px 12px;" ${r.loading || isCur ? 'disabled' : ''} aria-label="Następny miesiąc">▶</button></div>`;
        if (r.loading || !rep) { box.innerHTML = nav + `<div class="chart-empty">${r.err ? 'Błąd: ' + exEsc(r.err) : 'Ładowanie raportu…'}</div>`; return; }
        if (r.err) { box.innerHTML = nav + `<div class="chart-empty" style="color:var(--red);">Błąd: ${exEsc(r.err)}</div>`; return; }
        if (!rep.days_with_data) { box.innerHTML = nav + '<div class="chart-empty">Brak danych za ten miesiąc — bilans liczy się od chwili uruchomienia integracji.</div>'; return; }
        const col = (v) => (exNum(v) === null ? 'inherit' : (Number(v) >= 0 ? 'var(--green)' : 'var(--red)'));
        const tiles = [
          exTile('Bilans z siecią', `<span style="color:${col(rep.net)}">${exMoney(rep.net)}</span>`, `sprzedaż − zakup`),
          exTile('Sprzedaż do sieci', exMoney(rep.revenue).replace(/^\+/, ''), `${exFmt(rep.export_kwh, 1)} kWh · śr. ${exFmt(rep.avg_sell_price, 2)} zł/kWh`),
          exTile('Zakup z sieci', exMoney(rep.cost).replace(/^\+/, ''), `${exFmt(rep.import_kwh, 1)} kWh · śr. ${exFmt(rep.avg_buy_price, 2)} zł/kWh`),
        ];
        if (rep.pv_kwh != null) tiles.push(exTile('Produkcja PV', exFmt(rep.pv_kwh, 0, ' kWh'), rep.self_consumption_pct != null ? `autokonsumpcja ${exPct(rep.self_consumption_pct)}` : ''));
        if (rep.load_kwh != null) tiles.push(exTile('Zużycie domu', exFmt(rep.load_kwh, 0, ' kWh'), rep.self_sufficiency_pct != null ? `samowystarczalność ${exPct(rep.self_sufficiency_pct)}` : ''));
        if (rep.battery_charge_kwh != null) tiles.push(exTile('Bateria', `${exFmt(rep.battery_charge_kwh, 0)} / ${exFmt(rep.battery_discharge_kwh, 0)} kWh`, `ładowanie / rozładowanie${rep.cycle_efficiency_pct != null ? ` · sprawność ${exPct(rep.cycle_efficiency_pct, 0)}` : ''}`));
        if (rep.saving_estimate != null) tiles.push(exTile('Oszczędność (szacunek)', `<span style="color:${col(rep.saving_estimate)}">${exMoney(rep.saving_estimate).replace(/^\+/, '')}</span>`, 'orientacyjnie, względem braku PV i baterii'));
        const days = Array.isArray(rep.days) ? rep.days : [];
        const ym = `${rep.year}-${String(rep.month).padStart(2, '0')}`;
        const bars = days.length > 1 ? `<button type="button" class="btn" data-ex="rep-chart" data-ym="${ym}" style="margin:6px 0;padding:10px 14px;">📈 Wykres miesiąca — w zakładce Wykresy</button>` : '';
        const best = rep.best_day ? `<div>🏆 Najlepszy dzień: <b>${exEsc(rep.best_day.date)}</b> (${exEsc(exMoney(rep.best_day.net))})</div>` : '';
        const worst = rep.worst_day && rep.days_with_data > 1 ? `<div>📉 Najsłabszy dzień: <b>${exEsc(rep.worst_day.date)}</b> (${exEsc(exMoney(rep.worst_day.net))})</div>` : '';
        const neg = Number(rep.neg_export_kwh) > 0.05 ? `<div>⚠ Energia oddana przy ujemnej cenie RCE: <b>${exFmt(rep.neg_export_kwh, 1)} kWh</b></div>` : '';
        box.innerHTML = nav + `<div class="ex-tiles">${tiles.join('')}</div>${bars}
          <div class="ex-lines">${best}${worst}${neg}</div>
          <div class="ex-note">Bilans liczony jest z mocy sieci i cen chwilowych (jak bilans w zakładce Zysk), więc może się różnić od rachunku. „Oszczędność” to szacunek: koszt zużytej energii po średniej cenie zakupu z tego miesiąca minus faktyczny bilans — bez opłat stałych.</div>`;
      },

      async _exRepGo(action) {
        const s = this._exS(), r = s.rep;
        if (r.loading) return;
        const st = this._hass.states[this._eid('sensor', 'monthly_report')];
        const cur = st && st.attributes && st.attributes.year ? st.attributes : null;
        const y0 = r.year != null ? r.year : ((cur && cur.year) || new Date().getFullYear());
        const m0 = r.year != null ? r.month : ((cur && cur.month) || (new Date().getMonth() + 1));
        if (action === 'rep-now') { r.year = null; r.month = null; r.data = null; r.err = ''; this._exLog(); return; }
        const [y, m] = exMonthShift(y0, m0, action === 'rep-prev' ? -1 : 1);
        const today = new Date();
        if (y > today.getFullYear() || (y === today.getFullYear() && m >= today.getMonth() + 1)) { r.year = null; r.month = null; r.data = null; r.err = ''; this._exLog(); return; }
        if (y < today.getFullYear() - 3) return;
        r.loading = true; r.err = ''; r.year = y; r.month = m; r.data = null; this._exLog();
        try {
          const res = exResp(await exCall(this, 'monthly_report', { year: y, month: m }));
          if (r.year === y && r.month === m) r.data = res && res.year ? res : null;
          if (r.year === y && r.month === m && !r.data) r.err = 'nieprawidłowa odpowiedź integracji';
        } catch (e) { r.err = exErr(e); }
        finally { r.loading = false; }
        this._exLog();
      },

      // Gwarancja baterii: kafelki odświeżają się z sensora, formularz tylko po zmianie zapisanych warunków (nie kasuje wpisywanego).
      _exWarranty() {
        const box = this._el('exWarrBox'); if (!box) return;
        const st = this._hass.states[this._eid('sensor', 'battery_health')];
        const ex = this._exS(), s = ex.warr || (ex.warr = { saved: null, seen: '', msg: '', busy: false });
        const attr = st && st.attributes && st.attributes.warranty;
        if (!attr) { box.innerHTML = ''; return; }
        const raw = JSON.stringify(attr);
        if (s.saved && raw !== s.seen) s.saved = null;           // sensor dogonił zapis
        s.seen = raw;
        const w = s.saved || attr, admin = this._dgIsAdmin();
        if (!box.firstElementChild) box.innerHTML = '<div style="font-weight:600;margin-top:14px;">🛡 Gwarancja baterii</div><div data-wp="stats"></div><div data-wp="form"></div>';
        const stats = box.querySelector('[data-wp="stats"]'), form = box.querySelector('[data-wp="form"]');
        const statsKey = JSON.stringify([w, TC('text')]);
        if (stats.dataset.key !== statsKey) { stats.dataset.key = statsKey; stats.innerHTML = this._exWarrStats(w); }
        const formKey = JSON.stringify([w.cfg, w.set, admin, s.msg, s.busy]);
        const typing = form.contains(this.shadowRoot.activeElement) && this.shadowRoot.activeElement.tagName === 'INPUT';
        if (form.dataset.key === formKey || (typing && !s.msg && !s.busy)) return;
        const open = form.querySelector('details') && form.querySelector('details').open;
        const kept = {}; form.querySelectorAll('[data-wf]').forEach((i) => { if (i.tagName === 'INPUT' && i.dataset.dirty) kept[i.dataset.wf] = i.value; });
        form.dataset.key = formKey;
        if (!admin) { form.innerHTML = ''; return; }
        const c = w.cfg || {};
        const field = (k, label, type, value, extra) => `<label>${label}<input data-wf="${k}" type="${type}" value="${exEsc(kept[k] !== undefined ? kept[k] : value)}" ${extra || ''}></label>`;
        form.innerHTML = `<details${open ? ' open' : ''}><summary>Warunki gwarancji</summary>
          <div class="ex-note">Przepisz z karty gwarancyjnej. 0 = gwarancja nie ma takiego warunku.</div>
          <div class="wf">${field('since', 'Data uruchomienia', 'date', c.since || '')}${field('years', 'Lata', 'number', c.years || 0, 'min="0" max="40" step="0.5"')}${field('cycles', 'Cykle', 'number', c.cycles || 0, 'min="0" max="100000" step="100"')}${field('mwh', 'Energia (MWh)', 'number', c.mwh || 0, 'min="0" max="10000" step="0.1"')}
          <button type="button" class="btn" style="padding:7px 14px;" data-wf="save"${s.busy ? ' disabled' : ''}>Zapisz</button></div>${s.msg ? `<div class="ex-note">${exEsc(s.msg)}</div>` : ''}</details>`;
        form.querySelectorAll('input').forEach((i) => i.addEventListener('input', () => { i.dataset.dirty = '1'; }));
        form.querySelector('[data-wf="save"]').addEventListener('click', async () => {
          const val = (k) => form.querySelector(`[data-wf="${k}"]`).value;
          const num = (k) => Number(String(val(k)).replace(',', '.')) || 0;
          const data = { since: val('since'), years: num('years'), cycles: Math.round(num('cycles')), mwh: num('mwh') };
          s.busy = true; s.msg = ''; this._exWarranty();
          try {
            const res = exResp(await exCall(this, 'warranty_set', data));
            if (res && res.cfg) s.saved = res;
            s.msg = 'Zapisano.';
            form.querySelectorAll('input').forEach((i) => { delete i.dataset.dirty; });
          } catch (e) { s.msg = 'Błąd: ' + exErr(e); }
          s.busy = false; this._exWarranty();
        });
      },

      _exWarrStats(w) {
        const NAMES = { years: 'czas', cycles: 'cykle', mwh: 'energia' };
        const month = (iso) => { const m = /^(\d{4})-(\d\d)/.exec(String(iso || '')); return m ? `${m[2]}.${m[1]}` : ''; };
        const plural = (n, one, few, many) => (n === 1 ? one : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? few : many));
        const span = (years) => {
          const months = Math.round(years * 12), y = Math.floor(months / 12), m = months % 12;
          return [y ? `${y} ${plural(y, 'rok', 'lata', 'lat')}` : '', m || !y ? `${m} mies.` : ''].filter(Boolean).join(' ');
        };
        const used = exNum(w.used_cycles), kwh = exNum(w.used_kwh);
        const from = w.source === 'falownik' ? 'wg licznika falownika' : (w.from ? `co najmniej — liczone od ${exEsc(exDay(w.from))}.${exEsc(String(w.from).slice(0, 4))}` : 'brak licznika energii baterii');
        const tiles = [exTile('Zużyte cykle', used === null ? '—' : String(Math.round(used)), from),
          exTile('Energia oddana', kwh === null ? '—' : exFmt(kwh / 1000, 1, ' MWh'), from)];
        (w.limits || []).forEach((l) => {
          const left = exNum(l.left_years), end = month(l.ends);
          if (l.id === 'years') tiles.push(exTile('Czas', left === null ? '—' : `zostało ${span(left)}`, end ? `do ${end}` : ''));
          else {
            const of = l.id === 'cycles' ? `${Math.round(l.used)} z ${l.limit} cykli` : `${exFmt(l.used, 1)} z ${exFmt(l.limit, 1)} MWh`;
            tiles.push(exTile(l.id === 'cycles' ? 'Cykle' : 'Energia', `${Math.round(l.pct)}%`, of + (end && left > 0 ? ` · przy tym tempie do ${end}` : '')));
          }
        });
        let note = '';
        const first = (w.limits || []).find((l) => l.id === w.first);
        if (!w.set) note = '<div class="ex-note">Przepisz warunki z karty gwarancyjnej, a EMS policzy, ile gwarancji zostało i co skończy się najpierw.</div>';
        else if (first && w.expired) note = `<div class="ex-chip warn" style="display:inline-block;margin-top:10px;white-space:normal;">Gwarancja wykorzystana (${NAMES[first.id]}).</div>`;
        else if (first && first.ends) note = `<div style="margin-top:10px;">Najpierw skończy się: ${NAMES[first.id]} (${month(first.ends)}).</div>`;
        return `<div class="ex-tiles" style="margin-top:8px;">${tiles.join('')}</div>${note}<div class="ex-note">To szacunek: cykl = energia oddana równa ustawionej pojemności, a producent liczy po swojemu.</div>`;
      },

      _exHealth() {
        const box = this._el('exHealthBox'); if (!box) return;
        const st = this._hass.states[this._eid('sensor', 'battery_health')];
        if (!st) { box.innerHTML = '<div class="chart-empty" style="color:var(--red);">Brak sensora zdrowia baterii — zaktualizuj integrację i zrestartuj Home Assistant.</div>'; return; }
        const a = st.attributes || {};
        const key = JSON.stringify([a.eff_7d, a.eff_30d, a.eff_90d, a.days_7d, a.days_30d, a.days_90d, a.eff_trend_pp, a.capacity_est_kwh, a.capacity_samples, a.capacity_configured_kwh, a.soh_est_pct, a.charge_learn, TC('text')]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        const effTile = (l, e, n) => exTile(l, exPct(e, 1), e == null ? 'za mało pełnych dób' : `z ${n} ${n === 1 ? 'doby' : 'dób'}`);
        const tr = exNum(a.eff_trend_pp);
        const trend = tr === null ? exTile('Trend sprawności', '—', 'potrzeba ≥ 15 dób w 90 dniach')
          : exTile('Trend sprawności', `<span style="color:${tr >= -0.5 ? 'var(--green)' : (tr >= -2 ? 'var(--orange)' : 'var(--red)')}">${tr >= 0 ? '+' : '−'}${Math.abs(tr).toFixed(1).replace('.', ',')} pp</span>`, 'ostatnie 30 dni względem 90');
        const est = exNum(a.capacity_est_kwh), conf = exNum(a.capacity_configured_kwh), soh = exNum(a.soh_est_pct);
        const capTile = est === null
          ? exTile('Pojemność (szacunek)', '—', a.capacity_samples ? `za mało pełnych cykli (${a.capacity_samples}/3)` : 'czeka na długie ładowanie (≥ 15 pkt SOC)')
          : exTile('Pojemność (szacunek)', exFmt(est, 1, ' kWh'), `ustawiona ${exFmt(conf, 1)} kWh · ${a.capacity_samples} pomiarów`);
        const sohTile = soh === null ? '' : exTile('Stosunek do ustawionej', `${soh.toFixed(0)}%`, 'orientacyjnie, nie jest pomiarem SOH');
        const cl = a.charge_learn || {};
        const chgSet = exNum(cl.configured_kw), chgUsed = exNum(cl.used_kw);
        const chgTile = chgSet === null || chgUsed === null ? '' : chgUsed < chgSet - 0.05
          ? exTile('Moc ładowania z sieci', exFmt(chgUsed, 1, ' kW'), `bateria przyjmuje mniej niż ustawione ${exFmt(chgSet, 1)} kW — plan liczy z tej wartości`)
          : exTile('Moc ładowania z sieci', exFmt(chgSet, 1, ' kW'), 'ustawiona — nie widać, żeby bateria przyjmowała mniej');
        let hint = '';
        if (soh !== null && (soh < 80 || soh > 115)) hint = `<div class="ex-chip warn" style="display:inline-block;margin-top:10px;">Szacunek znacznie odbiega od ustawionej pojemności (${exFmt(conf, 1)} kWh) — sprawdź, czy pojemność w konfiguracji integracji jest prawidłowa.</div>`;
        box.innerHTML = `<div class="ex-tiles">${effTile('Sprawność cyklu 7 dni', a.eff_7d, a.days_7d)}${effTile('30 dni', a.eff_30d, a.days_30d)}${effTile('90 dni', a.eff_90d, a.days_90d)}${trend}${capTile}${sohTile}${chgTile}</div>${hint}
          <div class="ex-note">Sprawność cyklu = energia oddana (z poprawką na zmianę SOC) ÷ energia pobrana, liczona dla dób z wyraźnym ładowaniem (≥ 2 kWh) i pełnymi danymi. Pojemność jest szacowana z odcinków ładowania (mediana ostatnich pomiarów); SOC falownika jest zaokrąglany, więc to wskazówka, a nie pomiar zdrowia baterii.</div>`;
      },
    });

    // =====================================================================
    //  OSZCZĘDNOŚCI (3 warianty) i TRAFNOŚĆ PROGNOZ — dane z usługi insights_get (co 5 min)
    // =====================================================================
    const EX_PERIODS = [['today', 'dziś'], ['last30', '30 dni'], ['month', 'ten miesiąc'], ['year', 'ten rok'], ['total', 'od początku']];
    const exDay = (iso) => { const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(String(iso || '')); return m ? `${m[3]}.${m[2]}` : String(iso || ''); };
    // Prognoza i wykonanie dzień po dniu: słupek = wykonanie, kreska = prognoza. Kolor mówi, czy prognoza trafiła. Dotknięcie dnia pokazuje liczby.
    const exFcChart = (rows, fk, ak, sel) => {
      const list = rows.map((r) => ({ d: r.date, f: exNum(r[fk]), a: exNum(r[ak]) })).filter((r) => r.f !== null || r.a !== null);
      if (list.length < 2) return '<div class="chart-empty">Dane pojawią się po kilku dniach pracy EMS.</div>';
      const both = list.filter((r) => r.f !== null && r.a !== null), sa = both.reduce((x, r) => x + r.a, 0), sf = both.reduce((x, r) => x + r.f, 0);
      const err = sa > 0 ? both.reduce((x, r) => x + Math.abs(r.f - r.a), 0) / sa * 100 : null, bias = sa > 0 ? (sf - sa) / sa * 100 : 0;
      const top = Math.max(1, ...list.map((r) => Math.max(r.f || 0, r.a || 0))), raw = top / 4, p10 = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((k) => k * p10).find((k) => k >= raw), max = Math.ceil(top / step) * step;
      const W = 340, H = 200, L = 28, B = 22, w = (W - L) / list.length, Y = (v) => 8 + (H - B - 8) * (1 - v / max), X = (i) => L + w * i;
      const tone = (r) => (r.f === null || r.a === null ? 'var(--muted)' : Math.abs(r.f - r.a) <= Math.max(0.15 * r.a, 0.02 * max) ? 'var(--green)' : Math.abs(r.f - r.a) <= Math.max(0.3 * r.a, 0.05 * max) ? 'var(--orange)' : 'var(--red)');
      let g = ''; for (let v = 0; v <= max + 1e-9; v += step) g += `<line x1="${L}" x2="${W}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="var(--line)"/><text x="${L - 5}" y="${(Y(v) + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="var(--muted)">${String(+v.toFixed(1)).replace('.', ',')}</text>`;
      const at = list.findIndex((r) => r.d === sel), cur = at < 0 ? list.length - 1 : at, every = Math.max(1, Math.ceil(list.length / 6)), bw = Math.min(26, w * 0.72);
      const bars = list.map((r, i) => {
        const cx = X(i) + w / 2, lab = (list.length - 1 - i) % every === 0 ? `<text x="${Math.min(W - 13, Math.max(L + 11, cx)).toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="10" fill="var(--muted)">${exEsc(exDay(r.d))}</text>` : '';
        return `<g data-fcd="${exEsc(r.d)}" style="cursor:pointer;" opacity="${i === cur ? 1 : 0.72}">${i === cur ? `<rect x="${X(i).toFixed(1)}" y="4" width="${w.toFixed(1)}" height="${H - B - 4}" rx="4" fill="var(--surface)"/>` : ''}`
          + (r.a !== null ? `<rect x="${(cx - bw / 2).toFixed(1)}" y="${Y(r.a).toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, H - B - Y(r.a)).toFixed(1)}" rx="${Math.min(4, bw / 3).toFixed(1)}" fill="${tone(r)}"/>` : '')
          + (r.f !== null ? `<line x1="${(cx - w * 0.46).toFixed(1)}" x2="${(cx + w * 0.46).toFixed(1)}" y1="${Y(r.f).toFixed(1)}" y2="${Y(r.f).toFixed(1)}" stroke="var(--text)" stroke-width="2.4" stroke-linecap="round"/>` : '')
          + `${lab}<rect x="${X(i).toFixed(1)}" y="0" width="${w.toFixed(1)}" height="${H}" fill="transparent"/></g>`;
      }).join('');
      const c = list[cur], df = c.f !== null && c.a ? (c.f - c.a) / c.a * 100 : null;
      return `<div class="ex-lines"><div class="ex-prop"><span><b>${exEsc(exDay(c.d))}</b></span><span>prognoza <b>${c.f === null ? '—' : exFmt(c.f, 1, ' kWh')}</b>, wykonanie <b>${c.a === null ? '—' : exFmt(c.a, 1, ' kWh')}</b>${df === null ? '' : ` <span style="color:${tone(c)};font-weight:600;">${df > 0 ? '+' : df < 0 ? '−' : ''}${exPct(Math.abs(df), 0)}</span>`}</span></div></div>
        <svg viewBox="0 0 ${W} ${H}" style="width:100%;max-height:340px;display:block;margin-top:6px;" role="img" aria-label="Prognoza i wykonanie, kWh na dzień, ${list.length} dni">${g}${bars}</svg>
        <div class="ex-leg"><span><i class="line" style="background:var(--text);"></i>prognoza</span><span><i style="background:var(--green);"></i>trafiona do 15%</span><span><i style="background:var(--orange);"></i>do 30%</span><span><i style="background:var(--red);"></i>większy błąd</span></div>
        ${err === null ? '' : `<div class="ex-note" style="font-size:13px;">Średni błąd z ${both.length} dni: <b>${exPct(err, 0)}</b>. ${Math.abs(bias) < 3 ? 'Prognoza nie jest stale zawyżona ani zaniżona.' : `Prognoza była ${bias > 0 ? 'zawyżona' : 'zaniżona'} średnio o ${exPct(Math.abs(bias), 0)}.`}</div>`}`;
    };

    Object.assign(BmsPanel.prototype, {
      async _exInsLoad() {
        const s = this._exS().ins;
        if (s.loading) return;
        s.loading = true;
        try { s.data = exResp(await exCall(this, 'insights_get', {})) || {}; s.err = ''; s.at = Date.now(); }
        catch (e) { s.err = exErr(e); s.at = Date.now(); }
        finally { s.loading = false; }
        this._exInsights();
        this._exMonitor();
        if (this._tabNeeds('stats')) this._statsAccuracy();
      },
      _exInsights() {
        const t0 = this._activeTab, tools = t0 === 'tools';
        const sb = tools ? this._el('exSavBox') : null, ab = tools ? this._el('exAccBox') : null, tb = tools ? this._el('exToolsBox') : null;
        const gb = tools || t0 === 'bill' ? this._el('exGoalBox') : null;
        const av = this._tileOn('ems-advice') ? this._el('exAdviceBox') : null;
        if (!sb && !ab && !tb && !gb && !av) return;
        const s = this._exS().ins;
        if (!s.loading && Date.now() - s.at > 300000) this._exInsLoad();
        [sb, ab, tb, av].forEach((box) => {
          if (!box || box.dataset.exBound) return;
          box.dataset.exBound = '1';
          box.addEventListener('input', (ev) => {
            const i = ev.target && ev.target.dataset && ev.target.dataset.exf ? ev.target : null;
            if (!i) return;
            const t = s.tools || (s.tools = { out: null, exp: null, busy: '', err: '', form: {} });
            t.form[i.dataset.exf] = i.value;
          });
          box.addEventListener('click', (ev) => {
            const b = ev.target && ev.target.closest ? ev.target.closest('[data-exi]') : null;
            if (!b) return;
            if (b.dataset.exi === 'period') { s.period = b.dataset.p; this._exInsights(); }
            else if (b.dataset.exi === 'reload') { s.at = 0; this._exInsights(); }
            else if (b.dataset.exi === 'acc-chart') this._statsGo('forecast');
            else if (b.dataset.exi === 'outage' || b.dataset.exi === 'expand') this._exToolsAct(b.dataset.exi);
            else if (b.dataset.exi === 'adv-apply' || b.dataset.exi === 'adv-revert') this._exAdviceAct(b.dataset.exi === 'adv-apply' ? 'advice_apply' : 'advice_revert', b.dataset.aid);
            else if (b.dataset.exi === 'cau-apply') this._exCautionAct('pv_caution_apply');
            else if (b.dataset.exi === 'cau-revert') this._exCautionAct('pv_caution_revert');
            else if (b.dataset.exi === 'cau-dismiss') this._exCautionAct('pv_caution_dismiss');
          });
        });
        const key = JSON.stringify([s.at, s.err, s.period, !!s.data, TC('text'), s.cbusy, s.cmsg, this._dgIsAdmin(), JSON.stringify((s.data && s.data.pv_caution) || null), JSON.stringify((s.data && s.data.bill) || null), JSON.stringify(s.tools ? [s.tools.out, s.tools.exp, s.tools.busy, s.tools.err] : null), JSON.stringify((s.data && [s.data.deeds, s.data.advice, s.data.advice_done, s.data.price_views]) || null)]);
        const put = (box, html) => { if (box && box.dataset.exKey !== key) { box.dataset.exKey = key; box.innerHTML = html(); } };
        put(sb, () => this._exSavHtml());
        put(ab, () => this._exAccHtml());
        put(tb, () => this._exToolsHtml(s));
        put(gb, () => this._exBillHtml(s) + this._exCostHtml(s));
        put(av, () => this._exAdviceHtml(s));
      },
      async _exAdviceAct(service, id) {
        const s = this._exS().ins;
        if (s.cbusy || !id) return;
        s.cbusy = true; s.cmsg = ''; this._exInsights();
        try {
          const r = exResp(await exCall(this, service, { id })) || {};
          if (s.data) { if (Array.isArray(r.advice)) s.data.advice = r.advice; if (Array.isArray(r.advice_done)) s.data.advice_done = r.advice_done; }
          s.cmsg = service === 'advice_apply' ? `ok:Ustawiono ${exFmt(r.to, 0)}. Plan przeliczy się przy najbliższej okazji; możesz to cofnąć.` : `ok:Przywrócono ${exFmt(r.to, 0)}.`;
        } catch (e) { s.cmsg = 'err:' + exErr(e); }
        s.cbusy = false;
        this._exInsights();
      },
      async _exCautionAct(service) {
        const s = this._exS().ins;
        if (s.cbusy) return;
        s.cbusy = true; s.cmsg = ''; this._exInsights();
        try {
          const r = exResp(await exCall(this, service, {})) || {};
          if (r.pv_caution && typeof r.pv_caution === 'object' && s.data) s.data.pv_caution = r.pv_caution;
          if (service === 'pv_caution_apply') s.cmsg = `ok:Ostrożność prognozy PV ustawiona na ${exFmt(r.to, 0)}%. Plan przeliczy się przy najbliższej okazji; możesz to cofnąć.`;
          else if (service === 'pv_caution_revert') s.cmsg = `ok:Przywrócono ostrożność ${exFmt(r.to, 0)}%.`;
          else s.cmsg = 'ok:Propozycja odrzucona — wróci najwcześniej za 7 dni, jeśli dane nadal ją uzasadnią.';
        } catch (e) { s.cmsg = 'err:' + exErr(e); }
        s.cbusy = false;
        this._exInsights();
      },
      // Autokorekta ostrożności prognozy PV: propozycja z ocen dobowych (zatwierdza admin), cofnięcie ostatniej zmiany
      // „💰 Rachunek i cel”: prognoza bilansu do końca miesiąca, cel miesięczny, rozbicie miesiąca, skarbonka (dane z insights_get.bill)
      _exBillHtml(s) {
        const b = s.data && s.data.bill && typeof s.data.bill === 'object' ? s.data.bill : null;
        if (!b) return s.data ? '' : (s.err ? `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać: ${exEsc(s.err)}</div>` : '<div class="chart-empty">Ładowanie…</div>');
        const n = (v) => (typeof v === 'number' && isFinite(v)) ? v : null;
        const zl = (v, sign) => { const x = n(v); return x === null ? '—' : `${sign && x >= 0 ? '+' : ''}${exFmt(x, 2)} zł`; };
        const bar = (pct, col) => { const w = Math.max(0, Math.min(100, n(pct) === null ? 0 : n(pct))); return `<div style="height:8px;border-radius:4px;background:var(--border,rgba(128,128,128,.25));overflow:hidden;margin:4px 0;"><div data-role="bar" style="height:100%;width:${w}%;background:${col};"></div></div>`; };
        const parts = [];
        const g = b.goal && typeof b.goal === 'object' ? b.goal : null;
        const col = !g ? '' : (g.status === 'ok' ? 'var(--green)' : (g.status === 'warn' ? 'var(--orange)' : 'var(--red)'));
        if (g) {
          parts.push(`<div data-role="bill-goal" data-status="${exEsc(g.status || '')}" style="margin-bottom:8px;"><div style="font-size:12px;">🎯 <b>Cel miesięczny:</b> ${exEsc(g.text || '')}</div>${bar(g.pct, col)}<div style="font-size:11px;color:var(--muted);">Wydano ${zl(g.spent)} z ${zl(g.goal)} · prognoza ${zl(g.projected_spent)} (${exFmt(g.pct, 0)}% celu)</div></div>`);
        } else {
          parts.push(`<div data-role="bill-goal" class="ex-note" style="margin-bottom:8px;">🎯 Cel miesięczny: ustaw w encji <code>number.bms_monthly_goal_pln</code> kwotę, ponad którą nie chcesz wydać na prąd w miesiącu — EMS pokaże postęp i ostrzeże, gdy tempo wskaże przekroczenie.</div>`);
        }
        const f = b.forecast && typeof b.forecast === 'object' ? b.forecast : null;
        if (f) {
          parts.push(`<div data-role="bill-forecast" style="font-size:12px;margin-bottom:8px;">📈 <b>Bilans z siecią na koniec miesiąca:</b> ${zl(f.projected, true)} <span style="color:var(--muted);">(przedział ${zl(f.low, true)} … ${zl(f.high, true)}; na razie ${zl(f.mtd, true)}, średnio ${zl(f.avg_day, true)} na dobę z ${exFmt(f.days_used, 0)} dób)</span></div>`);
        } else {
          parts.push(`<div data-role="bill-forecast" class="ex-note" style="margin-bottom:8px;">📈 Prognoza rachunku pojawi się po 3 pełnych dobach z księgi zysków.</div>`);
        }
        const lm = b.load_month && typeof b.load_month === 'object' && Array.isArray(b.load_month.rows) ? b.load_month : null;
        if (lm) {
          const kw = (v) => n(v) === null ? '—' : `${exFmt(v, 1)} kWh`;
          const rowsH = lm.rows.filter((r) => r && typeof r.date === 'string').map((r) => {
            const dd = `${r.date.slice(8, 10)}.${r.date.slice(5, 7)}`;
            const dif = (n(r.act) !== null && n(r.fc) !== null && !r.future && !r.today) ? r.act - r.fc : null;
            return `<tr data-role="lm-row"${r.today ? ' style="font-weight:600;"' : ''}><td>${dd}${r.today ? ' (dziś)' : ''}</td><td>${r.future || r.today ? '~' : ''}${n(r.fc) === null ? '—' : exFmt(r.fc, 1)}</td><td>${n(r.act) === null ? '—' : exFmt(r.act, 1)}</td><td style="color:var(--muted);">${dif === null ? '' : (dif >= 0 ? '+' : '−') + exFmt(Math.abs(dif), 1)}</td></tr>`;
          }).join('');
          parts.push(`<div data-role="load-month" style="margin-bottom:10px;"><div style="font-size:12px;font-weight:600;margin-bottom:4px;">🏠 Zużycie domu w miesiącu</div>`
            + `<div data-role="lm-sum" style="font-size:12px;">Dotąd <b>${kw(lm.so_far)}</b> + prognoza reszty <b>~${kw(lm.rest)}</b> = <b>~${kw(lm.total)}</b> do końca miesiąca${n(lm.avg_day) !== null ? ` · śr. ${exFmt(lm.avg_day, 1)} kWh na dobę` : ''}${n(lm.prev_total) !== null ? ` · poprzedni miesiąc ${kw(lm.prev_total)}` : ''}</div>`
            + `<details style="margin-top:4px;"><summary style="font-size:12px;cursor:pointer;">Doba po dobie: prognoza i realne</summary><div style="max-height:260px;overflow:auto;"><table style="width:100%;border-collapse:collapse;font-size:12px;"><thead><tr style="color:var(--muted);text-align:left;"><th>Dzień</th><th>Prognoza</th><th>Realne</th><th>Różnica</th></tr></thead><tbody>${rowsH}</tbody></table></div><div class="ex-note">Prognoza dla minionych dni to ta wydana z wyprzedzeniem; dla dzisiaj i dni następnych — aktualna. Realne dla dzisiaj to stan dotychczasowy.</div></details></div>`);
        }
        const hs = b.hold_savings && typeof b.hold_savings === 'object' ? b.hold_savings : null;
        if (hs && hs.all && n(hs.all.hours) !== null && hs.all.hours > 0) {
          const m = hs.month && n(hs.month.hours) !== null && hs.month.hours > 0 ? hs.month : hs.all;
          const lbl = m === hs.month ? 'w tym miesiącu' : 'łącznie';
          const t = hs.today && n(hs.today.hours) !== null && hs.today.hours > 0 ? ` · dziś ${exFmt(hs.today.hours, 1)} h, ${zl(hs.today.pln, true)}` : '';
          parts.push(`<div data-role="hold-savings" style="margin-bottom:10px;"><div style="font-size:12px;font-weight:600;margin-bottom:4px;">🔋 Wstrzymanie baterii</div>`
            + `<div data-role="hs-sum" style="font-size:12px;">${lbl}: <b>${exFmt(m.hours, 1)} h</b> wstrzymania, dom wziął z sieci <b>${exFmt(m.kwh, 1)} kWh</b>, a energia została na droższe godziny: <b>${zl(m.pln, true)}</b>${t}</div>`
            + `<div style="font-size:11px;color:var(--muted);">Szacunek: energia, której bateria nie oddała, razy różnica ceny wobec godziny, w której plan ją wykorzysta (z uwzględnieniem sprawności cyklu).</div></div>`);
        }
        const br = Array.isArray(b.breakdown) ? b.breakdown.filter((r) => r && typeof r === 'object' && typeof r.k === 'string') : [];
        if (br.length) {
          parts.push(`<div data-role="bill-breakdown" style="margin-bottom:8px;"><div style="font-size:12px;font-weight:600;margin-bottom:2px;">🧾 ${exEsc(b.month_title || 'Ten miesiąc')} — z czego wychodzi rachunek</div><table style="width:100%;border-collapse:collapse;font-size:12px;">${br.map((r) => `<tr><td style="color:var(--muted);padding:2px 0;">${exEsc(r.k)}</td><td style="text-align:right;">${exEsc(r.v || '')}</td></tr>`).join('')}</table><div style="font-size:11px;color:var(--muted);">Szacunek z księgi zysków — bez opłat stałych i dystrybucyjnych.</div></div>`);
        }
        const pg = b.piggy && typeof b.piggy === 'object' ? b.piggy : null;
        if (pg && n(pg.saved) !== null) {
          const pct = n(pg.pct);
          let when = '';
          if (pg.payback_date === 'zwrócone') when = 'Instalacja już się zwróciła.';
          else if (typeof pg.payback_date === 'string' && n(pg.years_left) !== null) when = `Przy obecnym tempie zwrot ok. ${exEsc(pg.payback_date)} (za ${exFmt(pg.years_left, 1)} lat).`;
          else if (pct !== null) when = 'Data zwrotu pojawi się po 14 dobach z dodatnią oszczędnością.';
          const inv = n(pg.invest) !== null ? ` z nakładu ${zl(pg.invest)}` : ' (podaj nakład w „Analizy i narzędzia → Symulacja roczna”, żeby zobaczyć procent zwrotu)';
          parts.push(`<div data-role="bill-piggy" style="margin-bottom:12px;"><div style="font-size:12px;">🐷 <b>Skarbonka:</b> zaoszczędzono ${zl(pg.saved)}${inv} (${exFmt(pg.per_day, 2)} zł na dobę, ${exFmt(pg.days, 0)} dób)</div>${pct !== null ? bar(pct, 'var(--accent,#0a84ff)') : ''}${when ? `<div style="font-size:11px;color:var(--muted);">${when}</div>` : ''}</div>`);
        }
        return `<div data-role="bill" style="margin-bottom:14px;"><div style="font-size:12px;font-weight:600;margin-bottom:6px;">💰 Rachunek i cel</div>${parts.join('')}</div>`;
      },
      // „🧭 Porady do ustawień” (Ustawienia → EMS): porady z danych i autokorekta ostrożności prognozy PV
      _exAdviceHtml(s) {
        const d = s.data && typeof s.data === 'object' ? s.data : null;
        if (!d) return s.err ? `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać: ${exEsc(s.err)}</div>` : '<div class="chart-empty">Ładowanie…</div>';
        const n = (v) => (typeof v === 'number' && isFinite(v)) ? v : null;
        const parts = [];
        const ad = (Array.isArray(d.advice) ? d.advice : []).filter((a) => a && typeof a === 'object' && typeof a.title === 'string');
        const adDone = (Array.isArray(d.advice_done) ? d.advice_done : []).filter((a) => a && typeof a === 'object' && typeof a.id === 'string');
        if (ad.length || adDone.length) {
          const adm = this._dgIsAdmin(), bdis = s.cbusy ? 'disabled' : '';
          const abtn = (act, id, label, primary) => `<button class="btn" data-exi="${act}" data-aid="${exEsc(id)}" ${bdis} style="padding:5px 12px;font-size:12px;margin-top:4px;${primary ? 'background:var(--accent,#0a84ff);color:var(--on-accent,#fff);' : ''}">${label}</button>`;
          parts.push(`<div data-role="advice" style="margin-bottom:8px;">${ad.map((a) => {
            const ap = a.apply && typeof a.apply === 'object' && typeof a.apply.to === 'number' ? a.apply : null;
            return `<div data-role="advice-item" style="font-size:12px;border-top:1px solid var(--border,rgba(128,128,128,.25));padding:4px 0;"><b>${exEsc(a.title)}</b><div style="color:var(--muted);">${exEsc(a.text || '')}</div>${ap ? (adm ? abtn('adv-apply', a.id, `Zastosuj: ${exEsc(ap.label || '')} ${exFmt(ap.to, 0)}%`, true) : '<div style="color:var(--muted);">Zmienić może administrator.</div>') : ''}</div>`;
          }).join('')}${adDone.map((a) => `<div data-role="advice-done" style="font-size:12px;border-top:1px solid var(--border,rgba(128,128,128,.25));padding:4px 0;">✅ ${exEsc(a.label || '')}: ${exFmt(a.from, 0)} → ${exFmt(a.to, 0)} (zastosowano z porady)${adm ? '<br>' + abtn('adv-revert', a.id, `Cofnij do ${exFmt(a.from, 0)}`, false) : ''}</div>`).join('')}</div>`);
        }
        const html = parts.join('') + this._exCautionHtml(s);
        return html || '<div class="ex-note">Na razie brak porad.</div>';
      },
      // „🧰 Narzędzia” (Analizy i narzędzia): test zaniku sieci, ocena rozbudowy
      _exToolsHtml(s) {
        const d = s.data && typeof s.data === 'object' ? s.data : null;
        if (!d) return s.err ? `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać: ${exEsc(s.err)}</div>` : '<div class="chart-empty">Ładowanie…</div>';
        const n = (v) => (typeof v === 'number' && isFinite(v)) ? v : null;
        const t = s.tools || (s.tools = { out: null, exp: null, busy: '', err: '', form: {} });
        const parts = [];
        const dis = t.busy ? 'disabled' : '';
        const o = t.out && typeof t.out === 'object' ? t.out : null;
        let outHtml = '';
        if (o) outHtml = o.ok ? `<div data-role="outage-result" style="font-size:12px;margin-top:4px;">Start: ${exFmt(o.soc, 0)}% (próg ${exFmt(o.floor, 0)}%), pobór ${exFmt(o.load_w, 0)} W<table style="width:100%;border-collapse:collapse;">${(Array.isArray(o.scenarios) ? o.scenarios : []).map((x) => `<tr><td style="padding:2px 0;color:var(--muted);">${exEsc(x && x.label)}</td><td style="text-align:right;font-weight:600;">${exEsc(x && x.text)}</td></tr>`).join('')}</table><div style="font-size:11px;color:var(--muted);">${exEsc(o.note || '')}</div></div>` : `<div data-role="outage-result" class="ex-note">${exEsc(o.error || 'Brak wyniku.')}</div>`;
        parts.push(`<div data-role="outage" style="margin-bottom:8px;"><div style="font-size:12px;font-weight:600;margin-bottom:4px;">🔌 Test zaniku sieci</div><button class="btn" data-exi="outage" ${dis} style="padding:6px 14px;font-size:12px;">Sprawdź, jak długo wytrzyma dom</button>${outHtml}</div>`);
        const f = t.form || {};
        const inp = (k, label, ph) => `<label style="font-size:11px;color:var(--muted);display:inline-block;margin:0 8px 4px 0;">${label}<br><input data-exf="${k}" type="number" inputmode="decimal" value="${exEsc(f[k] == null ? '' : f[k])}" placeholder="${ph}" style="width:90px;padding:4px;"></label>`;
        const e = t.exp && typeof t.exp === 'object' ? t.exp : null;
        let eHtml = '';
        if (e) {
          const row = (r, name) => r && typeof r === 'object' ? `<tr data-role="expand-${name}"><td style="color:var(--muted);">${name === 'bat' ? 'Bateria' : 'Panele'}</td><td style="text-align:right;">koszt ${exFmt(r.cost, 0)} zł</td><td style="text-align:right;">zysk ${exFmt(r.annual, 0)} zł/rok</td><td style="text-align:right;font-weight:600;">${r.payback_years == null ? 'brak zwrotu' : 'zwrot ' + exFmt(r.payback_years, 1) + ' lat'}</td></tr>${r.note ? `<tr><td colspan="4" style="font-size:11px;color:var(--muted);">${exEsc(r.note)}</td></tr>` : ''}` : '';
          eHtml = e.ok ? `<div data-role="expand-result" style="font-size:12px;"><table style="width:100%;border-collapse:collapse;">${row(e.battery, 'bat')}${row(e.pv, 'pv')}</table><div style="font-size:11px;color:var(--muted);">Średnio kupujesz po ${exFmt(e.avg_buy, 2)} zł/kWh, sprzedajesz po ${exFmt(e.avg_sell, 2)} zł/kWh (z ${exFmt(e.days, 0)} dób). ${exEsc(e.note || '')}</div></div>` : `<div data-role="expand-result" class="ex-note">${exEsc(e.error || 'Brak wyniku.')}</div>`;
        }
        parts.push(`<div data-role="expand" style="margin-bottom:12px;"><div style="font-size:12px;font-weight:600;margin-bottom:4px;">📐 Czy opłaca się rozbudowa?</div><div data-role="expand-help" style="font-size:11px;color:var(--muted);margin-bottom:6px;line-height:1.45;">Jak użyć: wpisz, <b>ile dokładasz</b> i <b>za ile</b>, i kliknij „Oszacuj”. Możesz sprawdzić samą baterię, same panele albo oba naraz (puste pola pomiń). <b>Bateria [kWh]</b> to pojemność, którą dokładasz, <b>zł/kWh</b> to cena za 1 kWh tej baterii. <b>Panele [kWp]</b> to moc, którą dokładasz, <b>Obecnie [kWp]</b> to moc Twojej instalacji dzisiaj (EMS jej nie zna, więc wpisz ją sam), <b>zł/kWp</b> to cena za 1 kWp paneli. Wynik: koszt, zysk rocznie i czas zwrotu w latach, liczone z Twoich cen kupna i sprzedaży oraz z danych z ostatnich dób (potrzeba ich co najmniej 14). To szacunek rzędu wielkości: zimą PV wypada gorzej, latem lepiej, bez dotacji i zmian cen.</div>${inp('batt_kwh', 'Bateria [kWh]', '5')}${inp('batt_cost_per_kwh', 'zł/kWh', '2000')}${inp('pv_kwp', 'Panele [kWp]', '3')}${inp('pv_now_kwp', 'Obecnie [kWp]', '6')}${inp('pv_cost_per_kwp', 'zł/kWp', '4000')}<br><button class="btn" data-exi="expand" ${dis} style="padding:6px 14px;font-size:12px;">Oszacuj</button>${eHtml}</div>`);
        if (t.err) parts.push(`<div class="ex-chip bad" data-role="tools-err" style="display:block;border-radius:12px;padding:8px 12px;margin-bottom:8px;">Nie udało się: ${exEsc(t.err)}</div>`);
        return `<div data-role="tools" style="margin-bottom:14px;"><div style="font-size:12px;font-weight:600;margin-bottom:6px;">🧰 Narzędzia</div>${parts.join('')}</div>`;
      },
      async _exToolsAct(kind) {
        const s = this._exS().ins;
        const t = s.tools || (s.tools = { out: null, exp: null, busy: '', err: '', form: {} });
        if (t.busy) return;
        t.busy = kind; t.err = ''; this._exInsights();
        try {
          if (kind === 'outage') t.out = exResp(await exCall(this, 'grid_outage_test', {})) || null;
          else {
            const data = {};
            Object.keys(t.form || {}).forEach((k) => { const v = parseFloat(String(t.form[k]).replace(',', '.')); if (isFinite(v)) data[k] = v; });
            t.exp = exResp(await exCall(this, 'expand_estimate', data)) || null;
          }
        } catch (e) { t.err = exErr(e); }
        t.busy = '';
        this._exInsights();
      },
      _exCautionHtml(s) {
        const pc = s.data && s.data.pv_caution && typeof s.data.pv_caution === 'object' ? s.data.pv_caution : null;
        if (!pc) return '';
        const admin = this._dgIsAdmin();
        const cur = exNum(pc.current);
        const prop = pc.proposal && typeof pc.proposal === 'object' && typeof pc.proposal.text === 'string' && exNum(pc.proposal.to) !== null ? pc.proposal : null;
        const last = pc.can_revert && pc.last && typeof pc.last === 'object' ? pc.last : null;
        const msg = s.cmsg ? (s.cmsg.startsWith('ok:') ? `<div class="ex-chip ok" data-role="pv-caution-msg" style="display:block;border-radius:12px;padding:8px 12px;margin-bottom:8px;">${exEsc(s.cmsg.slice(3))}</div>`
          : `<div class="ex-chip bad" data-role="pv-caution-msg" style="display:block;border-radius:12px;padding:8px 12px;margin-bottom:8px;">Nie udało się: ${exEsc(s.cmsg.slice(4))}</div>`) : '';
        const dis = s.cbusy ? 'disabled' : '';
        const btn = (a, label, primary) => `<button class="btn" data-exi="${a}" ${dis} style="padding:6px 14px;font-size:12px;${primary ? 'background:var(--accent,#0a84ff);color:var(--on-accent,#fff);' : ''}">${label}</button>`;
        let body = '';
        if (prop) {
          body = `<div class="ex-chip warn" data-role="pv-caution" style="display:block;border-radius:12px;padding:10px 12px;">
              <div style="font-weight:600;">☀️ Propozycja: ostrożność prognozy PV ${exFmt(prop.from, 0)}% → ${exFmt(prop.to, 0)}%</div>
              <div style="font-size:12px;margin-top:4px;color:var(--text);">${exEsc(prop.text)}</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">${admin ? btn('cau-apply', `Zastosuj (${exFmt(prop.to, 0)}%)`, true) + btn('cau-dismiss', 'Nie teraz') : '<span style="font-size:12px;color:var(--muted);">Zatwierdzić może administrator.</span>'}</div></div>`;
        } else if (last) {
          body = `<div class="ex-note" data-role="pv-caution">☀️ Ostrożność prognozy PV: ${exFmt(last.to, 0)}% (zmieniona z ${exFmt(last.from, 0)}% dnia ${exEsc(exDay(last.date))} na podstawie ocen dobowych).${admin ? `<div style="margin-top:6px;">${btn('cau-revert', `Cofnij do ${exFmt(last.from, 0)}%`)}</div>` : ''}</div>`;
        } else if (cur !== null) {
          body = `<div class="ex-note" data-role="pv-caution">☀️ Ostrożność prognozy PV w planie: ${exFmt(cur, 0)}%. EMS sprawdza, czy prognoza PV bywa stale zawyżona albo zaniżona; gdy tak, pojawi się tu propozycja zmiany do zatwierdzenia jednym kliknięciem (z możliwością cofnięcia).</div>`;
        }
        return body || msg ? `<div style="margin-bottom:14px;">${msg}${body}</div>` : '';
      },
      // Zakładka Zysk: jedna kwota za 30 dni. Porównanie jest z domem z tym samym PV, ale bez baterii.
      // prognoza kosztu dziś i jutro (Rachunek za prąd)
      _exCostHtml(s) {
        const cf = s.data && s.data.cost_forecast;
        if (!cf || !cf.today) return '';
        const z = (v) => { const n = exNum(v); return n === null ? '—' : (n < 0 ? '−' : '') + exFmt(Math.abs(n), 2) + ' zł'; };
        const t = cf.today, tm = cf.tomorrow || {};
        return '<div class="ex-sum" id="exCostFc" style="margin-bottom:6px;">'
          + `<span class="ex-chip" style="white-space:normal;">📅 Dziś: dotąd ${z(t.so_far)}${t.total !== null && t.total !== undefined ? `, do końca doby wg planu ${z(t.rest_plan)}, razem ≈ <b>${z(t.total)}</b>` : ''}</span>`
          + (tm.plan !== null && tm.plan !== undefined ? `<span class="ex-chip" style="white-space:normal;">🗓 Jutro wg planu: ≈ <b>${z(tm.plan)}</b></span>` : '')
          + '</div>'
          + `<div class="ex-note">${exEsc(cf.note || '')}</div>`;
      },
      _exSavHtml() {
        const s = this._exS().ins;
        if (!s.data) {
          if (s.err) return `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać: ${exEsc(s.err)}</div><div class="ex-note">Wymaga integracji 0.8.5 lub nowszej.</div><button class="btn" data-exi="reload" style="margin-top:8px;">Spróbuj ponownie</button>`;
          return '<div class="chart-empty">Ładowanie…</div>';
        }
        const sv = s.data.savings || {};
        const p = sv[s.period] || {};
        const pills = EX_PERIODS.map(([k, l]) => `<button class="btn" data-exi="period" data-p="${k}" style="padding:5px 12px;font-size:12px;${s.period === k ? 'background:var(--accent,#0a84ff);color:var(--on-accent,#fff);' : ''}">${l}</button>`).join('');
        const col = (v) => (exNum(v) === null ? 'inherit' : (Number(v) >= 0 ? 'var(--green)' : 'var(--red)'));
        const cost = (v) => { const n = exNum(v); return n === null ? '—' : (n < 0 ? '−' : '') + Math.abs(n).toFixed(2).replace('.', ',') + ' zł'; };
        const zl = (v) => { const n = exNum(v); return n === null ? '—' : (n < 0 ? '−' : '') + exFmt(Math.abs(n), 2) + ' zł'; };
        const yo = s.data.yoy && typeof s.data.yoy === 'object' ? s.data.yoy : null;
        let yoyHtml = '';
        if (yo && yo.available) {
          const head = '<div style="font-size:12px;font-weight:600;margin-bottom:2px;">📆 Rok do roku</div>';
            const rowY = (label, k, money, goodUp) => {
              const a = yo.cur && yo.cur[k], b = yo.prev && yo.prev[k], d = yo.diff && yo.diff[k], pc = yo.pct && yo.pct[k];
              const fmt = (v) => money ? zl(v) : exFmt(v, 1) + ' kWh';
              const better = d === null || d === undefined || Math.abs(d) < 0.005 ? null : (goodUp ? d > 0 : d < 0);
              const colr = better === null ? 'inherit' : (better ? 'var(--green)' : 'var(--red)');
              const dTxt = (d >= 0 ? '+' : '−') + (money ? zl(Math.abs(d)) : exFmt(Math.abs(d), 1) + ' kWh') + (pc === null || pc === undefined ? '' : ` (${pc >= 0 ? '+' : '−'}${exFmt(Math.abs(pc), 0)}%)`);
              return `<tr><td>${exEsc(label)}</td><td style="text-align:right;">${fmt(a)}</td><td style="text-align:right;">${fmt(b)}</td><td style="text-align:right;color:${colr}">${exEsc(dTxt)}</td></tr>`;
            };
            yoyHtml = `<div data-role="yoy" style="margin:8px 0;">${head}<div class="ex-note">${exEsc(yo.note || '')}</div>`
              + '<div style="overflow-x:auto;"><table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:4px;"><thead><tr style="color:var(--muted);text-align:right;"><th style="text-align:left;font-weight:600;"></th><th style="font-weight:600;">Teraz</th><th style="font-weight:600;">Rok temu</th><th style="font-weight:600;">Różnica</th></tr></thead><tbody>'
              + rowY('Sprzedałeś za', 'revenue', true, true) + rowY('Kupiłeś za', 'cost', true, false) + rowY('Saldo', 'net', true, true)
              + rowY('Pobór z sieci', 'import_kwh', false, false) + rowY('Oddano do sieci', 'export_kwh', false, true)
              + '</tbody></table></div></div>';
        }
        if (!p.days) {
          return `<div class="ex-nav" style="justify-content:flex-start;flex-wrap:wrap;gap:6px;">${pills}</div>${yoyHtml}
            <div class="chart-empty">Brak danych za ten okres. Oszczędności liczą się od dnia instalacji wersji 0.8.5 — pierwszy pełny dzień pojawi się jutro.</div>`;
        }
        const tiles = [
          exTile('Zapłaciłeś', cost(p.actual), 'zakup z sieci minus to, co sprzedałeś' + (Math.abs(Number(p.stock || 0)) >= 0.5 ? ` · w baterii ${Number(p.stock) > 0 ? 'przybyło' : 'ubyło'} energii za ${exMoney(Math.abs(Number(p.stock))).replace(/^[+−]/, '')}, uwzględniam to w oszczędności` : '')),
          exTile('Bez baterii zapłaciłbyś', cost(p.nobat), 'ten sam dom i PV, ale bez magazynu'),
          exTile('Oszczędność', `<span style="color:${col(p.vs_nobat)}">${exMoney(p.vs_nobat)}</span>`, 'dzięki baterii i EMS, wobec domu bez baterii'),
        ];
        const pr = sv.params || {};
        return `<div class="ex-nav" style="justify-content:flex-start;flex-wrap:wrap;gap:6px;">${pills}</div>
          <div class="ex-tiles">${tiles.join('')}</div>${yoyHtml}
          <div class="ex-note">Z ${p.days} ${p.days === 1 ? 'dnia' : 'dni'}${sv.since ? `, dane od ${exEsc(exDay(sv.since))}` : ''}. Dzisiejszy dzień liczony do bieżącej godziny. Ceny godzinowe, bez opłat stałych.
            Bateria ${exFmt(pr.cap, 1)} kWh, sprawność ${exPct((exNum(pr.eff) || 0) * 100)}, próg ${exPct(pr.floor)}.</div>`;
      },
      // zużycie domu: prognoza i wykonanie, 30 dni (zakładka Wykresy → Prognozy)
      _statsAccuracy() {
        const box = this._el('statsAccBox'); if (!box || !this._hass) return;
        const s = this._exS().ins;
        if (!s.loading && Date.now() - s.at > 300000) this._exInsLoad();
        const v = this._fcView || (this._fcView = { what: 'load', n: 14, day: '' });
        const key = JSON.stringify([s.at, s.err, TC('text'), v]);
        if (box.dataset.key === key) return;
        box.dataset.key = key;
        if (!s.data) { box.innerHTML = `<div class="chart-empty">${s.err ? 'Nie udało się wczytać: ' + exEsc(s.err) : 'Ładowanie…'}</div>`; return; }
        const rows = ((s.data.accuracy || {}).days || []).slice(-v.n), pv = v.what === 'pv';
        const b = (k, val, name) => `<button type="button" class="ex-pill${String(v[k]) === String(val) ? ' on' : ''}" data-fcv="${k}|${val}" aria-pressed="${String(v[k]) === String(val)}">${name}</button>`;
        box.innerHTML = `<div class="ex-nav" style="justify-content:space-between;flex-wrap:wrap;gap:8px;"><span style="display:flex;gap:6px;">${b('what', 'load', 'Zużycie domu')}${b('what', 'pv', 'Panele')}</span><span style="display:flex;gap:6px;">${b('n', 7, '7 dni')}${b('n', 14, '14')}${b('n', 30, '30')}</span></div>${exFcChart(rows, pv ? 'pv_fc' : 'load_fc', pv ? 'pv_act' : 'load_act', v.day)}`;
        if (!box.dataset.bound) {
          box.dataset.bound = '1';
          box.addEventListener('click', (ev) => {
            const q = ev.target.closest && ev.target.closest('[data-fcv],[data-fcd]'); if (!q) return;
            if (q.dataset.fcd) this._fcView.day = q.dataset.fcd; else { const [k, val] = q.dataset.fcv.split('|'); this._fcView[k] = k === 'n' ? Number(val) : val; }
            this._statsAccuracy();
          });
        }
      },
      _exAccHtml() {
        const s = this._exS().ins;
        if (!s.data) return s.err ? `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać: ${exEsc(s.err)}</div>` : '<div class="chart-empty">Ładowanie…</div>';
        const ac = s.data.accuracy || {};
        const pv = ac.pv || {}, ld = ac.load || {}, so = ac.soc || {}, pc = ac.pv_correction || {};
        const bias = (b) => { const n = exNum(b); return n === null ? '' : Math.abs(n) < 1 ? 'bez stałego odchylenia' : (n > 0 ? `prognoza zawyżona o ${exPct(n)}` : (n < 0 ? `prognoza zaniżona o ${exPct(-n)}` : 'bez stałego odchylenia')); };
        const errCol = (m) => { const n = exNum(m); return n === null ? 'inherit' : (n <= 15 ? 'var(--green)' : (n <= 30 ? 'var(--orange)' : 'var(--red)')); };
        const fac = exNum(pc.factor);
        const corrTxt = !s.data.pv_correction_on ? 'wyłączona przełącznikiem' : (pc.days >= 5 ? `z ${pc.days} dni${exNum(pc.ratio) !== null ? `, wykonanie / prognoza ${exFmt(pc.ratio, 2)}` : ''}` : `czeka na ≥ 5 dni z prognozą ≥ 1 kWh (jest ${pc.days || 0})`);
        const tiles = [
          exTile('Prognoza PV — błąd', `<span style="color:${errCol(exNum(pv.adj) === null ? (pv.wape === undefined ? pv.mape : pv.wape) : pv.adj)}">${exPct(exNum(pv.adj) === null ? (pv.wape === undefined ? pv.mape : pv.wape) : pv.adj, 0)}</span>`, pv.n ? `${exNum(pv.adj) === null ? '' : `po korekcie; bez niej ${exPct(pv.wape, 0)} · `}${bias(pv.bias)} · ${pv.n} dni` : 'zbiera dane (prognoza z rana vs wykonanie)'),
          exTile('Prognoza zużycia — błąd', `<span style="color:${errCol(ld.wape === undefined ? ld.mape : ld.wape)}">${exPct(ld.wape === undefined ? ld.mape : ld.wape, 0)}</span>`, ld.n ? `${bias(ld.bias)} · ${ld.n} dni` : 'brak historii'),
          exTile('Plan SOC — błąd', exNum(so.mae) === null ? '—' : exFmt(so.mae, 1, ' pp'), so.n ? `średnio na godzinę · ${so.n} dni` : 'zbiera dane (plan z rana vs SOC)'),
          exTile('Korekta PV dziś', s.data.pv_correction_on && fac !== null ? '× ' + exFmt(fac, 2) : '—', corrTxt),
        ];
        const rows = (ac.days || []).slice(-30);
        const charts = rows.length > 1 ? '<button type="button" class="btn" data-exi="acc-chart" style="margin-top:12px;padding:10px 14px;">📈 Wykresy prognoz — w zakładce Wykresy</button>' : '';
        const hz = Array.isArray(ac.pv_by_horizon) ? ac.pv_by_horizon : [];
        const hzName = (h) => h === 0 ? 'dziś' : h === 1 ? 'jutro' : `za ${h} dni`;
        const HOW = { raw: 'bez korekty', factor: 'mnożnik', level: 'mnożnik z podobnych dni', mix: 'mieszanka' };
        const how = (r) => { const k = (r.test || {}).kind || ['factor', 1]; return k[0] === 'mix' ? `${Math.round(k[1] * 100)}% prognozy, ${Math.round(100 - k[1] * 100)}% typowej produkcji` : HOW[k[0]] || ''; };
        const hzRows = hz.map((r) => { const q = r.test || {}, a = exNum(q.adj), w = exNum(q.raw) === null ? exNum(r.wape) : q.raw, mx = 100;
          return `<div class="hz-row"><div><b>${hzName(r.h)}</b><small>${s.data.pv_correction_on ? how(r) : 'korekta wyłączona'}</small></div><div class="hz-bars"><i style="width:${Math.min(100, (w || 0) / mx * 100)}%;background:var(--muted);opacity:.45;"></i><i style="width:${Math.min(100, (a === null ? 0 : a) / mx * 100)}%;background:${errCol(a)};"></i></div><div class="hz-n"><b style="color:${errCol(a)}">${a === null ? '—' : exPct(a, 0)}</b><small>${w === null ? '—' : exPct(w, 0)}</small></div></div>`; }).join('');
        const hzTable = hz.length ? `<style>.hz-row{display:grid;grid-template-columns:minmax(92px,1.1fr) 2fr 48px;gap:10px;align-items:center;padding:9px 0;border-top:1px solid var(--line);font-size:13px}.hz-row small{display:block;font-size:11px;color:var(--muted);line-height:1.35}.hz-bars i{display:block;height:8px;border-radius:4px;margin:3px 0;min-width:2px}.hz-n{text-align:right;font-variant-numeric:tabular-nums}</style>
          <div style="font-size:14px;font-weight:700;margin:16px 0 2px;">Prognoza PV: błąd na każdy dzień do przodu</div><div class="ex-note" style="margin:0 0 8px;">Kolorowy pasek: po korekcie. Szary: sama prognoza pogody. EMS sprawdza to wstecz na Twoich danych i codziennie wybiera sposób, który mylił się najmniej.</div><div data-role="pv-horizon">${hzRows}</div>` : '';
        const hzTune = '';
        const rv = (Array.isArray(s.data.reviews) ? s.data.reviews : []).filter((r) => r && typeof r === 'object' && Array.isArray(r.items)).slice(0, 7);
        const vCol = (v) => v === 'trafny' ? 'var(--green)' : (v === 'chybiony' ? 'var(--red)' : 'var(--orange)');
        const lCol = (l) => l === 'ok' ? 'var(--green)' : (l === 'bad' ? 'var(--red)' : 'var(--orange)');
        const dDay = (d) => { const m = /^\d{4}-(\d{2})-(\d{2})$/.exec(String(d || '')); return m ? `${m[2]}.${m[1]}` : exEsc(String(d || '')); };
        const cName = { pv: 'prognoza PV', load: 'prognoza zużycia', soc: 'poziom baterii', sale: 'sprzedaż z baterii' };
        const tl = s.data.reviews_tally || {};
        const tc = tl.counts || {};
        const tallyTxt = tl.n ? `Ostatnie ${exFmt(tl.n, 0)} dób: plan trafny <b>${exFmt(tc['trafny'] || 0, 0)}×</b>, częściowo trafny <b>${exFmt(tc['częściowo trafny'] || 0, 0)}×</b>, chybiony <b>${exFmt(tc['chybiony'] || 0, 0)}×</b>${tl.top_culprit && cName[tl.top_culprit] ? ` · najczęściej zawodziło: <b>${exEsc(cName[tl.top_culprit])}</b> (${exFmt(tl.top_culprit_n || 0, 0)}×)` : ''}.` : '';
        const revRow = (r, i) => {
          const items = r.items.filter((x) => x && typeof x === 'object');
          const chips = items.map((x) => `<span style="color:${lCol(x.level)};white-space:nowrap;">${exEsc(x.short || x.label || '')}</span>`).join(' · ');
          const cul = r.culprit && r.culprit.text ? `<div style="margin-top:4px;"><b>Co zawiodło:</b> ${exEsc(r.culprit.text)}</div>` : '<div style="margin-top:4px;color:var(--green);">Nic istotnego nie zawiodło.</div>';
          const det = items.map((x) => `<div style="color:var(--muted);">• ${exEsc(x.label || '')}: ${exEsc(x.detail || '')}</div>`).join('');
          const facts = Array.isArray(r.facts) && r.facts.length ? `<div style="margin-top:4px;color:var(--muted);">${r.facts.map(exEsc).join(' · ')}</div>` : '';
          return `<details data-role="review-day" ${i === 0 ? 'open' : ''} style="border-top:1px solid var(--border,rgba(128,128,128,.25));padding:6px 0;">
            <summary style="cursor:pointer;font-size:12px;"><b>${dDay(r.date)}</b> <span style="color:${vCol(r.verdict)};font-weight:600;">${exEsc(r.verdict || '')}</span> <span style="color:var(--muted);">(${exFmt(r.score, 0)}/100)</span><div style="font-size:11px;margin-top:2px;">${chips}</div></summary>
            <div style="font-size:12px;margin:4px 0 2px 12px;">${cul}${det}${facts}</div></details>`;
        };
        const reviewHtml = rv.length
          ? `<div data-role="plan-review" style="margin-bottom:14px;"><div style="font-size:12px;font-weight:600;margin-bottom:4px;">📋 Ocena planu po dobie</div>
              <div style="font-size:12px;color:var(--muted);margin-bottom:6px;">${tallyTxt}</div>${rv.map(revRow).join('')}</div>`
          : `<div class="ex-note" data-role="plan-review">📋 Ocena planu po dobie: pierwsza pojawi się po północy — EMS porówna wtedy plan z rana (prognoza PV, zużycie, poziom baterii, sprzedaż) z tym, co się faktycznie stało, i wskaże, co zawiodło.</div>`;
        return `${reviewHtml}<div class="ex-tiles">${tiles.join('')}</div>${hzTable}${hzTune}${charts}
          <div class="ex-note">Błąd to suma pomyłek podzielona przez całą produkcję albo zużycie z 30 dni. Dzięki temu pochmurny dzień z 1 kWh nie waży tyle co słoneczny.
            Prognoza PV jest zapisywana rano na 7 dni do przodu, prognoza zużycia dzień wcześniej. Dni, w których bateria była pełna i falownik ucinał produkcję, nie uczą korekty. Zimą nawet dobra prognoza myli się o 25–40%, bo o wyniku decydują pojedyncze chmury.</div>`;
      },
    });

    // =====================================================================
    //  KOPIA USTAWIEŃ: eksport do pliku JSON i wczytanie z podglądem zmian (administrator)
    // =====================================================================
    Object.assign(BmsPanel.prototype, {
      _exBackup() {
        const box = this._el('exBackupBox');
        if (!box || !this._tabNeeds('ems')) return;
        const s = this._bk || (this._bk = { busy: false, msg: '', prev: null, text: '' });
        const adm = this._dgIsAdmin();
        const key = JSON.stringify([adm, s.busy, s.msg, s.prev]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        const dis = adm && !s.busy ? '' : 'disabled';
        const msg = s.msg ? `<div class="ex-note ${s.msg.startsWith('err:') ? 'bad' : ''}" data-role="bk-msg">${exEsc(s.msg.replace(/^(ok|err):/, ''))}</div>` : '';
        let prev = '';
        if (s.prev) {
          const ch = s.prev.changes || [];
          prev = `<div data-role="bk-prev"><b>${ch.length ? 'Import zmieni ' + ch.length + ' ustawień:' : 'Nic do zmiany: ustawienia z pliku są takie jak obecne.'}</b>`
            + (ch.length ? '<ul>' + ch.map(c => `<li>${exEsc(c.label)}: ${exEsc(c.now)} → <b>${exEsc(c.to)}</b></li>`).join('') + '</ul>' : '')
            + ((s.prev.extras || []).length ? `<div>Dodatkowo: ${exEsc(s.prev.extras.join(', '))}.</div>` : '')
            + ((s.prev.skipped || []).length ? `<div style="color:var(--muted);">Pominięto nieznane lub błędne: ${exEsc(s.prev.skipped.slice(0, 8).join(', '))}.</div>` : '')
            + `<div style="margin-top:8px;"><button class="btn" data-bk="apply" ${dis}>Wczytaj</button> <button class="btn" data-bk="cancel">Anuluj</button></div></div>`;
        }
        box.innerHTML = `<div style="color:var(--muted);font-size:13px;margin-bottom:8px;">Zapisz wszystkie ustawienia EMS do pliku albo wczytaj je z pliku (np. po przeinstalowaniu). Tryb próbny marki falownika nie jest przenoszony. Historia, hasła i programy falownika: Ustawienia → Kopia systemu. ${adm ? '' : 'Tylko dla administratora.'}</div>`
          + `<div><button class="btn" data-bk="export" ${dis}>Pobierz plik</button> <button class="btn" data-bk="import" ${dis}>Wczytaj z pliku…</button>`
          + `<input type="file" accept="application/json,.json" data-bk="file" style="display:none"></div>` + msg + prev;
        if (!box.dataset.exBound) {
          box.dataset.exBound = '1';
          const set = (o) => { Object.assign(this._bk, o); this._exBackup(); };
          box.addEventListener('click', async (ev) => {
            const b = ev.target.closest && ev.target.closest('[data-bk]'); if (!b || b.disabled || b.tagName === 'INPUT') return;
            const a = b.dataset.bk, st = this._bk;
            try {
              if (a === 'export') {
                set({ busy: true, msg: '' });
                const r = exResp(await exCall(this, 'settings_export', {}));
                const blob = new Blob([JSON.stringify(r, null, 2)], { type: 'application/json' });
                const url = URL.createObjectURL(blob), el = document.createElement('a');
                el.href = url; el.download = 'ems-ustawienia-' + String(r.exported_at || '').slice(0, 10) + '.json'; el.click();
                setTimeout(() => URL.revokeObjectURL(url), 2000);
                set({ busy: false, msg: 'ok:Zapisano plik z ustawieniami.' });
              } else if (a === 'import') {
                const f = box.querySelector('input[data-bk="file"]'); if (f) f.click();
              } else if (a === 'cancel') set({ prev: null, text: '', msg: '' });
              else if (a === 'apply') {
                set({ busy: true });
                const r = exResp(await exCall(this, 'settings_import', { data: JSON.parse(st.text), apply: true })) || {};
                set({ busy: false, prev: null, text: '', msg: (r.failed || []).length ? 'err:Część ustawień nie została zapisana: ' + r.failed.join(', ') : 'ok:Wczytano ustawienia.' });
              }
            } catch (e) { set({ busy: false, msg: 'err:' + exErr(e) }); }
          });
          box.addEventListener('change', async (ev) => {
            const f = ev.target; if (!f || f.dataset.bk !== 'file' || !f.files || !f.files[0]) return;
            try {
              const text = await f.files[0].text(); f.value = '';
              const r = exResp(await exCall(this, 'settings_import', { data: JSON.parse(text), apply: false })) || {};
              Object.assign(this._bk, { text, prev: r, msg: '' });
            } catch (e) { Object.assign(this._bk, { prev: null, msg: 'err:' + exErr(e) }); }
            this._exBackup();
          });
        }
      },
    });

    // =====================================================================
    //  PROFILE PRACY: zima / lato / urlop jednym kliknięciem, z podglądem zmian i powrotem do poprzednich ustawień
    // =====================================================================
    Object.assign(BmsPanel.prototype, {
      _exProf() {
        const box = this._el('exProfBox');
        if (!box || !this._tabNeeds('ems')) return;
        const s = this._exS().prof;
        if (!box.dataset.exBound) {
          box.dataset.exBound = '1';
          box.addEventListener('click', (ev) => {
            const b = ev.target && ev.target.closest ? ev.target.closest('[data-pf]') : null;
            if (!b || b.disabled) return;
            const a = b.dataset.pf, ps = this._exS().prof;
            if (a === 'pick') { ps.sel = ps.sel === b.dataset.id ? null : b.dataset.id; ps.msg = ''; this._exProf(); }
            else if (a === 'cancel') { ps.sel = null; this._exProf(); }
            else if (a === 'apply') this._exProfAct('profile_apply', { id: b.dataset.id });
            else if (a === 'revert') this._exProfAct('profile_revert', {});
            else if (a === 'reload') { ps.at = 0; this._exProf(); }
            else if (a === 'schedule') this._exProfAct('profile_schedule', { id: b.dataset.id, from: ps.dFrom, to: ps.dTo });
            else if (a === 'plan-clear') this._exProfAct('profile_schedule_clear', {});
            else if (a === 'save') this._exProfAct('profile_save', { name: ps.name, icon: ps.icon || undefined });
            else if (a === 'delete') this._exProfAct('profile_delete', { id: b.dataset.id });
          });
          // pola formularza zapisują wartość bez przerysowania (żeby nie gubić fokusu); data i ikona przerysowują, bo zmieniają stan przycisków
          const onField = (ev) => {
            const f = ev.target && ev.target.closest ? ev.target.closest('[data-pf-in]') : null;
            if (!f) return;
            const ps = this._exS().prof, k = f.dataset.pfIn;
            if (k === 'name') ps.name = String(f.value || '').slice(0, 24);
            else if (k === 'icon') ps.icon = String(f.value || '');
            else if (k === 'from') ps.dFrom = String(f.value || '');
            else if (k === 'to') ps.dTo = String(f.value || '');
            if (ev.type === 'change' && k !== 'name') this._exProf();
          };
          box.addEventListener('input', onField);
          box.addEventListener('change', onField);
        }
        if (!s.loading && !s.busy && Date.now() - s.at > 120000) this._exProfLoad();
        const key = JSON.stringify([s.at, s.err, s.sel, s.busy, s.msg, !!s.data, this._dgIsAdmin(), TC('text'), s.icon, s.dFrom, s.dTo]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        box.innerHTML = this._exProfHtml();
      },
      async _exProfLoad() {
        const s = this._exS().prof;
        s.loading = true;
        try { s.data = exResp(await exCall(this, 'profiles_get', {})) || null; s.err = ''; }
        catch (e) { s.err = exErr(e); }
        s.at = Date.now(); s.loading = false;
        this._exProf();
      },
      async _exProfAct(service, data) {
        const s = this._exS().prof;
        if (s.busy) return;
        s.busy = true; s.msg = ''; this._exProf();
        try {
          const r = exResp(await exCall(this, service, data)) || {};
          if (Array.isArray(r.profiles)) { s.data = { profiles: r.profiles, active: r.active || null, plan: r.plan || null, custom_limit: r.custom_limit, icons: r.icons, custom_keys: r.custom_keys }; s.at = Date.now(); }
          const nm = (s.data && s.data.active && s.data.active.name) || '';
          const planNm = (s.data && s.data.plan && s.data.plan.name) || '';
          if (service === 'profile_apply') s.msg = `ok:Profil „${nm}” włączony — zmieniono ${exFmt(r.changed, 0)} ustawień${(r.skipped || []).length ? `, pominięto ${r.skipped.length} (brak encji lub zapis nie zadziałał)` : ''}.`;
          else if (service === 'profile_revert') s.msg = `ok:Przywrócono ${exFmt(r.restored, 0)} ustawień${(r.kept || []).length ? `; ${r.kept.length} zostawiono, bo zmieniłeś je ręcznie` : ''}.`;
          else if (service === 'profile_save') { s.msg = r.replaced ? 'ok:Własny profil nadpisany bieżącymi ustawieniami.' : 'ok:Zapisano własny profil z bieżących ustawień.'; s.name = ''; }
          else if (service === 'profile_delete') s.msg = 'ok:Własny profil usunięty' + (r.dropped_plan ? ' razem z jego planem.' : '.');
          else if (service === 'profile_schedule') s.msg = `ok:Zaplanowano profil „${planNm}” od ${exDay(s.dFrom)} do ${exDay(s.dTo)} (włącza się sam, po ostatnim dniu wraca do poprzednich ustawień).`;
          else s.msg = 'ok:Plan profilu anulowany.';
          if (service !== 'profile_save') s.sel = null;
          if (service === 'profile_schedule') { s.dFrom = ''; s.dTo = ''; }
        } catch (e) { s.msg = 'err:' + exErr(e); }
        s.busy = false;
        this._exProf();
      },
      _exProfHtml() {
        const s = this._exS().prof;
        if (!s.data) {
          if (s.err) return `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać profili: ${exEsc(s.err)}</div><div class="ex-note">Wymaga integracji ze zmianą „profile pracy”.</div><button class="btn" data-pf="reload" style="margin-top:8px;">Spróbuj ponownie</button>`;
          return '<div class="chart-empty">Ładowanie…</div>';
        }
        const admin = this._dgIsAdmin();
        const profiles = (Array.isArray(s.data.profiles) ? s.data.profiles : []).filter((p) => p && p.id);
        const act = s.data.active && typeof s.data.active === 'object' ? s.data.active : null;
        const when = (iso) => { const d = new Date(iso); return isFinite(d) ? d.toLocaleString('pl-PL', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : ''; };
        const msg = s.msg ? (s.msg.startsWith('ok:') ? `<div class="ex-chip ok" style="display:block;border-radius:12px;padding:8px 12px;margin-bottom:10px;">${exEsc(s.msg.slice(3))}</div>`
          : `<div class="ex-chip bad" style="display:block;border-radius:12px;padding:8px 12px;margin-bottom:10px;">Nie udało się: ${exEsc(s.msg.slice(4))}</div>`) : '';
        const plan = s.data.plan && typeof s.data.plan === 'object' && s.data.plan.id && /^\d{4}-\d{2}-\d{2}$/.test(String(s.data.plan.from || '')) && /^\d{4}-\d{2}-\d{2}$/.test(String(s.data.plan.to || '')) ? s.data.plan : null;
        const planBanner = plan
          ? `<div data-role="profile-plan" style="background:var(--surface);border-radius:12px;padding:10px 12px;margin-bottom:12px;font-size:12px;line-height:1.5;">
              📅 ${plan.status === 'active' ? 'Trwa zaplanowany profil' : 'Zaplanowany profil'}: <b>${exEsc(plan.name || plan.id)}</b> od ${exEsc(exDay(plan.from))} do ${exEsc(exDay(plan.to))} (włącznie)${plan.status === 'active' ? '' : ' — włączy się sam pierwszego dnia'}. Po ostatnim dniu ustawienia wrócą do poprzednich.
              ${admin ? `<div style="margin-top:6px;"><button type="button" class="btn" data-pf="plan-clear" style="padding:6px 12px;font-size:12px;" ${s.busy ? 'disabled' : ''}>${plan.status === 'active' ? 'Zakończ teraz' : 'Anuluj plan'}</button></div>` : ''}</div>`
          : '';
        let banner = '';
        if (act) {
          const rs = (Array.isArray(act.restore) ? act.restore : []).map((r) => `<div style="color:var(--muted);">• ${exEsc(r.label)}: ${exEsc(r.now_text)} → ${exEsc(r.prev_text)}</div>`).join('');
          const ended = act.ended && act.ended.at;
          banner = `<div style="background:var(--surface);border-radius:12px;padding:10px 12px;margin-bottom:12px;font-size:12px;line-height:1.5;">
            ${ended ? `ℹ️ Profil <b>${exEsc(act.name || act.id)}</b> (od ${exEsc(when(act.since))}) przestał obowiązywać ${exEsc(when(act.ended.at))} — zmieniono ręcznie albo tryb wygasł sam.`
                    : `✅ Zastosowany profil: <b>${exEsc(act.name || act.id)}</b> (od ${exEsc(when(act.since))}).`}
            ${act.can_revert ? `<details style="margin-top:6px;"><summary style="cursor:pointer;">Co przywróci powrót do poprzednich ustawień</summary><div style="margin:4px 0 0 12px;">${rs}</div></details>
              <button type="button" class="btn" data-pf="revert" style="margin-top:8px;padding:8px 14px;flex-direction:row;gap:8px;" ${s.busy || !admin ? 'disabled' : ''}><span>↩️</span><span class="label">Wróć do ustawień sprzed profilu</span></button>` : ''}
          </div>`;
        }
        const chipRow = (list) => `<div style="display:flex;gap:8px;flex-wrap:wrap;">${list.map((p) => `<button type="button" class="btn" data-pf="pick" data-id="${exEsc(p.id)}" aria-pressed="${s.sel === p.id}"
            style="padding:10px 16px;flex-direction:row;gap:8px;${p.active ? 'outline:2px solid var(--green);' : (s.sel === p.id ? 'outline:2px solid var(--accent,#0a84ff);' : '')}"><span style="font-size:16px;">${exEsc(p.icon || '')}</span><span class="label">${exEsc(p.name)}${p.active ? ' ✓' : ''}</span></button>`).join('')}</div>`;
        const strat = profiles.filter((p) => p.group === 'strategy'), rest = profiles.filter((p) => p.group !== 'strategy');
        const head = (t) => `<div style="font-size:12px;color:var(--muted);margin:0 0 6px;">${t}</div>`;
        const chips = strat.length ? head('Strategia') + chipRow(strat) + `<div style="height:12px;"></div>` + head('Sezon i tryby') + chipRow(rest) : chipRow(rest);
        let prev = '';
        const todayIso = (() => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; })();
        const sel = profiles.find((p) => p.id === s.sel);
        if (sel) {
          const rows = (Array.isArray(sel.changes) ? sel.changes : []).map((c) => c.available
            ? `<tr><td>${exEsc(c.label)}</td><td style="text-align:right;color:var(--muted);">${exEsc(c.now_text)}</td><td style="text-align:right;${c.differs ? 'font-weight:700;' : 'color:var(--muted);'}">${exEsc(c.target_text)}${c.differs ? '' : ' (bez zmian)'}</td></tr>`
            : `<tr><td style="color:var(--muted);">${exEsc(c.label)}</td><td colspan="2" style="text-align:right;color:var(--orange);">brak encji — pominięte</td></tr>`).join('');
          prev = `<div data-role="profile-preview" style="margin-top:12px;border-top:1px solid var(--line);padding-top:10px;">
            <div style="font-size:12px;margin-bottom:8px;">${exEsc(sel.desc || '')}</div>
            <div style="overflow-x:auto;"><table style="width:100%;border-collapse:collapse;font-size:12px;"><thead><tr style="color:var(--muted);text-align:right;"><th style="text-align:left;font-weight:600;">Ustawienie</th><th style="font-weight:600;">Teraz</th><th style="font-weight:600;">Po profilu</th></tr></thead><tbody>${rows}</tbody></table></div>
            ${sel.nothing_to_change ? '<div class="ex-note">Wszystko jest już ustawione tak jak w tym profilu — nic się nie zmieni.</div>' : ''}
            ${admin ? '' : '<div class="ex-note" style="color:var(--orange);">Zmiana profilu wymaga konta administratora Home Assistant.</div>'}
            ${admin ? `<div data-role="profile-schedule" style="margin-top:12px;font-size:12px;"><div style="font-weight:600;margin-bottom:4px;">📅 Albo zaplanuj na daty (np. urlop)</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
                <label>od <input type="date" data-pf-in="from" value="${exEsc(s.dFrom)}" min="${exEsc(todayIso)}" style="padding:6px;border-radius:8px;"></label>
                <label>do <input type="date" data-pf-in="to" value="${exEsc(s.dTo)}" min="${exEsc(s.dFrom || todayIso)}" style="padding:6px;border-radius:8px;"></label>
                <button type="button" class="btn" data-pf="schedule" data-id="${exEsc(sel.id)}" style="padding:8px 14px;" ${s.busy || !s.dFrom || !s.dTo || s.dTo < s.dFrom ? 'disabled' : ''}>Zaplanuj</button></div>
              <div style="color:var(--muted);margin-top:4px;">Włączy się sam pierwszego dnia, a po ostatnim dniu wróci do poprzednich ustawień (i do poprzedniego profilu, jeśli jakiś był).</div></div>` : ''}
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
              <button type="button" class="btn" data-pf="apply" data-id="${exEsc(sel.id)}" style="padding:10px 16px;flex-direction:row;gap:8px;" ${s.busy || !admin ? 'disabled' : ''}><span>✅</span><span class="label">${s.busy ? 'Stosuję…' : `Zastosuj profil „${exEsc(sel.name)}”`}</span></button>
              <button type="button" class="btn" data-pf="cancel" style="padding:10px 16px;flex-direction:row;gap:8px;"><span class="label">Anuluj</span></button>
              ${admin && sel.custom ? `<button type="button" class="btn" data-pf="delete" data-id="${exEsc(sel.id)}" style="padding:10px 16px;flex-direction:row;gap:8px;" ${s.busy ? 'disabled' : ''}><span>🗑</span><span class="label">Usuń ten profil</span></button>` : ''}</div></div>`;
        }
        const nCustom = profiles.filter((p) => p.custom).length;
        const limit = Number.isFinite(Number(s.data.custom_limit)) ? Number(s.data.custom_limit) : 8;
        const icons = (Array.isArray(s.data.icons) ? s.data.icons : []).filter((x) => typeof x === 'string' && x.length <= 4);
        const saveForm = admin
          ? `<div data-role="profile-save" style="margin-top:14px;border-top:1px solid var(--line);padding-top:10px;font-size:12px;">
              <div style="font-weight:600;margin-bottom:4px;">💾 Zapisz bieżące ustawienia jako własny profil</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
                <input type="text" data-pf-in="name" maxlength="24" placeholder="Nazwa, np. Weekend" value="${exEsc(s.name)}" style="padding:8px;border-radius:8px;min-width:160px;">
                ${icons.length ? `<select data-pf-in="icon" style="padding:8px;border-radius:8px;">${icons.map((ic) => `<option value="${exEsc(ic)}" ${s.icon === ic ? 'selected' : ''}>${exEsc(ic)}</option>`).join('')}</select>` : ''}
                <button type="button" class="btn" data-pf="save" style="padding:8px 14px;" ${s.busy ? 'disabled' : ''}>Zapisz</button></div>
              <div style="color:var(--muted);margin-top:4px;">Zapamiętuję tylko zwykłe ustawienia (sprzedaż, ładowanie z sieci, rezerwa, ostrożność PV, progi SOC…) — bez godzin, prądów, mocy i zabezpieczeń. Ta sama nazwa nadpisuje profil. Własnych profili: ${nCustom} z ${limit}.</div></div>`
          : '';
        return `${msg}${planBanner}${banner}<div class="ex-note" style="margin:0 0 10px;font-size:12px;">Gotowe zestawy ustawień jednym kliknięciem. Najpierw zobaczysz, co dokładnie się zmieni; po zastosowaniu EMS zapamięta poprzednie wartości i możesz do nich wrócić.</div>${chips}${prev}${saveForm}
          <div class="ex-note">Profil zmienia tylko zwykłe ustawienia EMS (te same, które można zmienić ręcznie) — nie rusza godzin, prądów ani mocy falownika. Gdy ręcznie zmienisz którekolwiek ustawienie z profilu, profil uznaje się za zakończony.</div>`;
      },
    });

    // =====================================================================
    //  KREATOR INSTALACJI: sprawdzenie konfiguracji i podgląd komend BEZ wysyłania czegokolwiek do falownika
    // =====================================================================
    const EX_ST_ICON = { ok: '✅', warn: '⚠️', error: '❌' };

    Object.assign(BmsPanel.prototype, {
      _exWiz() {
        const box = this._el('exWizBox');
        if (!box || this._activeTab !== 'diag') return;
        const s = this._exS(), w = s.wiz;
        if (!box.dataset.exBound) {
          box.dataset.exBound = '1';
          box.addEventListener('click', (ev) => {
            const b = ev.target && ev.target.closest ? ev.target.closest('[data-ex]') : null;
            if (!b) return;
            if (b.dataset.ex === 'wiz-run') this._exWizRun();
            else if (b.dataset.ex === 'wiz-copy') this._exWizCopy();
          });
        }
        const key = JSON.stringify([w.state, w.err, w.data ? [w.data.summary, w.data.version, (w.data.checks || []).length] : null, TC('text')]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        const intro = 'Kreator sprawdza, czy integracja widzi encje falownika (tryb pracy, prąd ładowania, moc eksportu, TOU), czy działają ceny RCE i prognoza PV oraz co wykonałby każdy przycisk. <b>Niczego nie wysyła do falownika</b> — to tylko odczyt i podgląd.';
        const runBtn = (label) => `<button type="button" class="btn" data-ex="wiz-run" style="padding:10px 16px;flex-direction:row;gap:8px;" ${w.state === 'loading' ? 'disabled' : ''}><span>🧭</span><span class="label">${label}</span></button>`;
        if (w.state === 'idle') { box.innerHTML = `<div class="ex-note" style="margin:0 0 12px;font-size:12px;">${intro}</div>${runBtn('Sprawdź konfigurację')}`; return; }
        if (w.state === 'loading') { box.innerHTML = `<div class="chart-empty">Sprawdzam konfigurację…</div>`; return; }
        if (w.state === 'error') {
          box.innerHTML = `<div class="ex-chip bad" style="display:block;border-radius:12px;padding:10px 12px;margin-bottom:10px;">Nie udało się wykonać sprawdzenia: ${exEsc(w.err)}</div><div class="ex-note" style="margin:0 0 12px;">Kreator wymaga konta administratora Home Assistant i integracji w wersji z usługą <code>health_check</code>.</div>${runBtn('Spróbuj ponownie')}`;
          return;
        }
        const d = w.data || {}, sm = d.summary || {};
        const head = sm.ready
          ? `<span class="ex-chip ok">✅ gotowe do pracy</span>`
          : `<span class="ex-chip bad">❌ do poprawy: ${exEsc(sm.errors || 0)} błędów${sm.commands_failing ? `, ${exEsc(sm.commands_failing)} komend nie zadziała` : ''}</span>`;
        const chips = `<div class="ex-sum">${head}${sm.warnings ? `<span class="ex-chip warn">⚠ ${exEsc(sm.warnings)} uwag</span>` : ''}<span class="ex-chip">${exEsc(sm.ok || 0)} poprawnych</span>${d.version ? `<span class="ex-chip">wersja ${exEsc(d.version)}</span>` : ''}</div>`;
        const order = { error: 0, warn: 1, ok: 2 };
        const checks = (d.checks || []).slice().sort((a, b) => (order[a.status] ?? 3) - (order[b.status] ?? 3)).map((c) => `
          <div class="ex-chk"><span class="ic">${EX_ST_ICON[c.status] || '•'}</span><div><b>${exEsc(c.title)}</b><div>${exEsc(c.detail)}</div>${c.fix ? `<div class="fix">→ ${exEsc(c.fix)}</div>` : ''}</div></div>`).join('');
        const cmds = (d.commands || []).map((c) => `
          <details class="ex-cmd"${c.ok ? '' : ' open'}><summary><span>${c.ok ? '✅' : '❌'}</span><span>${exEsc(c.label)}</span></summary>
            ${c.error ? `<div class="st" style="color:var(--red);">${exEsc(c.error)}</div>` : ''}
            ${(c.steps || []).map((x) => `<div class="st">${x.exists ? '' : '⚠ '}<code>${exEsc(x.domain)}.${exEsc(x.domain === 'button' ? 'press' : 'set')}</code> → <code>${exEsc(x.entity_id)}</code>${x.value !== undefined && x.value !== null && x.value !== '' ? ` = <b>${exEsc(x.value)}</b>` : ''}</div>`).join('')}
          </details>`).join('');
        box.innerHTML = `${chips}${checks || '<div class="chart-empty">Brak wyników.</div>'}
          <div class="section-title" style="margin:16px 0 4px;padding-left:0;">Co zrobią przyciski (podgląd)</div>${cmds || '<div class="ex-note">Brak komend do wyświetlenia.</div>'}
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px;">${runBtn('Sprawdź ponownie')}
            <button type="button" class="btn" data-ex="wiz-copy" style="padding:10px 16px;flex-direction:row;gap:8px;"><span>📋</span><span class="label">Kopiuj raport</span></button></div>
          <div class="ex-note">Raport można wkleić znajomemu lub przy zgłaszaniu problemu — zawiera nazwy encji i wyniki testów, bez haseł i adresów.</div>`;
      },

      async _exWizRun() {
        const s = this._exS(), w = s.wiz;
        if (w.state === 'loading') return;
        w.state = 'loading'; w.err = ''; this._exWiz();
        try {
          const res = exResp(await exCall(this, 'health_check', {}));
          if (!res || !Array.isArray(res.checks)) throw new Error('nieprawidłowa odpowiedź integracji');
          w.data = res; w.state = 'done';
        } catch (e) { w.state = 'error'; w.err = exErr(e); }
        this._exWiz();
      },

      _exWizText() {
        const d = this._exS().wiz.data; if (!d) return '';
        const out = [`DecSpec EMS ${d.version || ''} — raport konfiguracji`, ''];
        (d.checks || []).forEach((c) => out.push(`[${String(c.status).toUpperCase()}] ${c.title}: ${c.detail}${c.fix ? ' → ' + c.fix : ''}`));
        out.push('', 'Komendy:');
        (d.commands || []).forEach((c) => {
          out.push(`${c.ok ? '[OK]' : '[BŁĄD]'} ${c.label}${c.error ? ' — ' + c.error : ''}`);
          (c.steps || []).forEach((x) => out.push(`    ${x.entity_id}${x.value !== undefined && x.value !== null && x.value !== '' ? ' = ' + x.value : ''}${x.exists ? '' : ' (brak encji)'}`));
        });
        return out.join('\n');
      },

      async _exWizCopy() {
        const txt = this._exWizText(); if (!txt) return;
        try {
          if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error('schowek niedostępny');
          await navigator.clipboard.writeText(txt);
          this._showToast('✅ Skopiowano raport');
        } catch (e) {
          this._showToast('❌ Nie udało się skopiować — ' + exErr(e), true);
        }
      },
    });

    // =====================================================================
    //  NOWOŚCI: nadpisanie planu, tabela planu godzina po godzinie, historia SOC (zakładka EMS)
    //           porównanie taryf i symulacja roczna (Analizy i narzędzia)
    //  Dane liczy integracja (sensor „Widok planu”, usługi analysis_get/analysis_set, override_set/override_clear).
    // =====================================================================
    const PLUS_CSS = `
      .px-dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px; vertical-align:-1px; }
      .px-dot.ok { background:var(--green,#34c759); } .px-dot.mid { background:#f5a623; } .px-dot.bad { background:var(--red,#ff453a); }
      .px-match { font-size:12.5px; margin:8px 0; color:var(--muted); } .px-match b { color:var(--text,inherit); } .px-mleg { margin-left:8px; white-space:nowrap; }
      .px-note { font-size:11px; color:var(--muted); line-height:1.5; margin-top:8px; }
      .px-q-row { border-top:0.5px solid var(--line); border-radius:10px; }
      .px-q-row:first-child { border-top:0; }
      .px-q-row.on { background:rgba(255,159,10,.14); border-top-color:transparent; box-shadow:inset 3px 0 0 var(--orange,#ff9f0a); margin:2px 0; }
      .px-q-hd { display:flex; align-items:center; gap:12px; padding:12px 8px; cursor:pointer; }
      .px-q-ic { width:36px; height:36px; border-radius:8px; display:flex; align-items:center; justify-content:center; flex:none; background:rgba(128,128,128,.14); color:var(--muted); }
      .px-q-row.on .px-q-ic { background:var(--orange,#ff9f0a); color:#fff; }
      .px-q-tx { flex:1; min-width:0; display:flex; flex-direction:column; gap:2px; }
      .px-q-tx b { font-size:14px; font-weight:600; color:var(--text); }
      .px-q-tx small { font-size:12px; color:var(--muted); line-height:1.35; }
      .px-q-row.on .px-q-tx small { color:var(--orange,#ff9f0a); font-weight:600; }
      .px-q-chev { color:var(--muted); font-size:14px; flex:none; }
      .px-q-end { padding:6px 12px; font-size:12px; flex:none; }
      .px-q-bd { padding:0 8px 12px 56px; }
      .px-q-bd[hidden] { display:none; }
      .px-q-ch { display:grid; gap:6px; }
      .px-q-ch .btn { padding:10px 0; }
      .px-q-sl { display:flex; justify-content:space-between; font-size:13px; color:var(--muted); margin-bottom:4px; }
      .px-q-sl b { color:var(--text); }
      .px-fold > summary { cursor:pointer; padding:10px 4px; font-weight:600; font-size:13px; color:var(--text); list-style:none; }
      .px-fold > summary::before { content:"▸ "; color:var(--muted); } .px-fold[open] > summary::before { content:"▾ "; }
      .px-row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; padding:8px 0; border-bottom:1px solid var(--line); }
      .px-row:last-child { border-bottom:none; }
      .px-row .nm { flex:1; min-width:150px; font-size:13px; color:var(--text); }
      .px-row .nm small { display:block; font-size:11px; color:var(--muted); }
      .px-row select, .px-row input { background:var(--surface); color:var(--text); border:1px solid var(--line); border-radius:10px; padding:7px 8px; font-size:13px; }
      .px-row input[type=number] { width:84px; }
      .px-row input[type=text] { width:120px; }
      .px-ovr { display:flex; justify-content:space-between; align-items:center; gap:10px; padding:8px 12px; margin-bottom:8px; border-radius:12px; background:rgba(10,132,255,.12); font-size:13px; color:var(--text); }
      .px-tbl-wrap { overflow-x:auto; -webkit-overflow-scrolling:touch; }
      table.px-tbl { width:100%; border-collapse:collapse; font-size:12px; min-width:520px; }
      table.px-tbl th { text-align:right; font-weight:500; color:var(--muted); padding:6px 6px; border-bottom:1px solid var(--line); white-space:nowrap; }
      table.px-tbl td { text-align:right; padding:5px 6px; border-bottom:1px solid var(--line); color:var(--text2); white-space:nowrap; }
      table.px-tbl th:first-child, table.px-tbl td:first-child, table.px-tbl th:nth-child(2), table.px-tbl td:nth-child(2) { text-align:left; }
      table.px-tbl.sim { min-width:0; table-layout:auto; }
      table.px-tbl.sim th, table.px-tbl.sim td { padding:6px 4px; }
      table.px-tbl.sim th:first-child, table.px-tbl.sim td:first-child { white-space:normal; width:100%; }
      table.px-tbl.sim th:nth-child(n+2), table.px-tbl.sim td:nth-child(n+2) { text-align:right; white-space:nowrap; }
      @media (max-width: 340px) {
        table.px-tbl.sim { font-size:10.5px; }
        table.px-tbl.sim th, table.px-tbl.sim td { padding:5px 2px; }
        table.px-tbl.sim th:first-child, table.px-tbl.sim td:first-child { overflow-wrap:anywhere; }
      }
      table.px-tbl tr.day td { background:var(--surface); color:var(--text); font-weight:600; text-align:left; }
      table.px-tbl tr.peak td:first-child { box-shadow: inset 3px 0 0 var(--orange); }
      table.px-tbl tr.tot td { font-weight:600; color:var(--text); border-bottom:none; }
      .px-act { display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; }
      /* tabela planu na wąskim ekranie (telefon): każda godzina to dwa wiersze, żeby były widoczne WSZYSTKIE kolumny bez przewijania w bok */
      .px-tbl-wrap.px-plan { container-type:inline-size; }
      @container (max-width: 560px) {
        table.px-tbl.plan { min-width:0 !important; display:block; font-size:12px; }
        table.px-tbl.plan thead { display:none; }
        table.px-tbl.plan tbody { display:block; }
        table.px-tbl.plan tr { display:block; border-bottom:1px solid var(--line); }
        table.px-tbl.plan tr.day td { display:block; border:0; padding:6px 8px; }
        table.px-tbl.plan tr:not(.day):not(.tot) { display:grid; grid-template-columns:60px repeat(5, minmax(0, 1fr)); column-gap:4px; align-items:center; padding:5px 0 6px; }
        table.px-tbl.plan tr:not(.day):not(.tot) td { display:block; border:0; padding:0; text-align:left; white-space:nowrap; min-width:0; }
        table.px-tbl.plan tr:not(.day):not(.tot) td:nth-child(1) { grid-area:1 / 1 / 3 / 2; font-weight:600; color:var(--text); padding-left:6px; }
        table.px-tbl.plan tr:not(.day):not(.tot) td:nth-child(2) { grid-area:1 / 2 / 2 / 5; overflow:hidden; text-overflow:ellipsis; }
        table.px-tbl.plan tr:not(.day):not(.tot) td:nth-child(8) { grid-area:1 / 5 / 2 / 7; text-align:right; font-weight:600; padding-right:6px; }
        table.px-tbl.plan tr:not(.day):not(.tot) td:nth-child(n+3):nth-child(-n+7) { grid-row:2; font-size:11px; overflow:hidden; text-overflow:ellipsis; }
        table.px-tbl.plan td:nth-child(3) { grid-column:2; } table.px-tbl.plan td:nth-child(4) { grid-column:3; } table.px-tbl.plan td:nth-child(5) { grid-column:4; }
        table.px-tbl.plan td:nth-child(6) { grid-column:5; } table.px-tbl.plan td:nth-child(7) { grid-column:6; }
        table.px-tbl.plan td[data-l]::before { content:attr(data-l) ' '; color:var(--muted); font-weight:400; }
        table.px-tbl.plan td.px-socm::before { content:none; }
        table.px-tbl.plan tr.tot { display:flex; flex-wrap:wrap; gap:2px 12px; padding:8px 6px; }
        table.px-tbl.plan tr.tot td { display:block; border:0; padding:0; text-align:left; white-space:normal; }
        table.px-tbl.plan tr.tot td:empty { display:none; }
        table.px-tbl.plan.hist tr:not(.day):not(.tot) { grid-template-columns:44px minmax(0,1.3fr) minmax(0,1.2fr) minmax(0,1fr) minmax(0,1.1fr) minmax(0,.8fr); column-gap:3px; }
      }
      /* bardzo wąsko (telefon z menu z boku): węższa kolumna godziny i mniejsze liczby, nic nie jest ucinane */
      @container (max-width: 330px) {
        table.px-tbl.plan tr:not(.day):not(.tot) { grid-template-columns:56px repeat(5, minmax(0, auto)); justify-content:space-between; column-gap:2px; }
        table.px-tbl.plan.hist tr:not(.day):not(.tot) { grid-template-columns:42px repeat(5, minmax(0, auto)); justify-content:space-between; column-gap:2px; }
        table.px-tbl.plan tr:not(.day):not(.tot) td:nth-child(n+3):nth-child(-n+7) { font-size:10px; }
        table.px-tbl.plan td[data-l]::before { font-size:9px; }
      }
      .px-act.grid { background:rgba(10,132,255,.16); color:#0a84ff; }
      .px-act.gridhome { background:rgba(10,132,255,.10); color:#64a8ff; }
      .px-act.hold { background:rgba(175,82,222,.16); color:#af52de; }
      .px-act.sell { background:rgba(255,159,10,.18); color:var(--orange); }
      .px-act.pv { background:rgba(48,209,88,.16); color:var(--green); }
      .px-act.home { background:var(--surface); color:var(--text2); }
      .px-act.idle { background:transparent; color:var(--muted); }
      .px-neg { color:var(--green); } .px-pos { color:var(--red); }
      .px-hist svg { width:100%; height:auto; display:block; }
      .px-best td { font-weight:600; color:var(--green) !important; }
      .mp-whatsnew { padding:12px 14px; margin-bottom:10px; border-radius:14px; background:var(--card); border:1px solid var(--accent,#0a84ff); font-size:13px; color:var(--text); }
      .mp-whatsnew ul { margin:6px 0; padding-left:18px; }
      .mp-today { padding:10px 14px; margin-bottom:10px; border-radius:14px; background:var(--card); border:1px solid var(--line); font-size:14px; color:var(--text); }
      .mp-bill { display:grid; grid-template-columns:repeat(auto-fit,minmax(120px,1fr)); gap:8px; margin-bottom:10px; }
      .mp-bill > div { padding:9px 12px; border-radius:14px; background:var(--card); border:1px solid var(--line); }
      .mp-bill small { display:block; font-size:11px; color:var(--muted); }
      .mp-bill b { font-size:18px; font-variant-numeric:tabular-nums; color:var(--text); }
      .mp-bill b.pos { color:var(--green); } .mp-bill b.neg { color:var(--red); }
      .mp-chips { display:flex; gap:6px; flex-wrap:wrap; margin-bottom:10px; }
      .mp-chip { display:inline-flex; gap:8px; align-items:center; padding:5px 6px 5px 12px; border-radius:999px; background:rgba(10,132,255,.12); font-size:12px; }
      .mp-chip button { border:0; background:transparent; color:var(--muted); font-size:14px; cursor:pointer; padding:0 6px; }
    `;
    const pxKind = { charge: 'Ładuj z sieci', no_sell: 'Nie sprzedawaj z baterii', no_grid: 'Nie ładuj z sieci' };
    const pxDayLabel = (iso) => {
      const t = new Date(); const p = (d) => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
      const tm = new Date(t.getTime() + 86400000);
      const yd = new Date(t.getTime() - 86400000); if (iso === p(yd)) return 'Wczoraj'; if (iso === p(t)) return 'Dziś'; if (iso === p(tm)) return 'Jutro'; return iso;
    };
    const pxZl = (v, sign) => { const n = exNum(v); if (n === null) return '—'; const a = Math.abs(n).toFixed(2).replace('.', ','); return (sign ? (n > 0 ? '+' : n < 0 ? '−' : '') : (n < 0 ? '−' : '')) + a + ' zł'; };
    const pxZl0 = (v) => { const n = exNum(v); if (n === null) return '—'; return (n < 0 ? '−' : '') + String(Math.round(Math.abs(n))).replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + ' zł'; };
    const pxPrice = (v) => (exNum(v) === null ? '—' : exNum(v).toFixed(2).replace('.', ','));

    Object.assign(BmsPanel.prototype, {
      _exPx() {
        const s = this._exS();
        if (!s.px) s.px = { ovr: { charge: { h: 2, t: 80 }, no_sell: { h: 4 }, no_grid: { h: 8 } }, an: { data: null, at: 0, loading: false, err: '' } };
        return s.px;
      },
      _exPlus() {
        const root = this.shadowRoot; if (!root) return;
        if (!root.getElementById('exPlusStyle')) { const st = document.createElement('style'); st.id = 'exPlusStyle'; st.textContent = PLUS_CSS; root.appendChild(st); }
        if (this._tabNeeds('stats')) { this._safe(() => this._statsModels()); this._safe(() => this._statsAccuracy()); }
        if (this._tabNeeds('ems') || this._tabNeeds('charts')) {
          this._safe(() => this._exQuick());
          this._safe(() => this._exOvr());
          this._safe(() => this._exTable());
          this._safe(() => this._exDay());
        }
        if (this._activeTab === 'tools') this._safe(() => this._exAnalysis());
        this._safe(() => this._exMain());
        this._safe(() => this._quickBadge());
        if (this._quickOpen) this._safe(() => this._exQuick());
      },

      // ------------------------------------------------------------ ekran główny: rachunek dnia i znaczniki aktywnych nadpisań
      _exMain() {
        const box = this._el('exMainBox'); if (!box || !this._tileOn('main-plan')) return;
        const a = this._pvAttrs ? this._pvAttrs() : {};
        const ps = this._hass.states[this._eid('sensor', 'profit_today')];
        const pa = (ps && ps.attributes) || {};
        const day = (pa.sums && pa.sums.day) || null;
        const sv = pa.extras && pa.extras.day && pa.extras.day.savings;
        const ovr = Array.isArray(a.overrides) ? a.overrides : [];
        const todayText = String(a.today_text || '');
        let wnSeen = '';
        try { wnSeen = localStorage.getItem(WN_KEY) || ''; } catch (e) { /* brak pamięci przeglądarki */ }
        const wn = WHATS_NEW[BMS_INFO.card] && wnSeen !== BMS_INFO.card ? WHATS_NEW[BMS_INFO.card] : null;
        const key = JSON.stringify([day, sv, ovr.map(o => o.id), todayText, !!wn]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        const zl = (v) => { const n = exNum(v); return n === null ? '—' : (n < 0 ? '−' : '') + Math.abs(n).toFixed(2).replace('.', ',') + ' zł'; };
        const tile = (l, v, cls) => `<div><small>${exEsc(l)}</small><b class="${cls || ''}">${v}</b></div>`;
        let bill = '';
        if (day) {
          const net = exNum(day.net), sav = sv && exNum(sv.saving);
          bill = '<div class="mp-bill">'
            + (sav !== null && sav !== undefined ? tile('Dziś oszczędzone', (sav >= 0 ? '+' : '') + zl(sav), sav >= 0 ? 'pos' : 'neg') : '')
            + tile('Sprzedałem dziś', zl(day.revenue), 'pos')
            + tile('Kupiłem dziś', zl(day.cost))
            + (sv && exNum(sv.without_cost) !== null ? tile('Bez PV i baterii byłoby', zl(sv.without_cost)) : (net !== null ? tile('Saldo dziś', zl(net), net >= 0 ? 'pos' : 'neg') : ''))
            + '</div>';
        }
        const chips = ovr.length ? '<div class="mp-chips">' + ovr.map(o => `<span class="mp-chip">🧭 ${exEsc(o.text || pxKind[o.kind] || o.kind)}<button type="button" data-mp-del="${exEsc(o.id)}" aria-label="Usuń nadpisanie" title="Usuń"${o.rule ? ' hidden' : ''}>✕</button></span>`).join('') + '</div>' : '';
        const sentence = todayText ? `<div class="mp-today" data-role="plan-today">🗓️ ${exEsc(todayText)}</div>` : '';
        const wnHtml = wn ? `<div class="mp-whatsnew" data-role="whatsnew"><b>Nowości w wersji ${exEsc(BMS_INFO.card)}</b><ul>${wn.items.map(([t, d]) => `<li><b>${exEsc(t)}.</b> ${exEsc(d)}</li>`).join('')}</ul><div>${exEsc(wn.check || '')}</div><button type="button" class="btn" data-mp-wn="1" style="margin-top:8px;padding:7px 14px;">Rozumiem</button></div>` : '';
        box.innerHTML = wnHtml + sentence + bill + chips;
        if (!box.dataset.exBound) {
          box.dataset.exBound = '1';
          box.addEventListener('click', async (ev) => {
            const w = ev.target.closest && ev.target.closest('[data-mp-wn]');
            if (w) { try { localStorage.setItem(WN_KEY, BMS_INFO.card); } catch (e) { /* bez zapisu pokaże się ponownie */ } box.dataset.exKey = ''; this._exMain(); return; }
            const t = ev.target.closest && ev.target.closest('[data-mp-del]'); if (!t) return;
            try {
              await exCall(this, 'override_clear', { id: t.dataset.mpDel }); this._showToast('✅ Usunięto nadpisanie');
              box.dataset.exKey = '';
              setTimeout(() => this._exMain(), 1200);
            } catch (e) { this._showToast('❌ ' + exErr(e), true); }
          });
        }
      },

      // ------------------------------------------------------------ szybkie akcje (zakładka Plan): ignoruj plan, doładuj, sprzedaj, blokada PV
      // ilość uruchomionych szybkich akcji (plakietka przy ⚡ w nagłówku)
      _quickActiveCount() {
        const a = this._pvAttrs ? this._pvAttrs() : {};
        const qk = (a.quick && typeof a.quick === 'object') ? a.quick : {};
        return (a.pause && a.pause.active ? 1 : 0) + (qk.sell && qk.sell.active ? 1 : 0) + (qk.pv && qk.pv.active ? 1 : 0)
          + ((Array.isArray(a.overrides) ? a.overrides : []).some(o => o && o.kind === 'charge' && !o.rule) ? 1 : 0);
      },
      _quickBadge() {
        const n = this._quickActiveCount(), b = this._el('quickN'), btn = this._el('quickBtn');
        if (b) { b.hidden = n === 0; b.textContent = String(n); }
        if (btn) { btn.style.borderColor = n ? 'var(--accent, #ff9f0a)' : ''; btn.style.boxShadow = n ? '0 0 0 3px rgba(255,159,10,.18)' : ''; }
      },
      // wiersze rysują się w kafelku zakładki Plan i w oknie ⚡ w nagłówku
      _exQuick() {
        ['exQuickBox', 'exQuickPop'].forEach((id) => { const b = this._el(id); if (b) this._exQuickInto(b); });
      },
      _exQuickInto(box) {
        const px = this._exPx();
        if (!px.q) px.q = { open: '', target: 50 };
        const a = this._pvAttrs ? this._pvAttrs() : {};
        const pz = (a.pause && typeof a.pause === 'object') ? a.pause : {};
        const qk = (a.quick && typeof a.quick === 'object') ? a.quick : {};
        const chg = (Array.isArray(a.overrides) ? a.overrides : []).find(o => o && o.kind === 'charge' && !o.rule);
        const hmOf = (ts) => { const d = new Date(Number(ts) * 1000); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
        const lbl = (h) => (Number(h) < 1 ? Math.round(Number(h) * 60) + ' min' : Number(h) + ' h');
        const opt = (arr, d) => (Array.isArray(arr) && arr.length ? arr : d);
        const rows = [
          { id: 'plan', icon: 'M10 4H6v16h4V4zm8 0h-4v16h4V4z', title: 'Ignoruj plan', sub: 'EMS nie zmienia ustawień falownika', on: !!pz.active,
            onSub: 'Plan ignorowany do ' + (pz.until_hm || '') + (pz.next_day ? ' jutro' : ''), end: 'plan', opts: opt(pz.options, [4, 8, 12, 24]), svc: 'plan_pause_set', arg: 'hours' },
          { id: 'charge', icon: 'M7 2v11h3v9l7-12h-4l4-8z', title: 'Doładuj z sieci', sub: 'Do wybranego poziomu, potem samo się kończy', on: !!chg,
            onSub: chg ? String(chg.text || 'Ładowanie z sieci').replace(/^Ręczne nadpisanie: /, '') : '', end: 'charge' },
          { id: 'sell', icon: 'M13 2L3 14h8l-1 8 10-12h-8z', title: 'Sprzedaj z baterii', sub: 'Teraz, zatrzyma się na progu SOC', on: !!(qk.sell && qk.sell.active),
            onSub: 'Sprzedaż do ' + ((qk.sell && qk.sell.until_hm) || ''), end: 'sell', opts: opt(qk.sell && qk.sell.options, [0.5, 1, 2, 3]), svc: 'quick_set', kind: 'sell' },
          { id: 'pv', icon: 'M17 6h-1V4h-4v2H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V8a2 2 0 00-2-2zM3 3l18 18', title: 'Zablokuj ładowanie z PV', sub: 'PV idzie do domu i sieci', on: !!(qk.pv && qk.pv.active),
            onSub: 'Blokada do ' + ((qk.pv && qk.pv.until_hm) || ''), end: 'pv', opts: opt(qk.pv && qk.pv.options, [1, 2, 3, 4, 6]), svc: 'quick_set', kind: 'pv' },
        ].filter(r => !(qk[r.id] && qk[r.id].off));
        const key = JSON.stringify([rows.map(r => [r.on, r.onSub]), px.q.open, TC('text'), a.charge_speed_kw, px.q.open === 'charge' ? this._num('soc') : 0]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        const soc = this._num('soc'), rs = this._hass && this._hass.states[this._eid('sensor', 'reserve_soc')];
        const cap = rs && rs.attributes ? Number(rs.attributes.capacity_kwh) : NaN;
        const est = (t) => { if (!isFinite(cap) || cap <= 0 || typeof soc !== 'number' || t <= soc) return ''; const kwh = (t - soc) / 100 * cap / 0.9; const kw = Number(a.charge_speed_kw), mins = kw > 0 ? (Math.max(0, Math.min(t, 95) - soc) + 2 * Math.max(0, t - Math.max(soc, 95))) / 100 * cap / kw * 60 : 0;
          const end = mins ? hmOf((Math.floor((Date.now() / 1000 + mins * 60) / 300) + 1) * 300) : '';
          return (end ? 'Gotowe ok. ' + end + '. ' : '') + 'Z sieci ok. ' + kwh.toFixed(1).replace('.', ',') + ' kWh. Kończy się samo po osiągnięciu celu.'; };
        box._est = est;                       // nasłuch suwaka jest podpięty raz, a SOC i moc się zmieniają
        box.innerHTML = rows.map(r => {
          const body = r.id === 'charge'
            ? `<div class="px-q-sl"><span>Doładuj do</span><b id="exQv">${px.q.target}%</b></div><input type="range" id="exQr" min="30" max="100" step="5" value="${px.q.target}" style="width:100%" /><div class="px-note" id="exQe" style="margin:6px 0;">${exEsc(est(px.q.target))}</div><button class="btn" data-q-chg="1" style="width:100%;padding:10px 0;">Ładuj do <span id="exQb">${px.q.target}</span>%</button>`
            : `<div class="px-q-ch" style="grid-template-columns:repeat(${r.opts.length},minmax(0,1fr));">${r.opts.map(h => `<button class="btn" data-q-do="${r.id}" data-q-h="${exEsc(h)}">${exEsc(lbl(h))}</button>`).join('')}</div>`;
          return `<div class="px-q-row${r.on ? ' on' : ''}"><div class="px-q-hd" data-q-hd="${r.id}" role="button" tabindex="0" aria-expanded="${px.q.open === r.id}">`
            + `<span class="px-q-ic"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${r.icon}"/></svg></span>`
            + `<span class="px-q-tx"><b>${exEsc(r.title)}</b><small>${exEsc(r.on ? r.onSub : r.sub)}</small></span>`
            + (r.on ? `<button class="btn px-q-end" data-q-end="${r.end}">Zakończ</button>` : '<span class="px-q-chev" aria-hidden="true">▾</span>')
            + `</div><div class="px-q-bd" ${px.q.open === r.id ? '' : 'hidden'}>${body}</div></div>`;
        }).join('');
        if (!box.dataset.exBound) {
          box.dataset.exBound = '1';
          box.addEventListener('input', (ev) => {
            if (ev.target && ev.target.id === 'exQr') {
              px.q.target = Number(ev.target.value);
              const v = box.querySelector('#exQv'), b = box.querySelector('#exQb'), e = box.querySelector('#exQe');
              if (v) v.textContent = px.q.target + '%'; if (b) b.textContent = px.q.target; if (e) e.textContent = box._est(px.q.target);
            }
          });
          box.addEventListener('click', async (ev) => {
            const t = ev.target, end = t.closest && t.closest('[data-q-end]'), doit = t.closest && t.closest('[data-q-do]'), chgB = t.closest && t.closest('[data-q-chg]'), hd = t.closest && t.closest('[data-q-hd]');
            const done = (msg) => { px.q.open = ''; box.dataset.exKey = ''; this._showToast(msg); setTimeout(() => this._exPlus(), 1200); };
            try {
              if (end) {
                const k = end.dataset.qEnd;
                if (k === 'plan') await exCall(this, 'plan_pause_clear', {});
                else if (k === 'charge') { const cur = this._pvAttrs ? this._pvAttrs() : {}; const o = (Array.isArray(cur.overrides) ? cur.overrides : []).find(x => x && x.kind === 'charge' && !x.rule); await exCall(this, 'override_clear', o ? { id: o.id } : {}); }
                else await exCall(this, 'quick_clear', { kind: k });
                done('✅ Zakończono');
              } else if (doit) {
                const r = rows.find(x => x.id === doit.dataset.qDo), h = doit.dataset.qH;
                if (r.id === 'plan') await exCall(this, 'plan_pause_set', { hours: String(h) });
                else await exCall(this, 'quick_set', { kind: r.kind, hours: Number(h) });
                done('✅ ' + r.title + ': ' + lbl(h));
              } else if (chgB) {
                await exCall(this, 'override_set', { kind: 'charge', hours: 6, target: px.q.target, until_target: true });
                done('✅ Ładowanie z sieci do ' + px.q.target + '%');
              } else if (hd) {
                px.q.open = px.q.open === hd.dataset.qHd ? '' : hd.dataset.qHd;
                box.dataset.exKey = ''; this._exQuick();
              }
            } catch (e) { this._showToast('❌ ' + exErr(e), true); }
          });
          box.addEventListener('keydown', (ev) => { if ((ev.key === 'Enter' || ev.key === ' ') && ev.target.dataset && ev.target.dataset.qHd) { ev.preventDefault(); ev.target.click(); } });
        }
      },

      // ------------------------------------------------------------ ręczne nadpisanie planu (14)
      _exOvr() {
        const box = this._el('exOvrBox'); if (!box) return;
        const px = this._exPx();
        const a = this._pvAttrs ? this._pvAttrs() : {};
        const list = Array.isArray(a.overrides) ? a.overrides : [];
        const manual = list.filter(o => o && !o.rule);
        const rules = Array.isArray(a.week_rules) ? a.week_rules.filter(Boolean) : [];
        const admin = this._dgIsAdmin();
        if (!px.week) px.week = { kind: 'no_sell', days: [0, 1, 2, 3, 4], start: '17:00', end: '21:00', target: 80 };
        const key = JSON.stringify([list.map(o => o.id), rules, admin, px.week.kind, TC('text')]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        const sel = (k, opts, cur) => `<select data-px-h="${k}">${opts.map(h => `<option value="${h}" ${Number(cur) === h ? 'selected' : ''}>${h} h</option>`).join('')}</select>`;
        const row = (k, name, hint, opts, extra) => `<div class="px-row"><div class="nm">${exEsc(name)}<small>${exEsc(hint)}</small></div>${sel(k, opts, px.ovr[k].h)}${extra || ''}<button class="btn" data-px-set="${k}" style="padding:7px 14px;">Ustaw</button></div>`;
        const wk = px.week, dayNames = ['pn', 'wt', 'śr', 'cz', 'pt', 'so', 'nd'];
        const weekly = '<div class="px-sec" style="margin-top:14px;font-weight:600;">Reguły tygodniowe</div>'
          + '<div class="px-note">Powtarzają się co tydzień. Ręczne nadpisanie ma pierwszeństwo. Godzina „do” wcześniejsza niż „od” = przez północ.</div>'
          + (rules.length ? rules.map(r => `<div class="px-ovr px-rule" style="${r.on ? '' : 'opacity:.55;'}"><span>🔁 ${exEsc(r.text)}${r.last ? `<small style="display:block;color:var(--muted);">Ostatnio: ${exEsc(r.last)}</small>` : ''}</span>`
              + (admin ? `<span style="display:flex;gap:6px;white-space:nowrap;"><button class="btn" data-wk-on="${exEsc(r.id)}" style="padding:5px 10px;">${r.on ? 'Wyłącz' : 'Włącz'}</button><button class="btn" data-wk-del="${exEsc(r.id)}" style="padding:5px 10px;">Usuń</button></span>` : '') + '</div>').join('')
            : '<div class="px-note">Brak reguł.</div>')
          + (!admin ? '' : `<div class="px-row"><div class="nm">Akcja</div><select data-wk="kind">${[['charge', 'Ładuj z sieci'], ['no_sell', 'Nie sprzedawaj'], ['no_grid', 'Nie ładuj z sieci']].map(([k, l]) => `<option value="${k}"${wk.kind === k ? ' selected' : ''}>${l}</option>`).join('')}</select>`
              + (wk.kind === 'charge' ? `<span style="font-size:12px;color:var(--muted);">do</span><input type="number" min="5" max="100" step="5" data-wk="target" value="${exEsc(wk.target)}" /><span style="font-size:12px;color:var(--muted);">%</span>` : '') + '</div>'
            + `<div class="px-row" style="flex-wrap:wrap;">${dayNames.map((d, i) => `<label style="display:inline-flex;gap:4px;align-items:center;font-size:13px;"><input type="checkbox" data-wk-day="${i}"${wk.days.includes(i) ? ' checked' : ''}/>${d}</label>`).join('')}</div>`
            + `<div class="px-row"><div class="nm">Godziny</div><input type="time" data-wk="start" value="${exEsc(wk.start)}" /><span style="color:var(--muted);">–</span><input type="time" data-wk="end" value="${exEsc(wk.end)}" /><button class="btn" data-wk-add="1" style="padding:7px 14px;">Dodaj regułę</button></div>`);
        box.innerHTML = (list.length ? list.map(o => `<div class="px-ovr"><span>🧭 ${exEsc(o.text || pxKind[o.kind] || o.kind)}</span>${o.rule ? '' : `<button class="btn" data-px-del="${exEsc(o.id)}" style="padding:5px 12px;">Usuń</button>`}</div>`).join('')
            + (manual.length > 1 ? '<div style="text-align:right;margin-bottom:6px;"><button class="btn" data-px-del="*" style="padding:5px 12px;">Usuń wszystkie</button></div>' : '') : '')
          + row('charge', 'Ładuj z sieci teraz', 'Do wybranego poziomu SOC, potem ładowanie samo się kończy.', [1, 2, 3, 4, 6, 8],
            `<span style="font-size:12px;color:var(--muted);">do</span><input type="number" min="5" max="100" step="5" value="${exEsc(px.ovr.charge.t)}" data-px-t="charge" /><span style="font-size:12px;color:var(--muted);">%</span>`)
          + row('no_sell', 'Nie sprzedawaj z baterii', 'Plan nie sprzeda energii z baterii przez ten czas.', [2, 4, 8, 12, 24, 48])
          + row('no_grid', 'Nie ładuj z sieci', 'Plan i harmonogram nie włączą ładowania z sieci przez ten czas.', [4, 8, 12, 24, 48])
          + '<div class="px-note">Nadpisanie wygasa samo, a „nie sprzedawaj” i „nie ładuj z sieci” obowiązują w całym czasie ich trwania (plan nie proponuje wtedy sprzedaży / ładowania z sieci). Zabezpieczenia (zakaz sprzedaży energii z sieci, minimalny SOC) działają nadal.</div>'
          + weekly;
        if (!box.dataset.exBound) {
          box.dataset.exBound = '1';
          box.addEventListener('change', (ev) => {
            const h = ev.target && ev.target.dataset && ev.target.dataset.pxH, t = ev.target && ev.target.dataset && ev.target.dataset.pxT;
            if (h) px.ovr[h].h = Number(ev.target.value);
            if (t) px.ovr[t].t = Number(ev.target.value);
            const k = ev.target && ev.target.dataset && ev.target.dataset.wk, d = ev.target && ev.target.dataset && ev.target.dataset.wkDay;
            if (k) { px.week[k] = k === 'target' ? Number(ev.target.value) : ev.target.value; if (k === 'kind') { box.dataset.exKey = ''; this._exOvr(); } }
            if (d !== undefined && d !== null) { const n = Number(d); px.week.days = px.week.days.filter(x => x !== n).concat(ev.target.checked ? [n] : []).sort(); }
          });
          box.addEventListener('click', async (ev) => {
            const set = ev.target.closest && ev.target.closest('[data-px-set]'), del = ev.target.closest && ev.target.closest('[data-px-del]');
            const wAdd = ev.target.closest && ev.target.closest('[data-wk-add]'), wDel = ev.target.closest && ev.target.closest('[data-wk-del]'), wOn = ev.target.closest && ev.target.closest('[data-wk-on]');
            try {
              if (wAdd) {
                const w = px.week, q = { kind: w.kind, days: w.days, start: w.start, end: w.end };
                if (w.kind === 'charge') q.target = w.target;
                if (!q.days.length || !q.start || !q.end || q.start === q.end) { this._showToast('❌ Wybierz dni i różne godziny od–do', true); return; }
                await exCall(this, 'week_rule_set', q); this._showToast('✅ Dodano regułę');
              } else if (wDel) {
                await exCall(this, 'week_rule_delete', { id: wDel.dataset.wkDel }); this._showToast('✅ Usunięto regułę');
              } else if (wOn) {
                const cur = this._pvAttrs ? this._pvAttrs() : {}, r = (cur.week_rules || []).find(x => x && x.id === wOn.dataset.wkOn);
                if (!r) return;
                const q = { id: r.id, kind: r.kind, days: r.days, start: r.start, end: r.end, enabled: !r.on };
                if (r.target) q.target = r.target;
                await exCall(this, 'week_rule_set', q); this._showToast('✅ Zapisano regułę');
              } else if (set) {
                const k = set.dataset.pxSet, d = { kind: k, hours: px.ovr[k].h };
                if (k === 'charge') d.target = px.ovr.charge.t;
                set.disabled = true;
                await exCall(this, 'override_set', d);
                this._showToast('✅ Nadpisanie ustawione');
              } else if (del) {
                await exCall(this, 'override_clear', del.dataset.pxDel === '*' ? {} : { id: del.dataset.pxDel });
                this._showToast('✅ Usunięto nadpisanie');
              } else return;
              box.dataset.exKey = '';
              setTimeout(() => this._exPlus(), 1200);
            } catch (e) { this._showToast('❌ ' + exErr(e), true); if (set) set.disabled = false; }
          });
        }
      },

      // ------------------------------------------------------------ tabela planu (13)
      _exTable() {
        const box = this._el('exTblBox'); if (!box) return;
        const a = this._pvAttrs ? this._pvAttrs() : {};
        const rows = Array.isArray(a.table) ? a.table : [];
        const yrows = (a.yesterday && Array.isArray(a.yesterday.rows)) ? a.yesterday.rows : [];
        const ym = (a.yesterday && a.yesterday.match) || null;
        const key = JSON.stringify([a.generated_at, rows.length, yrows.length, ym, TC('text'), new Date().getHours()]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        if (!rows.length) { box.innerHTML = '<div class="chart-empty">Plan jeszcze nie jest policzony albo nie ma danych (SOC, prognozy).</div>'; return; }
        let day = '', html = '';
        yrows.concat(rows).forEach((r) => {
          if (r.day !== day) { day = r.day; html += `<tr class="day"><td colspan="8">${exEsc(pxDayLabel(day))}</td></tr>`; }
          const c = exNum(r.cost);
          const dot = r.match ? `<i class="px-dot ${exEsc(r.match)}" title="${r.match === 'ok' ? 'zgodnie z planem' : r.match === 'mid' ? 'częściowo zgodnie z planem' : 'inaczej niż plan'}"></i>` : '';
          const socTxt = (r.soc_plan !== undefined && r.soc_plan !== null && r.match) ? `${exFmt(r.soc_plan, 0)}→${exFmt(r.soc, 0, "%")}` : exFmt(r.soc, 0, '%');
          html += `<tr class="${r.peak ? 'peak' : ''}"><td>${dot}${String(r.h).padStart(2, '0')}:00</td><td><span class="px-act ${exEsc(r.action)}">${exEsc(r.label)}</span></td>`
            + `<td data-l="Kup">${pxPrice(r.buy)}</td><td data-l="Sprz">${pxPrice(r.sell)}</td><td data-l="PV">${exFmt(r.pv, 1)}</td><td data-l="Dom">${exFmt(r.load, 1)}</td><td data-l="SOC"${socTxt.includes('→') ? ' class="px-socm" title="SOC: plan z rana → rzeczywisty"' : ''}>${socTxt}</td>`
            + `<td class="${c < -0.005 ? 'px-neg' : c > 0.005 ? 'px-pos' : ''}">${pxZl(c, true)}</td></tr>`;
        });
        const t = a.table_totals || {};
        const fold = this._exPx();
        const mHtml = ym && ym.n ? `<div class="px-match" data-px-match>Zgodność wczoraj z planem: <b>${exEsc(ym.ok)} z ${exEsc(ym.n)} godz.</b> <span class="px-mleg"><i class="px-dot ok"></i>${exEsc(ym.ok)} <i class="px-dot mid"></i>${exEsc(ym.mid)} <i class="px-dot bad"></i>${exEsc(ym.bad)}</span></div>` : '';
        if (!box._foldBound) { box._foldBound = true; box.addEventListener('toggle', (ev) => { if (ev.target && ev.target.classList && ev.target.classList.contains('px-fold')) fold.tblOpen = ev.target.open; }, true); }
        box.innerHTML = (this._planSummaryHtml ? this._planSummaryHtml(rows) : '') + `<details class="px-fold" ${fold.tblOpen ? 'open' : ''}><summary>Pokaż tabelę godzina po godzinie (${rows.length} godz.)</summary>${mHtml}<div class="px-tbl-wrap px-plan"><table class="px-tbl plan"><thead><tr><th>Godz.</th><th>Akcja</th><th>Kup zł</th><th>Sprz. zł</th><th>PV kWh</th><th>Dom kWh</th><th>SOC</th><th>Koszt</th></tr></thead><tbody>${html}`
          + `<tr class="tot"><td colspan="2">Razem</td><td colspan="4" style="text-align:left;">pobór ${exFmt(t.import_kwh, 1)} kWh · oddanie ${exFmt(t.export_kwh, 1)} kWh</td><td></td><td class="${exNum(t.cost) < 0 ? 'px-neg' : 'px-pos'}">${pxZl(t.cost, true)}</td></tr></tbody></table></div>`
          + '<div class="px-note">Szacunek z planu (bez strat i opłat stałych): koszt = pobór z sieci × cena zakupu − oddanie × cena sprzedaży; minus = przychód. Pomarańczowy pasek = godziny szczytu taryfy. Plan obejmuje najbliższe ~30 godzin, a gdy ceny na jutro są już znane — całą resztę dzisiaj i jutro (do ~47 h).</div></details>';
      },

      // ------------------------------------------------------------ historia SOC (20)
      // ------------------------------------------------------------ dzień wstecz: wybrana data godzina po godzinie (usługa day_history_get)
      _exDayState() {
        const px = this._exPx();
        if (!px.day) px.day = { data: null, loading: false, at: 0, err: '' };
        return px.day;
      },
      async _exDayLoad(date) {
        const s = this._exDayState();
        if (s.loading) return;
        s.loading = true;
        try {
          const r = exResp(await exCall(this, 'day_history_get', date ? { date } : {}));
          if (!r || !Array.isArray(r.rows)) throw new Error('nieprawidłowa odpowiedź integracji');
          s.data = r; s.err = '';
        } catch (e) { s.err = exErr(e); }
        finally { s.loading = false; s.at = Date.now(); this._exDay(); }
      },
      _exDay() {
        const box = this._el('exDayBox'); if (!box) return;
        const s = this._exDayState(), d = s.data;
        // dzisiejszy dzień dochodzi godzina po godzinie — odświeżamy co 10 min; przeszłe dni się nie zmieniają
        if (!s.loading && (s.at === 0 || (s.err && Date.now() - s.at > 60000) || (d && d.date === this._todayKey() && Date.now() - s.at > 600000))) this._exDayLoad(d && d.date);
        if (!box.dataset.exBound) {
          box.dataset.exBound = '1';
          box.addEventListener('change', (ev) => { if (ev.target && ev.target.type === 'date' && ev.target.value) this._exDayLoad(ev.target.value); });
          box.addEventListener('click', (ev) => {
            const b = ev.target.closest && ev.target.closest('[data-daystep]'), cur = this._exDayState().data;
            if (!b || !cur) return;
            const next = (cur.days || [])[(cur.days || []).indexOf(cur.date) + Number(b.dataset.daystep)];
            if (next) this._exDayLoad(next);
          });
        }
        const key = JSON.stringify([s.at, s.err, TC('text')]);
        if (box.dataset.exKey === key) return;
        box.dataset.exKey = key;
        if (!d) { box.innerHTML = `<div class="chart-empty">${s.err ? '⚠ ' + exEsc(s.err) : 'Ładowanie…'}</div>`; return; }
        const days = Array.isArray(d.days) ? d.days : [], at = days.indexOf(d.date);
        if (!days.length) { box.innerHTML = '<div class="chart-empty">Historia godzinowa zbiera się od uruchomienia integracji — pierwsze dane pojawią się po kilku godzinach.</div>'; return; }
        const step = (n, label, aria) => `<button type="button" class="btn ghost" data-daystep="${n}" aria-label="${aria}" style="padding:6px 14px;"${days[at + n] ? '' : ' disabled'}>${label}</button>`;
        const head = `<div class="ex-sum" style="align-items:center;">${step(-1, '◀', 'Poprzedni dzień')}<input type="date" aria-label="Data" value="${exEsc(d.date)}" min="${exEsc(days[0])}" max="${exEsc(days[days.length - 1])}" style="font:inherit;background:var(--input-bg);color:var(--text);border:1px solid var(--line);border-radius:10px;padding:6px 10px;"/>${step(1, '▶', 'Następny dzień')}</div>`;
        const hours = (kind) => {
          const hs = d.rows.filter((r) => r.action === kind).map((r) => r.h), out = [];
          hs.forEach((h) => { const last = out[out.length - 1]; if (last && last[1] === h) last[1] = h + 1; else out.push([h, h + 1]); });
          return out.map(([a, b]) => `${exHH(a)}:00–${exHH(b)}:00`).join(', ');
        };
        const grid = hours('grid'), sell = hours('sell'), home = hours('gridhome'), t = d.totals || {};
        const lines = [grid ? `Ładowanie z sieci: ${grid}` : '', sell ? `Sprzedaż: ${sell}` : '', home ? `Dom z sieci: ${home}` : '',
          !grid && !sell ? 'Bez ładowania z sieci i sprzedaży.' : '',
          d.totals ? `Pobór z sieci razem ${exFmt(t.import_kwh, 1)} kWh, oddane ${exFmt(t.export_kwh, 1)} kWh, koszt ${pxZl(t.cost, true)}.` : ''].filter(Boolean);
        const kwh = (v) => (exNum(v) === null || v < 0.05 ? '—' : exFmt(v, 1));
        const body = d.rows.map((r) => {
          const c = exNum(r.cost);
          return `<tr><td>${exHH(r.h)}:00</td><td><span class="px-act ${exEsc(r.action)}">${exEsc(r.label)}</span></td><td data-l="Pobór">${kwh(r.import_kwh)}</td><td data-l="Odd.">${kwh(r.export_kwh)}</td>`
            + `<td data-l="PV">${exFmt(r.pv, 1)}</td><td data-l="Dom">${exFmt(r.load, 1)}</td><td title="Poziom baterii">${exFmt(r.soc, 0, '%')}</td><td class="${c < -0.005 ? 'px-neg' : c > 0.005 ? 'px-pos' : ''}">${pxZl(c, true)}</td></tr>`;
        }).join('');
        const events = Array.isArray(d.events) && d.events.length
          ? `<details class="px-fold"><summary>Komendy EMS tego dnia (${d.events.length})</summary>${d.events.map((e) => `<div class="px-note"><b>${exEsc(e.time)}</b> ${exEsc(e.msg)}</div>`).join('')}</details>` : '';
        box.innerHTML = head + (s.err ? `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ ${exEsc(s.err)}</span></div>` : '')
          + lines.map((l) => `<div style="font-size:13px;margin:2px 0;">${exEsc(l)}</div>`).join('')
          + (d.rows.length ? `<div class="px-tbl-wrap px-plan" style="margin-top:8px;"><table class="px-tbl plan hist"><thead><tr><th>Godz.</th><th>Co się działo</th><th>Z sieci kWh</th><th>Do sieci kWh</th><th>PV kWh</th><th>Dom kWh</th><th>SOC</th><th>Koszt</th></tr></thead><tbody>${body}</tbody></table></div>` : '')
          + events
          + '<div class="px-note">Z liczników godzinowych: to, co faktycznie przepłynęło. Historia sięga najwyżej 62 dni wstecz.</div>';
      },

      // ------------------------------------------------------------ porównanie taryf i symulacja roczna (11, 12)
      async _exAnLoad() {
        const s = this._exPx().an;
        if (s.loading) return;
        s.loading = true;
        try { s.data = exResp(await exCall(this, 'analysis_get', {})) || {}; s.err = ''; }
        catch (e) { s.err = exErr(e); }
        finally { s.loading = false; s.at = Date.now(); }
        this._el('exSimBox') && (this._el('exSimBox').dataset.exKey = '');
        this._exAnalysis();
      },
      _exAnalysis() {
        const sb = this._el('exSimBox'); if (!sb) return;
        const an = this._exPx().an;
        if (!an.loading && Date.now() - an.at > 300000) this._exAnLoad();
        const key = JSON.stringify([an.at, an.err, TC('text')]);
        if (sb && sb.dataset.exKey !== key) { sb.dataset.exKey = key; sb.innerHTML = this._exSimHtml(); this._exAnBind(sb); }
      },
      _exAnBind(box) {
        if (box.dataset.exBound) return;
        box.dataset.exBound = '1';
        box.addEventListener('click', async (ev) => {
          const b = ev.target.closest && ev.target.closest('[data-px-an]'); if (!b) return;
          const val = (id) => { const e = this._el(id); const v = e ? String(e.value).trim().replace(',', '.') : ''; return v === '' ? null : v; };
          const num = (id) => { const v = val(id); return v === null ? null : Number(v); };
          try {
            const d = { invest_pv: num('pxIp'), invest_batt: num('pxIb'), batt_zl_kwh: num('pxIk'), g11: num('pxTg'), dyn_markup: num('pxTd') };
            const zp = num('pxTzp'), zo = num('pxTzo'), zw = val('pxTzw');
            d.zone = zp !== null && zo !== null ? { peak: zp, off: zo, windows: zw || '6-13,15-22' } : null;
            b.disabled = true;
            await exCall(this, 'analysis_set', d);
            this._showToast('✅ Zapisano');
            this._exPx().an.at = 0; this._exAnLoad();
          } catch (e) { this._showToast('❌ ' + exErr(e), true); b.disabled = false; }
        });
      },
      // Ujemne ceny (sprzedaży / zakupu) z godzinowych koszyków: ile godzin, ile kWh i ile to kosztowało / dało.
      _exNegHtml(data) {
        const neg = data && data.neg; if (!neg) return '';
        const zl2 = (v) => { const n = exNum(v); return n === null ? '—' : exFmt(n, 2) + ' zł'; };
        if (!(neg.sell_h > 0 || neg.buy_h > 0)) return `<div class="ex-sum"><span class="ex-chip ok">✓ ceny ujemne: brak w ostatnich ${exEsc(String(neg.days))} dobach</span></div>`;
        let h = '';
        if (neg.sell_h > 0) h += `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">📉 ujemna cena SPRZEDAŻY: ${exEsc(String(neg.sell_h))} h w ${exEsc(String(neg.sell_days))} z ${exEsc(String(neg.days))} dób · wyeksportowano ${exFmt(neg.sell_kwh, 1)} kWh · dopłata ${zl2(neg.sell_cost)}${neg.sell_cost_year > 0 ? ` (≈ ${pxZl0(neg.sell_cost_year)} / rok${neg.extrapolated ? ', ekstrapolacja' : ''})` : ''}</span></div>`;
        if (neg.buy_h > 0) h += `<div class="ex-sum"><span class="ex-chip" style="white-space:normal;">📉 ujemna cena ZAKUPU: ${exEsc(String(neg.buy_h))} h w ${exEsc(String(neg.buy_days))} z ${exEsc(String(neg.days))} dób · pobrano ${exFmt(neg.buy_kwh, 1)} kWh · przychód ${zl2(neg.buy_gain)}</span></div>`;
        if (neg.sell_h > 0) {
          const thr = exNum(data.neg_threshold);
          h += data.neg_reaction
            ? `<div class="px-note">Reakcja na niskie/ujemne ceny jest włączona (próg ${thr === null ? '0' : exFmt(thr, 2)} zł/kWh). Dopłata dotyczy godzin sprzed jej włączenia albo nadwyżki PV, której samo wstrzymanie sprzedaży z baterii nie odcina.</div>`
            : '<div class="px-note">💡 Włącz „Reakcja na niskie/ujemne ceny RCE” (Ustawienia): EMS przestanie wtedy sprzedawać z baterii przy cenie poniżej progu i nie dopłacisz do eksportu.</div>';
        }
        return h;
      },
      _exSimHtml() {
        const an = this._exPx().an;
        if (!an.data) return an.err ? `<div class="chart-empty" style="color:var(--red);">Nie udało się wczytać: ${exEsc(an.err)}</div>` : '<div class="chart-empty">Ładowanie…</div>';
        const sim = an.data.sim, cfg = an.data.cfg || {}, au = an.data.auto || {};
        const inp = (id, v, ph) => `<input type="text" inputmode="decimal" id="${id}" value="${v == null ? '' : exEsc(String(v))}" placeholder="${ph}" style="width:110px" />`;
        const zc = cfg.zone || {}, az = au.zone || {};
        const ph = (v, t) => (v == null ? t : 'auto ' + exFmt(v, 2));
        const form = '<div class="px-row"><div class="nm">Nakłady (do liczenia zwrotu)<small>instalacja PV i bateria, zł; cena dokupienia baterii za 1 kWh</small></div>' + inp('pxIp', cfg.invest_pv, 'PV zł') + inp('pxIb', cfg.invest_batt, 'bateria zł') + inp('pxIk', cfg.batt_zl_kwh, 'zł za kWh baterii')
          + '<button class="btn" data-px-an="invest" style="padding:7px 14px;">Zapisz</button></div>'
          + '<div class="px-row"><div class="nm">Porównanie taryf<small>stawki do porównania, zł/kWh. Puste pola liczą się automatycznie z Twoich cen (strefowa, dynamiczna); G11 ma cenę orientacyjną — wpisz swoją</small></div>' + inp('pxTg', cfg.g11, 'G11 zł/kWh' + (an.data.defaults && an.data.defaults.g11 != null ? ' (orientacyjnie ' + exFmt(an.data.defaults.g11, 2) + ')' : '')) + inp('pxTd', cfg.dyn_markup, ph(au.dyn_markup, 'narzut dynamic'))
          + inp('pxTzp', zc.peak, ph(az.peak, 'strefa: szczyt')) + inp('pxTzo', zc.off, ph(az.off, 'strefa: poza')) + inp('pxTzw', zc.windows, az.windows && az.peak != null ? 'auto ' + az.windows : 'okna np. 6-13,15-22')
          + '<button class="btn" data-px-an="invest" style="padding:7px 14px;">Zapisz</button></div>';
        const bt = an.data.batt;
        const battBox = bt && Array.isArray(bt.rows) && bt.rows.length
          ? `<div class="px-tbl-wrap"><table class="px-tbl sim" id="exBattTbl"><thead><tr><th style="text-align:left;">Czy większa bateria się opłaca? (teraz ${exFmt(bt.cap_kwh, 1)} kWh)</th><th>Zysk / rok</th><th>Zwrot</th></tr></thead><tbody>`
            + bt.rows.map(r => `<tr><td style="text-align:left;">+${exFmt(r.extra_kwh, 0)} kWh (razem ${exFmt(r.cap_kwh, 1)} kWh)</td><td style="color:${exNum(r.saving_year) > 0 ? 'var(--green)' : 'inherit'};">${exNum(r.saving_year) > 0 ? '+' : ''}${exFmt(r.saving_year, 0)} zł</td><td>${r.payback_years != null ? exFmt(r.payback_years, 1) + ' lat' : '—'}</td></tr>`).join('')
            + `</tbody></table></div><div class="px-note">${exEsc(bt.note || '')}${cfg.batt_zl_kwh ? '' : ' Wpisz cenę dokupienia baterii (zł za kWh) poniżej, żeby zobaczyć czas zwrotu.'}</div>`
          : '';
        const pl = an.data.plain, plRows = pl && Array.isArray(pl.rows) ? pl.rows : [];
        const asm = Array.isArray(an.data.assumed) ? an.data.assumed : [];
        const asmNote = asm.length ? `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">⚠ Ceny ${asm.includes('g11') ? 'G11' : ''}${asm.includes('g11') && asm.includes('zone') ? ' i ' : ''}${asm.includes('zone') ? 'strefowe (G12/G12w)' : ''} są orientacyjne — wpisz swoje poniżej (pola „Porównanie taryf”), a porównania przeliczą się od razu.</span></div>` : '';
        const plainBox = plRows.length && pl.days > 0
          ? `<div class="px-tbl-wrap"><table class="px-tbl sim" id="exPlainTbl"><thead><tr><th style="text-align:left;">Zwykły dom bez PV i baterii (${exEsc(String(pl.days))} dób, zużycie ${exFmt(pl.load_kwh, 1)} kWh)</th><th>Na miesiąc</th><th>Twój zysk</th></tr></thead><tbody>`
            + plRows.map(r => `<tr class="${pl.best_plain === r.key ? 'px-best' : ''}"><td style="text-align:left;">${exEsc(r.name)}</td><td>${exFmt(r.per_month, 2)} zł</td><td style="color:${exNum(r.saving_month) > 0 ? 'var(--green)' : 'var(--red)'};">${exNum(r.saving_month) > 0 ? '+' : ''}${exFmt(r.saving_month, 2)} zł</td></tr>`).join('')
            + `<tr><td style="text-align:left;"><b>Ty: z PV, baterią i EMS (zakup − sprzedaż)</b></td><td><b>${exFmt(pl.actual_month, 2)} zł</b></td><td>—</td></tr>`
            + `</tbody></table></div><div class="px-note">${exEsc(pl.note || '')}</div>`
          : '';
        const tc = an.data.tariff, tcRows = tc && Array.isArray(tc.rows) ? tc.rows : [];
        const tcol = (v) => { const n = exNum(v); return n === null ? '' : (n < -0.005 ? 'color:var(--green);' : (n > 0.005 ? 'color:var(--red);' : '')); };
        const tcSign = (v) => { const n = exNum(v); return n === null ? '—' : (n > 0 ? '+' : '') + exFmt(n, 2) + ' zł'; };
        const tariffBox = tcRows.length > 1 && tc.days > 0
          ? `<div class="px-tbl-wrap"><table class="px-tbl sim"><thead><tr><th style="text-align:left;">Ile zapłaciłbyś za ten sam pobór z sieci (${exEsc(String(tc.days))} dób, ${exFmt(tc.import_kwh, 1)} kWh)</th><th>Na miesiąc</th><th>Różnica</th></tr></thead><tbody>`
            + tcRows.map(r => `<tr class="${tc.best === r.key ? 'px-best' : ''}"><td style="text-align:left;">${exEsc(r.name)}${r.what_if ? ' <small>(scenariusz, nie taryfa)</small>' : ''}</td><td>${exFmt(r.per_month, 2)} zł</td><td style="${tcol(r.diff_month)}">${r.key === 'actual' ? '—' : tcSign(r.diff_month)}</td></tr>`).join('')
            + `</tbody></table></div><div class="px-note">${exEsc(tc.note || '')} Wiersze „6 najdroższych / najtańszych godzin” pokazują, ile kosztuje samo przesunięcie poboru w czasie.</div>`
          : '';
        const rk = an.data.rank, rkRows = rk && Array.isArray(rk.rows) ? rk.rows : [];
        const cur = rkRows.find(r => r.current), curCost = cur ? exNum(cur.per_month) : null;
        const rankBox = rkRows.length && rk.days > 0
          ? `<div class="px-tbl-wrap"><table class="px-tbl sim" id="exRankTbl"><thead><tr><th style="text-align:left;">Ranking taryf na Twoim poborze (${exEsc(String(rk.days))} dób, ${exFmt(rk.import_kwh, 1)} kWh z sieci)</th><th>Na miesiąc</th><th>${curCost === null ? 'Śr. zł/kWh' : 'Różnica do Twojej'}</th></tr></thead><tbody>`
            + rkRows.slice(0, 12).map((r, i) => { const dv = curCost === null ? null : exNum(r.per_month) - curCost;
              return `<tr class="${i === 0 ? 'px-best' : ''}"><td style="text-align:left;">${i + 1}. ${exEsc(r.name)}${r.current ? ' <b>(Twoja)</b>' : ''} <small>${exEsc(r.kind)}</small></td><td>${exFmt(r.per_month, 2)} zł</td><td style="${dv === null ? '' : tcol(dv)}">${dv === null ? exFmt(r.avg, 3) : (r.current ? '—' : tcSign(dv))}</td></tr>`; }).join('')
            + `</tbody></table></div><div class="px-note">${exEsc(rk.note || '')}${rkRows.length > 12 ? ' Pokazuję 12 najtańszych z ' + exEsc(String(rkRows.length)) + '.' : ''}</div>`
          : '';
        if (!sim) return asmNote + rankBox + plainBox + tariffBox + battBox + '<div class="chart-empty">Za mało pełnych dób z danymi godzinowymi (potrzeba co najmniej 3) — symulacja pojawi się po kilku dniach pracy.</div>' + form;
        const rows = (sim.scenarios || []).map(s => `<tr class="${s.key === 'ems' ? 'px-best' : ''}"><td style="text-align:left;">${exEsc(s.name)}</td><td>${pxZl0(s.period)}</td><td>${pxZl0(s.year)}</td></tr>`).join('');
        const sv = sim.savings_year || {}, pb = sim.payback || {};
        const yrs = (v) => exFmt(v, 1) + ' lat';
        // chip z oszczędnością: ujemna wartość = scenariusz wychodzi drożej, więc nie nazywamy tego „oszczędnością” na zielono
        const sav = (ico, label, v, suffix) => { const n = exNum(v); return `<span class="ex-chip ${n !== null && n < 0 ? 'warn' : 'ok'}">${ico} ${label} ≈ ${pxZl0(v)}${suffix || ''}</span>`; };
        const sc = {}; (sim.scenarios || []).forEach(s => { sc[s.key] = exNum(s.period); });
        const pvWorse = sc.nopv != null && sc.nobat != null && sc.nobat > sc.nopv;
        const neg = an.data.neg || null, hasNeg = !!(neg && (neg.sell_h > 0 || neg.buy_h > 0));
        const negBox = this._exNegHtml(an.data);
        const pvWorseTxt = !pvWorse ? '' : (hasNeg
          ? `⚠ „Samo PV” wychodzi drożej niż „Bez PV”, bo w danych są godziny z ujemną ceną (${exEsc(String(neg.sell_h))} h sprzedaży, ${exEsc(String(neg.buy_h))} h zakupu) — to nie błąd obliczeń, ale wynik roczny jest przez to mało wiarygodny.`
          : (neg ? `⚠ „Samo PV” wychodzi drożej niż „Bez PV”, a w ostatnich ${exEsc(String(neg.days))} dobach nie widzę godzin z ujemną ceną — więc to najpewniej błędne ceny w danych (np. zły sensor ceny zakupu/sprzedaży albo stare doby). Sprawdź ceny w zakładce „Ceny”. Wynik roczny jest niewiarygodny.`
                 : '⚠ „Samo PV” wychodzi drożej niż „Bez PV” — to możliwe tylko przy ujemnych cenach albo błędnych cenach w danych. Wynik roczny jest niewiarygodny.'));
        return asmNote + rankBox + plainBox + tariffBox + battBox + `<div class="px-tbl-wrap"><table class="px-tbl sim"><thead><tr><th style="text-align:left;">Scenariusz</th><th>${exEsc(String(sim.days))} dób</th><th>Rocznie</th></tr></thead><tbody>${rows}</tbody></table></div>`
          + `<div class="ex-sum" style="margin-top:10px;">${sav('☀️', 'PV', sv.pv, ' / rok')}${sav('🔋', 'bateria', sv.battery, ' / rok')}${sav('🤖', 'EMS', sv.ems, ' / rok')}<span class="ex-chip">razem ≈ ${pxZl0(sv.total)} / rok</span></div>`
          + (pvWorseTxt ? `<div class="ex-sum"><span class="ex-chip warn" style="white-space:normal;">${pvWorseTxt}</span></div>` : '') + negBox
          + (Object.keys(pb).length ? `<div class="ex-sum"><span class="ex-chip">${pb.pv_years != null ? '⏱ zwrot PV: ' + yrs(pb.pv_years) : ''}</span><span class="ex-chip">${pb.battery_years != null ? '⏱ zwrot baterii (z EMS): ' + yrs(pb.battery_years) : ''}</span><span class="ex-chip">${pb.total_years != null ? '⏱ całość: ' + yrs(pb.total_years) : ''}</span></div>` : '')
          + (sim.extrapolated ? '<div class="ex-sum"><span class="ex-chip warn">⚠ mniej niż rok danych — wynik roczny to ekstrapolacja; zimą i latem wyjdzie inaczej</span></div>' : '')
          + form + `<div class="px-note">${exEsc(sim.note || '')} „Prosta strategia” to symulacja baterii bez planera (ładuje się z nadwyżki PV, rozładowuje na dom). Nie uwzględnia opłat stałych, zmian cen ani degradacji.</div>`;
      },
    });

  };
  install.contract = 1;
  install.version = '0.9.6.21';
  window.__bmsExtrasInstall = install;
})();
