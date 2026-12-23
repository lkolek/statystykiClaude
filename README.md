# statystykiClaude

Lokalny dashboard użycia Claude Code: tokeny, modele i siła działania, narzędzia i serwery MCP, skille, pluginy,
repozytoria, czasy. Czyta transkrypty, które Claude Code i tak zapisuje. Nic nie wysyła i nie działa w tle.

## Instalacja jako plugin

```bash
claude plugin marketplace add /java/gitrepos/statystykiClaude
```

```bash
claude plugin install statystyki@statystyki-claude
```

W nowej sesji polecenie `/statystyki` odświeża dane i otwiera dashboard.

Plugin działa wprost z tego katalogu: zmiany w kodzie wchodzą od następnej sesji, a po przełączeniu na gałąź bez
plików pluginu polecenie zniknie.

## Bez pluginu

```bash
python3 statystyki otworz
```

Inne polecenia: `odswiez` (sam skan), `zakoncz` (zatrzymanie serwera; sam kończy pracę po godzinie bezczynności).
Wymagany jest tylko Python 3.9 lub nowszy.

## Jak czytać liczby

- **Tokeny wyników narzędzi** są szacowane z długości tekstu (2,2 znaku na token), bez obrazów.
- **Koszt ciągniony** to szacowane tokeny wyniku × liczba późniejszych odpowiedzi, które miały go w kontekście.
- **Programy i rodzaj pracy** (dla `Bash` i terminala): polecenie często uruchamia kilka programów, a wynik ma jeden.
  „Koszt pewny” obejmuje wyniki, które na pewno pochodzą z danego programu, a „najwyżej” całe wyniki poleceń, w których
  wystąpił. Wierszy nie należy sumować.
- **Czekanie** to pytania do człowieka, zgody udzielane ręcznie i narzędzia czekające na wiadomość. Reszta czasu
  wywołania to praca narzędzia; równoległe wywołania liczą się osobno, a dłuższe niż godzina są pomijane.
- **Sesja** odpowiada sesji w aplikacji, także gdy była czyszczona i ma kilka transkryptów.

Dane są w `~/Library/Application Support/statystykiClaude/`: liczby, nazwy i wskaźniki do transkryptów, bez treści
rozmów. Nie kasuj tej bazy bez potrzeby, bo przechowuje też liczby z transkryptów, których już nie ma.

## Rozwój

```bash
python3 -m unittest discover -s tests
```

Decyzje: [docs/adr](docs/adr), plan i log: [docs/ai/plan-statystyki-claude.md](docs/ai/plan-statystyki-claude.md).

## Licencja

[MIT](LICENSE)
