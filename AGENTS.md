## Ważne katalogi
- `docs/` - dokumenty, specyfikacje, także dla agentów AI.
- `docs/ai/` - plany prac i wyniki analiz. Plan główny: `docs/ai/plan-statystyki-claude.md`.
- `docs/adr/` - decyzje architektoniczne.

## ADR
- Decyzje trudne do odwrócenia (stos, źródło danych, schemat bazy, definicje miar) zapisuj jako
  `docs/adr/NNNN-nazwa.md`.
- Krótko, do pół ekranu: status, kontekst w paru zdaniach, decyzja, dlaczego, odrzucone opcje po jednym zdaniu.
  Szczegóły idą do planu.
- Status „proponowane” do czasu akceptacji użytkownika. Zmiana przyjętej decyzji to nowy ADR, a stary dostaje
  status „zastąpione” z odsyłaczem.

## Dane i prywatność
- Transkrypty Claude (`~/.claude/projects`) tylko czytamy. Nigdy ich nie zmieniamy ani nie kasujemy.
- Baza zawiera liczby, nazwy i wskaźniki do transkryptów, bez treści rozmów i wyników narzędzi.
- Do repozytorium nie trafiają prawdziwe transkrypty, ich fragmenty ani baza. Testy używają danych sztucznych.

## Coding Style & Naming Conventions
- Wcięcia: 4 spacje.

## Commenting Standard
Use comments selectively and only where they add information not obvious from code. Prefer intent, assumptions, caveats, and non-obvious behavior over line-by-line narration.

Do not comment code that is already self-explanatory.

Aktualizując kod, aktualizuj komentarze, które dotyczą zmian.

## Commit & Pull Request Guidelines
- Commit and PR messages in Polish.
- Commit messages are short present-tense statements; keep them focused on the change.
- PRs should include: summary of behavior change, linked issue/task id when available, test evidence or steps to reproduce, and notes on API or data shape changes.
- robiąc commity / PR, nie wymieniaj AI/CLAUDE/CODEX jako autora.

## Security & Configuration Tips
- Na gałęzi `main` nie zmieniaj plików: załóż gałąź, powiedz jaką i pracuj dalej.
- Do not commit secrets; prefer environment variables.
- AI wykonuje commit tylko gdy użytkownik poleca to na wprost.
