/* PIN-Sperre für die Krypto-Bot-App.
   Schützt die Ansicht auf diesem Gerät: Beim Öffnen und nach 5 Minuten im Hintergrund
   muss die PIN eingegeben werden. Die PIN wird nur als Prüfsumme auf dem Gerät gespeichert. */
(function () {
  var LS = "kb_pin", SS = "kb_pin_offen", NACH = 5 * 60 * 1000, LAENGE = 4;
  var html = document.documentElement;
  var modus = "auf", eingabe = "", erste = "", fehler = 0, gesperrtBis = 0, verstecktSeit = 0;

  function lies() { try { return JSON.parse(localStorage.getItem(LS) || "null"); } catch (e) { return null; } }
  function offenMerken() { try { sessionStorage.setItem(SS, String(Date.now())); } catch (e) {} }
  function offenZeit() { try { return +sessionStorage.getItem(SS) || 0; } catch (e) { return 0; } }
  function vergessen() { try { sessionStorage.removeItem(SS); } catch (e) {} }

  function hash(salz, pin) {
    var daten = new TextEncoder().encode(salz + ":" + pin);
    return crypto.subtle.digest("SHA-256", daten).then(function (b) {
      return Array.from(new Uint8Array(b)).map(function (x) { return x.toString(16).padStart(2, "0"); }).join("");
    });
  }
  function neuesSalz() {
    var a = new Uint8Array(16); crypto.getRandomValues(a);
    return Array.from(a).map(function (x) { return x.toString(16).padStart(2, "0"); }).join("");
  }

  var css = document.createElement("style");
  css.textContent =
    "html.pin-zu body>*:not(#pinbox){visibility:hidden!important}" +
    "#pinbox{position:fixed;inset:0;z-index:2147483000;display:none;align-items:center;justify-content:center;" +
    "background:radial-gradient(circle at 50% 25%,#17233a,#0a0e17 70%);color:#e6ebf5;font-family:system-ui,-apple-system,Segoe UI,sans-serif}" +
    "html.pin-zu #pinbox{display:flex}" +
    ".pinin{width:min(330px,88vw);text-align:center}.pinlogo{font-size:40px}" +
    ".pinin h2{margin:6px 0 6px;font-size:22px}.pinin p{margin:0 0 18px;color:#93a0b8;font-size:14px;min-height:40px;line-height:1.4}" +
    ".pindots{display:flex;gap:16px;justify-content:center;margin:0 0 24px}" +
    ".pindots i{width:16px;height:16px;border-radius:50%;border:2px solid #5b6b88;display:block}" +
    ".pindots i.v{background:#3b82f6;border-color:#3b82f6}" +
    ".pinpad{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}" +
    ".pinpad button{height:62px;border-radius:18px;border:1px solid #253149;background:#121a29;color:#e6ebf5;font-size:24px;font-weight:700;cursor:pointer;touch-action:manipulation}" +
    ".pinpad button:active{background:#1e2a42}.pinpad button.leer{visibility:hidden}" +
    ".pinlinks{display:flex;justify-content:center;gap:18px;margin-top:18px}" +
    ".pinlinks button{background:none;border:0;color:#93a0b8;font-size:13px;cursor:pointer;text-decoration:underline}" +
    ".wackeln{animation:pinwk .35s}@keyframes pinwk{25%{transform:translateX(-10px)}75%{transform:translateX(10px)}}" +
    ".pinschloss{background:var(--card,#121a29);border:1px solid var(--line,#253149);color:var(--text,#e6ebf5);border-radius:99px;padding:4px 10px;font-size:15px;cursor:pointer}";
  document.head.appendChild(css);

  var box = document.createElement("div");
  box.id = "pinbox";
  box.innerHTML = '<div class="pinin"><div class="pinlogo">&#128274;</div><h2 id="pin_titel">KRYPTOBOT</h2><p id="pin_text"></p>' +
    '<div class="pindots" id="pin_dots"></div><div class="pinpad" id="pin_pad"></div>' +
    '<div class="pinlinks"><button id="pin_aendern">PIN ändern</button><button id="pin_vergessen">PIN vergessen?</button></div></div>';
  document.body.appendChild(box);
  var tasten = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "⌫"];
  document.getElementById("pin_pad").innerHTML = tasten.map(function (t) {
    return '<button type="button" data-t="' + t + '"' + (t ? "" : ' class="leer"') + (t === "⌫" ? ' aria-label="Löschen"' : "") + ">" + t + "</button>";
  }).join("");

  function $(id) { return document.getElementById(id); }
  function zeige(titel, text) {
    $("pin_titel").textContent = titel;
    $("pin_text").textContent = text;
    $("pin_dots").innerHTML = Array.from({length: LAENGE}, function (_, i) { return "<i" + (i < eingabe.length ? ' class="v"' : "") + "></i>"; }).join("");
    $("pin_aendern").style.display = modus === "auf" && lies() ? "" : "none";
    $("pin_vergessen").style.display = modus === "auf" || modus === "alt" ? "" : "none";
  }
  function wackeln(text) {
    var p = document.querySelector(".pindots");
    p.classList.remove("wackeln"); void p.offsetWidth; p.classList.add("wackeln");
    eingabe = ""; zeige($("pin_titel").textContent, text);
  }
  function oeffnen() {
    html.classList.remove("pin-zu");
    eingabe = ""; fehler = 0; offenMerken();
  }
  function sperren() {
    vergessen(); eingabe = "";
    modus = lies() ? "auf" : "neu1";
    html.classList.add("pin-zu");
    if (modus === "auf") zeige("PIN eingeben", "Deine App ist gesperrt.");
    else zeige("PIN festlegen", "Wähle eine " + LAENGE + "-stellige PIN. Sie schützt die App auf diesem Gerät.");
  }

  function fertig() {
    var pin = eingabe, gespeichert = lies();
    if (modus === "auf" || modus === "alt") {
      if (Date.now() < gesperrtBis) { wackeln("Zu viele Versuche – warte " + Math.ceil((gesperrtBis - Date.now()) / 1000) + " Sekunden."); return; }
      hash(gespeichert.salz, pin).then(function (h) {
        if (h === gespeichert.hash) {
          if (modus === "auf") { oeffnen(); return; }
          modus = "neu1"; eingabe = ""; zeige("Neue PIN", "Gib deine neue " + LAENGE + "-stellige PIN ein.");
        } else {
          fehler++;
          if (fehler >= 5) { gesperrtBis = Date.now() + 30000; fehler = 0; }
          wackeln(fehler === 0 ? "Zu viele Versuche – warte 30 Sekunden." : "Falsche PIN – noch einmal.");
        }
      });
    } else if (modus === "neu1") {
      erste = pin; modus = "neu2"; eingabe = "";
      zeige("PIN wiederholen", "Gib die gleiche PIN zur Sicherheit noch einmal ein.");
    } else if (modus === "neu2") {
      if (pin !== erste) { modus = "neu1"; erste = ""; wackeln("Die PINs waren nicht gleich. Bitte neu festlegen."); return; }
      var salz = neuesSalz();
      hash(salz, pin).then(function (h) {
        try { localStorage.setItem(LS, JSON.stringify({salz: salz, hash: h})); } catch (e) {}
        modus = "auf"; oeffnen();
      });
    }
  }
  function taste(t) {
    if (!html.classList.contains("pin-zu")) return;
    if (t === "⌫") eingabe = eingabe.slice(0, -1);
    else if (/^[0-9]$/.test(t) && eingabe.length < LAENGE) eingabe += t;
    zeige($("pin_titel").textContent, $("pin_text").textContent);
    if (eingabe.length === LAENGE) setTimeout(fertig, 120);
  }

  $("pin_pad").addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (b && b.dataset.t) taste(b.dataset.t);
  });
  document.addEventListener("keydown", function (e) {
    if (!html.classList.contains("pin-zu")) return;
    if (/^[0-9]$/.test(e.key)) taste(e.key);
    else if (e.key === "Backspace") taste("⌫");
  });
  $("pin_aendern").onclick = function () {
    modus = "alt"; eingabe = ""; zeige("PIN ändern", "Gib zuerst deine aktuelle PIN ein.");
  };
  $("pin_vergessen").onclick = function () {
    $("pin_text").textContent = "Lösche in den Browser-Einstellungen die Website-Daten von „botlife67.github.io“. Danach kannst du eine neue PIN festlegen.";
  };

  // Nach 5 Minuten im Hintergrund wieder sperren
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) { verstecktSeit = Date.now(); if (!html.classList.contains("pin-zu")) offenMerken(); }
    else if (verstecktSeit && Date.now() - verstecktSeit > NACH) sperren();
  });
  setInterval(function () { if (!document.hidden && !html.classList.contains("pin-zu")) offenMerken(); }, 30000);

  // Schloss-Knopf oben in der Leiste
  function knopf() {
    var rechts = document.querySelector("header .right");
    if (!rechts || document.getElementById("pinschloss")) return;
    rechts.insertAdjacentHTML("afterbegin", '<button class="pinschloss" id="pinschloss" aria-label="App sperren" title="App sperren">&#128274;</button>');
    document.getElementById("pinschloss").onclick = sperren;
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", knopf); else knopf();

  // Start: kürzlich entsperrt (z. B. nur neu geladen)? Dann offen lassen.
  if (lies() && Date.now() - offenZeit() < NACH) oeffnen();
  else sperren();
})();
