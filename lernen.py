"""
Selbst-Lernen des Spielgeld-Bots
================================
Einmal am Tag spielt der Bot verschiedene Einstellungen an den echten Kursen
seines Gedächtnisses durch ("Backtest") – bis zu 1 Jahr Kursgeschichte:

  1. LERNPHASE: Welche Einstellung hätte in den ersten 3/4 am meisten verdient?
     (bei weniger als 30 Tagen Gedächtnis: in der ersten Hälfte)
  2. PRÜFPHASE: Ist diese Einstellung auch im letzten Viertel besser als die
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
  abwarten     Geld liegt sicher, kein Handel – wenn gerade nichts Gewinn bringt
Bewertet wird Gewinn minus Risiko (halber größter Rückgang zwischendurch). So kann
auch "beides" gewinnen, wenn es fast so viel bringt, aber ruhiger läuft.
"""

# Welche Einstellungen der Bot ausprobiert
EMA_PAARE = [(9, 21), (12, 26), (20, 50), (30, 80)]   # (schneller, langsamer) Durchschnitt
STIMMEN_OPTIONEN = [2, 3]                              # so viele Charts müssen einig sein
MINDEST_VORSPRUNG = 0.005                              # in der Prüfphase mind. 0,5 % besser
STOP_OPTIONEN = [1.5, 2.5, 4.0]                        # Stop-Abstand in ATR (eng, mittel, weit)
ATR_KERZEN = 14                                        # ATR = Durchschnitt der letzten 14 Kerzen
STILE = ["traden", "investieren", "beides", "abwarten"]  # zwischen diesen Stilen wählt der Bot pro Coin
RISIKO_GEWICHT = 0.5                                   # Bewertung = Gewinn - 0,5 x größter Rückgang
ERFAHRUNG_NEU = 0.2                                    # Gedächtnis: neuer Lerntag zählt 20 %, das Bisherige 80 %
ERFAHRUNG_MIN_TAGE = 3                                 # ab so vielen Lerntagen zählt die Erfahrung beim Wechsel mit
NEWS_MIN_TAGE = 30                                     # Nachrichten-Regel erst testen, wenn so viele Tage gesammelt sind
LANGES_WISSEN_TAGE = 30                                # ab so viel Kursgeschichte: 3/4 lernen, 1/4 prüfen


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


def einsatz_berechnen(cash, preis, stop_abst, einig, rueckgang, cfg):
    """Wie viel Geld der Bot in einen Trade steckt (mal mehr, mal weniger):
    - so viel, dass ein Stop-Loss höchstens cfg['risiko'] (z. B. 2 %) vom Guthaben kostet
      -> ruhiger Markt (Stop nah): mehr Einsatz, wilder Markt (Stop weit): weniger
    - sind nicht alle Charts einig: nur 60 % davon
    - liegt der Coin unter seinem Höchststand: Bremse (-10 % -> halb, -20 % -> Viertel)
    Ohne cfg['risiko'] setzt er wie früher alles ein."""
    if not cfg.get("risiko"):
        return cash
    faktor = 1.0 if einig >= 0.999 else 0.6
    if not cfg.get("bremse", True):
        pass
    elif rueckgang > 0.20:
        faktor *= 0.25
    elif rueckgang > 0.10:
        faktor *= 0.5
    stop_rel = stop_abst / preis if stop_abst else 0.05
    kosten = 2 * (cfg["gebuehr"] + cfg.get("slippage", 0.0)) + cfg.get("oeffnung", 0.0)
    groesse = cash * cfg["risiko"] * faktor / (stop_rel + kosten)
    return max(0.0, min(cash, groesse / cfg["hebel"]))


def filter_ziel(ziel, regel, stimmung, news, tag):
    """Zusatz-Wissen: Markt-Stimmung (Fear & Greed 0–100) und Nachrichten-Stimmung des Coins.
    regel = {"stimmung": "kontra" | "mit", "news": "mit"}; ziel = "L"/"S" oder "LONG"/"SHORT"."""
    if not ziel or not regel:
        return ziel
    r = ziel[0]
    v = stimmung.get(tag) if stimmung and regel.get("stimmung") else None
    if v is not None:
        if regel["stimmung"] == "kontra" and ((r == "L" and v >= 75) or (r == "S" and v <= 25)):
            return None          # nicht kaufen, wenn alle gierig sind / nicht shorten, wenn alle Angst haben
        if regel["stimmung"] == "mit" and ((r == "L" and v < 50) or (r == "S" and v >= 50)):
            return None          # nur mit der Stimmung handeln
    n = news.get(tag) if news and regel.get("news") else None
    if n is not None and regel["news"] == "mit" and ((r == "L" and n < 0) or (r == "S" and n > 0)):
        return None              # nicht gegen die Nachrichten des Tages handeln
    return ziel


REGEL_NAMEN = {"": "keine", "stimmung:kontra": "Markt-Stimmung: nicht kaufen bei Gier, nicht shorten bei Angst",
               "stimmung:mit": "Markt-Stimmung: nur mit der Stimmung handeln", "news:mit": "Nachrichten: nicht dagegen handeln"}


def regel_text(regel):
    teile = [REGEL_NAMEN.get(f"{k}:{v}", f"{k}:{v}") for k, v in sorted((regel or {}).items())]
    return " + ".join(teile) if teile else "keine Zusatz-Regel"


def backtest(alle, zeitrahmen, schnell, langsam, einstieg, von, bis, cfg, stop=None, kurve=None):
    """Spielt die Regeln des Bots für einen Coin zwischen 'von' und 'bis' durch.
    Startkapital 1.0 – zurück kommt das Endkapital (1.05 = +5 %), Spartopf eingerechnet.
    stop = Stop-Abstand in ATR (None = ohne Stop-Loss).
    kurve = Liste, in die der Depotwert nach jeder Kerze geschrieben wird (Zeit, Wert)."""
    kurz = min(zeitrahmen, key=zeitrahmen.get)
    sek_kurz = zeitrahmen[kurz] * 60
    reihen = {tf: trend_reihe(alle[tf], m, schnell, langsam) for tf, m in zeitrahmen.items()}
    stop_tf = cfg.get("stop_chart", "1h") if cfg.get("stop_chart", "1h") in zeitrahmen else kurz
    atr = atr_reihe(alle[stop_tf])
    sperre = None   # nach einem Stop: erst wieder rein, wenn das Signal einmal weg war
    zeiger = {tf: -1 for tf in zeitrahmen}
    anzahl = len(zeitrahmen)
    mehrheit = anzahl // 2 + 1
    hebel, gebuehr, spar = cfg["hebel"], cfg["gebuehr"], cfg.get("sparquote") or 0.0
    slip, oeffnung, liq_geb = cfg.get("slippage", 0.0), cfg.get("oeffnung", 0.0), cfg.get("liq_gebuehr", 0.0)
    halte = cfg["haltekosten"] * sek_kurz / 3600
    cash, gespart, pos, letzter, hoch = 1.0, 0.0, None, None, 1.0
    regel, stimmung, news = cfg.get("regel") or {}, cfg.get("stimmung_reihe"), alle.get("_news")
    if alle.get("_aktie"):
        regel = {}                               # Krypto-Stimmung und Krypto-Nachrichten gelten nicht für Aktien

    def wert_pos(p, kurs):
        diff = kurs - p["ein"] if p["r"] == "L" else p["ein"] - kurs
        return max(0.0, p["marge"] + p["menge"] * diff)

    def schliessen(p, kurs):
        nonlocal cash, gespart
        kurs = kurs * (1 - slip) if p["r"] == "L" else kurs * (1 + slip)     # ehrlich: etwas schlechter
        erloes = max(0.0, wert_pos(p, kurs) - p["menge"] * kurs * gebuehr)
        cash += erloes
        if spar and erloes > p["einsatz"]:
            s = (erloes - p["einsatz"]) * spar     # Teil vom Gewinn wandert in den Spartopf
            cash -= s
            gespart += s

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
                    schliessen(pos, fill)
                    sperre, pos = pos["r"], None
            if pos:
                getroffen = pos["liq"] and ((pos["r"] == "L" and k["l"] <= pos["liq"]) or
                                            (pos["r"] == "S" and k["h"] >= pos["liq"]))
                if getroffen or pos["marge"] <= pos["einsatz"] * cfg["restmarge"]:
                    cash += max(0.0, cfg["restmarge"] * pos["marge"] - liq_geb * pos["menge"] * (pos["liq"] or preis))
                    pos = None       # Kraken schließt bei 40 %, minus Liquidationsgebühr
                    continue

        auf = sum(reihen[tf][zeiger[tf]][1] for tf in reihen)
        ab = anzahl - auf
        ziel = "L" if auf >= einstieg else ("S" if ab >= einstieg and cfg["short"] else None)
        if regel:
            ziel = filter_ziel(ziel, regel, stimmung, news, k["t"] // 86400 * 86400)
        if sperre and ziel != sperre:
            sperre = None
        if pos and ((pos["r"] == "L" and ab >= mehrheit) or (pos["r"] == "S" and auf >= mehrheit)):
            schliessen(pos, preis)
            pos = None
        gesamt = cash + gespart + (wert_pos(pos, preis) if pos else 0.0)
        hoch = max(hoch, gesamt)
        if not pos and cash > 1e-6 and ziel and ziel != sperre:
            abst = stop * atr[zeiger[stop_tf]] if stop else None
            einig = (auf if ziel == "L" else ab) / anzahl
            einsatz = einsatz_berechnen(cash, preis, abst, einig, 1 - gesamt / hoch, cfg)
            if einsatz > 1e-6:
                kurs = preis * (1 + slip) if ziel == "L" else preis * (1 - slip)
                groesse = einsatz * hebel
                marge = einsatz - groesse * (gebuehr + (oeffnung if hebel > 1 or ziel == "S" else 0.0))
                menge = groesse / kurs
                liq = None
                if hebel > 1 or ziel == "S":
                    abstand = (1 - cfg["restmarge"]) * marge / menge
                    liq = kurs - abstand if ziel == "L" else kurs + abstand
                pos = {"r": ziel, "ein": kurs, "menge": menge, "marge": marge, "einsatz": einsatz, "liq": liq}
                if abst:
                    pos.update({"abst": abst, "ext": kurs, "stop": kurs - abst if ziel == "L" else kurs + abst})
                cash -= einsatz
        if kurve is not None:
            kurve.append((jetzt, cash + gespart + (wert_pos(pos, preis) if pos else 0.0)))

    if pos and letzter:
        schliessen(pos, letzter)
    return cash + gespart


def invest_test(alle, zeitrahmen, von, bis, cfg, kurve=None):
    """Kaufen und halten zwischen 'von' und 'bis', ohne Hebel. Startkapital 1.0."""
    kurz = min(zeitrahmen, key=zeitrahmen.get)
    sek = zeitrahmen[kurz] * 60
    g = cfg["gebuehr"] + cfg.get("slippage", 0.0)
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
    t = backtest(alle, zeitrahmen, p["schnell"], p["langsam"], p["einstieg"], von, bis,
                 dict(cfg, regel=p.get("regel") or {}), p.get("stop"), k_t)
    i = invest_test(alle, zeitrahmen, von, bis, cfg, k_i)
    inv = dict(k_i)
    k_b = [(z, (w + inv[z]) / 2) for z, w in k_t if z in inv]
    out = {}
    for stil, ende, kurve in (("traden", t, k_t), ("investieren", i, k_i), ("beides", (t + i) / 2, k_b)):
        dd = rueckgang(kurve)
        out[stil] = {"ende": round(ende, 5), "dd": round(dd, 4), "note": round(ende - 1 - RISIKO_GEWICHT * dd, 5)}
    out["abwarten"] = {"ende": 1.0, "dd": 0.0, "note": 0.0}      # Geld liegt einfach da: kein Gewinn, kein Verlust
    return out


def lerne_stile(kerzen, zeitrahmen, p, cfg, stile, start, mitte, ende):
    """Sucht für jeden Coin den passenden Stil. Gewechselt wird nur, wenn der neue Stil
    in der Lernphase vorne lag UND in der Prüfphase klar besser war als der alte.
    Ein Stil, der in der Prüfphase Geld verloren hätte, wird nicht genommen – dann lieber abwarten."""
    ergebnis = {}
    for name, k in kerzen.items():
        lern = stil_test(k, zeitrahmen, p, start, mitte, cfg)
        pruef = stil_test(k, zeitrahmen, p, mitte, ende, cfg)
        alt = (stile or {}).get(name, "traden")
        bester = max(STILE, key=lambda s: lern[s]["note"])
        if "abwarten" in pruef and pruef[bester]["note"] < pruef["abwarten"]["note"]:
            bester = "abwarten"          # hat in der Prüfphase verloren: lieber abwarten
        wechsel = bester != alt and pruef[bester]["note"] > pruef[alt]["note"] + MINDEST_VORSPRUNG
        stil, probe = (bester if wechsel else alt), False
        if cfg.get("probe") and stil == "abwarten":
            # Probier-Modus: statt abwarten den am wenigsten schlechten Stil (beide Phasen) – nur mit kleinem Einsatz
            q = lambda s: min(lern[s]["note"], pruef[s]["note"])
            erlaubt = ("traden", "beides") if cfg.get("nur_hebel") else [s for s in STILE if s != "abwarten"]
            kand = max((s for s in STILE if s in erlaubt), key=q)
            if alt in lern and alt in erlaubt and q(kand) <= q(alt) + MINDEST_VORSPRUNG:
                kand = alt               # nicht ständig hin und her wechseln
            stil, probe, wechsel = kand, True, kand != alt
        ergebnis[name] = {"stil": stil, "vorher": alt, "wechsel": wechsel, "probe": probe,
                          "werte": {s: {"lern": lern[s], "pruef": pruef[s]} for s in STILE}}
    return ergebnis


def gewinnwochen(kurve, von):
    """Zählt in der Prüfphase die Wochen mit Gewinn: (Gewinnwochen, Wochen gesamt)."""
    gut = alle = 0
    grenze, anfang, letzter = von + 7 * 86400, 1.0, None
    for z, w in kurve:
        while z > grenze:
            if letzter is not None:
                gut += letzter > anfang
                alle += 1
                anfang = letzter
            grenze += 7 * 86400
        letzter = w
    return gut, alle


def schluessel_text(t):
    return f"{t['schnell']}/{t['langsam']}/{t['einstieg']}/{t.get('stop')}"


def lerne(kerzen, zeitrahmen, aktiv, cfg, stile=None, erfahrung=None):
    """kerzen: {coin: {zeitrahmen: [kerzen]}}. Gibt das Lernergebnis zurück."""
    kurz = min(zeitrahmen, key=zeitrahmen.get)
    sek = zeitrahmen[kurz] * 60
    laengste = max(kerzen.values(), key=lambda k: len(k[kurz]))   # Zeitachse vom Coin mit der längsten Geschichte
    zeiten = [x["t"] + sek for x in laengste[kurz][:-1]]
    aufwaermen = 3 * max(l for _, l in EMA_PAARE)
    start, ende = zeiten[min(aufwaermen, len(zeiten) // 2)], zeiten[-1]
    anteil = 0.75 if ende - start >= LANGES_WISSEN_TAGE * 86400 else 0.5
    mitte = start + int((ende - start) * anteil)

    def teste(s, l, e, st):
        lern = sum(backtest(k, zeitrahmen, s, l, e, start, mitte, cfg, st) for k in kerzen.values()) / len(kerzen)
        pruef, gut, alle = 0.0, 0, 0
        for k in kerzen.values():
            kurve = []
            pruef += backtest(k, zeitrahmen, s, l, e, mitte, ende, cfg, st, kurve)
            g, a = gewinnwochen(kurve, mitte)
            gut, alle = gut + g, alle + a
        return {"schnell": s, "langsam": l, "einstieg": e, "stop": st, "lern": round(lern, 5),
                "pruef": round(pruef / len(kerzen), 5), "wochen": [gut, alle]}

    stops = STOP_OPTIONEN if cfg.get("stop_loss") else [None]
    tabelle = [teste(s, l, e, st) for s, l in EMA_PAARE for e in STIMMEN_OPTIONEN for st in stops]
    schluessel = lambda t: (t["schnell"], t["langsam"], t["einstieg"], t.get("stop"))
    gleich = lambda a, b: schluessel(a) == schluessel(b)
    aktuell = next((t for t in tabelle if gleich(t, aktiv)), None) or \
        teste(aktiv["schnell"], aktiv["langsam"], aktiv["einstieg"], aktiv.get("stop"))
    # Bleibendes Wissen: jedes Prüfergebnis fließt in die Erfahrung ein (alte Tage zählen weiter mit)
    erf = dict(erfahrung or {})
    for t in tabelle + ([aktuell] if aktuell not in tabelle else []):
        k, alt = schluessel_text(t), erf.get(schluessel_text(t))
        wert = t["pruef"] - 1
        erf[k] = {"note": round(wert if not alt else alt["note"] * (1 - ERFAHRUNG_NEU) + wert * ERFAHRUNG_NEU, 5),
                  "tage": (alt["tage"] + 1) if alt else 1}
        t["erfahrung"], t["tage"] = erf[k]["note"], erf[k]["tage"]
    bester = max(tabelle, key=lambda t: t["lern"])
    wechsel = not gleich(bester, aktuell) and bester["pruef"] > aktuell["pruef"] + MINDEST_VORSPRUNG
    if wechsel and bester["tage"] >= ERFAHRUNG_MIN_TAGE and aktuell["tage"] >= ERFAHRUNG_MIN_TAGE \
            and bester["erfahrung"] < aktuell["erfahrung"]:
        wechsel = False        # war über die letzten Lerntage schlechter als die aktuelle Einstellung
    neu = bester if wechsel else aktuell
    # Zusatz-Wissen testen: hilft die Markt-Stimmung (seit 2018) oder die Nachrichten (ab 30 Tagen)?
    optionen = [{}]
    if cfg.get("stimmung_reihe"):
        optionen += [{"stimmung": "kontra"}, {"stimmung": "mit"}]
    if cfg.get("news_tage", 0) >= NEWS_MIN_TAGE:
        optionen += [{"news": "mit"}, {"stimmung": "kontra", "news": "mit"}]
    alt_regel = aktiv.get("regel") or {}
    if alt_regel not in optionen:
        optionen.append(alt_regel)
    regel_tab = []
    for f in optionen:
        c2 = dict(cfg, regel=f)
        lr = sum(backtest(k, zeitrahmen, neu["schnell"], neu["langsam"], neu["einstieg"], start, mitte, c2, neu["stop"])
                 for k in kerzen.values()) / len(kerzen)
        pr = sum(backtest(k, zeitrahmen, neu["schnell"], neu["langsam"], neu["einstieg"], mitte, ende, c2, neu["stop"])
                 for k in kerzen.values()) / len(kerzen)
        regel_tab.append({"regel": f, "text": regel_text(f), "lern": round(lr, 5), "pruef": round(pr, 5)})
    r_alt = next(r for r in regel_tab if r["regel"] == alt_regel)
    r_best = max(regel_tab, key=lambda r: r["lern"])
    regel_wechsel = r_best["regel"] != alt_regel and r_best["pruef"] > r_alt["pruef"] + MINDEST_VORSPRUNG
    regel = r_best["regel"] if regel_wechsel else alt_regel
    neu = dict(neu, regel=regel)
    stil_erg = lerne_stile(kerzen, zeitrahmen, neu, cfg, stile, start, mitte, ende)
    return {
        "stile": stil_erg, "regel_tabelle": regel_tab, "regel_wechsel": regel_wechsel,
        "aktiv": {"schnell": neu["schnell"], "langsam": neu["langsam"], "einstieg": neu["einstieg"], "stop": neu["stop"],
                  "regel": regel},
        "wechsel": wechsel, "bester": bester, "vorher": aktuell,
        "tabelle": sorted(tabelle, key=lambda t: -t["lern"]),
        "lern_tage": round((mitte - start) / 86400, 1), "pruef_tage": round((ende - mitte) / 86400, 1),
        "erfahrung": erf, "fenster": [start, mitte, ende],
    }
