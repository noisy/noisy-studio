# Audyt „tlen” · Noisy Studio · 15 grudnia 2026

Badana rewizja: `f82c93d` (main). Audyt niczego nie zmienia w produkcie. To zestaw tez. Każda ma dowód z pomiaru, regułę decyzji spisaną z góry i pierwszy krok, który da się cofnąć.

## Decyzje dla Krzysztofa

Jest jedna. Reszta dokumentu nie wymaga Twojej odpowiedzi.

1. **Czy agenci mogą zamykać issues i PR-y na GitHubie, gdy mają dowód: commit na main i zachowanie widoczne w kodzie albo w teście?**
   Na start to 42 issues z paczek A, B i C oraz trzy zbędne PR-y (#90, #103, #174). Paczka A to 32 naprawione, B to 4 duplikaty, C to 6 nieaktualnych. Lista z dowodami jest w [aneksie](architecture-audit-2026-12-15-triage.md). Ta sama zgoda obejmuje później issues, które domkną tezy 1, 2 i 8, oraz zawężenie trzech z paczki D (#45, #111, #152) do tego, co zostało.
   Rekomendacja: **tak**. Każde zamknięcie dostaje komentarz z dowodem, więc da się je cofnąć jednym kliknięciem.
   Brak odpowiedzi: nic nie zamykamy. Lista czeka w aneksie.
   **Stan 15 grudnia: decyzja zapadła na tak.** Z 42 issues zamknąłem 36, do tego #208, #215 i #216 z paczki L oraz trzy PR-y. Sześć zostaje otwartych, bo są zrobione tylko w części: #27, #40, #77, #156, #217 i #218. Powody są w [aneksie](architecture-audit-2026-12-15-triage.md).

Jednej rzeczy nie proponuję, więc nie wymaga decyzji: czasy z tezy 4 zostają na dysku. Nic nowego nie trafia do PostHoga.

## Najważniejsze liczby

| Co | Wynik | Jak zmierzone |
|---|---|---|
| Commity, ostatnie 90 dni | 559 w 25 aktywnych dniach (wrzesień 253, październik 4, listopad 76, grudzień 226) | `git log --since="90 days ago"` |
| Typy commitów | 132 `feat`, 110 `fix`, 5 `refactor`, 10 `test` | prefiks tematu |
| Największy plik | `listener/state.py`: 2261 linii, klasa `ListenerState` ma 202 metody | `wc -l`, AST |
| Najczęściej zmieniane | `state.py` 75 commitów, `http_api.py` 68, `App.vue` 53, `daemon.py` 42 | po scaleniu starej ścieżki `noisy_coding` |
| Testy Pythona | 1123 zaliczone, 1 pominięty, 70–79 s; procesor zajęty w 11% | `uv run pytest tests/unit tests/harness -q` |
| Te same testy równolegle | 11,6–16,0 s; 10 z 10 przebiegów zielonych w losowej kolejności | `uv run --with pytest-xdist --with pytest-randomly pytest … -n 8` |
| Wszystkie testy równolegle (jak w CI, z integracyjnymi) | 1154 zaliczone, 14,8–17,9 s; 5 z 5 zielonych | to samo z `pytest tests` |
| Testy integracyjne | 31 zaliczonych, 20 s | `uv run pytest tests/integration -q` |
| Pokrycie Pythona | 85% dla unit + harness; 86% z integracyjnymi (10 327 instrukcji, 1456 bez pokrycia) | `uv run --with coverage` |
| Dashboard | 834 testy w 99 plikach, 9,4 s; zero cykli importów w 388 plikach | `npx vitest run`, `npx madge --circular` |
| Mobile | `flutter analyze` bez uwag; 44 testy, 9 s | lokalnie |
| CI w grudniu | 50 z 50 przebiegów zielonych; job `python` mediana 104,5 s, `dashboard` 72,5 s | `gh run view --json jobs`, 12 przebiegów |
| Otwarte issues | 115; z etykietą `bug` 19, z czego 11 już naprawionych | `gh issue list` |

Narzędzia uruchamiałem jednorazowo (`uvx`, `uv run --with`, `npx`). Nic nie zostało dodane do repo.

## Co zostało po poprzednim audycie

Siedem obszarów z 14 grudnia wdrożono w 20 PR-ach (#178–#213, +5606 / −1827 linii). Poprawki trzymają: każdy obszar ma test, który go pilnuje, i wszystkie testy przechodzą.

| Obszar | PR-y | Test, który pilnuje | Co zostało |
|---|---|---|---|
| 1. Odbiór przez hook | #178, #206 | `test_claude_hook_wake.py:208`, `test_transcript_queue.py` | #215: odbiór z innym adresatem w paczce |
| 2. Sesje live | #180, #209 | `test_live_sessions.py:757` i `:782` | nic śledzonego |
| 3. Wybór rozmowy | #182 | `useDaemonState.spec.ts:257` i `:291` | nic śledzonego |
| 4. Statusy | #184, #200 | `statusContract.spec.ts`, `tests/fixtures/utterance-status.json`, `test_history.py:152` | #215: sprzeczny `replay_coded_text` |
| 5. Ustawienia i zapis | #186, #188, #202 | `test_settings_update.py:39`, `test_history_recovery.py` | #215, #217, #218 |
| 6. Usługi i UI | #190–#197, #204, #209 | `test_audio_runtime.py:14` i `:71`, `usePushToTalk.spec.ts` | #208, #214; `state.py` urósł |
| 7. Strumień | #211, #213 | `test_state_stream.py:243`, `test_state_stream_clients.py:58` i `:87` | #216; bench i dwa testy poprawione 15 grudnia (teza 8) |

Rozmiary przed audytem (`c7a2796`) i dziś:

| Plik | Przed | Dziś |
|---|---:|---:|
| `listener/daemon.py` | 1011 | 601 |
| `listener/http_api.py` | 1825 | 1672 |
| `dashboard/src/App.vue` | 582 | 528 |
| `listener/state.py` | 2205 | **2261** |
| metody `ListenerState` | 185 | **202** |

Wniosek: audyt odchudził trzy pliki z czterech. Czwarty, `state.py`, urósł o 56 linii i 17 metod, bo 13 z 20 PR-ów dopisywało do niego. Tym zajmują się tezy 3 i 6.

Wszystkie śledzone pozostałości dotyczą trzech miejsc: zamykania daemona (#214, #217, #218), przechwytywania mikrofonu (#208) i strumienia (#216). Nie są tu nowymi odkryciami. Wchodzą w tezy 1, 2 i 8.

## Tezy

Kolejność według spodziewanej wartości. Ścieżki: **bez pytania** (odwracalne, wewnętrzne, bez zmiany zachowania dla użytkownika), **najpierw pomiar**, **potrzebny Krzysztof**.

### Teza 1. Jedna ścieżka wyjścia z daemona, z gwarantowanym zapisem

**Teza.** Każde zamknięcie daemona powinno przejść przez jedną funkcję: zapisz, posprzątaj audio, wyjdź. Zawsze w tej kolejności i zawsze do końca.

**Dowody.**
- Cztery z sześciu najnowszych issues dotyczą zamykania: #214, #217, #218 i punkt w #215.
- `daemon.py:343-350`: watcher woła log, zapis, sprzątanie audio i `os._exit(0)` bez `try/finally`. Wyjątek w dowolnym kroku zostawia żywy proces, który odrzuca każde `/speak` (#217).
- `desktop/main.js:664`: aplikacja wysyła SIGTERM. W `src/` nie ma żadnej obsługi sygnału (`git grep "signal\." src` znajduje tylko SIGSTOP/SIGCONT w `playback.py`). Historia zapisuje się co 5 s, więc odpowiedź przyjęta tuż przed wyjściem może zniknąć (#218).
- `daemon.py:412-427`: watchdog rodzica daje 5 s. Wg #217 samo sprzątanie audio może trwać około 6 s.
- `daemon.py` ma 74% pokrycia. Trasy `/shutdown`, `/shutdown-postpone` i `/shutdown-cancel` nie są wykonywane przez żaden test (teza 5).

**Ryzyko.** Jeśli teza jest błędna, dokładamy obsługę sygnału, która sama może zawiesić wyjście. Tracimy wtedy szybkie zamknięcie aplikacji.

**Brakujące dane i najtańszy eksperyment.** Nie wiemy, jak często to się zdarza. Nie musimy wiedzieć: wystarczy test. Trzy testy w harnessie z podstawionym `os._exit`: wyjątek w logu, w zapisie i w zamykaniu audio. Czwarty: SIGTERM zaraz po przyjęciu mowy, na tymczasowym katalogu konfiguracji.

**Reguła decyzyjna.** Jeśli choć jeden z czterech testów nie przechodzi na main, naprawiamy. Zamknięcie ma się mieścić w 5 s watchdoga; jeśli test pokaże więcej, zapis idzie przed audio, a audio dostaje limit czasu. Jeśli wszystkie cztery przechodzą, zamykamy #217 i #218 bez zmian w kodzie.

**Pierwszy krok i jak go cofnąć.** Jeden commit z czterema testami oznaczonymi jako oczekiwana porażka. Cofnięcie: `git revert` tego commita. Poprawka idzie osobnym commitem, też do cofnięcia przez `git revert`.

**Ścieżka.** Bez pytania. `try/finally` zmienia tylko zachowanie przy awarii. Obsługa SIGTERM dotyka zwykłego wyjścia z aplikacji, więc dostaje budżet 2 s. Tyle aplikacja już dziś czeka przy wyjściu na wysyłkę analityki (`docs/analytics.md`). Jeśli test pokaże, że zapis nie mieści się w 2 s, obsługa sygnału nie wchodzi i wracam z pytaniem.

### Teza 2. Testy Pythona równolegle: 70 s → 14 s

**Teza.** Uruchamianie testów na kilku procesach skraca pętlę „zmiana → wynik” pięciokrotnie, bez przepisywania testów.

**Dowody.**
- Przebieg szeregowy: 70,2 s i 78,7 s. Procesor zajęty w 11%. Testy czekają na zegar: 110 miejsc z `timeout=` lub `wait`, 16 wywołań `time.sleep`.
- Najdroższe pliki: `test_speech.py` 10,3 s, potem sześć plików `test_http_*` i `test_settings_update.py`, razem około 34 s.
- Z `pytest-xdist -n 8` i losową kolejnością: 10 przebiegów unit + harness, 10 zielonych, 11,6–16,0 s. Z testami integracyjnymi, czyli tak jak w CI: 5 z 5 zielonych, 14,8–17,9 s.
- CI: job `python` ma medianę 104,5 s, z czego sam `pytest` 80 s. Job `dashboard` ma 72,5 s. Po zmianie całe CI ogranicza `dashboard`, czyli około 73 s zamiast 105 s.
- W ostatnich 30 dniach było 302 commitów, a od 1 grudnia tylko 50 przebiegów CI. Praca toczy się lokalnie, więc liczy się czas lokalny.

**Ryzyko.** Ukryta zależność między testami wyjdzie jako losowa porażka. Wtedy tracimy zaufanie do testów, a to gorsze niż 60 s czekania.

**Brakujące dane i najtańszy eksperyment.** Piętnaście przebiegów to za mało, żeby wykluczyć rzadką porażkę. Eksperyment: 30 przebiegów `pytest tests` w pętli, około 9 minut.

**Reguła decyzyjna.** 30 z 30 zielonych: dodajemy `pytest-xdist` do zależności deweloperskich i `-n auto` do komendy w `CLAUDE.md` i w CI. Jakakolwiek porażka: najpierw naprawiamy ten test, licznik zaczyna od zera. Jeśli po wdrożeniu CI pokaże 2 porażki w 50 przebiegach, których nie ma w trybie szeregowym, wracamy do trybu szeregowego.

**Pierwszy krok i jak go cofnąć.** Pętla 30 przebiegów, bez zmian w repo. Potem jeden commit: zależność i dwie komendy. Cofnięcie: `git revert`.

**Ścieżka.** Bez pytania. To przyjęcie narzędzia na stałe, dlatego jest tezą z regułą.

**Wynik, 15 grudnia.** 30 z 30 przebiegów zielonych, `pytest-xdist` i `pytest-timeout` przyjęte. Lokalnie unit + harness: 12–15 s zamiast 70–79 s. W CI (Linux) job `python` po zmianie trwał 53–84 s w sześciu przebiegach na main, wcześniej mediana 104,5 s, ostatni przed zmianą 123 s. Teraz najdłużej trwa job `dashboard` (71–108 s). Żadnej losowej porażki od wdrożenia.

W tym samym kroku warto domknąć punkt z #215: testy blokujące mają padać z limitem czasu, a nie wisieć. Issue #127 (hooki gita, PR #130 otwarty od 20 września) wchodzi tu jako następny krok, po tej samej regule: przyjmujemy, jeśli hook przed commitem trwa poniżej 15 s.

### Teza 3. Cztery testy-zapadki, które pilnują kształtu kodu

**Teza.** Reguły, które dziś są tylko w dokumentach, powinny być testami. Wtedy nie trzeba o nich pamiętać ani o nie pytać.

**Dowody.**
- „`App.vue` nie może rosnąć” to reguła słowna. Plik zmalał z 792 linii (15 września) do 528, ale nic tego nie pilnuje. Bramka pierwszego uruchomienia nadal siedzi w `App.vue:283` bez story (#118).
- `ListenerState` urosło z 139 metod (15 września) przez 159 (1 grudnia) i 185 (13 grudnia, tuż przed audytem) do 202. Indeks utrzymywalności `radon mi` dla `state.py` wynosi 0,00 (ocena C). To jedyny plik z oceną C.
- `docs/local-development.md` ostrzega: nową trasę trzeba dopisać do `DAEMON_PATHS` w `dashboard/vite.config.ts`, inaczej Vite odda HTML ze statusem 200. Żaden test tego nie sprawdza (`git grep DAEMON_PATHS` znajduje tylko konfigurację i dokumenty).
- Importy: 99 modułów, 173 krawędzie na poziomie modułu, 41 importów wewnątrz funkcji. Pakiet `providers` importuje z `listener` w czterech miejscach (`grok.py:15`, `local.py:320`, `builtin_selection.py:83` i `:106`). Przez importy w funkcjach powstaje pętla ośmiu modułów: `state`, `speech`, `live_sessions` i pięć modułów `providers`. Druga pętla, `harness/base.py:94` ↔ `harness/hook_contract.py:4`, jest celowa (import na końcu pliku).

**Ryzyko.** Zapadka, która blokuje uzasadnioną zmianę, uczy podnoszenia limitu bez namysłu. Wtedy tracimy czas i nic nie zyskujemy.

**Brakujące dane i najtańszy eksperyment.** Żadnych. Limity bierzemy z dzisiejszego stanu.

**Reguła decyzyjna.** Każda zapadka zaczyna od dzisiejszej wartości: `App.vue` ≤ 528 linii, `ListenerState` ≤ 202 metody, `providers` → `listener` ≤ 4 importy, każda trasa z `http_api.py`, której używa dashboard, jest w `DAEMON_PATHS`. Limit wolno tylko obniżać. Jeśli w 30 dni jedną zapadkę trzeba podnieść więcej niż 2 razy, usuwamy ją: nie mierzy tego, co ważne.

**Pierwszy krok i jak go cofnąć.** Jeden plik testów (`tests/unit/test_architecture_ratchets.py`) i jeden test w dashboardzie. Cofnięcie: usunięcie pliku.

**Ścieżka.** Bez pytania.

### Teza 4. Lokalny ślad czasów, żeby odpowiadać na pytania liczbą

**Teza.** Jeden lokalny plik z czasami (tylko identyfikatory i milisekundy) pozwoli odpowiedzieć na cztery pytania, na które dziś odpowiadamy wrażeniem.

**Co już mierzymy.**

| Źródło | Co daje | Czego nie daje |
|---|---|---|
| PostHog, strona i aplikacja (`docs/analytics.md`) | odwiedziny, kliknięcia, 9 zdarzeń aplikacji, w tym `daemon_ready` i `daemon_unavailable` | żadnych czasów trwania; aplikacja tylko za zgodą |
| Ślad dostarczania (`harness/delivery_log.py`) | 5 rodzajów zdarzeń w `logs/delivery.jsonl`: zdarzenie hooka z czasem i krokami, odpowiedź na nie, wydanie paczki, potwierdzenie providera, wycofanie pollera | nikt tego nie podsumowuje; brak wskaźnika porażek |
| Czasy kroków hooka (`clock.lap`, `hook_gateway.py:40-120`) | 7 kroków na każde zdarzenie hooka | trafiają tylko do śladu powyżej |
| `/state-stream/health` (`state_stream.py:122`) | liczba klientów, licznik błędów odświeżania, czas ostatniej udanej aktualizacji | tylko stan chwilowy |
| `/diagnose` | test każdego wywołania providera na żądanie | nie mierzy opóźnień w rozmowie |
| Audyt przejść (`useDaemonState.ts:126-141`) | niedozwolona zmiana statusu trafia na pasek błędów | żyje tylko w pamięci okna; nie jest liczona ani zapisywana |
| `tools/bench_voice.py` | czasy STT i TTS, zimne i ciepłe | uruchamiany ręcznie |
| `tools/bench_state_stream.py` | czas taktu i dostarczenia przez writer per klient, także przy zablokowanym kliencie (od 15 grudnia) | uruchamiany ręcznie |
| Powtórka offline (#190, `tests/unit/capture/replay.py`) | deterministyczne tury z nagrań | sprawdza poprawność, nie czas ani jakość dźwięku |

**Czego brakuje.**
- **Opóźnienie rozmowy.** Koniec mowy → transkrypt → dostarczenie → pierwszy dźwięk odpowiedzi. Nie ma jednego identyfikatora, który łączy te cztery chwile.
- **Porażki dostarczania.** Zdarzenia są, brakuje wskaźnika: ile wypowiedzi kończy jako niepewne lub niedostarczone.
- **Regresje audio.** Nie ma liczby dla jakości: ucięte początki, powtórzenia w transkrypcie (jak #175), przerwy w odtwarzaniu.
- **Czas startu.** `daemon_ready` nie niesie czasu trwania.
- **Naruszenia maszyny stanów.** Są widoczne przez chwilę, ale nie wiemy, ile ich jest na dzień.

**Ryzyko.** Zbieramy dane, których nikt nie czyta. Koszt to kilkadziesiąt linii i plik do 2 MB z rotacją, jak w śladzie dostarczania. Druga strona ryzyka: plik z czasami nie może zawierać słów użytkownika. Wzór z `delivery_log.py` (tylko skrócone identyfikatory) to gwarantuje.

**Brakujące dane i najtańszy eksperyment.** Nie znam dziś ani jednej z tych liczb. Nie czytałem logów z katalogów konfiguracji, bo to prywatne dane działających instancji. Eksperyment: skrypt w `tools/`, który czyta `delivery.jsonl` i wypisuje p50 i p95 kroków hooka oraz udział porażek. Krzysztof albo agent uruchamia go na własnym katalogu. Zero zmian w daemonie.

**Reguła decyzyjna.**
- Pierwsze 7 dni danych wyznacza poziom odniesienia. Regresja to p95 gorsze o ponad 20% przez 3 dni z rzędu.
- Jeśli p95 całego zdarzenia hooka przekracza 300 ms, profilujemy kroki. Poniżej tego zostawiamy.
- Jeśli ponad 1% wypowiedzi kończy jako niepewne lub niedostarczone, wracamy do pracy nad dostarczaniem. Poniżej 1% temat jest zamknięty.
- Start daemona: próg 5 s jest tymczasowy, bo nie mam żadnego pomiaru. Po 7 dniach zastępuje go poziom odniesienia. Jeśli p95 jest powyżej progu, mierzymy ładowanie modeli. To jedyna liczba, która mogłaby otworzyć na nowo temat modeli pobieranych na żądanie.
- Jeśli po 30 dniach nikt nie użył skryptu, usuwamy dodane pola.

**Pierwszy krok i jak go cofnąć.** Skrypt podsumowujący istniejący ślad (jeden nowy plik w `tools/`). Drugi krok: cztery znaczniki czasu na wypowiedź i czas startu, w tym samym stylu JSONL. Cofnięcie: `git revert`; plik na dysku można skasować ręcznie.

**Pierwszy pomiar, 15 grudnia.** `tools/delivery_report.py` na śladzie instancji deweloperskiej (14.12 15:04 – 15.12 10:11, 0,8 dnia, 29 466 rekordów):
- całe zdarzenie hooka, od przyjścia do odpowiedzi: p50 13 ms, p95 28 ms; najwolniejszy krok `registry`: p50 8,3 ms, p95 16 ms;
- niepewne albo niedostarczone: 1 z 3913 wypowiedzi (0,03%).

Oba wyniki są daleko pod progami (300 ms i 1%). Ślad rotuje przy 4 × 2 MB, a to mieści około jednego pracowitego dnia. Dlatego poziom odniesienia zbiera codzienne zadanie o 22:30, przez 7 dni, w `docs/measurements/delivery-trail.md`.

**Ścieżka.** Bez pytania, bo wszystko zostaje na dysku. Wysyłki do PostHoga nie proponuję. Gdyby lokalne dane pokazały, że potrzebne są liczby od innych użytkowników, to będzie osobne pytanie do Krzysztofa.

### Teza 5. Trasy HTTP: najpierw testy dla 30 nietestowanych, potem tablica tras

**Teza.** Trasy HTTP jako osobne funkcje w słowniku dadzą się testować i mierzyć pojedynczo. Zanim cokolwiek przeniesiemy, trasy muszą mieć testy.

**Dowody.**
- `http_api.py:725-1470`: `_handle_POST` ma 745 linii i 144 rozgałęzienia. Jest zagnieżdżona w `_handler_class` (1063 linie), więc `radon cc` w ogóle jej nie widzi. Najbardziej rozgałęziona funkcja w repo nie ma pomiaru złożoności.
- `http_api.py` ma 60% pokrycia w unit + harness i 70% ze wszystkimi testami. 301 niepokrytych instrukcji to 21% wszystkich niepokrytych w projekcie.
- Z 70 gałęzi tras (GET i POST) żaden test, także integracyjny, nie wykonuje 30. Wśród nich: `/shutdown`, `/shutdown-postpone`, `/shutdown-cancel`, `/interrupt`, `/cancel`, `/pause`, `/resume`, `/abort-recording`, `/mute`, `/voice-mute`. To trasy zamykania i przerywania, czyli obszar otwartych issues #214 i #217. Część logiki pod nimi ma testy na poziomie stanu. Nietestowane jest samo wejście przez HTTP.
- 68 commitów w 90 dni. W 35 z 75 commitów zmieniających `state.py` zmieniał się też `http_api.py`.

**Ryzyko.** Przenoszenie 70 tras naraz to duża zmiana w pliku bez pełnych testów. Możemy zepsuć trasę, której nikt nie testuje.

**Brakujące dane i najtańszy eksperyment.** Pomiar jest już zrobiony, razem z testami integracyjnymi. Lista 30 tras jest gotowa.

**Reguła decyzyjna.** Próg ustawiłem przed pomiarem: powyżej 20 nietestowanych tras najpierw piszemy testy, poniżej 10 zamykamy tezę. Wyszło 30, więc piszemy testy, zaczynając od dziesięciu tras zamykania i przerywania. Trasę przenosimy do własnej funkcji tylko wtedy, gdy i tak ją zmieniamy, i dopiero gdy ma test. Żadnej osobnej akcji „przepisz wszystko”.

**Pierwszy krok i jak go cofnąć.** Commit z testami HTTP dla dziesięciu tras zamykania i przerywania. Do tego zapadka: `_handle_POST` ≤ 745 linii, dopisana do testów z tezy 3. Cofnięcie: `git revert`.

**Ścieżka.** Bez pytania. Same testy, bez zmian w produkcie.

### Teza 6. Z `ListenerState` da się wyjąć 30% metod. Reszty nie dzielić.

**Teza.** Ustawienia, klawisze, style głosów i liczniki można wydzielić z `ListenerState` mechanicznie. Rdzeń (tury, kolejka, karty) zostaje w jednej klasie.

**Dowody.**
- Analiza AST: 201 metod poza konstruktorem, 74 pola. `_lock` używa 170 metod.
- Po pominięciu samej blokady metody rozpadają się na 28 grup, które nie dzielą żadnego pola i nie wołają się nawzajem. Jedna grupa ma 141 metod. Pozostałe 27 grup ma razem 60 metod: klawisze (8), kolory i style głosów (6), 21 par „odczyt + zapis” jednego ustawienia lub licznika (42) i 4 pojedyncze.
- Czyli 60 metod (30%) nie dotyka stanu rozmowy. 141 jest ze sobą splecionych i wspólna blokada jest tam uzasadniona.
- Precedens: kolejka transkryptów wydzielona w PR #206 (`transcript_queue.py`, 100% pokrycia).
- `state.py` to plik z największą liczbą poprawek: 15 commitów `fix` w 90 dni.

**Ryzyko.** Wydzielone ustawienia nadal muszą być zapisywane i publikowane atomowo ze stanem. Jeśli rozdzielimy blokady, wróci błąd z poprzedniego audytu (odrzucona zmiana, która wyciekła do zapisu). Wtedy tracimy to, co naprawił PR #186.

**Brakujące dane i najtańszy eksperyment.** Nie wiem, ile z 15 poprawek dotyczyło tych 60 metod, a ile rdzenia. Jeśli prawie wszystkie rdzenia, wydzielenie ustawień poprawi czytelność, ale nie zmniejszy liczby błędów. Eksperyment: przypisać linie z 15 commitów `fix` do grup metod (`git log -L` albo `git blame`), około godziny pracy agenta.

**Reguła decyzyjna.** Jeśli co najmniej 4 z 15 poprawek dotykały grupy ustawień, wydzielamy ją za obecną fasadą, pod tą samą blokadą. Jeśli mniej niż 4, nie ruszamy; zostaje sama zapadka z tezy 3. Rdzenia 141 metod nie dzielimy, dopóki nie pojawi się w nim grupa co najmniej 15 metod bez wspólnych pól.

**Pierwszy krok i jak go cofnąć.** Pomiar. Skrypt grupujący jest krótki i może trafić do `tools/`. Cofnięcie: usunięcie pliku.

**Ścieżka.** Najpierw pomiar.

**Wynik pomiaru, 15 grudnia 2026.** `uv run --frozen python tools/state_method_groups.py --fixes "90 days ago"`
- Grupowanie odtworzone bez różnic: 201 metod, 74 pola używane przez metody (z `_lock`), 170 metod z `_lock`, 28 grup. Rdzeń ma 141 metod, poza nim jest 60 (klawisze 8, kolory i style głosów 6, 21 par = 42, 4 pojedyncze).
- Jest 15 commitów `fix` w 90 dni, od `cc6018de` (25 września) do `23bf7179` (14 grudnia). Z dawną ścieżką `noisy_coding` wychodzi tyle samo. Liczą się tylko linie kodu, bez komentarzy, docstringów i pustych. Usunięte linie przypisuję do metod w wersji rodzica, dodane do metod w wersji commita. Stała modułu liczy się dla metod i pól, które jej używają.
- Rdzeń: 13 z 15. Grupy poza rdzeniem: **1 z 15**. To `91969612`, dolna granica End silence (`MIN_END_SILENCE_MS`, para `end_silence_ms` / `set_end_silence_ms`). Drugi commit spoza rdzenia, `3e5c0d1c`, zmienił tylko callback `relay_to_live_session`, którego nie używa żadna metoda.
- Same pary „odczyt + zapis”: też 1 z 15. Z komentarzami: 2 z 15, bo dochodzi komentarz przy `REALTIME_IDLE_MINUTES_DEFAULT` w `0cbeb07f` (wariant liczony jednorazowo, skrypt w repo pomija komentarze).
- **Werdykt: 1 < 4, ustawień nie wydzielamy.** Poprawki trafiają w rdzeń, więc wydzielenie nie zmniejszyłoby liczby błędów. Zostaje sama zapadka z tezy 3.

### Teza 7. Usunąć kod, który ma zero użyć, i nie ufać `knip` bez konfiguracji

**Teza.** Martwy kod kosztuje przy każdym wyszukiwaniu i każdej zmianie nazwy. To, co ma zero importów i zero pokrycia, można usunąć bez decyzji. Narzędzie do wykrywania trzeba najpierw sprawdzić na znanych przypadkach.

**Dowody.**
- `src/noisy_studio/openai_backend.py`: 26 instrukcji, 0% pokrycia, zero importów w repo. Nagłówek mówi „STATUS: work in progress”. Jedyny commit od września to zmiana nazwy pakietu. Plik naśladuje stare `tts.synthesize`, sprzed pakietu `providers/`. Issue #36 (OpenAI jako provider) zostaje otwarte, ale i tak byłoby budowane na `providers/base.py`.
- `src/noisy_studio/mobile_server.py` i `listener/mobile.py`: stary mobilny dashboard, 0% pokrycia. Zastąpiła go aplikacja Flutter. Ma jednak komendę `noisy-studio-mobile` w `pyproject.toml:30`.
- `listener/stt_lab.py`: 22% pokrycia; trasa `/stt-lab` bez testu.
- `vulture`: 0 trafień przy pewności 80%, 78 przy 60%. Te 78 wymaga ręcznego przeglądu, więc ich nie ruszamy.
- `knip` w `dashboard/`: 2 „nieużywane” pliki, 37 eksportów, 22 typy, `react` i `react-dom`. **Oba pliki to fałszywy alarm**: `voiceSprites.ts` i `companionDriver.ts` importuje strona przez alias `@dashboard` (`website/src/demo/useRealtimeDriver.ts:23`). `react` może być zależnością Storybooka. Bez konfiguracji obejmującej `website/` wynik `knip` nie nadaje się do usuwania czegokolwiek.
- Lab w dashboardzie: 50 plików, około 5,9 tys. linii. Dwa największe pliki Vue w repo są w Labie (`ReviewWorkspace.vue` 899, `TaskProgress.vue` 666). Lab ma już własne oznaczenia „do usunięcia” w Storybooku (`74df2399`), więc osobnej tezy nie trzeba.
- Lokalnie jest 88 gałęzi, 61 już scalonych z main.

**Ryzyko.** Usuniemy coś używanego spoza miejsca, które sprawdziliśmy. Przykład z tego audytu: dwa pliki z `knip`. Dlatego komenda `noisy-studio-mobile` nie idzie w tej paczce.

**Brakujące dane i najtańszy eksperyment.** `knip` uruchomiony z konfiguracją dla `dashboard/` i `website/` razem. Sprawdzian: nie może zgłosić `voiceSprites.ts` ani `companionDriver.ts`.

**Reguła decyzyjna.** Plik Pythona usuwamy, gdy spełnione są trzy warunki naraz: zero importów w całym repo, zero pokrycia, brak punktu wejścia w `pyproject.toml`. `mobile_server.py` z komendą usuwamy dopiero po zamknięciu #8 (paczka C, decyzja 1). #8 jest zamknięte od 15 grudnia. `knip` przyjmujemy do CI jako raport, który nie blokuje, tylko jeśli przejdzie sprawdzian z dwoma plikami. Jeśli nie przejdzie po godzinie konfiguracji, odpuszczamy to narzędzie.

**Pierwszy krok i jak go cofnąć.** Commit usuwający `openai_backend.py`, po pełnych testach. Cofnięcie: `git revert`. Sprawdzian `knip` nie zostawia nic w repo.

**Ścieżka.** Bez pytania.

### Teza 8. Wydajność strumienia: zamknąć temat, naprawić tylko pomiar

**Teza.** Strumień stanu jest wystarczająco szybki. Dalsza optymalizacja nie ma uzasadnienia w danych. Trzeba tylko poprawić bench i dopisać dwa testy.

**Dowody.**
- `tools/bench_state_stream.py` po PR #211, 95. percentyl:

  | Karty | Budowa stanu | Trzymanie blokady | Cały takt |
  |---:|---:|---:|---:|
  | 200 | 0,33 ms | 0,005 ms | 0,36 ms |
  | 5 000 | 0,42 ms | 0,04 ms | 0,45 ms |
  | 20 000 | 0,80 ms | 0,15 ms | 0,86 ms |
  | 50 000 | 1,49 ms | 0,37 ms | 1,61 ms |

- Takt trwa 100 ms. Przy 50 000 kart budowa zajmuje 1,6% taktu. Przed #211 samo kopiowanie i porównanie przy 50 000 kart trwało 24 ms (mediana z poprzedniego audytu).
- Kolumny „wysyłka” nie cytuję: wg #216 bench mierzy `sendall` pod blokadą, a po #213 każdy klient ma własny writer.

**Ryzyko.** Pomiar jest syntetyczny. Jeśli prawdziwy problem leży w kliencie, który nie czyta, bench go nie pokaże. To opisuje #216.

**Brakujące dane i najtańszy eksperyment.** Czas od zmiany stanu do dostarczenia do gniazda, osobno dla zdrowego i dla zablokowanego klienta. Eksperyment: poprawić bench tak, jak opisuje #216, i dopisać dwa testy z listy priorytetowej tego issue.

**Reguła decyzyjna.** Jeśli po poprawce benchu p95 taktu przy 20 000 kart przekracza 10 ms (10% taktu), optymalizujemy. W przeciwnym razie temat wydajności strumienia jest zamknięty do czasu, aż teza 4 pokaże regresję w prawdziwych danych.

**Pierwszy krok i jak go cofnąć.** Commit z poprawionym benchem i dwoma testami. Cofnięcie: `git revert`.

**Ścieżka.** Bez pytania.

**Wynik, 15 grudnia 2026.** `uv run --frozen python tools/bench_state_stream.py`
- Bench używa produkcyjnego `_Outbox` z writerem per klient (#213). Mierzy czas od zmiany stanu do odczytu łatki z gniazda. Zablokowany klient przez 80 taktów nic nie czyta, jego kolejka przechodzi w resync, potem zostaje odblokowany.
- Wyniki to zakres p95 z 3 przebiegów, w ms. Maszyna była obciążona (load około 7, równolegle pracowali inni agenci), więc liczby nie są porównywalne 1:1 z tabelą wyżej.

  | Karty | Cały takt, sam zdrowy klient | Cały takt, z zablokowanym obok | Dostarczenie do zdrowego, z zablokowanym | Resync pod blokadą | Powrót zablokowanego |
  |---:|---:|---:|---:|---:|---:|
  | 200 | 0,37–1,03 | 0,33–3,72 | 0,34–3,90 | 0,6–0,9 | 0,8–1,3 |
  | 5 000 | 0,54–2,82 | 0,55–1,62 | 0,60–2,60 | 12–17 | 18–41 |
  | 20 000 | 1,10–2,32 | 0,92–1,14 | 0,94–1,18 | 49–56 | 61–84 |
  | 50 000 | 1,77–3,54 | 1,83–2,73 | 1,86–2,83 | 121–125 | 164–172 |

- **Werdykt: p95 taktu przy 20 000 kart to 0,92–1,14 ms z zablokowanym klientem (1,10–2,32 ms bez niego), poniżej progu 10 ms.** Temat wydajności strumienia jest zamknięty, dopóki teza 4 nie pokaże regresji.
- Obserwacja poza regułą: resync buduje pełny snapshot pod blokadą nadawcy, 49–56 ms przy 20 000 kart i około 120 ms przy 50 000. Tak samo działa podłączenie nowego klienta. W tym czasie takt czeka, więc zdrowi klienci dostają jedną łatkę później. Zdarza się to raz na powrót klienta, który nie czytał przez ponad 8 taktów (0,8 s). Nie wpływa na p95.
- Dwa testy z #216 są w `test_state_stream_clients.py`: tick w trakcie resync i zamknięcie bezczynnego klienta. Każdy sprawdziłem mutacją: pierwszy pada bez blokady w `resync`, drugi bez `client.close()`.

## Wcześniejsze wybory: co mówią dane

Żaden z wyborów nie dostał nowych danych, które uzasadniałyby powrót do dyskusji.

| Wybór | Dane z tego audytu | Kiedy wrócić |
|---|---|---|
| Bez Dockera od 3.0 | Zero wzmianek o Dockerze w `src`, `hooks`, `desktop`, `scripts`, `.github`. Z trzech issues z tamtego świata #13 i #18 są zamknięte. #77 zostaje otwarte, bo w `hooks/` leżą jeszcze stare skrypty hooków. Żaden manifest ich nie wskazuje, a ich usunięcie czeka na #72. | Nie wracać. |
| Python zamiast Rusta | 18 224 linie Pythona, 86% pokrycia, 1154 testy w 17 s równolegle. Koszt zmian siedzi w dwóch plikach, nie w języku. | Gdy teza 4 pokaże start daemona powyżej 5 s z winy interpretera, a nie modeli. |
| Port na Linux i Windows | Zaparkowany. 9 issues (#161–#169) zostaje bez zmian. | Na Twoje hasło. |
| Maszyny XState | `dashboard/src/machines`: 650 linii, 8 commitów w 90 dni. Audyt przejść łapie rozjazdy z daemonem. | Gdy liczba naruszeń (teza 4) przekroczy 1 dziennie. |
| Dziennik SQLite | `harness/claude/journal.py`: 175 linii, 4 commity w 90 dni. Mały i stabilny. | Gdy udział niepewnych dostarczeń przekroczy 1%. |
| Strumień WebSocket | Teza 8: 1,6% taktu przy 50 000 kart. | Reguła z tezy 8. |
| Najpierw Storybook | 70 plików stories i 95 plików testów na 89 komponentów Vue. Zero cykli importów. | Nie wracać. |
| Strategia testów | Stosunek testów do kodu 0,79 (14 398 do 18 224 linii). Słabe miejsce to warstwa HTTP (70%, 30 tras bez testu). | Reguła z tezy 5. |

**Szwy platformowe.** Nie planuję portu. Odnotowuję tylko, gdzie kod zależny od macOS jest już skupiony, bo to pomaga także dziś: `playback.py` (sygnały SIGSTOP i SIGCONT do odtwarzacza), `listener/hotkey.py` (481 linii, 75% pokrycia), `listener/caret.py` i `text_insertion.py`. Najwolniejszy test w repo (5,9 s) to `test_caret.py`. Jeśli te pliki będą zmieniane z innego powodu, warto trzymać w nich całą zależność od systemu.

## Gdzie skupiają się błędy

**19 issues z etykietą `bug`:**

| Podsystem | Liczba | Naprawione | Otwarte |
|---|---:|---:|---|
| Aplikacja i pakowanie | 8 | 5 | #72 (połowa Codex), #94 (reszta), #150 |
| Dostarczanie i hooki | 3 | 2 | #111 (do sprawdzenia) |
| Mikrofon i dźwięk | 3 | 3 | brak |
| Dashboard | 3 | 1 | #118, #133 |
| Skille wtyczek | 2 | 0 | #109, #110 (do sprawdzenia) |

11 z 19 jest naprawionych, a nadal otwartych. Etykieta `bug` nie była użyta od 11 listopada. Sześć najnowszych issues (#208–#218) to błędy bez etykiety.

**20 PR-ów poprzedniego audytu, według pliku produkcyjnego:** `state.py` 13, `http_api.py` 9, `daemon.py` 7, `capture.py` 7, `turn_machine.py` 4, `live_sessions.py` 3, `speech.py` 3.

**Commity `fix` w 90 dni (110):** `state.py` 15, `speech.py` 11, `live_sessions.py` 10, `http_api.py` 9, `AgentTabs.vue` 7, `App.vue` 7, `realtime/session.py` 6, `daemon.py` 6.

Trzy źródła wskazują to samo miejsce: stan słuchacza, mowa i sesje live. Tezy 1, 3 i 6 celują właśnie tam.

**CI.** 23 czerwone przebiegi z 300. Cztery listopadowe miały tę samą przyczynę: PortAudio bez serwera dźwięku na runnerze. Naprawia to krok `pulseaudio` w `ci.yml`. Sześć czerwonych z 27 września to czerwony main po serii scaleń, nie losowość. Od 1 grudnia 50 z 50 zielonych.

## Triage 115 issues

Pełna tabela z dowodem dla każdego issue jest w [aneksie](architecture-audit-2026-12-15-triage.md). Każde issue ma jeden status.

| Status | Liczba |
|---|---:|
| Naprawione | 32 |
| Duplikat | 4 |
| Nieaktualne | 6 |
| Aktualne (w tym 4 zawężone) | 73 |
| **Razem** | **115** |

**Paczki do działania:**

| Paczka | Ile | Co zrobić | Kto decyduje |
|---|---:|---|---|
| A | 32 | Zamknąć jako naprawione, z commitem w komentarzu. W tym #120 i #172 z paczki D oraz #94, #214, #217 i #218 (naprawione 15 grudnia). **Stan 15 grudnia: 27 zamkniętych. Zostają #27, #40, #77, #217 i #218, bo są zrobione w części; przy #217 i #218 komentarz mówi, czego brakuje** | Krzysztof, decyzja 1 |
| B | 4 | Zamknąć jako duplikat: #23 → #112, #71 → #79, #86 → #84, #156 → #172. **Stan 15 grudnia: zamknięte #23 i #86 (lista kandydatów przeniesiona do #84) oraz #71 jako zrobione. #156 zostaje: to nie duplikat #172** | Krzysztof, decyzja 1 |
| C | 6 | Zamknąć jako nieaktualne: #8, #13, #18, #30, #42, #75. **Stan 15 grudnia: wszystkie zamknięte, #30 jako zrobione** | Krzysztof, decyzja 1 |
| D | 3 | Zawężone: część zrobiona. Zostają otwarte. Aneks podaje dla każdego jedno zdanie „Zostaje”, czyli nowy zakres: #45, #111, #152 | bez akcji |
| L | 5 | Wchodzą w tezy 1, 2, 3 i 8: #118, #127, #208, #215, #216 (#216 zawężone). **Stan 15 grudnia: #208, #215 i #216 zamknięte po poprawkach** | bez pytania |
| K | 23 | Aktualne: częściowo zrobione albo błąd. Zostają. W tym 8 z paczki D | bez akcji |
| W | 9 | Windows, zaparkowane: #161–#169. Zostają | bez akcji |
| I | 33 | Aktualne pomysły i funkcje. Zostają | bez akcji |

Paczka D jest sprawdzona: z 13 issues dwa są naprawione, trzy zawężone, a osiem aktualnych. Po zamknięciu paczek A, B i C miało zostać 73 otwartych. Zamknąłem 39 issues: 36 z paczek A, B i C oraz 3 z paczki L. Otwartych jest 76, bo sześć z paczek A i B jest zrobionych tylko w części.

**Trzy PR-y zamknięte 15 grudnia, gałęzie zostają:** #90 (rebranding z warstwą zgodności; zastąpił go czysty rename w `d97bad44`), #103 (dźwięk przeglądarki w aplikacji; dashboard nie używa już `getUserMedia`) i #174 (oba jego commity są już na main jako `c9cfed19` i `65905eb4`). #130 idzie do rebase i review w ramach tezy 2. #140 zostaje jako zaparkowany. Tabela z dowodami jest w [aneksie](architecture-audit-2026-12-15-triage.md).

**Jedno znalezisko z triage warte uwagi:** link pobierania na stronie wskazywał beta.1, a wydana jest beta.3. Poprawiony: wersja jest teraz w jednym miejscu (`website/src/release.ts`). Link `/releases/latest/download/` nie zadziała. Wszystkie wydania 3.0 to prerelease, więc „latest” to v2.17.0 bez plików, a nazwy plików mają numer wersji. Przycisk na stronie jest nadal wyłączony (`macDownloadEnabled = false`), więc odwiedzający nie zobaczą zmiany. Automatyczny link to zakres #148.

## Czego nie zmierzyłem

- **Prawdziwe opóźnienia, porażki dostarczania i czas startu.** Wymagają logów działającej instancji. Nie czytałem katalogów konfiguracji ani nie uruchamiałem daemona. Najtańsza droga to teza 4.
- **Losowość testów w CI.** Wszystkie 100 sprawdzonych przebiegów to pierwsza próba, więc nie ma danych o ponowieniach. Lokalnie 15 z 15 zielonych w trybie równoległym.
- **Pokrycie dashboardu i mobile.** Nie uruchamiałem pomiaru pokrycia w Vitest ani we Flutterze.
- **Electron (`desktop/`, 1590 linii JS).** Sprawdziłem tylko ścieżkę zamykania. Nie uruchamiałem jego testów osobno; biegną w CI.
- **Strona i jej backend.** Poza zakresem, z wyjątkiem adresu pobierania.
- **Złożoność `_handle_POST`.** `radon` nie widzi funkcji zagnieżdżonej. Podałem liczbę linii i rozgałęzień policzoną ręcznie.
- **Rozmiar aplikacji.** Nie budowałem paczki. Liczby 437 MB, 231 MB i 135 MB pochodzą z wcześniejszej analizy.

## Jak powtórzyć pomiary

```sh
git log --since="90 days ago" --name-only --format= | sort | uniq -c | sort -rn | head
uv run pytest tests/unit tests/harness -q --durations=15
uv run --with pytest-xdist --with pytest-randomly pytest tests/unit tests/harness -q -n 8
uv run --with coverage coverage run --source=src/noisy_studio -m pytest tests -q
uvx radon cc src/noisy_studio hooks -s -n D
uvx radon mi src/noisy_studio -s
uvx vulture src/noisy_studio hooks --min-confidence 80
uv run --frozen python tools/bench_state_stream.py
cd dashboard && npx vitest run && npx madge --circular --extensions ts,vue src && npx knip
gh run list -w ci -L 300 --json databaseId,conclusion,startedAt
gh issue list --state open -L 200
```

Grupowanie metod `ListenerState`, graf importów i pokrycie po trasach liczyłem krótkimi skryptami AST. Nie są w repo. Tezy 3 i 6 proponują, które z nich warto zachować.
