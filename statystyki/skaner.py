"""Skaner: przenosi nowe i zmienione transkrypty do bazy, a potem odtwarza warstwę wyliczoną.

Zmieniony plik czytamy w całości, bo jego wiersze w bazie mają być funkcją zawartości pliku. Plik, który zniknął,
zostaje w bazie z `istnieje = 0`.
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from itertools import accumulate
from multiprocessing import Pool
from pathlib import Path

import baza
import transkrypt

# Tokenów wyniku narzędzia transkrypt nie zapisuje. Mediana z próbek: 2,17 znaku na token (p10-p90: 1,85-2,63).
ZNAKI_NA_TOKEN = 2.2
PROCESY = 8
# Poniżej tej objętości uruchamianie procesów trwa dłużej niż samo czytanie.
PROG_ROWNOLEGLOSCI = 40_000_000

TRANSKRYPTY = Path.home() / ".claude/projects"
SESJE_APLIKACJI = Path.home() / "Library/Application Support/Claude/claude-code-sessions"

KOLUMNY_ODP = ("id", "nr", "ts", "katalog", "model", "effort", "skill", "plugin", "wej", "cache_zapis", "cache_odczyt",
               "wyj", "czas_ms")
KOLUMNY_WYW = ("id", "odp_id", "ts", "serwer", "narzedzie", "szczegol", "zn_we", "zn_wy", "obrazy", "czas_ms",
               "czeka_ms", "blad", "wzorzec", "poz_uzycia", "poz_wyniku", "nr_wyniku", "nr_konca")
KOLUMNY_KROKU = ("wyw_id", "nr", "program", "rodzaj", "ile", "zn_programu", "zn_rodzaju", "blad")
TABELE_PLIKU = ("odpowiedz", "wywolanie", "krok", "polecenie", "mcp_dostepne", "mcp_stan", "nierozpoznane")


def sesja_pliku(sciezka: str) -> str:
    """Subagent leży w `<sesja>/subagents/agent-*.jsonl` i należy do sesji nadrzędnej."""
    p = Path(sciezka)
    return p.parent.parent.name if p.parent.name == "subagents" else p.stem


def repozytorium(katalog: str) -> str | None:
    """Repozytorium katalogu na podstawie `remote origin`. Działa też dla usuniętego podkatalogu istniejącego repo."""
    biezacy = Path(katalog)
    for poziom in (biezacy, *biezacy.parents):
        git = poziom / ".git"
        try:
            if git.is_file():
                # worktree: plik .git wskazuje <repo>/.git/worktrees/<nazwa>
                wskazany = git.read_text().partition("gitdir:")[2].strip()
                git = Path(re.sub(r"/worktrees/[^/]+/?$", "", os.path.join(poziom, wskazany)))
            if not (git / "config").is_file():
                continue
            ustawienia = (git / "config").read_text(errors="replace")
        except OSError:
            continue
        origin = re.search(r'\[remote "origin"\][^\[]*?\burl\s*=\s*(\S+)', ustawienia)
        if not origin:
            return f"{git.parent.name} (lokalne)"
        nazwa = re.search(r"([^/:]+/[^/:]+?)(\.git)?/?$", origin.group(1))
        return nazwa.group(1) if nazwa else origin.group(1)
    return None


def znajdz(transkrypty: Path) -> dict[str, os.stat_result]:
    pliki = {}
    for wzor in ("*/*.jsonl", "*/*/subagents/*.jsonl"):
        for p in transkrypty.glob(wzor):
            try:
                pliki[str(p)] = p.stat()
            except OSError:
                pass
    return pliki


def _zadanie(sciezka: str):
    try:
        return sciezka, transkrypt.czytaj(sciezka)
    except OSError:
        return sciezka, None


def _wstaw(db, tabela: str, plik_id: int, kolumny: tuple, wiersze) -> None:
    pola = ", ".join(("plik_id", *kolumny))
    znaki = ", ".join("?" * (len(kolumny) + 1))
    db.executemany(f"INSERT INTO {tabela}({pola}) VALUES({znaki})", ((plik_id, *w) for w in wiersze))


def _zapisz_plik(db, sciezka: str, stan: os.stat_result, dane: dict) -> None:
    utworzony = getattr(stan, "st_birthtime", stan.st_mtime)
    db.execute(
        "INSERT INTO plik(sciezka, sesja, rozmiar, mtime_ns, utworzony, istnieje) VALUES(?,?,?,?,?,1) "
        "ON CONFLICT(sciezka) DO UPDATE SET rozmiar=excluded.rozmiar, mtime_ns=excluded.mtime_ns, istnieje=1",
        (sciezka, sesja_pliku(sciezka), stan.st_size, stan.st_mtime_ns, utworzony))
    plik_id = db.execute("SELECT id FROM plik WHERE sciezka=?", (sciezka,)).fetchone()[0]
    for tabela in TABELE_PLIKU:
        db.execute(f"DELETE FROM {tabela} WHERE plik_id=?", (plik_id,))
    _wstaw(db, "odpowiedz", plik_id, KOLUMNY_ODP, ([o.get(k) for k in KOLUMNY_ODP] for o in dane["odpowiedzi"]))
    _wstaw(db, "wywolanie", plik_id, KOLUMNY_WYW,
           ([w.get(k, 0 if k == "blad" else None) for k in KOLUMNY_WYW] for w in dane["wywolania"]))
    _wstaw(db, "krok", plik_id, KOLUMNY_KROKU,
           ((w["id"], nr, *krok) for w in dane["wywolania"] for nr, krok in enumerate(w.get("kroki", ()))))
    _wstaw(db, "polecenie", plik_id, ("ts", "katalog", "nazwa"), dane["polecenia"])
    _wstaw(db, "mcp_dostepne", plik_id, ("serwer", "narzedzie", "znaki"), dane["mcp"])
    _wstaw(db, "mcp_stan", plik_id, ("serwer", "stan"), dane["stany"])
    _wstaw(db, "nierozpoznane", plik_id, ("nazwa", "ile"), dane["nierozpoznane"].items())
    if dane["tytul"] and "/subagents/" not in sciezka:
        db.execute("INSERT INTO sesja(id, tytul) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET tytul=excluded.tytul",
                   (sesja_pliku(sciezka), dane["tytul"]))
    _ustal_repozytoria(db, dane)


def _ustal_repozytoria(db, dane: dict) -> None:
    """Zapamiętuje repozytorium każdego katalogu. Raz ustalone zostaje, także po usunięciu katalogu."""
    katalogi = {o["katalog"] for o in dane["odpowiedzi"]} | {p[1] for p in dane["polecenia"]}
    for katalog in katalogi - {None}:
        repo = repozytorium(katalog)
        if repo is None and not os.path.isdir(katalog) and len(dane["repo_z_pr"]) == 1:
            repo = dane["repo_z_pr"][0]
        db.execute("INSERT INTO katalog VALUES(?,?) ON CONFLICT(sciezka) DO UPDATE SET repo=COALESCE(excluded.repo, repo)",
                   (katalog, repo))


def _metadane_aplikacji(db, sesje: Path) -> None:
    """Tytuły sesji, ich wcześniejsze transkrypty i nazwy konektorów (w nazwach narzędzi są identyfikatory)."""
    for p in sesje.glob("**/*.json"):
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict):
            continue
        glowna = d.get("cliSessionId")
        for ident in {glowna, *(d.get("priorCliSessionIds") or [])} - {None}:
            db.execute("INSERT INTO sesja VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET "
                       "tytul=COALESCE(excluded.tytul, tytul), glowna=COALESCE(excluded.glowna, glowna)",
                       (ident, d.get("title"), glowna))
        for serwer in d.get("remoteMcpServersConfig") or []:
            if isinstance(serwer, dict) and serwer.get("uuid") and serwer.get("name"):
                db.execute("INSERT OR REPLACE INTO etykieta VALUES(?,?)", (serwer["uuid"], serwer["name"]))


def _dzien(ts: int | None) -> str | None:
    return datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d") if ts is not None else None


def przelicz(db) -> None:
    """Odtwarza tabele o, w, k, p: usuwa kopie z rozgałęzionych sesji i liczy koszt ciągniony.

    Właścicielem odpowiedzi jest najstarszy istniejący plik, w którym występuje. Krotność wyniku to liczba odpowiedzi
    wygenerowanych, gdy wynik był w kontekście (do kompaktacji), zsumowana po wszystkich gałęziach.
    """
    # Pojedynczo, bo `executescript` zatwierdza transakcję, a dashboard ma widzieć komplet albo poprzedni stan.
    for polecenie in baza.WYLICZONA.split(";"):
        db.execute(polecenie)
    kolejnosc = [w[0] for w in db.execute("SELECT id FROM plik ORDER BY istnieje DESC, utworzony, id")]
    sesje = dict(db.execute("SELECT plik.id, COALESCE(glowna, sesja) FROM plik LEFT JOIN sesja s ON s.id = sesja"))
    repo = dict(db.execute("SELECT sciezka, repo FROM katalog"))

    wlasciciel: dict[str, tuple] = {}
    narastajaco: dict[int, list[int]] = {}
    wiersze_o = []
    for plik_id in kolejnosc:
        wlasne = [0]
        for o in db.execute("SELECT id, ts, katalog, model, effort, skill, plugin, wej, cache_zapis, cache_odczyt, wyj, "
                            "czas_ms FROM odpowiedz WHERE plik_id=? ORDER BY nr", (plik_id,)):
            nowa = o[0] not in wlasciciel
            wlasne.append(1 if nowa else 0)
            if nowa:
                opis = (repo.get(o[2]) or "(bez repozytorium)", o[3], o[4] or "(brak danych)", o[5])
                wlasciciel[o[0]] = opis
                wiersze_o.append((o[0], plik_id, o[1], _dzien(o[1]), sesje[plik_id], *opis, *o[6:]))
        narastajaco[plik_id] = list(accumulate(wlasne))
    db.executemany(f"INSERT INTO o VALUES({','.join('?' * 15)})", wiersze_o)

    wywolania: dict[str, list] = {}
    for plik_id in kolejnosc:
        suma = narastajaco[plik_id]
        for w in db.execute("SELECT id, odp_id, ts, serwer, narzedzie, szczegol, zn_we, zn_wy, obrazy, czas_ms, "
                            "czeka_ms, blad, wzorzec, poz_uzycia, poz_wyniku, nr_wyniku, nr_konca "
                            "FROM wywolanie WHERE plik_id=?", (plik_id,)):
            krotnosc = suma[w[16]] - suma[w[15]] if w[15] is not None and w[16] is not None else 0
            if w[0] in wywolania:
                wywolania[w[0]][1] += krotnosc
            else:
                wywolania[w[0]] = [(plik_id, *w), krotnosc]
    wiersze_w = []
    for (plik_id, ident, odp_id, ts, serwer, narzedzie, dotyczy, zn_we, zn_wy, obrazy, czas, czeka, blad, wzorzec,
         poz_uzycia, poz_wyniku, _, _), krotnosc in wywolania.values():
        tokeny = round((zn_wy or 0) / ZNAKI_NA_TOKEN)
        wiersze_w.append((ident, plik_id, odp_id, ts, _dzien(ts), sesje[plik_id], *wlasciciel[odp_id], serwer, narzedzie,
                          dotyczy, zn_we, zn_wy, tokeny, obrazy or 0, czas, czeka, blad, wzorzec, krotnosc,
                          tokeny * krotnosc, poz_uzycia, poz_wyniku))
    db.executemany(f"INSERT INTO w VALUES({','.join('?' * 25)})", wiersze_w)

    wiersze_k = []
    for plik_id, w_id, nr, program, rodzaj, ile, zn_programu, zn_rodzaju, blad in db.execute(
            "SELECT plik_id, wyw_id, nr, program, rodzaj, ile, zn_programu, zn_rodzaju, blad FROM krok"):
        wlasne, krotnosc = wywolania[w_id]
        if wlasne[0] == plik_id:
            tok_p, tok_r = round(zn_programu / ZNAKI_NA_TOKEN), round(zn_rodzaju / ZNAKI_NA_TOKEN)
            wiersze_k.append((w_id, nr, program, rodzaj, ile, tok_p, tok_p * krotnosc, tok_r, tok_r * krotnosc, blad))
    db.executemany(f"INSERT INTO k VALUES({','.join('?' * 10)})", wiersze_k)

    polecenia = {}
    for plik_id in kolejnosc:
        for ts, katalog, nazwa in db.execute("SELECT ts, katalog, nazwa FROM polecenie WHERE plik_id=?", (plik_id,)):
            polecenia.setdefault((ts, nazwa), (ts, sesje[plik_id], repo.get(katalog) or "(bez repozytorium)", nazwa))
    db.executemany("INSERT INTO p VALUES(?,?,?,?)", polecenia.values())


def skanuj(sciezka_bazy: Path, transkrypty: Path = TRANSKRYPTY, sesje: Path = SESJE_APLIKACJI) -> dict:
    start = time.time()
    db = baza.otworz(sciezka_bazy)
    try:
        # Blokada od razu, żeby dwa odświeżenia naraz nie policzyły tego samego.
        db.execute("BEGIN IMMEDIATE")
        znane = {s: (r, m, i) for s, r, m, i in db.execute("SELECT sciezka, rozmiar, mtime_ns, istnieje FROM plik")}
        pliki = znajdz(transkrypty)
        zmienione = [s for s, st in pliki.items() if znane.get(s) != (st.st_size, st.st_mtime_ns, 1)]
        zniknely = [s for s, (_, _, istnieje) in znane.items() if istnieje and s not in pliki]
        zmienione.sort(key=lambda s: pliki[s].st_size, reverse=True)

        if sum(pliki[s].st_size for s in zmienione) > PROG_ROWNOLEGLOSCI and len(zmienione) > 1:
            with Pool(min(PROCESY, os.cpu_count() or 1)) as pula:
                for s, dane in pula.imap_unordered(_zadanie, zmienione):
                    if dane is not None:
                        _zapisz_plik(db, s, pliki[s], dane)
        else:
            for s, dane in map(_zadanie, zmienione):
                if dane is not None:
                    _zapisz_plik(db, s, pliki[s], dane)

        db.executemany("UPDATE plik SET istnieje=0 WHERE sciezka=?", ((s,) for s in zniknely))
        _metadane_aplikacji(db, sesje)
        if zmienione or zniknely or not db.execute("SELECT 1 FROM sqlite_master WHERE name='w'").fetchone():
            przelicz(db)
        wynik = {"pliki": len(pliki), "zmienione": len(zmienione), "zniknely": len(zniknely),
                 "sekundy": round(time.time() - start, 1), "kiedy": int(time.time() * 1000)}
        db.execute("INSERT OR REPLACE INTO meta VALUES('ostatni_skan', ?)", (json.dumps(wynik),))
        db.commit()
        return wynik
    finally:
        db.close()
