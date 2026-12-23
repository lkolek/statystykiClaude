"""Lokalny serwer dashboardu.

Pokazuje treść rozmów, więc słucha tylko na 127.0.0.1, sprawdza nagłówek Host (ochrona przed DNS rebinding) i wymaga
tokenu: raz w adresie, potem w ciasteczku. Po godzinie bez żądań kończy pracę.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import sys
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

import baza
import zapytania
from zapytania import Filtr

BEZCZYNNOSC_S = 3600
KOD = Path(__file__).resolve().parent
WEB = KOD.parent / "web"
PLIKI = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/wykresy.js": ("wykresy.js", "text/javascript"), "/style.css": ("style.css", "text/css")}


def wersja_kodu() -> str:
    """Zmienia się po aktualizacji pluginu; po niej działający serwer trzeba uruchomić od nowa."""
    skrot = hashlib.sha256()
    for p in sorted([*KOD.glob("*.py"), *WEB.glob("*")]):
        skrot.update(p.name.encode() + p.read_bytes())
    return skrot.hexdigest()[:16]


class Serwer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, sciezka_bazy: Path, token: str, port: int = 0):
        super().__init__(("127.0.0.1", port), Obsluga)
        self.sciezka_bazy, self.token = sciezka_bazy, token
        self.wersja = wersja_kodu()
        self.ostatnie_zadanie = time.monotonic()
        self.skanowanie = threading.Lock()

    @property
    def ciasteczko(self) -> str:
        # Ciasteczka nie rozróżniają portów, stąd port w nazwie.
        return f"statystyki_{self.server_port}"

    def pilnuj_bezczynnosci(self) -> None:
        while time.monotonic() - self.ostatnie_zadanie < BEZCZYNNOSC_S:
            time.sleep(30)
        self.shutdown()


class Obsluga(BaseHTTPRequestHandler):
    server: Serwer
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def _wyslij(self, kod: int, tresc: bytes, typ: str = "application/json", **naglowki) -> None:
        self.send_response(kod)
        self.send_header("Content-Type", f"{typ}; charset=utf-8")
        self.send_header("Content-Length", str(len(tresc)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                                    "base-uri 'none'; form-action 'none'")
        for nazwa, wartosc in naglowki.items():
            self.send_header(nazwa.replace("_", "-"), wartosc)
        self.end_headers()
        self.wfile.write(tresc)

    def _json(self, dane, kod: int = 200) -> None:
        self._wyslij(kod, json.dumps(dane, ensure_ascii=False).encode())

    def _dopuszczone(self, parametry: dict) -> bool:
        """Sprawdza Host i token; przy pierwszym wejściu przenosi token z adresu do ciasteczka."""
        port = self.server.server_port
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self._wyslij(403, "Nieznany host".encode(), "text/plain")
            return False
        podany = parametry.pop("token", [None])[0]
        zapisane = SimpleCookie(self.headers.get("Cookie", "")).get(self.server.ciasteczko)
        if not podany and zapisane and hmac.compare_digest(zapisane.value.encode(), self.server.token.encode()):
            return True
        if podany and hmac.compare_digest(podany.encode(), self.server.token.encode()):
            if self.command == "POST" or self.path.startswith("/api/"):
                return True
            reszta = urlencode(parametry, doseq=True)
            self._wyslij(303, b"", "text/plain", Location=f"/?{reszta}" if reszta else "/", Set_Cookie=(
                f"{self.server.ciasteczko}={self.server.token}; HttpOnly; SameSite=Strict; Path=/"))
            return False
        self._wyslij(403, "Brak dostępu. Otwórz dashboard poleceniem statystyki.".encode(), "text/plain")
        return False

    def do_GET(self):
        self.server.ostatnie_zadanie = time.monotonic()
        adres = urlsplit(self.path)
        parametry = parse_qs(adres.query, keep_blank_values=True)
        if not self._dopuszczone(parametry):
            return
        if adres.path in PLIKI:
            nazwa, typ = PLIKI[adres.path]
            self._wyslij(200, (WEB / nazwa).read_bytes(), typ)
        elif adres.path.startswith("/api/"):
            self._api(unquote(adres.path[5:]), parametry)
        else:
            self._wyslij(404, b"", "text/plain")

    def do_POST(self):
        self.server.ostatnie_zadanie = time.monotonic()
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        adres = urlsplit(self.path)
        if not self._dopuszczone(parse_qs(adres.query)):
            return
        if adres.path == "/api/odswiez":
            with self.server.skanowanie:
                # Osobny proces: skaner sam uruchamia procesy, czego nie warto robić z wątku serwera.
                skan = subprocess.run([sys.executable, str(KOD), "odswiez"], capture_output=True, text=True)
            if skan.returncode:
                self._json({"blad": skan.stderr.strip()[-500:] or "skan nie powiódł się"}, 500)
            else:
                self._json(json.loads(skan.stdout))
        elif adres.path == "/api/zakoncz":
            self._json({"ok": True})
            threading.Thread(target=self.server.shutdown).start()
        else:
            self._wyslij(404, b"", "text/plain")

    def _api(self, nazwa: str, par: dict) -> None:
        def liczba(klucz: str) -> int | None:
            return int(par[klucz][0]) if par.get(klucz, [""])[0] else None

        try:
            pola = {k: par[k] for k in (*zapytania.WSPOLNE, *zapytania.WYWOLANIA) if k in par}
            filtr = Filtr(liczba("od"), liczba("do"), pola)
            poprzedni = Filtr(liczba("pod"), liczba("pdo"), pola) if "pod" in par else None
            db = baza.do_odczytu(self.server.sciezka_bazy)
            try:
                if nazwa == "podsumowanie":
                    dane = {"teraz": zapytania.podsumowanie(db, filtr),
                            "przed": zapytania.podsumowanie(db, poprzedni) if poprzedni else None}
                elif nazwa == "grupy":
                    dane = zapytania.grupy(db, par.get("wymiar", [""])[0], filtr, poprzedni)
                elif nazwa == "kroki":
                    dane = zapytania.kroki(db, par.get("wymiar", [""])[0], filtr, poprzedni)
                elif nazwa == "wywolania":
                    dane = zapytania.wywolania(db, filtr, par.get("sort", ["tokeny"])[0], min(liczba("limit") or 50, 500))
                elif nazwa.startswith("wywolania/"):
                    dane = zapytania.tresc_wywolania(db, nazwa.partition("/")[2])
                elif nazwa == "mcp":
                    dane = zapytania.mcp(db, filtr)
                elif nazwa == "skille":
                    dane = zapytania.skille(db, filtr, poprzedni)
                elif nazwa == "filtry":
                    dane = zapytania.wartosci_filtrow(db)
                elif nazwa == "stan":
                    dane = {**zapytania.stan(db), "wersja": self.server.wersja}
                else:
                    dane = None
            finally:
                db.close()
        except ValueError as e:
            return self._json({"blad": str(e)}, 400)
        self._json({"blad": "nie ma takich danych"}, 404) if dane is None else self._json(dane)


def serwuj(sciezka_bazy: Path, plik_stanu: Path, token: str) -> None:
    serwer = Serwer(sciezka_bazy, token)
    stan = {"pid": os.getpid(), "port": serwer.server_port, "token": token, "wersja": serwer.wersja}
    tymczasowy = plik_stanu.with_suffix(".tmp")
    deskryptor = os.open(tymczasowy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(deskryptor, "w") as f:
        json.dump(stan, f)
    os.replace(tymczasowy, plik_stanu)
    threading.Thread(target=serwer.pilnuj_bezczynnosci, daemon=True).start()
    try:
        serwer.serve_forever()
    finally:
        serwer.server_close()
