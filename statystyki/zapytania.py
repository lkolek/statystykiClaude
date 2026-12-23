"""Zapytania dashboardu. Każde przyjmuje ten sam filtr, więc liczby zgadzają się między poziomami drill-downu."""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field

import transkrypt
from skaner import ZNAKI_NA_TOKEN

WSPOLNE = ("repo", "model", "effort", "skill", "sesja")
# Pola samego wywołania. W odniesieniu do odpowiedzi znaczą: „odpowiedzi, które wykonały takie wywołanie”.
WYWOLANIA = ("serwer", "narzedzie", "szczegol", "wzorzec", "blad", "program", "rodzaj")
# Te są polami kroków polecenia; filtr wybiera wywołania, które zawierają taki krok.
KROKOWE = ("program", "rodzaj")
WYMIARY = (*WSPOLNE, "dzien", "serwer", "narzedzie", "szczegol", "wzorzec")
SORTOWANIA = ("tokeny", "ciagniony", "czas_ms", "czeka_ms", "ts", "obrazy")
LIMIT_TRESCI = 200_000

SUMY_O = ("COUNT(*) odpowiedzi, COUNT(DISTINCT sesja) sesje, SUM(wej) wej, SUM(cache_zapis) cache_zapis, "
          "SUM(cache_odczyt) cache_odczyt, SUM(wyj) wyj, SUM(czas_ms) czas_modelu")
SUMY_W = ("COUNT(*) wywolania, COUNT(DISTINCT sesja) sesje_w, SUM(blad) bledy, SUM(tokeny) tokeny, SUM(zn_we) zn_we, "
          "SUM(obrazy) obrazy, SUM(ciagniony) ciagniony, SUM(czas_ms) czas_narzedzi, SUM(czeka_ms) czeka")


@dataclass
class Filtr:
    od: int | None = None
    do: int | None = None
    pola: dict[str, list[str]] = field(default_factory=dict)

    def _pola(self, nazwy) -> tuple[list[str], list]:
        czesci, wartosci = [], []
        for nazwa in nazwy:
            wybrane = self.pola.get(nazwa)
            if wybrane:
                warunek = f"{nazwa} IN ({','.join('?' * len(wybrane))})"
                czesci.append(f"id IN (SELECT w_id FROM k WHERE {warunek})" if nazwa in KROKOWE else warunek)
                wartosci += wybrane
        return czesci, wartosci

    def _czas(self) -> tuple[list[str], list]:
        czesci, wartosci = [], []
        if self.od is not None:
            czesci.append("ts >= ?")
            wartosci.append(self.od)
        if self.do is not None:
            czesci.append("ts < ?")
            wartosci.append(self.do)
        return czesci, wartosci

    def dla_wywolan(self) -> tuple[str, list]:
        c1, w1 = self._czas()
        c2, w2 = self._pola((*WSPOLNE, *WYWOLANIA))
        return " AND ".join(c1 + c2) or "1", w1 + w2

    def dla_odpowiedzi(self) -> tuple[str, list]:
        c1, w1 = self._czas()
        c2, w2 = self._pola(WSPOLNE)
        c3, w3 = self._pola(WYWOLANIA)
        if c3:
            c2.append(f"id IN (SELECT odp_id FROM w WHERE {' AND '.join(c3)})")
        return " AND ".join(c1 + c2) or "1", w1 + w2 + w3


def _slownik(wiersz) -> dict:
    return {k: wiersz[k] for k in wiersz.keys()}


def _etykiety(db) -> dict[str, str]:
    return {"": "Narzędzia wbudowane", **dict(tuple(w) for w in db.execute("SELECT serwer, nazwa FROM etykieta"))}


def _tytuly(db) -> dict[str, str]:
    return dict(tuple(w) for w in db.execute("SELECT id, tytul FROM sesja"))


def podsumowanie(db, filtr: Filtr) -> dict:
    war_o, par_o = filtr.dla_odpowiedzi()
    war_w, par_w = filtr.dla_wywolan()
    wynik = _slownik(db.execute(f"SELECT {SUMY_O} FROM o WHERE {war_o}", par_o).fetchone())
    wynik.update(_slownik(db.execute(f"SELECT {SUMY_W} FROM w WHERE {war_w}", par_w).fetchone()))
    return {k: v or 0 for k, v in wynik.items()}


def _kwantyle(db, kolumny: str, war: str, par: list) -> dict[tuple, tuple]:
    """Mediana i 95. percentyl czasu; średnią zafałszowałyby pojedyncze bardzo długie wywołania."""
    czasy = defaultdict(list)
    for *klucz, czas in db.execute(f"SELECT {kolumny}, czas_ms FROM w WHERE {war} AND czas_ms IS NOT NULL "
                                   f"AND czeka_ms = 0 ORDER BY czas_ms", par):
        czasy[tuple(klucz)].append(czas)
    return {k: (v[len(v) // 2], v[int(0.95 * (len(v) - 1))]) for k, v in czasy.items()}


def _grupy(db, wymiar: str, filtr: Filtr) -> dict[tuple, dict]:
    kolumny = "serwer, narzedzie" if wymiar == "narzedzie" else wymiar
    ile = 2 if wymiar == "narzedzie" else 1
    grupy: dict[tuple, dict] = defaultdict(dict)
    if wymiar in WSPOLNE or wymiar == "dzien":
        war, par = filtr.dla_odpowiedzi()
        for w in db.execute(f"SELECT {kolumny}, {SUMY_O} FROM o WHERE {war} AND {wymiar} IS NOT NULL GROUP BY {kolumny}",
                            par):
            grupy[tuple(w)[:ile]].update(list(_slownik(w).items())[ile:])
    war, par = filtr.dla_wywolan()
    for w in db.execute(f"SELECT {kolumny}, {SUMY_W}, MAX(ts) ostatnio FROM w WHERE {war} AND {wymiar} IS NOT NULL "
                        f"GROUP BY {kolumny}", par):
        grupy[tuple(w)[:ile]].update(list(_slownik(w).items())[ile:])
    if wymiar in ("serwer", "narzedzie", "szczegol"):
        for klucz, (mediana, p95) in _kwantyle(db, kolumny, f"{war} AND {wymiar} IS NOT NULL", par).items():
            grupy[klucz].update(mediana=mediana, p95=p95)
    return grupy


def grupy(db, wymiar: str, filtr: Filtr, poprzedni: Filtr | None = None) -> list[dict]:
    if wymiar not in WYMIARY:
        raise ValueError(f"nieznany wymiar: {wymiar}")
    teraz = _grupy(db, wymiar, filtr)
    przed = _grupy(db, wymiar, poprzedni) if poprzedni else {}
    etykiety = _etykiety(db)
    tytuly = _tytuly(db) if wymiar == "sesja" else {}
    wynik = []
    for klucz in teraz.keys() | przed.keys():
        wiersz = {"klucz": klucz[-1], "nazwa": str(klucz[-1]), **teraz.get(klucz, {})}
        if wymiar == "narzedzie":
            wiersz.update(serwer=klucz[0], nazwa_serwera=etykiety.get(klucz[0], klucz[0]))
        elif wymiar == "serwer":
            wiersz["nazwa"] = etykiety.get(klucz[0], klucz[0])
        elif wymiar == "sesja":
            wiersz["nazwa"] = tytuly.get(klucz[0]) or f"sesja {klucz[0][:8]}"
        if poprzedni:
            wiersz["przed"] = przed.get(klucz, {})
        wynik.append(wiersz)
    return wynik


def _kroki(db, wymiar: str, filtr: Filtr) -> dict[str, dict]:
    war, par = filtr.dla_wywolan()
    miara = {"program": "programu", "rodzaj": "rodzaju"}[wymiar]
    dodatkowy = ""
    if wymiar == "program" and filtr.pola.get("rodzaj"):
        # Po wejściu w rodzaj pracy pokazujemy jego programy, a nie wszystko, co było w tych samych poleceniach.
        dodatkowy = f"AND rodzaj IN ({','.join('?' * len(filtr.pola['rodzaj']))})"
        par = [*par, *filtr.pola["rodzaj"]]
    return {w["klucz"]: _slownik(w) for w in db.execute(f"""
        SELECT klucz, COUNT(*) wywolania, SUM(ile) uzycia, COUNT(DISTINCT sesja) sesje_w, SUM(tok) tokeny,
               SUM(ciag) ciagniony, SUM(tokeny) tokeny_maks, SUM(ciagniony) ciagniony_maks, SUM(bledy) bledy,
               MAX(ts) ostatnio
        FROM (SELECT {wymiar} klucz, sesja, ts, tokeny, ciagniony, SUM(ile) ile, SUM(tok_{miara}) tok,
                     SUM(ciag_{miara}) ciag, SUM(k_blad) bledy
              FROM (SELECT id, sesja, ts, tokeny, ciagniony FROM w WHERE {war}) JOIN k ON w_id = id
              WHERE {wymiar} IS NOT NULL {dodatkowy} GROUP BY klucz, id)
        GROUP BY klucz""", par)}


def kroki(db, wymiar: str, filtr: Filtr, poprzedni: Filtr | None = None) -> list[dict]:
    """Programy albo rodzaje pracy z poleceń powłoki.

    `tokeny` i `ciagniony` obejmują tylko wyniki przypisane jednoznacznie, a `*_maks` całe wyniki wywołań, w których krok
    wystąpił. Jedno wywołanie liczy się przy każdym swoim programie, więc wierszy nie wolno sumować.
    """
    if wymiar not in KROKOWE:
        raise ValueError(f"nieznany wymiar: {wymiar}")
    teraz = _kroki(db, wymiar, filtr)
    przed = _kroki(db, wymiar, poprzedni) if poprzedni else {}
    return [{"klucz": n, "nazwa": n, **teraz.get(n, {}), **({"przed": przed.get(n, {})} if poprzedni else {})}
            for n in teraz.keys() | przed.keys()]


def wywolania(db, filtr: Filtr, sort: str, limit: int) -> list[dict]:
    if sort not in SORTOWANIA:
        raise ValueError(f"nieznane sortowanie: {sort}")
    war, par = filtr.dla_wywolan()
    etykiety, tytuly = _etykiety(db), _tytuly(db)
    wiersze = db.execute(
        f"SELECT id, ts, sesja, repo, model, effort, serwer, narzedzie, szczegol, zn_we, zn_wy, tokeny, obrazy, czas_ms, "
        f"czeka_ms, blad, wzorzec, krotnosc, ciagniony FROM w WHERE {war} ORDER BY {sort} DESC LIMIT ?", [*par, limit])
    return [{**_slownik(w), "nazwa_serwera": etykiety.get(w["serwer"], w["serwer"]),
             "tytul": tytuly.get(w["sesja"]) or f"sesja {w['sesja'][:8]}"} for w in wiersze]


def tresc_wywolania(db, ident: str) -> dict | None:
    """Wejście i wynik wywołania, czytane na żądanie z transkryptu."""
    w = db.execute("SELECT sciezka, poz_uzycia, poz_wyniku FROM w JOIN plik ON plik.id = plik_id WHERE w.id = ?",
                   (ident,)).fetchone()
    if w is None:
        return None
    wejscie = wynik = None
    obrazy = 0
    rekord = transkrypt.fragment(w["sciezka"], w["poz_uzycia"]) or {}
    for blok in _bloki(rekord):
        if blok.get("id") == ident:
            polecenie = blok.get("input") or {}
            wejscie = json.dumps(polecenie, ensure_ascii=False, indent=2)
            if isinstance(polecenie.get("command"), str):
                wejscie = polecenie["command"]
    rekord = transkrypt.fragment(w["sciezka"], w["poz_wyniku"]) or {} if w["poz_wyniku"] is not None else {}
    for blok in _bloki(rekord):
        if blok.get("tool_use_id") == ident:
            _, obrazy, wynik = transkrypt.rozmiar_wyniku(blok.get("content"))
    return {"wejscie": _utnij(wejscie), "wynik": _utnij(wynik), "obrazy": obrazy, "dostepna": wejscie is not None}


def _bloki(rekord: dict) -> list[dict]:
    wiadomosc = rekord.get("message")
    tresc = wiadomosc.get("content") if isinstance(wiadomosc, dict) else None
    return [b for b in tresc if isinstance(b, dict)] if isinstance(tresc, list) else []


def _utnij(tekst: str | None) -> str | None:
    if tekst is None or len(tekst) <= LIMIT_TRESCI:
        return tekst
    return f"{tekst[:LIMIT_TRESCI]}\n\n[ucięte: pokazano {LIMIT_TRESCI} z {len(tekst)} znaków]"


def mcp(db, filtr: Filtr) -> list[dict]:
    """Serwery MCP dostępne w sesjach z wybranego okresu, z liczbą użyć i kosztem samych definicji narzędzi."""
    bez_wywolan = Filtr(filtr.od, filtr.do, {k: v for k, v in filtr.pola.items() if k in WSPOLNE})
    war, par = bez_wywolan.dla_odpowiedzi()
    odpowiedzi = {w[0]: w[1] for w in db.execute(f"SELECT plik_id, COUNT(*) FROM o WHERE {war} GROUP BY 1", par)}
    sesja_pliku = {w[0]: w[1] for w in db.execute("SELECT DISTINCT plik_id, sesja FROM o")}
    serwery: dict[str, dict] = defaultdict(lambda: {
        "sesje": set(), "narzedzia": set(), "definicje": {}, "ciagniony": 0.0, "stany": set()})
    for plik_id, serwer, narzedzie, znaki in db.execute("SELECT plik_id, serwer, narzedzie, znaki FROM mcp_dostepne"):
        if plik_id in odpowiedzi:
            s = serwery[serwer]
            s["sesje"].add(sesja_pliku[plik_id])
            s["narzedzia"].add(narzedzie)
            if znaki:
                s["definicje"][narzedzie] = znaki
                s["ciagniony"] += znaki / ZNAKI_NA_TOKEN * odpowiedzi[plik_id]
    for plik_id, serwer, stan in db.execute("SELECT plik_id, serwer, stan FROM mcp_stan"):
        if plik_id in odpowiedzi:
            serwery[serwer]["stany"].add(stan)

    war, par = bez_wywolan.dla_wywolan()
    uzycia = defaultdict(lambda: {"narzedzia": {}, "sesje": 0})
    for w in db.execute(f"SELECT serwer, narzedzie, COUNT(*) FROM w WHERE {war} AND serwer <> '' GROUP BY 1, 2", par):
        uzycia[w[0]]["narzedzia"][w[1]] = w[2]
    for w in db.execute(f"SELECT serwer, COUNT(DISTINCT sesja) FROM w WHERE {war} AND serwer <> '' GROUP BY 1", par):
        uzycia[w[0]]["sesje"] = w[1]
    ostatnio = {w[0]: w[1] for w in db.execute("SELECT serwer, MAX(ts) FROM w GROUP BY 1")}

    etykiety = _etykiety(db)
    wynik = []
    for serwer in serwery.keys() | uzycia.keys():
        s, u = serwery[serwer], uzycia[serwer]
        if u["narzedzia"]:
            stan = "używany"
        elif s["narzedzia"]:
            stan = "nieużywany"
        else:
            stan = "wymaga logowania" if "logowanie" in s["stany"] else "nie wystartował"
        wynik.append({
            "klucz": serwer, "nazwa": etykiety.get(serwer, serwer), "stan": stan,
            "sesje": len(s["sesje"]), "sesje_uzyte": u["sesje"], "wywolania": sum(u["narzedzia"].values()),
            "narzedzia": len(s["narzedzia"] | u["narzedzia"].keys()), "narzedzia_uzyte": len(u["narzedzia"]),
            "definicje": round(sum(s["definicje"].values()) / ZNAKI_NA_TOKEN), "def_ciagniony": round(s["ciagniony"]),
            "ostatnio": ostatnio.get(serwer),
        })
    return wynik


def skille(db, filtr: Filtr, poprzedni: Filtr | None = None) -> list[dict]:
    """Skille: uruchomienia (przez model i poleceniem) oraz tokeny odpowiedzi, które Claude Code im przypisał."""
    def policz(f: Filtr) -> dict[str, dict]:
        wynik: dict[str, dict] = defaultdict(lambda: {"uruchomienia": 0, "odpowiedzi": 0, "wyj": 0, "cache_odczyt": 0})
        war, par = f.dla_wywolan()
        for w in db.execute(f"SELECT szczegol, COUNT(*) FROM w WHERE {war} AND serwer = '' AND narzedzie = 'Skill' "
                            f"AND szczegol IS NOT NULL GROUP BY 1", par):
            wynik[w[0]]["uruchomienia"] += w[1]
        war, par = f.dla_odpowiedzi()
        for w in db.execute(f"SELECT skill, COUNT(*), SUM(wyj), SUM(cache_odczyt), COUNT(DISTINCT sesja) FROM o "
                            f"WHERE {war} AND skill IS NOT NULL GROUP BY 1", par):
            wynik[w[0]].update(odpowiedzi=w[1], wyj=w[2], cache_odczyt=w[3], sesje=w[4])
        # Polecenia nie mają modelu ani narzędzia, więc przy takim filtrze ich nie doliczamy.
        if not set(f.pola) - {"repo", "sesja"}:
            c1, w1 = f._czas()
            c2, w2 = f._pola(("repo", "sesja"))
            for w in db.execute(f"SELECT nazwa, COUNT(*) FROM p WHERE {' AND '.join(c1 + c2) or '1'} GROUP BY 1", w1 + w2):
                if w[0] in wynik or ":" in w[0]:
                    wynik[w[0]]["uruchomienia"] += w[1]
        return wynik

    teraz, przed = policz(filtr), policz(poprzedni) if poprzedni else {}
    puste = {"uruchomienia": 0, "odpowiedzi": 0, "wyj": 0, "cache_odczyt": 0}
    return [{"klucz": n, "nazwa": n, "plugin": n.split(":", 1)[0] if ":" in n else "", **(teraz.get(n) or puste),
             **({"przed": przed.get(n) or {}} if poprzedni else {})} for n in teraz.keys() | przed.keys()]


def wartosci_filtrow(db) -> dict:
    etykiety = _etykiety(db)

    def lista(kolumna: str, tabela: str = "o") -> list[dict]:
        return [{"klucz": w[0], "nazwa": etykiety.get(w[0], w[0]) if kolumna == "serwer" else w[0]} for w in db.execute(
            f"SELECT {kolumna}, COUNT(*) FROM {tabela} WHERE {kolumna} IS NOT NULL GROUP BY 1 ORDER BY 2 DESC")]

    narzedzia = [{"klucz": w[1], "serwer": w[0], "nazwa": w[1]} for w in db.execute(
        "SELECT serwer, narzedzie, COUNT(*) FROM w GROUP BY 1, 2 ORDER BY 3 DESC")]
    return {"repo": lista("repo"), "model": lista("model"), "effort": lista("effort"), "skill": lista("skill"),
            "serwer": lista("serwer", "w"), "narzedzie": narzedzia}


def stan(db) -> dict:
    skan = db.execute("SELECT wartosc FROM meta WHERE klucz='ostatni_skan'").fetchone()
    zakres = db.execute("SELECT MIN(ts), MAX(ts) FROM o").fetchone()
    return {
        "skan": json.loads(skan[0]) if skan else None, "od": zakres[0], "do": zakres[1],
        "bez_transkryptu": db.execute("SELECT COUNT(*) FROM plik WHERE istnieje=0").fetchone()[0],
        "nierozpoznane": [_slownik(w) for w in db.execute(
            "SELECT nazwa, SUM(ile) ile FROM nierozpoznane GROUP BY 1 ORDER BY 2 DESC LIMIT 20")],
        "znaki_na_token": ZNAKI_NA_TOKEN,
    }
