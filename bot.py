"""
Krypto-Spielgeld-Bot  (Long + Short mit Hebel)
==============================================
Handelt NUR mit virtuellem Geld. Es wird nie echtes Geld bewegt.

Ablauf bei jedem "Bot-Lauf" (GitHub startet ihn jede Stunde):
  1. Stundenkerzen von Kraken holen (öffentliche Kursdaten, ohne Konto)
  2. Prüfen, ob eine offene Position seit dem letzten Lauf liquidiert wurde
  3. Trend berechnen mit zwei gleitenden Durchschnitten (EMA 20 / EMA 50)
       - Aufwärtstrend  -> LONG  (wettet auf steigende Kurse)
       - Abwärtstrend   -> SHORT (wettet auf fallende Kurse)
  4. Dreht der Trend: alte Position schließen, neue eröffnen
  5. Depot in docs/data.json speichern (das liest die App)
  6. Push-Nachricht aufs iPhone (App "ntfy")
"""

import json
import math
import os
import random
import urllib.request
from datetime import datetime, timezone

# ---------------- Einstellungen (hier darfst du rumspielen) ----------------
START_KAPITAL = 1000.0          # virtuelle Euro insgesamt (wird auf die Coins verteilt)
COINS = {                        # Name -> Kraken-Handelspaar
    "BTC": "XBTEUR",
    "ETH": "ETHEUR",
    "XRP": "XRPEUR",
}
HEBEL = 2                        # 1 = ohne Hebel, 2 = doppelt, 5 = fünffach ...
SHORT_ERLAUBT = True             # False = im Abwärtstrend nur warten statt shorten
EMA_SCHNELL = 20                 # Stunden
EMA_LANGSAM = 50                 # Stunden
GEBUEHR = 0.0026                 # 0,26 % auf die Positionsgröße, beim Öffnen und Schließen
HALTEKOSTEN_PRO_STUNDE = 0.00005 # 0,005 %/Std. (= 0,02 % alle 4 Std.) bei Hebel oder Short
RESTMARGE = 0.10                 # Liquidation, wenn nur noch 10 % vom Einsatz übrig sind
TAGESBILANZ_UM_UTC = 19          # 19 Uhr UTC = 20 Uhr deutsche Winterzeit
# ---------------------------------------------------------------------------

DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "data.json")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
TESTDATEN = os.environ.get("TESTDATEN") == "1"


def jetzt():
    return datetime.now(timezone.utc)


def hole_kerzen(paar):
    """Stundenkerzen (alt -> neu). Die letzte Kerze läuft noch (= aktueller Kurs)."""
    if TESTDATEN:
        return testkerzen(paar)
    url = f"https://api.kraken.com/0/public/OHLC?pair={paar}&interval=60"
    req = urllib.request.Request(url, headers={"User-Agent": "spielgeld-bot"})
    with urllib.request.urlopen(req, timeout=20) as r:
        daten = json.load(r)
    if daten.get("error"):
        raise RuntimeError(f"Kraken-Fehler: {daten['error']}")
    ergebnis = daten["result"]
    key = next(k for k in ergebnis if k != "last")
    return [{"t": int(k[0]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4])}
            for k in ergebnis[key]]


def testkerzen(paar):
    """Zufällige Kurse für lokale Tests."""
    rnd = random.Random(paar + jetzt().strftime("%Y%m%d%H"))
    preis = {"XBTEUR": 60000.0, "ETHEUR": 3000.0}.get(paar, 0.5)
    start = int(jetzt().timestamp()) // 3600 * 3600 - 299 * 3600
    out = []
    for i in range(300):
        alt = preis
        preis *= math.exp(rnd.gauss(0, 0.01))
        out.append({"t": start + i * 3600, "h": max(alt, preis) * 1.004,
                    "l": min(alt, preis) * 0.996, "c": round(preis, 6)})
    return out


def ema(werte, n):
    k = 2 / (n + 1)
    e = werte[0]
    for w in werte[1:]:
        e = w * k + e * (1 - k)
    return e


def neues_depot(preise):
    anteil = START_KAPITAL / len(COINS)
    return {
        "start": jetzt().isoformat(),
        "start_kapital": START_KAPITAL,
        "coins": {n: {"cash": anteil, "pos": None, "startpreis": preise[n]} for n in COINS},
        "trades": [],
        "verlauf": [],
        "letzte_tagesbilanz": "",
    }


def lade_depot(preise):
    if os.path.exists(DATEI):
        with open(DATEI, encoding="utf-8") as f:
            d = json.load(f)
        # Andere Coins als im Depot? Dann frisch starten.
        if set(d.get("coins", {})) == set(COINS):
            for c in d["coins"].values():
                c.setdefault("pos", None)
                if c.get("menge"):  # altes Format (nur Long ohne Hebel) umwandeln
                    c["pos"] = {"richtung": "LONG", "hebel": 1, "einstieg": c["preis"],
                                "menge": c["menge"], "marge": c["menge"] * c["preis"],
                                "einsatz": c["menge"] * c["preis"], "liq": None,
                                "seit": jetzt().isoformat(), "geprueft": int(jetzt().timestamp())}
                c.pop("menge", None)
            return d
        print("Coins geändert -> Depot startet neu mit", START_KAPITAL, "€")
    return neues_depot(preise)


def gewinn(pos, preis):
    """Gewinn/Verlust einer offenen Position beim Kurs 'preis' (ohne Schließgebühr)."""
    diff = preis - pos["einstieg"] if pos["richtung"] == "LONG" else pos["einstieg"] - preis
    return pos["menge"] * diff


def wert_coin(c, preis):
    if not c["pos"]:
        return c["cash"]
    return c["cash"] + max(0.0, c["pos"]["marge"] + gewinn(c["pos"], preis))


def eroeffnen(c, richtung, preis, zeit):
    einsatz = c["cash"]
    groesse = einsatz * HEBEL
    gebuehr = groesse * GEBUEHR
    marge = einsatz - gebuehr
    menge = groesse / preis
    liq = None
    if HEBEL > 1 or richtung == "SHORT":
        abstand = (1 - RESTMARGE) * marge / menge
        liq = preis - abstand if richtung == "LONG" else preis + abstand
    c["cash"] = 0.0
    c["pos"] = {"richtung": richtung, "hebel": HEBEL, "einstieg": preis, "menge": menge,
                "marge": marge, "einsatz": einsatz, "liq": liq, "seit": zeit.isoformat(),
                "geprueft": int(zeit.timestamp())}
    return einsatz


def schliessen(c, preis):
    pos = c["pos"]
    erloes = max(0.0, pos["marge"] + gewinn(pos, preis) - pos["menge"] * preis * GEBUEHR)
    c["cash"] = erloes
    c["pos"] = None
    return erloes, erloes - pos["einsatz"]


def push(titel, text, tags="chart_with_upwards_trend"):
    if not NTFY_TOPIC or TESTDATEN:
        print(f"[Push] {titel}: {text}")
        return
    try:
        req = urllib.request.Request(
            f"https://ntfy.sh/{NTFY_TOPIC}", data=text.encode("utf-8"),
            headers={"Title": titel, "Tags": tags}, method="POST")
        urllib.request.urlopen(req, timeout=15)
    except Exception as e:  # Push darf den Bot nie abstürzen lassen
        print("Push fehlgeschlagen:", e)


def euro(x):
    nachkomma = 4 if 0 < abs(x) < 10 else 2
    s = f"{x:,.{nachkomma}f} €"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def main():
    zeit = jetzt()
    ts = int(zeit.timestamp())
    kerzen = {n: hole_kerzen(p) for n, p in COINS.items()}
    preise = {n: k[-1]["c"] for n, k in kerzen.items()}

    depot = lade_depot(preise)
    meldungen, alarm = [], False

    def trade(name, art, preis, betrag, ergebnis=None, hebel=None):
        t = {"zeit": zeit.isoformat(), "coin": name, "art": art, "preis": preis,
             "betrag": round(betrag, 2), "hebel": hebel or HEBEL}
        if ergebnis is not None:
            t["ergebnis"] = round(ergebnis, 2)
        depot["trades"].append(t)

    for name, k in kerzen.items():
        c = depot["coins"][name]
        preis = preise[name]
        pos = c["pos"]

        # 1. Haltekosten + Liquidations-Check seit dem letzten Lauf
        if pos:
            stunden = max(0.0, (ts - pos["geprueft"]) / 3600)
            if pos["hebel"] > 1 or pos["richtung"] == "SHORT":
                pos["marge"] -= pos["menge"] * pos["einstieg"] * HALTEKOSTEN_PRO_STUNDE * stunden
            if pos["liq"]:
                seit = pos["geprueft"] // 3600 * 3600
                zeitraum = [x for x in k if x["t"] >= seit]
                getroffen = (min(x["l"] for x in zeitraum) <= pos["liq"]) if pos["richtung"] == "LONG" \
                    else (max(x["h"] for x in zeitraum) >= pos["liq"])
                if getroffen or pos["marge"] <= pos["einsatz"] * RESTMARGE:
                    trade(name, "Liquidation", pos["liq"], 0.0, -pos["einsatz"], pos["hebel"])
                    meldungen.append(f"💥 {name} {pos['richtung']} {pos['hebel']}x LIQUIDIERT bei "
                                     f"{euro(pos['liq'])} – Einsatz {euro(pos['einsatz'])} ist weg")
                    alarm = True
                    c["pos"], c["cash"] = None, 0.0
                    pos = None
            if pos:
                pos["geprueft"] = ts

        # 2. Trend
        schluss = [x["c"] for x in k[:-1]][-EMA_LANGSAM * 4:]
        schnell, langsam = ema(schluss, EMA_SCHNELL), ema(schluss, EMA_LANGSAM)
        ziel = "LONG" if schnell > langsam else ("SHORT" if SHORT_ERLAUBT else None)

        # 3. Handeln, wenn sich die Richtung ändert
        if pos and pos["richtung"] != ziel:
            erloes, erg = schliessen(c, preis)
            trade(name, pos["richtung"].capitalize() + " geschlossen", preis, erloes, erg, pos["hebel"])
            meldungen.append(f"⚪ {name} {pos['richtung']} geschlossen: {'+' if erg >= 0 else ''}{euro(erg)}")
            pos = None
        if not pos and ziel and c["cash"] > 1:
            einsatz = eroeffnen(c, ziel, preis, zeit)
            trade(name, ziel.capitalize() + " eröffnet", preis, einsatz)
            pfeil = "🟢" if ziel == "LONG" else "🔴"
            meldungen.append(f"{pfeil} {name} {ziel} {HEBEL}x mit {euro(einsatz)} bei {euro(preis)}")

        c.update({"preis": preis, "ema_schnell": round(schnell, 6), "ema_langsam": round(langsam, 6),
                  "signal": "KAUFEN" if schnell > langsam else "VERKAUFEN",
                  "pleite": c["cash"] <= 1 and not c["pos"]})

    # Gesamtwert und Vergleich "einfach nur halten"
    wert = sum(wert_coin(c, preise[n]) for n, c in depot["coins"].items())
    anteil = depot["start_kapital"] / len(COINS)
    halten = sum(anteil * preise[n] / c["startpreis"] for n, c in depot["coins"].items())

    depot["verlauf"].append({"zeit": zeit.isoformat(), "wert": round(wert, 2), "halten": round(halten, 2)})
    depot["verlauf"] = depot["verlauf"][-3000:]     # ca. 4 Monate stündlich
    depot["trades"] = depot["trades"][-300:]
    depot.update({"wert": round(wert, 2), "halten": round(halten, 2), "letzter_lauf": zeit.isoformat(),
                  "hebel": HEBEL, "short": SHORT_ERLAUBT, "restmarge": RESTMARGE})

    plus = wert - depot["start_kapital"]
    if meldungen:
        push("LIQUIDATION!" if alarm else "Spielgeld-Bot hat gehandelt",
             "\n".join(meldungen) + f"\nDepot jetzt: {euro(wert)}", tags="boom" if alarm else "chart_with_upwards_trend")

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

    print(f"Fertig. Depotwert {euro(wert)}, Halten {euro(halten)}, Meldungen: {len(meldungen)}")


if __name__ == "__main__":
    main()
