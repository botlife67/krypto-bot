"""
Coin-Markt: Welche Coins passen zum Bot?
=======================================
Einmal am Tag schaut sich der Bot die meistgehandelten Coins bei Kraken an:
  - Bot-Test: Was hätten seine aktuellen Regeln in den letzten Tagen mit dem Coin gemacht?
  - Trend: Was zeigen gerade die 3 Charts (15 Min, 1 Std, 4 Std)?
  - Aktien: die Aktien-Token bei Kraken (xStocks), die genauso Hebel und Short erlauben (in Euro umgerechnet)
Daraus entstehen die Liste in der App und die Empfehlung ganz oben.
Das ist eine Auswertung für den Spielgeld-Bot, keine Anlageberatung.
"""

import json
import urllib.request

import lernen

ANZAHL = 15   # so viele der meistgehandelten Coins werden geprüft
NAMEN = {"BTC": "Bitcoin", "ETH": "Ethereum", "XRP": "Ripple", "SOL": "Solana", "DOGE": "Dogecoin",
         "ADA": "Cardano", "DOT": "Polkadot", "LINK": "Chainlink", "AVAX": "Avalanche", "LTC": "Litecoin",
         "SUI": "Sui", "TRX": "Tron", "PEPE": "Pepe", "SHIB": "Shiba Inu", "BCH": "Bitcoin Cash",
         "XLM": "Stellar", "NEAR": "Near", "UNI": "Uniswap", "ATOM": "Cosmos", "APT": "Aptos",
         "HBAR": "Hedera", "TON": "Toncoin", "BNB": "BNB", "AAVE": "Aave", "ARB": "Arbitrum",
         "OP": "Optimism", "INJ": "Injective", "TAO": "Bittensor", "HYPE": "Hyperliquid", "ENA": "Ethena",
         "WIF": "dogwifhat", "BONK": "Bonk", "FET": "Fetch.ai", "RENDER": "Render", "ONDO": "Ondo"}
AKTIEN_NAMEN = {"AAPLx": "Apple", "NVDAx": "Nvidia", "TSLAx": "Tesla", "SPYx": "S&P 500 ETF", "QQQx": "Nasdaq 100 ETF",
                "GOOGLx": "Alphabet", "AMZNx": "Amazon", "MSTRx": "Strategy", "COINx": "Coinbase", "HOODx": "Robinhood",
                "AMDx": "AMD", "INTCx": "Intel", "CRCLx": "Circle", "GLDx": "Gold ETF", "METAx": "Meta",
                "MSFTx": "Microsoft", "NFLXx": "Netflix"}
KEINE_COINS = {"USDT", "USDC", "DAI", "EURT", "EURC", "PYUSD", "USDE", "TUSD", "USDD", "RLUSD", "USD1",
               "USDG", "USDQ", "EURQ", "EURR", "FDUSD", "USDS", "GHO", "PAXG", "XAUT", "EUROP", "USDR"}


def kraken(pfad):
    req = urllib.request.Request("https://api.kraken.com/0/public/" + pfad, headers={"User-Agent": "spielgeld-bot"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    if d.get("error"):
        raise RuntimeError(d["error"])
    return d["result"]


def eur_paare():
    """Alle Coins, die man bei Kraken gegen Euro handeln kann: {Kraken-Schlüssel: {sym, paar}}."""
    out = {}
    for key, p in kraken("AssetPairs").items():
        if p.get("quote") not in ("ZEUR", "EUR") or p.get("altname", "").endswith(".d"):
            continue
        if p.get("status", "online") != "online":
            continue
        sym = p.get("wsname", "").split("/")[0]
        sym = {"XBT": "BTC", "XDG": "DOGE"}.get(sym, sym)
        if sym and sym not in KEINE_COINS and not sym.startswith("Z"):
            out[key] = {"sym": sym, "paar": p["altname"]}
    return out


def aktien_zeilen(hebel, portfolio):
    """Aktien-Token (xStocks) gegen US-Dollar, die mindestens den Hebel des Bots erlauben – in Euro umgerechnet."""
    paare = kraken("AssetPairs?aclass_base=tokenized_asset")
    fx = float(next(iter(kraken("Ticker?pair=EURUSD").values()))["c"][0])
    gewaehlt = {}
    for key, p in paare.items():
        ws = p.get("wsname", "")
        if not ws.endswith("x/USD") or p.get("status", "online") != "online":
            continue
        sym = ws.split("/")[0]
        if sym in portfolio or (min(max(p.get("leverage_buy") or [0]), max(p.get("leverage_sell") or [0])) >= hebel):
            gewaehlt[key] = {"sym": sym, "paar": p["altname"]}
    if not gewaehlt:
        return []
    ticker = kraken("Ticker?pair=" + ",".join(gewaehlt) + "&asset_class=tokenized_asset")
    zeilen = []
    for key, info in gewaehlt.items():
        t = ticker.get(key)
        if not t:
            continue
        preis, heute = float(t["c"][0]) / fx, float(t["o"]) / fx
        zeilen.append({"sym": info["sym"], "paar": info["paar"], "key": key, "preis": preis, "aktie": True,
                       "heute": round((preis - heute) / heute, 4) if heute else 0,
                       "umsatz": round(float(t["v"][1]) * preis)})
    return zeilen


def scanne(aktiv, cfg, zeitrahmen, portfolio, hole_kerzen, konsens, zeit, speichern=None, aktien=False):
    paare = eur_paare()
    ticker = kraken("Ticker")
    zeilen = []
    for key, info in paare.items():
        t = ticker.get(key)
        if not t:
            continue
        preis, heute = float(t["c"][0]), float(t["o"])
        zeilen.append({"sym": info["sym"], "paar": info["paar"], "key": key, "preis": preis,
                       "heute": round((preis - heute) / heute, 4) if heute else 0,
                       "umsatz": round(float(t["v"][1]) * preis)})
    zeilen.sort(key=lambda z: -z["umsatz"])
    auswahl = zeilen[:ANZAHL] + [z for z in zeilen[ANZAHL:] if z["sym"] in portfolio]
    if aktien:
        try:
            auswahl += aktien_zeilen(cfg.get("hebel", 1), portfolio)
        except Exception as e:
            print("Aktien gerade nicht abrufbar:", e)

    kurz = min(zeitrahmen, key=zeitrahmen.get)
    sek = zeitrahmen[kurz] * 60
    for z in auswahl:
        z["name"] = ("Aktie: " + AKTIEN_NAMEN.get(z["sym"], z["sym"][:-1])) if z.get("aktie") else \
            NAMEN.get(z["sym"], z["sym"])
        z["im_portfolio"] = z["sym"] in portfolio
        z["konsens"] = konsens.get(z["sym"]) or {"long": 0, "short": 0}
        try:
            kk = {tf: hole_kerzen(z["paar"], m) for tf, m in zeitrahmen.items()}
            if z.get("aktie") and speichern:
                speichern(z["sym"], kk[min(zeitrahmen, key=zeitrahmen.get)])   # Aktien-Geschichte selbst sammeln
        except Exception as e:
            print("Keine Kerzen für", z["sym"], e)
            z["score"] = -99
            continue
        if min(len(k) for k in kk.values()) < 300:
            z["score"] = -99   # zu neu, zu wenig Daten
            continue
        zeiten = [x["t"] + sek for x in kk[kurz][:-1]]
        start, ende = zeiten[min(240, len(zeiten) // 2)], zeiten[-1]
        z["test"] = round(lernen.backtest(kk, zeitrahmen, aktiv["schnell"], aktiv["langsam"], aktiv["einstieg"],
                                          start, ende, cfg, aktiv.get("stop")), 4)
        z["tage"] = round((ende - start) / 86400, 1)
        z["trends"] = {tf: lernen.trend_reihe(k, zeitrahmen[tf], aktiv["schnell"], aktiv["langsam"])[-1][1]
                       for tf, k in kk.items()}
        auf = sum(z["trends"].values())
        ab = len(z["trends"]) - auf
        k = z["konsens"]
        halter = k["long"] + k["short"]
        einig = halter >= 4 and max(k["long"], k["short"]) / halter >= 2 / 3
        z["profis_einig"] = einig
        z["passt"] = einig and (k["long"] > k["short"]) == (auf > ab) and max(auf, ab) == len(z["trends"])
        z["score"] = round((z["test"] - 1) * 100 + (3 if z["passt"] else 0) + (1 if einig else 0), 2)

    auswahl.sort(key=lambda z: -z["score"])
    kandidaten = [z for z in auswahl if not z["im_portfolio"] and z["score"] > 0]
    return {"ts": int(zeit.timestamp()), "zeit": zeit.isoformat(), "liste": auswahl,
            "empfehlung": kandidaten[0]["sym"] if kandidaten else None}
