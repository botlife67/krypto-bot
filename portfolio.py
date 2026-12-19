"""
Portfolio ändern
================
Wird automatisch von GitHub gestartet, wenn du in der App bei den Coins auf
"Speichern" tippst. Die App öffnet dazu ein GitHub-Issue mit dem Titel
"Portfolio: BTC, ETH, SOL". Nur Issues von dir selbst werden beachtet.
Das Ergebnis steht danach als Kommentar im Issue.

"Portfolio: behalten XRP" = deine Antwort "Nein" auf eine Lösch-Frage des Bots:
XRP bleibt, und der Bot fragt dazu 14 Tage lang nicht mehr.
"""

import json
import os
import re
from datetime import datetime, timezone

import markt

MAX_COINS = 8
DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portfolio.json")


def lade():
    if os.path.exists(DATEI):
        with open(DATEI, encoding="utf-8") as f:
            return json.load(f)
    return {}


def speichere(daten):
    with open(DATEI, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)


def antwort(text):
    print(text)
    with open("kommentar.txt", "w", encoding="utf-8") as f:
        f.write(text)


def main():
    titel = os.environ.get("TITEL", "")
    nein = re.match(r"\s*Portfolio:\s*behalten\s+(.+)", titel, re.I)
    if nein:
        syms = [re.sub(r"[^A-Z0-9]", "", t.upper()) for t in nein.group(1).split(",")]
        syms = [s for s in syms if s]
        daten = lade()
        heute = datetime.now(timezone.utc).date().isoformat()
        daten.setdefault("behalten", {}).update({s: heute for s in syms})
        speichere(daten)
        antwort("👍 Alles klar: " + ", ".join(syms) + " bleibt im Portfolio. Der Bot fragt dazu 14 Tage lang nicht mehr.")
        return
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
        daten = lade()
        namen = daten.get("namen", {})
        daten.update({"coins": coins, "namen": {s: namen.get(s) or markt.NAMEN.get(s, s) for s in coins}})
        speichere(daten)
        text = "✅ Neues Portfolio: " + ", ".join(coins) + ". Der Bot übernimmt es beim Lauf, der gerade gestartet wird."
        if fehlt:
            text += "\n\nNicht bei Kraken gegen Euro handelbar und deshalb weggelassen: " + ", ".join(fehlt)
    antwort(text)


if __name__ == "__main__":
    main()
