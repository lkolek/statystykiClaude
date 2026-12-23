@AGENTS.md

# Zasady pracy i kodowania przez AI w tym projekcie

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly.
- Pytaj, gdy odpowiedź zmienia wynik albo wybór trudno odwrócić. W pozostałych wypadkach przyjmij założenie i je podaj.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, name what's confusing.
- If you prefer something, include suggested answer.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios. Brakujące pola i nieznane typy rekordów w transkryptach są normalne:
  skaner je zlicza i idzie dalej.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 2a. Kiedy odejść od najprostszego rozwiązania — zapytaj

Domyślnie najprostsze rozwiązanie. Zapytaj (opcje + koszt + rekomendacja), zanim wybierzesz
coś bardziej złożonego, gdy zachodzi któryś warunek:

- **Zapowiedziana zmiana** — użytkownik lub dokumenty mówią „docelowo”, „za chwilę”,
  „w trakcie wyjaśnienia”: zaproponuj punkt rozszerzenia (jedno miejsce, jeden parametr),
  nie implementuj wariantów na zapas.
- **Wolumen** — ścieżka przetwarza gigabajty transkryptów (skan, zapis do bazy,
  zapytania dashboardu): jeśli prosta konstrukcja jest wyraźnie wolniejsza (zapytanie per wiersz, brak
  batcha, brak indeksu), zaproponuj wydajniejszą z szacunkiem zysku.
- **Trudne do odwrócenia** — format konfiguracji, schemat bazy, kontrakt API, struktura
  danych zapisywanych na trwałe.
- **Nowa abstrakcja** — interfejs, hierarchia klas, generator, albo ponad ~50 linii
  ponad wariant najprostszy.

Nie pytaj o wybory wewnętrzne, tanie do zmiany: wybierz prostszy i wspomnij o nim w jednym zdaniu.
Format pytania: 2–3 opcje, każda z kosztem implementacji i skutkiem; pierwsza = rekomendacja.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

## 5. Zapisuj zaplanowane prace i postęp realizacji

Większe kawałki prac zapisuj - jako dokument .md / notatkę. Zapisz w niej:
- podstawowe decyzje, specyfikacje (lub odwołanie do innych dokumentów).
- miejsce na dalsze ustalenia / zmiany dokonane w trakcie prac
- plan prac z podziałem na fazy
- na końcu zapisuj log realizacji prac / implementacji
- wpis w logu zaczynaj od daty oraz roli i modelu autora, np. `[wykonawcza, opus]`;
  role: `prowadząca`, `wykonawcza`, `sprawdzająca`; sesja bez przydzielonej roli pisze
  `prowadząca`. Decyzje użytkownika zapisuj jako `[użytkownik]`.
