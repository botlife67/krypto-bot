"""
Portfolio ändern
================
Wird automatisch von GitHub gestartet, wenn du in der App bei den Coins auf
"Speichern" tippst. Die App öffnet dazu ein GitHub-Issue mit dem Titel
"Portfolio: BTC, ETH, SOL". Nur Issues von dir selbst werden beachtet.
Das Ergebnis steht danach als Kommentar im Issue.
"""

import json
import os
import re

import markt

MAX_COINS = 8
DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portfolio.json")


def main():
    titel = os.environ.get("TITEL", "")
    treffer = re.match(r"\s*Portfolio:\s*(.+)", titel)
    wunsch = []
    if treffer:
        for teil in treffer.group(1).split(","):
            sym = re.sub(r"[^A-Z0-9]", "", teil.upper())
            if sym and sym not in wunsch:
                wunsch.append(sym)
    verfuegbar = {info["sym"]: info["paar"] for info in markt.eur_paare().values()}
    coins = {s: verfuegbar[s] for s in wunsch if s in verfuegbar}
    fehlt = [s for s in wunsch if s not in verfuegbar]

    if not coins:
        text = "Keine gültigen Coins gefunden. Es bleibt alles, wie es war."
    elif len(coins) > MAX_COINS:
        text = f"Bitte höchstens {MAX_COINS} Coins auswählen. Es bleibt alles, wie es war."
    else:
        with open(DATEI, "w", encoding="utf-8") as f:
            json.dump({"coins": coins, "namen": {s: markt.NAMEN.get(s, s) for s in coins}}, f, ensure_ascii=False, indent=1)
        text = "✅ Neues Portfolio: " + ", ".join(coins) + ". Der Bot übernimmt es beim Lauf, der gerade gestartet wird."
        if fehlt:
            text += "\n\nNicht bei Kraken gegen Euro handelbar und deshalb weggelassen: " + ", ".join(fehlt)
    print(text)
    with open("kommentar.txt", "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    main()
