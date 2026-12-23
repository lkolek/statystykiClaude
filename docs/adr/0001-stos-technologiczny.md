# ADR 0001 — Stos technologiczny

**Status:** zaakceptowane (2026-12-23)

**Kontekst:** małe, lokalne narzędzie dla jednej osoby. Ma szybko powstać, działać bez instalowania czegokolwiek
i przeczytać kilka gigabajtów transkryptów.

**Decyzja:** Python 3 z samą biblioteką standardową (skaner i lokalny serwer HTTP), baza SQLite, interfejs w zwykłym
JavaScripcie bez budowania.

**Dlaczego:** próbny skan 4,6 GB w Pythonie trwał 7 s, nie ma zależności do utrzymania, a serwer pozwala dociągać
szczegóły po kliknięciu, w panelu aplikacji i w przeglądarce.

**Odrzucone:**
- TypeScript na Node: skan trzeba by sprawdzić od nowa, a zysk jest mały.
- Jeden plik HTML z danymi: szczegóły wszystkich wywołań musiałyby być w nim z góry.
- Panel aplikacji (mod) jako główny widok: nie działa poza Claude, trudniej w nim o filtry i tabele.
