/* Zusatz zur App: Menü (Mein Bot / Top-Trader), Duell-Anzeige, Trader-Liste und Benachrichtigungen */
(function () {
  var L = {
    get: function (k, d) { try { var v = localStorage.getItem("kb_" + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set: function (k, v) { try { localStorage.setItem("kb_" + k, JSON.stringify(v)); } catch (e) {} }
  };
  S.modus = L.get("modus", "eigen");
  S.daten = {eigen: null, kopie: null};
  var E = {liste: [], bekannt: null, gelesen: L.get("gelesen", null), ton: L.get("ton", true), system: L.get("system", false)};
  var hatSystem = typeof Notification !== "undefined";
  if (E.gelesen === null) { E.gelesen = Date.now(); L.set("gelesen", E.gelesen); }

  /* ---------- Aussehen ---------- */
  var css = document.createElement("style");
  css.textContent =
    ".menu{display:flex;gap:6px;margin-bottom:var(--gap);overflow-x:auto}" +
    ".menu button{flex:1 1 0;min-width:140px;background:var(--card);border:1px solid var(--line);color:var(--muted);padding:11px 12px;border-radius:14px;font-weight:800;font-size:14px;font-family:inherit;cursor:pointer}" +
    ".menu button.on{color:var(--text);border-color:var(--blue);background:rgba(59,130,246,.16)}" +
    ".duell{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--gap);margin-bottom:var(--gap)}" +
    ".duell .card{cursor:pointer;position:relative}.duell .card.on{border-color:var(--blue)}" +
    ".krone{position:absolute;top:10px;right:12px;font-size:11px;font-weight:900;color:#f7c948}" +
    ".glocke{position:relative;background:var(--card);border:1px solid var(--line);color:var(--text);border-radius:99px;padding:4px 10px;font-size:15px;cursor:pointer}" +
    ".glocke b{position:absolute;top:-6px;right:-6px;background:var(--down);color:#fff;font-size:10px;border-radius:99px;padding:1px 6px;display:none}" +
    ".npanel{display:none;position:fixed;top:calc(env(safe-area-inset-top) + 60px);right:max(12px,env(safe-area-inset-right));width:min(420px,calc(100vw - 24px));max-height:75vh;overflow:auto;z-index:50;background:var(--card2);border:1px solid var(--line);border-radius:18px;padding:14px;box-shadow:0 20px 60px rgba(0,0,0,.6)}" +
    ".npanel.auf{display:block}.ev{padding:9px 0;border-top:1px solid var(--line);font-size:14px}.ev.neu{color:#fff}.ev .ks{margin-top:2px}" +
    ".schalter{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 0;font-size:14px}" +
    ".schalter button,.npanel .knopf{background:rgba(7,9,15,.6);border:1px solid var(--line);color:var(--text);border-radius:10px;padding:6px 10px;font-weight:700;font-size:13px;font-family:inherit;cursor:pointer}" +
    ".schalter button.an{border-color:var(--up);color:var(--up)}" +
    ".npanel input{width:100%;background:var(--bg);border:1px solid var(--line);color:var(--text);border-radius:10px;padding:8px 10px;font-size:14px;font-family:inherit;margin:6px 0}" +
    ".toasts{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(env(safe-area-inset-bottom) + 16px);z-index:60;display:flex;flex-direction:column;gap:8px;width:min(460px,calc(100vw - 24px))}" +
    ".toast{background:var(--card2);border:1px solid var(--blue);border-radius:14px;padding:12px 14px;box-shadow:0 12px 40px rgba(0,0,0,.6);font-size:14px;animation:rein .3s}" +
    "@keyframes rein{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:none}}" +
    ".hinweis{background:rgba(247,201,72,.08);border:1px solid rgba(247,201,72,.35);color:#f7d77a;border-radius:14px;padding:10px 12px;font-size:14px;margin-bottom:var(--gap);display:none}" +
    "@media (max-width:640px){.duell{grid-template-columns:1fr 1fr 1fr}.duell .card{padding:8px}.duell .kv{font-size:16px}.duell .lbl{font-size:9px}.menu button{min-width:0;font-size:13px;padding:10px 6px}}";
  document.head.appendChild(css);

  /* ---------- Bausteine einfügen ---------- */
  var kopf = document.querySelector("header");
  document.querySelector("header .right").insertAdjacentHTML("afterbegin", '<button class="glocke" id="glocke" aria-label="Benachrichtigungen">&#128276;<b id="g_n"></b></button>');
  kopf.insertAdjacentHTML("afterend",
    '<div class="menu" id="menu"><button data-m="eigen">&#129504; Mein Bot</button><button data-m="kopie">&#128081; Top-Trader kopieren</button></div>' +
    '<div class="hinweis" id="hinweis"></div>' +
    '<div class="duell" id="duell">' +
    '<div class="card" data-m="eigen"><div class="lbl">&#129504; Mein Bot</div><div class="kv num" id="du_eigen">-</div><div class="ks num" id="du_eigen2">-</div><span class="krone" id="kr_eigen"></span></div>' +
    '<div class="card" data-m="kopie"><div class="lbl">&#128081; Top-Trader</div><div class="kv num" id="du_kopie">-</div><div class="ks num" id="du_kopie2">-</div><span class="krone" id="kr_kopie"></span></div>' +
    '<div class="card"><div class="lbl">&#128202; Nur halten</div><div class="kv num" id="du_halten">-</div><div class="ks num" id="du_halten2">-</div><span class="krone" id="kr_halten"></span></div>' +
    '</div>');
  $("multi").insertAdjacentHTML("afterend",
    '<div class="card mt" id="traderkarte" style="display:none"><div class="ch"><div class="lbl">&#128081; Die Top-Trader, denen der Bot folgt</div><div class="ks num" id="tr_info"></div></div>' +
    '<div class="ks" style="margin-bottom:8px">Die 20 Trader mit dem h&ouml;chsten Gewinn im letzten Monat auf der B&ouml;rse Hyperliquid, wo alle Positionen &ouml;ffentlich sind. Der Bot geht mit, wenn mindestens 4 von ihnen einen Coin halten und 2/3 davon auf derselben Seite sind.</div>' +
    '<div class="tfs" id="tr_konsens"></div>' +
    '<div class="tw"><table class="lern"><thead><tr><th>#</th><th>Trader</th><th>Konto</th><th>Gewinn 30 Tage</th><th>Positionen jetzt</th></tr></thead><tbody id="tr_tab"></tbody></table></div></div>');
  document.body.insertAdjacentHTML("beforeend",
    '<div class="npanel" id="npanel">' +
    '<div class="ch"><div class="lbl">&#128276; Benachrichtigungen</div><button class="knopf" id="np_zu">Schlie&szlig;en</button></div>' +
    '<div class="schalter"><span>Ton bei neuen Trades</span><button id="sw_ton"></button></div>' +
    '<div class="schalter"><span>Benachrichtigung vom Ger&auml;t<br><span class="ks" id="sw_sys_txt"></span></span><button id="sw_sys"></button></div>' +
    '<div class="ks" style="margin:6px 0 2px"><b>Push aufs Handy, auch wenn die App zu ist:</b> Installiere die kostenlose App &bdquo;ntfy&ldquo; und abonniere dort dein geheimes Thema. Der Bot schickt dir dann jeden Trade.</div>' +
    '<input id="np_topic" placeholder="Dein ntfy-Thema (bleibt nur auf diesem Ger&auml;t gespeichert)">' +
    '<button class="knopf" id="np_ntfy">In ntfy &ouml;ffnen</button>' +
    '<div id="np_liste" style="margin-top:12px"></div></div>' +
    '<div class="toasts" id="toasts"></div>');

  /* ---------- Menü ---------- */
  function zeigeMenu() {
    document.querySelectorAll("#menu button, #duell .card[data-m]").forEach(function (b) { b.classList.toggle("on", b.getAttribute("data-m") === S.modus); });
    $("lernen").style.display = S.modus === "eigen" ? "" : "none";
    $("traderkarte").style.display = S.modus === "kopie" ? "" : "none";
    var h = $("hinweis");
    if (S.modus === "kopie" && !S.daten.kopie) { h.style.display = "block"; h.textContent = "Der Top-Trader-Bot startet beim nächsten Bot-Lauf. Bis dahin siehst du hier noch deinen eigenen Bot."; }
    else if (S.modus === "kopie" && S.daten.kopie && S.daten.kopie.status !== "ok") { h.style.display = "block"; h.textContent = "Hyperliquid war beim letzten Lauf nicht erreichbar – der Bot hält seine Positionen und versucht es beim nächsten Lauf wieder."; }
    else h.style.display = "none";
  }
  function setzeModus(m) {
    if (!m || m === S.modus) return;
    S.modus = m; L.set("modus", m);
    S.letzterLauf = ""; S.tradeIds = null; S.alt = {};
    zeigeMenu(); ladeDepot();
    window.scrollTo({top: 0, behavior: "smooth"});
  }
  document.querySelectorAll("#menu button, #duell .card[data-m]").forEach(function (b) {
    b.addEventListener("click", function () { setzeModus(b.getAttribute("data-m")); });
  });

  /* ---------- Daten: beide Depots laden ---------- */
  var holeEigen = holeDepot;
  holeDepot = function () {
    var url = datenUrl().replace("data.json", "kopie.json");
    var kopie = location.protocol === "file:" ? Promise.resolve(null)
      : fetch(url + "?t=" + Date.now(), {cache: "no-store"}).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    return Promise.all([holeEigen(), kopie]).then(function (r) {
      S.daten.eigen = r[0]; S.daten.kopie = r[1];
      zeigeMenu(); pruefeEreignisse(); zeigeTrader();
      return S.modus === "kopie" && r[1] ? r[1] : r[0];
    });
  };

  /* ---------- Anpassungen für den Top-Trader-Modus ---------- */
  var tfAlt = tfHtml;
  tfHtml = function (c) {
    if (c.konsens) return '<span class="tf a">▲ ' + c.konsens.long + ' Long</span><span class="tf b">▼ ' + c.konsens.short + " Short</span>";
    return tfAlt(c);
  };
  var signalAlt = zeigeSignal;
  zeigeSignal = function () {
    signalAlt();
    var d = S.depot;
    if (!d || d.modus !== "kopie") return;
    var c = d.coins[S.coin]; if (!c || !c.konsens) return;
    var k = c.konsens, h = k.long + k.short, s = $("sig");
    $("hebel").textContent = "HEBEL " + d.hebel + "x · KOPIERT TOP-TRADER";
    s.textContent = !h ? "Kein Top-Trader hält gerade " + S.coin : (k.short >= k.long ? k.short + " von " + h + " Top-Tradern sind Short" : k.long + " von " + h + " Top-Tradern sind Long");
    farbe(s, k.long > k.short ? 1 : (k.short > k.long ? -1 : 0));
    $("sigtxt").textContent = c.pleite ? "Diese Position wurde liquidiert – der Einsatz ist komplett weg."
      : (c.pos ? "Der Bot bleibt " + c.pos.richtung + ", bis die Mehrheit der Top-Trader die Seite wechselt."
               : "Der Bot geht mit, sobald mindestens 4 Top-Trader " + S.coin + " halten und 2/3 davon auf derselben Seite sind.");
  };

  /* ---------- Duell: wer liegt vorne? ---------- */
  function werte(d) {
    if (!d) return null;
    var alt = S.depot; S.depot = d;
    var w = liveWerte(); S.depot = alt;
    return w;
  }
  function zeigeDuell() {
    var a = werte(S.daten.eigen), b = werte(S.daten.kopie);
    var feld = function (id, w, start) {
      if (!w) { $("du_" + id).textContent = "startet bald"; $("du_" + id + "2").textContent = ""; return null; }
      var p = (w - start) / start * 100;
      $("du_" + id).textContent = eur(w); farbe($("du_" + id), w - start);
      $("du_" + id + "2").textContent = vz(p) + zahl(p) + " %"; farbe($("du_" + id + "2"), p);
      return w;
    };
    var x = feld("eigen", a && a.wert, a ? S.daten.eigen.start_kapital : 1);
    var y = feld("kopie", b && b.wert, b ? S.daten.kopie.start_kapital : 1);
    var z = feld("halten", a && a.halten, a ? S.daten.eigen.start_kapital : 1);
    var best = Math.max(x || -1, y || -1, z || -1);
    ["eigen", "kopie", "halten"].forEach(function (id, i) { $("kr_" + id).textContent = [x, y, z][i] === best && best > 0 ? "👑 vorne" : ""; });
  }
  setInterval(zeigeDuell, 1000);

  /* ---------- Trader-Liste ---------- */
  function usd(n) { return n >= 1e6 ? (n / 1e6).toLocaleString("de-DE", {maximumFractionDigits: 1}) + " Mio. $" : Math.round(n / 1e3) + " Tsd. $"; }
  function zeigeTrader() {
    var k = S.daten.kopie;
    if (!k || !k.trader) { $("tr_tab").innerHTML = '<tr><td colspan="5" class="muted">Die Liste wird beim nächsten Bot-Lauf geladen.</td></tr>'; return; }
    $("tr_info").textContent = "Liste vom " + zeit(k.liste_zeit) + " · Positionen von " + zeit(k.letzter_lauf);
    $("tr_konsens").innerHTML = NAMEN.map(function (n) {
      var c = k.coins[n], s = c && c.konsens; if (!s) return "";
      var klasse = s.long > s.short ? "a" : (s.short > s.long ? "b" : "");
      return '<span class="tf ' + klasse + '">' + n + ": " + s.long + " Long / " + s.short + " Short</span>";
    }).join("");
    $("tr_tab").innerHTML = k.trader.map(function (t, i) {
      var pos = t.pos ? Object.keys(t.pos).map(function (n) {
        var p = t.pos[n];
        return '<span class="tf ' + (p.r === "LONG" ? "a" : "b") + '">' + n + " " + (p.r === "LONG" ? "▲" : "▼") + (p.hebel ? " " + p.hebel + "x" : "") + "</span>";
      }).join(" ") : "";
      var name = t.name || (t.adresse.slice(0, 6) + "…" + t.adresse.slice(-4));
      return '<tr><td data-l="Platz">' + (i + 1) + '</td><td data-l="Trader"><b>' + name + '</b></td><td data-l="Konto" class="num">' + usd(t.konto) +
        '</td><td data-l="Gewinn 30 Tage" class="num up">+' + usd(t.monat_gewinn) + " (" + zahl(t.monat_roi * 100) + ' %)</td><td data-l="Positionen jetzt">' + (pos || '<span class="muted">keine in BTC/ETH/XRP</span>') + "</td></tr>";
    }).join("");
  }

  /* ---------- Benachrichtigungen ---------- */
  function text(t) {
    var a = t.art, h = (t.hebel || 1) + "x";
    if (a === "Liquidation") return "💥 " + t.coin + " liquidiert – Einsatz weg";
    if (a === "Investiert") return "📈 " + t.coin + " investiert (ohne Hebel) bei " + kurs(t.preis);
    if (a === "Investment verkauft") return "📈 " + t.coin + " Investment verkauft" + (t.ergebnis !== undefined ? ": " + vz(t.ergebnis) + eur(t.ergebnis) : "");
    if (a.indexOf(" Stop-Loss") > 0 || a.indexOf(" Trailing-Stop") > 0) return "🛑 " + t.coin + " " + (a.indexOf("Short") === 0 ? "SHORT" : "LONG") + (a.indexOf("Trailing") > 0 ? " Trailing-Stop" : " Stop-Loss") + (t.ergebnis !== undefined ? ": " + vz(t.ergebnis) + eur(t.ergebnis) : "");
    if (a.indexOf("eröffnet") > 0) return (a.indexOf("Long") === 0 ? "🟢 " + t.coin + " LONG " : "🔴 " + t.coin + " SHORT ") + h + " bei " + kurs(t.preis);
    return "⚪ " + t.coin + " " + (a.indexOf("Short") === 0 ? "SHORT" : "LONG") + " geschlossen" + (t.ergebnis !== undefined ? ": " + vz(t.ergebnis) + eur(t.ergebnis) : "");
  }
  function sammle() {
    var out = [];
    [["eigen", "🧠 Mein Bot"], ["kopie", "👑 Top-Trader"]].forEach(function (q) {
      var d = S.daten[q[0]]; if (!d) return;
      (d.trades || []).forEach(function (t) { out.push({id: q[0] + t.zeit + t.coin + t.art, zeit: Date.parse(t.zeit), quelle: q[1], text: text(t)}); });
      ((d.lernen && d.lernen.historie) || []).forEach(function (h) {
        if (h.wechsel) out.push({id: "lern" + h.zeit, zeit: Date.parse(h.zeit), quelle: q[1], text: "🧠 Hat gelernt: jetzt EMA " + h.aktiv.schnell + "/" + h.aktiv.langsam + ", " + h.aktiv.einstieg + " von 3 Charts" + (h.aktiv.stop ? ", Stop " + h.aktiv.stop.toLocaleString("de-DE") + "× ATR" : "")});
      });
    });
    return out.sort(function (a, b) { return b.zeit - a.zeit; }).slice(0, 50);
  }
  function pruefeEreignisse() {
    E.liste = sammle();
    var ids = E.liste.map(function (e) { return e.id; });
    if (E.bekannt) {
      E.liste.filter(function (e) { return E.bekannt.indexOf(e.id) < 0; }).reverse().forEach(melde);
    }
    E.bekannt = (E.bekannt || []).concat(ids.filter(function (i) { return !E.bekannt || E.bekannt.indexOf(i) < 0; }));
    zeigeGlocke();
  }
  function zeigeGlocke() {
    var neu = E.liste.filter(function (e) { return e.zeit > E.gelesen; }).length, b = $("g_n");
    b.textContent = neu > 9 ? "9+" : neu; b.style.display = neu ? "block" : "none";
    $("np_liste").innerHTML = E.liste.length ? E.liste.map(function (e) {
      return '<div class="ev' + (e.zeit > E.gelesen ? " neu" : "") + '">' + e.text + '<div class="ks">' + e.quelle + " · " + zeit(e.zeit) + "</div></div>";
    }).join("") : '<div class="ks">Noch keine Ereignisse.</div>';
  }
  var ton = null;
  function piep() {
    if (!E.ton) return;
    try {
      ton = ton || new (window.AudioContext || window.webkitAudioContext)();
      [0, 0.15].forEach(function (v, i) {
        var o = ton.createOscillator(), g = ton.createGain();
        o.frequency.value = i ? 1320 : 880; g.gain.value = 0.08;
        o.connect(g); g.connect(ton.destination);
        o.start(ton.currentTime + v); o.stop(ton.currentTime + v + 0.12);
      });
    } catch (e) {}
  }
  function melde(e) {
    var t = document.createElement("div");
    t.className = "toast"; t.innerHTML = "<b>" + e.text + '</b><div class="ks">' + e.quelle + "</div>";
    $("toasts").appendChild(t);
    setTimeout(function () { t.remove(); }, 7000);
    piep();
    if (E.system && hatSystem && Notification.permission === "granted") {
      try { new Notification("Krypto-Bot · " + e.quelle, {body: e.text}); } catch (x) {}
    }
  }
  function zeigeSchalter() {
    var a = $("sw_ton"); a.textContent = E.ton ? "An" : "Aus"; a.classList.toggle("an", E.ton);
    var b = $("sw_sys"), info = $("sw_sys_txt");
    if (!hatSystem) { b.textContent = "Nicht möglich"; b.disabled = true; info.textContent = "Dieser Browser kann das nicht – nimm ntfy (unten)."; return; }
    var an = E.system && Notification.permission === "granted";
    b.textContent = an ? "An" : "Aus"; b.classList.toggle("an", an);
    info.textContent = Notification.permission === "denied" ? "Im Browser blockiert – in den Einstellungen erlauben." : "Solange die App geöffnet ist.";
  }
  $("glocke").onclick = function () {
    var p = $("npanel"); p.classList.toggle("auf");
    if (p.classList.contains("auf")) { setTimeout(function () { E.gelesen = Date.now(); L.set("gelesen", E.gelesen); zeigeGlocke(); }, 1500); }
    if (ton && ton.state === "suspended") ton.resume();
  };
  $("np_zu").onclick = function () { $("npanel").classList.remove("auf"); };
  $("sw_ton").onclick = function () { E.ton = !E.ton; L.set("ton", E.ton); zeigeSchalter(); if (E.ton) piep(); };
  $("sw_sys").onclick = function () {
    if (!hatSystem) return;
    if (E.system && Notification.permission === "granted") { E.system = false; L.set("system", false); zeigeSchalter(); return; }
    Notification.requestPermission().then(function (p) {
      E.system = p === "granted"; L.set("system", E.system); zeigeSchalter();
      if (E.system) new Notification("Krypto-Bot", {body: "Benachrichtigungen sind an ✅"});
    });
  };
  $("np_topic").value = L.get("topic", "");
  $("np_topic").oninput = function () { L.set("topic", this.value.trim()); };
  $("np_ntfy").onclick = function () {
    var t = $("np_topic").value.trim();
    window.open(t ? "https://ntfy.sh/" + encodeURIComponent(t) : "https://ntfy.sh/", "_blank");
  };
  document.addEventListener("click", function () { if (ton && ton.state === "suspended") ton.resume(); }, {once: true});

  zeigeMenu(); zeigeSchalter(); zeigeGlocke();
  if (S.modus === "kopie") S.letzterLauf = "";
  ladeDepot();
})();
