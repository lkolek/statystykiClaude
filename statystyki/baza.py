"""Baza SQLite: schemat i połączenia.

Dwie warstwy:
- surowa (plik, odpowiedz, wywolanie, krok, ...): zawartość transkryptów per plik, razem z kopiami z rozgałęzionych sesji;
- wyliczona (o, w, k, p): każda odpowiedź, wywołanie, jego kroki i polecenie raz. Można ją w każdej chwili odtworzyć z surowej.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

WERSJA_SCHEMATU = 2

SUROWA = """
CREATE TABLE IF NOT EXISTS plik(
    id INTEGER PRIMARY KEY,
    sciezka TEXT NOT NULL UNIQUE,
    sesja TEXT NOT NULL,
    rozmiar INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL,
    utworzony REAL NOT NULL,
    istnieje INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS odpowiedz(
    plik_id INTEGER NOT NULL, id TEXT NOT NULL, nr INTEGER NOT NULL, ts INTEGER, katalog TEXT,
    model TEXT, effort TEXT, skill TEXT, plugin TEXT,
    wej INTEGER, cache_zapis INTEGER, cache_odczyt INTEGER, wyj INTEGER, czas_ms INTEGER,
    PRIMARY KEY(plik_id, id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS wywolanie(
    plik_id INTEGER NOT NULL, id TEXT NOT NULL, odp_id TEXT NOT NULL, ts INTEGER,
    serwer TEXT NOT NULL, narzedzie TEXT NOT NULL, szczegol TEXT,
    zn_we INTEGER, zn_wy INTEGER, obrazy INTEGER, czas_ms INTEGER, czeka_ms INTEGER,
    blad INTEGER NOT NULL DEFAULT 0, wzorzec TEXT,
    poz_uzycia INTEGER NOT NULL, poz_wyniku INTEGER, nr_wyniku INTEGER, nr_konca INTEGER,
    PRIMARY KEY(plik_id, id)
) WITHOUT ROWID;
-- Kroki polecenia powłoki; znaczenie pól: powloka.rozlicz().
CREATE TABLE IF NOT EXISTS krok(
    plik_id INTEGER NOT NULL, wyw_id TEXT NOT NULL, nr INTEGER NOT NULL, program TEXT NOT NULL, rodzaj TEXT,
    ile INTEGER NOT NULL, zn_programu INTEGER NOT NULL, zn_rodzaju INTEGER NOT NULL, blad INTEGER NOT NULL,
    PRIMARY KEY(plik_id, wyw_id, nr)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS polecenie(plik_id INTEGER NOT NULL, ts INTEGER, katalog TEXT, nazwa TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS polecenie_plik ON polecenie(plik_id);
CREATE TABLE IF NOT EXISTS mcp_dostepne(
    plik_id INTEGER NOT NULL, serwer TEXT NOT NULL, narzedzie TEXT NOT NULL, znaki INTEGER,
    PRIMARY KEY(plik_id, serwer, narzedzie)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mcp_stan(
    plik_id INTEGER NOT NULL, serwer TEXT NOT NULL, stan TEXT NOT NULL,
    PRIMARY KEY(plik_id, serwer, stan)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS nierozpoznane(
    plik_id INTEGER NOT NULL, nazwa TEXT NOT NULL, ile INTEGER NOT NULL,
    PRIMARY KEY(plik_id, nazwa)
) WITHOUT ROWID;
-- `glowna`: sesja aplikacji może mieć kilka transkryptów (po każdym wyczyszczeniu nowy); tu jest ostatni z nich.
CREATE TABLE IF NOT EXISTS sesja(id TEXT PRIMARY KEY, tytul TEXT, glowna TEXT);
CREATE TABLE IF NOT EXISTS katalog(sciezka TEXT PRIMARY KEY, repo TEXT);
CREATE TABLE IF NOT EXISTS etykieta(serwer TEXT PRIMARY KEY, nazwa TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta(klucz TEXT PRIMARY KEY, wartosc TEXT);
"""

WYLICZONA = """
DROP TABLE IF EXISTS o;
DROP TABLE IF EXISTS w;
DROP TABLE IF EXISTS k;
DROP TABLE IF EXISTS p;
CREATE TABLE o(
    id TEXT PRIMARY KEY, plik_id INTEGER, ts INTEGER, dzien TEXT, sesja TEXT, repo TEXT, model TEXT, effort TEXT,
    skill TEXT, plugin TEXT, wej INTEGER, cache_zapis INTEGER, cache_odczyt INTEGER, wyj INTEGER, czas_ms INTEGER
) WITHOUT ROWID;
CREATE TABLE w(
    id TEXT PRIMARY KEY, plik_id INTEGER, odp_id TEXT, ts INTEGER, dzien TEXT, sesja TEXT, repo TEXT, model TEXT,
    effort TEXT, skill TEXT, serwer TEXT, narzedzie TEXT, szczegol TEXT, zn_we INTEGER, zn_wy INTEGER, tokeny INTEGER,
    obrazy INTEGER, czas_ms INTEGER, czeka_ms INTEGER, blad INTEGER, wzorzec TEXT, krotnosc INTEGER,
    ciagniony INTEGER, poz_uzycia INTEGER, poz_wyniku INTEGER
) WITHOUT ROWID;
CREATE TABLE k(
    w_id TEXT, nr INTEGER, program TEXT, rodzaj TEXT, ile INTEGER, tok_programu INTEGER, ciag_programu INTEGER,
    tok_rodzaju INTEGER, ciag_rodzaju INTEGER, k_blad INTEGER, PRIMARY KEY(w_id, nr)
) WITHOUT ROWID;
CREATE TABLE p(ts INTEGER, sesja TEXT, repo TEXT, nazwa TEXT);
CREATE INDEX o_ts ON o(ts);
CREATE INDEX w_ts ON w(ts);
CREATE INDEX w_narzedzie ON w(serwer, narzedzie, ts);
CREATE INDEX k_program ON k(program);
"""


def katalog_danych() -> Path:
    wlasny = os.environ.get("STATYSTYKI_DANE")
    return Path(wlasny) if wlasny else Path.home() / "Library/Application Support/statystykiClaude"


def otworz(sciezka: Path) -> sqlite3.Connection:
    """Połączenie do zapisu; zakłada brakujące tabele."""
    sciezka.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(str(sciezka), timeout=60)
    db.execute("PRAGMA journal_mode=WAL")
    wersja = db.execute("PRAGMA user_version").fetchone()[0]
    if wersja > WERSJA_SCHEMATU:
        raise SystemExit(f"Baza ma schemat w wersji {wersja}, a program obsługuje {WERSJA_SCHEMATU}.")
    db.executescript(SUROWA)
    if 0 < wersja < WERSJA_SCHEMATU:
        # Transkrypty trzeba przeczytać od nowa. Po tych, których już nie ma, zostają dane w dawnym kształcie.
        db.execute("UPDATE plik SET mtime_ns = 0")
        db.execute("DROP TABLE IF EXISTS w")
    db.execute(f"PRAGMA user_version={WERSJA_SCHEMATU}")
    db.commit()
    return db


def do_odczytu(sciezka: Path) -> sqlite3.Connection:
    db = sqlite3.connect(f"{sciezka.resolve().as_uri()}?mode=ro", uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    return db
