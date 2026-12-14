"""
Selbst-Lernen des Spielgeld-Bots
================================
Einmal am Tag spielt der Bot verschiedene Einstellungen an den echten Kursen
der letzten Tage durch ("Backtest"):

  1. LERNPHASE: Welche Einstellung hätte in der ersten Hälfte am meisten verdient?
  2. PRÜFPHASE: Ist diese Einstellung auch in der zweiten Hälfte besser als die
     aktuelle? Diese Tage hat sie beim Aussuchen nicht "gesehen".

Nur wenn beides stimmt, wechselt der Bot. So passt er sich dem Markt an, ohne
sich auf Zufälle aus der Vergangenheit einzuschießen.
"""

# Welche Einstellungen der Bot ausprobiert
EMA_PAARE = [(9, 21), (12, 26), (20, 50), (30, 80)]   # (schneller, langsamer) Durchschnitt
STIMMEN_OPTIONEN = [2, 3]                              # so viele Charts müssen einig sein
MINDEST_VORSPRUNG = 0.005                              # in der Prüfphase mind. 0,5 % besser


def ema_reihe(werte, n):
    k = 2 / (n + 1)
    out, e = [], None
    for w in werte:
        e = w if e is None else w * k + e * (1 - k)
        out.append(e)
    return out


def trend_reihe(kerzen, minuten, schnell, langsam):
    """Für jede abgeschlossene Kerze: (Schlusszeit, Aufwärtstrend?)."""
    schluss = [x["c"] for x in kerzen[:-1]]
    a, b = ema_reihe(schluss, schnell), ema_reihe(schluss, langsam)
    sek = minuten * 60
    return [(kerzen[i]["t"] + sek, a[i] > b[i]) for i in range(len(schluss))]


def backtest(alle, zeitrahmen, schnell, langsam, einstieg, von, bis, cfg):
    """Spielt die Regeln des Bots für einen Coin zwischen 'von' und 'bis' durch.
    Startkapital 1.0 – zurück kommt das Endkapital (1.05 = +5 %)."""
    kurz = min(zeitrahmen, key=zeitrahmen.get)
    sek_kurz = zeitrahmen[kurz] * 60
    reihen = {tf: trend_reihe(alle[tf], m, schnell, langsam) for tf, m in zeitrahmen.items()}
    zeiger = {tf: -1 for tf in zeitrahmen}
    anzahl = len(zeitrahmen)
    mehrheit = anzahl // 2 + 1
    hebel, gebuehr = cfg["hebel"], cfg["gebuehr"]
    halte = cfg["haltekosten"] * sek_kurz / 3600
    cash, pos, letzter = 1.0, None, None

    for k in alle[kurz][:-1]:
        jetzt = k["t"] + sek_kurz
        for tf, reihe in reihen.items():
            while zeiger[tf] + 1 < len(reihe) and reihe[zeiger[tf] + 1][0] <= jetzt:
                zeiger[tf] += 1
        if jetzt <= von or jetzt > bis:
            continue
        if min(zeiger.values()) < 2 * langsam:
            continue  # noch zu wenig Kerzen für saubere Durchschnitte
        preis = k["c"]
        letzter = preis

        if pos:
            if hebel > 1 or pos["r"] == "S":
                pos["marge"] -= pos["menge"] * pos["ein"] * halte
            getroffen = pos["liq"] and ((pos["r"] == "L" and k["l"] <= pos["liq"]) or
                                        (pos["r"] == "S" and k["h"] >= pos["liq"]))
            if getroffen or pos["marge"] <= pos["einsatz"] * cfg["restmarge"]:
                cash, pos = 0.0, None
                continue

        auf = sum(reihen[tf][zeiger[tf]][1] for tf in reihen)
        ab = anzahl - auf
        if pos and ((pos["r"] == "L" and ab >= mehrheit) or (pos["r"] == "S" and auf >= mehrheit)):
            diff = preis - pos["ein"] if pos["r"] == "L" else pos["ein"] - preis
            cash = max(0.0, pos["marge"] + pos["menge"] * diff - pos["menge"] * preis * gebuehr)
            pos = None
        if not pos and cash > 1e-6:
            ziel = "L" if auf >= einstieg else ("S" if ab >= einstieg and cfg["short"] else None)
            if ziel:
                groesse = cash * hebel
                marge = cash - groesse * gebuehr
                menge = groesse / preis
                liq = None
                if hebel > 1 or ziel == "S":
                    abstand = (1 - cfg["restmarge"]) * marge / menge
                    liq = preis - abstand if ziel == "L" else preis + abstand
                pos = {"r": ziel, "ein": preis, "menge": menge, "marge": marge, "einsatz": cash, "liq": liq}
                cash = 0.0

    if pos and letzter:
        diff = letzter - pos["ein"] if pos["r"] == "L" else pos["ein"] - letzter
        cash = max(0.0, pos["marge"] + pos["menge"] * diff - pos["menge"] * letzter * gebuehr)
    return cash


def lerne(kerzen, zeitrahmen, aktiv, cfg):
    """kerzen: {coin: {zeitrahmen: [kerzen]}}. Gibt das Lernergebnis zurück."""
    kurz = min(zeitrahmen, key=zeitrahmen.get)
    sek = zeitrahmen[kurz] * 60
    zeiten = [x["t"] + sek for x in next(iter(kerzen.values()))[kurz][:-1]]
    aufwaermen = 3 * max(l for _, l in EMA_PAARE)
    start, ende = zeiten[min(aufwaermen, len(zeiten) // 2)], zeiten[-1]
    mitte = start + (ende - start) // 2

    def teste(s, l, e):
        lern = sum(backtest(k, zeitrahmen, s, l, e, start, mitte, cfg) for k in kerzen.values()) / len(kerzen)
        pruef = sum(backtest(k, zeitrahmen, s, l, e, mitte, ende, cfg) for k in kerzen.values()) / len(kerzen)
        return {"schnell": s, "langsam": l, "einstieg": e, "lern": round(lern, 5), "pruef": round(pruef, 5)}

    tabelle = [teste(s, l, e) for s, l in EMA_PAARE for e in STIMMEN_OPTIONEN]
    gleich = lambda a, b: (a["schnell"], a["langsam"], a["einstieg"]) == (b["schnell"], b["langsam"], b["einstieg"])
    aktuell = next((t for t in tabelle if gleich(t, aktiv)), None) or teste(aktiv["schnell"], aktiv["langsam"], aktiv["einstieg"])
    bester = max(tabelle, key=lambda t: t["lern"])
    wechsel = not gleich(bester, aktuell) and bester["pruef"] > aktuell["pruef"] + MINDEST_VORSPRUNG
    neu = bester if wechsel else aktuell
    return {
        "aktiv": {"schnell": neu["schnell"], "langsam": neu["langsam"], "einstieg": neu["einstieg"]},
        "wechsel": wechsel, "bester": bester, "vorher": aktuell,
        "tabelle": sorted(tabelle, key=lambda t: -t["lern"]),
        "lern_tage": round((mitte - start) / 86400, 1), "pruef_tage": round((ende - mitte) / 86400, 1),
    }
