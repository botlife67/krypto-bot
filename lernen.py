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

Der Backtest benutzt dieselben Stop-Loss-Regeln wie der echte Bot. Der Bot lernt
also auch, wie weit weg sein Stop sein sollte (gemessen in ATR = typische
Schwankung einer 1-Stunden-Kerze).

Zusätzlich entscheidet er für jeden Coin seinen STIL:
  traden       Long/Short mit Hebel und Stop-Loss
  investieren  Coin kaufen und halten, ohne Hebel
  beides       Hälfte investiert, Hälfte tradet
Bewertet wird Gewinn minus Risiko (halber größter Rückgang zwischendurch). So kann
auch "beides" gewinnen, wenn es fast so viel bringt, aber ruhiger läuft.
"""

# Welche Einstellungen der Bot ausprobiert
EMA_PAARE = [(9, 21), (12, 26), (20, 50), (30, 80)]   # (schneller, langsamer) Durchschnitt
STIMMEN_OPTIONEN = [2, 3]                              # so viele Charts müssen einig sein
MINDEST_VORSPRUNG = 0.005                              # in der Prüfphase mind. 0,5 % besser
STOP_OPTIONEN = [1.5, 2.5, 4.0]                        # Stop-Abstand in ATR (eng, mittel, weit)
ATR_KERZEN = 14                                        # ATR = Durchschnitt der letzten 14 Kerzen
STILE = ["traden", "investieren", "beides"]            # zwischen diesen Stilen wählt der Bot pro Coin
RISIKO_GEWICHT = 0.5                                   # Bewertung = Gewinn - 0,5 x größter Rückgang


def ema_reihe(werte, n):
    k = 2 / (n + 1)
    out, e = [], None
    for w in werte:
        e = w if e is None else w * k + e * (1 - k)
        out.append(e)
    return out


def atr_reihe(kerzen, n=ATR_KERZEN):
    """ATR (Average True Range) für jede abgeschlossene Kerze: wie weit der Kurs
    pro Kerze typischerweise schwankt. Gleiche Reihenfolge wie trend_reihe."""
    out, atr, vorher = [], None, None
    for i, x in enumerate(kerzen[:-1]):
        tr = x["h"] - x["l"] if vorher is None else max(x["h"] - x["l"], abs(x["h"] - vorher), abs(x["l"] - vorher))
        if i < n:
            atr = tr if atr is None else (atr * i + tr) / (i + 1)   # Anfang: einfacher Durchschnitt
        else:
            atr = (atr * (n - 1) + tr) / n                         # danach: gleitend (Wilder)
        out.append(atr)
        vorher = x["c"]
    return out


def stop_kurs(pos, kerze, luecke=True):
    """Prüft eine Kerze gegen den Stop. Getroffen -> Ausführungskurs zurück.
    Sonst wird der Stop nachgezogen, falls der Kurs in die richtige Richtung lief.
    Erst prüfen, dann nachziehen: so wird nie ein Stop ausgelöst, den es zu dem
    Zeitpunkt noch gar nicht gab. luecke=True: öffnet die Kerze schon hinter dem
    Stop (Kurslücke), gibt es nur den Eröffnungskurs."""
    if pos["r"] == "L":
        if kerze["l"] <= pos["stop"]:
            return min(pos["stop"], kerze.get("o", pos["stop"])) if luecke else pos["stop"]
        pos["ext"] = max(pos["ext"], kerze["h"])
        pos["stop"] = max(pos["stop"], pos["ext"] - pos["abst"])
    else:
        if kerze["h"] >= pos["stop"]:
            return max(pos["stop"], kerze.get("o", pos["stop"])) if luecke else pos["stop"]
        pos["ext"] = min(pos["ext"], kerze["l"])
        pos["stop"] = min(pos["stop"], pos["ext"] + pos["abst"])
    return None


def trend_reihe(kerzen, minuten, schnell, langsam):
    """Für jede abgeschlossene Kerze: (Schlusszeit, Aufwärtstrend?)."""
    schluss = [x["c"] for x in kerzen[:-1]]
    a, b = ema_reihe(schluss, schnell), ema_reihe(schluss, langsam)
    sek = minuten * 60
    return [(kerzen[i]["t"] + sek, a[i] > b[i]) for i in range(len(schluss))]


def backtest(alle, zeitrahmen, schnell, langsam, einstieg, von, bis, cfg, stop=None, kurve=None):
    """Spielt die Regeln des Bots für einen Coin zwischen 'von' und 'bis' durch.
    Startkapital 1.0 – zurück kommt das Endkapital (1.05 = +5 %).
    stop = Stop-Abstand in ATR (None = ohne Stop-Loss).
    kurve = Liste, in die der Depotwert nach jeder Kerze geschrieben wird (Zeit, Wert)."""
    kurz = min(zeitrahmen, key=zeitrahmen.get)
    sek_kurz = zeitrahmen[kurz] * 60
    reihen = {tf: trend_reihe(alle[tf], m, schnell, langsam) for tf, m in zeitrahmen.items()}
    stop_tf = cfg.get("stop_chart", "1h") if cfg.get("stop_chart", "1h") in zeitrahmen else kurz
    atr = atr_reihe(alle[stop_tf]) if stop else None
    sperre = None   # nach einem Stop: erst wieder rein, wenn das Signal einmal weg war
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
            if pos.get("stop") is not None:
                fill = stop_kurs(pos, k)
                hinter_liq = fill is not None and pos["liq"] and (
                    (pos["r"] == "L" and fill <= pos["liq"]) or (pos["r"] == "S" and fill >= pos["liq"]))
                if fill is not None and not hinter_liq:
                    diff = fill - pos["ein"] if pos["r"] == "L" else pos["ein"] - fill
                    cash = max(0.0, pos["marge"] + pos["menge"] * diff - pos["menge"] * fill * gebuehr)
                    sperre, pos = pos["r"], None
            if pos:
                getroffen = pos["liq"] and ((pos["r"] == "L" and k["l"] <= pos["liq"]) or
                                            (pos["r"] == "S" and k["h"] >= pos["liq"]))
                if getroffen or pos["marge"] <= pos["einsatz"] * cfg["restmarge"]:
                    cash, pos = 0.0, None
                    continue

        auf = sum(reihen[tf][zeiger[tf]][1] for tf in reihen)
        ab = anzahl - auf
        ziel = "L" if auf >= einstieg else ("S" if ab >= einstieg and cfg["short"] else None)
        if sperre and ziel != sperre:
            sperre = None
        if pos and ((pos["r"] == "L" and ab >= mehrheit) or (pos["r"] == "S" and auf >= mehrheit)):
            diff = preis - pos["ein"] if pos["r"] == "L" else pos["ein"] - preis
            cash = max(0.0, pos["marge"] + pos["menge"] * diff - pos["menge"] * preis * gebuehr)
            pos = None
        if not pos and cash > 1e-6 and ziel and ziel != sperre:
            groesse = cash * hebel
            marge = cash - groesse * gebuehr
            menge = groesse / preis
            liq = None
            if hebel > 1 or ziel == "S":
                abstand = (1 - cfg["restmarge"]) * marge / menge
                liq = preis - abstand if ziel == "L" else preis + abstand
            pos = {"r": ziel, "ein": preis, "menge": menge, "marge": marge, "einsatz": cash, "liq": liq}
            if stop:
                abst = stop * atr[zeiger[stop_tf]]
                pos.update({"abst": abst, "ext": preis, "stop": preis - abst if ziel == "L" else preis + abst})
            cash = 0.0
        if kurve is not None:
            wert = cash
            if pos:
                diff = preis - pos["ein"] if pos["r"] == "L" else pos["ein"] - preis
                wert += max(0.0, pos["marge"] + pos["menge"] * diff)
            kurve.append((jetzt, wert))

    if pos and letzter:
        diff = letzter - pos["ein"] if pos["r"] == "L" else pos["ein"] - letzter
        cash = max(0.0, pos["marge"] + pos["menge"] * diff - pos["menge"] * letzter * gebuehr)
    return cash


def invest_test(alle, zeitrahmen, von, bis, cfg, kurve=None):
    """Kaufen und halten zwischen 'von' und 'bis', ohne Hebel. Startkapital 1.0."""
    kurz = min(zeitrahmen, key=zeitrahmen.get)
    sek = zeitrahmen[kurz] * 60
    g = cfg["gebuehr"]
    erster = letzter = None
    for k in alle[kurz][:-1]:
        jetzt = k["t"] + sek
        if jetzt <= von or jetzt > bis:
            continue
        if erster is None:
            erster = k["c"]
        letzter = k["c"]
        if kurve is not None:
            kurve.append((jetzt, (1 - g) * letzter / erster))
    return (1 - g) * letzter / erster * (1 - g) if erster else 1.0


def rueckgang(kurve):
    """Größter Rückgang vom Höchststand (0.1 = -10 %)."""
    spitze, dd = None, 0.0
    for _, w in kurve:
        spitze = w if spitze is None else max(spitze, w)
        if spitze > 0:
            dd = max(dd, (spitze - w) / spitze)
    return dd


def stil_test(alle, zeitrahmen, p, von, bis, cfg):
    """Alle drei Stile für einen Coin: Endwert, größter Rückgang und Bewertung."""
    k_t, k_i = [], []
    t = backtest(alle, zeitrahmen, p["schnell"], p["langsam"], p["einstieg"], von, bis, cfg, p.get("stop"), k_t)
    i = invest_test(alle, zeitrahmen, von, bis, cfg, k_i)
    inv = dict(k_i)
    k_b = [(z, (w + inv[z]) / 2) for z, w in k_t if z in inv]
    out = {}
    for stil, ende, kurve in (("traden", t, k_t), ("investieren", i, k_i), ("beides", (t + i) / 2, k_b)):
        dd = rueckgang(kurve)
        out[stil] = {"ende": round(ende, 5), "dd": round(dd, 4), "note": round(ende - 1 - RISIKO_GEWICHT * dd, 5)}
    return out


def lerne_stile(kerzen, zeitrahmen, p, cfg, stile, start, mitte, ende):
    """Sucht für jeden Coin den passenden Stil. Gewechselt wird nur, wenn der neue Stil
    in der Lernphase vorne lag UND in der Prüfphase klar besser war als der alte."""
    ergebnis = {}
    for name, k in kerzen.items():
        lern = stil_test(k, zeitrahmen, p, start, mitte, cfg)
        pruef = stil_test(k, zeitrahmen, p, mitte, ende, cfg)
        alt = (stile or {}).get(name, "traden")
        bester = max(STILE, key=lambda s: lern[s]["note"])
        wechsel = bester != alt and pruef[bester]["note"] > pruef[alt]["note"] + MINDEST_VORSPRUNG
        ergebnis[name] = {"stil": bester if wechsel else alt, "vorher": alt, "wechsel": wechsel,
                          "werte": {s: {"lern": lern[s], "pruef": pruef[s]} for s in STILE}}
    return ergebnis


def lerne(kerzen, zeitrahmen, aktiv, cfg, stile=None):
    """kerzen: {coin: {zeitrahmen: [kerzen]}}. Gibt das Lernergebnis zurück."""
    kurz = min(zeitrahmen, key=zeitrahmen.get)
    sek = zeitrahmen[kurz] * 60
    zeiten = [x["t"] + sek for x in next(iter(kerzen.values()))[kurz][:-1]]
    aufwaermen = 3 * max(l for _, l in EMA_PAARE)
    start, ende = zeiten[min(aufwaermen, len(zeiten) // 2)], zeiten[-1]
    mitte = start + (ende - start) // 2

    def teste(s, l, e, st):
        lern = sum(backtest(k, zeitrahmen, s, l, e, start, mitte, cfg, st) for k in kerzen.values()) / len(kerzen)
        pruef = sum(backtest(k, zeitrahmen, s, l, e, mitte, ende, cfg, st) for k in kerzen.values()) / len(kerzen)
        return {"schnell": s, "langsam": l, "einstieg": e, "stop": st, "lern": round(lern, 5), "pruef": round(pruef, 5)}

    stops = STOP_OPTIONEN if cfg.get("stop_loss") else [None]
    tabelle = [teste(s, l, e, st) for s, l in EMA_PAARE for e in STIMMEN_OPTIONEN for st in stops]
    schluessel = lambda t: (t["schnell"], t["langsam"], t["einstieg"], t.get("stop"))
    gleich = lambda a, b: schluessel(a) == schluessel(b)
    aktuell = next((t for t in tabelle if gleich(t, aktiv)), None) or \
        teste(aktiv["schnell"], aktiv["langsam"], aktiv["einstieg"], aktiv.get("stop"))
    bester = max(tabelle, key=lambda t: t["lern"])
    wechsel = not gleich(bester, aktuell) and bester["pruef"] > aktuell["pruef"] + MINDEST_VORSPRUNG
    neu = bester if wechsel else aktuell
    stil_erg = lerne_stile(kerzen, zeitrahmen, neu, cfg, stile, start, mitte, ende)
    return {
        "stile": stil_erg,
        "aktiv": {"schnell": neu["schnell"], "langsam": neu["langsam"], "einstieg": neu["einstieg"], "stop": neu["stop"]},
        "wechsel": wechsel, "bester": bester, "vorher": aktuell,
        "tabelle": sorted(tabelle, key=lambda t: -t["lern"]),
        "lern_tage": round((mitte - start) / 86400, 1), "pruef_tage": round((ende - mitte) / 86400, 1),
    }
