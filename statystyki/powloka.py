"""Rozbiór polecenia powłoki: jakie programy uruchomiło, który z nich dał wynik i który zwrócił błąd.

Transkrypt ma jeden wynik na całe polecenie. Przypisujemy go programowi tylko wtedy, gdy wskazanie jest jednoznaczne;
w pozostałych przypadkach zostaje nieprzypisany. Na zewnątrz wychodzą same nazwy programów, bez argumentów.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

POWLOKI = {"bash", "sh", "zsh", "dash"}
# Uruchamiają inny program podany w argumentach. Wartość: opcje, po których stoi osobny argument.
OPAKOWANIA = {
    "sudo": {"-u", "-g"}, "time": set(), "nohup": set(), "exec": set(), "env": {"-u"}, "nice": {"-n"}, "command": set(),
    "timeout": {"-s", "-k"}, "xargs": {"-n", "-I", "-P", "-L", "-s", "-d", "-E"}, "npx": {"-p", "--package"},
}
Z_PODPOLECENIEM = {"git", "gh", "docker", "npm", "pnpm", "yarn", "brew", "uv", "claude", "gradlew", "gradle", "mvn",
                   "kubectl"}
OPCJE_Z_WARTOSCIA = {"-C", "-c", "--filter", "-F", "--prefix", "-p", "-n", "-R", "--context"}

# Składnia i drobiazgi: nie pokazujemy ich jako programów, a ich wyjście pomijamy.
POMOCNICZE = {"cd", "echo", "printf", "true", "false", ":", "set", "export", "unset", "local", "declare", "typeset", "read",
              "exit", "return", "break", "continue", "shift", "source", ".", "shopt", "setopt", "trap", "wait", "date",
              "test", "[", "[[", "((", "pushd", "popd", "command", "eval", "function", "(przypisanie)"}
# Te z pomocniczych mogą same zakończyć się błędem, więc przy szukaniu winnego się liczą.
ZAWODNE = {"false", "read", "exit", "return", "source", ".", "wait", "test", "[", "[[", "((", "eval"}
# Za znakiem | przerabiają cudzy wynik, więc nie są jego źródłem.
FILTRY = {"head", "tail", "sort", "uniq", "wc", "cut", "tr", "grep", "egrep", "fgrep", "rg", "sed", "awk", "jq", "tee", "cat",
          "nl", "column", "less", "more", "fold", "rev", "tac", "paste"}
CICHE = {"mkdir", "cp", "mv", "rm", "rmdir", "touch", "chmod", "ln", "kill", "pkill", "sleep", "open", "git add"}

RODZAJE = {
    "czytanie plików": FILTRY - {"grep", "egrep", "fgrep", "rg", "wc", "tee"} | {
        "strings", "xxd", "od", "hexdump", "plutil", "unzip", "tar", "pdftotext"},
    "szukanie": {"grep", "egrep", "fgrep", "rg", "ag", "find", "fd", "ls", "tree", "wc", "du", "df", "stat", "file", "which",
                 "diff", "cmp", "comm", "mdfind", "basename", "dirname", "realpath"},
    "git i GitHub": {"git", "gh"},
    "budowanie i testy": {"gradlew", "gradle", "mvn", "mvnw", "make", "cmake", "npm", "pnpm", "yarn", "bun", "cargo", "go",
                          "tsc", "vitest", "jest", "eslint", "biome", "prettier", "playwright", "vite", "pytest", "javac",
                          "swift", "xcodebuild", "python3 -m unittest", "python3 -m pytest", "python -m pytest"},
    "skrypty": {"python3", "python", "node", "perl", "ruby", "osascript", "deno", "skrypt", *POWLOKI},
    "zapis i pliki": {"cp", "mv", "rm", "rmdir", "mkdir", "touch", "chmod", "ln", "tee", "patch"},
    "sieć i procesy": {"curl", "wget", "ssh", "scp", "rsync", "nc", "ping", "lsof", "ps", "pgrep", "kill", "pkill", "docker",
                       "kubectl", "psql", "launchctl", "sleep"},
}
RODZAJ = {nazwa: rodzaj for rodzaj, nazwy in RODZAJE.items() for nazwa in nazwy}

NIEJASNE = "(niejasne)"
# Claude Code zwraca wtedy kod 126, choć niczego nie uruchomił.
ODMOWA = "Claude Code did not run this command"
NIE_URUCHOMIONO = "(nie uruchomiono)"
# Zamiast wyniku programu jest wtedy wiadomość od Claude Code.
KOMUNIKATY = ("Command running in background", "(Bash completed with no output)")
OPERATORY = ("&&", "||", ";;", "|&", "|", ";", "&", "(", ")")
ZWYKLE = re.compile(r"[^\s\\'\"$`<>;|&()#]+")
PRZEKIEROWANIE = re.compile(r"&>>?|<<<|<<-?|[<>]&|>>|>\||<>|<|>")
HEREDOK = re.compile(r"[ \t]*(['\"\\]?)([\w.\-]+)\1?")
# Kody po przerwaniu z zewnątrz (limit czasu, sygnał): przerwany mógł być każdy krok.
PRZERWANE = {"130", "137", "143", "144"}


@dataclass
class Slowo:
    tekst: str = ""
    stale: bool = True  # bez zmiennych i podstawień
    zmienne: set = field(default_factory=set)
    polecenia: list = field(default_factory=list)  # wnętrza $(...), `...` i <(...)


@dataclass
class Przekierowanie:
    wyjscia: bool


@dataclass
class Funkcja:
    nazwa: str


@dataclass
class Etap:
    """Jeden program w potoku."""
    slowa: list = field(default_factory=list)
    do_pliku: str = ""  # „plik” albo „kosz”, gdy wyjście przekierowano
    zamyka: str = ""  # done, fi, esac, } albo )
    od: int = 0  # dla zamykającego: indeks pierwszego potoku w bloku
    naglowek: bool = False  # `for x in ...`, `case x in`
    program: str = ""
    filtr: bool = False


@dataclass
class Potok:
    lacznik: str  # czym jest połączony z poprzednim: ; && ||
    etapy: list = field(default_factory=list)
    cichy: bool = False  # wyjście trafia do pliku, zmiennej albo dalszego programu
    uboczny: bool = False  # z wnętrza $(...)

    @property
    def zrodlo(self) -> Etap | None:
        """Program, którego wynik niesie potok: ostatni niebędący filtrem, a gdy są same filtry, pierwszy."""
        wlasciwe = [e for e in self.etapy if e.program and e.program not in POMOCNICZE]
        if self.etapy[0].zamyka and all(e.filtr for e in wlasciwe):
            return None
        return next((e for e in reversed(wlasciwe) if not e.filtr), wlasciwe[0] if wlasciwe else None)


# ---------------------------------------------------------------- podział na słowa i operatory

def _do_nawiasu(t: str, i: int) -> int:
    """Pozycja nawiasu zamykającego; `i` wskazuje znak za otwierającym."""
    glebokosc, heredoki = 1, []
    while i < len(t):
        z = t[i]
        if z == "\\":
            i += 1
        elif z == "'":
            i = t.find("'", i + 1)
            if i < 0:
                return len(t)
        elif z == '"':
            i = _cudzyslow(t, i + 1, Slowo()) - 1
        elif t.startswith("<<", i) and not t.startswith("<<<", i) and (m := HEREDOK.match(t, i + 2)):
            heredoki.append(m.group(2))
            i = m.end() - 1
        elif z == "\n" and heredoki:
            for znacznik in heredoki:
                i = _za_heredokiem(t, i + 1, znacznik)
            heredoki = []
            continue
        elif z == "(":
            glebokosc += 1
        elif z == ")":
            glebokosc -= 1
            if not glebokosc:
                return i
        i += 1
    return len(t)


def _za_heredokiem(t: str, i: int, znacznik: str) -> int:
    koniec = re.compile(rf"^[ \t]*{re.escape(znacznik)}[ \t]*$", re.M).search(t, i)
    return koniec.end() if koniec else len(t)


def _cudzyslow(t: str, i: int, slowo: Slowo) -> int:
    """Czyta do zamykającego cudzysłowu i zwraca pozycję za nim."""
    while i < len(t) and t[i] != '"':
        if t[i] == "\\":
            slowo.tekst += t[i + 1:i + 2] if t[i + 1:i + 2] in '"\\$`' else t[i:i + 2]
            i += 2
        elif t[i] in "$`":
            i = _podstawienie(t, i, slowo)
        else:
            slowo.tekst += t[i]
            i += 1
    return i + 1


def _podstawienie(t: str, i: int, slowo: Slowo) -> int:
    """Zmienna, `$(...)`, `` `...` `` albo `<(...)`; zwraca pozycję za nimi."""
    if t[i] == "`":
        koniec = re.compile(r"(?<!\\)`").search(t, i + 1)
        koniec = koniec.start() if koniec else len(t)
        slowo.stale = False
        slowo.polecenia.append(t[i + 1:koniec])
        return koniec + 1
    if t[i + 1:i + 2] == "(":
        koniec = _do_nawiasu(t, i + 2)
        slowo.stale = False
        if not t.startswith("$((", i):
            slowo.polecenia.append(t[i + 2:koniec])
        return koniec + 1
    nazwa = re.compile(r"\$\{[#!]?(\w*)[^}]*\}|\$(\w+|[?#@*!$\-])").match(t, i)
    slowo.tekst += "$"
    if not nazwa:
        return i + 1
    slowo.stale = False
    slowo.zmienne.add(nazwa.group(1) or nazwa.group(2))
    return nazwa.end()


def _tokeny(t: str) -> list:
    wynik: list = []
    heredoki: list[str] = []
    slowo: Slowo | None = None
    i = 0

    def zamknij() -> None:
        nonlocal slowo
        if slowo is not None:
            wynik.append(slowo)
            slowo = None

    while i < len(t):
        z = t[i]
        if zwykle := ZWYKLE.match(t, i):
            slowo = slowo or Slowo()
            slowo.tekst += zwykle.group()
            i = zwykle.end()
        elif z == "\\":
            if t[i + 1:i + 2] != "\n":
                slowo = slowo or Slowo()
                slowo.tekst += t[i + 1:i + 2]
            i += 2
        elif z == "'" or t.startswith("$'", i):
            slowo = slowo or Slowo()
            i = t.index("'", i) + 1
            koniec = t.find("'", i)
            koniec = len(t) if koniec < 0 else koniec
            slowo.tekst += t[i:koniec]
            i = koniec + 1
        elif z == '"':
            slowo = slowo or Slowo()
            i = _cudzyslow(t, i + 1, slowo)
        elif z in "$`" or (z in "<>" and t[i + 1:i + 2] == "("):
            slowo = slowo or Slowo()
            i = _podstawienie(t, i, slowo)
        elif z == "#":
            if slowo is None:
                koniec = t.find("\n", i)
                i = len(t) if koniec < 0 else koniec
            else:
                slowo.tekst += z
                i += 1
        elif z == "\n":
            zamknij()
            i += 1
            for znacznik in heredoki:
                i = _za_heredokiem(t, i, znacznik)
            heredoki.clear()
            wynik.append(";")
        elif z.isspace():
            zamknij()
            i += 1
        elif z in "<>" or t.startswith("&>", i):
            m = PRZEKIEROWANIE.match(t, i)
            numer = slowo.tekst if slowo is not None and slowo.stale and slowo.tekst.isdigit() else ""
            if numer:
                slowo = None
            zamknij()
            i, op = m.end(), m.group()
            if op in ("<<", "<<-"):
                if m := HEREDOK.match(t, i):
                    heredoki.append(m.group(2))
                    i = m.end()
            elif op in (">&", "<&") and (m := re.compile(r"\s*[\d\-]+").match(t, i)):
                i = m.end()
            else:
                wynik.append(Przekierowanie(op[0] == "&" or op[0] == ">" and numer in ("", "1")))
        elif z == "(" and slowo is not None and slowo.tekst.endswith("="):
            i = _do_nawiasu(t, i + 1) + 1
        elif z == "(" and slowo is not None and (m := re.compile(r"\(\s*\)").match(t, i)):
            wynik.append(Funkcja(slowo.tekst))
            slowo = None
            i = m.end()
        elif slowo is None and t.startswith("((", i):
            wynik.append(Slowo("((", False))
            i = _do_nawiasu(t, i + 1) + 1
        else:
            zamknij()
            op = next(o for o in OPERATORY if t.startswith(o, i))
            wynik.append(op)
            i += len(op)
    zamknij()
    return wynik


# ---------------------------------------------------------------- nazwy programów

def _za_opcjami(argumenty: list[Slowo]) -> list[Slowo]:
    i = 0
    while i < len(argumenty) and argumenty[i].tekst.startswith("-"):
        i += 2 if argumenty[i].tekst in OPCJE_Z_WARTOSCIA else 1
    return argumenty[i:]


def _nazwij(slowa: list[Slowo]) -> tuple[str, bool, list[Slowo]]:
    """(program, czy uruchomiony przez xargs, argumenty)."""
    slowa = list(slowa)
    przez_xargs = False
    while True:
        while slowa and re.match(r"[A-Za-z_]\w*\+?=", slowa[0].tekst):
            slowa.pop(0)
        if not slowa:
            return "(przypisanie)", False, []
        pierwsze = slowa[0]
        nazwa = pierwsze.tekst.rstrip("/").rsplit("/", 1)[-1]
        reszta = slowa[1:]
        if nazwa in ("pnpm", "npm", "yarn", "uv"):
            dalej = _za_opcjami(reszta)
            if len(dalej) > 1 and dalej[0].tekst in (("run",) if nazwa == "uv" else ("exec", "dlx")):
                slowa = dalej[1:]
                continue
        if nazwa not in OPAKOWANIA or not reszta or (nazwa == "command" and reszta[0].tekst.startswith("-")):
            break
        opcje = OPAKOWANIA[nazwa]
        while reszta and reszta[0].tekst.startswith("-"):
            reszta = reszta[2 if reszta[0].tekst in opcje else 1:]
        if nazwa == "timeout":
            reszta = reszta[1:]
        if not reszta:
            break
        przez_xargs = przez_xargs or nazwa == "xargs"
        slowa = reszta

    argumenty = slowa[1:]
    if "$" in nazwa or (not nazwa and not pierwsze.stale):
        return "(ze zmiennej)", przez_xargs, argumenty
    if not re.fullmatch(r"[A-Za-z0-9_.+\-\[(:]{1,30}", nazwa):
        return "(inne)", przez_xargs, argumenty
    if rozszerzenie := re.search(r"\.(sh|bash|zsh|py|m?js|ts|rb|pl|command)$", nazwa):
        return f"skrypt .{rozszerzenie.group(1)}", przez_xargs, argumenty
    if nazwa in POWLOKI and any(not a.tekst.startswith("-") for a in argumenty):
        return "skrypt .sh", przez_xargs, argumenty
    if nazwa in ("python3", "python") and len(argumenty) > 1 and argumenty[0].tekst == "-m" \
            and re.fullmatch(r"[A-Za-z][\w.]{0,30}", argumenty[1].tekst):
        return f"{nazwa} -m {argumenty[1].tekst}", przez_xargs, argumenty
    if nazwa in Z_PODPOLECENIEM:
        dalej = _za_opcjami(argumenty)
        if dalej and re.fullmatch(r"[a-z][a-z\-]{1,20}", dalej[0].tekst):
            return f"{nazwa} {dalej[0].tekst}", przez_xargs, argumenty
    elif "/" in pierwsze.tekst and nazwa not in RODZAJ and not re.search(r"/(bin|sbin|libexec)/", pierwsze.tekst):
        return "skrypt", przez_xargs, argumenty
    return nazwa, przez_xargs, argumenty


def _rodzaj(etap: Etap) -> str:
    if etap.do_pliku == "plik" and etap.program in ("cat", "echo", "printf"):
        return "zapis i pliki"
    if etap.program in ("sed", "perl") and any(re.match(r"-\w*i|--in-place", s.tekst) for s in etap.slowa[1:]):
        return "zapis i pliki"
    return RODZAJ.get(etap.program) or RODZAJ.get(etap.program.split()[0], "inne")


# ---------------------------------------------------------------- potoki

def _potoki(t: str, funkcje: set[str], poziom: int) -> list[Potok]:
    potoki: list[Potok] = []
    otwarte: list[tuple[str, int]] = []
    potok, etap = Potok(";"), Etap()
    cel: Przekierowanie | None = None
    definicja = False
    wnetrza: list[str] = []

    def koniec_etapu() -> None:
        nonlocal etap
        if etap.slowa or etap.do_pliku or etap.zamyka:
            potok.etapy.append(etap)
        etap = Etap()

    def koniec_potoku(lacznik: str) -> None:
        nonlocal potok
        koniec_etapu()
        if potok.etapy:
            potoki.append(potok)
            potok = Potok(lacznik)

    def otworz(rodzaj: str) -> None:
        nonlocal definicja
        otwarte.append(("funkcja" if definicja else rodzaj, len(potoki)))
        definicja = False

    def zamknij(czym: str) -> None:
        koniec_potoku(";")
        rodzaj, etap.od = otwarte.pop() if otwarte else ("", len(potoki))
        etap.zamyka = czym
        if rodzaj == "funkcja":
            for p in potoki[etap.od:]:
                p.cichy = True

    for tok in _tokeny(t):
        if isinstance(tok, Przekierowanie):
            cel = tok
        elif isinstance(tok, Funkcja):
            funkcje.add(tok.nazwa)
            definicja = True
        elif isinstance(tok, Slowo):
            wnetrza += tok.polecenia
            if cel is not None:
                if cel.wyjscia and tok.tekst not in ("/dev/stdout", "/dev/stderr", "/dev/tty"):
                    etap.do_pliku = "kosz" if tok.tekst == "/dev/null" else "plik"
                cel = None
            elif etap.slowa or etap.zamyka or not tok.stale:
                etap.slowa.append(tok)
            elif tok.tekst in ("if", "while", "until", "{"):
                otworz(tok.tekst)
            elif tok.tekst in ("for", "select", "case"):
                otworz(tok.tekst)
                etap.naglowek = True
                etap.slowa.append(tok)
            elif tok.tekst in ("then", "else", "elif", "do", "!"):
                pass
            elif tok.tekst in ("done", "fi", "esac", "}"):
                zamknij(tok.tekst)
            else:
                etap.slowa.append(tok)
        elif etap.slowa and etap.slowa[0].tekst == "[[" and etap.slowa[-1].tekst != "]]":
            pass  # operatory wewnątrz [[ ... ]]
        elif tok == "(":
            otworz("(")
        elif tok == ")":
            if otwarte and otwarte[-1][0] == "case":
                etap = Etap()  # wzorzec w `case`
            else:
                zamknij(")")
        elif tok in ("|", "|&"):
            koniec_etapu()
        elif etap.slowa or etap.zamyka or etap.do_pliku or not potok.etapy:
            koniec_potoku(";" if tok in (";;", "&") else tok)
    koniec_potoku(";")

    for p in potoki:
        for nr, e in enumerate(p.etapy):
            if e.naglowek or e.zamyka or not e.slowa:
                e.program = "" if not e.do_pliku or e.zamyka else ":"
                continue
            e.program, przez_xargs, _ = _nazwij(e.slowa)
            e.filtr = (nr > 0 or bool(p.etapy[0].zamyka)) and e.program in FILTRY and not przez_xargs
    for nr, p in enumerate(potoki):
        # Wynik całego bloku idący do pliku albo do kolejnego programu nie jest już wynikiem jego kroków.
        if p.etapy[0].zamyka and (p.etapy[0].do_pliku or p.zrodlo or p.etapy[-1].do_pliku):
            for wewnatrz in potoki[p.etapy[0].od:nr]:
                wewnatrz.cichy = True

    if poziom < 5:
        potoki = _rozwin_powloki(potoki, funkcje, poziom)
        for wnetrze in wnetrza:
            for p in _potoki(wnetrze, funkcje, poziom + 1):
                p.cichy = p.uboczny = True
                potoki.append(p)
    return potoki


def _rozwin_powloki(potoki: list[Potok], funkcje: set[str], poziom: int) -> list[Potok]:
    """Zastępuje `bash -c '...'` krokami z jego wnętrza."""
    wynik = []
    for p in potoki:
        e = p.etapy[0]
        tresc = None
        if len(p.etapy) == 1 and not e.zamyka and e.program == "skrypt .sh":
            _, _, argumenty = _nazwij(e.slowa)
            for opcja, nastepny in zip(argumenty, argumenty[1:]):
                if re.fullmatch(r"-\w*c", opcja.tekst) and nastepny.stale:
                    tresc = nastepny.tekst
                    break
        wewnatrz = _potoki(tresc, funkcje, poziom + 1) if tresc else []
        if not wewnatrz:
            wynik.append(p)
            continue
        wewnatrz[0].lacznik = p.lacznik
        for w in wewnatrz:
            w.cichy = w.cichy or p.cichy or bool(e.do_pliku)
        wynik += wewnatrz
    return wynik


# ---------------------------------------------------------------- przypisanie wyniku i błędu

def _znacznik(potok: Potok) -> str | None:
    """Stały wiersz wypisywany przez `echo "=== tytuł"`; dzieli wynik na części."""
    e = potok.etapy[0]
    if len(potok.etapy) > 1 or potok.cichy or e.do_pliku or e.program not in ("echo", "printf"):
        return None
    argumenty = [s for s in e.slowa[1:] if s.tekst != "-e"]
    if not argumenty or not all(s.stale for s in argumenty) or argumenty[0].tekst == "-n":
        return None
    wiersze = re.split(r"\\n|\n", " ".join(s.tekst for s in argumenty))
    tekst = next((w.strip() for w in reversed(wiersze) if w.strip()), "")
    return tekst if len(tekst) >= 3 and "%" not in tekst else None


def _wypisuje(potok: Potok, funkcje: set[str], z_polecen: set[str]) -> str | None:
    """Program, którego wynik widać; „?”, gdy coś wypisuje, ale nie wiadomo co; None, gdy nic istotnego."""
    if potok.cichy or potok.etapy[-1].do_pliku:
        return None
    if any(e.program in funkcje for e in potok.etapy):
        return "?"
    zrodlo = potok.zrodlo
    if zrodlo is None:
        e = potok.etapy[0]
        obce = e.program in ("echo", "printf") and any(s.polecenia or s.zmienne & z_polecen for s in e.slowa)
        return "?" if obce or e.program == "eval" else None
    return None if zrodlo.program in CICHE or _rodzaj(zrodlo) == "zapis i pliki" else zrodlo.program


def _winny(potoki: list[Potok], kod: str) -> str:
    """Program, od którego pochodzi kod wyjścia: ostatni krok albo jedyny zawodny w kończącym polecenie łańcuchu &&."""
    glowne = [p for p in potoki if not p.uboczny]
    ustawienia = " ".join(s.tekst for p in glowne for e in p.etapy if e.program in ("set", "setopt") for s in e.slowa[1:])
    kazdy = kod in PRZERWANE or bool(re.search(r"(^|\s)-\w*e|errexit", ustawienia))
    lancuch = []
    if kazdy:
        lancuch = glowne
    else:
        i = len(glowne) - 1
        while i >= 0 and len(glowne[i].etapy) == 1 and glowne[i].etapy[0].zamyka in ("done", "}", ")"):
            i -= 1
        while i >= 0:
            if glowne[i].etapy[0].zamyka in ("fi", "esac") or (lancuch and glowne[i].etapy[0].zamyka):
                return NIEJASNE
            lancuch.append(glowne[i])
            if glowne[i].lacznik != "&&":
                break
            i -= 1
    podejrzani = set()
    for p in lancuch:
        for e in p.etapy if "pipefail" in ustawienia or kazdy else p.etapy[-1:]:
            if e.program and (e.program not in POMOCNICZE or e.program in ZAWODNE):
                podejrzani.add(e.program)
    return podejrzani.pop() if len(podejrzani) == 1 else NIEJASNE


def rozlicz(polecenie: str, znaki: int = 0, wynik: str = "", kod: str | None = None) -> tuple[list[tuple], str, str]:
    """Kroki polecenia, jego krótki opis i winny błędu.

    Krok to (program, rodzaj, ile razy, znaki programu, znaki rodzaju, błąd). Rodzaj ma tylko źródło potoku; filtry za
    znakiem | mają None. Znaki rodzaju są sumą dla całego rodzaju i stoją przy jego pierwszym kroku.
    """
    funkcje: set[str] = set()
    potoki = _potoki(polecenie, funkcje, 0)
    winny = NIE_URUCHOMIONO if kod and ODMOWA in wynik[:200] else _winny(potoki, kod) if kod else ""
    if winny == NIE_URUCHOMIONO or wynik.startswith(KOMUNIKATY):
        znaki, wynik = 0, ""

    ile: dict[tuple, int] = {}
    zrodla = []
    for p in potoki:
        zrodlo = p.zrodlo
        for e in p.etapy:
            zapis = e.program in ("echo", "printf") and e.do_pliku == "plik"
            if e.program and e.program not in funkcje and (zapis or e.program not in POMOCNICZE):
                klucz = (e.program, _rodzaj(e) if e is zrodlo or zapis else None)
                ile[klucz] = ile.get(klucz, 0) + 1
                if klucz[1] and e.program not in zrodla:
                    zrodla.append(e.program)
    rodzaj_programu = {p.zrodlo.program: _rodzaj(p.zrodlo) for p in potoki
                       if p.zrodlo and _wypisuje(p, funkcje, set())}

    z_polecen = {s.tekst.split("=", 1)[0].rstrip("+") for p in potoki for e in p.etapy for s in e.slowa
                 if s.polecenia and re.match(r"[A-Za-z_]\w*\+?=", s.tekst)}
    czesci = _podziel_wynik([p for p in potoki if not p.uboczny], znaki, wynik, funkcje, z_polecen)
    programu: dict[str, int] = {}
    rodzaju: dict[str, int] = {}
    for programy, dlugosc in czesci:
        if not programy:
            # Nic nie powinno wypisywać; jeśli jest tylko jeden program, to jego komunikat.
            programy = set(zrodla) if len(czesci) == 1 else set()
            rodzaj_programu.update({p: r for p, r in ile if r and p not in rodzaj_programu})
        if len(programy) == 1 and "?" not in programy:
            nazwa, = programy
            programu[nazwa] = programu.get(nazwa, 0) + dlugosc
        rodzaje = {rodzaj_programu.get(p) for p in programy}
        if len(rodzaje) == 1 and None not in rodzaje:
            rodzaj, = rodzaje
            rodzaju[rodzaj] = rodzaju.get(rodzaj, 0) + dlugosc

    kroki = []
    do_winy = winny
    for (program, rodzaj), n in sorted(ile.items(), key=lambda k: k[0][1] is None):
        kroki.append((program, rodzaj, n, programu.pop(program, 0) if rodzaj else 0, rodzaju.pop(rodzaj, 0),
                      1 if program == do_winy else 0))
        if program == do_winy:
            do_winy = ""
    opis = ", ".join(zrodla[:3]) + (f" +{len(zrodla) - 3}" if len(zrodla) > 3 else "")
    return kroki, opis or "(pomocnicze)", winny


def _podziel_wynik(potoki: list[Potok], znaki: int, wynik: str, funkcje: set[str],
                   z_polecen: set[str]) -> list[tuple[set[str], int]]:
    """Części wyniku między znacznikami `echo`, każda z programami, które mogły ją wypisać."""
    znaczniki = [_znacznik(p) for p in potoki]
    pozycje: dict[str, int] = {}
    if any(znaczniki) and wynik:
        for nazwa in {z for z in znaczniki if z}:
            wiersze = [m.start() for m in re.finditer(rf"^[ \t]*{re.escape(nazwa)}[ \t]*$", wynik, re.M)]
            # Znacznik powtórzony (np. w pętli) albo nieobecny niczego nie dzieli.
            if len(wiersze) == 1 and znaczniki.count(nazwa) == 1:
                pozycje[nazwa] = wiersze[0]
        kolejne = [pozycje[z] for z in znaczniki if z in pozycje]
        if kolejne != sorted(kolejne):
            pozycje = {}
    czesci: list[tuple[set[str], int]] = []
    programy: set[str] = set()
    poczatek = 0
    for p, znacznik in zip(potoki, znaczniki):
        if znacznik in pozycje:
            czesci.append((programy, pozycje[znacznik] - poczatek))
            programy, poczatek = set(), pozycje[znacznik]
        elif nazwa := _wypisuje(p, funkcje, z_polecen):
            programy.add(nazwa)
    czesci.append((programy, max(0, znaki - poczatek)))
    return czesci
