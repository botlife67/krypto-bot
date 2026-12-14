"""
Krypto-Spielgeld-Bot
====================
Handelt NUR mit virtuellem Geld. Es wird nie echtes Geld bewegt.

Ablauf bei jedem Start (GitHub Actions startet ihn jede Stunde):
  1. Stundenkurse von Kraken holen (öffentlich, ohne Anmeldung)
  2. Strategie berechnen: Trendfolge mit zwei gleitenden Durchschnitten (EMA)
       - schneller Durchschnitt steigt über den langsamen -> virtuell KAUFEN
       - schneller Durchschnitt fällt unter den langsamen -> virtuell VERKAUFEN
  3. Depot in docs/data.json speichern (das liest die Anzeige-App)
  4. Push-Nachricht aufs iPhone (App "ntfy"), wenn gehandelt wurde
     und einmal am Tag als Tagesbilanz
"""

import json
import math
import os
import random
import urllib.request
from datetime import datetime, timezone

# ---------------- Einstellungen (hier darfst du rumspielen) ----------------
START_KAPITAL = 1000.0          # virtuelle Euro insgesamt
COINS = {                        # Name -> Kraken-Handelspaar
    "BTC": "XBTEUR",
    "ETH": "ETHEUR",
}
EMA_SCHNELL = 20                 # Stunden
EMA_LANGSAM = 50                 # Stunden
GEBUEHR = 0.0026                 # 0,26 % pro Kauf/Verkauf, wie bei echten Börsen
TAGESBILANZ_UM_UTC = 19          # 19 Uhr UTC = 20 Uhr deutsche Winterzeit
# ---------------------------------------------------------------------------

DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "data.json")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
TESTDATEN = os.environ.get("TESTDATEN") == "1"


def jetzt():
    return datetime.now(timezone.utc)


def hole_kurse(paar):
    """Gibt eine Liste abgeschlossener Stunden-Schlusskurse zurück (alt -> neu)."""
    if TESTDATEN:
        return testkurse(paar)
    url = f"https://api.kraken.com/0/public/OHLC?pair={paar}&interval=60"
    req = urllib.request.Request(url, headers={"User-Agent": "spielgeld-bot"})
    with urllib.request.urlopen(req, timeout=20) as r:
        daten = json.load(r)
    if daten.get("error"):
        raise RuntimeError(f"Kraken-Fehler: {daten['error']}")
    ergebnis = daten["result"]
    key = next(k for k in ergebnis if k != "last")
    kerzen = ergebnis[key]
    # Die letzte Kerze läuft noch -> weglassen
    return [float(k[4]) for k in kerzen[:-1]]


def testkurse(paar):
    """Zufällige, aber realistisch aussehende Kurse für lokale Tests."""
    rnd = random.Random(paar + jetzt().strftime("%Y%m%d%H"))
    preis = 60000.0 if "XBT" in paar else 3000.0
    kurse = []
    for _ in range(300):
        preis *= math.exp(rnd.gauss(0, 0.01))
        kurse.append(round(preis, 2))
    return kurse


def ema(werte, n):
    k = 2 / (n + 1)
    e = werte[0]
    for w in werte[1:]:
        e = w * k + e * (1 - k)
    return e


def lade_depot():
    if os.path.exists(DATEI):
        with open(DATEI, encoding="utf-8") as f:
            return json.load(f)
    return None


def neues_depot(preise):
    anteil = START_KAPITAL / len(COINS)
    return {
        "start": jetzt().isoformat(),
        "start_kapital": START_KAPITAL,
        "coins": {
            name: {"cash": anteil, "menge": 0.0, "startpreis": preise[name]}
            for name in COINS
        },
        "trades": [],
        "verlauf": [],
        "letzte_tagesbilanz": "",
    }


def push(titel, text, tags="chart_with_upwards_trend"):
    if not NTFY_TOPIC or TESTDATEN:
        print(f"[Push] {titel}: {text}")
        return
    try:
        req = urllib.request.Request(
            f"https://ntfy.sh/{NTFY_TOPIC}",
            data=text.encode("utf-8"),
            headers={"Title": titel, "Tags": tags},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=15)
    except Exception as e:  # Push darf den Bot nie abstürzen lassen
        print("Push fehlgeschlagen:", e)


def euro(x):
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def main():
    zeit = jetzt()
    kurse = {name: hole_kurse(paar) for name, paar in COINS.items()}
    preise = {name: k[-1] for name, k in kurse.items()}

    depot = lade_depot() or neues_depot(preise)
    meldungen = []

    for name, k in kurse.items():
        c = depot["coins"][name]
        preis = preise[name]
        schnell = ema(k[-EMA_LANGSAM * 4:], EMA_SCHNELL)
        langsam = ema(k[-EMA_LANGSAM * 4:], EMA_LANGSAM)
        signal = "KAUFEN" if schnell > langsam else "VERKAUFEN"

        if signal == "KAUFEN" and c["menge"] == 0 and c["cash"] > 1:
            betrag = c["cash"]
            c["menge"] = betrag * (1 - GEBUEHR) / preis
            c["cash"] = 0.0
            depot["trades"].append({"zeit": zeit.isoformat(), "coin": name, "art": "Kauf",
                                    "preis": preis, "betrag": round(betrag, 2)})
            meldungen.append(f"🟢 {name} gekauft für {euro(betrag)} (Kurs {euro(preis)})")
        elif signal == "VERKAUFEN" and c["menge"] > 0:
            erloes = c["menge"] * preis * (1 - GEBUEHR)
            c["cash"] = erloes
            c["menge"] = 0.0
            depot["trades"].append({"zeit": zeit.isoformat(), "coin": name, "art": "Verkauf",
                                    "preis": preis, "betrag": round(erloes, 2)})
            meldungen.append(f"🔴 {name} verkauft für {euro(erloes)} (Kurs {euro(preis)})")

        c.update({"preis": preis, "ema_schnell": round(schnell, 2),
                  "ema_langsam": round(langsam, 2), "signal": signal})

    # Gesamtwert und Vergleich "einfach nur halten"
    wert = sum(c["cash"] + c["menge"] * preise[n] for n, c in depot["coins"].items())
    anteil = depot["start_kapital"] / len(COINS)
    halten = sum(anteil * preise[n] / c["startpreis"] for n, c in depot["coins"].items())

    depot["verlauf"].append({"zeit": zeit.isoformat(), "wert": round(wert, 2),
                             "halten": round(halten, 2)})
    depot["verlauf"] = depot["verlauf"][-3000:]     # ca. 4 Monate stündlich
    depot["trades"] = depot["trades"][-300:]
    depot["wert"] = round(wert, 2)
    depot["halten"] = round(halten, 2)
    depot["letzter_lauf"] = zeit.isoformat()

    plus = wert - depot["start_kapital"]
    if meldungen:
        push("Spielgeld-Bot hat gehandelt",
             "\n".join(meldungen) + f"\nDepot jetzt: {euro(wert)}")

    heute = zeit.strftime("%Y-%m-%d")
    if zeit.hour >= TAGESBILANZ_UM_UTC and depot.get("letzte_tagesbilanz") != heute:
        push("Tagesbilanz Spielgeld-Bot",
             f"Depot: {euro(wert)} ({'+' if plus >= 0 else ''}{euro(plus)})\n"
             f"Nur halten waere: {euro(halten)}", tags="bar_chart")
        depot["letzte_tagesbilanz"] = heute

    os.makedirs(os.path.dirname(DATEI), exist_ok=True)
    with open(DATEI, "w", encoding="utf-8") as f:
        json.dump(depot, f, ensure_ascii=False, indent=1)
    # Zusätzlich als data.js, damit die Anzeige auch direkt vom Mac (ohne Server) lädt
    with open(DATEI[:-5] + ".js", "w", encoding="utf-8") as f:
        f.write("window.BOT_DATA = " + json.dumps(depot, ensure_ascii=False) + ";")

    print(f"Fertig. Depotwert {euro(wert)}, Halten {euro(halten)}, Trades: {len(meldungen)}")


if __name__ == "__main__":
    main()
