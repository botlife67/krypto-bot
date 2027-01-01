"""
Krypto-Spielgeld-Bot  (Long + Short mit Hebel)
==============================================
Handelt NUR mit virtuellem Geld. Es wird nie echtes Geld bewegt.

Ablauf bei jedem "Bot-Lauf" (GitHub startet ihn alle 15 Minuten):
  1. Kerzen von Kraken holen, für 3 Charts: 15 Min, 1 Std, 4 Std
  2. Stop-Loss prüfen und nachziehen (Trailing-Stop), Liquidation prüfen
  3. Trend in jedem Chart: schneller Durchschnitt (EMA 20) über/unter langsamem (EMA 50)
  3b. Stil pro Coin (lernt der Bot täglich): traden, investieren oder beides
  4. Einstieg nur, wenn genug Charts dasselbe sagen (Standard: alle 3)
     Einsatz variabel: ein Stop kostet höchstens 2 % vom Guthaben, 30 % jedes Gewinns -> Spartopf
       - alle aufwärts -> LONG  (wettet auf steigende Kurse)
       - alle abwärts  -> SHORT (wettet auf fallende Kurse)
     Ausstieg, sobald die Mehrheit der Charts gegen die Position zeigt
     oder der Stop-Loss getroffen wird
  4b. Zusatz-Wissen aus dem Internet (nachrichten.py): Markt-Stimmung (Fear & Greed) und Schlagzeilen.
     Genutzt wird es nur, wenn der Bot in seinen Tests sieht, dass es hilft.
  5. Depot in docs/data.json speichern (das liest die App)
  6. Push-Nachricht aufs iPhone (App "ntfy")
"""

import bisect
import json
import math
import os
import random
import time
import urllib.error
import urllib.request

import lernen
import markt
import nachrichten
from datetime import datetime, timezone, timedelta

# ---------------- Einstellungen (hier darfst du rumspielen) ----------------
START_KAPITAL = 10000.0         # virtuelle Euro insgesamt (wird auf die Coins verteilt)
NEUSTART = "2026-12-20 gemeinsame Kasse 10k"   # wird das geändert, startet das Depot neu (das Gelernte bleibt)
COINS = {                        # Name -> Kraken-Handelspaar
    "BTC": "XBTEUR",
    "ETH": "ETHEUR",
    "XRP": "XRPEUR",
}
HEBEL = 2                        # 1 = ohne Hebel, 2 = doppelt, 5 = fünffach ...
SHORT_ERLAUBT = True             # False = im Abwärtstrend nur warten statt shorten
ZEITRAHMEN = {"15m": 15, "1h": 60, "4h": 240}   # Kurse, die der Bot bei Kraken holt (Minuten)
SIGNALE = {"4h": 240, "12h": 720, "1d": 1440}   # Charts, nach denen er handelt (seit 1.1.: langsamer = weniger Gebühren)
EINSTIEG_STIMMEN = 3             # Startwert: so viele Charts müssen einig sein (3 = alle, 2 = Mehrheit)
EMA_SCHNELL = 20                 # Startwert schneller Durchschnitt (Kerzen)
EMA_LANGSAM = 50                 # Startwert langsamer Durchschnitt (Kerzen)
LERNEN = True                    # Bot sucht sich selbst bessere Einstellungen (siehe lernen.py)
LERNEN_ALLE_STUNDEN = 24         # wie oft er neu lernt
# --- Ehrliche Kosten wie bei Kraken Pro (Stand Dezember 2026) ---
# Taker-Gebühr je Kauf/Verkauf, abhängig vom Handelsumsatz der letzten 30 Tage
GEBUEHR_STUFEN = [(0, 0.0080), (2500, 0.0060), (10000, 0.0038), (25000, 0.0035),
                  (50000, 0.0030), (100000, 0.0025), (250000, 0.0022), (500000, 0.0020)]
GEBUEHR = GEBUEHR_STUFEN[0][1]   # wird bei jedem Lauf aus dem Umsatz neu bestimmt
SLIPPAGE = {"XBTEUR": 0.0005, "ETHEUR": 0.0005}   # Kursabweichung beim Ausführen (große Coins)
SLIPPAGE_STANDARD = 0.0015       # alle anderen Coins: 0,15 % schlechterer Kurs
MARGIN_EROEFFNUNG = 0.0002       # 0,02 % Eröffnungsgebühr bei Hebel/Short
HALTEKOSTEN_PRO_STUNDE = 0.00005 # 0,005 %/Std. (= 0,02 % alle 4 Std.) bei Hebel oder Short
RESTMARGE = 0.40                 # Kraken liquidiert bei 40 % Margin-Level
LIQ_GEBUEHR = 0.02               # plus 2 % Liquidationsgebühr auf die Positionsgröße
UMSATZ_LAUF = []                 # Umsatz in diesem Lauf (für die Gebührenstufe)
TAGESBILANZ_UM_UTC = 19          # 19 Uhr UTC = 20 Uhr deutsche Winterzeit
KAPITAL_PRO_COIN = START_KAPITAL / 3   # so viel Spielgeld bekommt ein neu hinzugefügter Coin
STOP_LOSS = True                 # jede Position bekommt einen Stop-Loss, der mitwandert (Trailing-Stop)
STOP_ATR = 2.5                   # Startwert: Abstand = 2,5 x ATR (typische Schwankung einer Kerze), lernt der Bot selbst
STOP_CHART = "4h"                # auf diesem Chart wird die ATR gemessen
STIL_LERNEN = True               # Bot wählt pro Coin: traden, investieren (kaufen + halten) oder beides
STIL_NAMEN = {"traden": "Traden", "investieren": "Investieren", "beides": "Beides", "abwarten": "Abwarten"}
RISIKO_PRO_TRADE = 0.02          # Einsatz so wählen, dass ein Stop-Loss höchstens 2 % vom Guthaben kostet
SPARQUOTE = 0.30                 # 30 % von jedem Gewinn kommen in den Spartopf und werden nie mehr riskiert
VERLUST_BREMSE = True            # nach Verlusten kleinere Einsätze

GEMEINSAME_KASSE = True          # ein Geldtopf für alle Coins – wie dein echtes Konto (neue Coins bringen kein Geld mit)
MAX_ANTEIL = 0.60                # große Chance: bis 60 % vom Depot in einen Coin (6.000 € bei 10.000 €)
MIN_EINSATZ = 100.0              # zum Ausprobieren: ab 100 €
PROBE_MODUS = True               # Tests noch im Minus? Dann trotzdem handeln – aber nur mit 100 € pro Coin (Erfahrung sammeln)
PROBE_BIS = "2026-12-25T19:45:00+00:00"   # 3 Tage, danach schaltet er sich von selbst ab (25.12., 20:45 Uhr)
VOLLGAS = False                  # True = immer handeln (5x Hebel, große Einsätze) – auch wenn die Tests Verlust zeigen
LIMIT_ORDERS = True              # mit Limit-Orders handeln: Kraken-Gebühr 0,40 % statt 0,80 % (halbe Gebühr)
VOLLGAS_CHANCE = 0.6             # Einsatz wie bei "mittlerer bis großer Chance" (ca. 800 € Einsatz pro Trade)
SELBST_ENTSCHEIDEN = True        # Bot tauscht Coins selbst aus, ohne zu fragen
AKTIEN = True                    # Aktien (Kraken xStocks mit Hebel) kommen mit in die Auswahl
MIN_TAGE_KANDIDAT = 14           # so viele Tage Kursgeschichte braucht ein Kandidat mindestens (4h-Signale)
RISIKO_MIN = 0.001               # kleine Chance: ein Stop-Loss kostet höchstens 0,1 % vom Depot (= Einsatz um 100 €)
COIN_AUSWAHL = True              # Bot sucht selbst passende Coins (Löschen nur mit deiner Erlaubnis + Code)
MAX_COINS_BOT = 5                # so viele Coins darf der Bot höchstens selbst im Portfolio haben
KANDIDATEN_PRUEFEN = 3           # so viele neue Coins prüft er jeden Tag mit 1 Jahr Wissen
TAUSCH_VORSPRUNG = 0.10          # Tausch vorschlagen, wenn ein neuer Coin 10 Punkte besser abschneidet
NEIN_PAUSE_TAGE = 14             # nach deinem "Nein" fragt er zu dem Coin so lange nicht mehr

# --- Modus: "sparen" = vorsichtig (Werte oben) · "risiko" = hoher Einsatz für dicke Gewinne ---
MODUS = "risiko"
if MODUS == "risiko":
    HEBEL = 5                    # Kraken erlaubt bei BTC, ETH, XRP bis 10x
    EINSTIEG_STIMMEN = 2         # schon einsteigen, wenn 2 von 3 Charts einig sind
    RISIKO_PRO_TRADE = 0.10      # ein Stop-Loss darf bis zu 10 % vom Guthaben kosten
    SPARQUOTE = 0.0              # kein Spartopf: Gewinne werden wieder eingesetzt
    VERLUST_BREMSE = False       # keine Bremse nach Verlusten
    lernen.STIMMEN_OPTIONEN = [2, 3]
# ---------------------------------------------------------------------------

# Die Coins kommen aus portfolio.json (wird über die App geändert)
PORTFOLIO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portfolio.json")
COIN_NAMEN = dict(markt.NAMEN)
if os.path.exists(PORTFOLIO):
    with open(PORTFOLIO, encoding="utf-8") as _f:
        _p = json.load(_f)
    COINS = _p.get("coins") or COINS
    COIN_NAMEN.update(_p.get("namen", {}))
BEHALTEN = (_p.get("behalten") or {}) if os.path.exists(PORTFOLIO) else {}   # Coins, bei denen du "Nein" gesagt hast

DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "data.json")
ARCHIV_ORDNER = os.path.join(os.path.dirname(DATEI), "archiv")
ARCHIV_TAGE = 365                # Gedächtnis: so viele Tage 15-Min-Kerzen nutzt das Lernen
WISSEN_LADEN = True              # fehlende ältere Tage einmalig von Bitstamp (EUR) nachladen = Wissen aus 1 Jahr
WISSEN_ABRUFE_PRO_LAUF = 120     # höchstens so viele Downloads pro Bot-Lauf (je ~10 Tage), Rest beim nächsten Lauf
INTERNET_WISSEN = True           # Markt-Stimmung + Nachrichten holen und testen, ob sie beim Handeln helfen
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
TESTDATEN = os.environ.get("TESTDATEN") == "1"


def jetzt():
    return datetime.now(timezone.utc)


def ist_aktie(paar_oder_sym):
    """Aktien sind bei Kraken Token gegen US-Dollar (xStocks), z. B. AAPLx = Apple."""
    s = str(paar_oder_sym)
    return s.endswith("xUSD") or (len(s) > 1 and s.endswith("x") and s[:-1].replace(".", "").isalnum()
                                  and s[:-1].upper() == s[:-1])


_DOLLARKURS = {}


def dollarkurs(minuten):
    """EUR/USD-Kerzen von Kraken (einmal pro Lauf), um Aktienkurse in Euro umzurechnen."""
    if minuten not in _DOLLARKURS:
        req = urllib.request.Request(f"https://api.kraken.com/0/public/OHLC?pair=EURUSD&interval={minuten}",
                                     headers={"User-Agent": "spielgeld-bot"})
        with urllib.request.urlopen(req, timeout=20) as r:
            daten = json.load(r)
        if daten.get("error"):
            raise RuntimeError(f"Kraken-Fehler: {daten['error']}")
        reihe = next(v for k, v in daten["result"].items() if k != "last")
        _DOLLARKURS[minuten] = ([int(k[0]) for k in reihe], [float(k[4]) for k in reihe])
    return _DOLLARKURS[minuten]


def hole_kerzen(paar, minuten):
    """Kerzen (alt -> neu). Die letzte Kerze läuft noch (= aktueller Kurs). Aktien werden in Euro umgerechnet."""
    if TESTDATEN:
        return testkerzen(paar, minuten)
    time.sleep(0.4)  # Kraken nicht überlasten
    aktie = ist_aktie(paar)
    url = f"https://api.kraken.com/0/public/OHLC?pair={paar}&interval={minuten}" + \
        ("&asset_class=tokenized_asset" if aktie else "")
    req = urllib.request.Request(url, headers={"User-Agent": "spielgeld-bot"})
    with urllib.request.urlopen(req, timeout=20) as r:
        daten = json.load(r)
    if daten.get("error"):
        raise RuntimeError(f"Kraken-Fehler: {daten['error']}")
    ergebnis = daten["result"]
    key = next(k for k in ergebnis if k != "last")
    kerzen = [{"t": int(k[0]), "o": float(k[1]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4])}
              for k in ergebnis[key]]
    if aktie:                                  # US-Dollar -> Euro, mit dem Kurs zur selben Zeit
        zeiten, kurse = dollarkurs(minuten)
        for k in kerzen:
            i = max(0, bisect.bisect_right(zeiten, k["t"]) - 1)
            fx = kurse[i]
            for f in ("o", "h", "l", "c"):
                k[f] = k[f] / fx
    return kerzen


def testkerzen(paar, minuten):
    """Zufällige Kurse für lokale Tests."""
    rnd = random.Random(paar + str(minuten) + jetzt().strftime("%Y%m%d%H%M"))
    preis = {"XBTEUR": 60000.0, "ETHEUR": 3000.0}.get(paar, 0.5)
    sek = minuten * 60
    start = int(jetzt().timestamp()) // sek * sek - 299 * sek
    out = []
    for i in range(300):
        alt = preis
        preis *= math.exp(rnd.gauss(0, 0.004 * math.sqrt(minuten / 15)))
        out.append({"t": start + i * sek, "o": alt, "h": max(alt, preis) * 1.002,
                    "l": min(alt, preis) * 0.996, "c": round(preis, 6)})
    return out


def ema(werte, n):
    k = 2 / (n + 1)
    e = werte[0]
    for w in werte[1:]:
        e = w * k + e * (1 - k)
    return e


def neues_depot(preise, kasse=False):
    anteil = START_KAPITAL / len(COINS)
    d = {
        "start": jetzt().isoformat(),
        "start_kapital": START_KAPITAL,
        "coins": {n: {"cash": 0.0 if kasse else anteil, "pos": None, "startpreis": preise[n], "startkapital": anteil,
                      "halten_basis": anteil, "aktiv": True, "paar": COINS[n], "name": COIN_NAMEN.get(n, n)} for n in COINS},
        "trades": [],
        "verlauf": [],
        "letzte_tagesbilanz": "",
        "neustart": NEUSTART,
    }
    if kasse:
        d["kasse"] = START_KAPITAL          # ein Topf für alle Coins
    return d


def lade_depot(preise, datei=None):
    datei = datei or DATEI
    kasse = GEMEINSAME_KASSE and datei == DATEI
    if not os.path.exists(datei):
        return neues_depot(preise, kasse)
    with open(datei, encoding="utf-8") as f:
        d = json.load(f)
    if d.get("neustart") != NEUSTART:
        d = neustart(d, preise, datei, kasse)
    anzahl = max(1, len(d["coins"]))
    for c in d["coins"].values():
        c.setdefault("pos", None)
        c.setdefault("invest", None)
        c.setdefault("stil", "traden")
        c.setdefault("startkapital", d["start_kapital"] / anzahl)
    d.setdefault("frei", {"cash": 0.0, "halten": 0.0})
    for n, paar in COINS.items():          # neue Coins: Geld bekommen sie gleich in raeume_auf
        c = d["coins"].get(n)
        if c is None or (c.get("aktiv") is False and not c.get("pos") and not c.get("invest")):
            alt = c or {}
            c = d["coins"][n] = {"cash": alt.get("cash", 0.0), "pos": None, "startpreis": preise[n], "startkapital": 0.0,
                                 "neu_geld": True, "stil": "abwarten"}   # erst handeln, wenn gelernt
            print("Neuer Coin im Portfolio:", n)
        c.update({"aktiv": True, "paar": paar, "name": COIN_NAMEN.get(n, n)})
    for n, c in d["coins"].items():         # entfernte Coins: Position wird im Lauf geschlossen
        if n not in COINS and c.get("aktiv", True):
            c["aktiv"], c["entfernen"] = False, True
    return d


def neustart(alt, preise, datei, kasse=False):
    """Neues Depot mit START_KAPITAL. Der alte Test kommt ins Archiv, das Gelernte bleibt."""
    os.makedirs(ARCHIV_ORDNER, exist_ok=True)
    name = os.path.splitext(os.path.basename(datei))[0]
    with open(os.path.join(ARCHIV_ORDNER, f"{name}_bis_{jetzt().date().isoformat()}.json"), "w", encoding="utf-8") as f:
        json.dump(alt, f, ensure_ascii=False, separators=(",", ":"))
    d = neues_depot(preise, kasse)
    if alt.get("lernen"):
        d["lernen"] = alt["lernen"]
        d["lernen"]["zuletzt_ts"] = 0          # mit den ehrlichen Kosten gleich neu lernen
    for n, c in alt.get("coins", {}).items():  # gelernter Stil pro Coin bleibt
        if n in d["coins"] and c.get("stil"):
            d["coins"][n]["stil"] = c["stil"]
    for k in ("vorschlag", "coin_auswahl", "markt", "bot_modus"):   # Coin-Auswahl, Markt-Scan und Modus bleiben
        if alt.get(k) is not None:
            d[k] = alt[k]
    d["vorher"] = {"start": alt.get("start"), "ende": jetzt().isoformat(), "start_kapital": alt.get("start_kapital"),
                   "wert": alt.get("wert"), "halten": alt.get("halten"), "trades": len(alt.get("trades", []))}
    print("NEUSTART:", NEUSTART, "– alter Test archiviert, Wert war", alt.get("wert"))
    return d


def setze_gebuehr(depot, ts):
    """Gebührenstufe aus dem Umsatz der letzten 30 Tage (wie bei Kraken)."""
    global GEBUEHR
    depot["umsatz"] = [u for u in depot.get("umsatz", []) if u[0] >= ts - 30 * 86400]
    umsatz = sum(u[1] for u in depot["umsatz"])
    GEBUEHR = GEBUEHR_STUFEN[0][1]
    for grenze, rate in GEBUEHR_STUFEN:
        if umsatz >= grenze:
            GEBUEHR = rate
    if LIMIT_ORDERS:
        GEBUEHR = GEBUEHR / 2            # Limit-Order (Maker) statt Sofort-Kauf (Taker)
    depot["gebuehr"], depot["umsatz_30t"] = GEBUEHR, round(umsatz, 2)
    UMSATZ_LAUF.clear()


def buche_umsatz(depot, ts):
    if UMSATZ_LAUF:
        depot.setdefault("umsatz", []).append([ts, round(sum(UMSATZ_LAUF), 2)])
        depot["umsatz_30t"] = round(sum(u[1] for u in depot["umsatz"]), 2)
        UMSATZ_LAUF.clear()


def slip(c):
    return SLIPPAGE.get(c.get("paar"), SLIPPAGE_STANDARD)


def liquidieren(c):
    """Kraken schließt bei 40 % Margin-Level und nimmt 2 % Gebühr. Gibt den Rest zurück."""
    pos = c["pos"]
    rest = max(0.0, RESTMARGE * pos["marge"] - LIQ_GEBUEHR * pos["menge"] * (pos["liq"] or pos["einstieg"]))
    c["cash"] += rest
    c["pos"] = None
    UMSATZ_LAUF.append(pos["menge"] * (pos["liq"] or pos["einstieg"]))
    return rest


def archiv_speichern(name, k15, ts):
    """Merkt sich jeden abgeschlossenen Tag an 15-Min-Kerzen dauerhaft (bleibendes Wissen)."""
    heute = datetime.fromtimestamp(ts, timezone.utc).date()
    tage = {}
    for x in k15[:-1]:
        tag = datetime.fromtimestamp(x["t"], timezone.utc).date()
        if tag < heute:
            tage.setdefault(tag, []).append(x)
    ordner = os.path.join(ARCHIV_ORDNER, "kerzen", name)
    for tag, liste in tage.items():
        pfad = os.path.join(ordner, tag.isoformat() + ".json")
        if len(liste) < 96 or os.path.exists(pfad):
            continue
        os.makedirs(ordner, exist_ok=True)
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump([[x["t"], x["o"], x["h"], x["l"], x["c"]] for x in liste], f, separators=(",", ":"))


def wissen_datei():
    pfad = os.path.join(ARCHIV_ORDNER, "wissen.json")
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def hole_bitstamp(name, von, anzahl=1000):
    """15-Min-Kerzen von Bitstamp (EUR) ab Zeitpunkt 'von' – nur für das Wissen aus der Vergangenheit."""
    time.sleep(0.3)
    url = f"https://www.bitstamp.net/api/v2/ohlc/{name.lower()}eur/?step=900&limit={anzahl}&start={von}"
    req = urllib.request.Request(url, headers={"User-Agent": "spielgeld-bot"})
    with urllib.request.urlopen(req, timeout=20) as r:
        daten = json.load(r)
    return [{"t": int(x["timestamp"]), "o": float(x["open"]), "h": float(x["high"]),
             "l": float(x["low"]), "c": float(x["close"])} for x in daten["data"]["ohlc"]]


def wissen_nachladen(name, ts, budget):
    """Füllt das Archiv mit älteren Tagen (bis ARCHIV_TAGE zurück), die der Bot noch nicht kennt.
    Tage, die er selbst bei Kraken gespeichert hat, bleiben unverändert. Gibt die benutzten Abrufe zurück."""
    if budget <= 0 or ist_aktie(name):          # Aktien gibt es bei Bitstamp nicht – die sammelt der Bot selbst
        return 0
    ordner = os.path.join(ARCHIV_ORDNER, "kerzen", name)
    vorhanden = set(os.listdir(ordner)) if os.path.isdir(ordner) else set()
    wissen = wissen_datei()
    info = wissen.setdefault(name, {"quelle": "Bitstamp", "fehlt": []})
    if info.get("nicht_verfuegbar"):
        return 0
    heute = datetime.fromtimestamp(ts, timezone.utc).date()
    fehlend = sorted(d for d in (heute - timedelta(days=i) for i in range(2, ARCHIV_TAGE + 1))
                     if d.isoformat() + ".json" not in vorhanden and d.isoformat() not in info["fehlt"])
    abrufe = 0
    tag_start = lambda d: int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
    while fehlend and abrufe < budget:
        von = tag_start(fehlend[0])
        try:
            kerzen = hole_bitstamp(name, von)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                info["nicht_verfuegbar"] = True
                print("Wissen:", name, "gibt es bei Bitstamp nicht")
            break
        abrufe += 1
        neu = {x["t"]: x for x in kerzen if x["t"] >= von}
        if not neu:
            break
        letzte, fertig = max(neu), 0
        for d in list(fehlend):
            start = tag_start(d)
            if start + 86400 - 900 > letzte:
                break                                   # Tag noch nicht komplett -> nächster Abruf
            fehlend.remove(d)
            fertig += 1
            echte = [neu[t] for t in range(start, start + 86400, 900) if t in neu]
            if len(echte) < 48:
                info["fehlt"].append(d.isoformat())     # an dem Tag gab es (noch) keinen Handel
                continue
            vorher, tag = echte[0]["o"], []
            for t in range(start, start + 86400, 900):
                x = neu.get(t) or {"o": vorher, "h": vorher, "l": vorher, "c": vorher}
                tag.append([t, x["o"], x["h"], x["l"], x["c"]])
                vorher = x["c"]
            os.makedirs(ordner, exist_ok=True)
            with open(os.path.join(ordner, d.isoformat() + ".json"), "w", encoding="utf-8") as f:
                json.dump(tag, f, separators=(",", ":"))
        if not fertig:                                  # nichts Brauchbares: Tag überspringen
            info["fehlt"].append(fehlend.pop(0).isoformat())
    os.makedirs(ARCHIV_ORDNER, exist_ok=True)
    info["tage"] = len([x for x in os.listdir(ordner) if x.endswith(".json")]) if os.path.isdir(ordner) else 0
    with open(os.path.join(ARCHIV_ORDNER, "wissen.json"), "w", encoding="utf-8") as f:
        json.dump(wissen, f, ensure_ascii=False, separators=(",", ":"))
    return abrufe


def verdichten(k15, minuten):
    """Baut aus 15-Min-Kerzen größere Kerzen (1h, 4h) – nur vollständige."""
    sek, gruppen = minuten * 60, {}
    for x in k15[:-1]:
        gruppen.setdefault(x["t"] // sek * sek, []).append(x)
    voll = minuten // 15
    return [{"t": t, "o": g[0]["o"], "h": max(y["h"] for y in g), "l": min(y["l"] for y in g), "c": g[-1]["c"]}
            for t, g in sorted(gruppen.items()) if len(g) == voll]


def signal_kerzen(lang15):
    """Die Handels-Charts (4h, 12h, 1 Tag) aus der langen 15-Min-Reihe bauen – nur fertige Kerzen."""
    return {tf: verdichten(lang15, m) for tf, m in SIGNALE.items()}


_SIGNAL_CACHE = {}


def hole_signal(paar, minuten):
    """Kerzen für den Markt-Check: 12h gibt es bei Kraken nicht – wird aus 4h gebaut."""
    if minuten != 720:
        return hole_kerzen(paar, minuten)
    if paar not in _SIGNAL_CACHE:
        k4, gruppen = hole_kerzen(paar, 240), {}
        for x in k4:
            gruppen.setdefault(x["t"] // 43200 * 43200, []).append(x)
        _SIGNAL_CACHE[paar] = [{"t": t, "o": g[0]["o"], "h": max(y["h"] for y in g), "l": min(y["l"] for y in g),
                                "c": g[-1]["c"]} for t, g in sorted(gruppen.items()) if len(g) == 3]
    return _SIGNAL_CACHE[paar]


def lern_kerzen(k, kurz, lang15):
    """Kerzen fürs Lernen: lange 15-Min-Reihe + daraus gebaute ältere 1h/4h-Kerzen vor den Kraken-Kerzen."""
    out = {kurz: lang15}
    for tf, m in ZEITRAHMEN.items():
        if tf == kurz:
            continue
        nativ = k[tf]
        alt = [x for x in verdichten(lang15, m) if not nativ or x["t"] < nativ[0]["t"]]
        out[tf] = alt + nativ
    return out


def archiv_laden(name, k15, ts):
    """Frische Kerzen + gemerkte Kerzen der letzten ARCHIV_TAGE Tage."""
    alle = {x["t"]: x for x in k15}
    ordner = os.path.join(ARCHIV_ORDNER, "kerzen", name)
    if os.path.isdir(ordner):
        grenze = ts - ARCHIV_TAGE * 86400
        for datei in sorted(os.listdir(ordner)):
            try:
                with open(os.path.join(ordner, datei), encoding="utf-8") as f:
                    for t, o, h, l, cl in json.load(f):
                        if t >= grenze and t not in alle:
                            alle[t] = {"t": t, "o": o, "h": h, "l": l, "c": cl}
            except Exception as e:
                print("Archiv-Datei kaputt:", datei, e)
    return [alle[t] for t in sorted(alle)]


def raeume_auf(depot, trade, meldungen, preise=None):
    """Schließt Positionen von Coins, die aus dem Portfolio entfernt wurden."""
    kasse = "kasse" in depot
    if kasse and preise is not None:
        halten_neu_verteilen(depot, preise)
    for n, c in depot["coins"].items():
        if not c.pop("entfernen", False):
            continue
        preis = c.get("preis") or c["startpreis"]
        try:
            preis = hole_kerzen(c["paar"], 15)[-1]["c"]
        except Exception as e:
            print("Kein Kurs für", n, e)
        if c["pos"]:
            pos = c["pos"]
            erloes, erg = schliessen(c, preis)
            trade(n, pos["richtung"].capitalize() + " geschlossen", preis, erloes, erg, pos["hebel"])
            meldungen.append(f"⚪ {n} aus dem Portfolio entfernt, Position geschlossen: {'+' if erg >= 0 else ''}{euro(erg)}")
        if c.get("invest"):
            erloes, erg = verkaufe_invest(c, preis)
            trade(n, "Investment verkauft", preis, erloes, erg, 1)
        c["preis"] = preis
        if kasse:                                   # Geld geht zurück in den gemeinsamen Topf
            depot["kasse"] += c["cash"] + c.get("gespart", 0.0)
            meldungen.append(f"💶 {n} gelöscht – {euro(c['cash'] + c.get('gespart', 0.0))} zurück in die Kasse")
            c.update({"cash": 0.0, "gespart": 0.0, "halten_fix": 0.0})
            continue
        frei = depot.setdefault("frei", {"cash": 0.0, "halten": 0.0})
        frei["cash"] += c["cash"] + c.get("gespart", 0.0)          # Geld wartet auf den nächsten Coin
        frei["halten"] += c.get("halten_basis", c["startkapital"]) * preis / c["startpreis"]
        if c["cash"] + c.get("gespart", 0.0) > 1:
            meldungen.append(f"💶 {n} gelöscht – {euro(c['cash'] + c.get('gespart', 0.0))} warten auf den nächsten Coin")
        c.update({"cash": 0.0, "gespart": 0.0, "halten_fix": 0.0})
    # Neue Coins bekommen das Geld gelöschter Coins, sonst frisches Spielgeld (mit Kasse: kein neues Geld)
    for n, c in depot["coins"].items():
        if not c.pop("neu_geld", False):
            continue
        if kasse:
            c["cash"] = 0.0
            continue
        frei = depot.setdefault("frei", {"cash": 0.0, "halten": 0.0})
        if frei["cash"] >= 50:
            betrag, c["halten_basis"] = frei["cash"], frei["halten"]
            frei.update({"cash": 0.0, "halten": 0.0})
            meldungen.append(f"💶 {n} übernimmt {euro(betrag)} vom gelöschten Coin")
        else:
            betrag = KAPITAL_PRO_COIN - c.get("cash", 0.0)
            depot["start_kapital"] += betrag
            betrag += c.get("cash", 0.0)
        c["cash"], c["startkapital"] = betrag, betrag


def halten_neu_verteilen(depot, preise):
    """Vergleich "nur halten" bei geänderter Coin-Liste: der Halten-Wert wird gleichmäßig auf die
    jetzigen Coins verteilt (so, als hätte man beim Wechsel umgeschichtet). Es kommt kein Geld dazu."""
    coins = depot["coins"]
    aktiv = sorted(n for n, c in coins.items() if c.get("aktiv", True) and not c.get("entfernen"))
    if aktiv == depot.get("halten_coins"):
        return
    gesamt = 0.0
    for n, c in coins.items():
        if c.get("neu_geld"):
            continue
        if c.get("aktiv", True) or c.get("entfernen"):
            p = preise.get(n) or c.get("preis") or c["startpreis"]
            gesamt += c.get("halten_basis", c["startkapital"]) * p / c["startpreis"]
        else:
            gesamt += c.get("halten_fix", 0.0)
    gesamt += (depot.get("frei") or {}).get("halten", 0.0)
    if depot.get("halten_coins") is not None and aktiv:
        for n, c in coins.items():
            if n in aktiv:
                c["halten_basis"], c["startpreis"] = gesamt / len(aktiv), preise.get(n) or c.get("preis") or c["startpreis"]
            else:
                c["halten_fix"], c["halten_basis"] = 0.0, 0.0
        if depot.get("frei"):
            depot["frei"]["halten"] = 0.0
    depot["halten_coins"] = aktiv


def coin_chance(lern, name, stil):
    """Wie groß ist die Chance bei diesem Coin? 0,2 = nur ausprobieren … 1,0 = große Chance.
    Grundlage: wie gut sein Stil in den Tests mit 1 Jahr Wissen war – die schwächere von Lern- und Prüfphase zählt."""
    try:
        w = lern["stile"][name]["werte"][stil]
        q = min(w["lern"]["note"], w["pruef"]["note"])
    except (KeyError, TypeError):
        return 0.2
    return max(0.2, min(1.0, 0.2 + 0.8 * q / 0.25))


def portfolio_speichern(coins, behalten=None):
    """Schreibt die Coin-Liste nach portfolio.json (wird mit dem Bot-Lauf gespeichert)."""
    daten = {}
    if os.path.exists(PORTFOLIO):
        with open(PORTFOLIO, encoding="utf-8") as f:
            daten = json.load(f)
    daten["coins"] = coins
    daten["namen"] = {s: COIN_NAMEN.get(s, s) for s in coins}
    if behalten is not None:
        daten["behalten"] = behalten
    with open(PORTFOLIO, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)


def coin_qualitaet(werte):
    """Wie gut passt ein Coin zum Bot? Bester Stil (ohne Abwarten), gezählt wird die SCHWÄCHERE von
    Lern- und Prüfphase (Gewinn minus halber Rückgang) – er muss in beiden gut sein. Gibt (Qualität, Stil) zurück."""
    beste = None
    for s in ("traden", "investieren", "beides"):
        if s in werte:
            q = min(werte[s]["lern"]["note"], werte[s]["pruef"]["note"])
            if beste is None or q > beste[0]:
                beste = (q, s)
    return beste or (0.0, "abwarten")


def coin_steckbrief(werte):
    q, stil = coin_qualitaet(werte)
    return {"q": round(q, 4), "stil": stil, "lern": werte[stil]["lern"]["ende"], "pruef": werte[stil]["pruef"]["ende"]}


def nein_pause(sym, heute):
    tag = BEHALTEN.get(sym)
    try:
        return bool(tag) and (heute - datetime.fromisoformat(tag).date()).days < NEIN_PAUSE_TAGE
    except ValueError:
        return False


def fenster_fuer(lang, start, mitte, ende):
    """Kürzere Kursgeschichte (z. B. neue Aktien): fair auf dem eigenen Zeitraum testen (halb lernen, halb prüfen)."""
    if lang and lang[0]["t"] <= start + 2 * 86400:
        return start, mitte, ende, False
    aufwaermen = 3 * max(l for _, l in lernen.EMA_PAARE)
    zeiten = [x["t"] for x in verdichten(lang, min(SIGNALE.values()))] or [x["t"] for x in lang]
    s = zeiten[min(aufwaermen, len(zeiten) // 2)]
    return s, s + (ende - s) // 2, ende, True


def steckbrief_im_fenster(kl, aktiv, cfg, f):
    w_lern = lernen.stil_test(kl, SIGNALE, aktiv, f[0], f[1], cfg)
    w_pruef = lernen.stil_test(kl, SIGNALE, aktiv, f[1], f[2], cfg)
    return coin_steckbrief({s: {"lern": w_lern[s], "pruef": w_pruef[s]} for s in w_lern})


def coin_auswahl(depot, lern, cfg, aktiv, ts, zeit, meldungen, budget, kerzen_lernen=None):
    """Prüft jeden Tag die besten neuen Coins aus dem Markt-Scan mit 1 Jahr Wissen.
    - Ist Platz und ein Coin hätte Gewinn gebracht: der Bot nimmt ihn selbst auf.
    - Ist ein neuer Coin klar besser als dein schwächster: mit SELBST_ENTSCHEIDEN tauscht der Bot selbst
      (höchstens 1x am Tag), sonst FRAGT er (Bestätigung mit Code in der App)."""
    kurz = min(ZEITRAHMEN, key=ZEITRAHMEN.get)
    start, mitte, ende = lern["fenster"]
    heute = zeit.date()
    aktive = [n for n, c in depot["coins"].items() if c.get("aktiv", True) and n in COINS]
    stile = lern.get("stile") or {}
    portfolio = {n: coin_steckbrief(stile[n]["werte"]) for n in aktive if n in stile}
    liste = (depot.get("markt") or {}).get("liste") or []
    kandidaten = [z for z in liste if not z.get("im_portfolio") and z["sym"] not in COINS and z.get("score", -99) > -99]
    geprueft = []
    for z in kandidaten[:KANDIDATEN_PRUEFEN]:
        sym = z["sym"]
        eintrag = {"sym": sym, "name": z.get("name", sym), "paar": z["paar"]}
        try:
            k = {tf: hole_kerzen(z["paar"], m) for tf, m in ZEITRAHMEN.items()}
            archiv_speichern(sym, k[kurz], ts)
            try:
                budget -= wissen_nachladen(sym, ts, budget)
            except Exception as e:
                print("Wissen für", sym, "nicht geladen:", e)
            lang = archiv_laden(sym, k[kurz], ts)
            eintrag["tage"] = round(len(lang) * ZEITRAHMEN[kurz] / 1440)
            if z.get("aktie"):
                eintrag["aktie"] = True
            if not lang or len(lang) * ZEITRAHMEN[kurz] < MIN_TAGE_KANDIDAT * 1440:
                eintrag["grund"] = "zu wenig Kursgeschichte"
            else:
                kl = signal_kerzen(lang)
                if z.get("aktie"):
                    kl["_aktie"] = True
                f = fenster_fuer(lang, start, mitte, ende)
                eintrag.update(steckbrief_im_fenster(kl, aktiv, cfg, f))
                eintrag["fenster"] = list(f[:3])
                if f[3] and kerzen_lernen:
                    # Fair vergleichen: deine Coins auf genau demselben (kürzeren) Zeitraum testen
                    vgl = {n: steckbrief_im_fenster(kerzen_lernen[n], aktiv, cfg, f) for n in portfolio
                           if n in kerzen_lernen}
                    if vgl:
                        eintrag["vergleich"] = {n: round(v["q"], 4) for n, v in vgl.items()}
        except Exception as e:
            eintrag["grund"] = "Prüfung fehlgeschlagen"
            print("Kandidat", sym, "nicht geprüft:", e)
        geprueft.append(eintrag)

    gut = [e for e in geprueft if "q" in e]
    for e in gut:                               # gegen welchen deiner Coins tritt er an?
        vergleich = e.get("vergleich") or {n: v["q"] for n, v in portfolio.items()}
        if vergleich:
            e["gegen"] = min(vergleich, key=vergleich.get)
            e["vorsprung"] = round(e["q"] - vergleich[e["gegen"]], 4)
    beste = max(gut, key=lambda e: e["q"]) if gut else None
    alt_vorschlag = depot.get("vorschlag")
    vorschlag, entscheidung = None, "Kein neuer Coin war besser als deine jetzigen."
    if not geprueft:
        entscheidung = "Heute gab es keine neuen Coins zum Prüfen."
    elif not gut:
        entscheidung = "Konnte heute keinen neuen Coin richtig prüfen (" + \
            ", ".join(e["sym"] + ": " + e.get("grund", "?") for e in geprueft) + ")."
    if beste and len(aktive) < MAX_COINS_BOT and beste["q"] > 0:
        neu = dict(COINS)
        neu[beste["sym"]] = beste["paar"]
        COIN_NAMEN[beste["sym"]] = beste["name"]
        portfolio_speichern(neu)
        entscheidung = f"{beste['sym']} aufgenommen – hätte Gewinn gebracht ({beste['stil']})."
        f_b = beste.get("fenster") or [start, mitte, ende]
        meldungen.append(f"🆕 Bot nimmt {beste['sym']} ({beste['name']}) ins Portfolio – im Test "
                         f"{(beste['pruef'] - 1) * 100:+.1f} % in den letzten {round((f_b[2] - f_b[1]) / 86400)} Tagen")
    elif beste and portfolio:
        tauschbar = [e for e in gut if "vorsprung" in e]
        if tauschbar:
            beste = max(tauschbar, key=lambda e: e["vorsprung"])
        schwach = beste.get("gegen") or min(portfolio, key=lambda n: portfolio[n]["q"])
        pv = {**portfolio, schwach: dict(portfolio.get(schwach, {}), q=beste["q"] - beste.get("vorsprung", 0))}
        letzter = (depot.get("coin_auswahl") or {}).get("letzter_tausch", 0)
        if SELBST_ENTSCHEIDEN and beste["q"] > pv[schwach]["q"] + TAUSCH_VORSPRUNG and ts - letzter < 86400:
            entscheidung = f"{beste['sym']} wäre besser als {schwach} – getauscht wird höchstens 1x am Tag."
        elif SELBST_ENTSCHEIDEN and beste["q"] > pv[schwach]["q"] + TAUSCH_VORSPRUNG:
            neu = {n: p for n, p in COINS.items() if n != schwach}
            neu[beste["sym"]] = beste["paar"]
            COIN_NAMEN[beste["sym"]] = beste["name"]
            portfolio_speichern(neu)
            depot["letzter_tausch"] = ts
            entscheidung = f"Selbst entschieden: {schwach} raus, {beste['sym']} rein."
            b_tage = round((beste["fenster"][2] - beste["fenster"][1]) / 86400) if beste.get("fenster") else \
                round((ende - mitte) / 86400)
            meldungen.append(f"🔁 Bot tauscht selbst: {schwach} raus, {beste['sym']} ({beste['name']}) rein – "
                             f"im Test klar besser (Prüfphase {(beste['pruef'] - 1) * 100:+.1f} % in {b_tage} Tagen)"
                             + (" – ist eine Aktie, hat erst wenig Kursgeschichte" if beste.get("aktie") else ""))
        elif beste["q"] > pv[schwach]["q"] + TAUSCH_VORSPRUNG and not nein_pause(schwach, heute):
            vid = f"{schwach}-{beste['sym']}"
            gleich = alt_vorschlag and alt_vorschlag["id"].startswith(vid + "-")
            vorschlag = {"id": alt_vorschlag["id"] if gleich else vid + "-" + heute.isoformat(),
                         "coin": schwach, "coin_name": COIN_NAMEN.get(schwach, schwach), "ersatz": beste["sym"],
                         "ersatz_name": beste["name"], "zeit": zeit.isoformat(),
                         "coin_test": portfolio[schwach], "ersatz_test": {k: beste[k] for k in ("q", "stil", "lern", "pruef")},
                         "lern_tage": round((mitte - start) / 86400), "pruef_tage": round((ende - mitte) / 86400),
                         "neue_liste": [n for n in aktive if n != schwach] + [beste["sym"]]}
            entscheidung = f"Frage an dich: {schwach} gegen {beste['sym']} tauschen?"
            if not alt_vorschlag or alt_vorschlag["id"] != vorschlag["id"]:
                meldungen.append(f"❓ Der Bot fragt: Darf er {schwach} löschen und dafür {beste['sym']} nehmen? "
                                 f"Bitte in der App mit deinem Code bestätigen.")
    depot["vorschlag"] = vorschlag
    depot["coin_auswahl"] = {"zeit": zeit.isoformat(), "portfolio": portfolio, "kandidaten": geprueft,
                             "entscheidung": entscheidung, "max": MAX_COINS_BOT, "selbst": SELBST_ENTSCHEIDEN,
                             "letzter_tausch": depot.pop("letzter_tausch", None) or
                             (depot.get("coin_auswahl") or {}).get("letzter_tausch", 0)}
    print("Coin-Auswahl:", entscheidung)
    return budget


def depot_werte(depot, preise):
    """Gesamtwert des Depots und Vergleichswert 'einfach nur halten'."""
    wert = halten = 0.0
    for n, c in depot["coins"].items():
        p = preise.get(n, c.get("preis") or c["startpreis"])
        wert += wert_coin(c, p)
        halten += c.get("halten_basis", c["startkapital"]) * p / c["startpreis"] if c.get("aktiv", True) \
            else c.get("halten_fix", c["cash"])
    frei = depot.get("frei") or {}
    return wert + frei.get("cash", 0.0) + depot.get("kasse", 0.0), halten + frei.get("halten", 0.0)


def gewinn(pos, preis):
    """Gewinn/Verlust einer offenen Position beim Kurs 'preis' (ohne Schließgebühr)."""
    diff = preis - pos["einstieg"] if pos["richtung"] == "LONG" else pos["einstieg"] - preis
    return pos["menge"] * diff


def wert_coin(c, preis):
    wert = c["cash"] + c.get("gespart", 0.0)
    if c.get("invest"):
        wert += c["invest"]["menge"] * preis
    if c["pos"]:
        wert += max(0.0, c["pos"]["marge"] + gewinn(c["pos"], preis))
    return wert


def kaufe_invest(c, betrag, preis, zeit):
    """Investieren: Coin ohne Hebel kaufen und halten."""
    betrag = min(betrag, c["cash"])
    kurs = preis * (1 + slip(c))                 # man kauft etwas teurer als der angezeigte Kurs
    menge = betrag * (1 - GEBUEHR) / kurs
    c["cash"] -= betrag
    c["invest"] = {"menge": menge, "einstieg": kurs, "einsatz": betrag, "seit": zeit.isoformat()}
    UMSATZ_LAUF.append(betrag)
    return betrag


def verkaufe_invest(c, preis, spar=0.0):
    inv = c.pop("invest", None) or {}
    c["invest"] = None
    if not inv:
        return 0.0, 0.0
    kurs = preis * (1 - slip(c))
    erloes = inv["menge"] * kurs * (1 - GEBUEHR)
    UMSATZ_LAUF.append(inv["menge"] * kurs)
    c["cash"] += erloes
    sparen(c, erloes - inv["einsatz"], spar)
    return erloes, erloes - inv["einsatz"]


def sparen(c, gewinn_eur, quote):
    """Legt einen Teil vom Gewinn in den Spartopf. Gibt den Betrag zurück."""
    if not quote or gewinn_eur <= 0:
        return 0.0
    betrag = min(c["cash"], gewinn_eur * quote)
    c["cash"] -= betrag
    c["gespart"] = c.get("gespart", 0.0) + betrag
    return betrag


def spar_text(betrag):
    return f" · 💰 {euro(betrag)} gespart" if betrag > 0 else ""


def eroeffnen(c, richtung, preis, zeit, stop_abstand=None, einsatz=None):
    einsatz = c["cash"] if einsatz is None else min(einsatz, c["cash"])
    kurs = preis * (1 + slip(c)) if richtung == "LONG" else preis * (1 - slip(c))   # ehrlich: etwas schlechter
    groesse = einsatz * HEBEL
    gebuehr = groesse * GEBUEHR + (groesse * MARGIN_EROEFFNUNG if HEBEL > 1 or richtung == "SHORT" else 0.0)
    marge = einsatz - gebuehr
    menge = groesse / kurs
    liq = None
    if HEBEL > 1 or richtung == "SHORT":
        abstand = (1 - RESTMARGE) * marge / menge
        liq = kurs - abstand if richtung == "LONG" else kurs + abstand
    c["cash"] -= einsatz
    c["pos"] = {"richtung": richtung, "hebel": HEBEL, "einstieg": kurs, "menge": menge,
                "marge": marge, "einsatz": einsatz, "liq": liq, "seit": zeit.isoformat(),
                "geprueft": int(zeit.timestamp()), "gebuehren": round(gebuehr, 4)}
    UMSATZ_LAUF.append(groesse)
    if stop_abstand:
        setze_stop(c["pos"], kurs, stop_abstand)
    return einsatz


def setze_stop(pos, bester_kurs, abstand):
    """Stop-Loss 'abstand' Euro hinter dem besten Kurs seit Einstieg."""
    stop = bester_kurs - abstand if pos["richtung"] == "LONG" else bester_kurs + abstand
    pos.update({"stop": stop, "stop_start": stop, "stop_abstand": abstand, "extrem": bester_kurs})


def stop_abstand(alle, faktor):
    """Abstand des Stops in Euro: faktor x ATR auf dem Stop-Chart."""
    tf = STOP_CHART if STOP_CHART in alle else min(ZEITRAHMEN, key=ZEITRAHMEN.get)
    return faktor * lernen.atr_reihe(alle[tf])[-1]


def stop_pruefen(pos, zeitraum):
    """Geht die Kerzen seit dem letzten Lauf der Reihe nach durch: Stop getroffen?
    Wenn nicht, wird er nachgezogen. Gibt den Ausführungskurs zurück oder None.
    Eine Kerze, die schon beim letzten Lauf lief, zählt nicht als Kurslücke."""
    p = {"r": pos["richtung"][0], "stop": pos["stop"], "ext": pos["extrem"], "abst": pos["stop_abstand"]}
    for x in zeitraum:
        fill = lernen.stop_kurs(p, x, luecke=x["t"] >= pos["geprueft"])
        if fill is not None:
            return fill
    pos["stop"], pos["extrem"] = p["stop"], p["ext"]
    return None


def stop_nachruesten(pos, k, abstand, preis):
    """Für Positionen, die schon vor dem Stop-Loss offen waren: Stop ab dem besten
    Kurs seit Einstieg setzen – aber nie so, dass er sofort auslöst."""
    seit = int(datetime.fromisoformat(pos["seit"]).timestamp())
    sek = ZEITRAHMEN[min(ZEITRAHMEN, key=ZEITRAHMEN.get)] * 60
    verlauf = [x for x in k if x["t"] >= seit // sek * sek]
    letzte = k[-1]
    if pos["richtung"] == "LONG":
        bester = max([pos["einstieg"]] + [x["h"] for x in verlauf])
        if bester - abstand >= letzte["l"]:
            bester = preis
    else:
        bester = min([pos["einstieg"]] + [x["l"] for x in verlauf])
        if bester + abstand <= letzte["h"]:
            bester = preis
    setze_stop(pos, bester, abstand)


def schliessen(c, preis, spar=0.0):
    pos = c["pos"]
    kurs = preis * (1 - slip(c)) if pos["richtung"] == "LONG" else preis * (1 + slip(c))
    erloes = max(0.0, pos["marge"] + gewinn(pos, kurs) - pos["menge"] * kurs * GEBUEHR)
    UMSATZ_LAUF.append(pos["menge"] * kurs)
    c["cash"] += erloes
    c["pos"] = None
    sparen(c, erloes - pos["einsatz"], spar)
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


def chance_text(ch):
    return "groß" if ch >= 0.7 else "mittel" if ch >= 0.4 else "klein (zum Ausprobieren)"


def euro(x):
    nachkomma = 4 if 0 < abs(x) < 10 else 2
    s = f"{x:,.{nachkomma}f} €"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def main():
    zeit = jetzt()
    ts = int(zeit.timestamp())
    probe_aktiv = PROBE_MODUS and ts < int(datetime.fromisoformat(PROBE_BIS).timestamp())   # endet von selbst
    kerzen = {n: {tf: hole_kerzen(p, m) for tf, m in ZEITRAHMEN.items()} for n, p in COINS.items()}
    kurz = min(ZEITRAHMEN, key=ZEITRAHMEN.get)        # kleinster Chart für Kurs + Liquidation
    preise = {n: k[kurz][-1]["c"] for n, k in kerzen.items()}

    depot = lade_depot(preise)
    setze_gebuehr(depot, ts)
    meldungen, alarm = [], False

    # Gedächtnis: abgeschlossene Tage dauerhaft speichern und fürs Lernen dazuladen
    kerzen_lernen = {}
    budget = WISSEN_ABRUFE_PRO_LAUF if WISSEN_LADEN and not TESTDATEN else 0
    for n, k in kerzen.items():
        try:
            archiv_speichern(n, k[kurz], ts)
            try:
                budget -= wissen_nachladen(n, ts, budget)
            except Exception as e:
                print("Wissen nachladen klappt gerade nicht bei", n, e)
            kerzen_lernen[n] = signal_kerzen(archiv_laden(n, k[kurz], ts))
            if ist_aktie(n):
                kerzen_lernen[n]["_aktie"] = True          # Krypto-Stimmung gilt nicht für Aktien
        except Exception as e:
            print("Archiv-Problem bei", n, e)
            kerzen_lernen[n] = signal_kerzen(k[kurz])

    # Zusatz-Wissen aus dem Internet: Markt-Stimmung (seit 2018) und Nachrichten (sammelt der Bot selbst)
    stimmung, news = None, None
    if INTERNET_WISSEN:
        ordner = os.path.dirname(DATEI)
        try:
            stimmung = nachrichten.stimmung_laden(ordner, ts, TESTDATEN)
        except Exception as e:
            print("Markt-Stimmung fehlgeschlagen:", e)
        try:
            news = nachrichten.news_laden(ordner, ts, list(kerzen), COIN_NAMEN, TESTDATEN)
        except Exception as e:
            print("Nachrichten fehlgeschlagen:", e)
        if news:
            for n in kerzen_lernen:
                kerzen_lernen[n] = dict(kerzen_lernen[n], _news=news["tage_reihe"].get(n, {}))

    # 0. Selbst-Lernen (einmal am Tag): beste Einstellung an den letzten Tagen suchen
    lern = depot.setdefault("lernen", {})
    aktiv = dict(lern.get("aktiv") or {"schnell": EMA_SCHNELL, "langsam": EMA_LANGSAM, "einstieg": EINSTIEG_STIMMEN})
    if STOP_LOSS:
        aktiv["stop"] = aktiv.get("stop") or STOP_ATR
    else:
        aktiv["stop"] = None
    cfg = {"hebel": HEBEL, "gebuehr": GEBUEHR, "haltekosten": HALTEKOSTEN_PRO_STUNDE,
           "restmarge": RESTMARGE, "short": SHORT_ERLAUBT, "stop_loss": STOP_LOSS, "stop_chart": STOP_CHART,
           "risiko": RISIKO_PRO_TRADE, "sparquote": SPARQUOTE, "slippage": 0.001, "oeffnung": MARGIN_EROEFFNUNG,
           "liq_gebuehr": LIQ_GEBUEHR, "bremse": VERLUST_BREMSE,
           "stimmung_reihe": stimmung["reihe"] if stimmung else None, "news_tage": news["tage"] if news else 0,
           "probe": probe_aktiv or VOLLGAS, "nur_hebel": VOLLGAS and not probe_aktiv}
    stile_neu = STIL_LERNEN and ("stile" not in lern or lern.get("stil_optionen") != lernen.STILE)   # neue Stile: gleich lernen
    if depot.get("bot_modus") != MODUS:                  # Modus gewechselt: sofort mit den neuen Regeln lernen
        lern["zuletzt_ts"] = 0
        aktiv["einstieg"] = min(aktiv.get("einstieg", EINSTIEG_STIMMEN), max(lernen.STIMMEN_OPTIONEN))
        meldungen.append(f"⚡ Neuer Modus: {MODUS.upper()} – Hebel {HEBEL}x, Einstieg ab {EINSTIEG_STIMMEN} von "
                         f"{len(SIGNALE)} Charts, Stop-Loss darf bis {round(RISIKO_PRO_TRADE * 100)} % kosten")
        depot["bot_modus"] = MODUS
    s_kurz = min(SIGNALE, key=SIGNALE.get)
    wissen_tage = {n: round(len(k[s_kurz]) * SIGNALE[s_kurz] / 1440) for n, k in kerzen_lernen.items()}
    mehr_wissen = sum(wissen_tage.values()) > lern.get("wissen_summe", 0) * 1.2 + 5   # viel Neues dazu: gleich lernen
    lern.setdefault("coins_gelernt", sorted(kerzen_lernen))
    neue_coins = sorted(kerzen_lernen) != lern["coins_gelernt"]                     # neuer Coin: sofort lernen
    regel_neu = bool(stimmung) and "regel_tabelle" not in lern                     # Zusatz-Wissen neu: gleich testen
    news_bereit = bool(news) and news["tage"] >= lernen.NEWS_MIN_TAGE and not lern.get("news_getestet")
    probe_neu = lern.get("probe_an", False) != probe_aktiv                          # Probier-Modus an/aus: neu lernen
    vollgas_neu = lern.get("vollgas", False) != VOLLGAS                            # Vollgas an/aus: neu lernen
    probe_neu = probe_neu or vollgas_neu
    signale_neu = lern.get("signale") != list(SIGNALE)                              # andere Charts: sofort neu lernen
    if LERNEN and (ts - lern.get("zuletzt_ts", 0) >= LERNEN_ALLE_STUNDEN * 3600 or stile_neu or mehr_wissen
                   or neue_coins or regel_neu or news_bereit or probe_neu or signale_neu):
        try:
            erg = lernen.lerne(kerzen_lernen, SIGNALE, aktiv, cfg,
                               {n: c.get("stil", "traden") for n, c in depot["coins"].items()}, lern.get("erfahrung"))
            aktiv = erg["aktiv"]
            lern.update({"aktiv": aktiv, "zuletzt": zeit.isoformat(), "zuletzt_ts": ts,
                         "tabelle": erg["tabelle"], "lern_tage": erg["lern_tage"], "pruef_tage": erg["pruef_tage"],
                         "erfahrung": erg["erfahrung"], "lerntage": lern.get("lerntage", 0) + 1,
                         "gedaechtnis_tage": round(max(len(k[s_kurz]) for k in kerzen_lernen.values())
                                                   * SIGNALE[s_kurz] / 1440, 1), "gebuehr": GEBUEHR,
                         "signale": list(SIGNALE),
                         "wissen_summe": sum(wissen_tage.values()), "stil_optionen": lernen.STILE,
                         "fenster": erg["fenster"], "coins_gelernt": sorted(kerzen_lernen),
                         "regel_tabelle": erg.get("regel_tabelle", []), "regel_ts": ts,
                         "news_getestet": news_bereit or lern.get("news_getestet", False), "probe_an": probe_aktiv, "vollgas": VOLLGAS})
            if vollgas_neu and VOLLGAS:
                meldungen.append("🔥 Vollgas an: Der Bot handelt jetzt immer mit 5x Hebel und großen Einsätzen – "
                                 "auch wenn seine Tests Verlust zeigen")
            elif vollgas_neu:
                meldungen.append("🔥 Vollgas aus: Der Bot handelt wieder nur groß, wo seine Tests Gewinn zeigen")
            elif probe_neu and probe_aktiv:
                meldungen.append("🧪 Probier-Modus an (bis 25.12., 20:45 Uhr): Wo die Tests noch im Minus sind, handelt "
                                 "der Bot trotzdem – aber nur mit 100 € pro Coin, um echte Erfahrung zu sammeln")
            elif probe_neu:
                meldungen.append("🧪 Probier-Modus vorbei – der Bot handelt wieder nur, wo seine Tests Gewinn zeigen")
            if erg.get("regel_wechsel"):
                meldungen.append("🌍 Bot hat getestet, ob Markt-Stimmung und Nachrichten helfen – nutzt jetzt: "
                                 + lernen.regel_text(aktiv.get("regel")))
            elif regel_neu:
                meldungen.append("🌍 Bot hat die Markt-Stimmung der letzten Jahre getestet – sie hätte ihm nicht "
                                 "geholfen, darum handelt er weiter ohne")
            if neue_coins:
                meldungen.append("🧠 Neuer Coin im Portfolio – der Bot hat ihn sofort mitgelernt, bevor er damit handelt")
            elif mehr_wissen and lern.get("lerntage", 0) > 1:
                meldungen.append(f"📚 Neues Wissen: {max(wissen_tage.values())} Tage Kursgeschichte – Bot hat damit neu gelernt")
            lern.setdefault("historie", []).append({"zeit": zeit.isoformat(), "wechsel": erg["wechsel"], "aktiv": aktiv,
                                                    "vorher": erg["vorher"], "bester": erg["bester"]})
            lern["historie"] = lern["historie"][-30:]
            if STIL_LERNEN:
                lern["stile"] = erg["stile"]
                for n, st in erg["stile"].items():
                    if n in depot["coins"]:
                        depot["coins"][n]["stil_soll"] = st["stil"]
                        depot["coins"][n]["probe"] = bool(st.get("probe")) and not (VOLLGAS and not probe_aktiv)
                        depot["coins"][n]["vollgas"] = bool(st.get("probe")) and VOLLGAS and not probe_aktiv
            text = f"EMA {aktiv['schnell']}/{aktiv['langsam']}, {aktiv['einstieg']} von {len(SIGNALE)} Charts"
            if aktiv.get("stop"):
                text += f", Stop {aktiv['stop']}x ATR"
            if erg["wechsel"]:
                meldungen.append(f"🧠 Bot hat gelernt und wechselt auf: {text}")
            print("Gelernt:", "Wechsel" if erg["wechsel"] else "bleibt", text)
        except Exception as e:  # Lernen darf den Bot nie lahmlegen
            print("Lernen fehlgeschlagen:", e)
    ema_s, ema_l, einstieg, stop_faktor = aktiv["schnell"], aktiv["langsam"], aktiv["einstieg"], aktiv.get("stop")

    # 0b. Coin-Markt (einmal am Tag): passende Coins für die Liste in der App suchen
    if not TESTDATEN and ts - depot.get("markt", {}).get("ts", 0) >= LERNEN_ALLE_STUNDEN * 3600:
        try:
            konsens = {}                       # Top-Trader-Bot ist abgeschaltet: keine Profi-Positionen mehr
            depot["markt"] = markt.scanne(aktiv, cfg, SIGNALE, COINS, hole_signal, konsens, zeit,
                                          speichern=lambda s, k15: archiv_speichern(s, k15, ts) if AKTIEN else None,
                                          aktien=AKTIEN)
            print("Markt-Scan fertig, Empfehlung:", depot["markt"]["empfehlung"])
        except Exception as e:
            print("Markt-Scan fehlgeschlagen:", e)
    # 0c. Coin-Auswahl (einmal am Tag, nach dem Markt-Scan)
    if COIN_AUSWAHL and lern.get("fenster") and lern.get("stile") and (depot.get("markt") or {}).get("liste") \
            and (depot.get("markt") or {}).get("ts", 0) > (depot.get("coin_auswahl") or {}).get("markt_ts", 0):
        try:
            budget = coin_auswahl(depot, lern, cfg, aktiv, ts, zeit, meldungen, budget, kerzen_lernen)
            depot["coin_auswahl"]["markt_ts"] = depot["markt"]["ts"]
        except Exception as e:
            print("Coin-Auswahl fehlgeschlagen:", e)
    v = depot.get("vorschlag")                      # Frage erledigt? (gelöscht oder "Nein" gesagt)
    if v and (v["coin"] not in COINS or nein_pause(v["coin"], zeit.date())):
        depot["vorschlag"] = None

    def trade(name, art, preis, betrag, ergebnis=None, hebel=None):
        t = {"zeit": zeit.isoformat(), "coin": name, "art": art, "preis": preis,
             "betrag": round(betrag, 2), "hebel": hebel or HEBEL}
        if ergebnis is not None:
            t["ergebnis"] = round(ergebnis, 2)
        depot["trades"].append(t)

    raeume_auf(depot, trade, meldungen, preise)

    kasse_modus = "kasse" in depot
    depotwert = depot_werte(depot, preise)[0]
    depot["hoch"] = max(depot.get("hoch", depotwert), depotwert)
    rueck_depot = 1 - depotwert / depot["hoch"] if depot["hoch"] > 0 else 0.0
    reihenfolge = sorted(kerzen, key=lambda n: -coin_chance(lern, n, depot["coins"][n].get("stil", "traden")))

    def im_coin(c, p):                                # so viel Geld steckt gerade in diesem Coin
        w = (c["invest"]["menge"] * p) if c.get("invest") else 0.0
        return w + (max(0.0, c["pos"]["marge"] + gewinn(c["pos"], p)) if c["pos"] else 0.0)

    for name in reihenfolge:
        alle = kerzen[name]
        k = alle[kurz]
        c = depot["coins"][name]
        preis = preise[name]
        pos = c["pos"]
        if kasse_modus:                                 # der Coin darf auf die gemeinsame Kasse zugreifen
            c["cash"], depot["kasse"] = c.get("cash", 0.0) + depot["kasse"], 0.0
        chance = coin_chance(lern, name, c.get("stil", "traden"))
        if c.get("vollgas"):
            chance = max(chance, VOLLGAS_CHANCE)        # Vollgas: große Einsätze

        abstand = stop_abstand(alle, stop_faktor) if stop_faktor else None

        # 1. Haltekosten, Stop-Loss und Liquidation seit dem letzten Lauf
        if pos:
            stunden = max(0.0, (ts - pos["geprueft"]) / 3600)
            if pos["hebel"] > 1 or pos["richtung"] == "SHORT":
                pos["marge"] -= pos["menge"] * pos["einstieg"] * HALTEKOSTEN_PRO_STUNDE * stunden
            sek = ZEITRAHMEN[kurz] * 60
            zeitraum = [x for x in k if x["t"] >= pos["geprueft"] // sek * sek] or k[-1:]
            if pos.get("stop") is None and abstand:
                stop_nachruesten(pos, k, abstand, preis)
                meldungen.append(f"🛡️ {name} {pos['richtung']} hat jetzt einen Stop-Loss bei {euro(pos['stop'])}")
            elif pos.get("stop") is not None:
                fill = stop_pruefen(pos, zeitraum)
                hinter_liq = fill is not None and pos["liq"] and (
                    (pos["richtung"] == "LONG" and fill <= pos["liq"]) or (pos["richtung"] == "SHORT" and fill >= pos["liq"]))
                if fill is not None and not hinter_liq:
                    im_plus = fill > pos["einstieg"] if pos["richtung"] == "LONG" else fill < pos["einstieg"]
                    art = "Trailing-Stop" if im_plus else "Stop-Loss"
                    vorher = c.get("gespart", 0.0)
                    erloes, erg = schliessen(c, fill, SPARQUOTE)
                    trade(name, pos["richtung"].capitalize() + " " + art, fill, erloes, erg, pos["hebel"])
                    meldungen.append(f"🛑 {name} {pos['richtung']} {art} bei {euro(fill)}: {'+' if erg >= 0 else ''}{euro(erg)}"
                                     + spar_text(c.get("gespart", 0.0) - vorher))
                    c["stop_sperre"] = pos["richtung"]
                    pos = None
            if pos and pos["liq"]:
                getroffen = (min(x["l"] for x in zeitraum) <= pos["liq"]) if pos["richtung"] == "LONG" \
                    else (max(x["h"] for x in zeitraum) >= pos["liq"])
                if getroffen or pos["marge"] <= pos["einsatz"] * RESTMARGE:
                    rest = liquidieren(c)    # Kraken: Schluss bei 40 %, dazu 2 % Gebühr
                    trade(name, "Liquidation", pos["liq"], rest, rest - pos["einsatz"], pos["hebel"])
                    meldungen.append(f"💥 {name} {pos['richtung']} {pos['hebel']}x LIQUIDIERT bei "
                                     f"{euro(pos['liq'])} – von {euro(pos['einsatz'])} Einsatz bleiben {euro(rest)}")
                    alarm = True
                    pos = None
            if pos:
                pos["geprueft"] = ts

        # 1b. Stil wechseln, wenn das Lernen einen besseren gefunden hat: alles neu aufteilen
        soll = c.pop("stil_soll", None) if STIL_LERNEN else "traden"
        if soll and soll != c.get("stil", "traden"):
            alt_stil = c.get("stil", "traden")
            if pos:
                erloes, erg = schliessen(c, preis, SPARQUOTE)
                trade(name, pos["richtung"].capitalize() + " geschlossen", preis, erloes, erg, pos["hebel"])
                pos = None
            if c.get("invest"):
                erloes, erg = verkaufe_invest(c, preis, SPARQUOTE)
                trade(name, "Investment verkauft", preis, erloes, erg, 1)
            c["stil"] = soll
            c.pop("stop_sperre", None)
            meldungen.append(f"🔄 {name}: Stil {STIL_NAMEN.get(alt_stil, alt_stil)} → {STIL_NAMEN.get(soll, soll)}"
                             + (" – Geld liegt sicher, bis sich Handeln wieder lohnt" if soll == "abwarten" else "")
                             + (" – 🧪 zum Ausprobieren nur mit 100 €" if c.get("probe") else ""))
            if soll in ("investieren", "beides") and c["cash"] > 1 and not kasse_modus:
                anteil = c["cash"] if soll == "investieren" else c["cash"] / 2
                betrag = kaufe_invest(c, anteil, preis, zeit)
                trade(name, "Investiert", c["invest"]["einstieg"], betrag, None, 1)
                meldungen.append(f"📈 {name} investiert {euro(betrag)} bei {euro(preis)} (ohne Hebel)")
        stil = c.get("stil", "traden") if STIL_LERNEN else "traden"
        chance = coin_chance(lern, name, stil)
        if c.get("vollgas"):
            chance = max(chance, VOLLGAS_CHANCE)        # Vollgas: große Einsätze
        # Gemeinsame Kasse: investieren mit so viel Geld, wie die Chance hergibt (100 € … 60 % vom Depot)
        if kasse_modus and stil in ("investieren", "beides") and not c.get("invest"):
            ziel_betrag = MIN_EINSATZ * (depotwert * MAX_ANTEIL / MIN_EINSATZ) ** chance * (0.5 if stil == "beides" else 1.0)
            if c.get("probe"):
                ziel_betrag = MIN_EINSATZ                  # Probier-Modus: nur 100 €
            betrag = min(c["cash"], max(MIN_EINSATZ, ziel_betrag), depotwert * MAX_ANTEIL - im_coin(c, preis))
            if betrag >= MIN_EINSATZ:
                betrag = kaufe_invest(c, betrag, preis, zeit)
                trade(name, "Investiert", c["invest"]["einstieg"], betrag, None, 1)
                meldungen.append(f"📈 {name} investiert {euro(betrag)} bei {euro(preis)} (ohne Hebel) – "
                                 + ("🧪 zum Ausprobieren" if c.get("probe") else
                                    f"{round(betrag / depotwert * 100)} % vom Depot, "
                                    + ("🔥 Vollgas" if c.get("vollgas") else f"Chance {chance_text(chance)}")))

        # 2. Trend in jedem Handels-Chart (4h, 12h, 1 Tag – nur fertige Kerzen)
        trends = {}
        for tf in SIGNALE:
            kk = kerzen_lernen.get(name, {}).get(tf) or []
            schluss = [x["c"] for x in kk][-ema_l * 4:]
            if len(schluss) >= 2:
                trends[tf] = ema(schluss, ema_s) > ema(schluss, ema_l)
        auf = sum(trends.values())
        ab = len(trends) - auf
        mehrheit = len(trends) // 2 + 1
        if auf >= einstieg:
            ziel = "LONG"
        elif ab >= einstieg and SHORT_ERLAUBT:
            ziel = "SHORT"
        else:
            ziel = None
        # Zusatz-Wissen: nur wenn der Bot in seinen Tests gesehen hat, dass es hilft
        regel = {} if ist_aktie(name) else (aktiv.get("regel") or {})   # Krypto-Stimmung nicht für Aktien
        c.pop("gebremst", None)
        if regel and ziel:
            tag = nachrichten.tag_von(ts)
            n_coin = (news or {}).get("coins", {}).get(name) or {}
            gefiltert = lernen.filter_ziel(ziel, regel, {tag: stimmung["wert"]} if stimmung else None,
                                           {tag: n_coin["score"]} if n_coin.get("anzahl") else None, tag)
            if not gefiltert and stil not in ("investieren", "abwarten"):
                nur_stimmung = lernen.filter_ziel(ziel, {"stimmung": regel.get("stimmung")},
                                                  {tag: stimmung["wert"]} if stimmung else None, None, tag)
                c["gebremst"] = f"{ziel} gebremst durch {'Markt-Stimmung' if nur_stimmung is None else 'Nachrichten'}"
            ziel = gefiltert
        # Nach einem Stop: erst wieder in dieselbe Richtung, wenn das Signal einmal weg war
        if c.get("stop_sperre") and ziel != c["stop_sperre"]:
            c.pop("stop_sperre")

        # 3. Ausstieg, wenn die Mehrheit der Charts gegen die Position zeigt
        gegen = pos and ((pos["richtung"] == "LONG" and ab >= mehrheit) or
                         (pos["richtung"] == "SHORT" and auf >= mehrheit))
        if gegen:
            vorher = c.get("gespart", 0.0)
            erloes, erg = schliessen(c, preis, SPARQUOTE)
            trade(name, pos["richtung"].capitalize() + " geschlossen", preis, erloes, erg, pos["hebel"])
            meldungen.append(f"⚪ {name} {pos['richtung']} geschlossen: {'+' if erg >= 0 else ''}{euro(erg)}"
                             + spar_text(c.get("gespart", 0.0) - vorher))
            pos = None
        # Höchststand des Coins merken (für die Verlust-Bremse)
        wert_jetzt = wert_coin(c, preis)
        c["hoch"] = max(c.get("hoch", wert_jetzt), wert_jetzt)
        if stil in ("investieren", "abwarten"):
            ziel = None                      # Investor oder Abwarten: kein Traden
        einsatz = 0.0
        if not pos and ziel and ziel != c.get("stop_sperre") and c["cash"] > 1:
            einig = (auf if ziel == "LONG" else ab) / len(trends)
            if kasse_modus:
                # Chance = wie gut der Coin in den Tests war x wie einig die Charts sind
                chance = chance * (1.0 if einig >= 0.999 else 0.6)
                risiko = RISIKO_MIN * (RISIKO_PRO_TRADE / RISIKO_MIN) ** chance      # 0,1 % … 10 % Risiko
                einsatz = lernen.einsatz_berechnen(depotwert, preis, abstand, 1.0, rueck_depot, dict(cfg, risiko=risiko))
                if c.get("probe"):
                    einsatz = MIN_EINSATZ                  # Probier-Modus: nur 100 €
                einsatz = min(max(einsatz, MIN_EINSATZ), c["cash"], depotwert * MAX_ANTEIL - im_coin(c, preis))
                if einsatz < MIN_EINSATZ:
                    einsatz = 0.0
            else:
                rueck = 1 - wert_jetzt / c["hoch"] if c["hoch"] > 0 else 0.0
                einsatz = lernen.einsatz_berechnen(c["cash"], preis, abstand, einig, rueck, cfg)
        if einsatz >= 1:
            guthaben = depotwert if kasse_modus else c["cash"]
            einsatz = eroeffnen(c, ziel, preis, zeit, abstand, einsatz)
            trade(name, ziel.capitalize() + " eröffnet", c["pos"]["einstieg"], einsatz)
            pfeil = "🟢" if ziel == "LONG" else "🔴"
            stop_text = f", Stop {euro(c['pos']['stop'])}" if c["pos"].get("stop") else ""
            meldungen.append(f"{pfeil} {name} {ziel} {HEBEL}x mit {euro(einsatz)} ({round(einsatz / guthaben * 100)} % vom "
                             f"{'Depot' if kasse_modus else 'Guthaben'}"
                             f"{(', 🧪 zum Ausprobieren' if c.get('probe') else ', 🔥 Vollgas' if c.get('vollgas') else ', Chance ' + chance_text(chance)) if kasse_modus else ''}) "
                             f"bei {euro(preis)}{stop_text}")

        for alt in ("ema_schnell", "ema_langsam"):
            c.pop(alt, None)
        if news and news["coins"].get(name):
            c["news"] = news["coins"][name]
        c.update({"preis": preis, "trends": trends, "stimmen": auf, "chance": round(chance, 2),
                  "signal": "KAUFEN" if auf > ab else "VERKAUFEN",
                  "pleite": c["cash"] <= 1 and not c["pos"] and not c.get("invest") and not kasse_modus})
        if kasse_modus:                                 # Rest zurück in die gemeinsame Kasse
            depot["kasse"], c["cash"] = c["cash"], 0.0

    # Gesamtwert und Vergleich "einfach nur halten"
    buche_umsatz(depot, ts)
    wert, halten = depot_werte(depot, preise)

    depot["verlauf"].append({"zeit": zeit.isoformat(), "wert": round(wert, 2), "halten": round(halten, 2)})
    depot["verlauf"] = depot["verlauf"][-3500:]     # ca. 5 Wochen alle 15 Minuten
    depot["trades"] = depot["trades"][-300:]
    depot.update({"wert": round(wert, 2), "halten": round(halten, 2), "letzter_lauf": zeit.isoformat(),
                  "hebel": HEBEL, "short": SHORT_ERLAUBT, "restmarge": RESTMARGE,
                  "zeitrahmen": list(SIGNALE), "einstieg_stimmen": einstieg,
                  "stop_loss": STOP_LOSS, "stop_atr": stop_faktor, "stil_lernen": STIL_LERNEN,
                  "risiko": RISIKO_PRO_TRADE, "sparquote": SPARQUOTE, "wissen": wissen_tage,
                  "max_anteil": MAX_ANTEIL, "min_einsatz": MIN_EINSATZ, "risiko_min": RISIKO_MIN,
                  "regel": aktiv.get("regel") or {}, "regel_text": lernen.regel_text(aktiv.get("regel")),
                  "probe_bis": PROBE_BIS if probe_aktiv else None,
                  "stimmung": ({"wert": stimmung["wert"], "text": stimmung["text"], "ts": stimmung["ts"],
                                "verlauf": [[t, stimmung["reihe"][t]] for t in sorted(stimmung["reihe"])[-30:]]}
                               if stimmung else None),
                  "news": ({"markt": news["markt"], "tage": news["tage"], "min_tage": lernen.NEWS_MIN_TAGE,
                            "anzahl": news["anzahl"], "fehler": news["fehler"]} if news else None),
                  "gespart": round(sum(c.get("gespart", 0.0) for c in depot["coins"].values()), 2)})

    plus = wert - depot["start_kapital"]
    if meldungen:
        push("LIQUIDATION!" if alarm else "Spielgeld-Bot hat gehandelt",
             "\n".join(meldungen) + f"\nDepot jetzt: {euro(wert)}", tags="boom" if alarm else "chart_with_upwards_trend")

    heute = zeit.strftime("%Y-%m-%d")
    if zeit.hour >= TAGESBILANZ_UM_UTC and depot.get("letzte_tagesbilanz") != heute:
        push("Tagesbilanz Spielgeld-Bot",
             f"Depot: {euro(wert)} ({'+' if plus >= 0 else ''}{euro(plus)})"
             + (f"\nSpartopf: {euro(depot['gespart'])}" if depot.get("gespart") else ""), tags="bar_chart")
        depot["letzte_tagesbilanz"] = heute

    os.makedirs(os.path.dirname(DATEI), exist_ok=True)
    with open(DATEI, "w", encoding="utf-8") as f:
        json.dump(depot, f, ensure_ascii=False, separators=(",", ":"))
    # Zusätzlich als data.js, damit die Anzeige auch direkt vom Mac (ohne Server) lädt
    with open(DATEI[:-5] + ".js", "w", encoding="utf-8") as f:
        f.write("window.BOT_DATA = " + json.dumps(depot, ensure_ascii=False) + ";")

    print(f"Fertig. Depotwert {euro(wert)}, Halten {euro(halten)}, Meldungen: {len(meldungen)}")


if __name__ == "__main__":
    main()
