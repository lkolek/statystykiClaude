# ADR 0003 — Schemat bazy: warstwa surowa i wyliczona

**Status:** zaakceptowane (2026-12-23)

**Kontekst:** rozgałęzione sesje kopiują historię, więc ta sama odpowiedź występuje w kilku plikach. Pliki rosną,
przenoszą się między katalogami i znikają, a liczby mają zostać.

**Decyzja:** warstwa surowa trzyma zawartość każdego pliku osobno, razem z kopiami. Zmieniony plik czytamy w całości
i podmieniamy jego wiersze. Warstwę wyliczoną (tabele `o`, `w`, `p`) odtwarzamy po każdym skanie: każda odpowiedź,
wywołanie i polecenie jest tam raz i należy do najstarszego istniejącego pliku.

**Dlaczego:** ponowny skan daje zawsze ten sam wynik, a definicje miar można zmienić bez czytania transkryptów od nowa.
Odświeżenie trwa około 2–3 s.

**Odrzucone:**
- Dopisywanie od ostatniej pozycji w pliku: szybsze, ale trzeba by przechowywać stan kontekstu między skanami.
- Usuwanie kopii już przy zapisie: po zniknięciu oryginału nie byłoby skąd odtworzyć danych.
