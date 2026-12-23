"""Odczyt jednego transkryptu Claude Code (JSONL).

Format jest wewnętrzny i zmienia się między wersjami, dlatego brakujące pola i nieznane typy rekordów są zliczane
w `nierozpoznane`, a nie traktowane jak błąd. Z treści zostają tylko długości, nazwy, wzorce błędów i pozycje rekordów.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime

# Dłuższy odstęp to zwykle zamknięta sesja albo uśpiony komputer, a nie praca. Taki czas uznajemy za niezmierzony.
GODZINA_MS = 3_600_000

# Typy znane, ale niepotrzebne. Pomijamy je bez parsowania, bo stanowią dużą część objętości.
POMIJANE = {
    "data-flow-records", "data-flow-incomplete", "api-request", "api-request-blob", "api-request-route", "last-prompt",
    "atis-latch", "agent-name", "bridge-session", "queue-operation", "mode", "file-history-snapshot",
    "file-history-delta", "relocated", "tools-used", "worktree-state", "cost-state", "derived-from",
    "artifact-autoreact-ledger", "denial-counts", "session-owner", "fork-context-ref", "permission-mode",
    "call-started", "summary", "progress",
}
UZYWANE = {"assistant", "user", "system", "attachment", "api-request-shape", "pr-link", "ai-title", "custom-title"}

# Narzędzia, których czas to w całości czekanie na człowieka.
CZEKAJACE = {"AskUserQuestion", "ExitPlanMode", "wait_for_messages"}

Z_PODPOLECENIEM = {"git", "gh", "docker", "npm", "pnpm", "npx", "brew", "uv", "claude", "gradlew", "mvn", "kubectl"}
PRZEDROSTEK_TYPU = b'{"type":"'


def na_ms(czas) -> int | None:
    if not isinstance(czas, str):
        return None
    try:
        return int(datetime.fromisoformat(czas.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def podziel_nazwe(nazwa: str) -> tuple[str, str]:
    """`mcp__serwer__narzędzie` -> (serwer, narzędzie); narzędzia wbudowane mają pusty serwer."""
    if nazwa.startswith("mcp__"):
        czesci = nazwa.split("__", 2)
        if len(czesci) == 3:
            return czesci[1], czesci[2]
    return "", nazwa


def program(polecenie: str) -> str:
    """Nazwa programu z polecenia Bash, bez argumentów (mogą zawierać dane poufne)."""
    tekst = polecenie.strip()
    for _ in range(4):
        nowy = re.sub(r"^(cd\s+(\"[^\"]*\"|'[^']*'|\S+)\s*(&&|;|\n)\s*|[A-Za-z_]\w*=(\"[^\"]*\"|'[^']*'|\S*)\s+"
                      r"|(sudo|time|nohup|exec|timeout\s+\S+)\s+|set\s+-\w+\s*(;|&&|\n)\s*|#[^\n]*\n\s*)", "", tekst)
        if nowy == tekst:
            break
        tekst = nowy
    slowa = tekst.split(None, 2)
    if not slowa:
        return "(puste)"
    nazwa = slowa[0].rstrip(";").rsplit("/", 1)[-1]
    if not re.fullmatch(r"[A-Za-z0-9_.+\-\[]{1,30}", nazwa):
        return "(inne)"
    if nazwa in Z_PODPOLECENIEM and len(slowa) > 1 and re.fullmatch(r"[a-z][a-z\-]{1,20}", slowa[1]):
        return f"{nazwa} {slowa[1]}"
    return nazwa


def szczegol(narzedzie: str, wejscie: dict) -> str | None:
    """Jedno słowo o tym, czego dotyczyło wywołanie: program, rozszerzenie pliku, nazwa skilla albo agenta."""
    if narzedzie == "Bash":
        return program(str(wejscie.get("command") or ""))
    if narzedzie in ("Read", "Edit", "Write", "NotebookEdit"):
        nazwa = str(wejscie.get("file_path") or wejscie.get("notebook_path") or "").rsplit("/", 1)[-1]
        rozszerzenie = nazwa.rsplit(".", 1)[-1] if "." in nazwa else ""
        return f".{rozszerzenie.lower()}" if re.fullmatch(r"\w{1,12}", rozszerzenie) else "(bez rozszerzenia)"
    if narzedzie == "Skill":
        return str(wejscie.get("skill") or "") or None
    if narzedzie == "Agent":
        return str(wejscie.get("subagent_type") or "general-purpose")
    return None


def wzorzec_bledu(narzedzie: str, dotyczy: str | None, tresc: str) -> str:
    """Wzorzec do grupowania błędów, bez ścieżek, adresów, cytatów i liczb."""
    wiersz = next((w.strip() for w in tresc.splitlines() if w.strip()), "(pusty wynik)")
    if narzedzie == "Bash":
        kod = re.match(r"Exit code \d+", wiersz)
        if kod:
            return f"{kod.group(0)} · {dotyczy or '?'}"
    wiersz = re.sub(r"</?tool_use_error>", "", wiersz)
    wiersz = re.sub(r"https?://\S+", "<adres>", wiersz)
    wiersz = re.sub(r"(\"[^\"]*\"|“[^”]*”|`[^`]*`|(?<!\w)'[^']*'(?!\w))", "<…>", wiersz)
    wiersz = re.sub(r"(?<![\w<])~?/[^\s:,)]+", "<ścieżka>", wiersz)
    wiersz = re.sub(r"\d+", "#", wiersz)
    return wiersz[:140]


def rozmiar_wyniku(tresc) -> tuple[int, int, str]:
    """(liczba znaków, liczba obrazów, tekst) wyniku narzędzia."""
    if isinstance(tresc, str):
        return len(tresc), 0, tresc
    znaki = obrazy = 0
    teksty = []
    for blok in tresc if isinstance(tresc, list) else []:
        if not isinstance(blok, dict):
            continue
        if blok.get("type") == "text":
            teksty.append(blok.get("text") or "")
            znaki += len(teksty[-1])
        elif blok.get("type") in ("image", "document"):
            obrazy += 1
        else:
            znaki += len(json.dumps(blok, ensure_ascii=False))
    return znaki, obrazy, "\n".join(teksty)


def _nazwy_serwerow(lista) -> list[str]:
    """Serwery z `needsAuthMcpServers` i podobnych; `plugin:a:b` zapisujemy tak, jak w nazwach narzędzi."""
    nazwy = [s.get("name") if isinstance(s, dict) else s for s in lista or []]
    return [re.sub(r"[^\w\-]", "_", n) for n in nazwy if isinstance(n, str)]


def czytaj(sciezka: str) -> dict:
    odpowiedzi: dict[str, dict] = {}
    wywolania: dict[str, dict] = {}
    w_kontekscie: list[dict] = []
    polecenia: list[tuple] = []
    mcp: dict[tuple[str, str], int | None] = {}
    stany: set[tuple[str, str]] = set()
    nierozpoznane: Counter = Counter()
    repo_z_pr: set[str] = set()
    tytul = tytul_wlasny = None
    czas_zdarzenia = None
    pozycja = 0

    with open(sciezka, "rb") as plik:
        for wiersz in plik:
            poczatek = pozycja
            pozycja += len(wiersz)
            if wiersz.startswith(PRZEDROSTEK_TYPU):
                typ = wiersz[9:60].split(b'"', 1)[0].decode("utf-8", "replace")
                if typ in POMIJANE:
                    continue
            try:
                rekord = json.loads(wiersz)
            except ValueError:
                # Ostatni wiersz bez końca linii to zapis w toku.
                if wiersz.endswith(b"\n"):
                    nierozpoznane["uszkodzony wiersz"] += 1
                continue
            if not isinstance(rekord, dict):
                nierozpoznane["wiersz nie jest obiektem"] += 1
                continue
            typ = rekord.get("type")
            if typ in POMIJANE:
                continue
            if typ not in UZYWANE:
                nierozpoznane[f"typ: {typ}"] += 1
                continue

            if typ == "assistant":
                wiadomosc = rekord.get("message") or {}
                ident, zuzycie = wiadomosc.get("id"), wiadomosc.get("usage")
                if wiadomosc.get("model") == "<synthetic>":
                    continue
                if not ident or not isinstance(zuzycie, dict):
                    nierozpoznane["assistant bez id albo usage"] += 1
                    continue
                ts = na_ms(rekord.get("timestamp"))
                odp = odpowiedzi.get(ident)
                if odp is None:
                    odp = odpowiedzi[ident] = {
                        "id": ident, "nr": len(odpowiedzi) + 1, "ts": ts, "katalog": rekord.get("cwd"),
                        "model": wiadomosc.get("model"), "effort": rekord.get("effort"), "czas_ms": None,
                        "od": czas_zdarzenia, "skill": None, "plugin": None,
                    }
                    czas_zdarzenia = None
                # Kolejne rekordy tej samej odpowiedzi powtarzają `usage`; ostatni jest pełny.
                odp.update(
                    wej=zuzycie.get("input_tokens") or 0, wyj=zuzycie.get("output_tokens") or 0,
                    cache_zapis=zuzycie.get("cache_creation_input_tokens") or 0,
                    cache_odczyt=zuzycie.get("cache_read_input_tokens") or 0,
                )
                odp["skill"] = odp["skill"] or rekord.get("attributionSkill")
                odp["plugin"] = odp["plugin"] or rekord.get("attributionPlugin")
                if ts is not None and odp["od"] is not None and 0 <= ts - odp["od"] <= GODZINA_MS:
                    odp["czas_ms"] = ts - odp["od"]
                for blok in wiadomosc.get("content") or []:
                    if isinstance(blok, dict) and blok.get("type") == "tool_use" and blok.get("id") not in wywolania:
                        serwer, narzedzie = podziel_nazwe(str(blok.get("name")))
                        wejscie = blok.get("input") if isinstance(blok.get("input"), dict) else {}
                        wywolania[blok["id"]] = {
                            "id": blok["id"], "odp_id": ident, "ts": ts, "serwer": serwer, "narzedzie": narzedzie,
                            "szczegol": szczegol(narzedzie, wejscie) if not serwer else None,
                            "zn_we": len(json.dumps(wejscie, ensure_ascii=False)), "poz_uzycia": poczatek,
                        }

            elif typ == "user":
                ts = na_ms(rekord.get("timestamp"))
                czas_zdarzenia = ts
                tresc = (rekord.get("message") or {}).get("content")
                if isinstance(tresc, str):
                    nazwa = re.search(r"<command-name>/?([^<\s]+)</command-name>", tresc[:600])
                    if nazwa:
                        polecenia.append((ts, rekord.get("cwd"), nazwa.group(1)))
                    continue
                for blok in tresc or []:
                    if not isinstance(blok, dict) or blok.get("type") != "tool_result":
                        continue
                    wyw = wywolania.get(blok.get("tool_use_id"))
                    if wyw is None:
                        nierozpoznane["wynik bez wywołania"] += 1
                        continue
                    znaki, obrazy, tekst = rozmiar_wyniku(blok.get("content"))
                    wyw.update(zn_wy=znaki, obrazy=obrazy, poz_wyniku=poczatek, nr_wyniku=len(odpowiedzi))
                    if ts is not None and wyw["ts"] is not None:
                        minelo = max(0, ts - wyw["ts"])
                        zgoda = rekord.get("permissionDecision")
                        zgoda = zgoda if isinstance(zgoda, dict) else {}
                        czlowiek = wyw["narzedzie"] in CZEKAJACE or str(zgoda.get("source")).startswith("user")
                        if czlowiek:
                            wyw["czas_ms"], wyw["czeka_ms"] = 0, minelo
                        elif minelo <= GODZINA_MS or wyw["narzedzie"] == "Agent":
                            wyw["czas_ms"], wyw["czeka_ms"] = minelo, 0
                    if blok.get("is_error"):
                        wyw["blad"] = 1
                        wyw["wzorzec"] = wzorzec_bledu(wyw["narzedzie"], wyw["szczegol"], tekst)
                    w_kontekscie.append(wyw)

            elif typ == "system":
                if rekord.get("subtype") == "compact_boundary":
                    for wyw in w_kontekscie:
                        wyw["nr_konca"] = len(odpowiedzi)
                    w_kontekscie.clear()

            elif typ == "attachment":
                zal = rekord.get("attachment") or {}
                if zal.get("type") == "deferred_tools_delta":
                    for nazwa in (zal.get("addedNames") or []) + (zal.get("readdedNames") or []):
                        serwer, narzedzie = podziel_nazwe(str(nazwa))
                        if serwer:
                            mcp.setdefault((serwer, narzedzie), None)
                    stany.update((s, "logowanie") for s in _nazwy_serwerow(zal.get("needsAuthMcpServers")))
                    stany.update((s, "awaria") for s in _nazwy_serwerow(zal.get("failedMcpServers")))

            elif typ == "api-request-shape":
                ksztalt = rekord.get("shape")
                for definicja in (ksztalt.get("tools") if isinstance(ksztalt, dict) else None) or []:
                    if isinstance(definicja, dict):
                        serwer, narzedzie = podziel_nazwe(str(definicja.get("name")))
                        if serwer:
                            mcp[serwer, narzedzie] = len(json.dumps(definicja, ensure_ascii=False))

            elif typ == "pr-link":
                if rekord.get("prRepository"):
                    repo_z_pr.add(rekord["prRepository"])
            elif typ == "ai-title":
                tytul = rekord.get("aiTitle") or tytul
            elif typ == "custom-title":
                tytul_wlasny = rekord.get("customTitle") or tytul_wlasny

    for wyw in w_kontekscie:
        wyw["nr_konca"] = len(odpowiedzi)
    return {
        "odpowiedzi": list(odpowiedzi.values()), "wywolania": list(wywolania.values()), "polecenia": polecenia,
        "mcp": [(s, n, z) for (s, n), z in mcp.items()], "stany": sorted(stany), "nierozpoznane": dict(nierozpoznane),
        "repo_z_pr": sorted(repo_z_pr), "tytul": tytul_wlasny or tytul,
    }


def fragment(sciezka: str, pozycja: int) -> dict | None:
    """Pojedynczy rekord z podanej pozycji; None, gdy transkryptu już nie ma albo się zmienił."""
    try:
        with open(sciezka, "rb") as plik:
            plik.seek(pozycja)
            rekord = json.loads(plik.readline())
    except (OSError, ValueError):
        return None
    return rekord if isinstance(rekord, dict) else None
