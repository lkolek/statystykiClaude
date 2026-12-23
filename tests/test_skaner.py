from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from sztuczne import Transkrypt

import skaner
import transkrypt


class SkanerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.kat = Path(self._tmp.name)
        self.zrodlo = self.kat / "projects"
        self.zrodlo.mkdir()
        self.baza = self.kat / "dane" / "test.db"

    def skanuj(self):
        return skaner.skanuj(self.baza, self.zrodlo, self.kat / "brak")

    def pytaj(self, sql, *arg):
        db = sqlite3.connect(self.baza)
        try:
            return db.execute(sql, arg).fetchall()
        finally:
            db.close()

    def test_odpowiedz_z_kilku_rekordow_liczy_sie_raz(self):
        Transkrypt("s1").prompt(0).odpowiedz(4, "m1", [("t1", "Bash", {"command": "ls"})], wyj=50) \
            .wynik(6, "t1", "x" * 220).odpowiedz(9, "m2", wyj=7).zapisz(self.zrodlo, 1000)
        self.skanuj()
        self.assertEqual(self.pytaj("SELECT COUNT(*), SUM(wyj), SUM(cache_odczyt), SUM(czas_ms) FROM o"),
                         [(2, 57, 2000, 7000)])
        self.assertEqual(self.pytaj("SELECT serwer, narzedzie, szczegol, tokeny, czas_ms, krotnosc, ciagniony FROM w"),
                         [("", "Bash", "ls", 100, 2000, 1, 100)])

    def test_rozgaleziona_sesja_nie_dubluje_ale_wydluza_ciagniecie(self):
        def poczatek(sesja):
            return Transkrypt(sesja).prompt(0).odpowiedz(1, "m1", [("t1", "mcp__idea__read_file", {})]) \
                .wynik(2, "t1", "x" * 220).odpowiedz(3, "m2")
        poczatek("s1").odpowiedz(4, "m3").zapisz(self.zrodlo, 1000)
        poczatek("s2").odpowiedz(5, "m4").odpowiedz(6, "m5").zapisz(self.zrodlo, 2000)
        self.skanuj()
        self.assertEqual(self.pytaj("SELECT sesja, COUNT(*) FROM o GROUP BY 1 ORDER BY 1"), [("s1", 3), ("s2", 2)])
        # m2 i m3 w s1 oraz m4 i m5 w s2; wspólne m2 tylko raz
        self.assertEqual(self.pytaj("SELECT sesja, serwer, narzedzie, krotnosc FROM w"), [("s1", "idea", "read_file", 4)])

    def test_kompaktacja_konczy_koszt_ciagniony(self):
        Transkrypt("s1").odpowiedz(1, "m1", [("t1", "Read", {"file_path": "/a/b.PY"})]).wynik(2, "t1", "x" * 220) \
            .odpowiedz(3, "m2").kompaktacja(4).odpowiedz(5, "m3").odpowiedz(6, "m4").zapisz(self.zrodlo, 1000)
        self.skanuj()
        self.assertEqual(self.pytaj("SELECT szczegol, krotnosc FROM w"), [(".py", 1)])

    def test_brakujace_pola_i_nieznane_rekordy_sa_zliczane(self):
        plik = Transkrypt("s1").odpowiedz(1, "m1", effort=None).rekord(type="nowosc", x=1).rekord(type="nowosc", x=2) \
            .rekord(parentUuid=None, type="assistant", message={"content": []}).wynik(2, "nieznany", "x") \
            .zapisz(self.zrodlo, 1000)
        with plik.open("a") as f:
            f.write("{zepsuty\n")
            f.write('{"parentUuid":null,"type":"assist')  # zapis w toku
        self.skanuj()
        self.assertEqual(self.pytaj("SELECT effort FROM o"), [("(brak danych)",)])
        self.assertEqual(dict(self.pytaj("SELECT nazwa, ile FROM nierozpoznane")),
                         {"typ: nowosc": 2, "assistant bez id albo usage": 1, "wynik bez wywołania": 1,
                          "uszkodzony wiersz": 1})

    def test_drugi_przebieg_czyta_tylko_zmienione(self):
        t = Transkrypt("s1").odpowiedz(1, "m1")
        t.zapisz(self.zrodlo, 1000)
        Transkrypt("s2").odpowiedz(1, "n1").zapisz(self.zrodlo, 1500)
        self.assertEqual(self.skanuj()["zmienione"], 2)
        przed = self.pytaj("SELECT * FROM o ORDER BY id")
        self.assertEqual(self.skanuj()["zmienione"], 0)
        self.assertEqual(self.pytaj("SELECT * FROM o ORDER BY id"), przed)
        t.odpowiedz(2, "m2").zapisz(self.zrodlo, 3000)
        self.assertEqual(self.skanuj()["zmienione"], 1)
        self.assertEqual(self.pytaj("SELECT id FROM o ORDER BY id"), [("m1",), ("m2",), ("n1",)])

    def test_znikniecie_transkryptu_nie_usuwa_liczb(self):
        plik = Transkrypt("s1").odpowiedz(1, "m1", wyj=5).zapisz(self.zrodlo, 1000)
        self.skanuj()
        plik.unlink()
        self.assertEqual(self.skanuj()["zniknely"], 1)
        self.assertEqual(self.pytaj("SELECT SUM(wyj) FROM o"), [(5,)])

    def test_przeniesiony_transkrypt_wskazuje_nowe_miejsce(self):
        t = Transkrypt("s1").odpowiedz(1, "m1", [("t1", "Bash", {"command": "ls"})]).wynik(2, "t1", "ok")
        stary = t.zapisz(self.zrodlo, 1000)
        self.skanuj()
        nowy = self.zrodlo / "inny" / stary.name
        nowy.parent.mkdir()
        stary.rename(nowy)
        self.skanuj()
        self.assertEqual(self.pytaj("SELECT sciezka FROM w JOIN plik ON plik.id=plik_id"), [(str(nowy),)])
        self.assertEqual(self.pytaj("SELECT COUNT(*) FROM o"), [(1,)])

    def test_czekanie_na_czlowieka_jest_osobno(self):
        Transkrypt("s1").odpowiedz(0, "m1", [("t1", "AskUserQuestion", {}), ("t2", "Bash", {"command": "make"}),
                                             ("t3", "Bash", {"command": "make"})]) \
            .wynik(60, "t1", "tak").wynik(5, "t2", "ok") \
            .wynik(30, "t3", "ok", permissionDecision={"decision": "accept", "source": "user_temporary"}) \
            .zapisz(self.zrodlo, 1000)
        self.skanuj()
        self.assertEqual(self.pytaj("SELECT id, czas_ms, czeka_ms FROM w ORDER BY id"),
                         [("t1", 0, 60000), ("t2", 5000, 0), ("t3", 0, 30000)])

    def test_sesja_aplikacji_laczy_transkrypty_sprzed_wyczyszczenia(self):
        Transkrypt("stara").odpowiedz(1, "m1").zapisz(self.zrodlo, 1000)
        Transkrypt("nowa").odpowiedz(2, "m2").zapisz(self.zrodlo, 2000)
        aplikacja = self.kat / "aplikacja"
        aplikacja.mkdir()
        (aplikacja / "x.json").write_text(json.dumps(
            {"cliSessionId": "nowa", "priorCliSessionIds": ["stara"], "title": "Praca",
             "remoteMcpServersConfig": [{"uuid": "u-1", "name": "Figma"}]}))
        skaner.skanuj(self.baza, self.zrodlo, aplikacja)
        self.assertEqual(self.pytaj("SELECT sesja, COUNT(*) FROM o GROUP BY 1"), [("nowa", 2)])
        self.assertEqual(self.pytaj("SELECT tytul FROM sesja WHERE id='nowa'"), [("Praca",)])
        self.assertEqual(self.pytaj("SELECT * FROM etykieta"), [("u-1", "Figma")])

    def test_wynik_po_wznowieniu_sesji_nie_liczy_sie_jako_praca(self):
        Transkrypt("s1").odpowiedz(0, "m1", [("t1", "Bash", {"command": "make"}), ("t2", "Agent", {})]) \
            .wynik(90_000, "t1", "ok").wynik(5000, "t2", "ok").zapisz(self.zrodlo, 1000)
        self.skanuj()
        self.assertEqual(self.pytaj("SELECT id, czas_ms, tokeny FROM w ORDER BY id"),
                         [("t1", None, 1), ("t2", 5_000_000, 1)])

    def test_kroki_polecenia(self):
        Transkrypt("s1").odpowiedz(1, "m1", [("t1", "Bash", {"command": "cd /x && git log | head"}),
                                             ("t2", "Bash", {"command": "cat a; ls b"}),
                                             ("t3", "Bash", {"command": "make"})]) \
            .wynik(2, "t1", "x" * 220).wynik(3, "t2", "Exit code 1\n" + "x" * 208, blad=True) \
            .odpowiedz(4, "m2").odpowiedz(5, "m3").zapisz(self.zrodlo, 1000)
        self.skanuj()
        self.assertEqual(self.pytaj("SELECT w_id, program, rodzaj, tok_programu, ciag_programu, k_blad FROM k ORDER BY 1, nr"),
                         [("t1", "git log", "git i GitHub", 100, 200, 0), ("t1", "head", None, 0, 0, 0),
                          ("t2", "cat", "czytanie plików", 0, 0, 0), ("t2", "ls", "szukanie", 0, 0, 1),
                          ("t3", "make", "budowanie i testy", 0, 0, 0)])
        self.assertEqual(self.pytaj("SELECT szczegol, wzorzec FROM w ORDER BY id"),
                         [("git log", None), ("cat, ls", "Exit code 1 · ls"), ("make", None)])

    def test_baza_w_starszej_wersji_jest_uzupelniana(self):
        plik = Transkrypt("s1").odpowiedz(1, "m1", [("t1", "Bash", {"command": "ls"})], wyj=5).zapisz(self.zrodlo, 1000)
        Transkrypt("s2").odpowiedz(1, "n1", [("u1", "Bash", {"command": "ls"})], wyj=7).zapisz(self.zrodlo, 2000)
        self.skanuj()
        plik.unlink()
        self.skanuj()
        db = sqlite3.connect(self.baza)
        db.executescript("DROP TABLE krok; DROP TABLE k; PRAGMA user_version=1;")
        db.close()
        self.assertEqual(self.skanuj()["zmienione"], 1)
        self.assertEqual(self.pytaj("SELECT w_id, program FROM k"), [("u1", "ls")])
        self.assertEqual(self.pytaj("SELECT SUM(wyj) FROM o"), [(12,)])

    def test_dostepne_mcp(self):
        Transkrypt("s1").odpowiedz(1, "m1") \
            .rekord(type="attachment", attachment={"type": "deferred_tools_delta",
                                                   "addedNames": ["mcp__idea__a", "mcp__idea__b", "WebSearch"],
                                                   "needsAuthMcpServers": ["plugin:data:hex"],
                                                   "failedMcpServers": [{"name": "g4ai"}]}) \
            .rekord(type="api-request-shape", shape={"tools": [{"name": "mcp__idea__a", "description": "opis"},
                                                               {"name": "Bash"}]}) \
            .zapisz(self.zrodlo, 1000)
        self.skanuj()
        dane = self.pytaj("SELECT serwer, narzedzie, znaki > 0 FROM mcp_dostepne ORDER BY 2")
        self.assertEqual(dane, [("idea", "a", 1), ("idea", "b", None)])
        self.assertEqual(self.pytaj("SELECT serwer, stan FROM mcp_stan ORDER BY 1"),
                         [("g4ai", "awaria"), ("plugin_data_hex", "logowanie")])


class NazwyTest(unittest.TestCase):
    def test_wzorzec_bledu_nie_zawiera_tresci(self):
        self.assertEqual(transkrypt.wzorzec_bledu("Exit code 128\nfatal: sekret", "git log"),
                         "Exit code 128 · git log")
        self.assertEqual(
            transkrypt.wzorzec_bledu("Nie ma pliku '/a/b.txt' w https://adres.pl/t?k=1 (próba 12)"),
            "Nie ma pliku <…> w <adres> (próba #)")
        self.assertEqual(transkrypt.wzorzec_bledu("EPERM: open /Users/ktos/tajne.md"),
                         "EPERM: open <ścieżka>")


class RepozytoriumTest(unittest.TestCase):
    def test_remote_worktree_i_usuniety_podkatalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            (repo / ".git/worktrees/wt").mkdir(parents=True)
            (repo / ".git/config").write_text('[core]\n\tbare = false\n[remote "origin"]\n\turl = git@host.pl:grupa/nazwa.git\n')
            wt = Path(tmp) / "wt"
            wt.mkdir()
            (wt / ".git").write_text(f"gitdir: {repo}/.git/worktrees/wt\n")
            self.assertEqual(skaner.repozytorium(str(repo)), "grupa/nazwa")
            self.assertEqual(skaner.repozytorium(str(wt)), "grupa/nazwa")
            self.assertEqual(skaner.repozytorium(str(repo / "usuniety/podkatalog")), "grupa/nazwa")
            (repo / ".git/config").write_text("[core]\n")
            self.assertEqual(skaner.repozytorium(str(repo)), "repo (lokalne)")


if __name__ == "__main__":
    unittest.main()
