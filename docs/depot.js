/* Zusatz zur App: Symbol-Menüs in der Kopfzeile
   💼 = Was der Bot gerade hält (live: Coins, Positionen, Bargeld, Verteilung)
   🤖 = Fragen vom Bot (z. B. "Darf ich XRP löschen?") – Antwort nur mit deinem Code
   📰 = Markt-Stimmung + Nachrichten (und ob der Bot sie nutzt) */
(function () {
  // SHA-256 von "kb-code:" + Code. Der Code selbst steht nirgends im Programm.
  var CODE_HASH = "307e586ce1c07edc9b25b861c7fa5daa5042c6e974ef59aaa26cf1d5dc846daa";
  var LS_ANTW = "kb_antworten", LS_SPERRE = "kb_code_sperre";
  var FARBEN = ["#3b82f6", "#f59e0b", "#00e396", "#c084fc", "#ff4d6d", "#22d3ee", "#a3e635", "#f472b6"];
  var offen = null, fehlversuche = 0, frageKey = "";
  var NEWS = {daten: null, zeit: 0, laedt: false};
  var SYMS = {depot: "sym_depot", frage: "sym_frage", news: "sym_news"};

  function lies(k, std) { try { var v = JSON.parse(localStorage.getItem(k) || "null"); return v === null ? std : v; } catch (e) { return std; } }
  function schreib(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  function esc(s) { return String(s === undefined || s === null ? "" : s).replace(/[&<>"]/g, function (z) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[z]; }); }
  function proz(x) { var p = x * 100; return '<b class="num ' + (p >= 0 ? "up" : "down") + '">' + vz(p) + zahl(p) + " %</b>"; }
  function geld(x) { return '<b class="num ' + (x >= 0 ? "up" : "down") + '">' + vz(x) + eur(x) + "</b>"; }
  function stilName(s) { return (typeof STIL !== "undefined" && STIL[s]) || s; }

  var css = document.createElement("style");
  css.textContent =
    ".kbsym{position:relative;z-index:902;background:var(--card);border:1px solid var(--line);color:var(--text);border-radius:99px;padding:4px 10px;font-size:15px;line-height:1.2;cursor:pointer;touch-action:manipulation}" +
    ".kbsym.an{border-color:var(--blue);background:rgba(59,130,246,.18)}" +
    ".kbbadge{display:none;position:absolute;top:-6px;right:-6px;min-width:18px;height:18px;padding:0 5px;border-radius:9px;background:var(--down);color:#fff;font-size:11px;font-weight:800;line-height:18px;text-align:center}" +
    ".kbsym.frage .kbbadge{display:block}.kbsym.frage{animation:kbpuls 1.6s infinite}" +
    "@keyframes kbpuls{0%,100%{box-shadow:0 0 0 0 rgba(255,77,109,.55)}50%{box-shadow:0 0 0 7px rgba(255,77,109,0)}}" +
    ".kbhinter{display:none;position:fixed;inset:0;z-index:900;background:rgba(3,6,12,.45)}.kbhinter.an{display:block}" +
    ".kbmenu{display:none;position:fixed;z-index:901;top:calc(env(safe-area-inset-top) + 58px);right:max(10px,env(safe-area-inset-right));" +
    "width:min(470px,calc(100vw - 20px));max-height:calc(100vh - env(safe-area-inset-top) - 76px);overflow-y:auto;-webkit-overflow-scrolling:touch;" +
    "background:var(--card2);border:1px solid var(--line);border-radius:18px;box-shadow:0 18px 50px rgba(0,0,0,.6);padding:14px 14px 16px;transform-origin:top right}" +
    ".kbmenu.an{display:block;animation:kbauf .16s ease-out}@keyframes kbauf{from{opacity:0;transform:scale(.94) translateY(-6px)}to{opacity:1;transform:none}}" +
    ".kbm-kopf{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:10px}.kbm-kopf b{font-size:17px}" +
    ".kbm-zu{background:none;border:1px solid var(--line);color:var(--muted);border-radius:99px;width:30px;height:30px;font-size:15px;cursor:pointer}" +
    ".kbsum{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px}.kbsum>div{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:8px 10px}" +
    ".kbsum .lbl{font-size:11px}.kbsum .kv{font-size:19px;font-weight:800;margin-top:2px}" +
    ".kbbar{display:flex;height:14px;border-radius:7px;overflow:hidden;background:var(--card);border:1px solid var(--line);margin:6px 0 6px}" +
    ".kbbar i{display:block;height:100%}.kbleg{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--muted);margin-bottom:12px}" +
    ".kbleg span:before{content:'';display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;background:var(--f)}" +
    ".kbcoin{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--f);border-radius:12px;padding:9px 11px;margin-bottom:8px}" +
    ".kbcoin .kk{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:4px}" +
    ".kbcoin .kk b{font-size:16px}.kbcoin .kk>.num{white-space:nowrap}.kbcoin .st{font-size:12px;color:var(--muted);margin-left:6px}" +
    ".kbz{display:flex;justify-content:space-between;gap:8px;font-size:13px;padding:3px 0;border-top:1px dashed rgba(125,135,153,.18)}" +
    ".kbz:first-of-type{border-top:0}.kbz .r{text-align:right}.kbklein{font-size:12px;color:var(--muted);line-height:1.45}" +
    ".kbabschnitt{margin-top:12px;padding-top:10px;border-top:1px solid var(--line)}.kbabschnitt h4{margin:0 0 6px;font-size:14px}" +
    ".kbfrage{font-size:17px;font-weight:800;line-height:1.35;margin:2px 0 8px}" +
    ".kbvgl{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0}.kbvgl>div{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:8px 10px;font-size:13px;line-height:1.5}" +
    ".kbvgl .lbl{font-size:11px}.kbvgl b.kn{font-size:16px}" +
    ".kbcode{display:flex;gap:8px;align-items:center;margin:12px 0 6px}" +
    ".kbcode input{flex:1;min-width:0;background:var(--card);border:1px solid var(--line);color:var(--text);border-radius:12px;padding:11px 12px;font-size:22px;letter-spacing:10px;text-align:center;font-family:inherit}" +
    ".kbcode input:focus{outline:none;border-color:var(--blue)}.kbcode input::placeholder{letter-spacing:1px;font-size:16px}" +
    ".kbknoepfe{display:flex;gap:8px;margin-top:8px}.kbknoepfe button{flex:1;border-radius:12px;padding:11px 8px;font-size:15px;font-weight:800;font-family:inherit;cursor:pointer;border:1px solid}" +
    ".kbja{background:rgba(0,227,150,.14);border-color:rgba(0,227,150,.5)!important;color:var(--up)}" +
    ".kbnein{background:rgba(255,77,109,.12);border-color:rgba(255,77,109,.5)!important;color:var(--down)}" +
    ".kbgrau{background:transparent;border-color:var(--line)!important;color:var(--muted);font-weight:600!important}" +
    ".kbfehler{min-height:18px;font-size:13px;color:var(--down);font-weight:700}.kbok{color:var(--up)}" +
    ".kbleer{text-align:center;padding:16px 6px;font-size:15px;line-height:1.5}" +
    ".kbverb{background:var(--card);border:1px solid rgba(59,130,246,.45);border-radius:14px;padding:11px 12px;margin:4px 0 12px}" +
    ".kbverb h4{margin:0 0 6px;font-size:15px}.kbverb ol{margin:6px 0 8px 18px;padding:0;font-size:13px;line-height:1.5}" +
    ".kbverb input{width:100%;box-sizing:border-box;background:var(--bg);border:1px solid var(--line);color:var(--text);border-radius:10px;padding:10px;font-size:14px;font-family:inherit;margin:6px 0}" +
    ".kblink{display:block;text-align:center;text-decoration:none;border-radius:12px;padding:10px;font-weight:800;font-size:14px;background:rgba(59,130,246,.16);border:1px solid rgba(59,130,246,.5);color:var(--text)}" +
    ".kbblau{background:rgba(59,130,246,.2);border-color:rgba(59,130,246,.6)!important;color:var(--text)}" +
    ".kbfuss{margin-top:12px;font-size:12px;color:var(--muted);display:flex;justify-content:space-between;gap:8px;align-items:center}" +
    ".kbfuss button{background:none;border:0;color:var(--muted);text-decoration:underline;font-size:12px;cursor:pointer;padding:0}" +
    ".kbgauge{position:relative;height:12px;border-radius:6px;background:linear-gradient(90deg,#ff4d6d,#f59e0b 35%,#7d8799 50%,#a3e635 65%,#00e396);margin:8px 0 4px}" +
    ".kbgauge i{position:absolute;top:-4px;width:4px;height:20px;margin-left:-2px;border-radius:2px;background:#fff;box-shadow:0 0 0 2px rgba(0,0,0,.5)}" +
    ".kbskala{display:flex;justify-content:space-between;font-size:11px;color:var(--muted)}" +
    ".kbspark{display:flex;align-items:flex-end;gap:2px;height:34px;margin:8px 0 2px}.kbspark i{flex:1;border-radius:2px 2px 0 0;min-height:2px}" +
    ".kbregel{display:flex;justify-content:space-between;gap:8px;font-size:13px;padding:6px 8px;border-radius:10px;border:1px solid var(--line);margin-top:6px}" +
    ".kbregel.an{border-color:rgba(0,227,150,.55);background:rgba(0,227,150,.08)}" +
    ".kbchips{display:grid;grid-template-columns:1fr 1fr;gap:6px}.kbchip.breit{grid-column:1/-1}.kbchip{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:6px 9px;font-size:13px;line-height:1.35}" +
    ".kbnews{display:block;text-decoration:none;color:var(--text);padding:8px 2px;border-top:1px dashed rgba(125,135,153,.2);font-size:14px;line-height:1.35}" +
    ".kbnews .kbklein{display:block;margin-top:2px}.kbtag{display:inline-block;font-size:11px;font-weight:700;border:1px solid var(--line);border-radius:6px;padding:0 5px;margin-left:4px}" +
    ".kbfort{height:8px;border-radius:4px;background:var(--card);border:1px solid var(--line);overflow:hidden;margin:6px 0 2px}.kbfort i{display:block;height:100%;background:var(--blue)}" +
    ".kbwackeln{animation:kbwk .35s}@keyframes kbwk{25%{transform:translateX(-8px)}75%{transform:translateX(8px)}}";
  document.head.appendChild(css);

  var hinter = document.createElement("div"); hinter.className = "kbhinter"; hinter.id = "kbhinter";
  var menu = document.createElement("div"); menu.className = "kbmenu"; menu.id = "kbmenu";
  menu.setAttribute("role", "dialog");
  menu.innerHTML = '<div class="kbm-kopf"><b id="kbm_titel"></b><button class="kbm-zu" id="kbm_zu" aria-label="Schließen">&#10005;</button></div><div id="kbm_inhalt"></div>';
  document.body.appendChild(hinter); document.body.appendChild(menu);

  function symbole() {
    var rechts = document.querySelector("header .right");
    if (!rechts || $("sym_depot")) return;
    rechts.insertAdjacentHTML("afterbegin",
      '<button class="kbsym" id="sym_depot" aria-label="Was der Bot hält" title="Was der Bot hält">&#128188;</button>' +
      '<button class="kbsym" id="sym_frage" aria-label="Fragen vom Bot" title="Fragen vom Bot">&#129302;<span class="kbbadge" id="frage_badge">1</span></button>' +
      '<button class="kbsym" id="sym_news" aria-label="Markt-Stimmung und Nachrichten" title="Markt-Stimmung und Nachrichten">&#128240;</button>');
    $("sym_depot").onclick = function (e) { e.stopPropagation(); umschalten("depot"); };
    $("sym_news").onclick = function (e) { e.stopPropagation(); umschalten("news"); };
    $("sym_frage").onclick = function (e) { e.stopPropagation(); umschalten("frage"); };
    var karte = $("k_wert") && $("k_wert").parentNode;
    if (karte) { karte.style.cursor = "pointer"; karte.title = "Antippen: was der Bot gerade hält"; karte.onclick = function () { umschalten("depot"); }; }
  }

  function umschalten(was) { if (offen === was) zu(); else auf(was); }
  function auf(was) {
    offen = was; frageKey = "";
    var sym = $(SYMS[was]), r = sym ? sym.getBoundingClientRect() : null;
    menu.style.top = r ? Math.max(10, Math.round(r.bottom + 8)) + "px" : "";
    menu.style.maxHeight = r ? "calc(100vh - " + Math.round(r.bottom + 20) + "px)" : "";
    hinter.classList.add("an"); menu.classList.remove("an"); void menu.offsetWidth; menu.classList.add("an");
    Object.keys(SYMS).forEach(function (k) { if ($(SYMS[k])) $(SYMS[k]).classList.toggle("an", k === was); });
    if (was === "news") ladeNews(false);
    zeichne(true);
    menu.scrollTop = 0;
  }
  function zu() {
    offen = null; hinter.classList.remove("an"); menu.classList.remove("an");
    Object.keys(SYMS).forEach(function (k) { if ($(SYMS[k])) $(SYMS[k]).classList.remove("an"); });
  }
  hinter.onclick = zu; $("kbm_zu").onclick = zu;
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && offen) zu(); });

  /* ---------- 💼 Was der Bot hält ---------- */
  function depotHtml() {
    var d = S.depot, w = d && liveWerte();
    if (!d || !w) return '<div class="kbleer muted">Daten werden geladen …</div>';
    var namen = Object.keys(d.coins).filter(function (n) { return d.coins[n].aktiv !== false; });
    var teile = [], karten = [], imMarkt = 0, bargeld = 0, topf = 0;
    namen.forEach(function (n, i) {
      var c = d.coins[n], p = S.px[n] || c.preis, wert = coinWert(c, p), f = FARBEN[i % FARBEN.length], z = [];
      teile.push({n: n, w: wert, f: f});
      if (c.pos) {
        var pos = c.pos, g = gewinn(pos, p) - (pos.einsatz - pos.marge), pw = Math.max(0, pos.marge + gewinn(pos, p));
        imMarkt += pw;
        z.push('<div class="kbz"><span>' + (pos.richtung === "LONG" ? '<b class="up">&#9650; LONG</b>' : '<b class="down">&#9660; SHORT</b>') + " " + pos.hebel + "x · Einsatz " + eur(pos.einsatz) +
          (pos.stop ? '<br><span class="kbklein">Stop-Loss ' + kurs(pos.stop) + "</span>" : "") + '</span><span class="r">' + eur(pw) + "<br>" + geld(g) + "</span></div>");
      }
      if (c.invest) {
        var iw = c.invest.menge * p, ig = iw - c.invest.einsatz;
        imMarkt += iw;
        z.push('<div class="kbz"><span>&#128200; Investiert: ' + c.invest.menge.toLocaleString("de-DE", {maximumFractionDigits: c.invest.menge < 1 ? 6 : 2}) + " " + esc(n) +
          '<br><span class="kbklein">gekauft für ' + eur(c.invest.einsatz) + " · ohne Hebel</span></span>" + '<span class="r">' + eur(iw) + "<br>" + geld(ig) + "</span></div>");
      }
      if (c.cash > 0.5) { bargeld += c.cash; z.push('<div class="kbz"><span>&#128182; Bargeld' + (c.stil === "abwarten" ? " (liegt sicher)" : " (wartet auf Einstieg)") + '</span><span class="r num">' + eur(c.cash) + "</span></div>"); }
      if ((c.gespart || 0) > 0.5) { topf += c.gespart; z.push('<div class="kbz"><span>&#128176; Spartopf</span><span class="r num">' + eur(c.gespart) + "</span></div>"); }
      if (c.pleite) z.push('<div class="kbz"><span class="down">&#128128; liquidiert – Einsatz weg</span><span></span></div>');
      if (!z.length) z.push('<div class="kbz"><span class="muted">' + (d.kasse !== undefined ? "gerade kein Geld drin" + (c.stil === "abwarten" ? " – wartet ab" : " – wartet auf ein Signal") : "nichts") + '</span><span></span></div>');
      karten.push('<div class="kbcoin" style="--f:' + f + '"><div class="kk"><span><b>' + esc(n) + '</b><span class="st">' + esc(c.name || "") +
        (d.stil_lernen && c.stil ? " · " + stilName(c.stil) : "") + (c.probe ? " · &#129514; Probe mit 100 €" : "") + (c.vollgas ? " · &#128293; Vollgas" : "") + (d.kasse !== undefined && c.chance !== undefined && !c.probe && !c.vollgas ? " · Chance " + (c.chance >= 0.7 ? "groß" : c.chance >= 0.4 ? "mittel" : "klein") : "") + '</span></span><span class="num"><b>' + eur(wert) + '</b> <span class="muted" style="font-size:12px">' +
        (w.wert > 0 ? Math.round(wert / w.wert * 100) : 0) + " %</span></span></div>" + z.join("") + "</div>");
    });
    var frei = d.frei && d.frei.cash > 0.5 ? d.frei.cash : 0;
    if (frei) { teile.push({n: "Frei", w: frei, f: "#7d8799"}); bargeld += frei; }
    var kasse = d.kasse !== undefined ? d.kasse : null;
    if (kasse !== null && kasse > 0.5) { teile.push({n: "Kasse", w: kasse, f: "#7d8799"}); bargeld += kasse; }
    teile = teile.filter(function (t) { return t.w > 0.5; });
    var summe = teile.reduce(function (a, t) { return a + t.w; }, 0) || 1;
    var plus = w.wert - d.start_kapital;
    var html = '<div class="kbsum"><div><div class="lbl">Gesamtwert</div><div class="kv num">' + eur(w.wert) + '</div><div class="kbklein">Start ' + eur(d.start_kapital) + "</div></div>" +
      '<div><div class="lbl">Gewinn / Verlust</div><div class="kv">' + geld(plus) + '</div><div class="kbklein">' + proz(plus / d.start_kapital) + " seit Start</div></div></div>" +
      '<div class="lbl">Wo das Geld steckt</div><div class="kbbar">' + teile.map(function (t) { return '<i style="background:' + t.f + ";width:" + (t.w / summe * 100).toFixed(2) + '%"></i>'; }).join("") + "</div>" +
      '<div class="kbleg">' + teile.map(function (t) { return '<span style="--f:' + t.f + '">' + esc(t.n) + " " + Math.round(t.w / summe * 100) + " %</span>"; }).join("") + "</div>" +
      '<div class="kbklein" style="margin:-4px 0 10px">Im Markt: <b>' + eur(imMarkt) + "</b> · Bargeld: <b>" + eur(bargeld) + "</b>" + (topf ? " · Spartopf: <b>" + eur(topf) + "</b>" : "") + "</div>" +
      (kasse !== null ? '<div class="kbcoin" style="--f:#7d8799"><div class="kk"><span><b>&#128182; Kasse</b><span class="st">für alle Coins</span></span><span class="num"><b>' + eur(kasse) + '</b> <span class="muted" style="font-size:12px">' +
        (w.wert > 0 ? Math.round(kasse / w.wert * 100) : 0) + ' %</span></span></div><div class="kbklein">Der Bot nimmt sich hier pro Trade so viel, wie die Chance hergibt: ab ' + eur(d.min_einsatz || 100) +
        " zum Ausprobieren bis " + Math.round((d.max_anteil || 0.6) * 100) + " % vom Depot (" + eur(w.wert * (d.max_anteil || 0.6)) + ") bei einer großen Chance.</div></div>" : "") +
      karten.join("") +
      (frei ? '<div class="kbcoin" style="--f:#7d8799"><div class="kk"><span><b>Frei</b><span class="st">noch keinem Coin zugeteilt</span></span><span class="num"><b>' + eur(frei) + "</b></span></div>" +
        '<div class="kbklein">Geld von einem gelöschten Coin – bekommt der nächste neue Coin.</div></div>' : "");
    html += auswahlHtml(d);
    var alter = d.letzter_lauf ? Math.max(0, Math.round((Date.now() - Date.parse(d.letzter_lauf)) / 60000)) : null;
    html += '<div class="kbklein" style="margin-top:10px">Kurse live · letzter Bot-Lauf ' + (alter === null ? "–" : "vor " + alter + " Min.") + (S.modus === "kopie" ? " · Top-Trader-Bot" : "") + "</div>";
    return html;
  }

  function testText(t, tage) {
    if (!t || t.pruef === undefined) return "";
    return stilName(t.stil) + " · letzte " + tage + " Tage " + proz(t.pruef - 1);
  }
  function auswahlHtml(d) {
    var a = d.coin_auswahl; if (!a || S.modus === "kopie") return "";
    var tage = (d.vorschlag && d.vorschlag.pruef_tage) || Math.round((d.lernen && d.lernen.pruef_tage) || 0);
    var z = Object.keys(a.portfolio || {}).map(function (n) { return '<div class="kbz"><span><b>' + esc(n) + '</b> <span class="kbklein">im Portfolio</span></span><span class="r">' + testText(a.portfolio[n], tage) + "</span></div>"; });
    (a.kandidaten || []).forEach(function (k) {
      z.push('<div class="kbz"><span><b>' + esc(k.sym) + '</b> <span class="kbklein">neu geprüft</span></span><span class="r">' + (k.q !== undefined ? testText(k, tage) : '<span class="muted">' + esc(k.grund || "–") + "</span>") + "</span></div>");
    });
    return '<div class="kbabschnitt"><h4>&#128270; Coins, die der Bot selbst prüft</h4><div class="kbklein" style="margin-bottom:6px">' + esc(a.entscheidung || "") +
      " · geprüft " + zeit(a.zeit) + "</div>" + z.join("") +
      '<div class="kbklein" style="margin-top:6px">Er nimmt selbst neue Coins auf (höchstens ' + (a.max || 5) + "), wenn sie im Test Gewinn gebracht hätten. " + (a.selbst ? "Schwache Coins tauscht er selbst gegen bessere aus (höchstens 1x am Tag)." : "Löschen nur mit deinem Ja + Code (&#129302; oben).") + "</div></div>";
  }

  /* ---------- 🔔 Fragen vom Bot ---------- */
  function vorschlag() { var d = S.daten && S.daten.eigen; return d && d.vorschlag; }
  function antworten() {                    // nur Antworten, die wirklich beim Bot angekommen sind
    var alle = lies(LS_ANTW, {}), gut = {};
    Object.keys(alle).forEach(function (k) { if (alle[k] && alle[k].issue) gut[k] = alle[k]; });
    return gut;
  }
  function repo() {
    return location.hostname.slice(-10) === ".github.io"
      ? [location.hostname.split(".")[0], location.pathname.split("/")[1] || "krypto-bot"] : ["botlife67", "krypto-bot"];
  }
  function verbunden() { return !!(window.kbGithub && kbGithub.schluessel()); }
  function senden(v, antwort) {             // geht direkt aus der App an den Bot – keine GitHub-Seite
    if (!window.kbGithub) return Promise.reject({text: "App bitte neu laden."});
    if (antwort === "ja") return window.kbPortfolio(v.neue_liste);
    return kbGithub.sende("Portfolio: behalten " + v.coin, "Antwort aus deiner Krypto-Bot-App: " + v.coin + " behalten.");
  }
  function verbindenHtml() {
    return '<div class="kbverb"><h4>&#128273; App einmal mit dem Bot verbinden</h4>' +
      '<div class="kbklein">Damit deine Antworten direkt aus der App beim Bot ankommen. Nur einmal pro Gerät, ca. 1 Minute:</div>' +
      "<ol><li>Auf „Schlüssel erstellen“ tippen – GitHub ist schon ausgefüllt. Fragt GitHub nach einem Bestätigungs-Code, kommt der per E-Mail.</li>" +
      "<li>Bei <b>Repository access</b> → <b>Only select repositories</b> → <b>krypto-bot</b> wählen.</li>" +
      "<li>Ganz unten <b>Generate token</b> tippen und den Schlüssel kopieren.</li>" +
      "<li>Hier einfügen und „Verbinden“ tippen.</li></ol>" +
      '<a class="kblink" id="kb_vorlage" target="_blank" rel="noopener" href="' + esc(window.kbGithub ? kbGithub.vorlage() : "#") + '">&#128273; Schlüssel erstellen</a>' +
      '<input id="kb_schluessel" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Schlüssel hier einfügen (github_pat_…)">' +
      '<div class="kbfehler" id="kb_vstatus"></div>' +
      '<div class="kbknoepfe" style="margin-top:2px"><button class="kbblau" id="kb_verbinden">Verbinden</button></div>' +
      '<div class="kbklein" style="margin-top:8px">Der Schlüssel bleibt nur auf diesem Gerät, darf nur Aufträge (Issues) in deinem krypto-bot anlegen und läuft nach 1 Jahr ab.</div></div>';
  }
  function fussHtml() {
    return verbunden() ? '<div class="kbfuss"><span>&#128273; App ist mit dem Bot verbunden (dieses Gerät)</span><button id="kb_trennen">Trennen</button></div>' : "";
  }
  function frageHtml() {
    var v = vorschlag(), oben = verbunden() ? "" : verbindenHtml();
    var ca = S.daten && S.daten.eigen && S.daten.eigen.coin_auswahl;
    if (!v && ca && ca.selbst) return '<div class="kbleer">&#129302; Der Bot entscheidet selbst.<br><span class="kbklein">Er nimmt neue Coins auf und tauscht schwache aus, ohne zu fragen (höchstens 1x am Tag).' +
      (ca.entscheidung ? "<br>Zuletzt: " + esc(ca.entscheidung) : "") + "</span></div>" + fussHtml();
    if (!v) return oben + '<div class="kbleer">&#9989; Keine offenen Fragen.<br><span class="kbklein">Bevor der Bot einen Coin löscht, fragt er dich hier. Du antwortest mit deinem Code.</span></div>' + fussHtml();
    var a = antworten()[v.id];
    if (a) {
      return '<div class="kbfrage">' + (a.antwort === "ja" ? "&#9989; Du hast erlaubt: " + esc(v.coin) + " raus, " + esc(v.ersatz) + " rein." : "&#9995; Du hast Nein gesagt: " + esc(v.coin) + " bleibt.") + "</div>" +
        '<div class="kbklein" id="kb_astatus">&#10003; Deine Antwort ist beim Bot angekommen. Er setzt sie in 1–2 Minuten um – dann verschwindet die Frage hier.</div>' + fussHtml();
    }
    var d = S.daten.eigen, c = d.coins[v.coin], wert = c ? coinWert(c, S.px[v.coin] || c.preis) : 0;
    var karte = function (titel, sym, t) {
      return '<div><div class="lbl">' + titel + '</div><b class="kn">' + esc(sym) + "</b> " + esc(stilName(t.stil)) +
        '<br><span class="muted">Lernphase (' + v.lern_tage + " T.)</span> " + proz(t.lern - 1) + '<br><span class="muted">Prüfphase (' + v.pruef_tage + " T.)</span> " + proz(t.pruef - 1) + "</div>";
    };
    return oben + '<div class="kbfrage">&#129302; Darf ich <b>' + esc(v.coin) + "</b> (" + esc(v.coin_name || "") + ") aus deinem Portfolio löschen?</div>" +
      "<div>Stattdessen möchte ich <b>" + esc(v.ersatz) + "</b> (" + esc(v.ersatz_name || "") + ") nehmen – er hat in meinen Tests klar besser abgeschnitten:</div>" +
      '<div class="kbvgl">' + karte("raus", v.coin, v.coin_test) + karte("rein", v.ersatz, v.ersatz_test) + "</div>" +
      '<div class="kbklein">Bei Ja verkauft der Bot alles von ' + esc(v.coin) + " (gerade " + eur(wert) + ") und " + esc(v.ersatz) + " bekommt das Geld. Bei Nein bleibt alles, und ich frage 14 Tage lang nicht nochmal.</div>" +
      (oben ? '<div class="kbklein" style="margin-top:10px">&#11014;&#65039; Zum Antworten bitte zuerst oben die App verbinden.</div>' :
      '<div class="kbcode"><input id="kb_code" type="password" inputmode="numeric" pattern="[0-9]*" maxlength="4" autocomplete="off" placeholder="Dein Code" aria-label="Code"></div>' +
      '<div class="kbfehler" id="kb_fehler"></div>' +
      '<div class="kbknoepfe"><button class="kbja" id="kb_ja">&#9989; Ja, löschen</button><button class="kbnein" id="kb_nein">&#9995; Nein, behalten</button></div>' +
      '<div class="kbklein" style="margin-top:8px">Ohne dein Ja löscht der Bot nie etwas. Deine Antwort geht direkt aus der App an den Bot.</div>') + fussHtml();
  }
  function sperreRest() { var s = lies(LS_SPERRE, 0); return Math.max(0, Math.ceil((s - Date.now()) / 1000)); }
  function pruefeCode(code) {
    if (!window.crypto || !crypto.subtle) return Promise.reject("kein crypto");
    return crypto.subtle.digest("SHA-256", new TextEncoder().encode("kb-code:" + code)).then(function (b) {
      return Array.from(new Uint8Array(b)).map(function (x) { return x.toString(16).padStart(2, "0"); }).join("") === CODE_HASH;
    });
  }
  function antworte(antwort) {
    var v = vorschlag(), feld = $("kb_code"), fehler = $("kb_fehler");
    if (!v || !feld) return;
    var rest = sperreRest();
    if (rest) { fehler.textContent = "Zu viele falsche Versuche – bitte " + rest + " Sek. warten."; return; }
    var code = feld.value.replace(/\D/g, "");
    if (code.length !== 4) { fehler.textContent = "Bitte deinen 4-stelligen Code eingeben."; feld.focus(); return; }
    pruefeCode(code).then(function (ok) {
      if (!ok) {
        fehlversuche++;
        feld.value = ""; feld.classList.remove("kbwackeln"); void feld.offsetWidth; feld.classList.add("kbwackeln");
        if (fehlversuche >= 5) { fehlversuche = 0; schreib(LS_SPERRE, Date.now() + 30000); fehler.textContent = "5× falsch – 30 Sek. gesperrt."; }
        else fehler.textContent = "Falscher Code (" + fehlversuche + "/5).";
        return;
      }
      fehlversuche = 0;
      fehler.className = "kbfehler kbok"; fehler.textContent = "⏳ Wird an den Bot gesendet …";
      $("kb_ja").disabled = $("kb_nein").disabled = true;
      senden(v, antwort).then(function (is) {
        var alle = antworten(); alle[v.id] = {antwort: antwort, zeit: Date.now(), issue: is && is.number}; schreib(LS_ANTW, alle);
        frageKey = ""; zeichne(true); badge();
      }, function (e) {
        if ($("kb_ja")) $("kb_ja").disabled = $("kb_nein").disabled = false;
        fehler.className = "kbfehler"; fehler.textContent = (e && e.text) || "Senden hat nicht geklappt – bitte nochmal.";
        if (e && e.verbinden) { frageKey = ""; zeichne(true); }
      });
    }, function () { fehler.textContent = "Code-Prüfung geht hier nicht – bitte die App über den Link im Browser öffnen."; });
  }
  function frageKnoepfe() {
    var v = vorschlag();
    if ($("kb_verbinden")) {
      $("kb_verbinden").onclick = function () {
        var feld = $("kb_schluessel"), st = $("kb_vstatus"), k = feld.value.trim();
        st.className = "kbfehler";
        if (!/^(github_pat_|ghp_)[A-Za-z0-9_]{20,}$/.test(k)) { st.textContent = "Das sieht nicht wie ein GitHub-Schlüssel aus – er fängt mit github_pat_ an."; return; }
        st.className = "kbfehler kbok"; st.textContent = "⏳ Wird geprüft …"; $("kb_verbinden").disabled = true;
        kbGithub.pruefe(k).then(function () {
          kbGithub.setze(k); feld.value = ""; frageKey = ""; zeichne(true); badge();
        }, function (msg) {
          $("kb_verbinden").disabled = false; st.className = "kbfehler"; st.textContent = String(msg || "Hat nicht geklappt.");
        });
      };
    }
    if ($("kb_trennen")) $("kb_trennen").onclick = function () { kbGithub.setze(null); frageKey = ""; zeichne(true); };
    if ($("kb_ja")) {
      $("kb_ja").onclick = function () { antworte("ja"); };
      $("kb_nein").onclick = function () { antworte("nein"); };
      $("kb_code").onkeydown = function (e) { if (e.key === "Enter") e.preventDefault(); };
    }
    if ($("kb_astatus") && v && window.kbGithub) {
      var a = antworten()[v.id];
      kbGithub.issue(a.issue).then(function (i) {
        if (i && i.state === "closed" && $("kb_astatus")) $("kb_astatus").innerHTML = "&#9989; Erledigt – GitHub hat deine Antwort an den Bot übergeben. Beim nächsten Bot-Lauf ist die Frage weg.";
      }).catch(function () {});
    }
  }

  /* ---------- 📰 Markt-Stimmung + Nachrichten ---------- */
  function newsUrl() {
    try { if (typeof datenUrl === "function") return datenUrl().replace("data.json", "news.json"); } catch (e) {}
    return "news.json";
  }
  function ladeNews(still) {
    if (NEWS.laedt || (still && Date.now() - NEWS.zeit < 5 * 60000)) return;
    NEWS.laedt = true;
    fetch(newsUrl() + "?t=" + Date.now(), {cache: "no-store"}).then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(function (j) { NEWS.daten = j; NEWS.zeit = Date.now(); }, function () { NEWS.zeit = Date.now(); })
      .then(function () { NEWS.laedt = false; if (offen === "news") zeichne(true); });
  }
  function stimmungName(v) { return v <= 24 ? "Extreme Angst" : v <= 45 ? "Angst" : v <= 54 ? "Neutral" : v <= 74 ? "Gier" : "Extreme Gier"; }
  function stimmungFarbe(v) { return v <= 24 ? "#ff4d6d" : v <= 45 ? "#f59e0b" : v <= 54 ? "#7d8799" : v <= 74 ? "#a3e635" : "#00e396"; }
  function vorZeit(ts) {
    var m = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60));
    return m < 60 ? "vor " + m + " Min." : m < 1440 ? "vor " + Math.round(m / 60) + " Std." : "vor " + Math.round(m / 1440) + " Tg.";
  }
  function newsLaune(z) {
    if (!z || !z.anzahl) return '<span class="muted">&#128566; keine Nachrichten</span>';
    var g = z.score >= 0.2 ? "&#128512; eher gut" : z.score <= -0.2 ? "&#128543; eher schlecht" : "&#128528; gemischt";
    return "<b>" + g + '</b><span class="kbklein" style="display:block">' + z.gut + " gut · " + z.schlecht + " schlecht · " + z.anzahl + " Meldungen</span>";
  }
  function newsHtml() {
    var d = (S.daten && S.daten.eigen) || S.depot;
    if (!d) return '<div class="kbleer muted">Daten werden geladen …</div>';
    var st = d.stimmung, html = "";
    if (st) {
      var v = st.wert, verlauf = st.verlauf || [];
      var gestern = verlauf.length > 1 ? verlauf[verlauf.length - 2][1] : null, woche = verlauf.length > 7 ? verlauf[verlauf.length - 8][1] : null;
      html += '<div class="kbcoin" style="--f:' + stimmungFarbe(v) + '"><div class="kk"><span><b>Markt-Stimmung</b><span class="st">Fear &amp; Greed Index</span></span>' +
        '<span class="num"><b style="font-size:24px;color:' + stimmungFarbe(v) + '">' + v + '</b> <span class="muted">/ 100</span></span></div>' +
        '<div style="font-weight:800;font-size:15px">' + stimmungName(v) + "</div>" +
        '<div class="kbgauge"><i style="left:' + v + '%"></i></div><div class="kbskala"><span>Angst</span><span>Neutral</span><span>Gier</span></div>' +
        '<div class="kbspark" title="letzte 30 Tage">' + verlauf.map(function (x) { return '<i style="height:' + Math.max(3, x[1]) + "%;background:" + stimmungFarbe(x[1]) + '"></i>'; }).join("") + "</div>" +
        '<div class="kbklein">letzte 30 Tage' + (gestern !== null ? " · gestern " + gestern : "") + (woche !== null ? " · vor 7 Tagen " + woche : "") +
        ". Misst, ob die Leute gerade Angst haben oder gierig sind (Kurse, Schwankung, Google-Suchen, Social Media).</div></div>";
    } else {
      html += '<div class="kbcoin" style="--f:#7d8799"><div class="kbklein">Die Markt-Stimmung kommt mit dem nächsten Bot-Lauf.</div></div>';
    }
    // Hilft das dem Bot?
    var tab = (d.lernen && d.lernen.regel_tabelle) || [], regel = JSON.stringify(d.regel || {});
    html += '<div class="kbabschnitt"><h4>&#129504; Hilft das dem Bot?</h4><div class="kbklein">Der Bot hat mit der Stimmung der letzten ' + Math.round((d.lernen && (d.lernen.lern_tage + d.lernen.pruef_tage)) || 0) +
      " Tage nachgespielt, wie er gehandelt hätte. Er nutzt sie nur, wenn es in der Lern- <b>und</b> in der Prüfphase besser war. Die Zahlen = Ergebnis in der Prüfphase (" + Math.round((d.lernen && d.lernen.pruef_tage) || 0) + " Tage, die er vorher nicht gesehen hat).</div>";
    if (tab.length) {
      html += tab.map(function (r) {
        var an = JSON.stringify(r.regel || {}) === regel;
        return '<div class="kbregel' + (an ? " an" : "") + '"><span>' + (an ? "&#9989; " : "") + esc(r.text) + '</span><span class="r" style="white-space:nowrap">' + proz(r.pruef - 1) + "</span></div>";
      }).join("");
      html += '<div class="kbklein" style="margin-top:6px">Jetzt aktiv: <b>' + esc(d.regel_text || "keine Zusatz-Regel") + "</b>. Ein Ergebnis im Minus heißt: diese Handelsregeln hätten Geld verloren – darum wartet der Bot gerade meistens ab.</div>";
    } else {
      html += '<div class="kbklein" style="margin-top:6px">Der Test läuft beim nächsten Lernen.</div>';
    }
    html += "</div>";
    // Nachrichten pro Coin
    var n = d.news, namen = Object.keys(d.coins || {}).filter(function (k) { return d.coins[k].aktiv !== false; });
    html += '<div class="kbabschnitt"><h4>&#128240; Nachrichten der letzten 24 Std.</h4><div class="kbchips">' +
      '<div class="kbchip breit"><b>Krypto allgemein</b><br>' + newsLaune(n && n.markt) + "</div>" +
      namen.map(function (k) { var c = d.coins[k]; return '<div class="kbchip"><b>' + esc(k) + "</b><br>" + newsLaune(c.news) + (c.gebremst ? '<span class="kbklein" style="display:block;color:var(--down);margin-top:3px">&#9995; ' + esc(c.gebremst) + "</span>" : "") + "</div>"; }).join("") + "</div>";
    if (n) {
      var tage = n.tage || 0, ziel = n.min_tage || 30;
      html += '<div class="kbklein" style="margin-top:8px">' + (tage >= ziel ? "Genug gesammelt: der Bot testet jetzt auch, ob die Nachrichten helfen." :
        "Der Bot sammelt die Nachrichten jeden Tag. Erst nach " + ziel + " Tagen kann er ehrlich testen, ob sie beim Handeln helfen – vorher nutzt er sie nicht.") + "</div>" +
        '<div class="kbfort"><i style="width:' + Math.min(100, tage / ziel * 100).toFixed(1) + '%"></i></div><div class="kbklein">' + Math.min(tage, ziel).toLocaleString("de-DE", {maximumFractionDigits: 1}) + " von " + ziel + " Tagen gesammelt</div>";
      if (n.fehler && n.fehler.length) html += '<div class="kbklein">Gerade nicht erreichbar: ' + esc(n.fehler.join(", ")) + "</div>";
    }
    html += "</div>";
    // Schlagzeilen
    var liste = (NEWS.daten && NEWS.daten.schlagzeilen) || [];
    html += '<div class="kbabschnitt"><h4>Neueste Schlagzeilen</h4>';
    if (!liste.length) html += '<div class="kbklein">' + (NEWS.laedt || !NEWS.zeit ? "Lade …" : "Noch keine Schlagzeilen – kommen mit dem nächsten Bot-Lauf.") + "</div>";
    html += liste.slice(0, 30).map(function (x) {
      var m = x.wert > 0 ? '<b class="up">&#9650;</b> ' : x.wert < 0 ? '<b class="down">&#9660;</b> ' : '<span class="muted">&#8226;</span> ';
      return '<a class="kbnews" href="' + esc(x.link) + '" target="_blank" rel="noopener">' + m + esc(x.titel) +
        '<span class="kbklein">' + esc(x.quelle) + " · " + vorZeit(x.ts) + (x.coins || []).map(function (c) { return '<span class="kbtag">' + esc(c) + "</span>"; }).join("") + "</span></a>";
    }).join("");
    html += '<div class="kbklein" style="margin-top:8px">&#9650; = eher gute, &#9660; = eher schlechte Nachricht. Die Bewertung ist einfach (über Wörter wie „steigt“, „Hack“, „Rekord“) und kann danebenliegen. Antippen öffnet den Artikel.</div></div>';
    return html;
  }

  /* ---------- Anzeigen ---------- */
  function zeichne(sofort) {
    if (!offen) return;
    if (offen === "depot") {
      $("kbm_titel").textContent = S.modus === "kopie" ? "💼 Was der Top-Trader-Bot hält" : "💼 Was dein Bot gerade hält";
      var sc = menu.scrollTop;
      $("kbm_inhalt").innerHTML = depotHtml();
      menu.scrollTop = sc;
      return;
    }
    if (offen === "news") {
      $("kbm_titel").textContent = "📰 Stimmung & Nachrichten";
      var sc2 = menu.scrollTop;
      $("kbm_inhalt").innerHTML = newsHtml();
      menu.scrollTop = sc2;
      return;
    }
    $("kbm_titel").textContent = "🤖 Fragen vom Bot";
    var v = vorschlag(), key = (v ? v.id + "|" + (antworten()[v.id] ? antworten()[v.id].antwort : "") : "leer") + "|" + verbunden();
    if (!sofort && key === frageKey) return;          // nicht neu zeichnen, während du den Code tippst
    frageKey = key;
    $("kbm_inhalt").innerHTML = frageHtml();
    frageKnoepfe();
  }
  function badge() {
    var b = $("sym_frage"); if (!b) return;
    var v = vorschlag(), offenFrage = v && !antworten()[v.id];
    b.classList.toggle("frage", !!offenFrage);
    b.title = offenFrage ? "Der Bot hat eine Frage an dich" : "Fragen vom Bot";
  }
  function aktualisiere() { symbole(); badge(); zeichne(false); }
  window.kbVerbinden = function () { symbole(); auf("frage"); };

  var hole = holeDepot;
  holeDepot = function () { return hole().then(function (d) { setTimeout(aktualisiere, 0); return d; }); };
  setInterval(function () { if (offen === "depot") zeichne(false); }, 1000);
  setInterval(function () { if (offen === "news") ladeNews(true); }, 60000);
  setInterval(function () { symbole(); badge(); }, 2000);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", aktualisiere); else aktualisiere();
})();
