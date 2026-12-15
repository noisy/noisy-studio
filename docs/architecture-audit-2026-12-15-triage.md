# Aneks: triage 115 otwartych issues · 15 grudnia 2026

Stan na rewizji `f82c93d`. Paczkę D sprawdziłem tego samego dnia na `efd921a`. Każde issue ma jeden status bazowy. Kolumna „Teza” wskazuje tezę z [audytu](architecture-audit-2026-12-15.md), jeśli issue do niej wchodzi.

„Naprawione” znaczy: jest commit na main i zachowanie widać dziś w kodzie albo w teście. Paczka D to przypadki, gdzie dowód był niepełny. Po sprawdzeniu dwa przeszły do A, osiem do K, a trzy zostają w D jako zawężone.

## Stan na GitHubie · 15 grudnia, po zamknięciu

Decyzja 1 zapadła na tak. Zamknąłem 39 issues i 3 PR-y. Każde zamknięcie ma komentarz z powodem, commitem i miejscem w kodzie albo w teście. Przed zamknięciem sprawdziłem każde issue z osobna na `54c01d67`, łącznie z listami kontrolnymi.

- Paczka A: 27 z 32 zamkniętych jako naprawione. Zostają #27, #40, #77, #217 i #218, bo są zrobione tylko w części. Powód jest w wierszu.
- Paczka B: zamknięte #23 (duplikat #112) i #86 (duplikat #84; listę kandydatów przeniosłem do #84). #71 zamknięte jako zrobione, bo większość weszła, a reszta jest w #79. #156 zostaje, bo to nie duplikat #172.
- Paczka C: wszystkie 6 zamknięte. #30 jako zrobione, a nie nieaktualne, bo obie jego połowy weszły w `ea7f4a63`.
- Paczka L: zamknięte #208, #215 i #216 po poprawkach z 15 grudnia.
- PR-y #90, #103 i #174 zamknięte bez usuwania gałęzi. Dla #174 sprawdziłem `git patch-id --stable` obu par.
- Żadnego issue nie pominąłem z powodu niewypchniętego commita: wszystkie cytowane commity są na `origin/main`.
- Otwartych issues jest teraz 76.

## Paczka A · zamknąć jako naprawione (32: 27 zamkniętych, 5 zostaje)

| # | Tytuł | Status | Dowód | Teza |
|---|---|---|---|---|
| #27 | Cancel an utterance WHILE still speaking / transcribing (not only i… | **zostaje otwarte**, zrobione w części | klawisz „scratch” przerywa nagranie w trakcie: `e705d943`, `d9ac5fdb`; `state.py:2091`. **Nie zamknięte.** Klawisz (wprowadzony w `ea7f4a63`) przerywa nagranie. W dashboardzie nie ma jednak ✕ w trakcie nagrania i transkrypcji, a anulowanie po końcu nagrania, gdy trwa jeszcze rozpoznawanie, przepada. |  |
| #28 | Floating always-on-top companion widget (non-rectangular voice bubble) | naprawione · **zamknięte** | `8ae491b8` (widget podpięty do daemona i pływający); widget jest w `desktop/main.js`. Natywne pływające okno: `efcb602a`. |  |
| #40 | Spoken messages are delivered to the wrong session, and not to the … | **zostaje otwarte**, zrobione w części | `e0c55dd4` (kontrakt harness, adaptery); komentarz statusowy z 2026-09-13 potwierdza przyczynę. **Nie zamknięte.** Routing i potwierdzenie „delivered to <tab>” są (`e0c55dd4` … `8e185cf8`; `dce7891` z komentarza w issue nie istnieje na main). Tekst wstrzykiwany do sesji nadal nie podaje adresata (punkt 3 issue). |  |
| #41 | Input device selection resets to browser tab after any hardware change | naprawione · **zamknięte** | `55af4462`. Świeża lista urządzeń: `97082713`, `6fde195a`. Komentarz przy zamknięciu mówi, że testu na sprzęcie (odpięcie i podpięcie) nikt nie zapisał. |  |
| #43 | Solo an agent: silence every other agent while focusing on one | naprawione · **zamknięte** | `bc5e220b` (Focus mode), `a7cf4f4d` (przełącznik Focus | ADHD) |  |
| #49 | Per-agent push-to-talk hotkeys (up to 3 agents) | naprawione · **zamknięte** | klawisze rozmowy per karta: `e705d943` (#104); `listener/talk_keys.py`. Klawisze rozmowy (`93cc1362`, `01e49dd2`) działają jak przełącznik, zgodnie ze specyfikacją #104. Trzymania per agent nie ma; komentarz przy zamknięciu to mówi. |  |
| #50 | Hotkey picker: capture the actual keypress instead of a fixed dropdown | naprawione · **zamknięte** | przechwytywanie dowolnego akordu: `e705d943`, `fac2bf51`; `useKeyCapture.ts` |  |
| #54 | New agents get duplicate voices and avatars - the claim ledger is n… | naprawione · **zamknięte** | `01192c8a`, `0a56d2fa`; `test_listener_state.py:501` |  |
| #61 | Interrupting the agent's speech leaves the microphone dead - record… | naprawione · **zamknięte** | `0174eb01` |  |
| #64 | Push-to-talk must interrupt the agent - pressing the key while it s… | naprawione · **zamknięte** | `0174eb01` |  |
| #73 | Dashboard: one WebSocket state stream from the daemon, /status.conv… | naprawione · **zamknięte** | `f062dce2`; `listener/state_stream.py`, PR #211 i #213 |  |
| #76 | Pending voice messages are lost on daemon restart | naprawione · **zamknięte** | `1931c003`, PR #188; `test_history_recovery.py` |  |
| #77 | Phase 6: remove Docker plumbing from the repo (3.0 is native-only) | **zostaje otwarte**, zrobione w części | `dd9430fe`; `git grep -il docker` w src, hooks, desktop, scripts, .github zwraca zero. **Nie zamknięte.** Dockera już nie ma (`8ab9ee57`, `1bdeca87`, `623ae093`, `a660c7b5`, `dd9430fe`). W `hooks/` leżą jednak stare skrypty hooków (`stop.py`, `post_tool_use.py` i inne). Żaden manifest ich nie wskazuje, ale issue każe je usunąć dopiero po zamrożonej kopii hooków, a dla Codexa to wciąż #72. |  |
| #80 | Rebrand Noisy Coding to Noisy Studio; audit compatibility and defer… | naprawione · **zamknięte** | `d97bad44` (PR #89). Otwarty PR #90 jest przez to zbędny. Poprawka: PR #89 to merge `0348f844`, a `d97bad44` to późniejszy commit na main. |  |
| #94 | Desktop build: bundle the offline speech engine (uv sync --extra lo… | naprawione · **zamknięte** | sprawdzenie w wydaniu: `--check-local-engine` (`6557710`); brakujące pliki silnika w paczce (`0b4fdd3`) i phonemizer ≥ 3.5 dla espeak-ng (`9f3856e`); `tests/unit/test_listener_entry.py` |  |
| #95 | Sign and notarize the macOS app (Developer ID) so downloads open wi… | naprawione · **zamknięte** | `a943daf6`; wydania są podpisane i notaryzowane |  |
| #96 | Desktop: loading screen still has the old styling and leaks 'starti… | naprawione · **zamknięte** | `faab48b4`; `Splash.vue` ze story |  |
| #97 | Desktop: ask for the input-monitoring (keystrokes) permission only … | naprawione · **zamknięte** | `43b55e61`, `28e2af7e`; `daemon.py:409` („Boot never prompts”) |  |
| #98 | Desktop: wrong icon in System Settings > Privacy & Security (generi… | naprawione · **zamknięte** | `76dd4c7a` |  |
| #100 | Packaged daemon reports version "dev" - package metadata not bundle… | naprawione · **zamknięte** | `89480e7d`; build wydania sprawdza wersję |  |
| #101 | Closing the last tab leaves a tab-less conversation window | naprawione · **zamknięte** | `f4e0f4d0` |  |
| #104 | Settings: a Hotkeys tab with press-to-capture keys, collision check… | naprawione · **zamknięte** | `e705d943` … `d9ac5fdb` (10 commitów); `HotkeysSettings.vue` |  |
| #117 | Research: prove Claude inbox socket delivery before replacing voice… | naprawione · **zamknięte** | badanie zakończone wdrożeniem: `8f2aadf7` (#120) |  |
| #119 | Refactor agent provider interface: keep hook and transport details … | naprawione · **zamknięte** | `c95e026e`; `docs/agent-provider-boundary.md`, `harness/provider.py` |  |
| #120 | Use socket delivery inside the Claude provider; retain disabled hoo… | naprawione · **zamknięte** | z paczki D. Cel osiągnięty innym projektem: socket tylko budzi sesję, mowę odbiera hook (`bbf88493`, `agent_provider.py:16`, `test_claude_hook_wake.py:43`). Odbiór przez hook potwierdza dostarczenie (`agent_provider.py:48-50`), więc „sent unconfirmed” już nie wisi |  |
| #131 | Messages show ‘delivery unknown’ even after Claude receives and ans… | naprawione · **zamknięte** | `849b5108`; `test_delivery_acknowledgement.py`. Dziś działa ścieżka z `bbf88493`: odbiór przez hook oznacza mowę jako dostarczoną. `849b5108` działa już tylko w trybie socket. |  |
| #141 | Tray menu: 'Show widget' hides the widget and opening the menu re-s… | naprawione · **zamknięte** | `desktop/main.js:576-581`: na macOS klik w ikonę już nie pokazuje widgetu; etykieta zależy od `widget.isShown()` (`:439`). Commit: `9f4ded07`. |  |
| #172 | Dashboard task-progress panel: overview of all agents' tasks + deta… | naprawione · **zamknięte** | z paczki D. Zakresem issue były projekty w Storybooku. Wszystkie są w Labie: przegląd, szczegóły, wariant łączony, motywy, wąski ekran, stany i Review (`fd523ee2` … `1d885b3a`, `lab/task-progress`). Potem panel zbudowano i podłączono (`01d4fa66`, `App.vue:417` i `:502`). Globalnie pokazuje tylko „Ready for review” (`TaskProgressPanel.vue:41`); pełny przegląd postępu to ewentualnie nowe issue |  |
| #175 | Live transcript appends a repeated chunk to long utterances (audio … | naprawione · **zamknięte** | `799cb014` (2026-12-08), sprawdzone na trzech archiwalnych nagraniach z powtórzeniem |  |
| #214 | A lost external speaking update can leave the turn and graceful shu… | naprawione · **zamknięte** | zewnętrzne `/speaking` wygasa po 60 s, wstrzymany klip nie blokuje restartu, pauza pod blokadą stanu (merge `9c325c5`); testy w `test_playback_pause.py`, `test_audio_runtime.py` |  |
| #217 | A shutdown exception can leave a running daemon that rejects every … | **zostaje otwarte**, zrobione w części | jedna ścieżka wyjścia `_exit_daemon` z budżetem czasu (merge `b17ae22`); `tests/unit/test_daemon_exit.py`. **Nie zamknięte, w issue komentarz z zakresem.** Brakuje testu ścieżki `finally` w `_run` z Ctrl+C i spóźnionym zgłoszeniem oraz testu z barierami, który pilnuje kolejności blokad (najpierw admission, potem stan). Psucie obu miejsc w kopii roboczej nie złamało żadnego testu. |  |
| #218 | Quitting the desktop app can lose recently accepted speech before t… | **zostaje otwarte**, zrobione w części | obsługa SIGTERM z zapisem, aplikacja czeka na wyjście demona (`desktop/daemon-stop.js`, merge `b17ae22`); test z prawdziwym procesem w `test_daemon_exit.py`. **Nie zamknięte, w issue komentarz z zakresem.** Brakuje jawnych asercji, że po restarcie rozliczona karta zostaje rozliczona, a przywrócona karta nie gra drugi raz. |  |
## Paczka B · zamknąć jako duplikat (4: 3 zamknięte, 1 zostaje)

| # | Tytuł | Status | Dowód | Teza |
|---|---|---|---|---|
| #23 | Clear one conversation's history from the dashboard, without ending… | duplikat · **zamknięte** | duplikat #112 (to samo: wyczyść jedną rozmowę, zostaw sesję); #112 jest nowszy i bez starych ścieżek |  |
| #71 | Tabs: current conversations in the strip, closed ones in a history … | **zamknięte jako zrobione** | wizja; część zrobiona wg komentarza z 2026-09-13, reszta to dokładnie #79. Poprawka po sprawdzeniu: większość weszła, więc zamknięte jako zrobione. Zamknięcie jako ukrycie (`2128b44f`), przeciąganie (`8443a4d5`), lista Settled z przywracaniem (`26783830`, `a2cf8108`). Reszta historii jest w #79. Wznowienia zakończonej sesji nikt nie śledzi. |  |
| #86 | STT model candidates to evaluate (from chat, day 9) | duplikat · **zamknięte** | lista kandydatów do #84; przenieść jako komentarz do #84. Listę kandydatów przeniosłem komentarzem do #84. |  |
| #156 | Agent progress bar per conversation: self-reported estimate via a t… | **zostaje otwarte**, to nie duplikat | pasek postępu z samooceny agenta to zakres #172 (`report_task`, `01d4fa66`). **Nie zamknięte.** #172 jest już zamknięte. Jest `report_task` (`161a903e`) i paski w szynie rozmowy, ale nie ma paska na karcie, przypomnienia od daemona ani automatycznego postępu z TaskCreate/TaskUpdate. |  |

## Paczka C · zamknąć jako nieaktualne (6: wszystkie zamknięte)

| # | Tytuł | Status | Dowód | Teza |
|---|---|---|---|---|
| #8 | Mobile companion UI (chat-first) as a second layout in the dashboar… | nieaktualne · **zamknięte** | zastąpione aplikacją Flutter (#170, `4bd1f703`). Stary `listener/mobile.py` + `mobile_server.py` ma 0% pokrycia. `mobile.py` i `mobile_server.py` nadal są w repo. | T7 |
| #13 | Zero-restart first install: MCP launcher should speak MCP itself an… | nieaktualne · **zamknięte** | założenie: kontener Dockera i `mcp_exec.sh`. Oba usunięte w 3.0 |  |
| #18 | Daemon detects plugin/container version skew and nudges about the m… | nieaktualne · **zamknięte** | założenie: wtyczka kontra kontener. Dziś aplikacja i wtyczka; rozjazd wersji należy do #146 |  |
| #30 | Tab honesty: release the mic on mute (red recording dot) + dynamic … | **zamknięte jako zrobione** | dashboard nie używa już `getUserMedia` (zero trafień); mikrofon należy do daemona. Zamknięte jako zrobione: obie połowy weszły w `ea7f4a63`. Tytuł i favicon karty nadal ustawia `useTabStatus.ts`; mikrofon przeglądarki zniknął w `72a80514`. |  |
| #42 | Twitch follow notifications via EventSub (and why YouTube cannot do… | nieaktualne · **zamknięte** | dotyczy narzędzia czatu streama (`chatwatch.py`), którego nie ma w tym repo |  |
| #75 | Harness adapter: claude-channel (push into an idle Claude session v… | nieaktualne · **zamknięte** | cel (budzenie bezczynnej sesji Claude bez long-pollingu) osiągnięty dostarczaniem przez socket: `8f2aadf7`. Dziś socket tylko budzi sesję (`bbf88493`), a mowę nadal odbiera hook. |  |

## Otwarte PR-y (5: 3 zamknięte)

Trzy zamknięte 15 grudnia (gałęzie zostają), jeden do rebase, jeden zostaje. Konflikty z main sprawdziłem lokalnie przez `git merge-tree`.

| PR | Tytuł | Zalecenie | Dowód |
|---|---|---|---|
| #90 | Complete technical rebrand with compatibility support and rollout r… | **zamknięty** | zastąpił go czysty rename w `d97bad44` (PR #89) |
| #103 | fix(desktop): keep browser audio out of native app | **zamknięty** | dashboard nie używa już `getUserMedia` |
| #130 | Add gradual Git quality hooks and matching CI/CD gates | rebase i review | teza 2 planuje #127 jako następny krok. PR jest 513 commitów za main i ma 7 plików w konflikcie: trzy workflowy, `README.md`, dwa testy integracyjne i `uv.lock`. `.quality-baseline.json` trzyma skróty plików z września, więc trzeba go wygenerować od nowa |
| #140 | Add Grok as a hook harness beside Claude and Codex | zostawić | 468 commitów za main, 2 pliki w konflikcie (`hooks/_hook_flow.py`, `harness/hook_common.py`). Main nie ma harnessu Grok i żadne issue go nie śledzi. Komentarz z 22 września odkłada Groka na później. PR zmienia też `hooks/claude_hook.py`. Czy wraca, to decyzja produktowa, nie dowód |
| #174 | fix: keep mic capture alive when PortAudio hangs on device loss | **zamknięty** | oba commity są już na main z tym samym patch-id: `6f9ca5ba` = `c9cfed19`, `c9eae55d` = `65905eb4` |

## Paczka D · zawężone, zostają otwarte (3)

Sprawdzone 15 grudnia na `efd921a`. Z 13 issues: #120 i #172 przeszły do A, a #60, #78, #82, #109, #110, #115, #126 i #151 przeszły do K. Trzy poniżej są zrobione w części. Zdanie „Zostaje” to nowy zakres issue, gotowy do wpisania w opis.

| # | Tytuł | Status | Dowód | Teza |
|---|---|---|---|---|
| #45 | Agents in other conversations talk over the user (and eat their words) | zawężone | Zrobione: klip każdej rozmowy czeka, aż użytkownik skończy (`f8d91265`, `state.py:2137`, `test_listener_state.py:60`). Push-to-talk w trakcie cudzego klipu odkłada go i puszcza od nowa (`7a3a0884`, `test_barge_in.py:64`). **Zostaje:** w trybie auto mowa w trakcie klipu go nie przerywa i ginie, bo mikrofon jest wtedy wyciszony; to celowe (`daemon.py:95-96`) |  |
| #111 | Idle sessions go deaf after a daemon restart: the surviving Stop-ho… | zawężone | Zrobione dla Claude: po restarcie socket budzi bezczynną sesję bez nowego hooka (`3f5ca700`, `test_claude_restart_recovery.py:54`). **Zostaje:** Codex. Jego listener Stop dostaje po restarcie `stand_down` (`hook_gateway.py:193-194`), bo dzierżawa ginie przy wczytaniu (`conversations.py:496`). W `/events` jest tylko „deaf” po wygaśnięciu (`http_api.py:816`) |  |
| #152 | Dashboard panel: agent provider usage vs plan limits per harness (C… | zawężone | Zrobione: daemon zbiera limity Claude i Codex (`eb8d79e3`, `http_api.py:580`, `docs/provider-usage.md`). Panel zbudowano, a 27 listopada zdjęto go z widoku, bo źle działał (`54252820`). **Zostaje:** decyzja, czy panel wraca; projekt czeka w `lab/provider-limits` |  |

## Paczka L · wchodzi w tezy (5: 3 zamknięte)

| # | Tytuł | Status | Dowód | Teza |
|---|---|---|---|---|
| #118 | First-run gate ('Welcome to Noisy Studio') is inline in App.vue wit… | aktualne | bramka pierwszego uruchomienia nadal inline w `App.vue:283`, bez story | T3 |
| #127 | Configure Git hooks and CI quality gates: auto-fix, formatting, lin… | aktualne | brak hooków gita. PR #130 otwarty od 2026-09-20: 7 plików w konflikcie, baseline do odtworzenia (tabela PR-ów niżej) | T2 |
| #208 | Capture follow-up: a cancelled turn or remote PTT can affect the ne… | **zamknięte** | kolejność `/ptt` a przypisanie klipu (`http_api.py:1372`); powody anulowania. Zamknięte: `1cc5ca93`, `d9dc3919`, `fb4f1dbf`, `16f31664` (merge `54c01d67`). | T1 |
| #215 | Close the remaining regression coverage gaps from the audit reviews | **zamknięte** | luki w testach regresji po audycie; brak limitu czasu w testach blokujących. Zamknięte: testy i poprawki z merge `54c01d67`, limit czasu testów z `d37b40d1`. | T2 |
| #216 | Stream follow-up: cover resync ordering and writer cleanup, and bou… | **zamknięte** | zrobione: dwa testy priorytetowe i bench z writerem per klient (merge `aed6194`). Zostaje: termin wysyłki dla klienta, który nie czyta, log pierwszego nieudanego odświeżenia, przypadek dekodera w `stateStream.spec.ts`. Potem weszła też reszta: termin wysyłki, log pierwszego nieudanego odświeżenia i przypadek dekodera (merge `b274755`). | T8 |

## Paczka K · aktualne, częściowo zrobione albo błąd (23)

Osiem z nich przyszło z paczki D po sprawdzeniu: #60, #78, #82, #109, #110, #115, #126, #151.

| # | Tytuł | Status | Dowód | Teza |
|---|---|---|---|---|
| #24 | Configurable audio cues for daemon states (thinking, recording, ...) | aktualne | szum nagrywania wdrożony w 2.15.0; brak sygnału „agent myśli” |  |
| #34 | Dashboard: render markdown in conversation cards (agents can only s… | aktualne | `richText.ts` obsługuje pogrubienie i listy; nagłówki i tabele celowo nie |  |
| #36 | Provider abstraction: support OpenAI voice APIs (STT + TTS) alongsi… | aktualne | abstrakcja providerów jest (PR #47); `openai_backend.py` nie ma importerów i ma 0% pokrycia | T7 |
| #38 | Long utterances: 180s hard cap silently truncates + live STT loses … | aktualne | kierunek uzgodniony 2026-09-15 (części zamiast limitu); niewdrożone |  |
| #60 | Easter egg: TARS-style humor / honesty settings | aktualne | z paczki D. Suwaki humoru i szczerości są od lipca (`ed491b32`), czyli sprzed issue. Głosowej reakcji na ruch suwaka nie ma, a skill każe nie potwierdzać zmian (`skills/character-matrix/SKILL.md:105-106`). To raczej pomysł z paczki I |  |
| #66 | Dashboard and companion widget disagree about what the daemon means… | aktualne | tura jest wspólna po PR #198; pozostałych rozbieżności nie weryfikowałem |  |
| #72 | Native app must ship a frozen copy of the hooks - production runs t… | aktualne | połowa Claude zrobiona (`8ab9ee57`, `hooks/native.sh`); Codex nadal startuje przez `uv run` (`hooks/codex.json`, `codex.mcp.json`) |  |
| #78 | Tab state 'not listening' (deaf): pick the look, wire it into Agent… | aktualne | z paczki D. Daemon zgłasza stan „deaf” (`conversations.py:291`), ale dashboard go nie czyta: poza story w `dashboard/src` nie ma słowa „deaf” |  |
| #82 | Dashboard keeps a local copy of every conversation's history: insta… | aktualne | z paczki D. Kopia historii w pamięci ze strumienia stanu była punktem wyjścia issue (`f062dce2`, #73, ten sam dzień). Prośby issue nie są zrobione: karta pokazuje nową rozmowę dopiero po odpowiedzi daemona (`useDaemonState.ts:255-260`), bez daemona wraca do poprzedniej (`:266`), a po przeładowaniu strony historii nie ma |  |
| #83 | One rule for every dashboard action: pending intent, daemon confirm… | aktualne | reguła wdrożona dla wyboru rozmowy (#182) i ustawień (#204); reszta akcji nie |  |
| #105 | Scratch is too easy to hit by mistake - make a scratched recording … | aktualne | scratch tylko loguje zdarzenie (`state.py:2091`); brak 60 s na odzyskanie |  |
| #109 | Character Matrix: ship the character-matrix skill in both plugins a… | aktualne | z paczki D. Instrukcja `[CHARACTER]` nadal prosi o potwierdzenie i nie wskazuje skilla (`http_api.py:1009-1010`). Na starcie sesji nie ma briefingu z wartościami. Codex nie ma tego skilla |  |
| #110 | Ship the three user skills (setup, voice-conversations, character-m… | aktualne | z paczki D. `codex-skills/` ma tylko `noisy-studio`. W `.claude-plugin/plugin.json` nie ma wpisu `skills`. Nie wiadomo, czy wtyczka Claude ładuje `skills/` bez tego wpisu; nikt nie sprawdził tego na czystej instalacji |  |
| #115 | Tab strip: the 'working' state is a 6 px violet dot nobody notices | aktualne | z paczki D. „Working” to nadal statyczna fioletowa kropka 6 px (`AgentTabs.vue:436`, `:568-569`). Nie ma ruchu ani różnicy między „thinking” a „working” |  |
| #124 | Redesign mobile companion from scratch: design options and access w… | aktualne | projekt i połączenie w main (`4bd1f703`, `05e2c564`); dostęp bez publicznego IP nadal otwarty (`mobile/README.md:41`) |  |
| #126 | Session usage and per-message cost only for paid engines; per-direc… | aktualne | z paczki D. Telemetria zawsze pokazuje dolary, także dla silników lokalnych (`ConversationTelemetry.vue:53-66`). Dymek przy zerowym koszcie pokazuje „—” (`bubbleStatus.ts:59`). Wypowiedź nie zapisuje silnika, a katalog nie mówi, który silnik jest płatny |  |
| #128 | Claude Code edit-time hooks: automatically format changed files and… | aktualne | osobna warstwa wygody; zależy od #127 | T2 |
| #133 | Tab strip: a clicked tab keeps its focus ring after a hotkey switch… | aktualne | pierścień fokusu po przełączeniu hotkeyem; nie odtwarzałem |  |
| #148 | Website downloads: automatically link the newest verified macOS rel… | aktualne | link wskazywał beta.1; teraz beta.3, ustawiona ręcznie w jednym miejscu (`website/src/release.ts`). `/releases/latest/download/` nie pomoże: wszystkie wydania 3.0 to prerelease, więc „latest” to v2.17.0 bez plików, a nazwy plików mają numer wersji. Przycisk jest nadal wyłączony (`macDownloadEnabled = false`) |  |
| #150 | DMG installer window opens scrolled and has no background art (no d… | aktualne | `desktop/package.json:65`: cel dmg bez konfiguracji okna i tła |  |
| #151 | Empty conversation hint depends on turn detection: 'just say hello'… | aktualne | z paczki D. Pusta rozmowa ma stały tekst „Start a conversation” (`ConversationLog.vue:127`), bez trybu i klawisza |  |
| #170 | Mobile app (Android + iOS, Flutter) to talk to agents remotely: age… | aktualne | fundament w main (`4bd1f703`); issue zbiorcze, zostaje otwarte |  |
| #173 | STT keyterms: bias transcription toward hard names with a dynamical… | aktualne | jedna globalna lista wdrożona (`9db27818`, `cd095699`); zostaje lista per rozmowa |  |

## Paczka W · Windows, zaparkowane (9)

| # | Tytuł | Status | Dowód | Teza |
|---|---|---|---|---|
| #161 | Native Windows support for 3.0: OS audio in and out without a brows… | aktualne | port zaparkowany 2026-12-14; plan na lokalnej gałęzi; bez akcji |  |
| #162 | Windows foundation: packaged engine, safe lifecycle and first nativ… | aktualne | port zaparkowany 2026-12-14; plan na lokalnej gałęzi; bez akcji |  |
| #163 | Windows audio output: native streaming playback, pause and interrup… | aktualne | port zaparkowany 2026-12-14; plan na lokalnej gałęzi; bez akcji |  |
| #164 | Windows microphone: WASAPI selection, permissions and device recovery | aktualne | port zaparkowany 2026-12-14; plan na lokalnej gałęzi; bez akcji |  |
| #165 | Windows hotkeys: key-down/key-up push-to-talk through the existing … | aktualne | port zaparkowany 2026-12-14; plan na lokalnej gałęzi; bez akcji |  |
| #166 | Windows agent integration: frozen hooks/MCP and authenticated Claud… | aktualne | port zaparkowany 2026-12-14; plan na lokalnej gałęzi; bez akcji |  |
| #167 | Windows desktop: installer, transparent widget and tray behavior | aktualne | port zaparkowany 2026-12-14; plan na lokalnej gałęzi; bez akcji |  |
| #168 | Windows release: signing, clean-machine acceptance and download doc… | aktualne | port zaparkowany 2026-12-14; plan na lokalnej gałęzi; bez akcji |  |
| #169 | Optional Windows offline speech: packaged Whisper and Kokoro CPU pa… | aktualne | port zaparkowany 2026-12-14; plan na lokalnej gałęzi; bez akcji |  |

## Paczka I · aktualne pomysły i funkcje (33)

| # | Tytuł | Status | Dowód | Teza |
|---|---|---|---|---|
| #6 | Queue navigation UX: what should clicking a future card do — and is… | aktualne | pytanie projektowe |  |
| #14 | Daemon detects an agent whose speak tool is missing and coaches the… | aktualne | brak wykrywania w kodzie |  |
| #20 | Lip sync: animate the avatar's mouth while TTS audio plays | aktualne | pomysł |  |
| #26 | Detect and surface Claude Code UI states that block the voice conve… | aktualne | brak wykrywania stanów TUI |  |
| #31 | Stray micro-transcripts ("There's", "Like") get delivered and needl… | aktualne | brak filtra krótkich transkryptów |  |
| #39 | Generic event inbox: /event endpoint + wake policy + dedup (voice b… | aktualne | pomysł |  |
| #46 | Research: TTS provider headroom - voice supply is the real constrai… | aktualne | badanie |  |
| #48 | Faster local TTS: Kokoro is ~5 s per reply on CPU - evaluate Piper … | aktualne | badanie; `tools/bench_voice.py` daje punkt odniesienia |  |
| #51 | Agents should know the product's features and suggest them at the r… | aktualne | pomysł |  |
| #52 | Zero-friction onboarding: no API key, free trial via our own key br… | aktualne | pomysł produktowy |  |
| #53 | Spawn a new agent from noisy-coding itself (claude --background + o… | aktualne | pomysł; jest przepis testu ręcznego |  |
| #57 | wake word! | aktualne | pomysł bez opisu |  |
| #58 | Support effective speech playback speeds up to 3× | aktualne | odroczone; zakres 0,7–1,5× w `audioControls.ts:10` |  |
| #59 | Meeting mode: one room, several agents from different systems, taki… | aktualne | pomysł |  |
| #70 | Voice providers: show which engines do live vs batch, and redesign … | aktualne | projekt |  |
| #74 | Harness adapter: codex-app-server (wake an idle Codex, typed-messag… | aktualne | adapter niezbudowany |  |
| #79 | Conversation history panel: bring back closed tabs, sorted by last … | aktualne | panel historii; przywracanie kart już istnieje w API |  |
| #81 | On interrupt, tell the agent what was heard and what was cut (idea,… | aktualne | pomysł, nieplanowany |  |
| #84 | Evaluate Nemotron as an STT alternative to Whisper | aktualne | badanie |  |
| #112 | Clear the messages of one conversation while keeping the tab and th… | aktualne | brak czyszczenia jednej rozmowy w API |  |
| #113 | Show harness and model behind each conversation, via the harness co… | aktualne | brak plakietki modelu |  |
| #123 | Investigate a one-command Claude Code install (marketplace add + in… | aktualne | README nadal podaje dwie komendy |  |
| #139 | Show word-level playback progress and resume interrupted replies | aktualne | pomysł |  |
| #142 | Widget: small 'Open dashboard' icon in the top-right corner | aktualne | brak ikony w widgecie |  |
| #143 | Minimal companion widget: a big avatar and tiny cues only, no text … | aktualne | pomysł, nieplanowany |  |
| #144 | Language settings: clarify recognition vs speech languages for each… | aktualne | badanie |  |
| #145 | Audio controls: finish provider-aware availability and explanations… | aktualne | propozycja w Storybooku, niewdrożona |  |
| #146 | Investigate the macOS app update flow for 3.0: mechanism, soft/hard… | aktualne | brak mechanizmu aktualizacji |  |
| #147 | README: hero video at the top, a screen recording of the whole Reco… | aktualne | README bez wideo |  |
| #149 | Website: Windows/Linux 'Notify me' waitlist - wire the existing Pla… | aktualne | formularz jest, backendu brak |  |
| #153 | Per-harness tab colours (Claude, Codex, ...) with defaults, overrid… | aktualne | niezbudowane |  |
| #154 | Run agentic exploratory testing tools against Noisy Studio (dashboa… | aktualne | badanie |  |
| #155 | Show the agent's working directory per conversation (next to the mo… | aktualne | `cwd` nie jest czytane z hooków |  |
