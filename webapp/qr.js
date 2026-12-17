/* Radar Infermiere – passaggio dei turni del Planner tra PC e iPhone con un codice QR (17/12/2026).
   Lo stesso file è nell'app del PC (app/qr.js) e nell'app iPhone (webapp/qr.js): tenerli uguali.
   I turni passano solo dallo schermo alla fotocamera: niente internet, niente account, nessuna copia in giro.
   - Codifica QR scritta qui (modo byte, correzione M), sullo schema pubblico di Project Nayuki (MIT).
   - Lettura con jsQR (jsqr.js, Apache-2.0), che deve essere caricato prima di questo file.
   Regola del passaggio: chi invia comanda dal mese corrente in avanti. Chi riceve sostituisce i suoi turni da quel
   mese in poi con quelli arrivati (dopo una conferma); i mesi prima restano com'erano. */
(function () {
  "use strict";

  // ---------- codifica QR ----------
  var ECC_M = [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28];
  var BLOCCHI_M = [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49];

  function moduliGrezzi(ver) {
    var r = (16 * ver + 128) * ver + 64;
    if (ver >= 2) { var n = Math.floor(ver / 7) + 2; r -= (25 * n - 10) * n - 55; if (ver >= 7) r -= 36; }
    return r;
  }
  function paroleDati(ver) { return Math.floor(moduliGrezzi(ver) / 8) - ECC_M[ver] * BLOCCHI_M[ver]; }
  function molt(x, y) { var z = 0; for (var i = 7; i >= 0; i--) { z = (z << 1) ^ ((z >>> 7) * 0x11D); z ^= ((y >>> i) & 1) * x; } return z; }
  function divisore(grado) {
    var r = [], i, j, radice = 1;
    for (i = 0; i < grado - 1; i++) r.push(0);
    r.push(1);
    for (i = 0; i < grado; i++) {
      for (j = 0; j < r.length; j++) { r[j] = molt(r[j], radice); if (j + 1 < r.length) r[j] ^= r[j + 1]; }
      radice = molt(radice, 0x02);
    }
    return r;
  }
  function resto(dati, div) {
    var r = div.map(function () { return 0; });
    dati.forEach(function (b) {
      var f = b ^ r.shift(); r.push(0);
      div.forEach(function (c, i) { r[i] ^= molt(c, f); });
    });
    return r;
  }
  function posizioniAllineamento(ver, lato) {
    if (ver === 1) return [];
    var n = Math.floor(ver / 7) + 2, passo = ver === 32 ? 26 : Math.ceil((ver * 4 + 4) / (n * 2 - 2)) * 2, r = [6];
    for (var p = lato - 7; r.length < n; p -= passo) r.splice(1, 0, p);
    return r;
  }
  function bit(x, i) { return ((x >>> i) & 1) !== 0; }

  function utf8(testo) {
    if (typeof TextEncoder !== "undefined") return Array.prototype.slice.call(new TextEncoder().encode(testo));
    var s = unescape(encodeURIComponent(testo)), r = [];
    for (var i = 0; i < s.length; i++) r.push(s.charCodeAt(i));
    return r;
  }

  function codificaQR(testo) {
    var byte = utf8(testo), ver, bitCont;
    for (ver = 1; ver <= 40; ver++) {
      bitCont = ver < 10 ? 8 : 16;
      if (4 + bitCont + byte.length * 8 <= paroleDati(ver) * 8) break;
    }
    if (ver > 40) throw new Error("Troppi dati per un codice QR");
    // flusso di bit
    var bb = [];
    function metti(v, n) { for (var i = n - 1; i >= 0; i--) bb.push((v >>> i) & 1); }
    metti(4, 4); metti(byte.length, bitCont);
    byte.forEach(function (b) { metti(b, 8); });
    var capienza = paroleDati(ver) * 8;
    metti(0, Math.min(4, capienza - bb.length));
    metti(0, (8 - bb.length % 8) % 8);
    for (var pad = 0xEC; bb.length < capienza; pad ^= 0xEC ^ 0x11) metti(pad, 8);
    var dati = [];
    for (var i = 0; i < bb.length; i += 8) { var v = 0; for (var j = 0; j < 8; j++) v = (v << 1) | bb[i + j]; dati.push(v); }
    // correzione d'errore e intreccio dei blocchi
    var nBlocchi = BLOCCHI_M[ver], lungEcc = ECC_M[ver], grezze = Math.floor(moduliGrezzi(ver) / 8);
    var corti = nBlocchi - grezze % nBlocchi, lungCorto = Math.floor(grezze / nBlocchi), div = divisore(lungEcc), blocchi = [], k = 0;
    for (i = 0; i < nBlocchi; i++) {
      var d = dati.slice(k, k + lungCorto - lungEcc + (i < corti ? 0 : 1));
      k += d.length;
      var e = resto(d, div);
      if (i < corti) d.push(0);
      blocchi.push(d.concat(e));
    }
    var parole = [];
    for (i = 0; i < blocchi[0].length; i++) for (j = 0; j < blocchi.length; j++) if (i !== lungCorto - lungEcc || j >= corti) parole.push(blocchi[j][i]);

    // matrice
    var lato = ver * 4 + 17, mod = [], fun = [];
    for (i = 0; i < lato; i++) { mod.push(new Array(lato).fill(false)); fun.push(new Array(lato).fill(false)); }
    function imposta(x, y, scuro) { mod[y][x] = scuro; fun[y][x] = true; }
    for (i = 0; i < lato; i++) { imposta(6, i, i % 2 === 0); imposta(i, 6, i % 2 === 0); }
    function cercatore(x, y) {
      for (var dy = -4; dy <= 4; dy++) for (var dx = -4; dx <= 4; dx++) {
        var dist = Math.max(Math.abs(dx), Math.abs(dy)), xx = x + dx, yy = y + dy;
        if (xx >= 0 && xx < lato && yy >= 0 && yy < lato) imposta(xx, yy, dist !== 2 && dist !== 4);
      }
    }
    cercatore(3, 3); cercatore(lato - 4, 3); cercatore(3, lato - 4);
    var al = posizioniAllineamento(ver, lato), na = al.length;
    for (i = 0; i < na; i++) for (j = 0; j < na; j++) {
      if ((i === 0 && j === 0) || (i === 0 && j === na - 1) || (i === na - 1 && j === 0)) continue;
      for (var dy = -2; dy <= 2; dy++) for (var dx = -2; dx <= 2; dx++) imposta(al[i] + dx, al[j] + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
    }
    function formato(maschera) {
      var dato = (0 << 3) | maschera, r = dato; // correzione M = 00
      for (var q = 0; q < 10; q++) r = (r << 1) ^ ((r >>> 9) * 0x537);
      var b = ((dato << 10) | r) ^ 0x5412, t;
      for (t = 0; t <= 5; t++) imposta(8, t, bit(b, t));
      imposta(8, 7, bit(b, 6)); imposta(8, 8, bit(b, 7)); imposta(7, 8, bit(b, 8));
      for (t = 9; t < 15; t++) imposta(14 - t, 8, bit(b, t));
      for (t = 0; t < 8; t++) imposta(lato - 1 - t, 8, bit(b, t));
      for (t = 8; t < 15; t++) imposta(8, lato - 15 + t, bit(b, t));
      imposta(8, lato - 8, true);
    }
    formato(0);
    if (ver >= 7) {
      var rv = ver;
      for (i = 0; i < 12; i++) rv = (rv << 1) ^ ((rv >>> 11) * 0x1F25);
      var bv = (ver << 12) | rv;
      for (i = 0; i < 18; i++) { var a = lato - 11 + i % 3, b2 = Math.floor(i / 3); imposta(a, b2, bit(bv, i)); imposta(b2, a, bit(bv, i)); }
    }
    // parole nei moduli liberi, a zig-zag
    var n = 0;
    for (var destra = lato - 1; destra >= 1; destra -= 2) {
      if (destra === 6) destra = 5;
      for (var vert = 0; vert < lato; vert++) for (j = 0; j < 2; j++) {
        var x = destra - j, su = ((destra + 1) & 2) === 0, y = su ? lato - 1 - vert : vert;
        if (!fun[y][x] && n < parole.length * 8) { mod[y][x] = bit(parole[n >>> 3], 7 - (n & 7)); n++; }
      }
    }
    function inverti(m, x, y) {
      switch (m) {
        case 0: return (x + y) % 2 === 0;
        case 1: return y % 2 === 0;
        case 2: return x % 3 === 0;
        case 3: return (x + y) % 3 === 0;
        case 4: return (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0;
        case 5: return x * y % 2 + x * y % 3 === 0;
        case 6: return (x * y % 2 + x * y % 3) % 2 === 0;
        default: return ((x + y) % 2 + x * y % 3) % 2 === 0;
      }
    }
    function maschera(m) { for (var y = 0; y < lato; y++) for (var x = 0; x < lato; x++) if (!fun[y][x] && inverti(m, x, y)) mod[y][x] = !mod[y][x]; }
    function penalita() {
      var p = 0, x, y, scuri = 0;
      for (var asse = 0; asse < 2; asse++) for (y = 0; y < lato; y++) {
        var serie = 1;
        for (x = 1; x <= lato; x++) {
          var cur = x < lato ? (asse ? mod[x][y] : mod[y][x]) : null, prec = asse ? mod[x - 1][y] : mod[y][x - 1];
          if (cur === prec) serie++; else { if (serie >= 5) p += serie - 2; serie = 1; }
        }
      }
      for (y = 0; y < lato - 1; y++) for (x = 0; x < lato - 1; x++) { var c = mod[y][x]; if (c === mod[y][x + 1] && c === mod[y + 1][x] && c === mod[y + 1][x + 1]) p += 3; }
      for (y = 0; y < lato; y++) for (x = 0; x < lato; x++) if (mod[y][x]) scuri++;
      var tot = lato * lato;
      return p + (Math.ceil(Math.abs(scuri * 20 - tot * 10) / tot) - 1) * 10;
    }
    var migliore = 0, minimo = Infinity;
    for (var m = 0; m < 8; m++) {
      maschera(m); formato(m);
      var pen = penalita();
      if (pen < minimo) { minimo = pen; migliore = m; }
      maschera(m);
    }
    maschera(migliore); formato(migliore);
    return mod;
  }

  function svgQR(testo, pixel) {
    var mod = codificaQR(testo), lato = mod.length, bordo = 4, tot = lato + bordo * 2, d = "";
    for (var y = 0; y < lato; y++) for (var x = 0; x < lato; x++) if (mod[y][x]) d += "M" + (x + bordo) + "," + (y + bordo) + "h1v1h-1z";
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + tot + " " + tot + '" width="' + (pixel || 320) + '" height="' + (pixel || 320) +
      '" shape-rendering="crispEdges" role="img" aria-label="Codice QR"><rect width="100%" height="100%" fill="#fff"/><path d="' + d + '" fill="#000"/></svg>';
  }

  // ---------- contenuto del passaggio ----------
  var PREFISSO = "RADARQR1", PEZZO = 450;
  var RE_DATA = /^\d{4}-\d{2}-\d{2}$/, RE_ORA = /^\d{1,2}:\d{2}$/;

  // Giorni come numero (giorni dal primo del mese «da»), turni uguali scritti una volta sola in «o»:
  // tre mesi pieni stanno in uno o due QR leggeri.
  function numGiornoUTC(iso) { return Math.round(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 86400000); }
  function isoDaNumUTC(n) { var d = new Date(n * 86400000); return d.getUTCFullYear() + "-" + ("0" + (d.getUTCMonth() + 1)).slice(-2) + "-" + ("0" + d.getUTCDate()).slice(-2); }

  function pacchetto(planner, daMese) {
    var nomi = [], indice = {}, o = [], indiceO = {}, g = [], base = numGiornoUTC(daMese + "-01");
    Object.keys(planner.giorni || {}).sort().forEach(function (giorno) {
      if (!RE_DATA.test(giorno) || giorno.slice(0, 7) < daMese) return;
      var turni = (planner.giorni[giorno] || []).filter(function (t) { return t && t.dove && RE_ORA.test(t.inizio) && RE_ORA.test(t.fine); });
      if (!turni.length) return;
      g.push([numGiornoUTC(giorno) - base].concat(turni.map(function (t) {
        if (!(t.dove in indice)) { indice[t.dove] = nomi.length; nomi.push(t.dove); }
        var forma = t.tipo ? [indice[t.dove], t.inizio, t.fine, String(t.tipo)] : [indice[t.dove], t.inizio, t.fine], chiave = JSON.stringify(forma);
        if (!(chiave in indiceO)) { indiceO[chiave] = o.length; o.push(forma); }
        return indiceO[chiave];
      })));
    });
    var s = {};
    Object.keys(planner.strutture || {}).forEach(function (nm) {
      var m = planner.strutture[nm], pulito = {}, c = 0;
      for (var k in m) if (m[k] !== null && m[k] !== "" && typeof m[k] === "number") { pulito[k] = m[k]; c++; }
      if (c) s[nm] = pulito;
    });
    return { v: 1, da: daMese, n: nomi, o: o, g: g, s: s, x: (planner.extra || []).slice() };
  }

  function idCasuale() {
    var a = "abcdefghijkmnpqrstuvwxyz23456789", r = "";
    for (var i = 0; i < 4; i++) r += a[Math.floor(Math.random() * a.length)];
    return r;
  }

  function testiQR(planner, daMese) {
    var p = pacchetto(planner, daMese), json = JSON.stringify(p), pezzi = [];
    for (var i = 0; i < json.length; i += PEZZO) pezzi.push(json.slice(i, i + PEZZO));
    var id = idCasuale();
    return { pacchetto: p, testi: pezzi.map(function (t, k) { return PREFISSO + " " + (k + 1) + "/" + pezzi.length + " " + id + " " + t; }) };
  }

  // Controlla tutto quello che arriva dalla fotocamera: solo date, orari, nomi e numeri, niente altro.
  function valida(p) {
    if (!p || p.v !== 1 || !/^\d{4}-(0[1-9]|1[0-2])$/.test(p.da) || !Array.isArray(p.n) || !Array.isArray(p.o) || !Array.isArray(p.g)) return null;
    var nomi = p.n.map(function (x) { return String(x).slice(0, 150); }), giorni = {}, base = numGiornoUTC(p.da + "-01");
    var forme = p.o.map(function (t) {
      return Array.isArray(t) && typeof t[0] === "number" && nomi[t[0]] !== undefined && RE_ORA.test(t[1]) && RE_ORA.test(t[2]) ?
        { dove: nomi[t[0]], inizio: t[1], fine: t[2], tipo: t[3] ? String(t[3]).slice(0, 20) : "" } : null;
    });
    p.g.forEach(function (r) {
      if (!Array.isArray(r) || typeof r[0] !== "number" || r[0] < 0 || r[0] > 800 || r[0] % 1) return;
      var turni = r.slice(1, 4).map(function (i) { return forme[i]; }).filter(Boolean)
        .map(function (t) { return { dove: t.dove, inizio: t.inizio, fine: t.fine, tipo: t.tipo }; });
      if (turni.length) giorni[isoDaNumUTC(base + r[0])] = turni;
    });
    var s = {};
    Object.keys(p.s || {}).forEach(function (nm) {
      var m = p.s[nm], pulito = {};
      if (!m || typeof m !== "object") return;
      for (var k in m) if (/^[a-z_]{1,20}$/.test(k) && typeof m[k] === "number" && isFinite(m[k])) pulito[k] = m[k];
      s[String(nm).slice(0, 150)] = pulito;
    });
    var x = Array.isArray(p.x) ? p.x.map(function (n) { return String(n).slice(0, 150); }) : [];
    return { da: p.da, giorni: giorni, strutture: s, extra: x };
  }

  var MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];
  function nomeMese(m) { return MESI[+m.slice(5, 7) - 1] + " " + m.slice(0, 4); }

  function riassunto(arrivo, planner) {
    var g = Object.keys(arrivo.giorni).sort(), nTurni = 0, tolti = 0;
    g.forEach(function (k) { nTurni += arrivo.giorni[k].length; });
    Object.keys(planner.giorni || {}).forEach(function (k) { if (k.slice(0, 7) >= arrivo.da) tolti += (planner.giorni[k] || []).length; });
    var r = g.length ? "Arrivano " + nTurni + (nTurni === 1 ? " turno" : " turni") + " in " + g.length + (g.length === 1 ? " giorno" : " giorni") +
      " (da " + nomeMese(g[0].slice(0, 7)) + " a " + nomeMese(g[g.length - 1].slice(0, 7)) + ")." : "Dall'altro dispositivo non arriva nessun turno.";
    return r + "\nSostituiscono i turni di questo dispositivo da " + nomeMese(arrivo.da) + " in avanti" +
      (tolti ? " (ora qui ce ne sono " + tolti + ")" : "") + ". I mesi prima restano come sono.";
  }

  function applica(arrivo, planner) {
    planner.giorni = planner.giorni || {};
    Object.keys(planner.giorni).forEach(function (k) { if (k.slice(0, 7) >= arrivo.da) delete planner.giorni[k]; });
    Object.keys(arrivo.giorni).forEach(function (k) { planner.giorni[k] = arrivo.giorni[k]; });
    planner.strutture = planner.strutture || {};
    Object.keys(arrivo.strutture).forEach(function (nm) {
      var dest = planner.strutture[nm] = planner.strutture[nm] || {};
      for (var k in arrivo.strutture[nm]) dest[k] = arrivo.strutture[nm][k];
    });
    planner.extra = planner.extra || [];
    arrivo.extra.forEach(function (nm) { if (planner.extra.indexOf(nm) < 0) planner.extra.push(nm); });
    return Object.keys(arrivo.giorni).length;
  }

  // ---------- finestre (mostra / leggi) ----------
  function finestra(titolo) {
    var fondo = document.createElement("div");
    fondo.setAttribute("role", "dialog"); fondo.setAttribute("aria-modal", "true"); fondo.setAttribute("aria-label", titolo);
    fondo.style.cssText = "position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.82);display:flex;align-items:center;justify-content:center;padding:16px;overflow:auto";
    var box = document.createElement("div");
    box.style.cssText = "background:#fff;color:#111;border-radius:14px;padding:18px;max-width:560px;width:100%;text-align:center;font:15px/1.4 system-ui,-apple-system,Segoe UI,sans-serif";
    var h = document.createElement("h3"); h.textContent = titolo; h.style.cssText = "margin:0 0 8px;font-size:18px";
    box.appendChild(h); fondo.appendChild(box); document.body.appendChild(fondo);
    return { fondo: fondo, box: box };
  }
  function bottone(testo, alClic, principale) {
    var b = document.createElement("button"); b.type = "button"; b.textContent = testo;
    b.style.cssText = "margin:10px 4px 0;padding:10px 16px;border-radius:10px;border:1px solid #888;font:inherit;cursor:pointer;" +
      (principale ? "background:#0a7c66;color:#fff;border-color:#0a7c66" : "background:#f2f2f2;color:#111");
    b.addEventListener("click", alClic);
    return b;
  }
  function paragrafo(testo, piccolo) {
    var p = document.createElement("p"); p.textContent = testo; p.style.cssText = "margin:6px 0;" + (piccolo ? "font-size:13px;color:#555" : "");
    return p;
  }

  // Mostra il QR (o i QR, uno dopo l'altro) con i turni di questo dispositivo dal mese daMese in avanti.
  function mostra(planner, daMese, versoChi) {
    var t = testiQR(planner, daMese), f = finestra("Turni per " + versoChi), k = 0, timer = null;
    var nGiorni = t.pacchetto.g.length;
    f.box.appendChild(paragrafo(nGiorni ? nGiorni + (nGiorni === 1 ? " giorno con turni" : " giorni con turni") + " da " + nomeMese(daMese) + " in avanti." :
      "Nessun turno da " + nomeMese(daMese) + " in avanti: se lo leggi, sull'altro dispositivo i turni da quel mese spariscono."));
    var spazio = document.createElement("div"); spazio.style.cssText = "display:flex;justify-content:center;margin:8px 0";
    var parte = paragrafo("", true);
    f.box.appendChild(spazio); f.box.appendChild(parte);
    f.box.appendChild(paragrafo(versoChi === "l'iPhone" ? "Sull'iPhone: app Radar → Planner → «Ricevi dal PC», poi inquadra." : "Sul PC: Radar → Planner → «Ricevi dall'iPhone», poi mostra questo schermo alla webcam.", true));
    function disegna() {
      spazio.innerHTML = svgQR(t.testi[k], Math.min(360, window.innerWidth - 80));
      parte.textContent = t.testi.length > 1 ? "Parte " + (k + 1) + " di " + t.testi.length + ": cambia da sola, tieni inquadrato." : "";
    }
    disegna();
    if (t.testi.length > 1) timer = setInterval(function () { k = (k + 1) % t.testi.length; disegna(); }, 1600);
    function chiudi() { if (timer) clearInterval(timer); f.fondo.remove(); document.removeEventListener("keydown", esc); }
    function esc(e) { if (e.key === "Escape") chiudi(); }
    document.addEventListener("keydown", esc);
    f.box.appendChild(bottone("Chiudi", chiudi, true));
  }

  function testoDa(codice) {
    try { if (codice.binaryData && typeof TextDecoder !== "undefined") return new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(codice.binaryData)); } catch (e) { /* uso data */ }
    return codice.data || "";
  }

  // Apre la fotocamera e legge i QR. Quando ha tutte le parti chiede conferma e applica i turni a planner.
  // fatto(n) viene chiamata dopo aver applicato (n = giorni con turni arrivati), per salvare e ridisegnare.
  function ricevi(planner, daChi, fatto) {
    var f = finestra("Ricevi i turni da " + daChi), flusso = null, attivo = true, parti = {}, idAttuale = null, totale = 0;
    var video = document.createElement("video");
    video.setAttribute("playsinline", ""); video.setAttribute("muted", ""); video.muted = true;
    video.style.cssText = "width:100%;max-width:480px;border-radius:10px;background:#000";
    var stato = paragrafo("Accendo la fotocamera…");
    f.box.appendChild(video); f.box.appendChild(stato);
    f.box.appendChild(paragrafo("Inquadra il QR mostrato da " + daChi + ". Nulla viene salvato finché non confermi.", true));
    var tela = document.createElement("canvas"), ctx = tela.getContext("2d", { willReadFrequently: true });
    function ferma() {
      attivo = false;
      if (flusso) flusso.getTracks().forEach(function (tr) { tr.stop(); });
      f.fondo.remove(); document.removeEventListener("keydown", esc);
    }
    function esc(e) { if (e.key === "Escape") ferma(); }
    document.addEventListener("keydown", esc);
    f.box.appendChild(bottone("Annulla", ferma));
    if (typeof jsQR !== "function") { stato.textContent = "Manca il lettore di QR (jsqr.js): aggiorna l'app."; return; }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { stato.textContent = "Questo dispositivo non lascia usare la fotocamera all'app."; return; }
    navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false }).then(function (s) {
      flusso = s;
      if (!attivo) { s.getTracks().forEach(function (tr) { tr.stop(); }); return; }
      video.srcObject = s;
      video.play();
      stato.textContent = "Inquadra il QR.";
      giro();
    }).catch(function (e) {
      stato.textContent = (e && e.name === "NotAllowedError") ? "Permesso per la fotocamera negato: consentilo e riprova." : "Fotocamera non disponibile (" + (e && e.name || "errore") + ").";
    });
    function giro() {
      if (!attivo) return;
      if (video.readyState >= 2 && video.videoWidth) {
        var sc = Math.min(1, 1280 / video.videoWidth);
        tela.width = Math.round(video.videoWidth * sc); tela.height = Math.round(video.videoHeight * sc);
        ctx.drawImage(video, 0, 0, tela.width, tela.height);
        var img = ctx.getImageData(0, 0, tela.width, tela.height);
        var codice = jsQR(img.data, img.width, img.height, { inversionAttempts: "attemptBoth" });
        if (codice) letto(testoDa(codice));
      }
      if (attivo) setTimeout(giro, 120);
    }
    function letto(t) {
      var m = /^RADARQR1 (\d+)\/(\d+) ([a-z0-9]{4}) ([\s\S]*)$/.exec(t);
      if (!m) { stato.textContent = "Questo QR non è del Radar."; return; }
      var k = +m[1], n = +m[2];
      if (n < 1 || n > 40 || k < 1 || k > n) return;
      if (m[3] !== idAttuale) { idAttuale = m[3]; parti = {}; totale = n; }
      parti[k] = m[4];
      var presi = Object.keys(parti).length;
      if (presi < totale) { stato.textContent = "Letta la parte " + k + ": " + presi + " di " + totale + ". Tieni inquadrato."; return; }
      var json = "";
      for (var i = 1; i <= totale; i++) json += parti[i];
      var arrivo = null;
      try { arrivo = valida(JSON.parse(json)); } catch (e) { arrivo = null; }
      if (!arrivo) { stato.textContent = "Il QR non si legge bene: riprova."; parti = {}; idAttuale = null; return; }
      attivo = false;
      if (flusso) flusso.getTracks().forEach(function (tr) { tr.stop(); });
      if (window.confirm(riassunto(arrivo, planner) + "\n\nContinuare?")) {
        var n2 = applica(arrivo, planner);
        ferma();
        fatto(n2);
      } else ferma();
    }
  }

  window.RadarQR = { svg: svgQR, codifica: codificaQR, testi: testiQR, valida: valida, applica: applica, riassunto: riassunto, mostra: mostra, ricevi: ricevi };
})();
