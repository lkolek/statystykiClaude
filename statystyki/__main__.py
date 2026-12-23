"""Polecenia: otworz (domyślne), odswiez, zakoncz. `serwuj` jest wewnętrzne."""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import baza
import serwer
import skaner


def _zadanie(stan: dict, sciezka: str, metoda: str = "GET") -> dict | None:
    """Żądanie do działającego serwera; None, gdy nie odpowiada."""
    adres = f"http://127.0.0.1:{stan['port']}{sciezka}?token={stan['token']}"
    try:
        with urllib.request.urlopen(urllib.request.Request(adres, method=metoda), timeout=5) as odp:
            return json.load(odp)
    except (OSError, ValueError):
        return None


def _wczytaj_stan(plik: Path) -> dict | None:
    try:
        return json.loads(plik.read_text())
    except (OSError, ValueError):
        return None


def zakoncz(plik_stanu: Path) -> bool:
    stan = _wczytaj_stan(plik_stanu)
    dzialal = bool(stan and _zadanie(stan, "/api/zakoncz", "POST"))
    plik_stanu.unlink(missing_ok=True)
    return dzialal


def otworz(sciezka_bazy: Path, plik_stanu: Path) -> str:
    """Zwraca adres dashboardu; uruchamia serwer, jeśli nie działa albo ma starą wersję kodu."""
    stan = _wczytaj_stan(plik_stanu)
    zdrowy = _zadanie(stan, "/api/stan") if stan else None
    if not zdrowy or zdrowy.get("wersja") != serwer.wersja_kodu():
        zakoncz(plik_stanu)
        subprocess.Popen([sys.executable, str(Path(__file__).parent), "serwuj"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(100):
            time.sleep(0.1)
            stan = _wczytaj_stan(plik_stanu)
            if stan and _zadanie(stan, "/api/stan"):
                break
        else:
            raise SystemExit("Serwer dashboardu nie wystartował.")
    return f"http://127.0.0.1:{stan['port']}/?token={stan['token']}"


def main() -> None:
    dane = baza.katalog_danych()
    sciezka_bazy, plik_stanu = dane / "statystyki.db", dane / "serwer.json"
    polecenie = sys.argv[1] if len(sys.argv) > 1 else "otworz"
    if polecenie == "odswiez":
        print(json.dumps(skaner.skanuj(sciezka_bazy)))
    elif polecenie == "otworz":
        wynik = skaner.skanuj(sciezka_bazy)
        print(f"Dane odświeżone: {wynik['zmienione']} zmienionych z {wynik['pliki']} transkryptów, {wynik['sekundy']} s")
        print(f"Dashboard: {otworz(sciezka_bazy, plik_stanu)}")
    elif polecenie == "serwuj":
        os.umask(0o077)
        serwer.serwuj(sciezka_bazy, plik_stanu, secrets.token_urlsafe(24))
    elif polecenie == "zakoncz":
        print("Serwer zatrzymany." if zakoncz(plik_stanu) else "Serwer nie działał.")
    else:
        raise SystemExit(f"Nieznane polecenie: {polecenie}. Dostępne: otworz, odswiez, zakoncz.")


if __name__ == "__main__":
    main()
