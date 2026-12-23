# ADR 0005 — Rozkład poleceń powłoki na kroki

**Status:** proponowane (2026-12-23)

**Kontekst:** `Bash` to większość wywołań, a 80% poleceń ma co najmniej dwa kroki. Liczenie całego polecenia jako jego
pierwszego programu zaniżało na przykład `grep` ponad trzykrotnie. Wynik i kod wyjścia są jednak wspólne dla wszystkich
kroków.

**Decyzja:**
- Własny, przybliżony rozbiór polecenia w `statystyki/powloka.py`: łańcuchy, potoki, pętle, `bash -c '…'`, podstawienia.
- W bazie tabela kroków: nazwa programu (z podpoleceniem, np. `git log`), rodzaj pracy, liczba użyć. Bez argumentów,
  a uruchomiony plik widnieje jako „skrypt”.
- Wynik przypisujemy programowi albo rodzajowi pracy tylko wtedy, gdy jest to jednoznaczne. Resztę pokazujemy jako
  górną granicę („najwyżej”).
- Błąd dostaje program, który zwrócił kod wyjścia, a w razie wątpliwości „(niejasne)”.

**Dlaczego:** pewna część obejmuje około połowy kosztu ciągnionego i nie zawiera zgadywania.

**Odrzucone:**
- Dzielenie wyniku po równo między kroki: daje pełne sumy, ale zmyślone.
- Biblioteka do składni powłoki: łamie zasadę „tylko biblioteka standardowa” (ADR 0001).
