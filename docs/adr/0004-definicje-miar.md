# ADR 0004 — Definicje miar

**Status:** zaakceptowane (2026-12-23)

**Kontekst:** transkrypt nie zapisuje tokenów wyniku narzędzia ani tego, ile trwało czekanie na człowieka.

**Decyzja:**
- **Tokeny wyniku:** liczba znaków / 2,2, bez obrazów (te liczymy w sztukach).
- **Koszt ciągniony:** tokeny wyniku × liczba późniejszych odpowiedzi z tym wynikiem w kontekście, do kompaktacji,
  zsumowana po wszystkich gałęziach sesji.
- **Czekanie na człowieka:** cały czas pytań, wywołań ze zgodą udzieloną ręcznie i narzędzi czekających na wiadomość.
- **Praca narzędzia:** pozostały czas od wywołania do wyniku. Ponad godzinę uznajemy za niezmierzony (poza `Agent`).
- **Praca modelu:** od ostatniego zdarzenia przed odpowiedzią do jej końca, też najwyżej godzina.
- **Sesja:** sesja aplikacji, także złożona z kilku transkryptów po wyczyszczeniu.

**Dlaczego:** 2,2 to zaokrąglona mediana z 7279 próbek (80% mieści się między 1,85 a 2,63). Bez limitu godziny 8 wywołań
`Bash` dawało 231 fałszywych godzin.

**Odrzucone:**
- Dokładne liczenie tokenów przez API: wymagałoby wysyłania treści rozmów.
- Sam rozmiar wyniku bez krotności: nie odróżnia wyniku przeczytanego raz od ciągniętego przez całą sesję.
