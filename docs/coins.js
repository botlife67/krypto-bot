/* Zusatz zur App: Coin-Liste mit Empfehlung, Portfolio ändern, neue Coins automatisch anzeigen */
(function () {
  var MAX = 8;
  var auswahl = null;      // Coins, die du ausgewählt hast (noch nicht gespeichert)
  var gesendet = null;     // Auftrag an GitHub: {coins, titel, zeit, status, issue, text}
  var basisKey = null;     // aktuelles Portfolio des Bots (sortiert), um Änderungen zu erkennen
  var fertigText = "";     // kurze Erfolgsmeldung nach dem Übernehmen
  var letztePruefung = 0;
  var LS_A = "kb_auswahl", LS_G = "kb_gesendet", LS_T = "kb_gh_schluessel";
  function lies(k) { try { return JSON.parse(localStorage.getItem(k) || "null"); } catch (e) { return null; } }
  function schreib(k, v) { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  gesendet = lies(LS_G);
  if (gesendet && gesendet.status === "offen" && !gesendet.issue) gesendet = null;   // alter Auftrag über die GitHub-Seite, nie abgeschickt
  if (gesendet && (!gesendet.coins || Date.now() - gesendet.zeit > 6 * 3600e3)) { gesendet = null; schreib(LS_G, null); }
  var livePreise = {};

  var css = document.createElement("style");
  css.textContent =
    ".empf{border:1px solid rgba(247,201,72,.45);background:linear-gradient(135deg,rgba(247,201,72,.12),rgba(59,130,246,.08));border-radius:16px;padding:14px;margin:8px 0 12px}" +
    ".empf h3{margin:2px 0 6px;font-size:clamp(20px,2.4vw,28px);font-weight:900}" +
    ".empf ul{margin:6px 0 10px 18px;padding:0;font-size:14px;line-height:1.6}" +
    ".plus{background:rgba(0,227,150,.12);border:1px solid rgba(0,227,150,.45);color:var(--up);border-radius:10px;padding:7px 12px;font-weight:800;font-size:13px;font-family:inherit;cursor:pointer;white-space:nowrap}" +
    ".plus.drin{background:rgba(59,130,246,.14);border-color:var(--blue);color:#9cc1ff}" +
    ".mkbar{display:none;position:sticky;bottom:calc(env(safe-area-inset-bottom) + 8px);margin-top:10px;background:var(--card2);border:1px solid var(--blue);border-radius:14px;padding:10px 12px;align-items:center;justify-content:space-between;gap:10px;box-shadow:0 10px 30px rgba(0,0,0,.5);z-index:5}" +
    ".mkbar.an{display:flex}.mkbar .plus{background:var(--blue);border-color:var(--blue);color:#fff}" +
    ".mkbar .plus.grau{background:transparent;border-color:var(--line);color:var(--muted)}.mkbar{flex-wrap:wrap}";
  document.head.appendChild(css);

  $("multi").insertAdjacentHTML("afterend",
    '<div class="card mt" id="markt"><div class="ch"><div class="lbl">&#10133; Coins f&uuml;r dein Portfolio</div><div class="ks" id="mk_info"></div></div>' +
    '<div id="mk_empf"></div>' +
    '<div class="ks" style="margin-bottom:8px">Die meistgehandelten Coins bei Kraken. <b>Bot-Test</b> = was deine aktuellen Bot-Regeln in den letzten Tagen mit dem Coin gemacht h&auml;tten. Eine Auswertung f&uuml;r dein Spielgeld &ndash; keine Anlageberatung.</div>' +
    '<div class="tw"><table class="lern"><thead><tr><th>Coin</th><th>Kurs</th><th>Heute</th><th>Umsatz 24h</th><th>Bot-Test</th><th>Trend</th><th>Top-Trader</th><th></th></tr></thead><tbody id="mk_tab"><tr><td colspan="8" class="muted">Die Liste wird beim n&auml;chsten Bot-Lauf erstellt.</td></tr></tbody></table></div>' +
    '<div class="mkbar" id="mk_bar"><span id="mk_txt" style="flex:1 1 220px;font-size:14px;line-height:1.4"></span><span style="display:flex;gap:6px;flex-wrap:wrap">' +
    '<button class="plus grau" id="mk_ab">Abbrechen</button><button class="plus" id="mk_neu">GitHub öffnen</button><button class="plus" id="mk_save">Speichern</button></span></div></div>');

  /* ---------- neue / entfernte Coins in der App übernehmen ---------- */
  function coinHtml(n) {
    return '<div class="coin" data-c="' + n + '"><div><b>' + n + '</b><div class="ks">' + COINS[n].name + '</div><div class="dots" id="d_' + n + '"></div></div>' +
      '<div><div class="p num" id="p_' + n + '">-</div><div class="ks num" id="c_' + n + '" style="text-align:right">-</div></div></div>';
  }
  function miniHtml(n) {
    return '<div class="card mini" data-c="' + n + '"><div class="mh"><div><span class="lbl">' + n + ' &middot; 1h</span> <span class="mb" id="mb_' + n + '"></span></div><div class="mp num" id="mp_' + n + '">-</div></div>' +
      '<div class="tfs" id="mt_' + n + '" style="margin:6px 0 0"></div><div class="mc" id="m_' + n + '"></div></div>';
  }
  function klickbar(el) {
    el.onclick = function () {
      waehleCoin(el.getAttribute("data-c"));
      if (el.classList.contains("mini")) $("chart").scrollIntoView({behavior: "smooth", block: "center"});
    };
  }
  function abgleich() {
    var d = S.daten && S.daten.eigen; if (!d) return;
    var aktiv = Object.keys(d.coins).filter(function (n) { return d.coins[n].aktiv !== false && d.coins[n].paar; });
    if (!aktiv.length) return;
    var geaendert = false;
    aktiv.forEach(function (n) {
      if (NAMEN.indexOf(n) >= 0) return;
      COINS[n] = {rest: d.coins[n].paar, name: d.coins[n].name || n};
      NAMEN.push(n);
      $("coins").insertAdjacentHTML("beforeend", coinHtml(n));
      $("multi").insertAdjacentHTML("beforeend", miniHtml(n));
      klickbar(document.querySelector('.coin[data-c="' + n + '"]'));
      klickbar(document.querySelector('.mini[data-c="' + n + '"]'));
      var ch = LC.createChart($("m_" + n), {
        autoSize: true, handleScroll: false, handleScale: false, layout: basis.layout, localization: basis.localization,
        grid: {vertLines: {visible: false}, horzLines: {color: "rgba(30,39,56,.4)"}}, rightPriceScale: {borderVisible: false},
        timeScale: {visible: false}, crosshair: {vertLine: {visible: false, labelVisible: false}, horzLine: {visible: false, labelVisible: false}}
      });
      M[n] = {ch: ch, s: ch.addCandlestickSeries(kerzenFarben), e1: ch.addLineSeries(linie("#3b82f6")), e2: ch.addLineSeries(linie("#f59e0b")), k: [], linien: []};
      ladeMini(n);
      geaendert = true;
    });
    NAMEN.slice().forEach(function (n) {
      if (aktiv.indexOf(n) >= 0) return;
      document.querySelectorAll('[data-c="' + n + '"]').forEach(function (el) { el.remove(); });
      if (M[n]) { try { M[n].ch.remove(); } catch (e) {} delete M[n]; }
      NAMEN.splice(NAMEN.indexOf(n), 1); delete COINS[n];
      geaendert = true;
    });
    if (geaendert) {
      if (NAMEN.indexOf(S.coin) < 0) waehleCoin(NAMEN[0]);
      if (S.ws) try { S.ws.close(); } catch (e) {}   // neu verbinden mit allen Coins
      zeigeCoins();
    }
    var key = aktiv.slice().sort().join();
    if (gesendet && gesendet.coins.slice().sort().join() === key) {          // Bot hat das neue Portfolio übernommen
      fertigText = "✅ Übernommen! Dein Bot handelt jetzt: " + aktiv.join(", ");
      gesendet = null; schreib(LS_G, null); auswahl = aktiv.slice(); schreib(LS_A, null);
    }
    if (!auswahl) {                                                            // gemerkte Auswahl nach Neuladen
      var g = lies(LS_A);
      auswahl = g && g.basis === key && g.coins ? g.coins : aktiv.slice();
    } else if (basisKey !== null && basisKey !== key && !gesendet) {
      auswahl = aktiv.slice(); schreib(LS_A, null);                            // Portfolio wurde anders geändert
    }
    basisKey = key;
  }

  /* Gesamtwert mit unterschiedlichem Startkapital pro Coin */
  liveWerte = function () {
    var d = S.depot; if (!d) return null;
    var namen = Object.keys(d.coins), wert = 0, halten = 0;
    namen.forEach(function (n) {
      var c = d.coins[n], p = S.px[n] || c.preis, sk = c.startkapital !== undefined ? c.startkapital : d.start_kapital / namen.length;
      if (c.halten_basis !== undefined) sk = c.halten_basis;
      wert += coinWert(c, p);
      halten += c.aktiv === false ? (c.halten_fix !== undefined ? c.halten_fix : c.cash) : sk * p / c.startpreis;
    });
    if (d.frei) { wert += d.frei.cash || 0; halten += d.frei.halten || 0; }
    wert += d.kasse || 0;                               // gemeinsame Kasse für alle Coins
    return {wert: wert, halten: halten, plus: wert - d.start_kapital};
  };

  /* ---------- Coin-Liste ---------- */
  function prozentZelle(x) { if (x === undefined || x === null) return '<span class="muted">-</span>'; var p = x * 100; return '<b class="num ' + (p >= 0 ? "up" : "down") + '">' + vz(p) + zahl(p) + " %</b>"; }
  function umsatz(n) { return n >= 1e6 ? (n / 1e6).toLocaleString("de-DE", {maximumFractionDigits: 1}) + " Mio. €" : Math.round(n / 1e3) + " Tsd. €"; }
  function trendHtml(t) {
    if (!t) return '<span class="muted">-</span>';
    return Object.keys(t).map(function (tf) { return '<span class="' + (t[tf] ? "up" : "down") + '">' + (t[tf] ? "▲" : "▼") + "</span>"; }).join("");
  }
  function profiHtml(k) {
    var h = k ? k.long + k.short : 0;
    if (!h) return '<span class="muted">keine</span>';
    return '<span class="up">' + k.long + "▲</span> / " + '<span class="down">' + k.short + "▼</span>";
  }
  function knopf(sym) {
    var drin = auswahl.indexOf(sym) >= 0;
    return '<button class="plus' + (drin ? " drin" : "") + '" data-sym="' + sym + '">' + (drin ? "✓ Im Portfolio" : "+ Hinzufügen") + "</button>";
  }
  function gruende(z) {
    var g = [];
    if (z.test !== undefined) g.push("Bot-Test: Deine Bot-Regeln hätten in den letzten " + (z.tage || 5).toLocaleString("de-DE", {maximumFractionDigits: 1}) + " Tagen " + vz((z.test - 1) * 100) + zahl((z.test - 1) * 100) + " % gemacht");
    if (z.trends) { var auf = 0, n = 0; for (var tf in z.trends) { n++; if (z.trends[tf]) auf++; } g.push(auf === n ? "Alle " + n + " Charts zeigen aufwärts" : (auf === 0 ? "Alle " + n + " Charts zeigen abwärts – gut für Short" : auf + " von " + n + " Charts aufwärts (gemischt)")); }
    var k = z.konsens, h = k ? k.long + k.short : 0;
    if (h) g.push(k.short > k.long ? k.short + " von " + h + " Top-Tradern sind Short" : (k.long > k.short ? k.long + " von " + h + " Top-Tradern sind Long" : "Die Top-Trader sind sich uneinig"));
    if (z.passt) g.push("Trend und Top-Trader zeigen in dieselbe Richtung");
    g.push("Umsatz bei Kraken: " + umsatz(z.umsatz) + " in 24 Stunden");
    return g;
  }
  function zeigeMarkt() {
    var d = S.daten && S.daten.eigen, m = d && d.markt;
    if (!m || !m.liste) return;
    var mk = S.daten.kopie && S.daten.kopie.markt_konsens;   // aktuelle Positionen der Top-Trader
    if (mk) m.liste.forEach(function (z) { z.konsens = mk[z.sym] || {long: 0, short: 0}; });
    $("mk_info").textContent = "Stand: " + zeit(m.zeit) + " · wird täglich neu berechnet";
    var empf = m.liste.filter(function (z) { return z.sym === m.empfehlung; })[0];
    $("mk_empf").innerHTML = empf
      ? '<div class="empf"><div class="lbl" style="color:#f7c948">&#11088; Empfehlung f&uuml;r deinen Bot</div><h3>' + empf.name + ' <span class="muted" style="font-size:.6em">' + empf.sym + "</span></h3><ul><li>" + gruende(empf).join("</li><li>") + "</li></ul>" + knopf(empf.sym) + "</div>"
      : '<div class="empf"><div class="lbl" style="color:#f7c948">&#11088; Empfehlung</div><div style="margin-top:6px">Gerade passt kein weiterer Coin besser zu deinem Bot als die, die er schon hat.</div></div>';
    $("mk_tab").innerHTML = m.liste.map(function (z) {
      var p = livePreise[z.sym] || z.preis;
      return '<tr><td data-l="Coin"><b>' + z.sym + '</b> <span class="muted">' + z.name + "</span>" + (z.sym === m.empfehlung ? " &#11088;" : "") +
        '</td><td data-l="Kurs" class="num">' + kurs(p) + '</td><td data-l="Heute">' + prozentZelle(z.heute) +
        '</td><td data-l="Umsatz 24h" class="num">' + umsatz(z.umsatz) + '</td><td data-l="Bot-Test">' + (z.test !== undefined ? prozentZelle(z.test - 1) : '<span class="muted">zu neu</span>') +
        '</td><td data-l="Trend 15m/1h/4h">' + trendHtml(z.trends) + '</td><td data-l="Top-Trader">' + profiHtml(z.konsens) + '</td><td data-l="">' + knopf(z.sym) + "</td></tr>";
    }).join("");
    document.querySelectorAll("#markt .plus[data-sym]").forEach(function (b) { b.onclick = function () { umschalten(b.getAttribute("data-sym")); }; });
    zeigeLeiste();
  }
  function zeigeLeiste() {
    var d = S.daten && S.daten.eigen; if (!d || !auswahl) return;
    var jetzt = Object.keys(d.coins).filter(function (n) { return d.coins[n].aktiv !== false; });
    var neu = auswahl.filter(function (s) { return jetzt.indexOf(s) < 0; }), weg = jetzt.filter(function (s) { return auswahl.indexOf(s) < 0; });
    var bar = $("mk_bar"), txt = $("mk_txt"), save = $("mk_save"), auf = $("mk_neu"), ab = $("mk_ab");
    if (gesendet) {
      bar.classList.add("an"); save.style.display = "none"; ab.style.display = ""; ab.textContent = "Abbrechen";
      auf.style.display = gesendet.status === "fehler" ? "" : "none"; auf.textContent = "Nochmal senden";
      var minuten = Math.floor((Date.now() - gesendet.zeit) / 6e4);
      if (gesendet.status === "geschlossen") {
        txt.textContent = (gesendet.text || "GitHub hat den Auftrag bearbeitet.") + " – Die App zeigt die neuen Coins, sobald der Bot gelaufen ist.";
        ab.textContent = "OK";
      } else if (gesendet.status === "fehler") {
        txt.textContent = "⚠️ " + (gesendet.fehler || "Senden hat nicht geklappt.");
      } else if (gesendet.status === "erstellt") {
        txt.textContent = "✓ Beim Bot angekommen. Er übernimmt " + gesendet.coins.join(", ") + (minuten >= 10 ? " gleich …" : " in 1–2 Minuten …");
      } else {
        txt.textContent = "⏳ Wird an den Bot gesendet …";
      }
      return;
    }
    auf.style.display = "none"; save.style.display = ""; ab.textContent = "Abbrechen";
    if (neu.length + weg.length > 0) {
      bar.classList.add("an"); ab.style.display = "";
      txt.textContent = (neu.length ? "+ " + neu.join(", ") : "") + (neu.length && weg.length ? " · " : "") + (weg.length ? "− " + weg.join(", ") : "") +
        (window.kbGithub && kbGithub.schluessel() ? "  –  „Speichern“ schickt es direkt an den Bot." : "  –  Zum Speichern einmal die App verbinden (🤖 oben).");
    } else if (fertigText) {
      bar.classList.add("an"); ab.style.display = ""; ab.textContent = "OK"; save.style.display = "none"; txt.textContent = fertigText;
    } else bar.classList.remove("an");
  }
  function umschalten(sym) {
    if (gesendet) return;
    fertigText = "";
    var i = auswahl.indexOf(sym);
    if (i >= 0) { if (auswahl.length > 1) auswahl.splice(i, 1); }
    else if (auswahl.length >= MAX) { $("mk_bar").classList.add("an"); $("mk_txt").textContent = "Höchstens " + MAX + " Coins – nimm zuerst einen anderen raus."; return; }
    else auswahl.push(sym);
    schreib(LS_A, {basis: basisKey, coins: auswahl});
    zeigeMarkt();
  }
  function repo() {
    return location.hostname.slice(-10) === ".github.io"
      ? [location.hostname.split(".")[0], location.pathname.split("/")[1] || "krypto-bot"] : ["botlife67", "krypto-bot"];
  }
  /* Direkt aus der App an den Bot senden: mit deinem GitHub-Schlüssel (liegt nur auf diesem Gerät) */
  function schluessel() { return lies(LS_T) || ""; }
  function gh(pfad, art, daten, key) {
    var t = repo(), k = key || schluessel();
    return fetch("https://api.github.com" + pfad.replace("{repo}", t[0] + "/" + t[1]), {
      method: art || "GET", cache: "no-store",
      headers: {"Accept": "application/vnd.github+json", "Authorization": "Bearer " + k, "X-GitHub-Api-Version": "2022-11-28"},
      body: daten ? JSON.stringify(daten) : undefined});
  }
  function fehlerText(status) {
    if (status === 401) return "Der Schlüssel stimmt nicht oder ist abgelaufen – bitte neu verbinden (🤖 oben).";
    if (status === 403 || status === 404) return "Der Schlüssel darf keine Aufträge anlegen. Beim Erstellen „Only select repositories → krypto-bot“ wählen – bitte neu verbinden (🤖 oben).";
    return "Senden hat nicht geklappt (Fehler " + status + "). Internet da? Dann nochmal senden.";
  }
  function sendeIssue(titel, text) {
    if (!schluessel()) return Promise.reject({text: "Bitte zuerst die App mit dem Bot verbinden (🤖 oben).", verbinden: true});
    return gh("/repos/{repo}/issues", "POST", {title: titel, body: text || "Von deiner Krypto-Bot-App gesendet. Der Bot übernimmt es automatisch und schließt das Issue wieder."})
      .then(function (r) { if (r.status === 201) return r.json(); throw {text: fehlerText(r.status), status: r.status}; },
            function () { throw {text: fehlerText(0)}; });
  }
  /* Prüft einen neuen Schlüssel, ohne etwas anzulegen: ein leerer Auftrag wird abgelehnt (422), wenn die Rechte stimmen */
  function pruefeSchluessel(key) {
    var t = repo();
    return gh("/user", "GET", null, key).then(function (r) {
      if (r.status === 401) throw "Der Schlüssel stimmt nicht. Bitte nochmal kopieren.";
      if (!r.ok) throw "GitHub antwortet gerade nicht (" + r.status + ").";
      return r.json();
    }, function () { throw "Keine Verbindung zu GitHub. Internet da?"; }).then(function (u) {
      if (!u.login || u.login.toLowerCase() !== t[0].toLowerCase()) throw "Das ist ein Schlüssel von „" + u.login + "“ – nötig ist einer von „" + t[0] + "“.";
      return gh("/repos/{repo}/issues", "POST", {}, key).then(function (r) {
        if (r.status === 422) return u.login;
        throw "Der Schlüssel darf keine Aufträge im krypto-bot anlegen. Bei „Repository access“ → „Only select repositories“ → krypto-bot wählen und bei „Issues“ „Read and write“.";
      });
    });
  }
  function oeffneGithub() {          // Name bleibt, sendet jetzt aber direkt an den Bot
    if (!gesendet) return Promise.reject({text: "Nichts zu senden."});
    var auftrag = gesendet;
    auftrag.status = "offen"; delete auftrag.fehler; schreib(LS_G, auftrag); zeigeLeiste();
    return sendeIssue(auftrag.titel).then(function (is) {
      if (gesendet === auftrag) { auftrag.issue = is.number; auftrag.status = "erstellt"; schreib(LS_G, auftrag); zeigeLeiste(); }
      return is;
    }, function (e) {
      if (gesendet === auftrag) { auftrag.status = "fehler"; auftrag.fehler = e.text; schreib(LS_G, auftrag); zeigeLeiste(); }
      if (e.verbinden && window.kbVerbinden) window.kbVerbinden();
      throw e;
    });
  }
  window.kbGithub = {
    schluessel: schluessel,
    setze: function (k) { schreib(LS_T, k || null); try { zeigeLeiste(); } catch (e) {} },
    pruefe: pruefeSchluessel,
    sende: sendeIssue,
    issue: function (n) { return gh("/repos/{repo}/issues/" + n).then(function (r) { return r.ok ? r.json() : null; }); },
    vorlage: function () {
      return "https://github.com/settings/personal-access-tokens/new?name=" + encodeURIComponent("Krypto-Bot App") +
        "&description=" + encodeURIComponent("Damit die App Antworten und Coin-Änderungen direkt an den Bot schicken kann (nur Issues im krypto-bot).") +
        "&target_name=" + encodeURIComponent(repo()[0]) + "&expires_in=366&issues=write";
    }
  };
  /* Schaut bei GitHub nach, ob der Auftrag angekommen ist (öffentliche Schnittstelle, ohne Passwort) */
  function pruefeIssue(sofort) {
    if (!gesendet || gesendet.status === "geschlossen") return;
    if (!sofort && Date.now() - letztePruefung < 45000) return;
    letztePruefung = Date.now();
    var t = repo(), api = "https://api.github.com/repos/" + t[0] + "/" + t[1];
    if (gesendet.status === "fehler" || gesendet.status === "offen" && !gesendet.issue) return;
    (gesendet.issue ? fetch(api + "/issues/" + gesendet.issue, {cache: "no-store"}).then(function (r) { return r.ok ? r.json() : null; }).then(function (i) { return i ? [i] : []; })
      : fetch(api + "/issues?state=all&sort=created&direction=desc&per_page=10", {cache: "no-store"}).then(function (r) { return r.ok ? r.json() : []; }))
      .then(function (liste) {
        if (!gesendet) return;
        var is = (liste || []).filter(function (i) { return i.number === gesendet.issue || i.title === gesendet.titel && Date.parse(i.created_at) >= gesendet.zeit - 120000; })[0];
        if (!is) return;
        gesendet.issue = is.number;
        if (is.state !== "closed") { gesendet.status = "erstellt"; schreib(LS_G, gesendet); zeigeLeiste(); return; }
        return fetch(is.comments_url, {cache: "no-store"}).then(function (r) { return r.ok ? r.json() : []; }).then(function (k) {
          if (!gesendet) return;
          gesendet.status = "geschlossen";
          gesendet.text = k && k.length ? k[k.length - 1].body : "";
          schreib(LS_G, gesendet); zeigeLeiste();
        });
      }).catch(function () {});
  }
  $("mk_save").onclick = function () {
    if (!schluessel()) { if (window.kbVerbinden) window.kbVerbinden(); return; }
    fertigText = "";
    gesendet = {coins: auswahl.slice(), titel: "Portfolio: " + auswahl.join(", "), zeit: Date.now(), status: "offen"};
    schreib(LS_G, gesendet);
    oeffneGithub().catch(function () {});
    zeigeLeiste();
  };
  /* Für die Lösch-Frage des Bots (depot.js): neues Portfolio wie über "Speichern" senden */
  window.kbPortfolio = function (liste) {
    fertigText = "";
    auswahl = liste.slice();
    gesendet = {coins: liste.slice(), titel: "Portfolio: " + liste.join(", "), zeit: Date.now(), status: "offen"};
    schreib(LS_G, gesendet);
    try { zeigeMarkt(); zeigeLeiste(); } catch (e) {}
    return oeffneGithub();
  };
  $("mk_neu").onclick = function () { if (gesendet) { gesendet.zeit = Date.now(); delete gesendet.issue; schreib(LS_G, gesendet); oeffneGithub().catch(function () {}); } };
  $("mk_ab").onclick = function () {
    var war = gesendet;
    gesendet = null; schreib(LS_G, null); fertigText = "";
    var d = S.daten && S.daten.eigen;
    if (!war && d) { auswahl = Object.keys(d.coins).filter(function (n) { return d.coins[n].aktiv !== false && d.coins[n].paar; }); schreib(LS_A, null); }
    zeigeMarkt(); zeigeLeiste();
  };
  setInterval(function () { if (gesendet) { pruefeIssue(); zeigeLeiste(); } }, 15000);

  /* Live-Kurse für die Liste (jede Minute) */
  function ladeListenKurse() {
    var m = S.daten && S.daten.eigen && S.daten.eigen.markt; if (!m || !m.liste) return;
    var paare = {}; m.liste.forEach(function (z) { paare[z.paar] = z.sym; });
    fetch("https://api.kraken.com/0/public/Ticker?pair=" + Object.keys(paare).join(","))
      .then(function (r) { return r.json(); })
      .then(function (j) {
        Object.keys(j.result || {}).forEach(function (k) {
          var t = j.result[k], z = m.liste.filter(function (x) { return x.key === k || x.paar === k; })[0];
          if (z) { livePreise[z.sym] = +t.c[0]; if (+t.o) z.heute = (+t.c[0] - +t.o) / +t.o; }
        });
        zeigeMarkt();
      }).catch(function () {});
  }
  setInterval(ladeListenKurse, 60000);

  var hole = holeDepot;
  var ersteListe = true;
  holeDepot = function () {
    return hole().then(function (d) {
      abgleich(); zeigeMarkt();
      if (ersteListe && S.daten.eigen && S.daten.eigen.markt) { ersteListe = false; ladeListenKurse(); }
      return d;
    });
  };
  ladeDepot();
})();
