"""
Zusatz-Wissen aus dem Internet: Markt-Stimmung und Nachrichten
==============================================================
1. Markt-Stimmung = "Fear & Greed Index" (0 = extreme Angst, 100 = extreme Gier),
   einmal am Tag von alternative.me – mit Verlauf seit 2018, damit der Bot testen kann, ob sie hilft.
2. Nachrichten = Schlagzeilen von CoinDesk, Cointelegraph und Decrypt (RSS).
   Jede Schlagzeile wird den Coins zugeordnet und einfach bewertet (gute / schlechte Wörter).
   Pro Tag wird gespeichert, wie die Nachrichten zu jedem Coin waren – nach 30 Tagen
   kann der Bot testen, ob es was bringt, darauf zu hören.

Der Bot nutzt beides NUR, wenn es in seinen eigenen Tests (Lern- UND Prüfphase) besser war.
"""

import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

STIMMUNG_URL = "https://api.alternative.me/fng/?limit=0&format=json"
FEEDS = {
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "Cointelegraph": "https://cointelegraph.com/rss",
    "Decrypt": "https://decrypt.co/feed",
}
NEWS_ALLE_MINUTEN = 60            # Schlagzeilen höchstens einmal pro Stunde holen
STIMMUNG_ALLE_STUNDEN = 6
SCHLAGZEILEN_TAGE = 3             # so lange bleiben Schlagzeilen in der App
ARCHIV_TAGE = 400

STIMMUNG_TEXT = {"Extreme Fear": "Extreme Angst", "Fear": "Angst", "Neutral": "Neutral",
                 "Greed": "Gier", "Extreme Greed": "Extreme Gier"}

# Zusätzliche Namen, unter denen Coins in Schlagzeilen auftauchen
WEITERE_NAMEN = {"BTC": ["bitcoin", "btc"], "ETH": ["ethereum", "ether", "eth"], "XRP": ["xrp", "ripple"],
                 "SOL": ["solana", "sol"], "LINK": ["chainlink"], "HYPE": ["hyperliquid", "hype"],
                 "DOGE": ["dogecoin", "doge"], "ADA": ["cardano", "ada"], "DOT": ["polkadot"],
                 "AVAX": ["avalanche", "avax"], "LTC": ["litecoin", "ltc"], "BNB": ["bnb", "binance coin"],
                 "TRX": ["tron", "trx"], "SUI": ["sui"], "PEPE": ["pepe"], "SHIB": ["shiba inu", "shib"]}
NUR_GROSS = {"sol", "link", "hype", "ada", "sui", "dot", "trx", "pepe"}   # nur als Kürzel in GROSSBUCHSTABEN zählen

GUT = ["surge", "surges", "surged", "soar", "soars", "soared", "rally", "rallies", "rallied", "jump", "jumps",
       "jumped", "gain", "gains", "gained", "tops", "record high", "all-time high", "ath", "bull", "bullish",
       "rise", "rises", "rising", "rose", "climb", "climbs", "climbed", "approval", "approves", "approved",
       "inflow", "inflows", "adoption", "adopts", "upgrade", "partnership", "breakout", "rebound", "rebounds",
       "recovers", "recovery", "beats", "buys", "buying", "accumulate", "accumulates", "outperform",
       "outperforms", "boost", "boosts", "optimism", "milestone", "higher", "green", "wins", "pulls off worst"]
SCHLECHT = ["plunge", "plunges", "plunged", "crash", "crashes", "crashed", "drop", "drops", "dropped", "fall",
            "falls", "fell", "slide", "slides", "slump", "slumps", "tumble", "tumbles", "tumbled", "sink",
            "sinks", "bear", "bearish", "hack", "hacked", "hacker", "exploit", "exploited", "lawsuit", "sues",
            "sued", "ban", "bans", "banned", "fraud", "outflow", "outflows", "selloff", "sell-off", "dump",
            "dumps", "fear", "fears", "lows", "warning", "warns", "delist", "delisting", "scrutiny", "sanction",
            "sanctions", "crackdown", "losses", "loses", "decline", "declines", "slips", "slipped", "worst",
            "convicted", "liquidated", "headwind", "pain", "downgrade", "downgraded", "weak", "weakness",
            "lower", "stolen", "attack", "probe", "charges", "penalty", "fine", "fined", "collapse", "panic"]


def _holen(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (spielgeld-bot; RSS-Leser)",
                                               "Accept": "application/rss+xml, application/xml, application/json, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _lesen(pfad, standard):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return standard


def _schreiben(pfad, daten):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, separators=(",", ":"))


def tag_von(ts):
    return int(ts) // 86400 * 86400


# ---------------------------------------------------------------- Markt-Stimmung
def stimmung_laden(ordner, ts, testdaten=False):
    """Fear & Greed mit ganzem Verlauf. Gibt {"reihe": {tag_ts: wert}, "wert", "text", "ts"} zurück."""
    pfad = os.path.join(ordner, "archiv", "stimmung.json")
    alt = _lesen(pfad, {})
    if not testdaten and ts - alt.get("geholt", 0) >= STIMMUNG_ALLE_STUNDEN * 3600:
        try:
            daten = json.loads(_holen(STIMMUNG_URL))["data"]
            reihe = {str(tag_von(int(x["timestamp"]))): int(x["value"]) for x in daten}
            neu = max(daten, key=lambda x: int(x["timestamp"]))
            alt = {"geholt": ts, "reihe": reihe, "wert": int(neu["value"]),
                   "text": STIMMUNG_TEXT.get(neu["value_classification"], neu["value_classification"]),
                   "ts": tag_von(int(neu["timestamp"]))}
            _schreiben(pfad, alt)
        except Exception as e:
            print("Markt-Stimmung gerade nicht erreichbar:", e)
    if not alt.get("reihe"):
        return None
    return {"reihe": {int(k): v for k, v in alt["reihe"].items()}, "wert": alt["wert"], "text": alt["text"],
            "ts": alt["ts"]}


def stimmung_text(wert):
    if wert is None:
        return "?"
    return ("Extreme Angst" if wert <= 24 else "Angst" if wert <= 45 else "Neutral" if wert <= 54
            else "Gier" if wert <= 74 else "Extreme Gier")


# ---------------------------------------------------------------- Nachrichten
def _muster(coins, namen):
    """Pro Coin ein Suchmuster aus Kürzel und Namen."""
    out = {}
    for sym in coins:
        woerter = set(WEITERE_NAMEN.get(sym, [])) | {sym.lower()}
        if namen.get(sym):
            woerter.add(namen[sym].lower())
        klein = [w for w in woerter if w not in NUR_GROSS and len(w) >= 3]
        gross = [w.upper() for w in woerter if w in NUR_GROSS or len(w) < 3]
        teile = []
        if klein:
            teile.append(re.compile(r"(?<![a-z0-9])(" + "|".join(map(re.escape, sorted(klein, key=len, reverse=True)))
                                    + r")(?![a-z0-9])", re.I))
        if gross:
            teile.append(re.compile(r"(?<![A-Za-z0-9])(" + "|".join(map(re.escape, gross)) + r")(?![A-Za-z0-9])"))
        out[sym] = teile
    return out


_GUT = re.compile(r"(?<![a-z])(" + "|".join(map(re.escape, sorted(GUT, key=len, reverse=True))) + r")(?![a-z])", re.I)
_SCHLECHT = re.compile(r"(?<![a-z])(" + "|".join(map(re.escape, sorted(SCHLECHT, key=len, reverse=True)))
                       + r")(?![a-z])", re.I)


def bewerten(text):
    """+1 = eher gute Nachricht, -1 = eher schlechte, 0 = neutral. Ganz einfach über Wörter."""
    g, s = len(_GUT.findall(text)), len(_SCHLECHT.findall(text))
    if re.search(r"shorts?\b", text, re.I) and re.search(r"wipe|liquidat|squeez", text, re.I):
        g, s = g + 1, max(0, s - 1)        # Shorts werden ausgelöscht = Kurs steigt
    return (g > s) - (s > g)


def lies_feed(quelle, roh):
    """RSS-Text -> Liste von {titel, link, ts, quelle}."""
    out = []
    wurzel = ElementTree.fromstring(roh)
    for item in wurzel.iter("item"):
        titel = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        datum = item.findtext("pubDate") or ""
        try:
            ts = int(parsedate_to_datetime(datum).timestamp())
        except Exception:
            continue
        beschreibung = re.sub(r"<[^>]+>", " ", item.findtext("description") or "")
        if titel and link:
            out.append({"titel": titel[:200], "link": link, "ts": ts, "quelle": quelle, "_text": beschreibung[:400]})
    return out


def news_laden(ordner, ts, coins, namen, testdaten=False):
    """Holt neue Schlagzeilen (höchstens 1x pro Stunde), ordnet sie den Coins zu und archiviert pro Tag.
    Gibt {"coins": {sym: {"score", "anzahl"}}, "markt": {...}, "tage": n, "tage_reihe": {sym: {tag: score}}} zurück."""
    pfad = os.path.join(ordner, "news.json")
    a_pfad = os.path.join(ordner, "archiv", "news_tage.json")
    akt = _lesen(pfad, {"geholt": 0, "schlagzeilen": []})
    archiv = _lesen(a_pfad, {"tage": {}, "gesehen": []})
    muster = _muster(coins, namen)
    if not testdaten and ts - akt.get("geholt", 0) >= NEWS_ALLE_MINUTEN * 60:
        gesehen = set(archiv.get("gesehen", []))
        neue, fehler = [], []
        for quelle, url in FEEDS.items():
            try:
                neue += lies_feed(quelle, _holen(url))
            except Exception as e:
                fehler.append(quelle)
                print("Nachrichten von", quelle, "gerade nicht lesbar:", e)
        for n in neue:
            if n["link"] in gesehen or n["ts"] > ts + 3600:
                continue
            gesehen.add(n["link"])
            text = n["titel"] + " " + n.pop("_text", "")
            n["coins"] = [sym for sym, teile in muster.items() if any(m.search(text) for m in teile)]
            n["wert"] = bewerten(n["titel"]) or bewerten(text)
            akt["schlagzeilen"].append(n)
            tag = archiv["tage"].setdefault(str(tag_von(n["ts"])), {})
            for sym in n["coins"] + ["_markt"]:
                s = tag.setdefault(sym, [0, 0])
                s[0], s[1] = s[0] + n["wert"], s[1] + 1
        for n in akt["schlagzeilen"]:
            n.pop("_text", None)
        grenze = ts - SCHLAGZEILEN_TAGE * 86400
        akt["schlagzeilen"] = sorted((n for n in akt["schlagzeilen"] if n["ts"] >= grenze),
                                     key=lambda n: -n["ts"])[:150]
        akt.update({"geholt": ts, "fehler": fehler, "quellen": list(FEEDS)})
        alt_grenze = ts - ARCHIV_TAGE * 86400
        archiv["tage"] = {k: v for k, v in archiv["tage"].items() if int(k) >= alt_grenze}
        archiv["gesehen"] = list(gesehen)[-3000:]
        archiv.setdefault("seit", ts)
        _schreiben(a_pfad, archiv)
    # Zusammenfassung der letzten 24 Stunden (das nutzt der Bot live)
    seit = ts - 86400
    zusammen = {}
    for sym in list(coins) + ["_markt"]:
        liste = [n for n in akt["schlagzeilen"] if n["ts"] >= seit and (sym == "_markt" or sym in n.get("coins", []))]
        summe = sum(n["wert"] for n in liste)
        zusammen[sym] = {"score": round(summe / len(liste), 2) if liste else 0.0, "anzahl": len(liste),
                         "gut": sum(1 for n in liste if n["wert"] > 0), "schlecht": sum(1 for n in liste if n["wert"] < 0)}
    akt["zusammen"] = zusammen
    tage_liste = sorted(int(k) for k in archiv["tage"])
    tage = round((ts - archiv.get("seit", ts)) / 86400, 1) if archiv.get("seit") else 0.0
    akt["tage"] = tage
    _schreiben(pfad, akt)
    # Für das Lernen: Stimmung jedes Tages gilt erst am NÄCHSTEN Tag (keine Nachrichten aus der Zukunft)
    reihe = {}
    for sym in coins:
        r = {}
        for t in tage_liste:
            s = archiv["tage"][str(t)].get(sym)
            if s and s[1]:
                r[t + 86400] = s[0] / s[1]
        reihe[sym] = r
    return {"coins": {s: zusammen[s] for s in coins}, "markt": zusammen["_markt"], "tage": tage,
            "tage_reihe": reihe, "anzahl": len(akt["schlagzeilen"]), "fehler": akt.get("fehler", [])}
