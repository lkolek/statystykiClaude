# ADR 0002 — Źródło danych

**Status:** zaakceptowane (2026-12-23)

**Kontekst:** korzystamy z tego, co Claude już zapisuje, bez obciążania go w pracy i z retrospekcją od sierpnia 2026.

**Decyzja:** czytamy transkrypty `~/.claude/projects/**/*.jsonl`, uzupełnione o metadane sesji aplikacji i adres
repozytorium z gita. W bazie są tylko liczby, nazwy i wskaźniki, a treść jest czytana z transkryptu po kliknięciu.
Zniknięcie transkryptu nie usuwa liczb z bazy.

**Dlaczego:** tylko transkrypty mają naraz historię, `effort`, pojedyncze narzędzia MCP i czasy.

**Cena:** format jest [wewnętrzny](https://code.claude.com/docs/en/sessions#where-transcripts-are-stored) i może się
zmienić przy każdej aktualizacji, więc skaner będzie czasem wymagał poprawek.

**Odrzucone:**
- OpenTelemetry: wymaga stale działającego odbiornika i najpewniej nie daje danych wstecz. Wariant zapasowy.
- Wbudowane `/usage`: tylko 24 godziny lub 7 dni, bez projektów i pojedynczych narzędzi MCP.
- Własne hooki: działają w trakcie pracy Claude i nie dają danych wstecz.
