from __future__ import annotations

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from sztuczne import START, Transkrypt

import baza
import serwer
import skaner
import zapytania
from zapytania import Filtr

T0 = int(START.timestamp() * 1000)
DZIEN = 86_400_000


def dane_probne(kat: Path) -> Path:
    """Dwie sesje: jedna w okresie bieżącym, druga dzień wcześniej, z różnymi modelami i narzędziami."""
    Transkrypt("biezaca").prompt(0) \
        .odpowiedz(1, "m1", [("t1", "mcp__idea__read_file", {"path": "a"}), ("t2", "Bash", {"command": "git log"})], wyj=10) \
        .wynik(2, "t1", "treść pliku " * 100).wynik(3, "t2", "Exit code 128\nfatal", blad=True) \
        .odpowiedz(4, "m2", [("t3", "mcp__idea__search", {})], wyj=20, attributionSkill="dataviz") \
        .wynik(5, "t3", [{"type": "text", "text": "abc"}, {"type": "image"}]) \
        .odpowiedz(6, "m3", wyj=30, model="claude-haiku-5-5", effort="medium") \
        .rekord(type="attachment", attachment={"type": "deferred_tools_delta",
                                               "addedNames": ["mcp__idea__read_file", "mcp__figma__x"]}) \
        .rekord(type="custom-title", customTitle="Tytuł próbny").zapisz(kat / "projects", 1000)
    wczoraj = -DZIEN // 1000
    Transkrypt("wczorajsza").odpowiedz(wczoraj, "n1", [("u1", "Bash", {"command": "git log"})], wyj=5) \
        .wynik(wczoraj + 1, "u1", "ok").zapisz(kat / "projects", 500)
    sciezka = kat / "dane.db"
    skaner.skanuj(sciezka, kat / "projects", kat / "brak")
    return sciezka


class Podstawa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.sciezka = dane_probne(Path(cls._tmp.name))


class ZapytaniaTest(Podstawa):
    def setUp(self):
        self.db = baza.do_odczytu(self.sciezka)
        self.addCleanup(self.db.close)

    def test_suma_podzialu_rowna_sie_calosci_dla_kazdego_filtra(self):
        filtry = [{}, {"model": ["claude-opus-5-6"]}, {"serwer": ["idea"]}, {"serwer": [""], "narzedzie": ["Bash"]},
                  {"effort": ["medium"]}, {"blad": ["1"]}]
        for pola in filtry:
            filtr = Filtr(T0, T0 + DZIEN, pola)
            calosc = zapytania.podsumowanie(self.db, filtr)
            for wymiar in ("repo", "model", "effort", "sesja", "dzien"):
                grupy = zapytania.grupy(self.db, wymiar, filtr)
                for miara in ("odpowiedzi", "wyj", "wywolania", "tokeny", "ciagniony", "bledy"):
                    self.assertEqual(sum(g.get(miara) or 0 for g in grupy), calosc[miara], (pola, wymiar, miara))
            for wymiar in ("serwer", "narzedzie"):
                grupy = zapytania.grupy(self.db, wymiar, filtr)
                self.assertEqual(sum(g["wywolania"] for g in grupy), calosc["wywolania"], (pola, wymiar))

    def test_porownanie_okresow(self):
        teraz, przed = Filtr(T0, T0 + DZIEN), Filtr(T0 - DZIEN, T0)
        self.assertEqual(zapytania.podsumowanie(self.db, teraz)["wyj"], 60)
        self.assertEqual(zapytania.podsumowanie(self.db, przed)["wyj"], 5)
        modele = {g["klucz"]: g for g in zapytania.grupy(self.db, "model", teraz, przed)}
        self.assertEqual((modele["claude-opus-5-6"]["wyj"], modele["claude-opus-5-6"]["przed"]["wyj"]), (30, 5))
        self.assertEqual(modele["claude-haiku-5-5"]["przed"], {})

    def test_drill_down_od_serwera_do_tresci(self):
        filtr = Filtr(T0, T0 + DZIEN)
        serwery = {g["klucz"]: g["wywolania"] for g in zapytania.grupy(self.db, "serwer", filtr)}
        self.assertEqual(serwery, {"idea": 2, "": 1})
        filtr.pola["serwer"] = ["idea"]
        self.assertEqual({g["klucz"] for g in zapytania.grupy(self.db, "narzedzie", filtr)}, {"read_file", "search"})
        filtr.pola["narzedzie"] = ["read_file"]
        wywolanie, = zapytania.wywolania(self.db, filtr, "tokeny", 10)
        self.assertEqual((wywolanie["id"], wywolanie["tytul"], wywolanie["krotnosc"]), ("t1", "Tytuł próbny", 2))
        tresc = zapytania.tresc_wywolania(self.db, "t1")
        self.assertIn('"path": "a"', tresc["wejscie"])
        self.assertTrue(tresc["wynik"].startswith("treść pliku"))

    def test_bledy_wedlug_wzorca(self):
        grupy = zapytania.grupy(self.db, "wzorzec", Filtr(T0, T0 + DZIEN, {"blad": ["1"]}))
        self.assertEqual([(g["klucz"], g["bledy"]) for g in grupy], [("Exit code 128 · git log", 1)])

    def test_kroki_i_filtr_programu(self):
        filtr = Filtr(T0, T0 + DZIEN)
        krok, = zapytania.kroki(self.db, "program", filtr, Filtr(T0 - DZIEN, T0))
        self.assertEqual((krok["klucz"], krok["wywolania"], krok["bledy"], krok["przed"]["wywolania"]), ("git log", 1, 1, 1))
        self.assertEqual([k["klucz"] for k in zapytania.kroki(self.db, "rodzaj", filtr)], ["git i GitHub"])
        filtr.pola["program"] = ["git log"]
        calosc = zapytania.podsumowanie(self.db, filtr)
        self.assertEqual((calosc["wywolania"], calosc["odpowiedzi"]), (1, 1))
        filtr.pola = {"rodzaj": ["szukanie"]}
        self.assertEqual(zapytania.podsumowanie(self.db, filtr)["wywolania"], 0)

    def test_nieuzywane_mcp(self):
        stany = {s["klucz"]: s["stan"] for s in zapytania.mcp(self.db, Filtr(T0, T0 + DZIEN))}
        self.assertEqual(stany, {"idea": "używany", "figma": "nieużywany"})

    def test_nieznany_wymiar_i_sortowanie(self):
        with self.assertRaises(ValueError):
            zapytania.grupy(self.db, "id; DROP TABLE o", Filtr())
        with self.assertRaises(ValueError):
            zapytania.wywolania(self.db, Filtr(), "1; --", 5)
        with self.assertRaises(ValueError):
            zapytania.kroki(self.db, "sesja", Filtr())


class SerwerTest(Podstawa):
    def setUp(self):
        self.serwer = serwer.Serwer(self.sciezka, "sekret")
        threading.Thread(target=self.serwer.serve_forever, daemon=True).start()
        self.addCleanup(self.serwer.server_close)
        self.addCleanup(self.serwer.shutdown)

    def pobierz(self, sciezka, metoda="GET", **naglowki):
        pol = http.client.HTTPConnection("127.0.0.1", self.serwer.server_port, timeout=5)
        try:
            pol.request(metoda, sciezka, headers=naglowki)
            odp = pol.getresponse()
            return odp.status, dict(odp.getheaders()), odp.read()
        finally:
            pol.close()

    def test_bez_tokenu_nie_ma_dostepu(self):
        for sciezka in ("/", "/api/stan", "/?token=zly", "/api/wywolania/t1"):
            self.assertEqual(self.pobierz(sciezka)[0], 403, sciezka)
        self.assertEqual(self.pobierz("/api/zakoncz", "POST")[0], 403)

    def test_obcy_host_jest_odrzucany(self):
        self.assertEqual(self.pobierz("/api/stan?token=sekret", Host="zly.example")[0], 403)

    def test_token_przechodzi_do_ciasteczka(self):
        kod, naglowki, _ = self.pobierz("/?token=sekret&widok=narzedzia")
        self.assertEqual((kod, naglowki["Location"]), (303, "/?widok=narzedzia"))
        self.assertIn("HttpOnly; SameSite=Strict", naglowki["Set-Cookie"])
        ciasteczko = naglowki["Set-Cookie"].split(";")[0]
        kod, _, tresc = self.pobierz(f"/api/podsumowanie?od={T0}&do={T0 + DZIEN}&serwer=", Cookie=ciasteczko)
        self.assertEqual((kod, json.loads(tresc)["teraz"]["wywolania"]), (200, 1))

    def test_bledne_parametry_i_brak_sciezki(self):
        self.assertEqual(self.pobierz("/api/podsumowanie?od=abc&token=sekret")[0], 400)
        self.assertEqual(self.pobierz("/api/grupy?wymiar=zly&token=sekret")[0], 400)
        self.assertEqual(self.pobierz("/api/nieznane?token=sekret")[0], 404)
        self.assertEqual(self.pobierz("/../AGENTS.md", Cookie=f"{self.serwer.ciasteczko}=sekret")[0], 404)


if __name__ == "__main__":
    unittest.main()
