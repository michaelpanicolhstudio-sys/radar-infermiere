/* Radar Infermiere P.IVA – web app. Unica libreria esterna: jsQR (jsqr.js, Apache-2.0) per leggere i QR del Planner.
   I testi degli annunci arrivano da siti esterni: si scrivono sempre con textContent, mai come HTML. */
(function () {
  "use strict";

  var DATI = { offerte: [], report: [], comuni: [], strutture: [], incontri: [], conti: {}, oggi: null, generato: null, casa: "Mezzolombardo", email_contatto: {} };
  var VISTA = "oggi";
  var FILTRI_BASE = { testo: "", contratto: "", distanza: "", stato: "attive", struttura: "", fonte: "", zona: "", ordine: "punteggio" };
  var FILTRI = copia(FILTRI_BASE);
  var CHIAVE = "radar-miei-stati";
  var MIEI = leggiMiei();
  var RADAR_GIA_ANIMATO = false;
  var MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"];
  var ETICHETTE = { interessante: "Interessante", contattato: "Contattato", scartato: "Scartato" };
  var ETICHETTE_ESITO = { "da fare": "Tocca a te", "hai risposto": "Hai risposto", "sì": "Interessati", "più avanti": "Più avanti", "no": "Non ora", "da leggere": "Da leggere", "in attesa": "In attesa" };
  var ESITI_CONTATTI = {
    "da fare": "da-gestire", "da leggere": "da-gestire", "sì": "si", "hai risposto": "si",
    "più avanti": "avanti", "in attesa": "attesa", "no": "no"
  };
  var FILTRO_CONTATTI = "", ORDINE_CONTATTI = "esito";
  var NS = "http://www.w3.org/2000/svg";

  // ---------- memoria sul telefono (stati e note) ----------
  function leggiMiei() {
    try { return JSON.parse(localStorage.getItem(CHIAVE) || "{}"); } catch (e) { return {}; }
  }
  function salvaMiei() {
    try { localStorage.setItem(CHIAVE, JSON.stringify(MIEI)); } catch (e) { /* memoria non disponibile */ }
  }
  function mio(id) { return MIEI[id] || {}; }
  function copia(o) { var c = {}, k; for (k in o) c[k] = o[k]; return c; }

  // ---------- piccoli aiuti ----------
  function el(tag, attr) {
    var n = document.createElement(tag), i, k;
    attr = attr || {};
    for (k in attr) {
      if (k === "class") n.className = attr[k];
      else if (k === "text") n.textContent = attr[k];
      else if (k.indexOf("on") === 0) n.addEventListener(k.slice(2), attr[k]);
      else if (attr[k] !== null && attr[k] !== undefined && attr[k] !== false) n.setAttribute(k, attr[k]);
    }
    for (i = 2; i < arguments.length; i++) {
      var f = arguments[i];
      if (f === null || f === undefined || f === false) continue;
      n.appendChild(typeof f === "string" ? document.createTextNode(f) : f);
    }
    return n;
  }
  function sv(tag, attr) {
    var n = document.createElementNS(NS, tag), k;
    for (k in attr) n.setAttribute(k, attr[k]);
    return n;
  }
  function giorno(iso) {
    if (!iso) return "n.d.";
    var p = iso.split("-");
    return p[2] + "/" + p[1] + "/" + p[0];
  }
  function giornoBreve(iso) {
    var p = iso.split("-");
    return Number(p[2]) + " " + MESI[Number(p[1]) - 1];
  }
  function giorniDa(iso) {
    if (!iso || !DATI.oggi) return null;
    return Math.round((Date.parse(iso) - Date.parse(DATI.oggi)) / 86400000);
  }
  // <sommario-offerte>
  // 19/12: «Nessuna novità dall'ultimo giro. nessuna scadenza…»: dopo il punto ci vuole la maiuscola.
  // Pezzi alterni: grassetto, testo, grassetto, testo.
  function pezziSommario(nNovita, nScadono, nAttive, nPiva) {
    return [
      nNovita ? plurale(nNovita, "novità", "novità") : "Nessuna novità",
      nNovita ? " dall'ultimo giro, " : " dall'ultimo giro. ",
      nScadono ? plurale(nScadono, "scadenza", "scadenze") : (nNovita ? "nessuna scadenza" : "Nessuna scadenza"),
      " entro una settimana. In tutto " + plurale(nAttive, "offerta attiva", "offerte attive") + ", di cui " + nPiva + " in libera professione."];
  }
  // </sommario-offerte>
  // <ora-scadenza>
  // 23/12: Lagundo scadeva «oggi alle 12:00»; i dati si fanno al mattino, ma l'app si apre anche dopo: passata l'ora
  // del bando (orologio del telefono) l'offerta è chiusa come quelle scadute.
  function chiudiPerOra(offerte, adesso) {
    var oggi = adesso.getFullYear() + "-" + ("0" + (adesso.getMonth() + 1)).slice(-2) + "-" + ("0" + adesso.getDate()).slice(-2);
    var ora = ("0" + adesso.getHours()).slice(-2) + ":" + ("0" + adesso.getMinutes()).slice(-2);
    (offerte || []).forEach(function (o) {
      if (!o.scaduto && o.scadenza_ora && o.scadenza === oggi && ora >= o.scadenza_ora) o.scaduto = true;
    });
    return offerte;
  }
  function alleOra(o) { return o.scadenza_ora && o.scadenza_ora < "23:59" ? " alle " + o.scadenza_ora : ""; }
  // </ora-scadenza>
  function plurale(n, uno, molti) { return n + " " + (n === 1 ? uno : molti); }
  function eNuovo(o) { var g = giorniDa(o.data_novita); return !!o.novita && g !== null && g >= -2; }
  function eAttiva(o) { return !o.scaduto && !o.sparito_dal && mio(o.id).stato !== "scartato"; }
  function linkSicuro(u) { return /^https?:\/\//i.test(u || "") ? u : "#"; }
  function comune(nome) { return DATI.comuni.filter(function (c) { return c.nome === nome; })[0]; }
  function trova(id) { return DATI.offerte.filter(function (z) { return z.id === id; })[0]; }
  function quando(o) {
    var g = giorniDa(o.scadenza);
    if (g === null) return null;
    if (g < 0) return "scaduta il " + giornoBreve(o.scadenza);
    if (g === 0) return o.scaduto ? "scaduta oggi" + alleOra(o) : "scade oggi" + alleOra(o);
    if (g === 1) return "scade domani" + alleOra(o);
    if (g <= 7) return "scade tra " + g + " giorni";
    return "scade il " + giornoBreve(o.scadenza);
  }
  function classePunti(p) { return p >= 60 ? "punti alto" : p >= 45 ? "punti medio" : "punti"; }

  // ---------- anello del punteggio ----------
  function anello(p) {
    var r = 20, giro = 2 * Math.PI * r;
    var svg = sv("svg", { viewBox: "0 0 46 46", "aria-hidden": "true" });
    svg.appendChild(sv("circle", { class: "binario", cx: 23, cy: 23, r: r }));
    svg.appendChild(sv("circle", { class: "arco", cx: 23, cy: 23, r: r, "stroke-dasharray": (giro * Math.max(0, Math.min(100, p)) / 100).toFixed(1) + " " + giro.toFixed(1) }));
    return el("span", { class: classePunti(p), role: "img", "aria-label": "Punteggio " + p + " su 100" }, svg, el("b", { text: String(p) }));
  }

  // ---------- riga di un'offerta ----------
  function riga(o, opzioni) {
    opzioni = opzioni || {};
    var m = mio(o.id), g = giorniDa(o.scadenza);
    var segni = el("span", { class: "segni" });
    if (eNuovo(o) && !o.scaduto) segni.appendChild(el("span", { class: "segno nuovo", text: o.novita === "nuovo" ? "Nuovo" : "Aggiornato" }));
    segni.appendChild(el("span", { class: "segno" + (o.piva ? " piva" : ""), text: o.etichetta || "Contratto non indicato" }));
    if (opzioni.conData) segni.appendChild(el("span", { class: "segno", text: o.punteggio + " punti" }));
    else if (o.scaduto) segni.appendChild(el("span", { class: "segno", text: o.datato ? "Datata" : "Scaduta" }));
    else if (g !== null && g <= 7) segni.appendChild(el("span", { class: "segno scade", text: quando(o) }));
    else if (g !== null) segni.appendChild(el("span", { class: "segno liscio", text: quando(o) }));
    if (o.sparito_dal) segni.appendChild(el("span", { class: "segno", text: "Non più in elenco" }));
    if (m.stato) segni.appendChild(el("span", { class: "segno mio", text: ETICHETTE[m.stato] }));

    var sinistra;
    if (opzioni.conData && o.scadenza) {
      sinistra = el("span", { class: "giorno" + (g !== null && g <= 3 ? " urgente" : "") },
        el("b", { text: String(Number(o.scadenza.split("-")[2])) }), el("small", { text: MESI[Number(o.scadenza.split("-")[1]) - 1] }));
    } else {
      sinistra = anello(o.punteggio);
    }
    var dove = o.zona
      ? el("span", { class: "dove" }, el("b", { text: o.minuti + "′" }), el("small", { text: o.zona }))
      : el("span", { class: "dove" }, el("small", { text: o.provincia ? "prov. " + (o.provincia === "Bolzano" ? "BZ" : "TN") : "zona n.d." }));
    return el("button", { class: "riga" + (o.scaduto || o.sparito_dal || m.stato === "scartato" ? " spenta" : ""), onclick: function () { apriScheda(o.id); } },
      sinistra,
      el("span", { class: "chi" },
        el("strong", { text: o.datore || o.titolo }),
        o.datore && o.titolo !== o.datore ? el("span", { class: "ruolo", text: o.titolo }) : null,
        segni),
      dove);
  }
  function elenco(v, offerte, opzioni, seVuoto) {
    if (!offerte.length) { v.appendChild(el("p", { class: "vuoto", text: seVuoto })); return; }
    var blocco = el("div");
    offerte.forEach(function (o) { blocco.appendChild(riga(o, opzioni)); });
    v.appendChild(blocco);
  }
  function titoloSezione(testo, nota) {
    return el("h2", { class: "sezione" }, testo, nota ? el("small", { text: nota }) : null);
  }

  // ---------- radar: casa al centro, distanza in minuti, direzione reale ----------
  function zoneAttive() {
    var z = {};
    DATI.offerte.forEach(function (o) {
      if (!o.zona || !eAttiva(o)) return;
      z[o.zona] = z[o.zona] || { n: 0, piva: 0, migliore: 0 };
      z[o.zona].n += 1;
      if (o.piva) z[o.zona].piva += 1;
      z[o.zona].migliore = Math.max(z[o.zona].migliore, o.punteggio);
    });
    return z;
  }
  // <radar-etichette> (funzioni pure, provate da tests/prova.py con node)
  // Nome breve per il radar: parole intere fino a 13 lettere, senza «San», «di», «in»… lasciati in fondo.
  var NOMI_BREVI = { "Madonna di Campiglio": "Campiglio" };
  function nomeCorto(nome) {
    if (NOMI_BREVI[nome]) return NOMI_BREVI[nome];
    if (nome.length <= 13) return nome;
    var pezzi = nome.match(/[^ \-]+[ \-]?/g), parole = [pezzi[0]], i;  // «Pieve di Bono-Prezzo»: anche il trattino separa
    for (i = 1; i < pezzi.length && (parole.join("") + pezzi[i]).replace(/[ \-]$/, "").length <= 13; i++) parole.push(pezzi[i]);
    while (parole.length > 1 && /^(san|santa|sant'|di|de|del|della|in|al|all'|am|im|st\.?)$/i.test(parole[parole.length - 1].replace(/[ \-]$/, ""))) parole.pop();
    return parole.join("").replace(/[ \-]$/, "");
  }
  // Etichette: si prova a destra, a sinistra, sotto e sopra il punto; vince la prima posizione
  // che non copre altri punti, altre etichette o le scritte fisse (ostacoli) e resta dentro il disegno.
  function etichetteRadar(punti, ostacoli, L) {
    var C = L / 2;
    punti.sort(function (p, q) { return p.c.minuti - q.c.minuti; });
    var scatole = (ostacoli || []).slice();
    function libera(s) {
      if (s.x1 < 2 || s.x2 > L - 2 || s.y1 < 2 || s.y2 > L - 2) return false;
      var k;
      for (k = 0; k < punti.length; k++) {
        var q = punti[k];
        if (q.x + q.raggio > s.x1 && q.x - q.raggio < s.x2 && q.y + q.raggio > s.y1 && q.y - q.raggio < s.y2) return false;
      }
      for (k = 0; k < scatole.length; k++) {
        var t = scatole[k];
        if (t.x1 < s.x2 && t.x2 > s.x1 && t.y1 < s.y2 && t.y2 > s.y1) return false;
      }
      return true;
    }
    punti.forEach(function (p) {
      p.testo = nomeCorto(p.nome);
      var w = p.testo.length * 5.9 + 4, d = p.raggio + 4, destraPrima = p.x >= C;
      var prove = [
        { x: p.x + d, y: p.y + 4, ancora: "start" }, { x: p.x - d, y: p.y + 4, ancora: "end" },
        { x: p.x, y: p.y + d + 9, ancora: "middle" }, { x: p.x, y: p.y - d - 2, ancora: "middle" },
        { x: p.x + d, y: p.y + 15, ancora: "start" }, { x: p.x - d, y: p.y + 15, ancora: "end" },
        { x: p.x + d, y: p.y - 8, ancora: "start" }, { x: p.x - d, y: p.y - 8, ancora: "end" }
      ];
      if (!destraPrima) prove = [prove[1], prove[0], prove[2], prove[3], prove[5], prove[4], prove[7], prove[6]];
      var scelta = null;
      prove.forEach(function (e) {
        if (scelta) return;
        var x1 = e.ancora === "start" ? e.x : e.ancora === "end" ? e.x - w : e.x - w / 2;
        var s = { x1: x1, x2: x1 + w, y1: e.y - 10, y2: e.y + 3 };
        if (libera(s)) { scelta = e; scatole.push(s); }
      });
      p.etichetta = scelta;  // se non c'è posto, il nome resta solo nell'elenco e nel titolo del punto
    });
    return punti;
  }
  // </radar-etichette>
  function radar(animato) {
    var L = 360, C = 180, R = 146;
    function raggio(min) { return R * Math.sqrt(Math.min(min, 90) / 90); }
    var svg = sv("svg", { viewBox: "0 0 " + L + " " + L, role: "img", "aria-label": "Radar delle offerte attorno a " + DATI.casa + ": distanza in minuti d'auto" });
    svg.appendChild(sv("line", { class: "asse", x1: C, y1: C - R, x2: C, y2: C + R }));
    svg.appendChild(sv("line", { class: "asse", x1: C - R, y1: C, x2: C + R, y2: C }));
    [20, 45, 90].forEach(function (min) {
      var r = raggio(min);
      svg.appendChild(sv("circle", { class: "anello", cx: C, cy: C, r: r.toFixed(1) }));
      var t = sv("text", { class: "tacca", x: (C + 4).toFixed(1), y: (C - r - 4).toFixed(1) });
      t.textContent = min + "′";
      svg.appendChild(t);
    });
    var nord = sv("text", { class: "tacca", x: C - 12, y: C - R - 4, "text-anchor": "end" });
    nord.textContent = "N";
    svg.appendChild(nord);
    svg.appendChild(sv("line", { class: "spazzata", x1: C, y1: C, x2: C, y2: C - R }));

    var casa = comune(DATI.casa), zone = zoneAttive(), punti = [];
    Object.keys(zone).forEach(function (nome) {
      var c = comune(nome);
      if (!c || !casa) return;
      var f = Math.PI / 180;
      var a = Math.atan2((c.lon - casa.lon) * Math.cos(casa.lat * f), c.lat - casa.lat);  // 0 = nord, senso orario
      var r = c.minuti === 0 ? 0 : (c.minuti > 90 ? R + 14 : Math.max(20, raggio(c.minuti)));
      punti.push({ nome: nome, c: c, z: zone[nome], a: a, x: C + r * Math.sin(a), y: C - r * Math.cos(a),
        raggio: 7 + Math.min(7, 2.2 * Math.sqrt(zone[nome].n)) });
    });
    // Le scritte fisse (N, 20′, 45′, 90′) sono ostacoli: un nome non ci va sopra.
    var ostacoli = [{ x1: C - 22, x2: C - 12, y1: C - R - 14, y2: C - R - 1 }];
    [20, 45, 90].forEach(function (min) {
      var y = C - raggio(min) - 4;
      ostacoli.push({ x1: C + 4, x2: C + 4 + String(min).length * 5.9 + 10, y1: y - 10, y2: y + 3 });
    });
    etichetteRadar(punti, ostacoli, L);
    punti.forEach(function (p) {
      var gradi = ((p.a * 180 / Math.PI) + 360) % 360;
      var g = sv("g", { class: "eco" + (p.z.piva ? " piva" : "") });
      g.style.setProperty("--ritardo", (gradi / 360 * 1.8).toFixed(2) + "s");
      g.appendChild(sv("circle", { cx: p.x.toFixed(1), cy: p.y.toFixed(1), r: p.raggio.toFixed(1) }));
      var n = sv("text", { x: p.x.toFixed(1), y: (p.y + 3.7).toFixed(1) });
      n.textContent = p.z.n;
      g.appendChild(n);
      var titolo = sv("title", {});
      titolo.textContent = p.nome + ": " + plurale(p.z.n, "offerta", "offerte") + (p.z.piva ? " (" + p.z.piva + " in libera professione)" : "") + ", " + p.c.minuti + " min";
      g.appendChild(titolo);
      svg.appendChild(g);
      if (p.etichetta) {
        var nome = sv("text", { class: "nome", x: p.etichetta.x.toFixed(1), y: p.etichetta.y.toFixed(1), "text-anchor": p.etichetta.ancora });
        nome.textContent = p.testo;
        svg.appendChild(nome);
      }
    });
    if (casa && !zone[DATI.casa]) svg.appendChild(sv("circle", { class: "casa", cx: C, cy: C, r: 4.5 }));
    var scatola = el("div", { class: "radar" + (animato ? " vivo" : "") });
    scatola.appendChild(svg);
    return scatola;
  }
  function legendaRadar() {
    return el("p", { class: "legenda" },
      el("span", {}, el("i", { class: "piva" }), "con libera professione"),
      el("span", {}, el("i", {}), "solo altri contratti"),
      el("span", { text: "Anelli: 20, 45 e 90 minuti d'auto da " + DATI.casa }));
  }

  // ---------- vista: oggi ----------
  function vistaOggi(v) {
    var oggi = new Date();
    var attive = DATI.offerte.filter(eAttiva);
    var ultimo = DATI.report[0];
    var novita = [];
    if (ultimo) {
      (ultimo.nuovi || []).concat(ultimo.aggiornati || []).forEach(function (r) {
        var o = trova(r.id);
        if (o && eAttiva(o) && novita.indexOf(o) < 0) novita.push(o);
      });
    }
    var scadono = attive.filter(function (o) { var g = giorniDa(o.scadenza); return g !== null && g >= 0 && g <= 7; })
      .sort(function (a, b) { return a.scadenza < b.scadenza ? -1 : 1; });
    var piva = attive.filter(function (o) { return o.piva; });

    var attivita = el("section", { class: "oggi-attivita", "aria-labelledby": "priorita" });
    attivita.appendChild(el("h1", { class: "titolo", text: "Oggi" }));
    attivita.appendChild(el("p", { class: "oggi-data", text: new Intl.DateTimeFormat("it-IT", { dateStyle: "full" }).format(oggi) }));
    var fermo = avvisoPosta(DATI.posta_letta, new Date());
    if (fermo) attivita.appendChild(el("p", { class: "avviso", role: "status", text: fermo }));
    attivita.appendChild(el("h2", { id: "priorita", text: "Da fare" }));
    var lista = el("div", { class: "priorita" });
    var righe = (DATI.resoconto || []).map(passatoIncontro);
    sovrappostiDaFare(DATI.sovrapposti, isoDi(oggi)).forEach(function (x) {
      lista.appendChild(el("button", { class: "priorita-riga", onclick: function () {
        MESE_PL = x.data.slice(0, 7); GIORNO_PL = x.data; cambiaVista("planner");
      } }, iconaPriorita("calendario"),
        el("span", {}, el("small", { text: "Turni sovrapposti · " + giornoBreve(x.data) }), el("strong", { text: "Sistema i turni" }),
          el("span", { class: "priorita-anteprima", text: x.testo })),
        el("span", { "aria-hidden": "true", text: "›" })));
    });
    turniViciniOggi(DATI.turni_vicini, isoDi(oggi)).forEach(function (x) {
      lista.appendChild(el("button", { class: "priorita-riga", onclick: function () {
        MESE_PL = x.data.slice(0, 7); GIORNO_PL = x.data; cambiaVista("planner");
      } }, iconaPriorita("calendario"),
        el("span", {}, el("small", { text: (x.inizio ? "Inizio" : "Turno") + " · " + giornoBreve(x.data) + (x.dalle && x.alle ? " · " + x.dalle + "–" + x.alle : "") + (x.comune ? " · " + x.comune : "") }),
          // 29/12 Stella Montis: il primo giorno annunciato («Partiamo il 08.01») senza turni assegnati.
          el("strong", { text: x.nome }), el("span", { text: x.inizio ? "Primo giorno annunciato (orario da chiedere)" : "Turno " + (x.turno || "") })),
        el("span", { "aria-hidden": "true", text: "›" })));
    });
    righe.filter(inDaFare).forEach(function (r) {
      var azione = azioneDaFare(r);
      lista.appendChild(attivitaContatto(azione[0], azione[1], r));
    });
    (DATI.incontri || []).filter(function (x) { return x.data >= isoDi(oggi) && !incontroFinito(x); }).forEach(function (x) {
      lista.appendChild(el("a", { class: "priorita-riga", href: x.ics },
        iconaPriorita(x.tipo === "telefonata" ? "telefono" : "calendario"),
        el("span", {}, el("small", { text: tipoIncontro(x, "Colloquio") + " · " + giornoBreve(x.data) + (x.ora ? " · " + x.ora : "") + (luogoIncontro(x) ? " · " + luogoIncontro(x) : "") }),
          el("strong", { text: x.nome }), el("span", { text: "Aggiungi al calendario" })),
        el("span", { "aria-hidden": "true", text: "›" })));
    });
    righe.filter(function (r) { return r.esito === "da leggere"; }).forEach(function (r) {
      lista.appendChild(attivitaContatto("posta", "Risposta da leggere", r));
    });
    if (!lista.childElementCount) lista.appendChild(el("p", { class: "priorita-vuota", text: "Nessuna attività da gestire." }));
    attivita.appendChild(lista);
    v.appendChild(attivita);
    v.appendChild(riepilogoContatti());
    v.appendChild(titoloSezione("Radar delle offerte"));
    if (!DATI.offerte.length) {
      v.appendChild(el("p", { class: "vuoto", text: "Ancora nessun dato. Il primo giro del Radar li porterà qui." }));
      return;
    }
    var frase = el("p", { class: "sommario" });
    pezziSommario(novita.length, scadono.length, attive.length, piva.length).forEach(function (p, i) {
      frase.appendChild(i % 2 ? document.createTextNode(p) : el("b", { text: p }));
    });
    v.appendChild(frase);

    v.appendChild(radar(!RADAR_GIA_ANIMATO));
    RADAR_GIA_ANIMATO = true;
    v.appendChild(legendaRadar());
    var perZona = zoneAttive(), zone = Object.keys(perZona).sort(function (a, b) { return a.localeCompare(b, "it"); });
    if (zone.length) {
      var selezionaZona = el("select", { "aria-label": "Offerte per zona" }, el("option", { value: "", text: "Scegli una zona" }));
      zone.forEach(function (nome) {
        selezionaZona.appendChild(el("option", { value: nome, text: nome + " · " + plurale(perZona[nome].n, "offerta", "offerte") }));
      });
      selezionaZona.addEventListener("change", function () {
        if (selezionaZona.value) vaiAZona(selezionaZona.value);
      });
      v.appendChild(el("label", { class: "campo radar-zona" }, el("span", { text: "Offerte per zona" }), selezionaZona));
    }

    var promemoria = [];
    var tardi = FATTURE.elenco.filter(inRitardo), bozze = daFatturare();
    if (tardi.length) promemoria.push([plurale(tardi.length, "fattura in ritardo", "fatture in ritardo") + " di pagamento: prepara il sollecito.", "fatture"]);
    if (bozze.length && Number(oggiIso().slice(8)) <= 7) promemoria.push(["Turni del mese scorso da fatturare: " + plurale(bozze.length, "fattura da preparare", "fatture da preparare") + ".", "fatture"]);
    scadenzeDocumenti().forEach(function (d) { promemoria.push([d.nome + (d.scaduto ? ": scaduto il " : ": scade il ") + giorno(d.data) + ".", "avvio"]); });
    promemoria.forEach(function (x) { v.appendChild(el("button", { class: "avviso tocco", text: x[0], onclick: function () { ALTRO = x[1]; cambiaVista("altro"); } })); });
    var daScrivere = attive.filter(function (o) { return o.da_contattare && !mio(o.id).inviata; });
    if (daScrivere.length) {
      v.appendChild(titoloSezione("Da contattare oggi", plurale(daScrivere.length, "email pronta", "email pronte")));
      elenco(v, daScrivere, {}, "");
      v.appendChild(el("p", { class: "nota", text: "Apri l'offerta e tocca «Prepara l'email in Gmail»: la invii tu. A ogni struttura si scrive una volta sola." }));
    }

    v.appendChild(titoloSezione("Novità", ultimo && ultimo.data !== DATI.oggi ? "giro del " + giornoBreve(ultimo.data) : null));
    elenco(v, novita.slice(0, 8), {}, "Niente di nuovo dall'ultimo giro.");
    if (novita.length > 8) v.appendChild(el("button", { class: "collegamento", text: "Vedi tutte le novità", onclick: function () { FILTRI = copia(FILTRI_BASE); FILTRI.stato = "nuove"; cambiaVista("offerte"); } }));

    v.appendChild(titoloSezione("Scadono entro 7 giorni"));
    elenco(v, scadono, { conData: true }, "Nessuna scadenza nei prossimi 7 giorni.");

    var migliori = piva.filter(function (o) { return novita.indexOf(o) < 0 && daProporre(o); }).slice(0, 3);
    v.appendChild(titoloSezione("Libera professione, le più adatte"));
    elenco(v, migliori, {}, "Nessuna offerta in libera professione attiva al momento.");
    v.appendChild(el("button", { class: "collegamento", text: "Vedi tutte le offerte in libera professione", onclick: function () { FILTRI = copia(FILTRI_BASE); FILTRI.contratto = "piva"; cambiaVista("offerte"); } }));

    if (ultimo) {
      v.appendChild(titoloSezione("Fonti"));
      v.appendChild(el("p", { class: "vuoto", text: ultimo.fonti_lette + " fonti lette su " + ultimo.fonti_totali + " nell'ultimo giro." }));
      (ultimo.problemi || []).forEach(function (p) { v.appendChild(el("p", { class: "avviso", text: p })); });
    }
  }

  // ---------- vista: offerte ----------
  function filtra() {
    var t = FILTRI.testo.toLowerCase();
    var r = DATI.offerte.filter(function (o) {
      var m = mio(o.id).stato || "";
      if (t && ((o.titolo || "") + " " + (o.datore || "") + " " + (o.zona || "") + " " + (o.fonte || "") + " " + (o.struttura || "")).toLowerCase().indexOf(t) < 0) return false;
      if (FILTRI.contratto === "piva" && !o.piva) return false;
      if (FILTRI.contratto === "dip" && !o.dipendente) return false;
      if (FILTRI.contratto === "nd" && o.contratto) return false;
      if (FILTRI.distanza && !(o.minuti !== null && o.minuti <= Number(FILTRI.distanza))) return false;
      if (FILTRI.struttura && o.struttura !== FILTRI.struttura) return false;
      if (FILTRI.fonte && o.fonte !== FILTRI.fonte) return false;
      if (FILTRI.zona && o.zona !== FILTRI.zona) return false;
      switch (FILTRI.stato) {
        case "attive": return eAttiva(o);
        case "nuove": return eNuovo(o) && eAttiva(o);
        case "valutare": return !m && eAttiva(o);
        case "interessante": case "contattato": case "scartato": return m === FILTRI.stato;
        case "chiuse": return o.scaduto || !!o.sparito_dal;
        default: return true;
      }
    });
    var lontano = "9999-99-99";
    r.sort(function (a, b) {
      if (FILTRI.ordine === "recenti") return (b.primo_visto || "").localeCompare(a.primo_visto || "") || (b.pubblicato || "").localeCompare(a.pubblicato || "") || b.punteggio - a.punteggio;
      if (FILTRI.ordine === "scadenza") return (a.scadenza || lontano).localeCompare(b.scadenza || lontano) || b.punteggio - a.punteggio;
      if (FILTRI.ordine === "distanza") return (a.minuti === null ? 999 : a.minuti) - (b.minuti === null ? 999 : b.minuti) || b.punteggio - a.punteggio;
      return b.punteggio - a.punteggio;
    });
    return r;
  }
  function scelta(nome, voci) {
    var predefinito = FILTRI_BASE[nome];
    var s = el("select", { "aria-label": nome, class: FILTRI[nome] !== predefinito ? "scelto" : "",
      onchange: function () { FILTRI[nome] = s.value; disegna(); } });
    voci.forEach(function (v) { var o = el("option", { value: v[0], text: v[1] }); if (FILTRI[nome] === v[0]) o.selected = true; s.appendChild(o); });
    return s;
  }
  function distinti(campo) {
    var visti = {};
    DATI.offerte.forEach(function (o) { if (o[campo]) visti[o[campo]] = 1; });
    return Object.keys(visti).sort().map(function (x) { return [x, x]; });
  }
  function vistaOfferte(v) {
    v.appendChild(el("h1", { class: "titolo", text: "Offerte" }));
    var cerca = el("input", { class: "cerca", type: "search", placeholder: "Cerca struttura, zona, ruolo", value: FILTRI.testo, "aria-label": "Cerca tra le offerte" });
    cerca.addEventListener("input", function () { FILTRI.testo = cerca.value; lista(); });
    var barra = el("div", { class: "filtri" },
      scelta("ordine", [["punteggio", "Per punteggio"], ["recenti", "Più recenti"], ["scadenza", "Per scadenza"], ["distanza", "Più vicine"]]),
      scelta("stato", [["attive", "Attive"], ["nuove", "Novità"], ["valutare", "Da valutare"], ["interessante", "Interessanti"], ["contattato", "Contattate"], ["scartato", "Scartate"], ["chiuse", "Scadute o datate"], ["tutte", "Tutte"]]),
      scelta("contratto", [["", "Ogni contratto"], ["piva", "Libera professione"], ["dip", "Dipendente"], ["nd", "Non indicato"]]),
      scelta("distanza", [["", "Ogni distanza"], ["20", "Entro 20 min"], ["45", "Entro 45 min"], ["90", "Entro 90 min"]]),
      scelta("struttura", [["", "Ogni struttura"]].concat(distinti("struttura"))),
      scelta("fonte", [["", "Ogni fonte"]].concat(distinti("fonte"))));
    if (FILTRI.zona) barra.insertBefore(el("button", { class: "pastiglia", text: FILTRI.zona + "  ✕", "aria-label": "Togli il filtro sulla zona " + FILTRI.zona, onclick: function () { FILTRI.zona = ""; disegna(); } }), barra.firstChild);
    var conta = el("p", { class: "conta" }), contenitore = el("div");
    function lista() {
      var r = filtra();
      conta.textContent = plurale(r.length, "offerta", "offerte");
      contenitore.textContent = "";
      if (!r.length) contenitore.appendChild(el("p", { class: "vuoto", text: DATI.offerte.length ? "Nessuna offerta con questi filtri. Prova a toglierne uno." : "Ancora nessun dato. Il primo giro del Radar li porterà qui." }));
      r.forEach(function (o) { contenitore.appendChild(riga(o, { conData: FILTRI.ordine === "scadenza" && !!o.scadenza && !o.scaduto })); });
    }
    v.appendChild(cerca); v.appendChild(barra); v.appendChild(conta); v.appendChild(contenitore);
    lista();
  }

  // ---------- vista: scadenze ----------
  function vistaScadenze(v) {
    v.appendChild(el("h1", { class: "titolo", text: "Scadenze" }));
    var conData = DATI.offerte.filter(function (o) { var g = giorniDa(o.scadenza); return g !== null && g >= 0 && eAttiva(o); })
      .sort(function (a, b) { return a.scadenza < b.scadenza ? -1 : 1; });
    function tra(da, a) { return conData.filter(function (o) { var g = giorniDa(o.scadenza); return g >= da && g <= a; }); }
    v.appendChild(titoloSezione("Entro 7 giorni"));
    elenco(v, tra(0, 7), { conData: true }, "Nessuna scadenza nei prossimi 7 giorni.");
    v.appendChild(titoloSezione("Entro 30 giorni"));
    elenco(v, tra(8, 30), { conData: true }, "Nessun'altra scadenza entro 30 giorni.");
    var dopo = tra(31, 100000);
    if (dopo.length) {
      v.appendChild(titoloSezione("Più avanti"));
      elenco(v, dopo, { conData: true }, "");
    }
    v.appendChild(el("p", { class: "nota", text: "Molti annunci non dichiarano una scadenza: qui compaiono solo quelli che la indicano. Dalla scheda puoi aggiungerla al calendario." }));
  }

  // ---------- vista: zone ----------
  function vaiAZona(z) { FILTRI = copia(FILTRI_BASE); FILTRI.zona = z; cambiaVista("offerte"); }
  function vistaZone(v) {
    v.appendChild(el("h1", { class: "titolo", text: "Zone" }));
    v.appendChild(el("p", { class: "sotto-titolo", text: "Dove sono le offerte attive, per minuti d'auto da " + DATI.casa }));
    v.appendChild(radar(false));
    v.appendChild(legendaRadar());
    var perZona = zoneAttive(), zone = Object.keys(perZona).sort(function (a, b) { return a.localeCompare(b, "it"); });
    if (zone.length) {
      var selezionaZona = el("select", { "aria-label": "Offerte per zona" }, el("option", { value: "", text: "Scegli una zona" }));
      zone.forEach(function (nome) {
        selezionaZona.appendChild(el("option", { value: nome, text: nome + " · " + plurale(perZona[nome].n, "offerta", "offerte") }));
      });
      selezionaZona.addEventListener("change", function () {
        if (selezionaZona.value) vaiAZona(selezionaZona.value);
      });
      v.appendChild(el("label", { class: "campo radar-zona" }, el("span", { text: "Offerte per zona" }), selezionaZona));
    }
    var zone = zoneAttive();
    var righe = Object.keys(zone).map(comune).filter(Boolean).sort(function (a, b) { return a.minuti - b.minuti; });
    v.appendChild(titoloSezione("Dalla più vicina"));
    if (!righe.length) v.appendChild(el("p", { class: "vuoto", text: "Nessuna offerta attiva con una zona riconosciuta." }));
    var blocco = el("div");
    righe.forEach(function (c) {
      var z = zone[c.nome];
      blocco.appendChild(el("button", { class: "zona-riga", onclick: function () { vaiAZona(c.nome); } },
        el("b", { text: c.minuti + "′" }),
        el("span", { text: c.nome }),
        el("small", { class: z.piva ? "piva" : "", text: plurale(z.n, "offerta", "offerte") + (z.piva ? ", " + z.piva + " in libera professione" : "") })));
    });
    v.appendChild(blocco);
    var senza = DATI.offerte.filter(function (o) { return !o.zona && eAttiva(o); }).length;
    v.appendChild(el("p", { class: "nota", text: (senza ? plurale(senza, "offerta attiva non ha", "offerte attive non hanno") + " una zona riconosciuta. " : "") +
      "Minuti e chilometri sono stime: la tabella si può correggere nel file data/comuni.csv." }));
  }

  // ---------- vista: report e andamento ----------
  function graficoContratti(v) {
    var conteggi = {};
    DATI.offerte.filter(eAttiva).forEach(function (o) { var k = o.etichetta || "Contratto non indicato"; conteggi[k] = (conteggi[k] || 0) + 1; });
    var voci = Object.keys(conteggi).map(function (k) { return [k, conteggi[k]]; }).sort(function (a, b) { return b[1] - a[1]; });
    if (!voci.length) { v.appendChild(el("p", { class: "vuoto", text: "Nessuna offerta attiva." })); return; }
    var massimo = voci[0][1], blocco = el("div", { class: "barre", role: "list" });
    voci.forEach(function (x) {
      var barra = el("i");
      barra.style.width = Math.max(2, Math.round(x[1] / massimo * 100)) + "%";
      blocco.appendChild(el("div", { class: "barra", role: "listitem" }, el("span", { text: x[0] }), el("span", { class: "pista" }, barra, el("b", { text: String(x[1]) }))));
    });
    v.appendChild(blocco);
  }
  function graficoNovita(v) {
    var perGiorno = {};
    DATI.report.forEach(function (r) { perGiorno[r.data] = (r.nuovi || []).length; });
    var giorni = [], i, base = Date.parse(DATI.oggi);
    for (i = 13; i >= 0; i--) giorni.push(new Date(base - i * 86400000).toISOString().slice(0, 10));
    var valori = giorni.map(function (g) { return perGiorno[g] === undefined ? null : perGiorno[g]; });
    var massimo = Math.max.apply(null, valori.map(function (x) { return x || 0; }));
    if (!massimo) { v.appendChild(el("p", { class: "vuoto", text: "Nessuna novità registrata negli ultimi 14 giorni." })); return; }
    var lettura = el("p", { class: "lettura", "aria-live": "polite", text: "Tocca una colonna per leggere il giorno." });
    var grafico = el("div", { class: "grafico-novita" });
    var colonne;
    var indiceMassimo = valori.indexOf(massimo);
    giorni.forEach(function (g, k) {
      if (k % 7 === 0) {
        colonne = el("div", { class: "colonne" });
        grafico.appendChild(colonne);
      }
      var val = valori[k] || 0, barra = el("i");
      barra.style.height = (massimo ? Math.round(val / massimo * 100) : 0) + "%";
      var testo = giornoBreve(g) + ": " + (valori[k] === null ? "nessun giro" : plurale(val, "novità", "novità"));
      var col = el("button", { class: "colonna" + (val ? "" : " zero"), "aria-label": testo, title: testo, onclick: function () {
        var precedente = grafico.querySelector(".scelta");
        if (precedente) precedente.classList.remove("scelta");
        col.classList.add("scelta"); lettura.textContent = testo;
      } }, (val && (k === indiceMassimo || k === giorni.length - 1)) ? el("b", { text: String(val) }) : null,
        el("span", { class: "altezza-colonna", "aria-hidden": "true" }, barra),
        el("span", { class: "giorno-colonna", "aria-hidden": "true", text: String(Number(g.slice(8))) }));
      colonne.appendChild(col);
    });
    v.appendChild(grafico);
    v.appendChild(lettura);
  }
  function voceReport(r) {
    var testo = (r.datore || r.titolo) + (r.zona ? ", " + r.zona : "") + (r.scadenza ? ", scade il " + giornoBreve(r.scadenza) : "");
    return el("button", { class: "voce", onclick: function () { apriScheda(r.id); } }, el("b", { text: String(r.punteggio) }), el("span", { text: testo }));
  }
  function vistaReport(v) {
    v.appendChild(el("h1", { class: "titolo", text: "Report" }));
    if (!DATI.report.length) { v.appendChild(el("p", { class: "vuoto", text: "Ancora nessun report. Arriva dopo il primo giro del Radar." })); return; }
    v.appendChild(titoloSezione("Offerte attive per contratto"));
    graficoContratti(v);
    v.appendChild(titoloSezione("Novità al giorno", "ultimi 14 giorni"));
    graficoNovita(v);
    v.appendChild(titoloSezione("Archivio dei giri"));
    DATI.report.forEach(function (rep, i) {
      var parti = [];
      if (rep.nuovi.length) parti.push(plurale(rep.nuovi.length, "novità", "novità"));
      if (rep.aggiornati.length) parti.push(rep.aggiornati.length + " aggiornate");
      if (rep.scadenze7.length) parti.push(plurale(rep.scadenze7.length, "scadenza", "scadenze"));
      if (rep.problemi.length) parti.push(plurale(rep.problemi.length, "fonte da controllare", "fonti da controllare"));
      var d = el("details", { class: "rep" }, el("summary", {}, giornoBreve(rep.data), el("small", { text: parti.join(", ") || "niente di nuovo" })));
      if (i === 0) d.open = true;
      [["Novità", rep.nuovi], ["Aggiornate", rep.aggiornati], ["Scadenze entro 7 giorni", rep.scadenze7], ["Le 5 migliori", rep.top5]].forEach(function (s) {
        if (!s[1].length) return;
        d.appendChild(el("h4", { text: s[0] }));
        s[1].forEach(function (r) {
          d.appendChild(voceReport(r));
          if (r.cambi && r.cambi.length && s[0] === "Aggiornate") d.appendChild(el("p", { class: "nota", text: "Cambiato: " + r.cambi.join("; ") }));
        });
      });
      if (rep.problemi.length) {
        d.appendChild(el("h4", { text: "Fonti da controllare" }));
        rep.problemi.forEach(function (p) { d.appendChild(el("p", { class: "prob", text: p })); });
      }
      d.appendChild(el("p", { class: "nota", text: plurale(rep.attivi, "offerta attiva", "offerte attive") + ", " + rep.fonti_lette + " fonti lette su " + rep.fonti_totali }));
      v.appendChild(d);
    });
  }

  // ---------- scheda offerta ----------
  function dato(nome, valore) {
    return el("div", { class: "dato" }, el("span", { text: nome }), el("span", { class: valore ? "" : "nd", text: valore || "n.d." }));
  }
  function testoEmail(o) {
    var modello = DATI.email_contatto || {};
    function riempi(s) {
      return (s || "").replace(/\{titolo\}/g, o.titolo || "").replace(/\{datore\}/g, o.datore || "").replace(/\{fonte\}/g, o.fonte || "").replace(/\{rif\}/g, o.rif || "");
    }
    return { oggetto: riempi(modello.oggetto || "Richiesta di informazioni – {titolo}"), testo: riempi(modello.testo || "") };
  }
  function copiaTesto(testo, bottone) {
    function fatto() { var prima = bottone.textContent; bottone.textContent = "Copiato"; setTimeout(function () { bottone.textContent = prima; }, 1600); }
    if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(testo).then(fatto, function () {}); return; }
    var area = el("textarea"); area.value = testo; document.body.appendChild(area); area.select();
    try { document.execCommand("copy"); fatto(); } catch (e) { /* copia non disponibile */ }
    document.body.removeChild(area);
  }
  function apriScheda(id) {
    var o = trova(id);
    var box = document.getElementById("scheda");
    box.textContent = "";
    var corpo = el("div");
    corpo.appendChild(el("button", { class: "chiudi", text: "‹ Indietro", onclick: chiudiScheda }));
    if (!o) {
      corpo.appendChild(el("p", { class: "vuoto", text: "Questa offerta non è più in elenco." }));
      box.appendChild(corpo); box.hidden = false; document.body.style.overflow = "hidden"; return;
    }
    var m = mio(o.id), g = giorniDa(o.scadenza);
    corpo.appendChild(el("div", { class: "capo" },
      el("div", {}, el("h2", { text: o.datore || o.titolo }), o.datore && o.titolo !== o.datore ? el("p", { class: "ruolo", text: o.titolo }) : null),
      anello(o.punteggio)));
    if (o.datato) corpo.appendChild(el("p", { class: "avviso rosso", text: "Annuncio datato: pubblicato il " + giorno(o.pubblicato) + ". Probabilmente non è più aperto." }));
    else if (o.scaduto) corpo.appendChild(el("p", { class: "avviso rosso", text: "Scadenza passata (" + giorno(o.scadenza) + ")." }));
    else if (g !== null && g <= 7) corpo.appendChild(el("p", { class: "avviso rosso", text: "Attenzione: " + quando(o) + " (" + giorno(o.scadenza) + ")." }));
    if (o.sparito_dal) corpo.appendChild(el("p", { class: "avviso", text: "Dal " + giorno(o.sparito_dal) + " non compare più nell'elenco della fonte: potrebbe essere chiuso." }));
    else if (o.fuori_elenco_dal) corpo.appendChild(el("p", { class: "avviso", text: "Dal " + giorno(o.fuori_elenco_dal) + " non compare più nell'elenco della fonte, ma il bando scade il " + giorno(o.scadenza) + ": resta aperto fino ad allora." }));
    if (o.cambi && o.cambi.length && eNuovo(o)) corpo.appendChild(el("p", { class: "avviso", text: "Aggiornato il " + giorno(o.data_novita) + ": " + o.cambi.join("; ") }));
    (o.avvisi || []).forEach(function (a) { corpo.appendChild(el("p", { class: "avviso", text: a })); });
    if (o.nota_manuale) corpo.appendChild(el("p", { class: "avviso", text: o.nota_manuale }));
    if (notaStrutturaNo(o)) corpo.appendChild(el("p", { class: "avviso", text: notaStrutturaNo(o) }));

    var azioni = el("div", { class: "azioni" });
    azioni.appendChild(el("a", { class: "azione principale", href: linkSicuro(o.url), target: "_blank", rel: "noopener noreferrer", text: "Apri l'annuncio originale" }));
    if (o.zona) azioni.appendChild(el("a", { class: "azione", href: "https://maps.apple.com/?dirflg=d&daddr=" + encodeURIComponent(o.zona + ", Trentino-Alto Adige, Italia"), target: "_blank", rel: "noopener noreferrer", text: "Indicazioni stradali" }));
    if (o.pdf_letti && o.pdf_letti.length && o.pdf_letti[0] !== o.url) azioni.appendChild(el("a", { class: "azione", href: linkSicuro(o.pdf_letti[0]), target: "_blank", rel: "noopener noreferrer", text: "Apri l'avviso in PDF" }));
    if (o.calendario) azioni.appendChild(el("a", { class: "azione", href: "ics/" + o.id + ".ics", text: "Scadenza nel calendario" }));
    if (o.excel) azioni.appendChild(el("a", { class: "azione", href: o.excel, download: "", text: "Excel costi-benefici" }));
    corpo.appendChild(azioni);
    if (o.conti) corpo.appendChild(el("p", { class: "avviso neutro", text: "In tasca circa " + o.conti.netto_ora.toLocaleString("it-IT") + " € netti all'ora (" + o.conti.netto_ora_porta_a_porta.toLocaleString("it-IT") + " contando il viaggio)" +
      (o.conti.turni_per_obiettivo ? ". Servirebbero " + o.conti.turni_per_obiettivo + " turni al mese per l'obiettivo" : "") + (o.conti.tariffa_stimata ? ". Compenso non dichiarato: stimo " + o.conti.tariffa + " €/h." : ".") }));
    if (o.email || o.pec) {
      corpo.appendChild(titoloSezione("Primo contatto"));
      bottoniPosta(corpo, o.id, o.email, o.pec, testoEmail(o), o.contatto);
      corpo.appendChild(el("p", { class: "nota", text: "È una richiesta di informazioni, non una candidatura. Parte dal tuo telefono solo quando tocchi Invia." }));
    }
    bloccoRisposte(corpo, o.contatto);

    corpo.appendChild(el("div", { class: "dati" },
      dato("Contratto", o.contratto), dato("Compenso", o.compenso), dato("Ore e turni", o.turni),
      dato("Zona", o.zona ? o.zona + ", circa " + o.minuti + " min e " + o.km + " km da " + DATI.casa
        : o.provincia ? "provincia di " + o.provincia + ", comune non indicato" : null),
      dato("Scadenza", o.scadenza ? giorno(o.scadenza) + alleOra(o) + (o.scadenza_frase ? " («" + o.scadenza_frase + "»)" : "") : null), dato("Pubblicato", o.pubblicato ? giorno(o.pubblicato) : null),
      dato("Struttura", o.struttura), dato("Contatti", [o.email, o.pec ? o.pec + " (PEC)" : null].filter(Boolean).join(", ") || null),
      dato("Fonte", o.fonte), dato("Visto dal", giorno(o.primo_visto) + (o.ultimo_visto ? ", ultimo controllo il " + giornoBreve(o.ultimo_visto) : ""))));

    corpo.appendChild(titoloSezione("Perché " + o.punteggio + " punti su 100"));
    var misure = el("div", { class: "dati" });
    (o.dettaglio_punteggio || []).forEach(function (d) {
      var r = el("div", { class: "misura" },
        el("div", { class: "sopra" }, el("span", { text: d.voce }), el("b", { text: d.max ? d.punti + " su " + d.max : String(d.punti) })));
      if (d.max) { var bin = el("div", { class: "binario" }), pieno = el("i"); pieno.style.width = Math.max(0, Math.round(d.punti / d.max * 100)) + "%"; bin.appendChild(pieno); r.appendChild(bin); }
      r.appendChild(el("small", { text: d.motivo }));
      misure.appendChild(r);
    });
    corpo.appendChild(misure);

    corpo.appendChild(titoloSezione("Il mio stato"));
    var stati = el("div", { class: "stati" });
    Object.keys(ETICHETTE).forEach(function (s) {
      stati.appendChild(el("button", { class: m.stato === s ? "scelto" : "", text: ETICHETTE[s], "aria-pressed": String(m.stato === s), onclick: function () {
        MIEI[o.id] = MIEI[o.id] || {};
        MIEI[o.id].stato = MIEI[o.id].stato === s ? "" : s;
        salvaMiei(); var y = box.scrollTop; apriScheda(o.id); box.scrollTop = y; disegna();
      } }));
    });
    corpo.appendChild(stati);
    var appunto = el("textarea", { class: "appunto", placeholder: "Appunti (restano su questo telefono)", "aria-label": "Appunti personali" });
    appunto.value = m.nota || "";
    appunto.addEventListener("input", function () { MIEI[o.id] = MIEI[o.id] || {}; MIEI[o.id].nota = appunto.value; salvaMiei(); });
    corpo.appendChild(appunto);

    if (o.estratto) {
      corpo.appendChild(titoloSezione("Dall'annuncio"));
      corpo.appendChild(el("p", { class: "estratto", text: o.estratto }));
    }
    corpo.appendChild(el("p", { class: "nota", text: "Dati estratti in automatico: possono contenere errori. Controlla sempre l'annuncio originale." }));
    box.appendChild(corpo);
    box.hidden = false; box.scrollTop = 0;
    document.body.style.overflow = "hidden";
    if (location.hash !== "#o=" + o.id) history.pushState({ scheda: o.id }, "", "#o=" + o.id);
  }
  function chiudiScheda() {
    var box = document.getElementById("scheda");
    if (box.hidden) return;
    box.hidden = true; document.body.style.overflow = "";
    if (location.hash.indexOf("#o=") === 0) history.replaceState(null, "", location.pathname + location.search);
  }
  window.addEventListener("popstate", function () { document.getElementById("scheda").hidden = true; document.body.style.overflow = ""; });
  document.addEventListener("keydown", function (ev) { if (ev.key === "Escape") chiudiScheda(); });

  // ---------- memoria sul telefono: agenda e conti ----------
  function leggiChiave(k, base) { try { return JSON.parse(localStorage.getItem(k) || "null") || base; } catch (e) { return base; } }
  function salvaChiave(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* memoria non disponibile */ } }
  var AGENDA = leggiChiave("radar-agenda", { giorni: {} });
  var CONTI_MIEI = leggiChiave("radar-conti", {});
  var MESE_AGENDA = null, GIORNO_SCELTO = null, AVVISO_AGENDA = "", ALTRO = "strutture", CERCA_STR = "", TIPO_STR = "";
  var GIORNI_SETT = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"];
  var MESI_LUNGHI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];
  var TIPI_TURNO = { M: ["Mattina", 7], P: ["Pomeriggio", 7], N: ["Notte", 10], G: ["Giornata", 12], X: ["Impegno personale", 0] };

  function isoDi(d) { return d.getUTCFullYear() + "-" + ("0" + (d.getUTCMonth() + 1)).slice(-2) + "-" + ("0" + d.getUTCDate()).slice(-2); }
  function dataDi(iso) { var p = iso.split("-"); return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])); }
  function piu(iso, n) { var d = dataDi(iso); d.setUTCDate(d.getUTCDate() + n); return isoDi(d); }
  function giornoSett(iso) { return (dataDi(iso).getUTCDay() + 6) % 7; }   // 0 = lunedì
  function lunedi(iso) { return piu(iso, -giornoSett(iso)); }
  function nomeGiorno(iso) { return GIORNI_SETT[giornoSett(iso)] + " " + Number(iso.slice(8)); }
  function euro(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".") + " €"; }
  function conti() {
    var c = copia(DATI.conti || {}), k;
    for (k in CONTI_MIEI) if (CONTI_MIEI[k] !== null && CONTI_MIEI[k] !== "") c[k] = Number(CONTI_MIEI[k]);
    var contributi = c.coefficiente * c.enpapi;
    c.quota = 1 - contributi - (c.coefficiente - contributi) * c.imposta;
    return c;
  }

  // <turni-assegnati>
  // 19/12 sera: l'Agenda proponeva di offrire alle strutture il 6, 7, 14, 15, 22, 26 e 27/01, già assegnati da Molino e
  // Vannetti nelle loro email. I turni assegnati (resoconto → turni_date) contano come turni: non si offrono, spostano i
  // giorni liberi e entrano nel conto del mese (ore stimate come per i turni scritti a mano). Un turno scritto a mano
  // nello stesso giorno vince.
  function tipoDaSigla(s) {
    // Sigle di Molino (SO, M, P, SP, N) e turni di Vannetti (primo, secondo, notte): «primo» comincia per p ma è la mattina.
    s = String(s || "").toLowerCase().trim();
    if (/^(n|notte|notti)$/.test(s)) return "N";
    if (/^(m|so|primo|mattina|mattino)$/.test(s)) return "M";
    if (/^(p|sp|secondo|pomeriggio)$/.test(s)) return "P";
    return "G";
  }
  function turniAssegnati(resoconto) {
    var mappa = {};
    (resoconto || []).forEach(function (r) {
      (r.turni_date || []).forEach(function (t) {
        // 20/12: se la struttura ha scritto l'orario (Vannetti: primo 6-14), le ore sono quelle, non la stima.
        var tipo = tipoDaSigla(t.turno), ore = t.ore || TIPI_TURNO[tipo][1], prima = mappa[t.data];
        if (!prima) {
          mappa[t.data] = { tipo: tipo, dove: r.nome, ore: ore, tariffa: r.euro_ora || 0, km: r.km || 0, assegnato: true, sigla: t.turno };
          if (t.dalle && t.alle) mappa[t.data].orario = t.dalle + "-" + t.alle;
          return;
        }
        // Due strutture nello stesso giorno (17/01: notte a Molino e secondo a Vannetti): un giorno solo, da controllare.
        var soldi = prima.ore * prima.tariffa + ore * (r.euro_ora || 0);
        prima.dove += " + " + r.nome; prima.sigla += " + " + t.turno; prima.ore += ore;
        prima.tariffa = prima.ore ? Math.round(soldi / prima.ore * 100) / 100 : 0; prima.km += r.km || 0; prima.doppio = true;
        if (tipo === "N") prima.tipo = "N";
      });
    });
    return mappa;
  }
  // </turni-assegnati>
  function turnoDel(g) { return AGENDA.giorni[g] || turniAssegnati(DATI.resoconto)[g]; }
  // Due giorni liberi per ogni settimana (lun-dom). Non sono fissi: si spostano da soli quando aggiungi un turno,
  // preferendo sabato e domenica, poi due giorni vicini. Il giorno dopo una notte è smonto, non riposo.
  function settimana(lun) {
    var giorni = [], i, g;
    for (i = 0; i < 7; i++) {
      g = piu(lun, i);
      var t = turnoDel(g), ieri = turnoDel(piu(g, -1));
      giorni.push({ iso: g, turno: t && t.tipo !== "X" ? t : null, impegno: t && t.tipo === "X" ? t : null, smonto: !!(ieri && ieri.tipo === "N") && !(t && t.tipo !== "X") });
    }
    var liberi = giorni.filter(function (x) { return !x.turno && !x.smonto; }).map(function (x) { return giornoSett(x.iso); });
    var migliore = null, a, b, punti;
    for (a = 0; a < liberi.length; a++) for (b = a + 1; b < liberi.length; b++) {
      punti = (liberi[a] >= 5 ? 3 : 1) + (liberi[b] >= 5 ? 3 : 1) + (liberi[b] - liberi[a] === 1 ? 2 : 0) + (liberi[b] === 6 && liberi[a] === 4 ? 1 : 0) + (liberi[b] === 5 && liberi[a] === 4 ? 1 : 0);
      if (!migliore || punti > migliore.punti) migliore = { punti: punti, giorni: [liberi[a], liberi[b]] };
    }
    var riposi = migliore ? migliore.giorni : liberi.slice(0, 1);
    giorni.forEach(function (x) { x.riposo = riposi.indexOf(giornoSett(x.iso)) >= 0; x.offribile = !x.turno && !x.smonto && !x.riposo && !x.impegno; });
    return { lun: lun, giorni: giorni, mancano: Math.max(0, 2 - liberi.length), weekendLibero: riposi.indexOf(5) >= 0 && riposi.indexOf(6) >= 0 };
  }
  // <coda-vuota>
  // 07/12: la coda vuota diceva «tutte contattate» anche quando restavano strutture fuori dalla selezione di Michael.
  function notaCodaVuota(info) {
    var n = (info && info.fuori_selezione) || 0;
    if (!n) return "Nessuna lettera in coda: tutte le strutture con un indirizzo sono già state contattate.";
    var p = info.fuori_prima || {};
    var dove = p.nome ? " (" + (n === 1 ? "" : "la più vicina: ") + p.nome +
      (p.minuti !== null && p.minuti !== undefined ? ", " + p.minuti + " min" : "") + ")" : "";
    return "Le strutture che hai scelto per le lettere sono già state contattate. " + (n === 1
      ? "Un'altra struttura con un indirizzo non ha ancora ricevuto nulla" + dove + ": si aggiunge alla selezione solo se lo decidi tu."
      : "Altre " + n + " strutture con un indirizzo non hanno ancora ricevuto nulla" + dove + ": si aggiungono alla selezione solo se lo decidi tu.");
  }
  // </coda-vuota>
  // <giorni-da-offrire>
  // 04/12: l'Agenda proponeva di offrire alle strutture tutti i giorni di dicembre, mentre Michael è dipendente ASDAA
  // fino al 30/12 (config.yaml → profilo.dipendente_fino_al): prima di quel giorno non si offrono turni.
  // 09/12: Michael ha scritto alle strutture «disponibile dal 5/1/2027» (config.yaml → profilo.disponibile_dal):
  // anche i giorni tra la fine del lavoro da dipendente e quella data non si offrono.
  function daOffrire(iso, mese, oggi, finoAl, dal) {
    return iso.slice(0, 7) === mese && iso >= (oggi || "") && (!finoAl || iso > finoAl) && (!dal || iso >= dal);
  }
  function primoOffribile(finoAl, dal) {
    var primo = "";
    if (finoAl) {
      var dopo = new Date(Date.UTC(+finoAl.slice(0, 4), +finoAl.slice(5, 7) - 1, +finoAl.slice(8, 10) + 1));
      primo = dopo.getUTCFullYear() + "-" + ("0" + (dopo.getUTCMonth() + 1)).slice(-2) + "-" + ("0" + dopo.getUTCDate()).slice(-2);
    }
    return dal && dal > primo ? dal : primo;
  }
  // 11/12: a dicembre l'Agenda diceva «Nessun giorno da offrire in questo mese senza toccare i giorni liberi»,
  // ma il motivo era la data (disponibile dal 05/01), non i giorni liberi.
  function testoNienteDaOffrire(mese, oggi, finoAl, dal) {
    var primo = primoOffribile(finoAl, dal);
    if (primo && primo.slice(0, 7) > mese) return "Nessun giorno da offrire in questo mese: puoi offrire turni dal " + primo.slice(8, 10) + "/" + primo.slice(5, 7) + ".";
    return "Nessun giorno da offrire in questo mese senza toccare i giorni liberi.";
  }
  function notaDipendente(mese, oggi, finoAl, dal) {
    function gm(iso) { return iso.slice(8, 10) + "/" + iso.slice(5, 7); }
    var primo = primoOffribile(finoAl, dal);
    var conDal = !!dal && dal > primoOffribile(finoAl, "");
    if (!primo || primo <= (oggi || "") || primo.slice(0, 7) < mese) return "";
    var dip = finoAl && finoAl >= (oggi || "");
    if (!conDal) return "Fino al " + gm(finoAl) + " sei dipendente: puoi offrire turni solo dal " + gm(primo) + ".";
    return (dip ? "Fino al " + gm(finoAl) + " sei dipendente e alle strutture hai detto" : "Alle strutture hai detto")
      + " che sei disponibile dal " + gm(primo) + ": puoi offrire turni solo da quel giorno.";
  }
  // </giorni-da-offrire>
  function riposiDi(lun) { return settimana(lun).giorni.filter(function (x) { return x.riposo; }).map(function (x) { return x.iso; }); }
  function mettiTurno(iso, turno) {
    var lun = lunedi(iso), prima = riposiDi(lun);
    if (turno) AGENDA.giorni[iso] = turno; else delete AGENDA.giorni[iso];
    salvaChiave("radar-agenda", AGENDA);
    var s = settimana(lun), dopo = riposiDi(lun);
    var persi = prima.filter(function (x) { return dopo.indexOf(x) < 0; }), nuovi = dopo.filter(function (x) { return prima.indexOf(x) < 0; });
    AVVISO_AGENDA = s.mancano ? "Attenzione: in questa settimana " + (s.mancano === 2 ? "non resta nessun giorno libero" : "resta un solo giorno libero") + ". Sposta o rifiuta un turno."
      : (persi.length && nuovi.length ? "Giorno libero spostato da " + persi.map(nomeGiorno).join(" e ") + " a " + nuovi.map(nomeGiorno).join(" e ") + "." : "");
  }
  function turniDelMese(mese) {
    var ass = turniAssegnati(DATI.resoconto), giorni = {};
    Object.keys(AGENDA.giorni).concat(Object.keys(ass)).forEach(function (g) { giorni[g] = 1; });
    return Object.keys(giorni).filter(function (g) { var t = turnoDel(g); return g.slice(0, 7) === mese && t && t.tipo !== "X"; }).sort()
      .map(function (g) { var t = copia(turnoDel(g)); t.iso = g; return t; });
  }
  function contoMese(mese) {
    var c = conti(), turni = turniDelMese(mese), fatturato = 0, ore = 0, viaggi = 0;
    turni.forEach(function (t) { fatturato += (t.ore || 0) * (t.tariffa || 0); ore += t.ore || 0; viaggi += 2 * (t.km || 0) * c.costo_km; });
    // Un giorno con due turni assegnati (due strutture) conta due turni.
    var n = turni.reduce(function (a, t) { return a + (t.assegnato && t.sigla ? String(t.sigla).split(" + ").length : 1); }, 0);
    return { turni: n, ore: ore, fatturato: fatturato, netto: fatturato * c.quota - viaggi - c.spese_fisse_mese - c.fondo_pensione_mese };
  }
  function luoghi() {
    var visti = {}, elenco = [];
    (DATI.strutture || []).forEach(function (s) { if (!visti[s.nome]) { visti[s.nome] = 1; elenco.push({ nome: s.nome, km: s.km || 0, tariffa: null }); } });
    DATI.offerte.forEach(function (o) { var n = o.datore || o.titolo; if (o.piva && !visti[n]) { visti[n] = 1; elenco.push({ nome: n, km: o.km || 0, tariffa: o.euro_ora }); } });
    return elenco;
  }
  function campoNumero(etichetta, valore, alCambio, passo) {
    var i = el("input", { type: "number", inputmode: "decimal", step: passo || "1", value: valore === null || valore === undefined ? "" : String(valore), "aria-label": etichetta });
    i.addEventListener("change", function () { alCambio(i.value === "" ? null : Number(i.value)); });
    return el("label", { class: "campo" }, el("span", { text: etichetta }), i);
  }

  // ---------- vista: agenda ----------
  function vistaAgenda(v) {
    if (!MESE_AGENDA) MESE_AGENDA = (DATI.oggi || isoDi(new Date())).slice(0, 7);
    var primo = MESE_AGENDA + "-01", anno = +MESE_AGENDA.slice(0, 4), mese = +MESE_AGENDA.slice(5, 7);
    function sposta(n) { var d = dataDi(primo); d.setUTCMonth(d.getUTCMonth() + n); MESE_AGENDA = isoDi(d).slice(0, 7); GIORNO_SCELTO = null; AVVISO_AGENDA = ""; disegna(); }
    v.appendChild(el("h1", { class: "titolo", text: "Agenda" }));
    v.appendChild(el("p", { class: "sotto-titolo", text: "Due giorni liberi a settimana, sempre. Si spostano da soli quando aggiungi un turno." }));
    v.appendChild(el("div", { class: "mese-nav" },
      el("button", { "aria-label": "Mese precedente", text: "‹", onclick: function () { sposta(-1); } }),
      el("b", { text: MESI_LUNGHI[mese - 1] + " " + anno }),
      el("button", { "aria-label": "Mese successivo", text: "›", onclick: function () { sposta(1); } })));
    if (AVVISO_AGENDA) v.appendChild(el("p", { class: "avviso" + (AVVISO_AGENDA.indexOf("Attenzione") === 0 ? " rosso" : ""), role: "status", text: AVVISO_AGENDA }));

    var griglia = el("div", { class: "calendario" });
    GIORNI_SETT.forEach(function (g) { griglia.appendChild(el("span", { class: "capo-giorno", text: g })); });
    var lun = lunedi(primo), settimane = [], scadenze = {}, incontri = {};
    DATI.offerte.forEach(function (o) { if (o.scadenza && eAttiva(o)) scadenze[o.scadenza] = (scadenze[o.scadenza] || 0) + 1; });
    (DATI.incontri || []).forEach(function (x) { incontri[x.data] = x; });
    while (lun.slice(0, 7) <= MESE_AGENDA) { settimane.push(settimana(lun)); lun = piu(lun, 7); if (settimane.length > 5) break; }
    settimane.forEach(function (s) {
      s.giorni.forEach(function (x) {
        var fuori = x.iso.slice(0, 7) !== MESE_AGENDA, classi = "giorno-cal";
        if (fuori) classi += " fuori";
        if (x.turno) classi += " turno"; else if (x.riposo) classi += " riposo"; else if (x.smonto) classi += " smonto";
        if (x.iso === DATI.oggi) classi += " oggi";
        if (x.iso === GIORNO_SCELTO) classi += " scelto";
        var sigla = x.turno ? x.turno.tipo : (x.impegno ? "•" : (x.smonto ? "sm" : (x.riposo ? "lib" : "")));
        var voce = nomeGiorno(x.iso) + (x.turno ? ", turno " + TIPI_TURNO[x.turno.tipo][0] : x.riposo ? ", giorno libero" : x.smonto ? ", smonto notte" : "");
        griglia.appendChild(el("button", { class: classi, "aria-label": voce, onclick: function () { GIORNO_SCELTO = x.iso; AVVISO_AGENDA = ""; disegna(); } },
          el("b", { text: String(Number(x.iso.slice(8))) }), el("small", { text: sigla }),
          (scadenze[x.iso] || incontri[x.iso]) ? el("i", { class: incontri[x.iso] ? "punto incontro" : "punto" }) : null));
      });
    });
    v.appendChild(griglia);
    v.appendChild(el("div", { class: "legenda" }, el("span", {}, el("i", { class: "piva" }), "Turno"), el("span", {}, el("i", { class: "lib" }), "Giorno libero"), el("span", {}, el("i", {}), "Scadenza o incontro")));

    if (GIORNO_SCELTO) v.appendChild(schedaGiorno(GIORNO_SCELTO, scadenze, incontri));

    var cm = contoMese(MESE_AGENDA), c = conti();
    var weekendLiberi = settimane.filter(function (s) { return s.weekendLibero; }).length;
    v.appendChild(titoloSezione("Il mese"));
    v.appendChild(el("div", { class: "dati" },
      dato("Turni", cm.turni ? cm.turni + " (" + cm.ore + " ore)" : "nessuno"),
      dato("Fatturato", cm.turni ? euro(cm.fatturato) : null),
      dato("Netto stimato", cm.turni ? euro(cm.netto) + " su " + euro(c.obiettivo_netto_mese) + " di obiettivo" : null),
      dato("Weekend liberi", weekendLiberi + " su " + settimane.length)));
    var assMese = turniDelMese(MESE_AGENDA).filter(function (t) { return t.assegnato; });
    if (assMese.length) {
      var doveAss = [];
      var nAss = 0;
      assMese.forEach(function (t) {
        nAss += t.sigla.split(" + ").length;
        t.dove.split(" + ").forEach(function (d) { if (doveAss.indexOf(d) < 0) doveAss.push(d); });
      });
      v.appendChild(el("p", { class: "nota", text: plurale(nAss, "turno assegnato", "turni assegnati") + " dalle strutture nelle loro email (" +
        doveAss.join(", ") + "): già nel calendario, con le ore stimate. Toccali per correggerli." }));
      assMese.filter(function (t) { return t.doppio; }).forEach(function (t) {
        v.appendChild(el("p", { class: "avviso rosso", text: nomeGiorno(t.iso) + " " + MESI_LUNGHI[+t.iso.slice(5, 7) - 1] + ": due turni assegnati (" +
          t.dove + ": " + t.sigla + "). Controlla gli orari: se si sovrappongono, avvisa una delle due strutture." }));
      });
    }
    settimane.forEach(function (s) { if (s.mancano) v.appendChild(el("p", { class: "avviso rosso", text: "Settimana del " + Number(s.lun.slice(8)) + " " + MESI[+s.lun.slice(5, 7) - 1] + ": " + (s.mancano === 2 ? "nessun giorno libero" : "un solo giorno libero") + "." })); });
    if (cm.turni && weekendLiberi < 2) v.appendChild(el("p", { class: "avviso", text: "Meno di due weekend liberi questo mese: se puoi, sposta un turno del sabato o della domenica in settimana." }));

    var offribili = [];
    settimane.forEach(function (s) { s.giorni.forEach(function (x) { if (x.offribile && daOffrire(x.iso, MESE_AGENDA, DATI.oggi, DATI.dipendente_fino_al, DATI.disponibile_dal)) offribili.push(x.iso); }); });
    v.appendChild(titoloSezione("Giorni che puoi offrire", offribili.length ? String(offribili.length) : null));
    var notaDip = notaDipendente(MESE_AGENDA, DATI.oggi, DATI.dipendente_fino_al, DATI.disponibile_dal);
    if (notaDip) v.appendChild(el("p", { class: "avviso", text: notaDip }));
    if (offribili.length) {
      var testo = "Disponibilità di " + MESI_LUNGHI[mese - 1] + ": " + offribili.map(nomeGiorno).join(", ") + ".";
      v.appendChild(el("p", { class: "vuoto", text: offribili.map(nomeGiorno).join(", ") }));
      var bCopia = el("button", { class: "azione", text: "Copia le disponibilità" });
      bCopia.addEventListener("click", function () { copiaTesto(testo, bCopia); });
      var turni = turniDelMese(MESE_AGENDA);
      var az = el("div", { class: "azioni" }, bCopia);
      if (turni.length) az.appendChild(el("a", { class: "azione", href: "data:text/calendar;charset=utf-8," + encodeURIComponent(icsTurni(turni)), download: "turni-" + MESE_AGENDA + ".ics", text: "Turni nel calendario" }));
      v.appendChild(az);
      v.appendChild(el("p", { class: "nota", text: "Sono i giorni senza turni che non servono come giorni liberi. Se ne dai via uno, i giorni liberi restano due." }));
    } else v.appendChild(el("p", { class: "vuoto", text: testoNienteDaOffrire(MESE_AGENDA, DATI.oggi, DATI.dipendente_fino_al, DATI.disponibile_dal) }));
    v.appendChild(el("button", { class: "collegamento", text: "Planner dei turni tra più strutture", onclick: function () { cambiaVista("planner"); } }));
    v.appendChild(el("button", { class: "collegamento", text: "Scadenze degli annunci", onclick: function () { cambiaVista("scadenze"); } }));
  }
  function icsTurni(turni) {
    var orari = { M: ["070000", "140000"], P: ["140000", "210000"], N: ["210000", "070000"], G: ["070000", "190000"] };
    var r = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Radar Infermiere//IT"];
    turni.forEach(function (t) {
      var g = t.iso.replace(/-/g, ""), fine = (t.tipo === "N" ? piu(t.iso, 1) : t.iso).replace(/-/g, ""), o = orari[t.tipo] || orari.M;
      r.push("BEGIN:VEVENT", "UID:turno-" + t.iso + "@radar-infermiere", "DTSTAMP:" + g + "T000000Z", "DTSTART;TZID=Europe/Rome:" + g + "T" + o[0], "DTEND;TZID=Europe/Rome:" + fine + "T" + o[1],
        "SUMMARY:Turno " + TIPI_TURNO[t.tipo][0] + (t.dove ? " - " + String(t.dove).replace(/[,;\\\n]/g, " ") : ""), "END:VEVENT");
    });
    r.push("END:VCALENDAR");
    return r.join("\r\n");
  }
  function schedaGiorno(iso, scadenze, incontri) {
    // 20/12: il modulo parte dal turno assegnato (tipo, struttura, ore scritte, tariffa), non da una Mattina di 7 ore.
    var ass0 = turniAssegnati(DATI.resoconto)[iso];
    var t = AGENDA.giorni[iso] || (ass0 && !ass0.doppio ? { tipo: ass0.tipo, dove: ass0.dove, ore: ass0.ore, tariffa: ass0.tariffa } : {}), c = conti(), box = el("div", { class: "pannello" });
    box.appendChild(el("h3", { text: nomeGiorno(iso) + " " + MESI_LUNGHI[+iso.slice(5, 7) - 1] }));
    if (incontri[iso]) box.appendChild(el("p", { class: "avviso", text: (tipoIncontro(incontri[iso], "Incontro") + " con ") + incontri[iso].nome + (incontri[iso].ora ? " alle " + incontri[iso].ora : "") }));
    var ass = turniAssegnati(DATI.resoconto)[iso];
    if (ass && !AGENDA.giorni[iso]) box.appendChild(el("p", { class: "avviso", text: "Turno assegnato da " + ass.dove + " («" + ass.sigla + "»" + (ass.orario ? ", " + ass.orario.replace("-", "–") : "") + ", " + ass.ore + " h), letto dalla loro email. Se l'aggiungi qui puoi correggere ore e tipo." }));
    if (scadenze[iso]) box.appendChild(el("p", { class: "nota", text: plurale(scadenze[iso], "annuncio scade", "annunci scadono") + " in questo giorno." }));
    var tipo = el("select", { "aria-label": "Tipo di turno" });
    Object.keys(TIPI_TURNO).forEach(function (k) { var o = el("option", { value: k, text: TIPI_TURNO[k][0] }); if ((t.tipo || "M") === k) o.selected = true; tipo.appendChild(o); });
    var dove = el("input", { type: "text", list: "luoghi", placeholder: "Dove (struttura)", value: t.dove || "", "aria-label": "Struttura" });
    var lista = el("datalist", { id: "luoghi" });
    var noti = luoghi(); noti.forEach(function (l) { lista.appendChild(el("option", { value: l.nome })); });
    var ore = el("input", { type: "number", inputmode: "decimal", value: String(t.ore || TIPI_TURNO[t.tipo || "M"][1]), "aria-label": "Ore" });
    var tariffa = el("input", { type: "number", inputmode: "decimal", value: String(t.tariffa || c.tariffa_predefinita), "aria-label": "Euro all'ora" });
    tipo.addEventListener("change", function () { ore.value = String(TIPI_TURNO[tipo.value][1]); });
    dove.addEventListener("change", function () { var l = noti.filter(function (x) { return x.nome === dove.value; })[0]; if (l && l.tariffa) tariffa.value = String(l.tariffa); });
    box.appendChild(el("div", { class: "modulo" }, el("label", { class: "campo largo" }, el("span", { text: "Turno" }), tipo), el("label", { class: "campo largo" }, el("span", { text: "Dove" }), dove, lista),
      el("label", { class: "campo" }, el("span", { text: "Ore" }), ore), el("label", { class: "campo" }, el("span", { text: "€ all'ora" }), tariffa)));
    var az = el("div", { class: "azioni" });
    az.appendChild(el("button", { class: "azione principale", text: AGENDA.giorni[iso] ? "Aggiorna" : "Aggiungi", onclick: function () {
      var l = noti.filter(function (x) { return x.nome === dove.value; })[0];
      mettiTurno(iso, { tipo: tipo.value, dove: dove.value.trim(), ore: tipo.value === "X" ? 0 : Number(ore.value) || 0, tariffa: tipo.value === "X" ? 0 : Number(tariffa.value) || 0, km: l ? l.km : 0 });
      disegna();
    } }));
    if (AGENDA.giorni[iso]) az.appendChild(el("button", { class: "azione", text: "Togli", onclick: function () { mettiTurno(iso, null); disegna(); } }));
    az.appendChild(el("button", { class: "azione", text: "Chiudi", onclick: function () { GIORNO_SCELTO = null; disegna(); } }));
    box.appendChild(az);
    return box;
  }

  // <planner> (funzioni pure, provate da tests/prova.py con node)
  // 12/12: Michael vuole un planner vero, come la pagina Conti: inserisce i turni giorno per giorno (anche due o tre
  // in un giorno, in strutture diverse) e l'app gli dà consigli settimana per settimana e sul mese intero.
  // Regole di Michael: due giorni liberi veri a settimana (lo smonto dopo la notte non conta), 11 ore di riposo tra un
  // giorno di lavoro e l'altro, tempo di viaggio nei doppi turni, minimi e massimi delle strutture, obiettivo netto,
  // tetto del forfettario (85.000 €, oltre 100.000 si esce subito).
  function minutiDi(s) { var p = String(s || "0:0").split(":"); return (+p[0] || 0) * 60 + (+p[1] || 0); }
  // 27/12: con il giorno si contano le ore vere anche quando cambia l'ora, come nell'app del PC: una notte a fine marzo
  // dura un'ora in meno, a fine ottobre una in più.
  function oreDi(t, iso) {
    var a = minutiDi(t.inizio), b = minutiDi(t.fine);
    if (b <= a) b += 1440;
    if (!iso) return (b - a) / 60;
    var p = iso.split("-");
    function quando(min) { return new Date(+p[0], +p[1] - 1, +p[2], 0, min).getTime(); }
    return (quando(b) - quando(a)) / 3600000;
  }
  function numGiorno(iso) { var p = iso.split("-"); return Math.round(Date.UTC(+p[0], +p[1] - 1, +p[2]) / 86400000); }
  function isoDaNum(n) { var d = new Date(n * 86400000); return d.getUTCFullYear() + "-" + ("0" + (d.getUTCMonth() + 1)).slice(-2) + "-" + ("0" + d.getUTCDate()).slice(-2); }
  function ore1(x) { return (Math.round(x * 10) / 10).toLocaleString("it-IT"); }
  function euroP(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".") + " €"; }
  var NOMI_GG = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"], MESI_P = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"];
  function etichettaGiorno(iso) { var n = numGiorno(iso); return NOMI_GG[(n + 3) % 7] + " " + Number(iso.slice(8)) + " " + MESI_P[+iso.slice(5, 7) - 1]; }
  // 27/12: giorni festivi in Italia, come nell'app del PC. Il 4 ottobre è tornato festa nazionale dal 2026 (legge 151/2025).
  var FESTIVI = { "01-01": "Capodanno", "01-06": "Epifania", "04-25": "Liberazione", "05-01": "Festa del lavoro", "06-02": "Repubblica", "08-15": "Ferragosto",
    "10-04": "San Francesco", "11-01": "Ognissanti", "12-08": "Immacolata", "12-25": "Natale", "12-26": "Santo Stefano" };
  function pasqua(a) {
    var i = Math.floor, g = a % 19, c = i(a / 100), h = (c - i(c / 4) - i((8 * c + 13) / 25) + 19 * g + 15) % 30, k = h - i(h / 28) * (1 - i(29 / (h + 1)) * i((21 - g) / 11));
    var l = k - (a + i(a / 4) + k + 2 - c + i(c / 4)) % 7, m = 3 + i((l + 40) / 44), d = l + 28 - 31 * i(m / 4);
    return a + "-" + ("0" + m).slice(-2) + "-" + ("0" + d).slice(-2);
  }
  function festivo(iso) {
    var a = +iso.slice(0, 4), md = iso.slice(5);
    if (FESTIVI[md] && !(md === "10-04" && a < 2026)) return FESTIVI[md];
    var p = pasqua(a);
    return iso === p ? "Pasqua" : iso === isoDaNum(numGiorno(p) + 1) ? "Pasquetta" : "";
  }
  function scegliLiberi(liberi) {
    // Stessa scelta dell'Agenda: prima sabato e domenica, poi due giorni vicini.
    var migliore = null, a, b, p;
    for (a = 0; a < liberi.length; a++) for (b = a + 1; b < liberi.length; b++) {
      p = (liberi[a] >= 5 ? 3 : 1) + (liberi[b] >= 5 ? 3 : 1) + (liberi[b] - liberi[a] === 1 ? 2 : 0);
      if (!migliore || p > migliore.p) migliore = { p: p, g: [liberi[a], liberi[b]] };
    }
    return migliore ? migliore.g : liberi.slice(0, 1);
  }
  // 22/12: il netto non toglieva maternità ENPAPI, bolli e minimo ENPAPI (come nell'app del PC). Il 4% integrativo non
  // c'è: lo paga il cliente in più. Se nell'anno (stima) il 16% resta sotto il minimo, conta il minimo, diviso in
  // proporzione al fatturato. Bollo: 2 € per fattura oltre 77,47 €, una fattura al mese per struttura.
  function vociFisco(fatt, perStr, annoStimato, o) {
    var f = o.fisco, v = { enpapi: 0, maternita: 0, imposta: 0, bolli: 0, totale: 0, minimo: false };
    if (!fatt) return v;
    if (!f) { v.totale = fatt * (1 - o.quota); return v; }
    var quota16 = f.coefficiente * f.enpapi;
    v.minimo = annoStimato * quota16 < f.minimo;
    v.enpapi = v.minimo ? f.minimo * fatt / annoStimato : fatt * quota16;
    v.maternita = f.maternita / 12;
    v.imposta = Math.max(0, fatt * f.coefficiente - v.enpapi - v.maternita) * f.imposta;
    Object.keys(perStr).forEach(function (nome) { if (perStr[nome].fatturato > 77.47) v.bolli += 2; });
    v.totale = v.enpapi + v.maternita + v.imposta + v.bolli;
    return v;
  }
  function analizzaMese(giorni, mese, strutture, o) {
    var primo = numGiorno(mese + "-01"), ultimo = numGiorno(isoDaNum(numGiorno(mese + "-28") + 4).slice(0, 7) + "-01") - 1;
    var lun0 = primo - ((primo + 3) % 7), dom1 = ultimo + (6 - ((ultimo + 3) % 7));
    var seq = [], lavoro = {}, smonto = {}, avvisi = [], n, k;
    function info(nome) { return strutture[nome] || {}; }
    function avv(livello, testo, extra) { var a = { livello: livello, testo: testo }; for (var x in extra || {}) a[x] = extra[x]; avvisi.push(a); }
    // Lo stesso problema ripetuto ogni settimana diventa un consiglio solo, con l'elenco dei giorni.
    var gruppi = {};
    function avvG(livello, chiave, quando, singolo, plurale, extra) {
      if (gruppi[chiave]) { gruppi[chiave].quando.push(quando); return; }
      var a = { livello: livello, testo: "", quando: [quando], singolo: singolo, plurale: plurale };
      for (var x in extra || {}) a[x] = extra[x];
      gruppi[chiave] = a; avvisi.push(a);
    }
    function elencoGiorni(lista) { return lista.length === 1 ? lista[0] : lista.slice(0, -1).join(", ") + " e " + lista[lista.length - 1]; }
    for (n = lun0 - 1; n <= dom1 + 1; n++) (giorni[isoDaNum(n)] || []).forEach(function (t) {
      if (!t.dove || !t.inizio || !t.fine) return;
      var ini = n * 1440 + minutiDi(t.inizio);
      seq.push({ g: n, dove: t.dove, inizio: ini, fine: ini + oreDi(t) * 60, ore: oreDi(t, isoDaNum(n)), notte: minutiDi(t.fine) <= minutiDi(t.inizio) });
    });
    seq.sort(function (a, b) { return a.inizio - b.inizio; });
    var problemiGiorno = {};
    function segna(g, testo) { (problemiGiorno[isoDaNum(g)] = problemiGiorno[isoDaNum(g)] || []).push(testo); }
    seq.forEach(function (x, i) {
      lavoro[x.g] = (lavoro[x.g] || 0) + x.ore;
      var gf = Math.floor((x.fine - 1) / 1440);
      if (gf > x.g && x.fine % 1440 > 120) smonto[gf] = 1;
      var y = seq[i + 1];
      if (!y) return;
      var pausa = (y.inizio - x.fine) / 60, dentro = y.g >= lun0 && y.g <= dom1;
      if (!dentro) return;
      if (pausa < 0) { avv("rosso", etichettaGiorno(isoDaNum(x.g)) + ": " + x.dove + " e " + y.dove + " si sovrappongono.", { giorno: isoDaNum(y.g) }); segna(y.g, "turni sovrapposti"); }
      else if (y.g === x.g) {
        var viaggio = x.dove === y.dove ? 0 : Math.max(info(x.dove).minuti || 0, info(y.dove).minuti || 0) / 60;
        if (pausa < viaggio) {
          var tv = "tra " + x.dove + " e " + y.dove + " hai " + Math.round(pausa * 60) + " minuti, il viaggio ne chiede circa " + Math.round(viaggio * 60) + ".";
          avvG("rosso", "v|" + tv, etichettaGiorno(isoDaNum(x.g)), function (q) { return q + ": " + tv; }, function (q) { return elencoGiorni(q) + ": " + tv; }, { giorno: isoDaNum(x.g) }); segna(x.g, "manca il tempo per il viaggio"); }
      } else if (pausa < 11) {
        var px = x.dove, py = y.dove, pp = ore1(pausa), gx = etichettaGiorno(isoDaNum(x.g)), gy = etichettaGiorno(isoDaNum(y.g));
        avvG("rosso", "r|" + px + "|" + py + "|" + pp + "|" + ((x.g + 3) % 7), gy,
          function () { return "Solo " + pp + " ore di riposo tra " + gx + " (" + px + ") e " + gy + " (" + py + "): ne servono almeno 11."; },
          function (q) { return "Solo " + pp + " ore di riposo tra " + px + " e " + py + " il " + elencoGiorni(q) + ": ne servono almeno 11."; }, { giorno: isoDaNum(y.g) });
        segna(y.g, "meno di 11 ore di riposo"); }
    });
    var settimane = [];
    for (var lun = lun0; lun <= dom1; lun += 7) {
      var s = { lun: isoDaNum(lun), ore: 0, fatturato: 0, liberi: [], riposi: [], problemi: 0 }, liberiIdx = [];
      for (var d = 0; d < 7; d++) {
        var g = lun + d;
        (giorni[isoDaNum(g)] || []).forEach(function (t) { if (t.dove && t.inizio && t.fine) { var h = oreDi(t, isoDaNum(g)); s.ore += h; s.fatturato += h * (info(t.dove).tariffa || 0); } });
        if (!lavoro[g] && !smonto[g]) liberiIdx.push(d);
        if ((lavoro[g] || 0) > o.max_ore_giorno) {
          var hl = ore1(lavoro[g]);
          avvG("giallo", "l|" + hl, etichettaGiorno(isoDaNum(g)), function (q) { return q + ": " + hl + " ore di lavoro in un giorno."; }, function (q) { return hl + " ore di lavoro in un giorno: " + elencoGiorni(q) + "."; }, { giorno: isoDaNum(g) });
          segna(g, "giornata da " + hl + " ore"); }
      }
      s.liberi = liberiIdx.map(function (d) { return isoDaNum(lun + d); });
      s.riposi = scegliLiberi(liberiIdx).map(function (d) { return isoDaNum(lun + d); });
      s.weekend = liberiIdx.indexOf(5) >= 0 && liberiIdx.indexOf(6) >= 0;
      var nome = "Settimana dal " + etichettaGiorno(s.lun);
      if (s.ore > 0 && liberiIdx.length < o.giorni_liberi) {
        var ql = liberiIdx.length ? "solo " + liberiIdx.length + " giorno libero" : "nessun giorno libero";
        avvG("rosso", "g|" + liberiIdx.length, "dal " + etichettaGiorno(s.lun), function (q) { return "Settimana " + q + ": " + ql + " (lo smonto non conta). Ne vuoi " + o.giorni_liberi + "."; },
          function (q) { return "Settimane " + elencoGiorni(q) + ": " + ql + " (lo smonto non conta). Ne vuoi " + o.giorni_liberi + "."; }, { settimana: s.lun }); s.problemi++; }
      if (s.ore > o.max_ore_sett) {
        var hs = ore1(s.ore);
        avvG("giallo", "s|" + hs, "dal " + etichettaGiorno(s.lun), function (q) { return "Settimana " + q + ": " + hs + " ore, sopra il tuo massimo di " + o.max_ore_sett + "."; },
          function (q) { return "Settimane " + elencoGiorni(q) + ": " + hs + " ore ciascuna, sopra il tuo massimo di " + o.max_ore_sett + "."; }, { settimana: s.lun }); s.problemi++; }
      settimane.push(s);
    }
    // Il mese: solo i giorni del mese.
    var perStr = {}, ore = 0, fatt = 0, km = 0, turni = 0;
    for (n = primo; n <= ultimo; n++) (giorni[isoDaNum(n)] || []).forEach(function (t) {
      if (!t.dove || !t.inizio || !t.fine) return;
      var h = oreDi(t, isoDaNum(n)), inf = info(t.dove), r = perStr[t.dove] = perStr[t.dove] || { ore: 0, turni: 0, notti: 0, fatturato: 0 };
      r.ore += h; r.turni++; r.fatturato += h * (inf.tariffa || 0); if (minutiDi(t.fine) <= minutiDi(t.inizio)) r.notti++;
      ore += h; turni++; fatt += h * (inf.tariffa || 0); km += 2 * (inf.km || 0);
    });
    var ritmo = fatt * o.mesi, tettoMese = o.limite / o.mesi, annoTot = (o.fatturato_anno_altri || 0) + fatt;
    var viaggi = km * o.costo_km, voci = vociFisco(fatt, perStr, Math.max(ritmo, annoTot), o), netto = fatt - voci.totale - viaggi - o.spese - o.fondo;
    var media = ore ? fatt / ore : (o.tariffa || 35), nettoTurno = 8 * media * o.quota - (turni ? km / turni : 60) * o.costo_km;
    // Giorni da offrire: senza turni, non smonto, non tra i due liberi scelti, nel mese e da quando sei disponibile.
    var offribili = [];
    settimane.forEach(function (s) { s.liberi.forEach(function (iso) {
      var nn = numGiorno(iso);
      if (iso.slice(0, 7) !== mese || s.riposi.indexOf(iso) >= 0 || (o.dal && iso < o.dal) || (o.oggi && iso < o.oggi)) return;
      var ieri = seq.filter(function (x) { return x.inizio < nn * 1440 && x.fine > nn * 1440 - 4 * 60; }).length;
      if (!ieri) offribili.push(iso);
    }); });
    Object.keys(perStr).forEach(function (nome) {
      var r = perStr[nome], inf = info(nome);
      if (!inf.tariffa) avv("giallo", nome + ": manca la tariffa, il conto non è giusto.");
      if (inf.min_ore_mese && r.ore < inf.min_ore_mese - 0.5) {
        var mancano = inf.min_ore_mese - r.ore;
        avv("giallo", nome + ": " + ore1(r.ore) + " ore su " + inf.min_ore_mese + " di minimo, mancano " + ore1(mancano) + " ore (circa " + Math.ceil(mancano / 8) + (Math.ceil(mancano / 8) === 1 ? " turno" : " turni") + " da 8).", { struttura: nome });
      }
      if (inf.max_ore_mese && r.ore > inf.max_ore_mese + 0.5) avv("rosso", nome + ": " + ore1(r.ore) + " ore, sopra il massimo di " + inf.max_ore_mese + ".", { struttura: nome });
      if (inf.max_turni_mese && r.turni > inf.max_turni_mese) avv("rosso", nome + ": " + r.turni + " turni, ne offre al massimo " + inf.max_turni_mese + ".", { struttura: nome });
    });
    if (annoTot > o.limite_alto) avv("rosso", "Con i mesi già segnati arrivi a " + euroP(annoTot) + " quest'anno: sopra i " + euroP(o.limite_alto) + " esci dal forfettario subito.");
    else if (annoTot > o.limite) avv("rosso", "Con i mesi già segnati arrivi a " + euroP(annoTot) + " quest'anno: sopra gli " + euroP(o.limite) + " esci dal forfettario dall'anno dopo.");
    else if (turni && ritmo > o.limite) avv("giallo", "A questo ritmo (" + euroP(fatt) + " al mese) in " + o.mesi + " mesi fai " + euroP(ritmo) + ": sopra gli " + euroP(o.limite) + ". Per restarci sotto, tieniti intorno ai " + euroP(tettoMese) + " al mese, circa " + Math.max(1, Math.round((fatt - tettoMese) / (8 * media))) + " turni da 8 ore in meno.");
    if (turni && netto < o.obiettivo) {
      var serve = Math.ceil((o.obiettivo - netto) / Math.max(1, nettoTurno));
      avv("giallo", "Al tuo obiettivo mancano " + euroP(o.obiettivo - netto) + " netti: circa " + serve + " turni da 8 ore." + (offribili.length ? " Giorni liberi da offrire senza toccare i riposi: " + offribili.slice(0, 8).map(etichettaGiorno).join(", ") + "." : " Non restano giorni da offrire senza toccare i riposi."), { tipo: "obiettivo" });
    } else if (turni && netto - o.obiettivo > nettoTurno) avv("verde", "Sei sopra l'obiettivo di " + euroP(netto - o.obiettivo) + ": puoi permetterti un giorno libero in più.");
    var weekendLiberi = settimane.filter(function (s) { return s.weekend && s.lun.slice(0, 7) <= mese; }).length;
    if (turni && weekendLiberi < 2) avv("giallo", (weekendLiberi === 1 ? "Un solo weekend libero" : "Nessun weekend libero") + " in questo mese: se puoi, sposta un turno del sabato o della domenica in settimana.");
    if (!turni) avv("verde", "Nessun turno in questo mese: tocca un giorno per inserirne uno.");
    else if (!avvisi.some(function (a) { return a.livello !== "verde"; })) avv("verde", "Mese in ordine: riposi, giorni liberi, strutture, obiettivo e tetto rispettati.");
    avvisi.forEach(function (a) { if (a.quando) { a.testo = a.quando.length > 1 ? a.plurale(a.quando) : a.singolo(a.quando[0]); delete a.singolo; delete a.plurale; delete a.quando; } });
    var peso = { rosso: 0, giallo: 1, verde: 2 };
    avvisi.sort(function (a, b) { return peso[a.livello] - peso[b.livello]; });
    return { settimane: settimane, strutture: perStr, ore: ore, turni: turni, fatturato: fatt, viaggi: viaggi, voci: voci, netto: netto, ritmo: ritmo,
      anno: annoTot, offribili: offribili, avvisi: avvisi, problemi: problemiGiorno, smonto: Object.keys(smonto).map(function (x) { return isoDaNum(+x); }) };
  }
  // </planner>

  // ---------- vista: planner ----------
  var PLANNER = leggiChiave("radar-planner", { giorni: {}, strutture: {}, extra: [], regole: { giorni_liberi: 2, max_ore_sett: 48, max_ore_giorno: 13, mesi: 11 } });
  var MESE_PL = null, GIORNO_PL = null;
  // Valori di partenza delle strutture già note (12/12): si cambiano in fondo alla pagina.
  var REGOLE_NOTE = [[/vannetti/i, { min_ore_mese: 80 }], [/molino/i, { max_turni_mese: 6 }], [/borgo/i, { max_turni_mese: 10 }], [/stella/i, { min_ore_mese: 130, max_ore_mese: 165 }]];
  var ORARI = {
    molino: [["SO", "06:00", "11:00"], ["M", "06:00", "13:30"], ["P", "13:30", "19:30"], ["SP", "16:00", "21:10"], ["N", "21:00", "06:10"]],
    borgo: [["N", "21:00", "06:00"]],
    base: [["Mattina", "07:00", "15:00"], ["Pomeriggio", "14:00", "22:00"], ["Notte", "21:00", "07:00"], ["Giornata", "07:00", "19:00"]]
  };
  function orariDi(nome) { var k = /molino/i.test(nome) ? "molino" : /borgo/i.test(nome) ? "borgo" : "base"; return k === "base" ? ORARI.base : ORARI[k].concat(ORARI.base.slice(0, 2)); }
  function salvaPlanner() { salvaChiave("radar-planner", PLANNER); sincronizzaAgenda(); }
  // <semina-assegnati>
  // 20/12: il Planner di gennaio diceva «Ancora nessun turno» mentre l'Agenda contava 13 turni assegnati da Molino e
  // Vannetti nelle loro email: non li vedeva, quindi non controllava sovrapposizioni (17/01 notte a Molino dalle 21 e
  // secondo a Vannetti fino alle 22), viaggi, minimi e massimi. I turni assegnati entrano nel Planner una volta sola
  // (chiave giorno|struttura in `visti`), con l'orario scritto nella loro email o quello noto della struttura; se poi
  // Michael li toglie o li cambia, restano come li ha lasciati lui. Senza un orario noto non entrano (restano nell'Agenda).
  // Sul calendario una sigla corta: «primo» → M, «secondo» → P, «notte» → N (le sigle di Molino restano).
  function turniDaSeminare(resoconto, giorni, visti, orari, dal) {
    var nuovi = [];
    (resoconto || []).forEach(function (r) {
      (r.turni_date || []).forEach(function (t) {
        var chiave = t.data + "|" + r.nome;
        if ((dal && t.data < dal) || visti[chiave]) return;
        if ((giorni[t.data] || []).some(function (x) { return x.dove === r.nome; })) return;
        var inizio = t.dalle, fine = t.alle, sigla = String(t.turno || "");
        if (!inizio || !fine) {
          var cerca = sigla.toUpperCase(), o = orari(r.nome).filter(function (x) { return String(x[0]).toUpperCase() === cerca; })[0];
          if (!o && /^nott[ei]$/i.test(sigla)) o = orari(r.nome).filter(function (x) { return x[0] === "N"; })[0];
          if (!o) return;
          inizio = o[1]; fine = o[2];
        }
        nuovi.push({ data: t.data, chiave: chiave, turno: { dove: r.nome, inizio: inizio, fine: fine, tipo: sigla.length <= 3 ? sigla.toUpperCase() : tipoDaSigla(sigla), assegnato: true } });
      });
    });
    return nuovi;
  }
  // </semina-assegnati>
  function seminaAssegnati() {
    PLANNER.assegnati_visti = PLANNER.assegnati_visti || {};
    var nuovi = turniDaSeminare(DATI.resoconto, PLANNER.giorni, PLANNER.assegnati_visti, orariDi, DATI.oggi);
    nuovi.forEach(function (n) { (PLANNER.giorni[n.data] = PLANNER.giorni[n.data] || []).push(n.turno); PLANNER.assegnati_visti[n.chiave] = 1; });
    // 27/12: un turno assegnato che c'è già (scritto a mano o arrivato dal PC) conta come entrato: se poi sparisce perché
    // Michael copia o ripete una settimana, cambia struttura o riceve i turni dal PC, non rientra da solo.
    (DATI.resoconto || []).forEach(function (r) { (r.turni_date || []).forEach(function (t) {
      if ((PLANNER.giorni[t.data] || []).some(function (x) { return x.dove === r.nome; })) PLANNER.assegnati_visti[t.data + "|" + r.nome] = 1;
    }); });
    return nuovi.length;
  }
  function strutturePlanner() {
    var el2 = {};
    (DATI.resoconto || []).forEach(function (r) {
      if (r.esito !== "sì") return;
      var s = { tariffa: r.euro_ora || null, km: r.km || 0, minuti: r.minuti || 0 };
      REGOLE_NOTE.forEach(function (x) { if (x[0].test(r.nome)) for (var k in x[1]) s[k] = x[1][k]; });
      el2[r.nome] = s;
    });
    (PLANNER.extra || []).forEach(function (nome) { el2[nome] = el2[nome] || { tariffa: null, km: 0, minuti: 0 }; });
    Object.keys(PLANNER.giorni).forEach(function (g) { PLANNER.giorni[g].forEach(function (t) { if (t.dove && !el2[t.dove]) el2[t.dove] = { tariffa: null, km: 0, minuti: 0 }; }); });
    Object.keys(PLANNER.strutture || {}).forEach(function (nome) { var m = PLANNER.strutture[nome]; el2[nome] = el2[nome] || {}; for (var k in m) if (m[k] !== null && m[k] !== "") el2[nome][k] = m[k]; });
    return el2;
  }
  // I turni del planner finiscono anche nell'Agenda (un giorno = un riepilogo), così giorni liberi, giorni da offrire
  // e la pagina Conti vedono gli stessi turni. I giorni scritti a mano nell'Agenda restano com'erano.
  function sincronizzaAgenda() {
    var el2 = strutturePlanner();
    Object.keys(AGENDA.giorni).forEach(function (g) { if (AGENDA.giorni[g].da_planner && !(PLANNER.giorni[g] || []).length) delete AGENDA.giorni[g]; });
    Object.keys(PLANNER.giorni).forEach(function (g) {
      var turni = (PLANNER.giorni[g] || []).filter(function (t) { return t.dove && t.inizio && t.fine; });
      if (!turni.length) { delete PLANNER.giorni[g]; return; }
      if (AGENDA.giorni[g] && !AGENDA.giorni[g].da_planner) return;
      var ore = 0, soldi = 0, km = 0, notte = false;
      turni.forEach(function (t) { var h = oreDi(t, g), s = el2[t.dove] || {}; ore += h; soldi += h * (s.tariffa || 0); km += s.km || 0; if (minutiDi(t.fine) <= minutiDi(t.inizio)) notte = true; });
      var tipo = notte ? "N" : ore >= 11 ? "G" : minutiDi(turni[0].inizio) < 720 ? "M" : "P";
      AGENDA.giorni[g] = { tipo: tipo, dove: turni.map(function (t) { return t.dove; }).join(" + "), ore: Math.round(ore * 100) / 100, tariffa: ore ? Math.round(soldi / ore * 100) / 100 : 0, km: km, da_planner: true };
    });
    salvaChiave("radar-agenda", AGENDA);
  }
  // Sigla del tipo di turno sul calendario (12/12): il nome scelto (SO, M, P, SP, N, Mattina…) o, se l'orario è
  // scritto a mano, dall'orario: notte se passa la mezzanotte, giornata da 11 ore in su, mattina o pomeriggio.
  function tipoTurno(t) {
    if (t.tipo) return ({ Mattina: "M", Pomeriggio: "P", Notte: "N", Giornata: "G" })[t.tipo] || t.tipo;
    var a = minutiDi(t.inizio), b = minutiDi(t.fine);
    if (b <= a) return "N";
    if (oreDi(t) >= 11) return "G";
    return a < 720 ? "M" : "P";
  }
  // 23/12: sul calendario «M» e «Van» nello stesso colore si confondevano. Ora il colore dice solo la struttura, con il
  // nome scritto; il turno sta sotto, a parole, in grigio (la notte scura). Stesse regole dell'app del PC.
  var FASCE = { M: "Mattina", P: "Pomeriggio", N: "Notte", G: "Giornata" }, FASCE_CORTE = { M: "Mattina", P: "Pom.", N: "Notte", G: "Giorno" };
  function fasciaTurno(t) { var s = tipoTurno(t); return FASCE[s] ? s : tipoTurno({ inizio: t.inizio, fine: t.fine }); }
  function nomeTurno(t, corto) { var s = tipoTurno(t), n = corto ? FASCE_CORTE : FASCE; return n[s] || n[fasciaTurno(t)] + " " + s; }
  function oraCorta(s) { var p = String(s || "").split(":"); return Number(p[0]) + (p[1] && p[1] !== "00" ? ":" + p[1] : ""); }
  // Nome corto: le parole che contano se stanno in 14 lettere, altrimenti l'ultima («Vannetti»).
  var PAROLE_COMUNI = /^(a\.?p\.?s\.?p\.?|casa|di|cura|riposo|residenza|per|anziani|centro|servizi|cooperativa|sociale|soc\.?|coop\.?|della|del|e|la|il|fondazione|dott\.?|s\.?)$/i;
  function nomeBreve(nome) {
    var parole = String(nome || "?").replace(/[«»"(),]/g, " ").split(/\s+/).filter(function (w) { return w.length > 2 && !PAROLE_COMUNI.test(w); });
    if (!parole.length) return String(nome || "?");
    var tutte = parole.join(" ");
    return tutte.length <= 14 ? tutte : parole[parole.length - 1];
  }
  function nomiBrevi(nomi) {
    var b = {}, volte = {};
    nomi.forEach(function (n) { b[n] = nomeBreve(n); volte[b[n]] = (volte[b[n]] || 0) + 1; });
    nomi.forEach(function (n) { if (volte[b[n]] > 1) b[n] = n; });
    return b;
  }
  // Ogni struttura tiene il suo colore anche quando se ne aggiungono altre; le tre note come sul PC.
  var COLORI_NOTI = [[/vannetti/i, 0], [/molino/i, 1], [/stella/i, 2]];
  function coloriStrutture(p, nomi) {
    var c = p.colori = p.colori || {}, usi = [0, 0, 0, 0, 0, 0, 0, 0], ha = {};
    function assegna(n, k) { c[n] = k; usi[k]++; }
    nomi.forEach(function (n) { if (typeof c[n] === "number") usi[c[n]]++; });
    nomi.forEach(function (n) { COLORI_NOTI.forEach(function (x) { if (typeof c[n] !== "number" && x[0].test(n) && !usi[x[1]]) assegna(n, x[1]); }); });
    Object.keys(p.giorni).forEach(function (g) { p.giorni[g].forEach(function (t) { ha[t.dove] = 1; }); });
    nomi.filter(function (n) { return ha[n]; }).concat(nomi.filter(function (n) { return !ha[n]; })).forEach(function (n) {
      if (typeof c[n] !== "number") assegna(n, usi.indexOf(Math.min.apply(null, usi)));
    });
    return c;
  }
  // Toglie i turni di una struttura dal mese (o dal mese in poi) e restituisce quelli tolti, per poterli rimettere.
  // I giorni tolti si segnano come visti: altrimenti i turni assegnati per email rientrerebbero da soli.
  function togliStruttura(p, nome, mese, ancheDopo) {
    var tolti = {};
    p.assegnati_visti = p.assegnati_visti || {};
    Object.keys(p.giorni).forEach(function (g) {
      var m = g.slice(0, 7), via = [], restano = [];
      if (m !== mese && !(ancheDopo && m > mese)) return;
      p.giorni[g].forEach(function (t, k) { if (t.dove === nome) via.push({ t: t, k: k }); else restano.push(t); });
      if (!via.length) return;
      tolti[g] = via; p.assegnati_visti[g + "|" + nome] = 1;
      if (restano.length) p.giorni[g] = restano; else delete p.giorni[g];
    });
    return tolti;
  }
  // 27/12: anche «Togli» di un turno e «Svuota» della settimana segnano i turni tolti come visti, per lo stesso motivo.
  function segnaTolti(p, g, turni) {
    p.assegnati_visti = p.assegnati_visti || {};
    turni.forEach(function (t) { if (t.dove) p.assegnati_visti[g + "|" + t.dove] = 1; });
  }
  function rimettiTurni(p, tolti) {
    Object.keys(tolti).forEach(function (g) { var l = p.giorni[g] = p.giorni[g] || []; tolti[g].forEach(function (x) { l.splice(x.k, 0, x.t); }); });
  }
  // «Annulla» vale finché i turni restano come li ha lasciati la rimozione.
  var ANNULLA_PL = null;
  function opzioniPlanner(mese) {
    var c = conti(), r = PLANNER.regole, anno = mese.slice(0, 4), altri = 0, el2 = strutturePlanner();
    Object.keys(PLANNER.giorni).forEach(function (g) {
      if (g.slice(0, 4) !== anno || g.slice(0, 7) === mese) return;
      PLANNER.giorni[g].forEach(function (t) { if (t.dove && t.inizio && t.fine) altri += oreDi(t, g) * ((el2[t.dove] || {}).tariffa || 0); });
    });
    return { giorni_liberi: r.giorni_liberi, max_ore_sett: r.max_ore_sett, max_ore_giorno: r.max_ore_giorno, mesi: r.mesi, limite: c.limite_forfettario || 85000, limite_alto: 100000,
      fisco: { coefficiente: c.coefficiente, enpapi: c.enpapi, imposta: c.imposta, minimo: ENPAPI_ANNO.minimo, maternita: ENPAPI_ANNO.maternita },
      quota: c.quota, costo_km: c.costo_km, spese: c.spese_fisse_mese, fondo: c.fondo_pensione_mese, obiettivo: c.obiettivo_netto_mese, tariffa: c.tariffa_predefinita,
      fatturato_anno_altri: altri, dal: primoOffribile(DATI.dipendente_fino_al, DATI.disponibile_dal), oggi: DATI.oggi };
  }
  function vistaPlanner(v) {
    if (!MESE_PL) { var oggiM = (DATI.oggi || isoDi(new Date())).slice(0, 7), dal = primoOffribile(DATI.dipendente_fino_al, DATI.disponibile_dal); MESE_PL = dal && dal.slice(0, 7) > oggiM ? dal.slice(0, 7) : oggiM; }
    if (seminaAssegnati()) salvaPlanner();
    var el2 = strutturePlanner(), nomi = Object.keys(el2), c = conti(), r = analizzaMese(PLANNER.giorni, MESE_PL, el2, opzioniPlanner(MESE_PL));
    var anno = +MESE_PL.slice(0, 4), mese = +MESE_PL.slice(5, 7);
    function sposta(k) { var d = dataDi(MESE_PL + "-01"); d.setUTCMonth(d.getUTCMonth() + k); MESE_PL = isoDi(d).slice(0, 7); GIORNO_PL = null; disegna(); }
    function cambia() { salvaPlanner(); disegna(); }
    v.appendChild(el("h1", { class: "titolo", text: "Planner" }));
    v.appendChild(el("p", { class: "sotto-titolo", text: "Segna i turni giorno per giorno, anche in strutture diverse: ti dico settimana per settimana cosa va e cosa no, e come chiudi il mese." }));
    v.appendChild(el("div", { class: "mese-nav" },
      el("button", { "aria-label": "Mese precedente", text: "‹", onclick: function () { sposta(-1); } }),
      el("b", { text: MESI_LUNGHI[mese - 1] + " " + anno }),
      el("button", { "aria-label": "Mese successivo", text: "›", onclick: function () { sposta(1); } })));
    // 12/12: il numero grande sopra il calendario («5.688 € netti stimati») non si capiva. Ora dice cosa fatturi,
    // cosa ti resta davvero e quanto manca al tuo obiettivo, con il conto scritto per esteso.
    var nomeMese = MESI_LUNGHI[mese - 1];
    var ries = el("div", { class: "pannello riepilogo-pl" });
    ries.appendChild(el("h3", { text: "Quanto guadagni a " + nomeMese }));
    if (!r.turni) ries.appendChild(el("p", { class: "nota", text: "Ancora nessun turno: tocca un giorno del calendario per inserirlo. Qui vedrai quanto fatturi e quanto ti resta in tasca." }));
    else {
      ries.appendChild(el("div", { class: "due-cifre" },
        el("div", {}, el("small", { text: "Fatturi alle strutture" }), el("b", { text: euro(r.fatturato) })),
        el("div", {}, el("small", { text: "Ti restano, tolto tutto" }), el("b", { class: "accento", text: euro(r.netto) }))));
      var quota = Math.max(0, Math.min(1, r.netto / Math.max(1, c.obiettivo_netto_mese)));
      ries.appendChild(el("div", { class: "barra-obiettivo", role: "img", "aria-label": Math.round(quota * 100) + "% dell'obiettivo" }, el("i", { style: "width:" + Math.round(quota * 100) + "%" })));
      var diff = r.netto - c.obiettivo_netto_mese;
      ries.appendChild(el("p", { class: diff >= 0 ? "esito-pl ok" : "esito-pl", text: diff >= 0 ? "Obiettivo di " + euro(c.obiettivo_netto_mese) + " raggiunto, con " + euro(diff) + " in più." : "Al tuo obiettivo di " + euro(c.obiettivo_netto_mese) + " al mese mancano " + euro(-diff) + "." }));
      ries.appendChild(el("div", { class: "dati conto-pl" },
        dato("Fatturato", euro2(r.fatturato) + " (senza il 4% ENPAPI)"),
        dato("− ENPAPI", euro2(r.voci.enpapi) + (r.voci.minimo ? " (quota del minimo di 1.600 € l'anno)" : " (16% del 78% del fatturato)")),
        dato("− Maternità", euro2(r.voci.maternita) + " (ENPAPI, 73,39 € l'anno)"),
        dato("− Imposta", euro2(r.voci.imposta) + " (sostitutiva, " + Math.round(c.imposta * 100) + "%)"),
        dato("− Bolli", euro2(r.voci.bolli) + " (2 € a fattura, una per struttura)"),
        dato("− Auto", euro2(r.viaggi) + " (andata e ritorno a " + Number(c.costo_km).toFixed(2).replace(".", ",") + " €/km)"),
        dato("− Spese fisse", euro2(c.spese_fisse_mese) + " (assicurazione, OPI, commercialista, formazione)"),
        dato("− Fondo", euro2(c.fondo_pensione_mese) + " (risparmio tuo, non una spesa)"),
        dato("= Ti restano", euro2(r.netto))));
      ries.appendChild(el("p", { class: "nota", text: "Senza mettere da parte il fondo avresti " + euro(r.netto + c.fondo_pensione_mese) + " al mese. Tasse e contributi si pagano l'anno dopo: tienili da parte. Obiettivo, spese, €/km e imposta si cambiano nella pagina Conti." }));
    }
    v.appendChild(ries);

    // Calendario del mese
    var colori = coloriStrutture(PLANNER, nomi), brevi = nomiBrevi(nomi);
    var griglia = el("div", { class: "calendario cal-pl" });
    GIORNI_SETT.forEach(function (g) { griglia.appendChild(el("span", { class: "capo-giorno", text: g })); });
    var festeMese = [];
    r.settimane.forEach(function (s) {
      for (var d = 0; d < 7; d++) (function (iso) {
        var turni = (PLANNER.giorni[iso] || []).filter(function (t) { return t.dove; }), classi = "giorno-cal", festa = festivo(iso);
        if (iso.slice(0, 7) !== MESE_PL) classi += " fuori"; else if (festa) festeMese.push(Number(iso.slice(8)) + " " + festa);
        if (festa) classi += " festa";
        if (turni.length) classi += " turno"; else if (s.riposi.indexOf(iso) >= 0) classi += " riposo"; else if (r.smonto.indexOf(iso) >= 0) classi += " smonto";
        if (iso === GIORNO_PL) classi += " scelto";
        if (iso === DATI.oggi) classi += " oggi";
        var stato = turni.length ? "" : r.smonto.indexOf(iso) >= 0 ? "Smonto" : s.riposi.indexOf(iso) >= 0 ? "Libero" : "";
        var casella = el("button", { class: classi, "aria-label": etichettaGiorno(iso) + (festa ? ", " + festa : "") + (turni.length ? ", " + turni.map(function (t) { return t.dove + " " + nomeTurno(t) + " " + t.inizio + "-" + t.fine; }).join(", ") : stato ? ", " + stato : "") + (r.problemi[iso] ? ", da sistemare" : ""), onclick: function () { GIORNO_PL = GIORNO_PL === iso ? null : iso; MODIFICA_PL = -1; disegna(); var p = document.getElementById("giorno-planner"); if (p) p.scrollIntoView({ block: "start", behavior: "smooth" }); } },
          el("b", { text: String(Number(iso.slice(8))) }), stato ? el("small", { text: stato }) : null, r.problemi[iso] ? el("i", { class: "punto", text: "!" }) : null);
        turni.forEach(function (t) {
          casella.appendChild(el("span", { class: "blocco-pl str-" + (colori[t.dove] || 0) }, el("span", { class: "nome-pl", text: brevi[t.dove] || nomeBreve(t.dove) }),
            el("span", { class: "fascia-pl f-" + fasciaTurno(t) }, el("strong", { text: nomeTurno(t, true) }), el("span", { text: oraCorta(t.inizio) + "–" + oraCorta(t.fine) }))));
        });
        griglia.appendChild(casella);
      })(piu(s.lun, d));
    });
    v.appendChild(griglia);
    function campioneFascia(f) { return el("span", { class: "fascia-pl f-" + f }, el("strong", { text: FASCE[f] })); }
    v.appendChild(el("div", { class: "legenda legenda-pl" }, el("span", { text: "Colore = struttura" }), campioneFascia("M"), campioneFascia("P"), campioneFascia("N"), campioneFascia("G"), el("span", {}, el("i", { class: "punto", text: "!" }), "Da sistemare")));
    if (festeMese.length) v.appendChild(el("p", { class: "nota feste-pl" }, el("b", { text: festeMese.length === 1 ? "Festivo: " : "Festivi: " }), festeMese.join(", ")));
    if (ANNULLA_PL && ANNULLA_PL.dopo !== JSON.stringify(PLANNER.giorni)) ANNULLA_PL = null;
    if (ANNULLA_PL) v.appendChild(el("div", { class: "annulla-pl" }, el("span", { text: ANNULLA_PL.testo }),
      el("button", { class: "azione", text: "Annulla", onclick: function () { rimettiTurni(PLANNER, ANNULLA_PL.tolti); ANNULLA_PL = null; MODIFICA_PL = -1; cambia(); } })));
    // Strutture del mese: legenda dei colori e tasto per toglierle tutte insieme.
    var contati = {}, dopo = {}, daEmail = {};
    Object.keys(PLANNER.giorni).forEach(function (g) {
      var m = g.slice(0, 7), dove = m === MESE_PL ? contati : m > MESE_PL ? dopo : null;
      if (dove) PLANNER.giorni[g].forEach(function (t) { if (!t.dove) return; dove[t.dove] = (dove[t.dove] || 0) + 1; if (t.assegnato) { var k = (dove === dopo ? "d|" : "m|") + t.dove; daEmail[k] = (daEmail[k] || 0) + 1; } });
    });
    function togliTutti(nm, inPoi) {
      var q = (contati[nm] || 0) + (inPoi ? dopo[nm] : 0), em = (daEmail["m|" + nm] || 0) + (inPoi ? daEmail["d|" + nm] || 0 : 0);
      var da = nomeMese + " " + anno + (inPoi ? " in poi" : "");
      if (!window.confirm("Togliere " + plurale(q, "turno", "turni") + " di «" + nm + "» da " + da + "?" + (em ? "\n\nAssegnati nella loro email: " + em + ". Toglierli qui non avvisa la struttura." : "") + "\n\nI turni delle altre strutture restano.")) return;
      var tolti = togliStruttura(PLANNER, nm, MESE_PL, inPoi);
      MODIFICA_PL = -1; salvaPlanner();
      ANNULLA_PL = { tolti: tolti, testo: (q === 1 ? "Tolto 1 turno" : "Tolti " + q + " turni") + " di «" + nm + "» da " + da + ".", dopo: JSON.stringify(PLANNER.giorni) };
      disegna();
    }
    var conTurni = nomi.filter(function (nm) { return contati[nm] || dopo[nm]; });
    if (conTurni.length) {
      var elenco = el("div", { class: "pannello strutture-mese" }, el("h3", { text: "Strutture nel calendario" }));
      conTurni.forEach(function (nm) {
        elenco.appendChild(el("div", { class: "riga-str" }, el("i", { class: "campione str-" + colori[nm] }),
          el("div", {}, el("b", { text: brevi[nm] }), el("small", { text: contati[nm] ? plurale(contati[nm], "turno", "turni") : "nessun turno questo mese" })),
          el("div", { class: "togli-str" },
            contati[nm] ? el("button", { class: "collegamento rosso", "aria-label": "Togli " + nm + " da " + nomeMese, text: "Togli da " + nomeMese, onclick: function () { togliTutti(nm, false); } }) : null,
            dopo[nm] ? el("button", { class: "collegamento rosso", "aria-label": "Togli " + nm + " da " + nomeMese + " in poi", text: "Togli da " + nomeMese + " in poi", onclick: function () { togliTutti(nm, true); } }) : null)));
      });
      v.appendChild(elenco);
    }
    if (GIORNO_PL) v.appendChild(pannelloGiornoPL(GIORNO_PL, nomi, el2, r));

    // Consigli
    v.appendChild(titoloSezione("Consigli", r.avvisi.filter(function (a) { return a.livello === "rosso"; }).length ? r.avvisi.filter(function (a) { return a.livello === "rosso"; }).length + " da sistemare" : null));
    r.avvisi.forEach(function (a) {
      var p = el(a.giorno ? "button" : "p", { class: "avviso" + (a.livello === "rosso" ? " rosso" : a.livello === "verde" ? " neutro" : "") + (a.giorno ? " tocco" : ""), text: a.testo });
      if (a.giorno) p.addEventListener("click", function () { GIORNO_PL = a.giorno; disegna(); window.scrollTo(0, 0); });
      v.appendChild(p);
    });

    // Il mese in numeri
    v.appendChild(titoloSezione("Il mese"));
    v.appendChild(el("div", { class: "dati" },
      dato("Turni", r.turni ? r.turni + " (" + ore1(r.ore) + " ore)" : "nessuno"),
      dato("Fatturato", r.turni ? euro(r.fatturato) : null),
      dato("Viaggi", r.turni ? euro(r.viaggi) : null),
      dato("Ritmo annuo", r.turni ? euro(r.ritmo) + " in " + PLANNER.regole.mesi + " mesi" : null),
      dato("Anno " + anno, euro(r.anno) + " su " + euro(c.limite_forfettario || 85000)),
      dato("Da offrire", r.offribili.length ? plurale(r.offribili.length, "giorno", "giorni") + ": " + r.offribili.map(etichettaGiorno).join(", ") : null)));
    if (r.turni) {
      var copia1 = el("button", { class: "azione", text: "Copia i giorni da offrire" });
      copia1.addEventListener("click", function () { copiaTesto("Disponibilità di " + MESI_LUNGHI[mese - 1] + ": " + r.offribili.map(etichettaGiorno).join(", ") + ".", copia1); });
      var ics = [];
      Object.keys(PLANNER.giorni).sort().forEach(function (g) { if (g.slice(0, 7) === MESE_PL) PLANNER.giorni[g].forEach(function (t) { if (t.dove) ics.push({ iso: g, t: t }); }); });
      v.appendChild(el("div", { class: "azioni" }, r.offribili.length ? copia1 : null,
        el("a", { class: "azione", href: "data:text/calendar;charset=utf-8," + encodeURIComponent(icsPlanner(ics)), download: "planner-" + MESE_PL + ".ics", text: "Turni nel calendario" })));
    }

    // Settimane
    v.appendChild(titoloSezione("Settimana per settimana"));
    r.settimane.forEach(function (s, i) {
      var d = el("details", { class: "rep" });
      d.appendChild(el("summary", {}, el("span", { text: "Dal " + etichettaGiorno(s.lun) }),
        el("small", { text: ore1(s.ore) + " h · " + euro(s.fatturato) + " · " + (s.problemi ? "da sistemare" : s.ore ? "ok" : "vuota") })));
      d.appendChild(el("div", { class: "dati" }, dato("Liberi", s.liberi.length ? s.liberi.map(etichettaGiorno).join(", ") : "nessuno"), dato("Weekend", s.weekend ? "libero" : "lavori")));
      var az = el("div", { class: "azioni" });
      if (i > 0 || true) az.appendChild(el("button", { class: "azione", text: "Copia la settimana prima", onclick: function () {
        for (var k = 0; k < 7; k++) { var da = piu(s.lun, k - 7), a = piu(s.lun, k); if (PLANNER.giorni[da]) PLANNER.giorni[a] = JSON.parse(JSON.stringify(PLANNER.giorni[da])); else delete PLANNER.giorni[a]; }
        cambia(); } }));
      az.appendChild(el("button", { class: "azione", text: "Ripeti fino a fine mese", onclick: function () {
        var lun = piu(s.lun, 7);
        while (lun.slice(0, 7) <= MESE_PL) { for (var k = 0; k < 7; k++) { var da = piu(s.lun, k), a = piu(lun, k); if (PLANNER.giorni[da]) PLANNER.giorni[a] = JSON.parse(JSON.stringify(PLANNER.giorni[da])); else delete PLANNER.giorni[a]; } lun = piu(lun, 7); }
        cambia(); } }));
      az.appendChild(el("button", { class: "azione", text: "Svuota", onclick: function () {
        for (var k = 0; k < 7; k++) { var g = piu(s.lun, k); segnaTolti(PLANNER, g, PLANNER.giorni[g] || []); delete PLANNER.giorni[g]; }
        cambia(); } }));
      d.appendChild(az);
      v.appendChild(d);
    });

    // Strutture
    v.appendChild(titoloSezione("Strutture", "nel mese"));
    nomi.forEach(function (nm) {
      var s = el2[nm], x = r.strutture[nm] || { ore: 0, turni: 0, notti: 0, fatturato: 0 };
      function campo(chiave, etichetta, passo) { return campoNumero(etichetta, s[chiave], function (val) { PLANNER.strutture[nm] = PLANNER.strutture[nm] || {}; PLANNER.strutture[nm][chiave] = val; cambia(); }, passo); }
      var limiti = [s.min_ore_mese ? "min " + s.min_ore_mese + " h" : "", s.max_ore_mese ? "max " + s.max_ore_mese + " h" : "", s.max_turni_mese ? "max " + s.max_turni_mese + " turni" : ""].filter(Boolean).join(", ");
      var d = el("details", { class: "rep" }, el("summary", {}, el("span", { text: nm }),
        el("small", { text: (x.turni ? ore1(x.ore) + " h, " + x.turni + " turni, " + euro(x.fatturato) : "nessun turno") + (limiti ? " · " + limiti : "") })));
      d.appendChild(el("div", { class: "modulo" }, campo("tariffa", "€ all'ora", "0.5"), campo("minuti", "Minuti da casa", "1"), campo("km", "Km da casa", "1"),
        campo("min_ore_mese", "Minimo ore/mese", "1"), campo("max_ore_mese", "Massimo ore/mese", "1"), campo("max_turni_mese", "Massimo turni/mese", "1")));
      v.appendChild(d);
    });
    var nuova = el("input", { type: "text", placeholder: "Altra struttura (nome)", "aria-label": "Nuova struttura" });
    v.appendChild(el("div", { class: "modulo" }, el("label", { class: "campo largo" }, el("span", { text: "Aggiungi una struttura" }), nuova)));
    v.appendChild(el("div", { class: "azioni" }, el("button", { class: "azione", text: "Aggiungi", onclick: function () {
      var nm = nuova.value.trim(); if (!nm) return; PLANNER.extra = PLANNER.extra || []; if (PLANNER.extra.indexOf(nm) < 0) PLANNER.extra.push(nm); cambia(); } })));

    // Regole
    v.appendChild(titoloSezione("Le tue regole"));
    function regola(chiave, etichetta) { return campoNumero(etichetta, PLANNER.regole[chiave], function (val) { if (val !== null) PLANNER.regole[chiave] = val; cambia(); }, "1"); }
    v.appendChild(el("div", { class: "modulo" }, regola("giorni_liberi", "Giorni liberi a settimana"), regola("max_ore_sett", "Massimo ore a settimana"), regola("max_ore_giorno", "Massimo ore in un giorno"), regola("mesi", "Mesi di lavoro all'anno")));

    // 17/12: passaggio dei turni con l'app del PC tramite codice QR (qr.js, uguale nelle due app): dallo schermo
    // alla fotocamera, senza internet. Chi invia comanda dal mese corrente in avanti; chi riceve chiede conferma.
    v.appendChild(titoloSezione("Passa i turni tra iPhone e PC"));
    var adesso = new Date(), meseOra = adesso.getFullYear() + "-" + ("0" + (adesso.getMonth() + 1)).slice(-2);
    v.appendChild(el("p", { class: "nota", text: "Con un codice QR, senza internet e senza lasciare copie in giro. Chi invia comanda da " + MESI_LUNGHI[+meseOra.slice(5, 7) - 1] + " in avanti: chi riceve sostituisce i suoi turni da quel mese in poi, dopo averti chiesto conferma. I mesi prima restano." }));
    if (window.RadarQR) {
      v.appendChild(el("div", { class: "azioni" },
        el("button", { class: "azione principale", text: "Ricevi dal PC", onclick: function () { RadarQR.ricevi(PLANNER, "il PC", function () { salvaPlanner(); disegna(); }); } }),
        el("button", { class: "azione", text: "Mostra QR per il PC", onclick: function () { RadarQR.mostra(PLANNER, meseOra, "il PC"); } })));
    } else v.appendChild(el("p", { class: "nota", text: "Il lettore di QR non è ancora arrivato: chiudi e riapri l'app." }));
    v.appendChild(el("p", { class: "nota", text: "Netto stimato con le regole del forfettario della pagina Conti (obiettivo, spese e fondo si cambiano lì), meno i viaggi. Il viaggio tra due strutture nello stesso giorno è stimato col tempo da casa della più lontana. I turni finiscono anche nell'Agenda. Tutto resta solo su questo telefono: fanne una copia da Altro → I miei dati." }));
  }
  // 12/12: Michael vuole scegliere sempre lui struttura e tipo di turno prima di aggiungerlo (prima «Aggiungi»
  // metteva subito la prima struttura alle 7-15). Il modulo «Nuovo turno» resta aperto e ricorda l'ultima scelta,
  // così si passa al giorno dopo e si aggiunge di nuovo in due tocchi.
  var NUOVO_PL = { dove: "", nome: "", inizio: "", fine: "" }, MODIFICA_PL = -1;
  function pannelloGiornoPL(iso, nomi, el2, r) {
    var box = el("div", { class: "pannello", id: "giorno-planner" }), turni = PLANNER.giorni[iso] || [];
    function cambia() { if (turni.length) PLANNER.giorni[iso] = turni; else delete PLANNER.giorni[iso]; salvaPlanner(); disegna(); }
    function vaiA(k) { GIORNO_PL = piu(iso, k); MODIFICA_PL = -1; if (GIORNO_PL.slice(0, 7) !== MESE_PL) MESE_PL = GIORNO_PL.slice(0, 7); disegna(); var p = document.getElementById("giorno-planner"); if (p) p.scrollIntoView({ block: "start" }); }
    box.appendChild(el("div", { class: "mese-nav" },
      el("button", { "aria-label": "Giorno prima", text: "‹", onclick: function () { vaiA(-1); } }),
      el("b", { text: etichettaGiorno(iso) + (festivo(iso) ? " · " + festivo(iso) : "") }),
      el("button", { "aria-label": "Giorno dopo", text: "›", onclick: function () { vaiA(1); } })));
    if ((r.problemi[iso] || []).length) box.appendChild(el("p", { class: "avviso rosso", text: "Da sistemare: " + r.problemi[iso].join(", ") + "." }));
    function sceltaOrari(dove, attivo, alClic) {
      var riga = el("div", { class: "filtri" });
      orariDi(dove).forEach(function (o) {
        riga.appendChild(el("button", { class: attivo && attivo.inizio === o[1] && attivo.fine === o[2] ? "pastiglia" : "pastiglia spenta", text: o[0] + " " + o[1] + "–" + o[2], onclick: function () { alClic(o); } }));
      });
      return riga;
    }
    // Turni già segnati
    if (!turni.length) box.appendChild(el("p", { class: "nota", text: "Nessun turno in questo giorno." }));
    turni.forEach(function (t, k) {
      var ore = oreDi(t, iso), soldi = ore * ((el2[t.dove] || {}).tariffa || 0);
      var riga = el("div", { class: "turno-pl" },
        el("div", {}, el("b", {}, el("i", { class: "campione str-" + ((PLANNER.colori || {})[t.dove] || 0) }), t.dove || "Struttura da scegliere"), el("small", { text: nomeTurno(t) + " · " + t.inizio + "–" + t.fine + " · " + ore1(ore) + " ore" + ((el2[t.dove] || {}).tariffa ? " × " + (el2[t.dove] || {}).tariffa + " €/h = " + euro(soldi) : " · tariffa da inserire") + (t.assegnato ? " · assegnato nella loro email" : "") })),
        el("button", { class: "collegamento", text: MODIFICA_PL === k ? "Fatto" : "Modifica", onclick: function () { MODIFICA_PL = MODIFICA_PL === k ? -1 : k; disegna(); } }),
        el("button", { class: "collegamento rosso", text: "Togli", onclick: function () { segnaTolti(PLANNER, iso, [t]); turni.splice(k, 1); MODIFICA_PL = -1; cambia(); } }));
      box.appendChild(riga);
      if (MODIFICA_PL === k) {
        var sel = el("select", { "aria-label": "Struttura" });
        nomi.forEach(function (nm) { var op = el("option", { value: nm, text: nm }); if (nm === t.dove) op.selected = true; sel.appendChild(op); });
        sel.addEventListener("change", function () { t.dove = sel.value; cambia(); });
        var a = el("input", { type: "time", value: t.inizio, "aria-label": "Inizio" }), b = el("input", { type: "time", value: t.fine, "aria-label": "Fine" });
        a.addEventListener("change", function () { t.inizio = a.value; t.tipo = ""; cambia(); });
        b.addEventListener("change", function () { t.fine = b.value; t.tipo = ""; cambia(); });
        box.appendChild(el("div", { class: "modulo" }, el("label", { class: "campo largo" }, el("span", { text: "Struttura" }), sel),
          el("label", { class: "campo" }, el("span", { text: "Dalle" }), a), el("label", { class: "campo" }, el("span", { text: "Alle" }), b)));
        box.appendChild(sceltaOrari(t.dove, t, function (o) { t.inizio = o[1]; t.fine = o[2]; t.tipo = o[0]; cambia(); }));
      }
    });
    // Nuovo turno: sempre visibile, decidi tu struttura e tipo
    if (turni.length < 3) {
      box.appendChild(el("h3", { class: "sotto", text: turni.length ? "Aggiungi un altro turno" : "Aggiungi un turno" }));
      if (NUOVO_PL.dove && nomi.indexOf(NUOVO_PL.dove) < 0) NUOVO_PL.dove = "";
      var selN = el("select", { "aria-label": "Struttura del nuovo turno" }, el("option", { value: "", text: "Scegli la struttura…" }));
      nomi.forEach(function (nm) { var op = el("option", { value: nm, text: nm + ((el2[nm] || {}).tariffa ? " · " + el2[nm].tariffa + " €/h" : " · tariffa?") }); if (nm === NUOVO_PL.dove) op.selected = true; selN.appendChild(op); });
      selN.addEventListener("change", function () { NUOVO_PL.dove = selN.value; NUOVO_PL.inizio = NUOVO_PL.fine = NUOVO_PL.nome = ""; disegna(); });
      box.appendChild(el("div", { class: "modulo" }, el("label", { class: "campo largo" }, el("span", { text: "1. Struttura" }), selN)));
      if (NUOVO_PL.dove) {
        var nmN = NUOVO_PL.dove;
        box.appendChild(el("div", { class: "modulo" }, campoNumero("Tariffa (€/h)", (el2[nmN] || {}).tariffa, function (val) {
          PLANNER.strutture[nmN] = PLANNER.strutture[nmN] || {}; PLANNER.strutture[nmN].tariffa = val; salvaPlanner(); disegna(); }, "0.5"),
          el("div", { class: "campo" }, el("span", { text: "Rende netto circa" }), el("b", { class: "netto-ora", text: (el2[nmN] || {}).tariffa ? (Math.round((el2[nmN].tariffa * conti().quota) * 10) / 10).toLocaleString("it-IT") + " €/h" : "—" }))));
        box.appendChild(el("p", { class: "nota", text: "2. Tipo di turno" }));
        box.appendChild(sceltaOrari(NUOVO_PL.dove, NUOVO_PL, function (o) { NUOVO_PL.nome = o[0]; NUOVO_PL.inizio = o[1]; NUOVO_PL.fine = o[2]; disegna(); }));
        var aN = el("input", { type: "time", value: NUOVO_PL.inizio, "aria-label": "Inizio" }), bN = el("input", { type: "time", value: NUOVO_PL.fine, "aria-label": "Fine" });
        aN.addEventListener("change", function () { NUOVO_PL.inizio = aN.value; NUOVO_PL.nome = ""; disegna(); });
        bN.addEventListener("change", function () { NUOVO_PL.fine = bN.value; NUOVO_PL.nome = ""; disegna(); });
        box.appendChild(el("div", { class: "modulo" }, el("label", { class: "campo" }, el("span", { text: "oppure dalle" }), aN), el("label", { class: "campo" }, el("span", { text: "alle" }), bN)));
      }
      var pronto = NUOVO_PL.dove && NUOVO_PL.inizio && NUOVO_PL.fine;
      var tarN = pronto ? (el2[NUOVO_PL.dove] || {}).tariffa || 0 : 0;
      var anteprima = pronto ? (NUOVO_PL.nome ? NUOVO_PL.nome + " " : "") + NUOVO_PL.inizio + "–" + NUOVO_PL.fine + ", " + ore1(oreDi(NUOVO_PL, iso)) + " ore" + (tarN ? " = " + euro(oreDi(NUOVO_PL, iso) * tarN) : "") : "";
      box.appendChild(el("div", { class: "azioni" },
        el("button", { class: "azione principale", text: pronto ? "Aggiungi: " + anteprima : "Scegli struttura e tipo di turno", disabled: pronto ? null : "disabled", onclick: function () {
          if (!pronto) return;
          turni.push({ dove: NUOVO_PL.dove, inizio: NUOVO_PL.inizio, fine: NUOVO_PL.fine, tipo: NUOVO_PL.nome || "" }); PLANNER.giorni[iso] = turni; NUOVO_PL.inizio = NUOVO_PL.fine = NUOVO_PL.nome = ""; cambia(); } })));
    }
    var az = el("div", { class: "azioni" });
    var ieri = PLANNER.giorni[piu(iso, -1)];
    if (!turni.length && ieri && ieri.length) az.appendChild(el("button", { class: "azione", text: "Come il giorno prima", onclick: function () { turni = JSON.parse(JSON.stringify(ieri)); cambia(); } }));
    az.appendChild(el("button", { class: "azione", text: "Chiudi", onclick: function () { GIORNO_PL = null; MODIFICA_PL = -1; disegna(); } }));
    box.appendChild(az);
    return box;
  }
  function icsPlanner(voci) {
    var r = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Radar Infermiere//IT"];
    voci.forEach(function (x, i) {
      var g = x.iso.replace(/-/g, ""), notte = minutiDi(x.t.fine) <= minutiDi(x.t.inizio), fine = (notte ? piu(x.iso, 1) : x.iso).replace(/-/g, "");
      r.push("BEGIN:VEVENT", "UID:planner-" + x.iso + "-" + i + "@radar-infermiere", "DTSTAMP:" + g + "T000000Z",
        "DTSTART;TZID=Europe/Rome:" + g + "T" + x.t.inizio.replace(":", "") + "00", "DTEND;TZID=Europe/Rome:" + fine + "T" + x.t.fine.replace(":", "") + "00",
        "SUMMARY:Turno - " + String(x.t.dove).replace(/[,;\\\n]/g, " "), "END:VEVENT");
    });
    r.push("END:VCALENDAR");
    return r.join("\r\n");
  }

  // ---------- vista: conti ----------
  // <conto-anno> (funzioni pure)
  // 27/12: Conti non contava l'auto, la maternità, i bolli e i minimi ENPAPI: con gli stessi numeri dava meno turni dell'app
  // del PC. Ora è lo stesso conto (medieStrada, conto e compensoPerObiettivo in app/tasse.js del PC): se cambia uno, cambia l'altro.
  var ENPAPI_ANNO = { minimo: 1600, integr: 0.04, integr_minimo: 150, maternita: 73.39 };   // ENPAPI 2026: da ricontrollare ogni anno
  // Dal Planner: chilometri medi di un turno (andata e ritorno; 60 se non si sanno) e fatture al mese (una per struttura).
  function medieStrada(giorni, strutture) {
    var km = 0, n = 0, mesi = {}, fatture = 0;
    Object.keys(giorni).forEach(function (g) {
      giorni[g].forEach(function (t) {
        if (!t.dove) return;
        var m = mesi[g.slice(0, 7)] = mesi[g.slice(0, 7)] || {}, k = (strutture[t.dove] || {}).km;
        if (!m[t.dove]) { m[t.dove] = 1; fatture++; }
        if (k) { km += 2 * k; n++; }
      });
    });
    var q = Object.keys(mesi).length;
    return { km: n ? Math.round(km / n) : 60, dalPlanner: n > 0, fattureMese: q ? Math.max(1, Math.round(fatture / q)) : 1 };
  }
  // Cosa resta in un anno da un compenso annuo (senza il 4%), tolti tasse, contributi, bolli, spese, auto e fondo.
  function contoAnno(compenso, b) {
    var reddito = compenso * b.coefficiente, soggettivo = Math.max(reddito * b.enpapi, ENPAPI_ANNO.minimo);
    var integrativo = Math.max(compenso * ENPAPI_ANNO.integr, ENPAPI_ANNO.integr_minimo);
    var imposta = Math.max(0, reddito - soggettivo - ENPAPI_ANNO.maternita) * b.imposta, bolli = compenso > 0 ? 12 * b.fattureMese * 2 : 0;
    var auto = b.euroTurno ? compenso / b.euroTurno * b.kmTurno * b.costoKm : 0;
    var tasse = soggettivo + ENPAPI_ANNO.maternita + imposta + bolli;   // senza l'integrativo, che paga il cliente
    return { compenso: compenso, enpapi: soggettivo + ENPAPI_ANNO.maternita, imposta: imposta, bolli: bolli, tasse: tasse, auto: auto,
      netto: compenso * (1 + ENPAPI_ANNO.integr) - integrativo - tasse - b.spese - auto - b.fondo };
  }
  // Compenso annuo che serve per l'obiettivo di netto mensile (ricerca per bisezione); null se non ci si arriva.
  function compensoPerObiettivo(b) {
    var lo = 0, hi = 400000, i, m;
    if (contoAnno(hi, b).netto < b.obiettivo * 12) return null;
    for (i = 0; i < 60; i++) { m = (lo + hi) / 2; if (contoAnno(m, b).netto < b.obiettivo * 12) lo = m; else hi = m; }
    return contoAnno(hi, b);
  }
  // </conto-anno>
  function basiConti(c, imposta) {
    var m = medieStrada(PLANNER.giorni, strutturePlanner());
    return { coefficiente: c.coefficiente, enpapi: c.enpapi, imposta: imposta === undefined ? c.imposta : imposta, obiettivo: c.obiettivo_netto_mese,
      spese: c.spese_fisse_mese * 12, fondo: c.fondo_pensione_mese * 12, euroTurno: c.tariffa_predefinita * c.ore_turno, kmTurno: m.km, kmDalPlanner: m.dalPlanner, costoKm: c.costo_km, fattureMese: m.fattureMese };
  }
  // Il mese del Planner da mostrare: il primo con turni da questo in poi.
  function mesePlanner(mese) {
    return Object.keys(PLANNER.giorni).filter(function (g) { return g.slice(0, 7) >= mese && PLANNER.giorni[g].some(function (t) { return t.dove; }); }).sort().map(function (g) { return g.slice(0, 7); })[0];
  }
  function vistaConti(v) {
    var c = conti(), mese = (DATI.oggi || isoDi(new Date())).slice(0, 7);
    function cambia(k) { return function (val) { CONTI_MIEI[k] = val; salvaChiave("radar-conti", CONTI_MIEI); disegna(); }; }
    var b = basiConti(c), o = compensoPerObiettivo(b);
    function turniPer(x) { return x && b.euroTurno ? Math.ceil(x.compenso / 12 / b.euroTurno - 1e-9) : 0; }
    var turni = turniPer(o), resta = o && o.compenso ? (o.compenso - o.tasse) / o.compenso : 0;
    var nettoTurno = Math.max(1, b.euroTurno * resta - b.kmTurno * b.costoKm);
    var strada = b.kmTurno + " km a turno " + (b.kmDalPlanner ? "(media dei turni del Planner)" : "(stima, finché il Planner è vuoto)") + " a " + Number(b.costoKm).toFixed(2).replace(".", ",") + " €/km";
    v.appendChild(el("h1", { class: "titolo", text: "Conti" }));
    v.appendChild(el("p", { class: "sotto-titolo", text: "Quanto serve lavorare per avere " + euro(c.obiettivo_netto_mese) + " netti al mese, dopo tasse, contributi, spese, auto e fondo pensione." }));
    if (!turni) v.appendChild(el("p", { class: "avviso rosso", text: "Con questi numeri l'obiettivo non è raggiungibile: controlla compenso, ore per turno, spese e fondo qui sotto." }));
    else {
      v.appendChild(el("div", { class: "cifra" }, el("b", { text: String(turni) }), el("span", { text: "turni al mese da " + c.ore_turno + " ore a " + c.tariffa_predefinita + " €/h, circa " + (Math.round(turni / 4.33 * 10) / 10).toLocaleString("it-IT") + " a settimana" })));
      v.appendChild(el("div", { class: "dati" },
        dato("Da fatturare", euro(o.compenso / 12) + " al mese, " + euro(o.compenso) + " l'anno"),
        dato("Di cui ENPAPI", euro(o.enpapi / 12) + " al mese, maternità compresa"),
        dato("Di cui imposta", euro(o.imposta / 12) + " al mese, più " + euro(o.bolli / 12) + " di bolli"),
        dato("Auto", euro(o.auto / 12) + " al mese: " + strada),
        dato("Resta di ogni euro", Math.round(resta * 100) + " centesimi, prima di spese, auto e fondo"),
        dato("Limite forfettario", o.compenso > c.limite_forfettario ? "superato: " + euro(o.compenso) + " su " + euro(c.limite_forfettario) : "margine di " + euro(c.limite_forfettario - o.compenso))));
      v.appendChild(el("p", { class: "avviso", text: "Con l'imposta al 5% servono " + turniPer(compensoPerObiettivo(basiConti(c, 0.05))) + " turni, al 15% ne servono " + turniPer(compensoPerObiettivo(basiConti(c, 0.15))) + ". Chi passa da dipendente ad autonomo nello stesso lavoro può non avere diritto al 5%: chiedilo al commercialista e, nel dubbio, imposta 0,15 qui sotto." }));
    }
    function perObiettivo(netto) {
      var manca = c.obiettivo_netto_mese - netto;
      return dato("Per l'obiettivo", manca <= 0 ? "raggiunto, con " + euro(-manca) + " di margine" : "mancano " + euro(manca) + ", circa " + Math.ceil(manca / nettoTurno) + " turni");
    }
    // Il mese del Planner ha lo stesso netto della pagina Planner e dell'app del PC. L'agenda del mese resta se contiene
    // anche turni che nel Planner non ci sono.
    var cm = contoMese(mese), mp = mesePlanner(mese);
    var soloPlanner = mp === mese && !turniDelMese(mese).some(function (t) { return !t.da_planner; });
    if (mp) {
      var rp = analizzaMese(PLANNER.giorni, mp, strutturePlanner(), opzioniPlanner(mp));
      v.appendChild(titoloSezione("Planner di " + MESI_LUNGHI[+mp.slice(5, 7) - 1] + " " + mp.slice(0, 4)));
      v.appendChild(el("div", { class: "dati" }, dato("Turni segnati", rp.turni + " (" + ore1(rp.ore) + " ore)"), dato("Fatturato", euro(rp.fatturato)), dato("Netto stimato", euro(rp.netto) + ", tolto tutto"), perObiettivo(rp.netto)));
      rp.avvisi.forEach(function (a) { if (/manca la tariffa/.test(a.testo)) v.appendChild(el("p", { class: "avviso", text: a.testo })); });
    }
    if (cm.turni && !soloPlanner) {
      v.appendChild(titoloSezione("Questo mese in agenda"));
      v.appendChild(el("div", { class: "dati" }, dato("Turni segnati", cm.turni + " (" + cm.ore + " ore)"), dato("Fatturato", euro(cm.fatturato)), dato("Netto stimato", euro(cm.netto)), perObiettivo(cm.netto)));
    } else if (!mp) {
      v.appendChild(titoloSezione("Questo mese in agenda"));
      v.appendChild(el("p", { class: "vuoto", text: "Segna i turni nell'Agenda, anche di strutture diverse: qui li sommo e ti dico quanto manca all'obiettivo." }));
    }

    v.appendChild(el("button", { class: "collegamento", text: "Apri il Planner dei turni", onclick: function () { cambiaVista("planner"); } }));
    v.appendChild(titoloSezione("I tuoi numeri"));
    v.appendChild(el("div", { class: "modulo" },
      campoNumero("Obiettivo netto al mese", c.obiettivo_netto_mese, cambia("obiettivo_netto_mese"), "50"),
      campoNumero("Fondo pensione al mese", c.fondo_pensione_mese, cambia("fondo_pensione_mese"), "50"),
      campoNumero("Spese fisse al mese", c.spese_fisse_mese, cambia("spese_fisse_mese"), "10"),
      campoNumero("Compenso medio €/h", c.tariffa_predefinita, cambia("tariffa_predefinita"), "1"),
      campoNumero("Ore per turno", c.ore_turno, cambia("ore_turno"), "1"),
      campoNumero("Imposta (0,05 o 0,15)", c.imposta, cambia("imposta"), "0.01")));
    v.appendChild(el("p", { class: "nota", text: "Stima per il regime forfettario: reddito al 78% del fatturato, ENPAPI 16% del reddito (minimo 1.600 € l'anno) più la maternità, imposta sul reddito tolti i contributi, 2 € di bollo per fattura, auto contata a turno. Il 4% integrativo lo paga il cliente. Fai controllare i numeri al commercialista prima di decidere." }));

    var confronto = confrontoOfferte(DATI.offerte.filter(function (o) { return o.conti && eAttiva(o) && daProporre(o); }), DATI.resoconto || []);
    v.appendChild(titoloSezione("Offerte a confronto", "netto all'ora, viaggio compreso"));
    if (!confronto.length) v.appendChild(el("p", { class: "vuoto", text: "Nessuna offerta in libera professione attiva." }));
    confronto.forEach(function (x) {
      v.appendChild(el("button", { class: "zona-riga conto", onclick: function () {
        if (x.tipo === "offerta") { apriScheda(x.id); return; }
        FILTRO_CONTATTI = "";
        cambiaVista("contatti");
        var d = document.getElementById("contatto-" + x.id);
        if (d) { d.open = true; d.scrollIntoView({ block: "start" }); }
      } },
        el("b", { text: x.netto.toLocaleString("it-IT", { maximumFractionDigits: 0 }) + " €" }),
        el("span", { text: x.nome }),
        el("small", { text: x.nota })));
    });
  }

  // <da-proporre> (funzioni pure, provate da tests/prova.py con node)
  // 14/12: «Infermiere P.IVA (TN)» di CHC Italy (Cerba) era tra le «più adatte» e nel confronto, anche se l'8/12
  // Michael ha detto no a Cerba. Il legame è scritto a mano in esiti.json (campo «annunci»), il Radar lo porta qui.
  function daProporre(o) { return !o.struttura_no; }
  function notaStrutturaNo(o) {
    if (!o.struttura_no) return null;
    var d = o.struttura_no.data;
    return "Con " + (o.struttura_no.nome || "questa struttura") + " l'esito è «no»" + (d ? " dal " + d.slice(8, 10) + "/" + d.slice(5, 7) : "") +
      " (vedi Contatti): l'offerta resta qui per memoria, ma non è tra le più adatte né nel confronto.";
  }
  // </da-proporre>

  // <confronto-offerte> (funzione pura, provata da tests/prova.py con node)
  // 03/12 sera: dopo il colloquio di Molino il confronto mostrava solo gli annunci (quasi tutti «stimo 35 €/h»),
  // non le proposte vere delle strutture (Borgo 40, Malè 38, Molino 37, Cles 35…), che il resoconto ha già con il netto.
  // Le righe del resoconto con un compenso (tranne i «no») entrano nel confronto; se c'è anche l'annuncio, vince la risposta.
  function confrontoOfferte(offerte, resoconto) {
    var proposte = resoconto.filter(function (r) { return r.euro_ora && r.netto_ora && r.esito !== "no"; });
    var gia = {};
    proposte.forEach(function (r) { gia[r.chiave] = true; });
    var righe = offerte.filter(function (o) { return !gia[o.id]; }).map(function (o) {
      return { tipo: "offerta", id: o.id, netto: o.conti.netto_ora_porta_a_porta,
        nome: (o.datore || o.titolo) + (o.zona ? ", " + o.zona : ""),
        nota: (o.conti.tariffa_stimata ? "compenso non dichiarato, stimo " : "") + o.conti.tariffa + " €/h, " + (o.conti.turni_per_obiettivo || "n.d.") + " turni" };
    });
    // 13/12: Malè («al momento non abbiamo necessità»), Cristani - de Luca e Solatrix (riorganizzano i reparti) hanno
    // esito «più avanti», ma stavano in cima al confronto con «26 turni», come offerte da prendere per gennaio.
    // Un «più avanti» resta visibile col suo compenso, ma lo dice e va dopo le offerte aperte.
    proposte.forEach(function (r) {
      var dopo = r.esito === "più avanti";
      var turni = dopo ? "più avanti: per ora non contarci" : !r.turni_obiettivo ? "" : r.basta_da_sola === false
        ? "da sola non basta: servirebbero " + r.turni_obiettivo + " turni, ne offre al massimo " + r.turni_max_mese
        : r.turni_obiettivo + " turni";
      righe.push({ tipo: "contatto", id: r.chiave, netto: r.netto_ora, nome: r.nome + (r.comune ? ", " + r.comune : ""),
        nota: [r.compenso || r.euro_ora + " €/h", turni].filter(Boolean).join(" · "), dopo: dopo });
    });
    return righe.sort(function (a, b) { return (a.dopo ? 1 : 0) - (b.dopo ? 1 : 0) || b.netto - a.netto; });
  }
  // </confronto-offerte>

  // ---------- vista: contatti (lettere in coda e resoconto delle risposte) ----------
  function riepilogoContatti() {
    var righe = (DATI.resoconto || []).map(passatoIncontro);
    var interessate = righe.filter(function (r) { return r.esito === "sì" || r.esito === "da fare" || r.esito === "hai risposto"; });
    var valori = [
      ["Lettere inviate", (DATI.invio || {}).inviate || 0],
      ["Contatti con risposta", righe.filter(function (r) { return r.risposta_il; }).length],
      ["Interessate", interessate.length],
      ["In attesa", righe.filter(function (r) { return r.esito === "in attesa"; }).length]
    ];
    var sezione = el("section", { class: "riepilogo", "aria-label": "Riepilogo contatti" });
    valori.forEach(function (x) {
      sezione.appendChild(el("div", { class: "metrica" }, el("strong", { text: String(x[1]) }), el("span", { text: x[0] })));
    });
    return sezione;
  }

  function iconaPriorita(tipo) {
    var tracciati = {
      telefono: "M5 3h4l2 5-3 2a13 13 0 0 0 6 6l2-3 5 2v4a2 2 0 0 1-2 2A17 17 0 0 1 3 5a2 2 0 0 1 2-2Z",
      calendario: "M7 3v4m10-4v4M3 9h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z",
      posta: "m3 6 9 7 9-7M5 5h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z"
    };
    var icona = sv("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" });
    icona.appendChild(sv("path", { d: tracciati[tipo] }));
    return el("span", { class: "priorita-icona " + tipo }, icona);
  }

  // 01/12 sera: la sera del colloquio la domanda «Com'è andato?» non usciva, perché il sito era stato costruito
  // la mattina. Quando l'orologio del telefono supera l'ora dell'appuntamento (o la fine del giorno, se manca l'ora),
  // la riga mostra la domanda preparata dal Radar.
  // 18/12: la visita dal medico competente (Molino) è un appuntamento a sé: si chiama così e si fa dove dice la risposta,
// non nel paese della struttura.
function tipoIncontro(x, altrimenti) {
  // 02/01: l'incontro per chiavi e divisa (Stella Montis, 7/01) non è un colloquio.
  return x.tipo === "telefonata" ? "Telefonata" : x.tipo === "visita medica" ? "Visita medica" : x.tipo === "incontro" ? "Incontro" : altrimenti;
}
function luogoIncontro(x) {
  return x.tipo === "visita medica" ? x.luogo : (x.luogo || x.comune);
}
function incontroFinito(x) {
    var p = x.data.split("-"), h = String(x.ora || "23:59").split(":");
    var fine = new Date(+p[0], +p[1] - 1, +p[2], +h[0], +(h[1] || 0));
    if (x.ora) fine.setHours(fine.getHours() + 1);
    return new Date() > fine;
  }
  function passatoIncontro(r) {
    if (r.dopo_incontro || !r.domanda_dopo || !r.incontro || !r.incontro.data) return r;
    if (incontroFinito(r.incontro)) { r.dopo_incontro = true; r.prossimo = r.domanda_dopo; }
    return r;
  }

  // <avviso-posta>
  // 14/12 sera: GitHub non faceva partire i giri pianificati dal 13/12; l'app diceva «Aggiornato il 14/12» (giro di prova)
  // ma le risposte delle strutture non erano state lette dal 13/12. Se la posta è ferma, Oggi lo dice e spiega cosa fare.
  function avvisoPosta(postaLetta, adesso) {
    if (!postaLetta) return null;
    function iso(d) { return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }
    var oggiIso = iso(adesso), ieri = new Date(adesso.getFullYear(), adesso.getMonth(), adesso.getDate() - 1);
    // 27/12: dal 17/12 GitHub fa partire il primo giro del giorno tra le 11:41 e le 13:53 di Roma: con la posta di ieri
    // l'avviso aspetta le 15, altrimenti diceva ogni giorno «non sta girando» a Radar funzionante.
    if (postaLetta >= oggiIso || (postaLetta >= iso(ieri) && adesso.getHours() < 15)) return null;
    return "Risposte delle strutture controllate l'ultima volta il " + postaLetta.slice(8, 10) + "/" + postaLetta.slice(5, 7) +
      ": il Radar non sta girando. Guarda tu la casella di lavoro, oppure avvialo da GitHub (Actions → Radar giornaliero → Run workflow, con «Solo controllo delle risposte»).";
  }
  // </avviso-posta>

  // <etichetta-telefono>
  // 11/12 sera: Vannetti («lui ti chiama in giornata… aspetta la sua chiamata») e Anaunia («chiesta richiamata del direttore.
  // Aspetta la chiamata») erano «Da richiamare», come se toccasse a Michael telefonare. Se il passo dice che chiamano loro,
  // la riga resta in «Da fare» come promemoria, ma dice «Aspetta la chiamata».
  var RE_CHIAMANO_LORO = /\b(?:aspett[ai]\w*\s+(?:la\s+|una\s+)?(?:sua\s+|loro\s+)?(?:chiamata|richiamata|telefonata)|ti\s+(?:ri)?chiam(?:a|ano|er[àa]|eranno)|chiesta\s+(?:la\s+)?richiamata)\b/i;
  // 12/12: Stella Montis («Manca la conferma scritta: chiedila con tariffa, turni e data di inizio») non era in «Da fare»:
  // la lista guardava solo le parole del telefono. Un imperativo per adesso («chiedila», «scrivi», «tocca a te») è un
  // compito di Michael; non lo è se la frase è per il colloquio, per più avanti, condizionale o in negativo.
  // 14/12 sera: Vannetti «Portare entro il 16/12 codice fiscale, attestato di laurea e assicurazione» non era in «Da fare»:
  // «portare/consegnare» non erano verbi di un compito ed «entro» contava come «non adesso». Una scadenza con la data
  // («entro il 16/12») è un compito di adesso; «entro gennaio», «entro fine mese» restano per più avanti.
  var RE_IMPERATIVO = /\b(?:(?:chiedi|richiedi|scrivi|rispondi|manda|invia|porta(?:re)?|consegna(?:re)?)(?:gli|le|la|lo|li)?|tocca\s+a\s+te)\b/i;
  var RE_NON_ADESSO = /\b(?:al\s+colloquio|al\s+telefono|se|quando|dopo|appena|a\s+metà|a\s+(?:gennaio|febbraio|marzo)|entro\s+(?!(?:il\s+|l')?\d)|non)\b/i;
  function passoToccaATe(testo) {
    return String(testo || "").split(/(?<=[.;!?])\s+/).some(function (f) { return RE_IMPERATIVO.test(f) && !RE_NON_ADESSO.test(f); });
  }
  function etichettaTelefono(r) {
    if (r.esito === "da fare" || passoToccaATe(r.prossimo)) return "Tocca a te";
    return RE_CHIAMANO_LORO.test(r.prossimo || "") ? "Aspetta la chiamata" : "Da richiamare";
  }
  // </etichetta-telefono>

  // <da-fare-oggi>
  // 26/12: Molino ha chiesto i documenti (23/12) prima della visita del 29/12; l'email li metteva in «Tocca a te», l'app no
  // (il passo «Se non l'hai già fatto…, rispondi con Claude allegandoli» comincia con «se»). Ciò che l'email chiede a Michael
  // va anche in «Da fare»: documenti chiesti e cose annunciate «entro» un termine passato (come uscite.da_fare_email).
  function inDaFare(r) {
    if (r.esito === "da fare" || r.dopo_incontro) return true;
    if (r.esito === "no") return false;
    if (r.documenti || r.attesa_scaduta) return true;
    return r.esito !== "hai risposto" &&
      (/\b(?:richiam[a-z]*|telefonare|chiamare|chiamalo|chiamala|chiama)\b/i.test(r.prossimo || "") || passoToccaATe(r.prossimo));
  }
  function azioneDaFare(r) {
    // 01/12 sera: dopo un colloquio passato il Radar chiede com'è andato, finché l'esito non è scritto.
    if (r.dopo_incontro) return ["calendario", "Com'è andato?"];
    if (r.esito !== "da fare" && (r.documenti || r.attesa_scaduta)) return ["posta", "Tocca a te"];
    return [r.esito !== "da fare" && passoToccaATe(r.prossimo) ? "posta" : "telefono", etichettaTelefono(r)];
  }
  // 28/12: turni assegnati da due strutture che si sovrappongono (calcolati dal Radar come per l'email), da oggi in poi.
  function sovrappostiDaFare(lista, oggiIso) {
    return (lista || []).filter(function (x) { return x.data >= oggiIso; });
  }
  // 28/12 sera: i turni assegnati dei prossimi giorni (preparati dal Radar come per l'email), da oggi in poi.
  function turniViciniOggi(lista, oggiIso) {
    return (lista || []).filter(function (x) { return x.data >= oggiIso; });
  }
  // </da-fare-oggi>

  function attivitaContatto(icona, azione, r) {
    return el("button", { class: "priorita-riga", onclick: function () {
      FILTRO_CONTATTI = "";
      cambiaVista("contatti");
      var d = document.getElementById("contatto-" + r.chiave);
      d.open = true;
      d.querySelector("summary").focus();
      d.scrollIntoView({ block: "start" });
    } }, iconaPriorita(icona),
      el("span", {}, el("small", { text: azione }), el("strong", { text: r.nome }),
        r.prossimo ? el("span", { class: "priorita-anteprima", text: r.prossimo }) : null),
      el("span", { "aria-hidden": "true", text: "›" }));
  }

  // <numeri-da-chiamare>
  // 26/11 sera: Molino, «glielo hai mandato (346 5787395)» dava il bottone «Chiama» con il numero di Michael.
  // Il suo numero (config.yaml → profilo.telefono) non diventa mai un numero da chiamare.
  function soloCifre(n) { return String(n || "").replace(/[^\d]/g, "").replace(/^(?:0039|39)(?=3\d{8,9}$|0\d{5,10}$)/, ""); }
  function numeriDaChiamare(fissi, prossimo, mio) {
    var trovati = String(prossimo || "").match(/(?:^|[^\w+])((?:\+39[ .-]?)?(?:0\d{1,3}|3\d{2})(?:[ .-]?\d){6,8})(?!\d)/g) || [];
    var visti = new Set(), fuori = soloCifre(mio), risultato = [];
    fissi.concat(trovati).filter(Boolean).forEach(function (numero) {
      var testo = String(numero).trim().replace(/^[^+\d]+/, "");
      var tel = testo.replace(/[^+\d]/g, "");
      if (!/^\+?\d{8,15}$/.test(tel) || visti.has(tel) || (fuori && soloCifre(tel) === fuori)) return;
      visti.add(tel);
      risultato.push({ testo: testo, tel: tel });
    });
    return risultato;
  }
  // </numeri-da-chiamare>

  function recapitiContatto(r, fonte) {
    var azioni = el("div", { class: "recapiti" });
    var contatto = fonte.contatto || {};
    var visti = new Set();
    numeriDaChiamare([fonte.telefono, r.telefono], r.prossimo, DATI.mio_telefono).forEach(function (n) {
      visti.add(n.tel);
      azioni.appendChild(el("a", { class: "azione", href: "tel:" + n.tel, text: "Chiama " + n.testo }));
    });
    var risposte = contatto.risposte || [];
    var mittente = (risposte[risposte.length - 1] || {}).da;
    // 11/12: una struttura scritta a più indirizzi (APSP Anaunia: economo@, info@, coordinatore@) è una riga sola.
    [fonte.email || mittente, fonte.pec].concat(r.anche_a || []).filter(Boolean).forEach(function (indirizzo) {
      var email = String(indirizzo).match(/[^\s<>@,;]+@[^\s<>@,;]+\.[^\s<>@,;]+/);
      if (!email || visti.has(email[0])) return;
      visti.add(email[0]);
      azioni.appendChild(el("a", { class: "azione", href: linkGmail(email[0], "", ""), text: email[0] }));
    });
    return azioni.childElementCount ? azioni : el("p", { class: "nota", text: "Recapiti non disponibili." });
  }

  // <ultimo-fatto>
  // 13/12 sera: in Contatti Stella Montis diceva «Risposta 19/11» anche dopo il colloquio dell'11/12 (esito a mano del 12/12),
  // e «Più recenti» non guardava gli esiti a mano. La riga mostra il fatto più recente: a pari giorno vince la risposta.
  function ultimoFatto(r) {
    var scelto = null;
    [["Risposta", r.risposta_il], ["Hai risposto", r.mia_risposta_il], ["Invio", r.inviata_il], ["Aggiornato", r.aggiornato]]
      .forEach(function (f) { if (f[1] && (!scelto || f[1] > scelto.data)) scelto = { etichetta: f[0], data: f[1] }; });
    return scelto;
  }
  // </ultimo-fatto>

  function schedaContatto(r) {
    var d = el("details", { class: "contatto " + (ESITI_CONTATTI[r.esito] || "attesa"), id: "contatto-" + r.chiave });
    var distanza = r.minuti != null ? r.minuti + " min" : (r.km != null ? r.km + " km" : "");
    var dove = [r.comune, distanza].filter(Boolean).join(" · ");
    var fatto = ultimoFatto(r), ultimo = fatto ? fatto.etichetta + " " + giorno(fatto.data) : "";
    d.appendChild(el("summary", {},
      el("span", { class: "contatto-testo" },
        el("span", { class: "esito", text: ETICHETTE_ESITO[r.esito] || r.esito || "Esito non disponibile" }),
        el("strong", { text: r.nome }),
        el("small", { text: [dove, ultimo].filter(Boolean).join(" · ") })),
      el("span", { class: "contatto-freccia", "aria-hidden": "true", text: "›" })));
    var corpo = el("div", { class: "contatto-corpo" });
    if (r.prossimo) corpo.appendChild(el("p", { class: "prossimo" }, el("strong", { text: "Prossimo passo" }), r.prossimo));
    var o = trova(r.chiave);
    var st = (DATI.strutture || []).find(function (x) { return x.chiave === r.chiave; });
    corpo.appendChild(recapitiContatto(r, o || st || {}));
    corpo.appendChild(el("div", { class: "dati" },
      dato("Inviata", r.inviata_il ? giorno(r.inviata_il) : null), dato("Risposta", r.risposta_il ? giorno(r.risposta_il) : null),
      dato("Hai risposto", r.mia_risposta_il ? giorno(r.mia_risposta_il) : null),
      dato("Rapporto", r.rapporto), dato("Compenso", r.compenso || (r.euro_ora ? r.euro_ora + " €/h" : null)),
      dato("Netto/ora", r.netto_ora ? r.netto_ora.toLocaleString("it-IT") + " € col viaggio" : null),
      dato("Turni", r.turni), dato("Da quando", r.da_quando),
      r.ore_turno ? dato("Turno", String(r.ore_turno).replace(".", ",") + " ore" + (r.ore_pagate && r.ore_pagate !== r.ore_turno ? ", " + String(r.ore_pagate).replace(".", ",") + " pagate" : "")) : null,
      dato("Per l'obiettivo", !r.turni_obiettivo ? null : r.basta_da_sola === false
        ? "da sola non basta: servirebbero " + r.turni_obiettivo + " turni al mese, ne offre al massimo " + r.turni_max_mese
        : r.turni_obiettivo + " turni al mese"),
      dato(tipoIncontro(r.incontro || {}, "Incontro"), r.incontro ? giorno(r.incontro.data) + (r.incontro.ora ? " alle " + r.incontro.ora : "") + (r.incontro.luogo ? " (" + r.incontro.luogo + ")" : "") : null)));
    bloccoRisposte(corpo, (o || st || {}).contatto);
    if (o) corpo.appendChild(el("button", { class: "collegamento", text: "Apri l'offerta", onclick: function () { apriScheda(o.id); } }));
    d.appendChild(corpo);
    return d;
  }

  function vistaContatti(v) {
    var info = DATI.invio || {}, righe = DATI.resoconto || [], coda = DATI.lettere || [];
    v.appendChild(el("h1", { class: "titolo", text: "Contatti" }));
    v.appendChild(riepilogoContatti());
    v.appendChild(titoloSezione("Resoconto"));
    var filtro = el("select", { "aria-label": "Esito" }, el("option", { value: "", text: "Tutti gli esiti" }));
    Object.keys(ETICHETTE_ESITO).forEach(function (esito) {
      filtro.appendChild(el("option", { value: esito, text: ETICHETTE_ESITO[esito] }));
    });
    filtro.value = FILTRO_CONTATTI;
    var ordine = el("select", { "aria-label": "Ordina per" }, el("option", { value: "esito", text: "Priorità" }),
      el("option", { value: "distanza", text: "Distanza" }), el("option", { value: "data", text: "Più recenti" }));
    ordine.value = ORDINE_CONTATTI;
    v.appendChild(el("div", { class: "contatti-filtri" },
      el("label", { class: "campo" }, el("span", { text: "Esito" }), filtro),
      el("label", { class: "campo" }, el("span", { text: "Ordina per" }), ordine)));
    var conta = el("p", { class: "conta", role: "status" });
    var lista = el("div", { class: "contatti-lista" });
    v.appendChild(conta);
    v.appendChild(lista);

    function aggiornaContatti() {
      FILTRO_CONTATTI = filtro.value;
      ORDINE_CONTATTI = ordine.value;
      var visibili = righe.filter(function (r) { return !FILTRO_CONTATTI || r.esito === FILTRO_CONTATTI; });
      if (ORDINE_CONTATTI === "distanza") visibili.sort(function (a, b) {
        return (a.minuti == null ? Infinity : a.minuti) - (b.minuti == null ? Infinity : b.minuti);
      });
      if (ORDINE_CONTATTI === "data") {
        function ultimaAttivita(r) { return (ultimoFatto(r) || {}).data || ""; }
        visibili.sort(function (a, b) { return ultimaAttivita(b).localeCompare(ultimaAttivita(a)); });
      }
      conta.textContent = plurale(visibili.length, "contatto", "contatti");
      lista.textContent = "";
      visibili.forEach(function (r) { lista.appendChild(schedaContatto(r)); });
      if (!visibili.length) lista.appendChild(el("p", { class: "vuoto", text: FILTRO_CONTATTI
        ? "Nessun contatto con questo esito." : "Le strutture compariranno qui dopo il primo invio." }));
    }
    filtro.addEventListener("change", aggiornaContatti);
    ordine.addEventListener("change", aggiornaContatti);
    aggiornaContatti();
    if (info.excel) v.appendChild(el("div", { class: "azioni" }, el("a", { class: "azione", href: info.excel, download: "", text: "Scarica il resoconto in Excel" })));
    v.appendChild(el("p", { class: info.attivo ? "avviso neutro" : "avviso", text: info.attivo
      ? "Invio automatico attivo · Fino a " + info.al_giorno + " lettere ogni mattina."
      : "Invio automatico spento · Puoi preparare le email dalle schede delle strutture." }));

    v.appendChild(titoloSezione("Lettere in coda", coda.length ? String(coda.length) : null));
    if (!coda.length) v.appendChild(el("p", { class: "vuoto", text: notaCodaVuota(info) }));
    coda.forEach(function (x) {
      var d = el("details", { class: "rep" });
      d.appendChild(el("summary", {}, el("span", { text: x.nome }),
        el("small", { text: (x.prevista ? "parte il " + giornoBreve(x.prevista) : (x.minuti !== null && x.minuti !== undefined ? x.minuti + " min" : "")) + (x.via_pec ? ", PEC" : "") })));
      d.appendChild(el("p", { class: "nota", text: "A: " + x.a }));
      d.appendChild(el("p", { class: "nota", text: x.oggetto }));
      d.appendChild(el("p", { class: "estratto", style: "white-space: pre-line", text: x.testo }));
      if (!info.attivo) bottoniPosta(d, x.chiave, x.via_pec ? null : x.a, x.via_pec ? x.a : null, { oggetto: x.oggetto, testo: x.testo }, null);
      v.appendChild(d);
    });
  }

  // ---------- fatture, modelli di email, avvio, documenti (tutto sul telefono) ----------
  var FATTURE = leggiChiave("radar-fatture", { elenco: [] });
  var AVVIO = leggiChiave("radar-avvio", { fatti: {}, documenti: {} });
  var MODELLO = "seguito", MODELLO_DEST = "";
  function salvaFatture() { salvaChiave("radar-fatture", FATTURE); }
  function salvaAvvio() { salvaChiave("radar-avvio", AVVIO); }
  function euro2(n) { return (Math.round(n * 100) / 100).toLocaleString("it-IT", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €"; }
  function contoFattura(f) {
    var imponibile = f.imponibile || 0, enpapi = Math.round(imponibile * 4) / 100, bollo = imponibile + enpapi > 77.47 ? 2 : 0;
    return { imponibile: imponibile, enpapi: enpapi, bollo: bollo, totale: imponibile + enpapi + bollo };
  }
  function oggiIso() { return DATI.oggi || isoDi(new Date()); }
  function inRitardo(f) { return f.stato === "emessa" && f.scadenza && f.scadenza < oggiIso(); }
  function prossimoNumero(anno) {
    var n = 0;
    FATTURE.elenco.forEach(function (f) { if (f.anno === anno && f.numero > n) n = f.numero; });
    return n + 1;
  }
  // Turni dell'agenda non ancora fatturati, raggruppati per struttura e mese.
  function daFatturare() {
    var gia = {}, gruppi = {};
    FATTURE.elenco.forEach(function (f) { (f.giorni || []).forEach(function (g) { gia[g] = 1; }); });
    Object.keys(AGENDA.giorni).sort().forEach(function (g) {
      var t = AGENDA.giorni[g];
      if (t.tipo === "X" || !t.dove || gia[g] || g > oggiIso()) return;
      var k = g.slice(0, 7) + "|" + t.dove;
      if (!gruppi[k]) gruppi[k] = { mese: g.slice(0, 7), cliente: t.dove, giorni: [], ore: 0, imponibile: 0 };
      gruppi[k].giorni.push(g); gruppi[k].ore += t.ore || 0; gruppi[k].imponibile += (t.ore || 0) * (t.tariffa || 0);
    });
    return Object.keys(gruppi).map(function (k) { return gruppi[k]; });
  }
  function testoFattura(f) {
    var c = contoFattura(f);
    return "Fattura n. " + f.numero + "/" + f.anno + " del " + giorno(f.data) + "\nCliente: " + f.cliente +
      "\nDescrizione: " + f.descrizione + "\nCompenso: " + euro2(c.imponibile) + "\nContributo integrativo ENPAPI 4%: " + euro2(c.enpapi) +
      (c.bollo ? "\nImposta di bollo: " + euro2(c.bollo) : "") + "\nTotale: " + euro2(c.totale) +
      "\nOperazione in franchigia da IVA (regime forfettario, art. 1 commi 54-89 legge 190/2014), senza ritenuta d'acconto." +
      (f.scadenza ? "\nPagamento entro il " + giorno(f.scadenza) : "");
  }
  function vistaFatture(v) {
    var anno = Number(oggiIso().slice(0, 4)), c = conti();
    var dellAnno = FATTURE.elenco.filter(function (f) { return f.anno === anno; });
    var emesso = 0, incassato = 0, ritardo = 0, attesa = 0;
    dellAnno.forEach(function (f) { var t = contoFattura(f); emesso += t.imponibile; if (f.stato === "pagata") incassato += t.imponibile; else { attesa += t.totale; if (inRitardo(f)) ritardo += t.totale; } });
    v.appendChild(el("p", { class: "sotto-titolo", text: "Registro delle fatture: cosa hai emesso, cosa ti devono, quanto mettere da parte. La fattura vera si emette dal portale dell'Agenzia delle Entrate o dal programma del commercialista: qui prepari i dati e la segui." }));
    v.appendChild(el("div", { class: "dati" },
      dato("Fatturato " + anno, euro(emesso) + " su " + euro(c.limite_forfettario) + " di limite"),
      dato("Incassato", euro(incassato)),
      dato("Da incassare", attesa ? euro(attesa) + (ritardo ? ", di cui " + euro(ritardo) + " in ritardo" : "") : "niente"),
      dato("Da accantonare", euro(incassato * (1 - c.quota)) + " per ENPAPI e imposta sugli incassi di quest'anno")));
    if (emesso > c.limite_forfettario * 0.8) v.appendChild(el("p", { class: "avviso rosso", text: "Sei oltre l'80% del limite del regime forfettario: parlane con il commercialista prima di accettare altri incarichi quest'anno." }));

    var pronti = daFatturare();
    v.appendChild(titoloSezione("Da fatturare", pronti.length ? "dai turni in Agenda" : null));
    if (!pronti.length) v.appendChild(el("p", { class: "vuoto", text: "Nessun turno passato da fatturare. I turni segnati in Agenda con la struttura compaiono qui a fine mese." }));
    pronti.forEach(function (g) {
      var bozza = { imponibile: g.imponibile };
      v.appendChild(el("div", { class: "pannello" },
        el("h3", { text: g.cliente }),
        el("p", { class: "nota", text: MESI_LUNGHI[+g.mese.slice(5) - 1] + ": " + plurale(g.giorni.length, "turno", "turni") + ", " + g.ore + " ore, " + euro2(g.imponibile) + " + 4% ENPAPI = " + euro2(contoFattura(bozza).totale) }),
        el("div", { class: "azioni" }, el("button", { class: "azione principale", text: "Crea la fattura", onclick: function () {
          var scad = dataDi(oggiIso()); scad.setUTCDate(scad.getUTCDate() + 30);
          FATTURE.elenco.push({ id: String(Date.now()), anno: anno, numero: prossimoNumero(anno), data: oggiIso(), cliente: g.cliente, giorni: g.giorni,
            descrizione: "Prestazioni infermieristiche in libera professione, " + MESI_LUNGHI[+g.mese.slice(5) - 1] + " " + g.mese.slice(0, 4) + ": " + g.ore + " ore",
            imponibile: g.imponibile, scadenza: isoDi(scad), stato: "da emettere" });
          salvaFatture(); disegna();
        } }))));
    });

    v.appendChild(titoloSezione("Registro", dellAnno.length ? String(dellAnno.length) : null));
    var nuova = el("button", { class: "collegamento", text: "Aggiungi una fattura a mano", onclick: function () {
      FATTURE.elenco.push({ id: String(Date.now()), anno: anno, numero: prossimoNumero(anno), data: oggiIso(), cliente: "", descrizione: "Prestazioni infermieristiche in libera professione", imponibile: 0, scadenza: "", stato: "da emettere", giorni: [] });
      salvaFatture(); disegna();
    } });
    FATTURE.elenco.slice().sort(function (a, b) { return b.anno - a.anno || b.numero - a.numero; }).forEach(function (f) {
      var t = contoFattura(f), d = el("details", { class: "rep" });
      var stato = inRitardo(f) ? "in ritardo" : f.stato;
      d.appendChild(el("summary", {}, el("span", { text: f.numero + "/" + f.anno + " " + (f.cliente || "cliente da indicare") }), el("small", { text: euro2(t.totale) + ", " + stato })));
      function campo(etichetta, chiave, tipo) {
        var i = el("input", { type: tipo || "text", value: f[chiave] === undefined || f[chiave] === null ? "" : String(f[chiave]), "aria-label": etichetta });
        if (tipo === "number") i.setAttribute("inputmode", "decimal");
        i.addEventListener("change", function () { f[chiave] = tipo === "number" ? Number(i.value) || 0 : i.value; salvaFatture(); disegna(); });
        return el("label", { class: "campo" + (chiave === "cliente" || chiave === "descrizione" ? " largo" : "") }, el("span", { text: etichetta }), i);
      }
      d.appendChild(el("div", { class: "modulo" }, campo("Cliente", "cliente"), campo("Descrizione", "descrizione"), campo("Compenso €", "imponibile", "number"), campo("Data", "data", "date"), campo("Scadenza", "scadenza", "date")));
      d.appendChild(el("p", { class: "nota", text: "Compenso " + euro2(t.imponibile) + " + ENPAPI 4% " + euro2(t.enpapi) + (t.bollo ? " + bollo " + euro2(t.bollo) : "") + " = " + euro2(t.totale) }));
      var az = el("div", { class: "azioni" });
      var bCopia = el("button", { class: "azione", text: "Copia i dati" });
      bCopia.addEventListener("click", function () { copiaTesto(testoFattura(f), bCopia); });
      if (f.stato === "da emettere") az.appendChild(el("button", { class: "azione principale", text: "Segna emessa", onclick: function () { f.stato = "emessa"; salvaFatture(); disegna(); } }));
      if (f.stato === "emessa") az.appendChild(el("button", { class: "azione principale", text: "Segna pagata", onclick: function () { f.stato = "pagata"; f.pagata_il = oggiIso(); salvaFatture(); disegna(); } }));
      az.appendChild(bCopia);
      if (inRitardo(f)) az.appendChild(el("button", { class: "azione", text: "Prepara il sollecito", onclick: function () { MODELLO = "sollecito"; MODELLO_DEST = f.id; ALTRO = "modelli"; disegna(); } }));
      az.appendChild(el("button", { class: "azione", text: "Elimina", onclick: function () { FATTURE.elenco = FATTURE.elenco.filter(function (x) { return x !== f; }); salvaFatture(); disegna(); } }));
      d.appendChild(az);
      v.appendChild(d);
    });
    v.appendChild(nuova);
    if (FATTURE.elenco.length) {
      var righe = ["numero;data;cliente;descrizione;compenso;enpapi_4;bollo;totale;scadenza;stato;pagata_il"];
      FATTURE.elenco.forEach(function (f) { var t = contoFattura(f); righe.push([f.numero + "/" + f.anno, f.data, f.cliente, f.descrizione, t.imponibile, t.enpapi, t.bollo, t.totale, f.scadenza || "", f.stato, f.pagata_il || ""].map(function (x) { return String(x).replace(/;/g, ","); }).join(";")); });
      v.appendChild(el("div", { class: "azioni" }, el("a", { class: "azione", href: "data:text/csv;charset=utf-8," + encodeURIComponent("﻿" + righe.join("\r\n")), download: "fatture-" + anno + ".csv", text: "Scarica per il commercialista" })));
    }
    v.appendChild(el("p", { class: "nota", text: "Il bollo da 2 € vale per le fatture oltre 77,47 €. Nel forfettario conta la data dell'incasso: segna «pagata» quando arriva il bonifico." }));
  }

  var MODELLI = {
    seguito: ["Secondo contatto dopo 10 giorni senza risposta", "Richiesta di informazioni – infermiere libero professionista",
      "Buongiorno,\n\nvi ho scritto il {data} per sapere se la vostra struttura collabora con infermieri in libera professione. Mi permetto di riproporvi la richiesta, nel caso il messaggio non fosse arrivato alla persona giusta.\n\nSe preferite, posso passare di persona o sentirci al telefono: bastano dieci minuti.\n\nCordiali saluti\nMichael Panico\nInfermiere"],
    grazie: ["Risposta a chi è interessato", "Re: collaborazione in libera professione",
      "Buongiorno,\n\nvi ringrazio per la risposta e per le informazioni.\n\nLe condizioni che indicate mi interessano. Per valutare al meglio vi chiedo:\n- il compenso orario per turni diurni, notturni e festivi;\n- quanti turni al mese prevedete e con quanto anticipo vengono concordati;\n- i tempi di pagamento delle fatture;\n- una bozza del contratto o della lettera d'incarico.\n\nSono disponibile per un incontro in struttura.\n\nCordiali saluti\nMichael Panico\nInfermiere"],
    documenti: ["Invio di CV e documenti", "Curriculum e documenti – Michael Panico, infermiere",
      "Buongiorno,\n\ncome d'accordo vi invio in allegato:\n- curriculum;\n- iscrizione all'OPI;\n- polizza di responsabilità civile professionale;\n- giudizio di idoneità alla mansione e certificato vaccinale;\n- attestato BLSD.\n\nResto a disposizione per altri documenti.\n\nCordiali saluti\nMichael Panico\nInfermiere"],
    disponibilita: ["Disponibilità del mese (dai giorni liberi in Agenda)", "Disponibilità di {mese}",
      "Buongiorno,\n\nvi comunico le mie disponibilità per {mese}:\n{giorni}\n\nVi chiedo di confermarmi i turni entro una settimana, così posso organizzare gli altri impegni.\n\nCordiali saluti\nMichael Panico"],
    conferma: ["Conferma dei turni concordati", "Conferma turni",
      "Buongiorno,\n\nconfermo i turni concordati:\n{turni}\n\nPer eventuali variazioni vi chiedo almeno 48 ore di preavviso.\n\nCordiali saluti\nMichael Panico"],
    rifiuto: ["Rifiuto gentile di una proposta", "Re: proposta di collaborazione",
      "Buongiorno,\n\nvi ringrazio per la proposta. In questo momento non riesco ad accettarla perché le condizioni non sono compatibili con i miei impegni.\n\nSe in futuro cambiassero compenso o organizzazione dei turni, sarò lieto di riparlarne.\n\nCordiali saluti\nMichael Panico"],
    tariffa: ["Proposta di adeguamento del compenso", "Compenso per il prossimo anno",
      "Buongiorno,\n\ncollaboro con voi da {data} e vi ringrazio per la fiducia.\n\nDal prossimo mese vi propongo di portare il compenso a [importo] € l'ora ([importo] € per notti e festivi), in linea con le condizioni che applico alle altre strutture. Resto disponibile a parlarne.\n\nCordiali saluti\nMichael Panico"],
    sollecito: ["Sollecito di pagamento di una fattura", "Fattura n. {numero} – sollecito di pagamento",
      "Buongiorno,\n\nda una verifica risulta ancora da saldare la fattura n. {numero} del {data}, di {totale}, scaduta il {scadenza}.\n\nVi chiedo cortesemente di provvedere o di indicarmi la data prevista per il bonifico. Se nel frattempo il pagamento è partito, considerate superato questo messaggio.\n\nCordiali saluti\nMichael Panico"],
    medico: ["Presentazione a un medico di base o a una farmacia", "Infermiere a domicilio a Mezzolombardo e dintorni",
      "Buongiorno,\n\nsono Michael Panico, infermiere libero professionista di Mezzolombardo. Offro prestazioni a domicilio nella Piana Rotaliana: terapie iniettive e infusionali, medicazioni, prelievi, gestione di cateteri e stomie, controlli dei parametri.\n\nSe tra i suoi assistiti qualcuno ne avesse bisogno, può indicare il mio contatto: [telefono]. Passo volentieri a presentarmi di persona.\n\nCordiali saluti\nMichael Panico\nInfermiere"]
  };
  function riempiModello(chiave) {
    var m = MODELLI[chiave], oggetto = m[1], testo = m[2], mese = (MESE_AGENDA || oggiIso().slice(0, 7));
    var nomeMese = MESI_LUNGHI[+mese.slice(5) - 1] + " " + mese.slice(0, 4), valori = { mese: nomeMese, data: "[data]" };
    if (chiave === "disponibilita") {
      var liberi = [], lun = lunedi(mese + "-01");
      while (lun.slice(0, 7) <= mese) { settimana(lun).giorni.forEach(function (x) { if (x.offribile && daOffrire(x.iso, mese, oggiIso(), DATI.dipendente_fino_al, DATI.disponibile_dal)) liberi.push("- " + nomeGiorno(x.iso)); }); lun = piu(lun, 7); }
      valori.giorni = liberi.join("\n") || "- [giorni]";
    }
    if (chiave === "conferma") valori.turni = turniDelMese(mese).filter(function (t) { return t.iso >= oggiIso(); }).map(function (t) { return "- " + nomeGiorno(t.iso) + ", " + TIPI_TURNO[t.tipo][0].toLowerCase() + (t.dove ? " (" + t.dove + ")" : ""); }).join("\n") || "- [turni]";
    if (chiave === "sollecito") {
      var f = FATTURE.elenco.filter(function (x) { return x.id === MODELLO_DEST; })[0] || FATTURE.elenco.filter(inRitardo)[0];
      if (f) valori = { numero: f.numero + "/" + f.anno, data: giorno(f.data), totale: euro2(contoFattura(f).totale), scadenza: giorno(f.scadenza) };
      else valori = { numero: "[numero]", data: "[data]", totale: "[importo]", scadenza: "[scadenza]" };
    }
    function metti(s) { return s.replace(/\{(\w+)\}/g, function (_, k) { return valori[k] !== undefined ? valori[k] : "[" + k + "]"; }); }
    return { oggetto: metti(oggetto), testo: metti(testo) };
  }
  function vistaModelli(v) {
    v.appendChild(el("p", { class: "sotto-titolo", text: "Email già scritte per le situazioni più comuni. Si riempiono da sole con turni, giorni liberi e fatture; le parti tra parentesi quadre le completi tu." }));
    var sel = el("select", { class: "scelto", "aria-label": "Modello" });
    Object.keys(MODELLI).forEach(function (k) { var o = el("option", { value: k, text: MODELLI[k][0] }); if (k === MODELLO) o.selected = true; sel.appendChild(o); });
    sel.addEventListener("change", function () { MODELLO = sel.value; MODELLO_DEST = ""; disegna(); });
    v.appendChild(el("div", { class: "filtri" }, sel));
    var m = riempiModello(MODELLO);
    var oggetto = el("input", { class: "cerca", type: "text", value: m.oggetto, "aria-label": "Oggetto" });
    var testo = el("textarea", { class: "appunto alto", "aria-label": "Testo" });
    testo.value = m.testo;
    v.appendChild(oggetto); v.appendChild(testo);
    var bCopia = el("button", { class: "azione", text: "Copia il testo" });
    bCopia.addEventListener("click", function () { copiaTesto(oggetto.value + "\n\n" + testo.value, bCopia); });
    var apri = el("a", { class: "azione principale", href: "#", text: "Apri in Gmail" });
    apri.addEventListener("click", function () { apri.href = linkGmail("", oggetto.value, testo.value); });
    v.appendChild(el("div", { class: "azioni" }, apri, bCopia));
    v.appendChild(el("p", { class: "nota", text: "L'email parte dal tuo telefono solo quando premi Invia. Il destinatario lo scegli tu in Gmail." }));
  }

  var PASSI_AVVIO = [
    ["Prima di decidere", [["commercialista", "Colloquio con un commercialista che segue infermieri (imposta al 5% o al 15%? clienti legati ad ASDAA?)"], ["personale", "Chiesti al personale ASDAA: periodo di prova, preavviso, ferie e ore"], ["cuscinetto", "Messi da parte almeno 3 mesi di spese"], ["sondaggio", "Sondate le prime strutture (Contatti)"]]],
    ["Uscita da ASDAA", [["dimissioni", "Lettera di dimissioni inviata via PEC"], ["carte", "Ritirati certificato di servizio, idoneità, vaccinazioni, attestati, crediti ECM"]]],
    ["Apertura", [["piva", "Partita IVA aperta (ATECO 86.94.01, regime forfettario)"], ["enpapi", "Iscrizione a ENPAPI entro 60 giorni"], ["pec", "PEC personale attiva e comunicata all'OPI"], ["polizza", "Polizza RC professionale attiva"], ["conto", "Conto corrente dedicato"], ["fatturazione", "Programma di fatturazione elettronica scelto"]]],
    ["Prima del primo turno", [["visita", "Visita dal medico competente e giudizio di idoneità"], ["fascicolo", "Fascicolo dei documenti in PDF sul telefono"], ["cv", "CV completato e aggiornato"], ["contratto", "Primo contratto o lettera d'incarico firmata"]]]
  ];
  var DOCUMENTI = [["blsd", "BLSD"], ["polizza", "Polizza RC professionale"], ["idoneita", "Idoneità alla mansione"], ["opi", "Quota OPI"], ["pec", "PEC"], ["ecm", "Triennio ECM"]];
  function scadenzeDocumenti() {
    var tra60 = piu(oggiIso(), 60);
    return DOCUMENTI.filter(function (d) { var s = AVVIO.documenti[d[0]]; return s && s <= tra60; }).map(function (d) { return { nome: d[1], data: AVVIO.documenti[d[0]], scaduto: AVVIO.documenti[d[0]] < oggiIso() }; });
  }
  function vistaAvvio(v) {
    var totale = 0, fatti = 0;
    PASSI_AVVIO.forEach(function (g) { g[1].forEach(function (p) { totale++; if (AVVIO.fatti[p[0]]) fatti++; }); });
    v.appendChild(el("p", { class: "sotto-titolo", text: "I passi per metterti in proprio, in ordine. " + fatti + " fatti su " + totale + "." }));
    var barra = el("div", { class: "avanzamento" }, el("i", { style: "width:" + Math.round(fatti / totale * 100) + "%" }));
    v.appendChild(barra);
    PASSI_AVVIO.forEach(function (g) {
      v.appendChild(titoloSezione(g[0]));
      g[1].forEach(function (p) {
        var c = el("input", { type: "checkbox" });
        c.checked = !!AVVIO.fatti[p[0]];
        c.addEventListener("change", function () { AVVIO.fatti[p[0]] = c.checked; salvaAvvio(); disegna(); });
        v.appendChild(el("label", { class: "spunta" }, c, el("span", { text: p[1] })));
      });
    });
    v.appendChild(titoloSezione("Scadenze dei documenti", "ti avviso 60 giorni prima"));
    var modulo = el("div", { class: "modulo" });
    DOCUMENTI.forEach(function (d) {
      var i = el("input", { type: "date", value: AVVIO.documenti[d[0]] || "", "aria-label": "Scadenza " + d[1] });
      i.addEventListener("change", function () { if (i.value) AVVIO.documenti[d[0]] = i.value; else delete AVVIO.documenti[d[0]]; salvaAvvio(); });
      modulo.appendChild(el("label", { class: "campo" }, el("span", { text: d[1] }), i));
    });
    v.appendChild(modulo);
    v.appendChild(titoloSezione("Documenti"));
    v.appendChild(el("div", { class: "azioni" },
      el("a", { class: "azione", href: "https://claude.ai/artifact/JvMTBQtkHApFKm9ehS97Ac", target: "_blank", rel: "noopener noreferrer", text: "Guida completa" }),
      el("a", { class: "azione", href: "https://claude.ai/artifact/Bq5zi8sCdBYHCMzx8Fmq4R", target: "_blank", rel: "noopener noreferrer", text: "Il mio CV" })));
    v.appendChild(el("p", { class: "nota", text: "Guida e CV si aprono con il tuo account Claude. Spunte e scadenze restano su questo telefono." }));
  }

  // ---------- vista: altro (strutture, zone, report, dati) ----------
  function testoStruttura(s) {
    return { oggetto: "Disponibilità come infermiere in libera professione (Rif. " + s.rif + ")",
      testo: "Buongiorno,\n\nsono un infermiere iscritto all'OPI e sto valutando collaborazioni in libera professione in Trentino-Alto Adige.\nVi chiedo se avete bisogno, ora o nei prossimi mesi, di infermieri a partita IVA (turni, sostituzioni, prestazioni), e a quali condizioni: impegno orario e compenso orario.\n\nGrazie e cordiali saluti\nMichael Panico" };
  }
  // Le email si preparano nell'app Gmail (googlegmail://); la PEC e il pulsante «Usa Mail» restano su Mail (mailto).
  function linkPosta(indirizzo, posta) { return linkGmail(indirizzo, posta.oggetto, posta.testo); }
  function linkGmail(a, oggetto, testo) {
    var q = [];
    if (a) q.push("to=" + encodeURIComponent(a));
    if (oggetto) q.push("subject=" + encodeURIComponent(oggetto));
    if (testo) q.push("body=" + encodeURIComponent(testo));
    return "googlegmail:///co?" + q.join("&");
  }
  function mailtoDi(gmail) {
    var q = gmail.split("?")[1] || "", to = "";
    q = q.split("&").filter(function (x) { if (x.indexOf("to=") === 0) { to = x.slice(3); return false; } return true; }).join("&");
    return "mailto:" + to + (q ? "?" + q : "");
  }
  function segnaInviata(id) { var m = copia(mio(id)); m.inviata = DATI.oggi || isoDi(new Date()); MIEI[id] = m; salvaMiei(); }
  function bottoniPosta(contenitore, chiave, email, pec, posta, contatto) {
    var inviata = (contatto && contatto.inviata_il) || mio(chiave).inviata;
    if (inviata) { contenitore.appendChild(el("p", { class: "nota", text: "Email di primo contatto già inviata il " + giorno(inviata) + ": non la rimando." })); return; }
    var az = el("div", { class: "azioni" });
    if (email) az.appendChild(el("a", { class: "azione principale", href: linkPosta(email, posta), text: "Prepara l'email in Gmail", onclick: function () { segnaInviata(chiave); } }));
    if (email) az.appendChild(el("a", { class: "azione", href: mailtoDi(linkPosta(email, posta)), text: "Usa Mail", onclick: function () { segnaInviata(chiave); } }));
    if (pec) az.appendChild(el("a", { class: "azione" + (email ? "" : " principale"), href: mailtoDi(linkPosta(pec, posta)), text: "Scrivi alla PEC", onclick: function () { segnaInviata(chiave); } }));
    var b = el("button", { class: "azione", text: "Copia il testo" });
    b.addEventListener("click", function () { copiaTesto(posta.oggetto + "\n\n" + posta.testo, b); });
    az.appendChild(b);
    contenitore.appendChild(az);
    if (pec) contenitore.appendChild(el("p", { class: "nota", text: "Per la PEC: nell'app Mail scegli la tua casella PEC come mittente prima di inviare." }));
  }
  function bloccoRisposte(contenitore, contatto) {
    if (!contatto) return;
    (contatto.risposte || []).forEach(function (r) {
      contenitore.appendChild(titoloSezione("Risposta del " + giorno(r.data)));
      var fatti = [r.compenso, r.turni, r.incontro ? (r.incontro.tipo === "telefonata" ? "telefonata il " : r.incontro.tipo === "visita medica" ? "visita medica il " : "incontro proposto il ") + giorno(r.incontro.data) + (r.incontro.ora ? " alle " + r.incontro.ora : "") : null].filter(Boolean);
      if (fatti.length) contenitore.appendChild(el("p", { class: "avviso", text: "Ho letto: " + fatti.join(", ") + ". Controlla nel testo." }));
      contenitore.appendChild(el("p", { class: "estratto", text: r.testo }));
    });
  }
  function vistaAltro(v) {
    v.appendChild(el("h1", { class: "titolo", text: "Altro" }));
    var barra = el("div", { class: "filtri" });
    [["strutture", "Strutture"], ["fatture", "Fatture"], ["modelli", "Email pronte"], ["avvio", "Avvio"], ["zone", "Zone"], ["report", "Report"], ["dati", "I miei dati"]].forEach(function (x) {
      barra.appendChild(el("button", { class: ALTRO === x[0] ? "pastiglia" : "pastiglia spenta", text: x[1], onclick: function () { ALTRO = x[0]; disegna(); } }));
    });
    v.appendChild(barra);
    var dentro = el("div", { class: "dentro" });
    v.appendChild(dentro);
    if (ALTRO === "zone") return vistaZone(dentro);
    if (ALTRO === "report") return vistaReport(dentro);
    if (ALTRO === "dati") return vistaDati(dentro);
    if (ALTRO === "fatture") return vistaFatture(dentro);
    if (ALTRO === "modelli") return vistaModelli(dentro);
    if (ALTRO === "avvio") return vistaAvvio(dentro);
    var tutte = DATI.strutture || [];
    dentro.appendChild(el("p", { class: "sotto-titolo", text: tutte.length + " strutture che possono cercare infermieri anche senza un annuncio aperto, dalla più vicina." }));
    var cerca = el("input", { class: "cerca", type: "search", placeholder: "Cerca per nome o comune", value: CERCA_STR, "aria-label": "Cerca struttura" });
    var tipi = {};
    tutte.forEach(function (s) { if (s.tipo) tipi[s.tipo] = (tipi[s.tipo] || 0) + 1; });
    var sel = el("select", { "aria-label": "Tipo di struttura", class: TIPO_STR ? "scelto" : "" }, el("option", { value: "", text: "Tutti i tipi" }));
    Object.keys(tipi).sort().forEach(function (t) { var o = el("option", { value: t, text: t + " (" + tipi[t] + ")" }); if (t === TIPO_STR) o.selected = true; sel.appendChild(o); });
    sel.addEventListener("change", function () { TIPO_STR = sel.value; disegna(); });
    dentro.appendChild(cerca);
    dentro.appendChild(el("div", { class: "filtri" }, sel));
    var lista = el("div", {});
    dentro.appendChild(lista);
    function riempi() {
      lista.textContent = "";
      var q = CERCA_STR.toLowerCase();
      var scelte = tutte.filter(function (s) { return (!TIPO_STR || s.tipo === TIPO_STR) && (!q || ((s.nome || "") + " " + (s.comune || "")).toLowerCase().indexOf(q) >= 0); });
      lista.appendChild(el("p", { class: "conta", text: plurale(scelte.length, "struttura", "strutture") + ", " + scelte.filter(function (s) { return s.email || s.pec; }).length + " con email o PEC" }));
      scelte.forEach(function (s) { lista.appendChild(schedaStruttura(s)); });
    }
    cerca.addEventListener("input", function () { CERCA_STR = cerca.value; riempi(); });
    riempi();
    dentro.appendChild(el("p", { class: "nota", text: "Le strutture pubbliche arrivano dall'Indice ufficiale della Pubblica Amministrazione e si aggiornano ogni settimana. Le private sono nel file data/strutture.csv del progetto." }));
  }
  function schedaStruttura(s) {
      var d = el("details", { class: "rep" });
      d.appendChild(el("summary", {}, el("span", { text: s.nome }), el("small", { text: [s.comune, s.minuti !== null ? s.minuti + " min" : null].filter(Boolean).join(", ") })));
      d.appendChild(el("p", { class: "nota", text: [s.tipo, s.note].filter(Boolean).join(". ") }));
      if (s.email || s.pec) bottoniPosta(d, s.chiave, s.email, s.pec, s.lettera || testoStruttura(s), s.contatto);
      var az = el("div", { class: "azioni" });
      if (s.sito) az.appendChild(el("a", { class: "azione", href: linkSicuro(s.sito), target: "_blank", rel: "noopener noreferrer", text: "Apri il sito" }));
      if (!s.email && !s.pec) az.appendChild(el("a", { class: "azione", href: "https://www.google.com/search?q=" + encodeURIComponent(s.nome + " " + (s.comune || "") + " contatti email PEC"), target: "_blank", rel: "noopener noreferrer", text: "Cerca i contatti" }));
      d.appendChild(az);
      bloccoRisposte(d, s.contatto);
      return d;
  }
  function vistaDati(v) {
    v.appendChild(el("p", { class: "sotto-titolo", text: "Stati, appunti, turni, planner, fatture e numeri dei conti vivono solo su questo telefono. Fanne una copia ogni tanto." }));
    var area = el("textarea", { class: "appunto", "aria-label": "Copia dei dati", placeholder: "Per ripristinare, incolla qui la copia e tocca Ripristina" });
    var bCopia = el("button", { class: "azione", text: "Copia i miei dati" });
    bCopia.addEventListener("click", function () { copiaTesto(JSON.stringify({ stati: MIEI, agenda: AGENDA, conti: CONTI_MIEI, fatture: FATTURE, avvio: AVVIO, planner: PLANNER }), bCopia); });
    var bRipristina = el("button", { class: "azione", text: "Ripristina", onclick: function () {
      try {
        var d = JSON.parse(area.value);
        if (d.stati) { MIEI = d.stati; salvaMiei(); }
        if (d.agenda && d.agenda.giorni) { AGENDA = d.agenda; salvaChiave("radar-agenda", AGENDA); }
        if (d.conti) { CONTI_MIEI = d.conti; salvaChiave("radar-conti", CONTI_MIEI); }
        if (d.fatture && d.fatture.elenco) { FATTURE = d.fatture; salvaFatture(); }
        if (d.avvio && d.avvio.fatti) { AVVIO = d.avvio; salvaAvvio(); }
        if (d.planner && d.planner.giorni) { PLANNER = d.planner; salvaPlanner(); }
        area.value = ""; area.placeholder = "Dati ripristinati.";
      } catch (e) { area.value = ""; area.placeholder = "La copia incollata non è valida: copiala di nuovo per intero."; }
    } });
    v.appendChild(el("div", { class: "azioni" }, bCopia, bRipristina));
    v.appendChild(area);
  }

  // ---------- navigazione ----------
  var VISTE = { planner: vistaPlanner, oggi: vistaOggi, contatti: vistaContatti, offerte: vistaOfferte, agenda: vistaAgenda, conti: vistaConti, altro: vistaAltro, scadenze: vistaScadenze, zone: vistaZone, report: vistaReport };
  function disegna() {
    var v = document.getElementById("vista");
    v.textContent = "";
    VISTE[VISTA](v);
  }
  function cambiaVista(nome) {
    VISTA = nome;
    Array.prototype.forEach.call(document.querySelectorAll(".schede button"), function (b) {
      var att = b.getAttribute("data-vista") === (nome === "scadenze" ? "agenda" : nome);
      b.className = att ? "attiva" : "";
      if (att) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    });
    disegna(); window.scrollTo(0, 0);
  }
  Array.prototype.forEach.call(document.querySelectorAll(".schede button"), function (b) {
    b.addEventListener("click", function () { if (b.getAttribute("data-vista") === "offerte" && VISTA !== "offerte") FILTRI.zona = ""; cambiaVista(b.getAttribute("data-vista")); });
  });

  // ---------- tema ----------
  var preferenzaTema = window.matchMedia("(prefers-color-scheme: dark)");
  var tema = leggiChiave("radar-tema", null);
  var bottoneTema = document.getElementById("tema");
  function applicaTema() {
    var scuro = tema ? tema === "scuro" : preferenzaTema.matches;
    document.documentElement.dataset.tema = scuro ? "scuro" : "chiaro";
    bottoneTema.setAttribute("aria-pressed", String(scuro));
    document.querySelector('meta[name="theme-color"]').content = scuro ? "#101b1a" : "#f0f5f3";
  }
  bottoneTema.addEventListener("click", function () {
    tema = document.documentElement.dataset.tema === "scuro" ? "chiaro" : "scuro";
    salvaChiave("radar-tema", tema);
    applicaTema();
  });
  preferenzaTema.addEventListener("change", applicaTema);
  applicaTema();

  // ---------- avvio ----------
  function mostraDati(d) {
    DATI = d;
    chiudiPerOra(d.offerte, new Date());
    var s = document.getElementById("aggiornato");
    var vecchi = d.oggi && (Date.now() - Date.parse(d.oggi)) / 86400000 > 2.2;
    s.textContent = vecchi ? "Dati del " + giornoBreve(d.oggi) + ": riapri l'app con la rete attiva" : "Aggiornato il " + d.generato;
    s.className = "stato-dati" + (vecchi ? " vecchi" : "");
    var m = /^#o=([0-9a-f]+)$/.exec(location.hash);
    if (/^#(contatti|offerte|agenda|conti|altro|scadenze|planner)$/.test(location.hash)) cambiaVista(location.hash.slice(1)); else disegna();
    if (m) apriScheda(m[1]);
  }
  fetch("dati.json", { cache: "no-store" })
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(mostraDati)
    .catch(function () {
      document.getElementById("aggiornato").textContent = "Dati non disponibili";
      var v = document.getElementById("vista");
      v.textContent = "";
      v.appendChild(el("p", { class: "vuoto", text: "Non riesco a caricare i dati. Apri l'app una volta con la connessione attiva; se chiede l'accesso, inserisci la tua email." }));
    });

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () { navigator.serviceWorker.register("sw.js").catch(function () {}); });
  }
})();
