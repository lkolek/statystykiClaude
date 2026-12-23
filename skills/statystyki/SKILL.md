---
name: statystyki
description: Otwiera lokalny dashboard statystyk użycia Claude Code
disable-model-invocation: true
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/statystyki" otworz)
---

Uruchom jedno polecenie. Odświeża dane i zwraca adres dashboardu; pierwszy raz trwa kilka sekund:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/statystyki" otworz
```

Potem otwórz adres z wiersza „Dashboard:” w panelu przeglądarki aplikacji, jeśli masz do tego narzędzie. W przeciwnym
razie podaj go jako link. Adres zawiera token dostępu, więc podaj go w całości i nigdzie go nie wysyłaj.

Odpowiedz jednym zdaniem. Nie analizuj danych, chyba że użytkownik o to poprosi: $ARGUMENTS
