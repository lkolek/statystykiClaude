from __future__ import annotations

import unittest

import sztuczne  # noqa: F401  (ustawia ścieżkę do kodu)

from powloka import NIEJASNE, rozlicz


def programy(polecenie: str) -> dict:
    wynik: dict = {}
    for program, _, ile, *_ in rozlicz(polecenie)[0]:
        wynik[program] = wynik.get(program, 0) + ile
    return wynik


def rodzaje(polecenie: str) -> dict:
    return {program: rodzaj for program, rodzaj, *_ in rozlicz(polecenie)[0]}


def znaki(polecenie: str, wynik: str) -> tuple[dict, dict]:
    kroki = rozlicz(polecenie, len(wynik), wynik)[0]
    return ({p: z for p, _, _, z, _, _ in kroki if z}, {r: z for _, r, _, _, z, _ in kroki if z})


class ProgramyTest(unittest.TestCase):
    def test_nazwy(self):
        for polecenie, oczekiwane in {
            "cd /x/y && git log --oneline": {"git log": 1},
            "git -C /x --no-pager diff": {"git diff": 1},
            "TOKEN=abc curl -s https://a.b": {"curl": 1},
            'cd "/a b" ; ./gradlew check': {"gradlew check": 1},
            "/usr/bin/python3 -c 'x'": {"python3": 1},
            "python3 -m unittest discover": {"python3 -m unittest": 1},
            "timeout 30 npm test": {"npm test": 1},
            "pnpm --filter @a/b exec vitest run": {"vitest": 1},
            "npx biome check": {"biome": 1},
            "$PY skrypt.py": {"(ze zmiennej)": 1},
            '"$JAVA_HOME/bin/java" -jar x.jar': {"java": 1},
            "bash ./tajna-nazwa.sh": {"skrypt .sh": 1},
            "./tajna-nazwa.py --x": {"skrypt .py": 1},
            "$S/tajna a b": {"skrypt": 1},
            "# opis\nls -la": {"ls": 1},
            "S=/a/b/scratchpad": {}, "": {}, "echo ok": {},
        }.items():
            self.assertEqual(programy(polecenie), oczekiwane, polecenie)

    def test_kazdy_krok_sie_liczy(self):
        self.assertEqual(programy("cat a | grep x | head -5; git add . && git commit -m 'a; rm b && c | d'"),
                         {"cat": 1, "grep": 1, "head": 1, "git add": 1, "git commit": 1})
        self.assertEqual(programy("find . -name '*.py' | xargs -n 1 grep -l foo 2>/dev/null || true"), {"find": 1, "grep": 1})

    def test_petle_warunki_i_funkcje(self):
        self.assertEqual(programy('for f in $(ls *.md); do if [ -f "$f" ]; then wc -l "$f"; else touch x; fi; done'),
                         {"ls": 1, "wc": 1, "touch": 1})
        self.assertEqual(programy('case "$x" in a|b) grep a f ;; *) sed -n 1p f ;; esac'), {"grep": 1, "sed": 1})
        self.assertEqual(programy("f() { cat a; }\nf; f"), {"cat": 1})
        self.assertEqual(programy("[[ -f a && -f b ]] && ls"), {"ls": 1})

    def test_tresc_heredoka_nie_jest_poleceniem(self):
        self.assertEqual(programy("python3 - <<'EOF'\nimport os; rm = 1 | 2\nisn't it\nEOF\nls"), {"python3": 1, "ls": 1})
        self.assertEqual(programy("git commit -m \"$(cat <<'EOF'\ntekst (z nawiasem i ' apostrofem\nEOF\n)\" && git push"),
                         {"git commit": 1, "cat": 1, "git push": 1})

    def test_wnetrze_innej_powloki(self):
        self.assertEqual(programy("bash -c 'git status && ls | wc -l'"), {"git status": 1, "ls": 1, "wc": 1})
        self.assertEqual(programy("zsh -lc \"grep a b\""), {"grep": 1})

    def test_rodzaj_ma_zrodlo_a_nie_filtr(self):
        self.assertEqual(rodzaje("./gradlew test 2>&1 | grep FAIL | tail -5"),
                         {"gradlew test": "budowanie i testy", "grep": None, "tail": None})
        self.assertEqual(rodzaje("cat f | python3 x.py"), {"python3": "skrypty", "cat": None})
        self.assertEqual(rodzaje("cat > a.txt <<EOF\nx\nEOF"), {"cat": "zapis i pliki"})
        self.assertEqual(rodzaje("sed -i '' 's/a/b/' f"), {"sed": "zapis i pliki"})
        self.assertEqual(rodzaje("echo x >> plik"), {"echo": "zapis i pliki"})

    def test_uciete_polecenie_nie_przerywa(self):
        for polecenie in ("echo 'abc", 'cat "a', "x=$(ls", "cat <<EOF\nabc", "a | | b", ")", "done; }", "`ls", "a &&", "\\"):
            rozlicz(polecenie, 5, "abcde", "1")


class WynikTest(unittest.TestCase):
    def test_jeden_program_wypisuje(self):
        self.assertEqual(znaki("cd /x && mkdir -p a; git log | head -3", "x" * 50), ({"git log": 50}, {"git i GitHub": 50}))
        self.assertEqual(znaki("ls > lista.txt; cat lista.txt", "x" * 50)[0], {"cat": 50})
        self.assertEqual(znaki("for f in a b; do cat $f; done | head", "x" * 50)[0], {"cat": 50})

    def test_kilka_programow_zostaje_nieprzypisane(self):
        self.assertEqual(znaki("cat a; git log", "x" * 50), ({}, {}))
        self.assertEqual(znaki("x=$(git log); echo \"$x\"; cat a", "x" * 50), ({}, {}))
        self.assertEqual(znaki("f() { git log; }; f; cat a", "x" * 50), ({}, {}))

    def test_ten_sam_rodzaj_pracy(self):
        self.assertEqual(znaki("cat a; sed -n 1,5p b", "x" * 50), ({}, {"czytanie plików": 50}))

    def test_znaczniki_dziela_wynik(self):
        wynik = "=== a\n" + "x" * 20 + "\n=== b\n" + "y" * 10
        self.assertEqual(znaki('echo "=== a"; cat a; echo "=== b"; git log', wynik)[0], {"cat": 27, "git log": 16})
        # Ten sam znacznik w treści pliku czyni podział niepewnym.
        self.assertEqual(znaki('echo "=== a"; cat a; echo "=== b"; git log', wynik + "\n=== b")[0], {})


class WinnyTest(unittest.TestCase):
    def test_winny(self):
        for polecenie, kod, winny in (
            ("cat a; grep x b", "1", "grep"), ("cd /x && grep x b", "1", "grep"), ("cat a | grep x", "1", "grep"),
            ("make && ./gradlew test", "1", NIEJASNE), ("ls x || cat y", "1", "cat"), ("grep x a && echo jest", "1", "grep"),
            ("for f in a; do grep x $f; done", "1", "grep"), ("if a; then b; else c; fi", "1", NIEJASNE),
            ("set -e; ls; grep x a", "1", NIEJASNE), ("set -euo pipefail\ngrep x a", "1", "grep"),
            ("npm test; ls", "143", NIEJASNE), ("npm test", "143", "npm test"), ("[ -f a ]", "1", "["),
        ):
            self.assertEqual(rozlicz(polecenie, 1, "x", kod)[2], winny, polecenie)

    def test_odmowa_nie_obciaza_programu(self):
        wynik = "Exit code 126\nClaude Code did not run this command: ..."
        kroki, _, winny = rozlicz("grep a b", len(wynik), wynik, "126")
        self.assertEqual((winny, kroki[0][3], kroki[0][5]), ("(nie uruchomiono)", 0, 0))

    def test_komunikat_claude_nie_jest_wynikiem_programu(self):
        wynik = "Command running in background with ID: b1"
        self.assertEqual(rozlicz("make", len(wynik), wynik)[0][0][3], 0)

    def test_blad_liczy_sie_raz(self):
        kroki = rozlicz("grep a b | grep c; grep d", 1, "x", "1")[0]
        self.assertEqual(sum(k[5] for k in kroki), 1)


if __name__ == "__main__":
    unittest.main()
