# statystykiClaude: wstępny plan

Status: wstępny, 2026-12-23. Kodu jeszcze nie ma.

## Cel

Lokalne narzędzie, które z transkryptów zapisywanych już przez Claude Code pokazuje, na co idą tokeny i czas: modele,
`effort`, serwery i narzędzia MCP, skille, pluginy, repozytoria. Uruchamiane poleceniem `statystyki` z pluginu.

Najważniejsze są trzy rzeczy: **drill-down**, **dowolne przedziały czasu** i **zawężanie**. Miejsce wyświetlania
(panel aplikacji czy zwykła przeglądarka) jest wtórne.

## Wymagania

1. Przedziały: dziś, tydzień, miesiąc, dowolny zakres dat; porównanie z poprzednim albo wskazanym okresem.
   Niepełny bieżący tydzień lub miesiąc porównujemy z tą samą częścią poprzedniego.
2. Zawężanie: repozytorium, model, `effort`, serwer MCP, narzędzie, skill. Filtry łączą się i działają na każdym
   poziomie drill-downu. Stan widoku jest w adresie URL, żeby dało się do niego wrócić.
3. Widok główny: tylko podsumowanie i ranking. Szczegóły dopiero po kliknięciu.
4. Drill-down: serwer MCP → narzędzie → lista:
   - największe pojedyncze wyniki,
   - najczęstsze błędy, pogrupowane według wzorca,
   - sesje, w których narzędzia użyto.
5. Koszt ciągniony wyniku (definicja niżej).
6. MCP podłączone, ale nieużywane.
7. Czasy: praca modelu, praca narzędzi i oczekiwanie na człowieka jako osobne wartości.
8. Zero obciążenia Claude w pracy: brak hooków i procesów w tle, działanie tylko na żądanie.

Retrospekcja od sierpnia 2026.

## Ustalenia z próbek (2026-12-23)

| Temat | Wynik |
|---|---|
| Wolumen | 582 pliki, 4,6 GB; pełny skan około 7 s na 8 procesach (Python) |
| Kompletność | Od sierpnia 251 z 252 sesji aplikacji ma transkrypt; z marca–lipca 36 ze 159 |
| Powtórzenia | Jedna odpowiedź to kilka rekordów, a rozgałęzione sesje kopiują historię. Suma bez usuwania powtórzeń zawyża tokeny wyjściowe 3,8 raza |
| Tokeny wyniku | Nie są zapisywane. Mediana 2,17 znaku na token (p10–p90: 1,85–2,63), głównie na podstawie `Bash` i `Read` |
| Repozytorium | 91,6% rekordów z `remote.origin.url`, dalsze 5,6% z powiązanego PR po usunięciu katalogu |
| Błędy | 1229 błędów w 42 narzędziach układa się w 151 wzorców |

### Koszt ciągniony

Definicja: szacowane tokeny wyniku × liczba późniejszych odpowiedzi w tym samym wątku, aż do kompaktacji lub końca.
Mówi, ile tokenów trzeba było ponownie przeczytać z powodu tego wyniku.

Próbka od sierpnia:

| Narzędzie | Wynik, mln tok. | Ciągniony, mln tok. | Krotność |
|---|---|---|---|
| Bash | 68,0 | 3840 | 56 |
| Claude_Browser | 5,9 | 385 | 66 |
| Read | 5,3 | 311 | 59 |
| idea | 0,36 | 40 | 109 |
| WebFetch | 1,6 | 9 | 6 |

`idea` zwraca ponad 4 razy mniej tekstu niż `WebFetch`, a ciągnie ponad 4 razy więcej. Sama długość wyniku tego nie
pokazuje. Zastrzeżenia: to szacunek, bez obrazów; ponowny odczyt z cache jest tańszy niż zwykłe wejście, więc wartości
nie wolno sumować z tokenami wejściowymi jeden do jednego.

### MCP podłączone, ale nieużywane

Źródła są, ale o różnej dokładności:

- `deferred_tools_delta` (od kwietnia): nazwy narzędzi ładowanych na żądanie oraz serwery oczekujące, wymagające
  logowania i takie, które nie wystartowały.
- `api-request-shape` (od października): pełne definicje narzędzi wysłanych do modelu, czyli także ich rozmiar.

Pokazujemy osobno: podłączone i nieużywane, wymagające logowania, nieuruchomione. Narzędzie ładowane na żądanie
zajmuje w kontekście głównie nazwę, więc kandydatami do wyłączenia są przede wszystkim serwery z dużymi definicjami.
Przed październikiem lista może być niepełna.

### Skąd która dana

| Dana | Źródło w transkrypcie | Uwagi |
|---|---|---|
| Tokeny, model | rekord `assistant`: `message.usage`, `message.model` | Liczymy raz na `message.id` |
| Siła działania | `effort` | Od lipca |
| Skill, plugin | `attributionSkill`, `attributionPlugin`, wywołania `Skill` | Pluginy słabo wypełnione |
| Wywołanie narzędzia | para `tool_use` i `tool_result` | Serwer MCP z nazwy `mcp__serwer__narzędzie` |
| Rozmiar wyniku | długość tekstu w `tool_result` | Tokeny szacowane, obrazy liczone osobno |
| Błąd | `is_error` i początek wyniku | W bazie wzorzec bez ścieżek i liczb |
| Czas narzędzia | od `tool_use` do `tool_result` | Obejmuje czekanie na człowieka; `call-started` ma tylko około 13% wywołań |
| Czas sesji | `cost-state` | Czas API i narzędzi łącznie na sesję |
| Koniec kosztu ciągnionego | `compact_boundary` | |
| MCP dostępne | `deferred_tools_delta`, `api-request-shape` | Drugi dopiero od października |
| Repozytorium | `cwd` i `git remote`, potem `pr-link` | Razem około 97% rekordów |

### Niesprawdzone

- Jak oddzielić czekanie na człowieka od pracy narzędzia (kandydaci: `permissionDecision`, `AskUserQuestion`,
  narzędzia czekające na wiadomości).
- Ile tokenów zajmują obrazy; dokładność przelicznika dla narzędzi innych niż `Bash` i `Read`.
- Którą wersję `python3` zobaczy polecenie pluginu; próbki szły na 3.12.
- Szybkość zapisu do SQLite i zapytań na pełnych danych.

## Decyzje

| Decyzja | Uzasadnienie |
|---|---|
| Własne narzędzie | [użytkownik]; gotowe w swoich opisach nie wymieniają `effort`, porównań okresów ani rozmiaru wyników narzędzi MCP |
| Plugin z poleceniem `statystyki` | [użytkownik] |
| Stos technologiczny | [ADR 0001](../adr/0001-stos-technologiczny.md) |
| Źródło danych | [ADR 0002](../adr/0002-zrodlo-danych.md) |

### Do potwierdzenia

1. **Relacja do `ai-usage`.** Rekomendacja: osobno. `ai-usage` zostaje przy kosztach w USD, Codeksie i wielu maszynach,
   tutaj są narzędzia, MCP, `effort` i czasy.

## Architektura

```
~/.claude/projects/**/*.jsonl ─┐
metadane sesji aplikacji ──────┼─> skaner ─> SQLite ─> serwer HTTP (127.0.0.1) ─> dashboard
git remote, PR ────────────────┘                          └─> transkrypt (szczegół po kliknięciu)
```

- **Skaner:** przyrostowy, pamięta rozmiar i pozycję każdego pliku. Nieznane typy rekordów i brakujące pola zlicza
  i pokazuje w dashboardzie, zamiast przerywać. Format transkryptów jest wewnętrzny i zmienia się między wersjami.
- **Baza:** poza repozytorium, `~/Library/Application Support/statystykiClaude/`. Tabele wstępnie: `plik`, `sesja`,
  `repozytorium`, `odpowiedz` (tokeny, model, `effort`, skill), `wywolanie` (narzędzie, znaki, szacowane tokeny, obrazy,
  czasy, błąd, krotność, wskaźnik do rekordu), `mcp_dostepne`.
- **Serwer:** tylko 127.0.0.1, z losowym tokenem w adresie i kontrolą nagłówka `Host`, bo pokazuje treść rozmów.
  Startuje z polecenia i sam się wyłącza po bezczynności.
- **Plugin:** polecenie odświeża bazę, uruchamia serwer i otwiera dashboard. Tylko na żądanie użytkownika.

## Plan prac

1. **Skaner i baza** → weryfikacja: testy na sztucznych transkryptach (powtórzenia, rozgałęzienia, kompaktacja, brak
   pól); sumy zgodne z niezależnym przeliczeniem; drugi przebieg bez zmian nie zmienia wyników.
2. **Serwer, filtry i przedziały, widok główny** → weryfikacja: suma po podziale równa się całości dla każdego filtra;
   porównanie okresów sprawdzone na znanych danych.
3. **Drill-down** (największe wyniki, błędy, sesje, koszt ciągniony, nieużywane MCP) → weryfikacja: przejście od
   serwera do pojedynczego wywołania z zachowaniem filtrów i przedziału.
4. **Plugin z poleceniem `statystyki`** → weryfikacja: instalacja z lokalnego katalogu i uruchomienie w aplikacji;
   sprawdzić, czy krótka nazwa `/statystyki` działa bez przedrostka pluginu.
5. **Opcjonalnie:** mały panel obok czatu z kilkoma liczbami.

Poza zakresem na razie: koszt w USD, Codex, inne maszyny, czat claude.ai, sesje w chmurze.

## Stan bieżący

Repozytorium założone, zasady i plan spisane, stos i źródło danych zaakceptowane. Następna: faza 1.

## Ustalenia i zmiany w trakcie prac

(brak)

## Log

- 2026-12-23 `[prowadząca, opus]` Analiza źródeł danych, próbki metryk, założenie repozytorium i wstępny plan.
- 2026-12-23 `[użytkownik]` Własne narzędzie jako plugin z poleceniem `statystyki`; retrospekcja od sierpnia; koszt
  ciągniony, nieużywane MCP oraz największe wyniki i błędy jako drill-down; najważniejsze są drill-down, przedziały
  i zawężanie; HTTP dopuszczalne.
- 2026-12-23 `[użytkownik]` Zgoda na poprawki `CLAUDE.md` i `AGENTS.md`: bez zasad pracy w kilku sesjach, bez
  powtórzeń i zapisów z Reportera, jaśniejsze zasady pytania i pracy na `main`.
- 2026-12-23 `[użytkownik]` Stos: Python.
- 2026-12-23 `[użytkownik]` Prowadzimy ADR-y, prostsze niż w Reporterze; pierwszy to stos, drugi źródło danych.
- 2026-12-23 `[prowadząca, opus]` Spisane ADR 0001 i 0002.
- 2026-12-23 `[użytkownik]` ADR 0002 zaakceptowany.
