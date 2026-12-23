"""Budowanie sztucznych transkryptów do testów."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "statystyki"))

START = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)


class Transkrypt:
    """Kolejne rekordy jednej sesji; `sekundy` to czas od START."""

    def __init__(self, sesja: str, katalog: str = "/nie/ma/takiego"):
        self.sesja, self.katalog, self.wiersze = sesja, katalog, []

    def _dodaj(self, typ: str, sekundy: float, **pola) -> "Transkrypt":
        czas = (START + timedelta(seconds=sekundy)).isoformat().replace("+00:00", "Z")
        self.wiersze.append({"parentUuid": None, "type": typ, "timestamp": czas, "cwd": self.katalog,
                             "sessionId": self.sesja, **pola})
        return self

    def prompt(self, sekundy: float, tekst: str = "polecenie") -> "Transkrypt":
        return self._dodaj("user", sekundy, message={"role": "user", "content": tekst})

    def odpowiedz(self, sekundy: float, ident: str, narzedzia=(), wyj: int = 10, model: str = "claude-opus-5-6",
                  effort: str | None = "high", **pola) -> "Transkrypt":
        """Każdy blok w osobnym rekordzie z powtórzonym `usage`, tak jak zapisuje Claude Code."""
        zuzycie = {"input_tokens": 1, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 1000,
                   "output_tokens": wyj}
        bloki = [{"type": "text", "text": "tekst"}]
        bloki += [{"type": "tool_use", "id": i, "name": n, "input": w} for i, n, w in narzedzia]
        if effort:
            pola["effort"] = effort
        for blok in bloki:
            self._dodaj("assistant", sekundy, message={"id": ident, "model": model, "usage": zuzycie, "content": [blok]},
                        **pola)
        return self

    def wynik(self, sekundy: float, ident: str, tresc, blad: bool = False, **pola) -> "Transkrypt":
        blok = {"type": "tool_result", "tool_use_id": ident, "content": tresc}
        if blad:
            blok["is_error"] = True
        return self._dodaj("user", sekundy, message={"role": "user", "content": [blok]}, **pola)

    def kompaktacja(self, sekundy: float) -> "Transkrypt":
        return self._dodaj("system", sekundy, subtype="compact_boundary")

    def rekord(self, **pola) -> "Transkrypt":
        self.wiersze.append(pola)
        return self

    def zapisz(self, katalog: Path, utworzony: int, nazwa: str | None = None) -> Path:
        """`utworzony` ustala kolejność plików; na macOS cofnięcie mtime cofa też datę utworzenia."""
        plik = katalog / "projekt" / f"{nazwa or self.sesja}.jsonl"
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text("".join(json.dumps(w, separators=(",", ":")) + "\n" for w in self.wiersze))
        os.utime(plik, (utworzony, utworzony))
        return plik
