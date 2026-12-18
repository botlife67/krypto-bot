"""
Top-Trader kopieren (Spielgeld)
===============================
Zweites, eigenes Spielgeld-Depot mit 1.000 €. Statt eigener Signale schaut es,
was die erfolgreichsten Trader der Börse Hyperliquid gerade machen. Dort sind
alle Positionen öffentlich einsehbar.

  1. Einmal am Tag: Rangliste laden und die 20 Trader mit dem höchsten Gewinn im
     letzten Monat auswählen (Konto über 100.000 $, Gewinn in Woche, Monat und
     insgesamt positiv).
  2. Bei jedem Lauf: ihre aktuellen Positionen in BTC, ETH und XRP abfragen.
  3. Halten mindestens 4 von ihnen den Coin und sind 2/3 davon auf derselben
     Seite, geht der Bot mit (LONG oder SHORT, gleicher Hebel wie der eigene Bot).
     Wechselt die Mehrheit die Seite, steigt er aus.
Gebühren, Haltekosten und Liquidation funktionieren genau wie beim eigenen Bot.
"""

import json
import os
import urllib.request

import bot

bot.HEBEL = 2   # der Top-Trader-Bot bleibt bei 2x Hebel, egal welcher Modus beim eigenen Bot läuft

ANZAHL_TRADER = 20
MIN_KONTO = 100_000          # Dollar
MIN_HALTER = 4               # so viele Top-Trader müssen den Coin halten
MIN_EINIGKEIT = 2 / 3        # so viele davon müssen auf derselben Seite sein
LISTE_ALLE_STUNDEN = 24
DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "kopie.json")
HL_INFO = "https://api.hyperliquid.xyz/info"
HL_RANGLISTE = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"


def hole_json(url, daten=None):
    req = urllib.request.Request(url, data=None if daten is None else json.dumps(daten).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "spielgeld-bot"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def leistung(zeile, fenster):
    for name, w in zeile.get("windowPerformances", []):
        if name == fenster:
            return float(w["pnl"]), float(w["roi"]), float(w["vlm"])
    return 0.0, 0.0, 0.0


def waehle_trader():
    zeilen = hole_json(HL_RANGLISTE)
    zeilen = zeilen.get("leaderboardRows", zeilen) if isinstance(zeilen, dict) else zeilen
    gut = []
    for z in zeilen:
        try:
            konto = float(z["accountValue"])
            monat, woche, alle = leistung(z, "month"), leistung(z, "week"), leistung(z, "allTime")
        except (KeyError, ValueError, TypeError):
            continue
        if konto >= MIN_KONTO and monat[0] > 0 and woche[0] > 0 and alle[0] > 0 and monat[2] > 1e6:
            gut.append({"adresse": z["ethAddress"], "name": z.get("displayName"), "konto": round(konto),
                        "monat_gewinn": round(monat[0]), "monat_roi": round(monat[1], 4),
                        "woche_gewinn": round(woche[0])})
    gut.sort(key=lambda t: -t["monat_gewinn"])
    return gut[:ANZAHL_TRADER]


def positionen(adresse):
    stand = hole_json(HL_INFO, {"type": "clearinghouseState", "user": adresse})
    out = {}
    for eintrag in stand.get("assetPositions", []):
        p = eintrag.get("position", {})
        groesse = float(p.get("szi") or 0)
        name = p.get("coin", "")
        if name[:1] == "k" and name[1:].isupper():
            name = name[1:]   # Hyperliquid schreibt kleine Coins als kPEPE, kSHIB ...
        if groesse:
            out[name] = {"r": "LONG" if groesse > 0 else "SHORT",
                              "wert": round(float(p.get("positionValue") or 0)),
                              "hebel": (p.get("leverage") or {}).get("value")}
    return out


def lade_depot(preise):
    return bot.lade_depot(preise, DATEI)


def main():
    zeit = bot.jetzt()
    ts = int(zeit.timestamp())
    kerzen = {n: bot.hole_kerzen(p, 15) for n, p in bot.COINS.items()}
    preise = {n: k[-1]["c"] for n, k in kerzen.items()}
    depot = lade_depot(preise)
    bot.setze_gebuehr(depot, ts)          # gleiche ehrliche Kraken-Kosten wie der eigene Bot
    meldungen, alarm = [], False

    # 1. Top-Trader auswählen (einmal am Tag)
    if not depot.get("trader") or ts - depot.get("liste_ts", 0) >= LISTE_ALLE_STUNDEN * 3600:
        try:
            depot["trader"] = waehle_trader()
            depot["liste_ts"], depot["liste_zeit"] = ts, zeit.isoformat()
            print("Rangliste geladen:", len(depot["trader"]), "Trader")
        except Exception as e:
            print("Rangliste nicht erreichbar:", e)

    # 2. Ihre Positionen abfragen
    stimmen = {n: {"long": 0, "short": 0} for n in bot.COINS}
    markt_konsens = {}
    erreicht = 0
    for t in depot.get("trader", []):
        try:
            alle_pos = positionen(t["adresse"])
            erreicht += 1
        except Exception as e:
            print("Positionen nicht abrufbar:", t["adresse"][:10], e)
            continue
        t["pos"] = {n: p for n, p in alle_pos.items() if n in bot.COINS}
        for n, p in alle_pos.items():
            seite = "long" if p["r"] == "LONG" else "short"
            markt_konsens.setdefault(n, {"long": 0, "short": 0})[seite] += 1
            if n in stimmen:
                stimmen[n][seite] += 1
    if erreicht:
        depot["markt_konsens"] = markt_konsens
    depot["status"] = "ok" if erreicht else "Hyperliquid nicht erreichbar"

    def trade(name, art, preis, betrag, ergebnis=None, hebel=None):
        t = {"zeit": zeit.isoformat(), "coin": name, "art": art, "preis": preis,
             "betrag": round(betrag, 2), "hebel": hebel or bot.HEBEL}
        if ergebnis is not None:
            t["ergebnis"] = round(ergebnis, 2)
        depot["trades"].append(t)

    bot.raeume_auf(depot, trade, meldungen)

    # 3. Handeln (gleiche Regeln wie der eigene Bot)
    for name, k in kerzen.items():
        c, preis, pos = depot["coins"][name], preise[name], depot["coins"][name]["pos"]
        if pos:
            stunden = max(0.0, (ts - pos["geprueft"]) / 3600)
            if pos["hebel"] > 1 or pos["richtung"] == "SHORT":
                pos["marge"] -= pos["menge"] * pos["einstieg"] * bot.HALTEKOSTEN_PRO_STUNDE * stunden
            if pos["liq"]:
                seit = pos["geprueft"] // 900 * 900
                zeitraum = [x for x in k if x["t"] >= seit] or k[-1:]
                getroffen = (min(x["l"] for x in zeitraum) <= pos["liq"]) if pos["richtung"] == "LONG" \
                    else (max(x["h"] for x in zeitraum) >= pos["liq"])
                if getroffen or pos["marge"] <= pos["einsatz"] * bot.RESTMARGE:
                    rest = bot.liquidieren(c)
                    trade(name, "Liquidation", pos["liq"], rest, rest - pos["einsatz"], pos["hebel"])
                    meldungen.append(f"💥 {name} {pos['richtung']} LIQUIDIERT – von {bot.euro(pos['einsatz'])} bleiben {bot.euro(rest)}")
                    alarm = True
                    pos = None
            if pos:
                pos["geprueft"] = ts

        lang, kurz = stimmen[name]["long"], stimmen[name]["short"]
        halter = lang + kurz
        ziel = None
        if erreicht and halter >= MIN_HALTER:
            if lang / halter >= MIN_EINIGKEIT:
                ziel = "LONG"
            elif kurz / halter >= MIN_EINIGKEIT and bot.SHORT_ERLAUBT:
                ziel = "SHORT"
        gegen = erreicht and pos and ((pos["richtung"] == "LONG" and kurz > lang) or
                                      (pos["richtung"] == "SHORT" and lang > kurz) or halter == 0)
        if gegen:
            erloes, erg = bot.schliessen(c, preis)
            trade(name, pos["richtung"].capitalize() + " geschlossen", preis, erloes, erg, pos["hebel"])
            meldungen.append(f"⚪ {name} {pos['richtung']} geschlossen: {'+' if erg >= 0 else ''}{bot.euro(erg)}")
            pos = None
        if not pos and ziel and c["cash"] > 1:
            einsatz = bot.eroeffnen(c, ziel, preis, zeit)
            trade(name, ziel.capitalize() + " eröffnet", preis, einsatz)
            meldungen.append(f"{'🟢' if ziel == 'LONG' else '🔴'} {name} {ziel} {bot.HEBEL}x wie die Top-Trader "
                             f"({lang} long / {kurz} short)")
        c.update({"preis": preis, "konsens": {"long": lang, "short": kurz},
                  "signal": "KAUFEN" if lang > kurz else "VERKAUFEN", "pleite": c["cash"] <= 1 and not c["pos"]})

    bot.buche_umsatz(depot, ts)
    wert, halten = bot.depot_werte(depot, preise)
    depot["verlauf"].append({"zeit": zeit.isoformat(), "wert": round(wert, 2), "halten": round(halten, 2)})
    depot["verlauf"] = depot["verlauf"][-3500:]
    depot["trades"] = depot["trades"][-300:]
    depot.update({"wert": round(wert, 2), "halten": round(halten, 2), "letzter_lauf": zeit.isoformat(),
                  "hebel": bot.HEBEL, "short": bot.SHORT_ERLAUBT, "modus": "kopie", "gebuehr": bot.GEBUEHR})

    if meldungen:
        bot.push("Top-Trader-Bot: LIQUIDATION!" if alarm else "Top-Trader-Bot hat gehandelt",
                 "\n".join(meldungen) + f"\nDepot jetzt: {bot.euro(wert)}", tags="crown")
    with open(DATEI, "w", encoding="utf-8") as f:
        json.dump(depot, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Kopie fertig. Depot {bot.euro(wert)}, {erreicht} Trader erreicht, Stimmen {stimmen}")


if __name__ == "__main__":
    main()
