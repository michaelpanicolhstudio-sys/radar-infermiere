"""Prove offline: nessuna connessione, pagine finte.  Avvio:  python tests/prova.py"""
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import yaml

from radar import estrai, invio, motore, punteggio, uscite

OGGI = date(2026, 11, 12)
RADICE = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((RADICE / "config.yaml").read_text(encoding="utf-8"))
COMUNI = estrai.carica_comuni(RADICE / "data" / "comuni.csv")
INF = CFG["parole"]["infermiere"]
errori = []


def verifica(nome, ottenuto, atteso):
    ok = ottenuto == atteso
    print(("  ok  " if ok else "  NO  ") + nome + ("" if ok else f"\n        ottenuto: {ottenuto!r}\n        atteso:   {atteso!r}"))
    if not ok:
        errori.append(nome)


def campi(titolo, testo):
    return estrai.estrai_campi(titolo, testo, COMUNI, OGGI, INF)


# ------------------------------------------------------------------ estrazione
print("Estrazione dei campi")
c = campi("A.P.S.P. C. Vannetti – Rovereto – Selezione per liberi professionisti",
          "L'APSP indice un avviso pubblico di selezione per il conferimento di incarichi libero-professionali "
          "di infermiere. Scadenza originaria 06/11/2026, PROROGATA al 27 novembre 2026 ore 12:00. "
          "Compenso orario lordo omnicomprensivo di € 40,00. Turni anche notturni e festivi.")
verifica("contratto P.IVA", c["contratto"], "P.IVA / libera professione")
verifica("scadenza prorogata", c["scadenza"], "2026-11-27")
verifica("compenso orario", (c["compenso"], c["euro_ora"]), ("40 €/h", 40.0))
verifica("zona dal titolo", (c["zona"], c["minuti"]), ("Rovereto", 40))
verifica("datore dal titolo", c["datore"], "A.P.S.P. C. Vannetti")
verifica("turni", c["turni"], "notti, weekend/festivi")
verifica("tipo di struttura", c["struttura"], "RSA o casa di riposo")

c = campi("Freiberufliche Tätigkeit in der Pflege",
          "Wir suchen Krankenpfleger für Nachtdienste und Wochenenden in Sterzing und Wiesen. Die Arbeit ist "
          "abwechslungsreich und wir bieten ein gutes Team mit flexiblen Zeiten. Zweisprachigkeit erwünscht. 35 Euro pro Stunde.")
verifica("tedesco: contratto", c["contratto"], "P.IVA / libera professione")
verifica("tedesco: zona con nome tedesco", c["zona"], "Vipiteno")
verifica("tedesco: compenso", c["euro_ora"], 35.0)
verifica("tedesco: bilinguismo citato e lingua riconosciuta", (c["cita_tedesco"], c["in_tedesco"]), (True, True))

c = campi("Concorso pubblico per infermieri", "Bando di concorso per 10 posti a tempo indeterminato. Domande entro il 13/11/2026. Stipendio 1.900 € netti al mese.")
verifica("concorso", c["contratto"], "Concorso / graduatoria")
verifica("scadenza 'entro il'", c["scadenza"], "2026-11-13")
verifica("compenso mensile senza €/h", (c["compenso"], c["euro_ora"]), ("1.900 € netti al mese", None))
verifica("zona non trovata resta vuota", c["zona"], None)

c = campi("Cercasi infermiere", "Cerchiamo un infermiere.")
verifica("niente inventato", (c["contratto"], c["compenso"], c["scadenza"], c["turni"], c["zona"]), (None,) * 5)
verifica("'ora' non è un compenso", estrai.estrai_compenso("Per ora servono 2 infermieri, 36 ore a settimana")[1], None)
verifica("compenso: 'pari a € 40,00' dopo 'compenso orario'", estrai.estrai_compenso("compenso orario lordo omnicomprensivo pari a € 40,00 per l'attività")[1], 40.0)
verifica("compenso: tariffa oraria in lettere", estrai.estrai_compenso("tariffa oraria di Euro 30,00 (trenta/00)")[1], 30.0)
verifica("compenso: a turno resta testo", estrai.estrai_compenso("€ 180,00 lordi a turno notturno"), ("€ 180,00 lordi a turno", None))
verifica("scadenza: ora prima della data", str(estrai.estrai_scadenza("Le domande devono pervenire entro le ore 12.00 del 27/11/2026.", OGGI)), "2026-11-27")

print("Falsi segnali da evitare")
verifica("la partita IVA dell'ente non è un contratto",
         estrai.estrai_contratto("Posto a tempo indeterminato. Fondazione X, via Mendola 21. Codice IPA: UFMPXZ Partita IVA 00123456789 – C.F. e P.IVA: 00123456789"),
         "Dipendente a tempo indeterminato")
verifica("'collaborazione' generica non è un contratto", estrai.estrai_contratto("Cerchiamo persone con spirito di collaborazione con l'équipe."), None)
verifica("contratto di collaborazione", estrai.estrai_contratto("È previsto un contratto di collaborazione."), "Collaborazione")
verifica("ruolo: coordinatore nel testo", estrai.ruolo_diverso("Cooperativa Stella Montis – ricerca di personale", "Cerchiamo un/una Coordinatore/Coordinatrice Infermieristico/a per la nostra RSA."), True)
verifica("ruolo: infermiere che lavora col coordinatore", estrai.ruolo_diverso("Cercasi infermiere", "L'infermiere lavora in collaborazione con il coordinatore infermieristico."), False)
verifica("ruolo: comando di dipendenti pubblici", estrai.ruolo_diverso("INPS – Ricerca infermiere/a", "La sede cerca un infermiere in forza presso la ASL (Dipendente Pubblico) in comando ai termini dell'art. 30."), True)
verifica("fuori regione", (estrai.fuori_regione("Infermiere a Caorle", CFG["parole"]["fuori_regione"]), estrai.fuori_regione("Infermiere a Cles", CFG["parole"]["fuori_regione"])), (True, False))

print("Comuni")
def zona(titolo, testo=""):
    c = estrai.trova_comune(titolo, testo, COMUNI)
    return c["nome"] if c else None
verifica("nome ambiguo ignorato", zona("Infermiere", "Selezione chiusa. Chiusa la graduatoria."), None)
verifica("'Fondo' non batte LACES", zona("Fondo Ospedale della S.S. Trinità RESIDENZA PER ANZIANI ANNENBERG LACES", "Fondo Ospedale, via Centrale 57, 39021 Laces. Fondo Ospedale."), "Laces")
verifica("nome ambiguo con provincia", zona("Casa di cura Eremo – Arco TN"), "Arco")
verifica("comune piccolo", zona("A.P.S.P. Padre Odone Nicolini – Pieve di Bono – Prezzo TN"), "Pieve di Bono-Prezzo")
verifica("comune dal testo", zona("APSP Suor Agnese – Concorso", "APSP “SUOR AGNESE” – Castello Tesino TN. Bando di concorso."), "Castello Tesino")

print("Punteggio")
a = {"contratto": "P.IVA / libera professione", "euro_ora": 40.0, "minuti": 15, "segnali_turni": {"dodici": True, "notti": True, "weekend": True}, "affidabilita": "ufficiale"}
verifica("massimo = 100", punteggio.calcola(a, CFG)[0], 100)
a = {"contratto": "Dipendente a tempo determinato", "euro_ora": None, "minuti": 120, "segnali_turni": {}, "affidabilita": "aggregatore"}
verifica("dipendente lontano = basso", punteggio.calcola(a, CFG)[0], 5 + 5 + 0 + 5 + 3)

# ------------------------------------------------------------------ pagine, feed, PDF
print("Pagine, feed e PDF")
feed = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><entry>
<title type="html">&lt;b&gt;Infermiere&lt;/b&gt; partita IVA Trento</title>
<link href="https://www.google.com/url?rct=j&amp;sa=t&amp;url=https://esempio.it/annuncio-1&amp;ct=ga"/>
<published>2026-11-11T08:00:00Z</published><content type="html">Cercasi infermiere a Trento con P.IVA</content></entry></feed>"""
v = estrai.leggi_feed(feed)
verifica("feed Google Alerts", (v[0]["url"], v[0]["titolo"], str(v[0]["pubblicato"])), ("https://esempio.it/annuncio-1", "Infermiere partita IVA Trento", "2026-11-11"))
# 16/11: i 3 Google Alerts danno 0 voci da 26 giorni senza errori. Una pagina web ben formata
# (consenso, accesso) letta come «feed vuoto» non deve sembrare un feed senza novità.
verifica("feed: un feed vuoto è un feed", estrai.info_feed('<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Google Alert - infermiere</title></feed>'),
         ("feed", "Google Alert - infermiere"))
verifica("feed: una pagina web non è un feed", estrai.info_feed("<html><head><title>Accedi</title></head><body></body></html>")[0], "html")

ELENCO = """<html><body><nav><a href="/chi-siamo/">Chi siamo e contatti dell'ente</a></nav><main>
<a href="/segreteria/">Torna alla pagina precedente Segreteria</a>
<a href="/apsp-vannetti-lp/">A.P.S.P. C. Vannetti – Rovereto – Selezione per liberi professionisti 16 ottobre 2026 – A.P.S.P. Clementino Vannetti</a>
<a href="/casa-cura-eremo/">Casa di cura Eremo – Arco TN – ricerca personale</a>
<a href="/stella-montis/">Cooperativa Sociale Stella Montis – ricerca di personale</a>
<a href="/bando.pdf">Bando di concorso per infermieri in formato PDF</a>
<a href="/privacy/">Informativa sulla privacy del sito</a></main></body></html>"""
l = estrai.link_da_elenco(ELENCO, "https://ente.it/segreteria/annunci-di-lavoro/", CFG["parole"]["link"], tutti=True)
verifica("link dell'elenco: niente menu, privacy e 'torna indietro'", [x["url"].rsplit("/", 2)[-2] if x["url"].endswith("/") else x["url"].rsplit("/", 1)[-1] for x in l],
         ["apsp-vannetti-lp", "casa-cura-eremo", "stella-montis", "bando.pdf"])
verifica("titolo senza data e riassunto", l[0]["titolo"], "A.P.S.P. C. Vannetti – Rovereto – Selezione per liberi professionisti")

PAGINA = """<html><head><meta property="article:published_time" content="2026-10-16T09:00:00+02:00"></head><body>
<header>Ordine delle professioni infermieristiche</header><article><h1>A.P.S.P. C. Vannetti</h1>
<div class="fusion-meta-info">admin 2026-10-16 | JOB</div>
<p>Avviso pubblico per incarichi di infermiere. L'avviso è in calce alla pagina. Scrivere a personale@apsp-prova.it oppure a mario.rossi@gmail.com.</p>
<a href="/files/Avviso_LP_infermieri.pdf">Avviso</a> <a href="/files/Domanda_ammissione.pdf">Domanda</a>
<div class="fusion-sharing-box">Share This Story, Choose Your Platform! Facebook X Reddit</div>
<div class="related-posts">Altri annunci: OSS a Trento</div></article><footer>Ordine di Trento, P.IVA 01234567890</footer></body></html>"""
p = estrai.leggi_pagina(PAGINA, "https://ente.it/apsp-vannetti-lp/")
verifica("pagina: senza condivisione, autore e annunci simili", ("Share" in p["testo"], "admin" in p["testo"], "OSS" in p["testo"], "incarichi di infermiere" in p["testo"]), (False, False, False, True))
verifica("pagina: PDF dell'avviso sì, modulo di domanda no", [x["url"] for x in p["pdf"]], ["https://ente.it/files/Avviso_LP_infermieri.pdf"])
verifica("pagina: data di pubblicazione", str(p["pubblicato"]), "2026-10-16")
verifica("email: solo quella della struttura", estrai.trova_email(p["testo"] + " info@opi.tn.it apsp@pec.it", motore.DOMINI_BACHECA), {"email": "personale@apsp-prova.it", "pec": "apsp@pec.it"})

# suedtirolerjobs (Schloss Moos, giro del 16/11): l'annuncio è caricato in modo dinamico e nel testo restavano
# solo i «Ähnliche Jobs» di altri datori (Caritas Leifers, St. Josef Lana, Pegasus Bozen), finiti nell'estratto.
PAGINA_SJ = """<html><body><div class="content"><h1>Freiberufliche Tätigkeit in der Pflege</h1>
<p>Sozialgenossenschaft Zum Heiligen Vinzenz Wiesen, Pfitsch Vollzeit Teilzeit Freelancer Projektarbeit 18.10.2026
Sozialgenossenschaft Zum Heiligen Vinzenz Traustonstr. 190, 39049 Wiesen-Pfitsch Personalabteilung +39 0472 765179</p>
<p>Zum Arbeitgeber Profil</p><h2>Ähnliche Jobs</h2>
<p>Sozialbetreuer*in Vollzeit / Teilzeit Lana Pflegehelfer/in (Vollzeit) Leifers Caritas Krankenpfleger*in Lana ST. JOSEF
Freiberufler / Freelancer (m/w) Bozen, südtirolweit PEGASUS</p></div></body></html>"""
p_sj = estrai.leggi_pagina(PAGINA_SJ, "https://www.suedtirolerjobs.it/jobs/x,1", intera_se_vuota=True)
verifica("pagina: gli annunci simili di altri datori non entrano nel testo",
         ("Leifers" in p_sj["testo"], "PEGASUS" in p_sj["testo"], "Wiesen-Pfitsch" in p_sj["testo"]), (False, False, True))
verifica("pagina: un «annunci simili» in apertura non svuota il testo",
         "Krankenpfleger" in estrai.taglia_correlati("Annunci simili qui sotto. Cerchiamo Krankenpfleger in Lana. " * 3), True)

PDF = (RADICE / "tests" / "avviso_prova.pdf").read_bytes()
testo_pdf = estrai.testo_pdf(PDF)
verifica("PDF: testo letto", ("INCARICHI LIBERO PROFESSIONALI" in testo_pdf, "40,00" in testo_pdf), (True, True))
verifica("PDF rovinato non blocca", estrai.testo_pdf(b"%PDF-1.4 rotto"), "")

verifica("datore: taglia 'cerca…'", estrai.estrai_datore("Fondazione Pitsch cerca infermieri/e"), "Fondazione Pitsch")
verifica("datore: titolo generico = nessuno", estrai.estrai_datore("Avviso – Collegio tecnico – Dirigenza"), None)

# ------------------------------------------------------------------ giro completo
print("Giro completo su più giorni (rete finta)")


class ReteFinta:
    def __init__(self, pagine):
        self.pagine, self.richieste, self.aperte = pagine, 0, []

    def get(self, url, robots=True):
        self.richieste += 1
        self.aperte.append(url)
        if url.endswith(".pdf"):
            return None, "è un PDF"
        return (self.pagine[url], None) if url in self.pagine else (None, "risposta HTTP 404")

    def get_pdf(self, url, massimo_mb=8, robots=True):
        self.richieste += 1
        self.aperte.append(url)
        return (self.pagine[url], None) if url in self.pagine else (None, "risposta HTTP 404")


def art(t, corpo, data="2026-10-16"):
    return (f'<html><head><title>x</title><meta property="article:published_time" content="{data}T09:00:00+02:00"></head>'
            f"<body><article><h1>{t}</h1><p>{corpo}</p></article><footer>Ordine di Trento – P.IVA 01234567890</footer></body></html>")


RIEMP = " Requisiti: laurea in infermieristica e iscrizione all'albo. " * 4
BASE = "https://ente.it/segreteria/annunci-di-lavoro/"
pagine = {
    BASE: ELENCO,
    "https://ente.it/apsp-vannetti-lp/": art("A.P.S.P. C. Vannetti", "Avviso pubblico di selezione per infermieri: i dettagli sono nell'avviso allegato. "
                                             '<a href="/files/Avviso_LP_infermieri.pdf">Avviso</a>' + RIEMP),
    "https://ente.it/files/Avviso_LP_infermieri.pdf": PDF,
    "https://ente.it/casa-cura-eremo/": art("Casa di cura Eremo – Arco", "Cerchiamo personale infermieristico a tempo indeterminato, CCNL AIOP. Arco (TN)." + RIEMP),
    "https://ente.it/stella-montis/": art("Stella Montis", "Cerchiamo un/una Coordinatore/Coordinatrice Infermieristico/a per la nostra struttura." + RIEMP),
    "https://ente.it/bando.pdf": PDF,
    "https://clinica.it/lavora/": art("Lavora con noi", "Infermiere/a per assunzione o libera professione, turni da 12 ore." + RIEMP, data="2019-07-17"),
    "https://feed.it/a": feed,
}
cfg = dict(CFG)
cfg["fonti"] = [
    {"nome": "Ente", "tipo": "elenco", "url": BASE, "affidabilita": "ufficiale", "tutti_i_link": True},
    {"nome": "Clinica", "tipo": "pagina", "url": "https://clinica.it/lavora/", "affidabilita": "struttura", "datore": "Clinica X", "zona": "Merano"},
    {"nome": "Rotta", "tipo": "pagina", "url": "https://rotta.it/", "affidabilita": "struttura"},
    {"nome": "Avvisi vuoti", "tipo": "elenco", "url": "https://vuota.it/avvisi/", "affidabilita": "ufficiale", "puo_essere_vuota": True},
]
pagine["https://vuota.it/avvisi/"] = "<html><body><main><p>Nessun avviso in pubblicazione</p></main></body></html>"
cfg["feed_google_alerts"] = ["https://feed.it/a"]
cfg["esplora"] = ["https://clinica.it/lavora/"]
tmp = Path(tempfile.mkdtemp())
motore.FILE_ANNUNCI, motore.FILE_FONTI, motore.CARTELLA_REPORT = tmp / "annunci.json", tmp / "fonti.json", tmp / "report"
motore.FILE_DIAGNOSTICA = tmp / "diagnostica.json"
muto = lambda *_: None

rete1 = ReteFinta(pagine)
r1 = motore.giro(cfg, rete1, OGGI, registra=muto)
mem = motore.leggi_json(motore.FILE_ANNUNCI, {})
per_url = {a["url"].rstrip("/").rsplit("/", 1)[-1]: a for a in mem.values()}
verifica("giorno 1: annunci nuovi (coordinatore scartato)", sorted(per_url), ["annuncio-1", "apsp-vannetti-lp", "bando.pdf", "casa-cura-eremo", "lavora"])
lp = per_url["apsp-vannetti-lp"]
verifica("dati presi dal PDF allegato", (lp["contratto"], lp["euro_ora"], lp["scadenza"], lp["email"]),
         ("P.IVA / libera professione", 40.0, "2026-11-27", "personale@apsp-prova.it"))
verifica("avviso sul PDF", lp["avvisi"][0][:16], "Dal PDF allegato")
verifica("link a un PDF letto direttamente", (per_url["bando.pdf"]["euro_ora"], per_url["bando.pdf"]["zona"]), (40.0, "Rovereto"))
verifica("pagina fissa: la data della pagina non conta", per_url["lavora"]["pubblicato"], None)
verifica("giorno 1: primo in classifica", r1["top5"][0]["datore"], "A.P.S.P. C. Vannetti")
verifica("giorno 1: solo la fonte rotta è segnalata (l'elenco vuoto previsto no)", r1["problemi"], ["Rotta: risposta HTTP 404"])
diag = motore.leggi_json(motore.FILE_DIAGNOSTICA, {})
verifica("diagnostica: scarti con motivo e indirizzo", diag["fonti"]["Ente"]["scartati"], [["Cooperativa Sociale Stella Montis – ricerca di personale", "ruolo diverso (coordinamento, direzione o comando)", "https://ente.it/stella-montis/"]])
verifica("diagnostica: esplorazione", diag["esplora"][0]["url"], "https://clinica.it/lavora/")

# Giorno 2: elenco in manutenzione, niente deve sparire; il PDF non si riscarica; lo scarto non si riapre.
pagine2 = dict(pagine)
pagine2[BASE] = "<html><body><main><p>Sito in manutenzione</p></main></body></html>"
r2 = motore.giro(cfg, ReteFinta(pagine2), date(2026, 11, 13), registra=muto)
verifica("giorno 2: niente di nuovo", len(r2["nuovi"]), 0)
verifica("giorno 2: struttura cambiata segnalata", any("cambiato struttura" in x for x in r2["problemi"]), True)
# 27/11 sera: OPI Bolzano a zero link per due giri, ma la diagnostica non diceva che cosa era arrivato.
_pag2 = motore.leggi_json(motore.FILE_DIAGNOSTICA, {})["fonti"]["Ente"]["pagine"][0]
verifica("diagnostica: elenco senza link dice cosa è arrivato", (_pag2["caratteri"] > 0, _pag2["titolo"], _pag2["inizio"]),
         (True, None, "Sito in manutenzione"))
verifica("giorno 2: nessun annuncio dato per sparito", [a.get("sparito_dal") for a in motore.leggi_json(motore.FILE_ANNUNCI, {}).values()], [None] * 5)

pagine3 = dict(pagine)
pagine3["https://ente.it/casa-cura-eremo/"] = pagine["https://ente.it/casa-cura-eremo/"].replace("Arco (TN).", "Arco (TN). Candidature entro il 18/11/2026.")
rete3 = ReteFinta(pagine3)
r3 = motore.giro(cfg, rete3, date(2026, 11, 14), registra=muto)
verifica("giorno 3: annuncio aggiornato", [x["cambi"] for x in r3["aggiornati"]], [["scadenza: n.d. → 2026-11-18"]])
verifica("giorno 3: scadenza vicina", [x["scadenza"] for x in r3["scadenze7"]], ["2026-11-18"])
verifica("giorno 3: PDF già letto non riscaricato, pagina scartata non riaperta",
         ("https://ente.it/files/Avviso_LP_infermieri.pdf" in rete3.aperte, "https://ente.it/stella-montis/" in rete3.aperte), (False, False))

ogg, testo, pag = uscite.componi_email(r3, "https://app.esempio")
verifica("oggetto email", ogg, "Radar 14/11: 1 annuncio aggiornato, 1 scadenza vicina")
verifica("email: link diretto all'app", "https://app.esempio/#o=" in pag, True)

# Stesso giorno, secondo giro: l'archivio somma le novità invece di sovrascriverle.
pagine3b = dict(pagine3)
pagine3b[BASE] = ELENCO.replace("</main>", '<a href="/nuovo-rsa/">RSA di Cles cerca infermieri liberi professionisti</a></main>')
pagine3b["https://ente.it/nuovo-rsa/"] = art("RSA di Cles", "Cerchiamo infermieri in libera professione per turni notturni a Cles (TN)." + RIEMP, data="2026-11-14")
r3b = motore.giro(cfg, ReteFinta(pagine3b), date(2026, 11, 14), registra=muto)
archivio = motore.leggi_json(motore.CARTELLA_REPORT / "2026-11-14.json", {})
verifica("secondo giro del giorno: novità del giro e archivio del giorno", (len(r3b["nuovi"]), len(archivio["aggiornati"]), archivio["giri"]), (1, 1, 2))

cfg5 = dict(cfg)
cfg5["fonti"] = [f for f in cfg["fonti"] if f["nome"] != "Rotta"]
r5 = motore.giro(cfg5, ReteFinta(pagine3b), date(2026, 11, 19), registra=muto)
ogg, testo, _ = uscite.componi_email(r5, None)
verifica("niente di nuovo = una riga", (ogg, "\n" in testo), ("Radar 19/11: niente di nuovo", False))

_fa = {"nome": "Google Alerts 9", "tipo": "rss", "url": "https://www.google.com/alerts/feeds/1/2", "affidabilita": "aggregatore", "solo_regione": True}
_es = motore.raccogli_fonte(_fa, ReteFinta({_fa["url"]: "<html><head><title>Prima di continuare</title></head><body></body></html>"}), CFG, COMUNI, OGGI, {}, {})
verifica("feed: una pagina web al posto del feed è un errore da segnalare", "pagina web" in (_es["errore"] or ""), True)

# Giro del 16/11: Google Alerts 4 ha portato due articoli di cronaca («infermiere aggredito al Santa Chiara»)
# finiti tra le «novità» dell'email come se fossero offerte di lavoro.
_n1 = motore._costruisci({"titolo": "Afferra per i polsi un infermiere , poi lo spintona: ancora violenza al pronto soccorso - TrentoToday",
                          "url": "https://www.trentotoday.it/cronaca/infermiere-aggredito-polsi-ospedale-santa-chiara-trento.html",
                          "sommario": "Afferra per i polsi un infermiere, poi lo spintona: ancora violenza al pronto soccorso a Trento"},
                         "Pochi giorni prima si era verificato un episodio simile all'ospedale Santa Chiara di Trento. Uil Fp: non è accettabile.",
                         None, _fa, CFG, COMUNI, OGGI, [])
_n2 = motore._costruisci({"titolo": "Trento , infermiere aggredito al Santa Chiara: la Uil chiede più sicurezza - L'Adige",
                          "url": "https://www.ladige.it/territori/trento/trento-infermiere-aggredito-al-santa-chiara-la-uil-chiede-piu-sicurezza-oe6h45bk"},
                         "La denuncia. Momenti di tensione sabato sera nel reparto di emergenza dell'ospedale di Trento.",
                         None, _fa, CFG, COMUNI, OGGI, [])
verifica("feed: un articolo di cronaca non è un'offerta", (_n1[0], _n1[1], _n2[0], _n2[1]),
         (None, "notizia, non un'offerta di lavoro", None, "notizia, non un'offerta di lavoro"))
_o1 = motore._costruisci({"titolo": "Infermieri RSA zona Rovereto", "url": "https://it.indeed.com/viewjob?jk=9",
                          "sommario": "ParaMedica cerca infermieri con partita IVA per RSA a Rovereto"},
                         "", None, _fa, CFG, COMUNI, OGGI, [])
_o2 = motore._costruisci({"titolo": "Trento, l'ospedale cerca infermieri: aperto il bando", "url": "https://www.ladige.it/territori/trento/bando-infermieri-1"},
                         "Il bando per infermieri a tempo determinato scade il 30 novembre 2026.", None, _fa, CFG, COMUNI, OGGI, [])
verifica("feed: offerte vere (anche su un giornale) restano", (_o1[0] is not None, _o2[0] is not None), (True, True))

# Giro dell'08/12: Google Alerts 16 ha portato «Napoli Est piange Gennaro Muscetti: una vita dedicata alle lotte
# sociali» (napolitan.it, un necrologio di un infermiere di Napoli) come novità, con zona «Arco» presa dal testo.
_m1 = motore._costruisci({"titolo": "Napoli Est piange Gennaro Muscetti: una vita dedicata alle lotte sociali",
                          "url": "https://napolitan.it/2026/12/07/168318/gennaro-muscetti-morto-napoli-est-lotte-sociali/"},
                         "Infermiere nella sanità pubblica, era diventato un punto di riferimento. I funerali laici si terranno oggi. "
                         "Arco Felice, incidente in via Arco Felice Vecchia. Arco Felice, nuovi lavori.",
                         None, _fa, CFG, COMUNI, OGGI, [])
verifica("feed: un necrologio non è un'offerta", (_m1[0], _m1[1]), (None, "notizia, non un'offerta di lavoro"))
verifica("notizie di lutto dal titolo",
         [estrai.e_notizia(t, "https://x.it/a") for t in (
             "Addio a Mario Rossi, infermiere di Cles", "Lutto a Rovereto: è scomparso l'infermiere Luca",
             "Trento piange la sua infermiera", "APSP di Arco cerca infermieri")],
         [True, True, True, False])
# Giro del 16/12: Google Alerts 5 ha portato «Schianto in moto, muore l' infermiere 27enne Riccardo Fabricci» (Trieste)
# come novità: «muore» e «schianto» non erano parole da notizia, e la pagina nominava il Trentino nei menu.
_m4 = motore._costruisci({"titolo": "Schianto in moto, muore l' infermiere 27enne Riccardo Fabricci. I colleghi tentano di salvarlo",
                          "url": "https://www.nordest24.it/trieste-riccardo-fabricci-infermiere-morto-incidente-moto-via-carnaro",
                          "sommario": "Incidente mortale a Trieste. Riccardo Fabricci, infermiere di 27 anni, perde la vita dopo lo schianto in moto in via Carnaro."},
                         "Friuli Venezia Giulia Veneto Trentino Alto Adige. Incidente mortale a Trieste. Riccardo Fabricci, infermiere "
                         "di 27 anni, lavorava di notte in ospedale.", None, _fa, CFG, COMUNI, OGGI, [])
verifica("feed: la morte di un infermiere in un incidente non è un'offerta", (_m4[0], _m4[1]), (None, "notizia, non un'offerta di lavoro"))
verifica("notizie di morte e incidenti dal titolo",
         [estrai.e_notizia(t, "https://x.it/a") for t in (
             "Muore infermiera di 40 anni travolta da un'auto", "Schianto sulla statale, ferito un infermiere",
             "Infermiere perde la vita in montagna", "Tragedia a Bolzano: infermiere trovato senza vita",
             "Infermieri per RSA, turni di notte: si muore dalla voglia di lavorare? Candidatura aperta",
             "Infermiere a Mori, ambulatorio diurno")],
         [True, True, True, True, False, False])
_mem2 = {"f": {"id": "f", "titolo": "Schianto in moto, muore l' infermiere 27enne Riccardo Fabricci. I colleghi tentano di salvarlo",
               "url": "https://www.nordest24.it/trieste-riccardo-fabricci-infermiere-morto-incidente-moto-via-carnaro",
               "tipo_fonte": "rss", "fonte": "Google Alerts 5", "estratto": "Incidente mortale a Trieste.",
               "ultimo_visto": "2026-11-12", "primo_visto": "2026-11-12", "scadenza": None}}
motore.aggiorna_memoria(_mem2, [], set(), set(), set(), OGGI, CFG)
verifica("memoria: la notizia dell'incidente già salvata viene tolta", "f" in _mem2, False)
_m2 =motore._costruisci({"titolo": "Infermiere a Napoli, turni in RSA", "url": "https://x.it/annuncio-9"},
                         "Cerchiamo infermiere. Sede vicino ad Arco Felice. Arco Felice è servita dai mezzi.",
                         None, _fa, CFG, COMUNI, OGGI, [])
_m3 = motore._costruisci({"titolo": "Infermieri tra Verona e Rovereto", "url": "https://x.it/annuncio-10"},
                         "Cerchiamo infermiere con partita IVA.", None, _fa, CFG, COMUNI, OGGI, [])
verifica("città fuori regione nel titolo vince su un comune trovato solo nel testo",
         (_m2[0], _m2[1], _m3[0] is not None and _m3[0]["zona"]), (None, "fuori regione", "Rovereto"))
# Giro del 18/11: un articolo di Nurse Times sulla sanità privata (sindacati, Parlamento) era una «novità» P.IVA.
_n3 = motore._costruisci({"titolo": "Sanità privata: 10 giorni per aprire il tavolo. E in Parlamento spunta il rinnovo automatico ...",
                          "url": "https://nursetimes.org/sanita-privata-10-giorni-per-aprire-il-tavolo-e-in-parlamento-spunta-il-rinnovo-automatico-degli-accreditamenti",
                          "sommario": "Fp Cgil, Cisl Fp e Uil Fp hanno diffidato Aiop: assunzioni e contratto degli infermieri delle RSA, anche in partita IVA"},
                         "Infermieri NT News Politica & Sindacato Sanità privata: 10 giorni per aprire il tavolo. Fp Cgil, Cisl Fp e Uil Fp hanno diffidato Aiop… 500 euro al mese, notti, Bolzano",
                         None, _fa, CFG, COMUNI, OGGI, [])
verifica("feed: notizia sindacale o politica non è un'offerta", (_n3[0], _n3[1]), (None, "notizia, non un'offerta di lavoro"))
verifica("feed: altre notizie Nurse Times del 18/11 (lettera al direttore, ricorso per mobbing)",
         (estrai.e_notizia("Il Contratto Aris Rsa è fermo al 2012, il diritto del lavoro no - Nurse Times",
                           "https://nursetimes.org/il-contratto-aris-rsa-e-fermo-al-2012-il-diritto-del-lavoro-no", ""),
          estrai.e_notizia("Bolzano , infermiere in prova licenziato per inedeguatezza: respinto il ricorso per mobbing",
                           "https://nursetimes.org/bolzano-infermiere-in-prova-licenziato", "assunto come infermiere"),
          estrai.e_notizia("Contratto RSA: cosa cambia", "https://nursetimes.org/x", "",
                           "Il Direttore Infermieri NT News Profilo professionale Egregio direttore, giorni fa…")),
         (True, True, True))
verifica("feed: titolo con offerta vince anche se il testo cita i sindacati",
         estrai.e_notizia("APSP di Mori cerca infermieri", "https://x.it/a", "Fp Cgil soddisfatta"), False)
_mem = {"n": {"id": "n", "titolo": "Trento , infermiere aggredito al Santa Chiara: la Uil chiede più sicurezza - L'Adige",
              "url": "https://www.ladige.it/territori/trento/x", "tipo_fonte": "rss", "fonte": "Google Alerts 4",
              "estratto": "", "ultimo_visto": "2026-11-12", "primo_visto": "2026-11-12", "scadenza": None}}
motore.aggiorna_memoria(_mem, [], set(), set(), set(), OGGI, CFG)
verifica("memoria: le notizie già salvate dai feed vengono tolte", "n" in _mem, False)

_f_sj = next(f for f in CFG["fonti"] if f["nome"].startswith("Schloss Moos – libera professione"))
_es_sj = motore.raccogli_fonte(_f_sj, ReteFinta({_f_sj["url"]: PAGINA_SJ}), CFG, COMUNI, OGGI, {}, {})
verifica("Schloss Moos: senza gli annunci simili resta un annuncio da infermiere a Vipiteno",
         [(a["titolo"], a["zona"], a["contratto"]) for a in _es_sj["annunci"]],
         [("Freiberufliche Tätigkeit in der Pflege (Krankenpfleger/in)", "Vipiteno", "P.IVA / libera professione")])

print("Memoria: datati, doppioni, dati a mano")
verifica("annuncio datato", (motore.e_datato({"pubblicato": "2026-03-05", "scadenza": None}, OGGI, CFG), motore.e_datato({"pubblicato": "2026-03-05", "scadenza": "2026-12-01"}, OGGI, CFG)), (True, False))
m2 = {"a": {"id": "a", "titolo": "Concorso per infermieri", "datore": "APSP Vannetti", "zona": "Rovereto", "scadenza": "2026-11-20", "contratto": "Concorso / graduatoria", "punteggio": 30, "primo_visto": "2026-11-12", "origine": "manuale"},
      "b": {"id": "b", "titolo": "APSP Vannetti Rovereto - Infermiere", "datore": None, "zona": "Rovereto", "scadenza": "2026-11-20", "contratto": "Concorso / graduatoria", "punteggio": 39, "primo_visto": "2026-11-13"},
      "c": {"id": "c", "titolo": "Incarichi libero-professionali", "datore": "APSP Vannetti", "zona": "Rovereto", "scadenza": "2026-11-20", "contratto": "P.IVA / libera professione", "punteggio": 60, "primo_visto": "2026-11-13"},
      "d": {"id": "d", "titolo": "Infermiere/a a tempo pieno o part time", "datore": None, "zona": "Caldaro", "scadenza": None, "contratto": None, "punteggio": 42, "primo_visto": "2026-11-13", "pubblicato": "2023-09-13"},
      "e": {"id": "e", "titolo": "Infermiere/a a tempo pieno o part time", "datore": None, "zona": "Caldaro", "scadenza": None, "contratto": None, "punteggio": 42, "primo_visto": "2026-11-13", "pubblicato": "2024-07-29"}}
motore.segna_doppioni(m2, OGGI)
verifica("doppioni: stesso bando su due siti e annuncio ripubblicato", [m2[k].get("doppione_di") for k in "abcde"], [None, "a", None, "e", None])

# Il PDF di un bando letto anche come annuncio a sé (ASUIT Cavalese) e un bando comune a più case (Eggental, VdS).
PDF_C = "https://www.asuit.tn.it/files/SC%2003%2026%20AVVISO%20APERTO%20INFERMIERE.pdf"
m3 = {"p": {"id": "p", "titolo": "Selezione pubblica Cavalese", "url": "https://www.asuit.tn.it/bandi-concorsi/selezione", "zona": "Cavalese", "scadenza": "2026-12-31", "pdf_letti": [PDF_C], "punteggio": 32, "primo_visto": "2026-11-13"},
      "f": {"id": "f", "titolo": "SC 03/26 AVVISO APERTO", "url": PDF_C, "zona": "Cavalese", "scadenza": None, "pdf_letti": [PDF_C], "punteggio": 32, "primo_visto": "2026-11-13"},
      "c": {"id": "c", "titolo": "Infermiere/a", "datore": "Claraheim", "zona": "Cornedo all'Isarco", "scadenza": "2026-11-30", "punteggio": 37, "primo_visto": "2026-11-13", "avvisi": [],
            "pdf_letti": ["https://www.vds-suedtirol.it/files/job-documents/20261104_kundmachung_berufskrankenpfleger_0.pdf"]},
      "l": {"id": "l", "titolo": "Infermiere/a", "datore": "Leoheim", "zona": "Nova Levante", "scadenza": "2026-11-30", "punteggio": 30, "primo_visto": "2026-11-13",
            "pdf_letti": ["https://www.vds-suedtirol.it/files/job-documents/20261104_kundmachung_berufskrankenpfleger_1.pdf"]},
      "s": {"id": "s", "titolo": "Infermiere/a", "datore": "Peter Paul Schrott", "zona": "Nova Ponente", "scadenza": "2026-11-30", "punteggio": 30, "primo_visto": "2026-11-13",
            "pdf_letti": ["https://www.vds-suedtirol.it/files/job-documents/20261104_kundmachung_berufskrankenpfleger.pdf"]},
      "x": {"id": "x", "titolo": "Infermiere/a", "datore": "Altra casa", "zona": "Lana", "scadenza": "2026-11-20", "punteggio": 30, "primo_visto": "2026-11-13",
            "pdf_letti": ["https://www.vds-suedtirol.it/files/job-documents/20261104_kundmachung_berufskrankenpfleger_2.pdf"]}}
motore.segna_doppioni(m3, OGGI)
verifica("doppioni: il PDF già allegato a una pagina non è un annuncio a parte", m3["f"].get("doppione_di"), "p")
verifica("doppioni: bando comune a più case con lo stesso PDF e la stessa scadenza", [m3[k].get("doppione_di") for k in "clsx"], [None, "c", "c", None])
motore.segna_doppioni(m3, OGGI)
verifica("doppioni: le altre case restano scritte (una volta sola)", m3["c"]["avvisi"], ["Stesso bando anche per: Leoheim (Nova Levante), Peter Paul Schrott (Nova Ponente)"])
m3["p"]["scadenza"] = "2026-10-22"
motore.segna_doppioni(m3, OGGI)
verifica("doppioni: una pagina scaduta non nasconde il PDF ancora aperto", m3["f"].get("doppione_di"), None)

# Dati letti a mano: una lettura automatica peggiore non li sovrascrive, ma una proroga sì.
manuale = {"id": estrai.id_annuncio("https://ente.it/casa-cura-eremo/"), "url": "https://ente.it/casa-cura-eremo/", "titolo": "Personale infermieristico (CCNL AIOP)",
           "datore": "Casa di Cura Eremo", "contratto": "Dipendente a tempo indeterminato", "compenso": None, "euro_ora": None, "turni": "turni da 12 h",
           "segnali_turni": {"dodici": True}, "zona": "Arco", "km": 55, "minuti": 55, "scadenza": None, "pubblicato": "2026-10-19", "fonte": "Ente",
           "affidabilita": "ufficiale", "origine": "manuale", "nota_manuale": "Inserito a mano", "primo_visto": "2026-11-12", "ultimo_visto": "2026-11-12",
           "impronta": "x", "punteggio": 30, "avvisi": [], "cambi": []}
tmp2 = Path(tempfile.mkdtemp())
motore.FILE_ANNUNCI, motore.FILE_FONTI, motore.CARTELLA_REPORT, motore.FILE_DIAGNOSTICA = tmp2 / "a.json", tmp2 / "f.json", tmp2 / "report", tmp2 / "d.json"
motore.scrivi_json(motore.FILE_ANNUNCI, {manuale["id"]: manuale})
r = motore.giro(cfg5, ReteFinta(pagine3), date(2026, 11, 14), registra=muto)
dopo = motore.leggi_json(motore.FILE_ANNUNCI, {})[manuale["id"]]
verifica("dati a mano conservati, scadenza aggiornata", (dopo["titolo"], dopo["turni"], dopo["scadenza"], dopo["origine"]), ("Personale infermieristico (CCNL AIOP)", "turni da 12 h", "2026-11-18", "manuale"))
verifica("la proroga compare tra gli aggiornati", [x["cambi"] for x in r["aggiornati"]], [["scadenza: n.d. → 2026-11-18"]])
verifica("al primo giro si fissano i campi scritti a mano", "turni" in dopo.get("campi_manuali", []) and "compenso" not in dopo["campi_manuali"], True)
# 20/11 sera: Vannetti P.IVA (a mano) teneva «turni da 12 h» letti in automatico da un PDF il giorno prima: salvati
# nell'annuncio, al giro dopo sembravano scritti a mano e nessuna lettura migliore li correggeva più.
manuale_b = {**manuale, "turni": "turni da 12 h, notti", "segnali_turni": {"dodici": True, "notti": True},
             "campi_manuali": ["titolo", "datore", "contratto", "zona", "km", "minuti", "pubblicato"]}
motore.scrivi_json(motore.FILE_ANNUNCI, {manuale_b["id"]: manuale_b})
r_b = motore.giro(cfg5, ReteFinta(pagine3), date(2026, 11, 14), registra=muto)
dopo_b = motore.leggi_json(motore.FILE_ANNUNCI, {})[manuale_b["id"]]
verifica("un dato letto in automatico su un annuncio a mano si aggiorna",
         (dopo_b["titolo"], dopo_b["turni"], dopo_b.get("segnali_turni")), ("Personale infermieristico (CCNL AIOP)", None, {}))
verifica("e non è un aggiornamento per Michael", [x["cambi"] for x in r_b["aggiornati"]], [["scadenza: n.d. → 2026-11-18"]])

print("Regole della seconda messa a punto")
verifica("compenso: tra medici e infermieri vale quello degli infermieri",
         estrai.estrai_compenso("ai medici un compenso orario lordo pari a € 80,00; agli infermieri un compenso orario lordo onnicomprensivo di Euro 40,00")[1], 40.0)
verifica("compenso: 'lordo omnicomprensivo orario'", estrai.estrai_compenso("compenso lordo omnicomprensivo orario di euro 40,00")[1], 40.0)
# ASUIT SLP 15/26 (18/11): «compenso orario lordo omnicomprensivo da corrispondere ai professionisti, è pari a € 85,00
# per i medici specialisti … e a € 40,00 per gli infermieri»: il compenso dell'infermiere non veniva letto.
verifica("compenso: seconda tariffa nella stessa frase (infermieri)",
         estrai.estrai_compenso("Il compenso orario lordo omnicomprensivo da corrispondere ai professionisti, è pari a € 85,00 "
                                "per i medici specialisti in ortopedia e traumatologia e a € 40,00 per gli infermieri.")[1], 40.0)
verifica("compenso: la sola tariffa dei medici non è dell'infermiere",
         estrai.estrai_compenso("Il compenso orario lordo omnicomprensivo da corrispondere ai professionisti, è pari a € 85,00 per i medici specialisti."),
         (None, None))
verifica("compenso: 'euro-pea' non è un indizio", estrai.indizi_compenso("cittadino di uno Stato membro dell'Unione euro- pea"), [])
verifica("compenso: indizi quando non si riconosce", len(estrai.indizi_compenso("Il budget complessivo è di € 12.000 annui.")), 1)
sc = estrai.estrai_scadenza_frase("Le domande dovranno pervenire entro e non oltre le ore 12.00 del giorno 06/11/2026. Proroga termini di scadenza: 27/11/2026 ore 12.00", OGGI)
verifica("scadenza con la frase da cui è presa", (str(sc[0]), "Proroga termini di scadenza: 27/11/2026" in sc[1]), ("2026-11-27", True))
verifica("scadenza: la data dell'aggiornamento nella frase dopo non è la scadenza (ASUIT Cavalese)",
         estrai.estrai_scadenza_frase("Saranno valutate le candidature pervenute entro il giorno 2 ottobre. AGGIORNAMENTO DI DATA 22/10/2026! Si comunica che", OGGI), (None, None))
verifica("scadenza: «20. November 2026» resta una data",
         str(estrai.estrai_scadenza("Bewerbungsfrist: 20. November 2026, 12 Uhr", OGGI)), "2026-11-20")
verifica("scadenza: «ore 12.00 del 27/11/2026. Le domande…» resta letta",
         str(estrai.estrai_scadenza("Scadenza: ore 12.00 del 27/11/2026. Le domande vanno inviate via PEC.", OGGI)), "2026-11-27")
verifica("datore: minuscolo nel titolo", estrai.estrai_datore("La casa di riposo di Silandro cerca nuovi collaboratori/trici"), "Casa di riposo di Silandro")
verifica("datore: una frase non è un nome", estrai.estrai_datore("Cerchiamo infermiere per la nostra residenza a Trento"), None)
verifica("datore: dalle prime righe del testo", estrai.estrai_datore_da_testo("Infermiere/a a tempo pieno o part time Fondazione Casa di Riposo Heinrich von Rottenburg Kaltern – Caldaro Azienda pubblica di servizi alla persona Via Mendola 21"), "Fondazione Casa di Riposo Heinrich von Rottenburg Kaltern")
verifica("datore: vecchio nome dell'azienda sanitaria trentina", estrai.datore_noto("… potenziamento invernale – Azienda Provinciale per i Servizi Sanitari"), "ASUIT (Trentino)")
html_allegati = """<html><body><header><a href="/carta.pdf">Carta dei servizi</a></header>
<article><div class="entry-content"><p>L'APSP ricerca infermieri in libera professione. Domande entro il 27/11/2026.</p></div></article>
<div class="allegati"><div class="blocco"><h4>Avviso di pubblica selezione</h4><a href="/wp-content/uploads/2026/10/doc-123.pdf">scarica il pdf</a></div>
<div class="blocco"><h4>Modulo di domanda</h4><a href="/wp-content/uploads/2026/10/doc-124.pdf">download</a></div>
<iframe src="/visore/viewer.html?file=%2Fwp-content%2Fuploads%2F2026%2F10%2Fproroga-termini.pdf"></iframe></div>
<footer><a href="/privacy.pdf">Privacy</a></footer></body></html>"""
trovati_pdf = [x["url"] for x in estrai.leggi_pagina(html_allegati, "https://ente.it/avviso/")["pdf"]]
verifica("PDF fuori dal testo: presi avviso e proroga, non il modulo né il piè di pagina",
         trovati_pdf, ["https://ente.it/wp-content/uploads/2026/10/doc-123.pdf", "https://ente.it/wp-content/uploads/2026/10/proroga-termini.pdf"])
vecchi = {str(i): {"id": str(i), "titolo": t, "datore": None, "zona": "Caldaro", "email": "info@ah-kaltern.it", "contratto": None,
                   "scadenza": None, "pubblicato": pub, "punteggio": 40, "primo_visto": "2026-11-13"}
          for i, (t, pub) in enumerate([("Infermiere/a a tempo pieno o part time", "2023-09-13"), ("Fondazione Heinrich von Rottenburg Caldaro", "2025-06-25"),
                                        ("Ricerca personale infermieristico", "2026-06-23")])}
motore.segna_doppioni(vecchi, OGGI)
verifica("doppioni: stessa struttura (stessa email), resta il più recente", [a.get("doppione_di") for a in vecchi.values()], ["2", "2", None])

# 16/11: ASUIT SLP 15/26 (Campiglio, scadenza 10/09) era nascosto dalla pagina OPI di gennaio sul bando invernale
# (senza scadenza): regola 4, «stesso datore e zona». Un bando con una sua scadenza è un bando a sé.
m6 = {"s": {"id": "s", "titolo": "Avviso SLP 15/26 pronto soccorso ortopedico", "datore": "ASUIT (Trentino)", "zona": "Madonna di Campiglio",
            "scadenza": "2026-09-10", "contratto": "P.IVA / libera professione", "punteggio": 55, "primo_visto": "2026-11-13"},
      "o": {"id": "o", "titolo": "Avviso potenziamento invernale", "datore": "ASUIT (Trentino)", "zona": "Madonna di Campiglio",
            "scadenza": None, "pubblicato": "2026-01-07", "contratto": "P.IVA / libera professione", "punteggio": 55, "primo_visto": "2026-11-13"},
      "v": {"id": "v", "titolo": "Ricerca infermieri liberi professionisti", "datore": "ASUIT (Trentino)", "zona": "Madonna di Campiglio",
            "scadenza": None, "pubblicato": "2025-01-10", "contratto": "P.IVA / libera professione", "punteggio": 55, "primo_visto": "2026-11-13"}}
motore.segna_doppioni(m6, OGGI)
verifica("doppioni: un bando con la sua scadenza non è nascosto da un annuncio senza data", m6["s"].get("doppione_di"), None)
verifica("doppioni: due annunci senza scadenza dello stesso datore restano uniti", m6["v"].get("doppione_di"), "o")

# 16/11: Heinrich von Rottenburg (Caldaro): una voce era doppione di un'altra che era a sua volta doppione.
m7 = {"a": {"id": "a", "titolo": "Infermiere/a a tempo pieno o part time", "datore": None, "zona": "Caldaro", "email": None, "scadenza": None,
            "pubblicato": "2023-09-13", "punteggio": 40, "primo_visto": "2026-11-13"},
      "b": {"id": "b", "titolo": "Infermiere/a a tempo pieno o part time", "datore": "Fondazione Heinrich von Rottenburg", "zona": "Caldaro", "email": None,
            "scadenza": None, "pubblicato": "2024-07-29", "punteggio": 40, "primo_visto": "2026-11-13"},
      "c": {"id": "c", "titolo": "Fondazione Heinrich von Rottenburg (APSP) ricerca", "datore": "Fondazione Heinrich von Rottenburg", "zona": "Caldaro", "email": None,
            "scadenza": None, "pubblicato": "2026-06-23", "punteggio": 40, "primo_visto": "2026-11-13"}}
m7["a"]["titolo"] = m7["b"]["titolo"]  # stesso titolo: regola 2 (a → b), poi regola 4 (b → c)
m7["a"]["datore"] = m7["b"]["datore"]
m7["c"]["titolo"] = "Ricerca personale infermieristico"
motore.segna_doppioni(m7, OGGI)
verifica("doppioni: niente catene, tutti puntano all'annuncio mostrato", [m7[k].get("doppione_di") for k in "abc"], ["c", "c", None])

print("Revisione del 14/11")
# 14/11: la pagina OPI di San Giuseppe (Primiero) non ha risposto (errore di rete) e la lettura buona del giorno prima è andata persa.
class ReteGuasta:
    richieste = 0
    def get(self, url, robots=True):
        return None, "errore di rete (ConnectionError)"
    def get_pdf(self, url, massimo_mb=8, robots=True):
        return None, "errore di rete (ConnectionError)"
letto_ieri = {"id": "x1", "url": "https://opi.tn.it/apsp-prova/", "titolo": "Infermiere – ricerca di personale", "datore": "APSP Prova",
              "contratto": "Concorso / graduatoria", "scadenza": "2026-12-04", "zona": "Lavis", "estratto": "…testo letto ieri…",
              "letto_il": "2026-11-13", "regole": motore.VERSIONE_REGOLE, "avvisi": [], "punteggio": 40}
cand_g = {"url": "https://opi.tn.it/apsp-prova/", "titolo": "Infermiere – ricerca di personale"}
fonte_g = {"nome": "OPI", "tipo": "elenco", "affidabilita": "ordine"}
a_g, _ = motore._dettaglio(cand_g, fonte_g, ReteGuasta(), CFG, COMUNI, OGGI, letto_ieri)
verifica("rete guasta: resta la lettura del giorno prima", (a_g.get("_riusato"), a_g["estratto"], a_g["contratto"]), (True, "…testo letto ieri…", "Concorso / graduatoria"))
class Rete404(ReteGuasta):
    def get(self, url, robots=True):
        return None, "risposta HTTP 404"
a_g404, _ = motore._dettaglio(cand_g, fonte_g, Rete404(), CFG, COMUNI, OGGI, letto_ieri)
verifica("pagina tolta (404): non si finge di averla letta", (a_g404 or {}).get("_riusato"), None)

# 14/11: San Giuseppe (OPI, scritto a mano, senza compenso) nascondeva lo stesso bando UPIPA con compenso ed email.
m4 = {"o": {"id": "o", "titolo": "Infermiere – ricerca di personale", "datore": "APSP San Giuseppe", "zona": "Primiero San Martino di Castrozza",
            "scadenza": "2026-12-04", "contratto": "Concorso / graduatoria", "compenso": None, "email": None, "origine": "manuale",
            "punteggio": 25, "primo_visto": "2026-11-12", "avvisi": []},
      "u": {"id": "u", "titolo": "APSP di Primiero - Infermiere", "datore": "APSP di Primiero", "zona": "Primiero San Martino di Castrozza",
            "scadenza": "2026-12-04", "contratto": "Concorso / graduatoria", "compenso": "stipendio base 23.001,72 € l'anno, più indennità",
            "email": "segreteria@apsp-primiero.net", "punteggio": 27, "primo_visto": "2026-11-13", "fonte": "UPIPA"}}
motore.segna_doppioni(m4, OGGI)
verifica("doppioni: il dato mancante si prende dallo stesso bando", (m4["u"].get("doppione_di"), m4["o"]["compenso"], m4["o"]["email"]),
         ("o", "stipendio base 23.001,72 € l'anno, più indennità", "segreteria@apsp-primiero.net"))
verifica("doppioni: l'avviso dice da dove viene il dato", any("UPIPA" in x for x in m4["o"]["avvisi"]), True)
motore.segna_doppioni(m4, OGGI)
verifica("doppioni: l'avviso non si ripete a ogni giro", sum("UPIPA" in x for x in m4["o"]["avvisi"]), 1)

# 14/11: Melittaklinik e Brixsana apparivano come «Lavora con noi» e «Auch im Job: in besten Händen».
titoli_fissi = {f["nome"]: f.get("titolo") for f in CFG["fonti"] if f["nome"].startswith(("Melittaklinik", "Brixsana"))}
verifica("pagine fisse: titolo chiaro in config", sorted(n for n, t in titoli_fissi.items() if t and "nfermier" in t), sorted(titoli_fissi))

print("Bacheca delle case di riposo (VdS)")
# 13/11: «Altenheim St. Pankraz» finiva a Bolzano perché il testo nominava Bozen.
fonte_vds = {"nome": "VdS", "tipo": "elenco", "affidabilita": "struttura", "link_e_datore": True}
cand_vds = {"url": "https://vds.it/de/swh/507/job/krankenpflegerinnen-7ter-fe-mit-18-20-und-22-wochenstunden",
            "titolo": "Infermiere/a", "datore": "Altenheim St. Pankraz ÖBPB"}
a_vds, _ = motore._costruisci(cand_vds, "Wir suchen Krankenpfleger/innen. Bewerbungen an das Büro in Bozen, Bozen Zentrum." + RIEMP,
                              None, fonte_vds, CFG, COMUNI, OGGI, [])
verifica("VdS: la zona viene dal nome della casa di riposo", a_vds["zona"], "San Pancrazio")
cand_vds2 = dict(cand_vds, datore="Seniorenwohnheim \"Leoheim\"")
a_vds2, _ = motore._costruisci(cand_vds2, "Wir suchen Krankenpfleger/innen in Welschnofen." + RIEMP, None, fonte_vds, CFG, COMUNI, OGGI, [])
verifica("VdS: nome senza comune, resta la zona del testo", a_vds2["zona"], "Nova Levante")
# 17/11: Algund «Seniorenheim», St. Pankraz «Altenheim» e Vinzenzhaus restavano senza tipo di struttura:
# il testo tedesco non lo diceva, il nome del datore sì.
verifica("struttura: dal nome del datore quando il testo non la dice", a_vds["struttura"], "RSA o casa di riposo")
verifica("struttura: Seniorenheim e ÖBPB sono case di riposo",
         [estrai.estrai_struttura(x, "") for x in ("Seniorenheim Algund Mathias Ladurner", "Stiftung Hans Messerschmied Ö.B.P.B", "Bürgerheim Brixen")],
         ["RSA o casa di riposo"] * 3)
# 17/11: «18, 20 und 22 Wochenstunden» diventava «22 h/settimana», come se il posto fosse solo da 22 ore.
verifica("ore: più scelte di ore settimanali restano tutte", estrai.estrai_turni("Teilzeit mit 18, 20 und 22 Wochenstunden")[0],
         "18, 20 o 22 h/settimana, part-time")
verifica("ore: una sola cifra resta com'è", estrai.estrai_turni("Vollzeit 38 Stunden pro Woche")[0], "38 h/settimana, tempo pieno")
# 19/11: Altershilfe Tschögglberg «Bereitschaft zur Arbeit im 3 Schicht System» restava «n.d.»: tre turni vuol dire anche notti.
verifica("turni: sistema a 3 turni (tedesco)", estrai.estrai_turni("Ihr Profil: Bereitschaft zur Arbeit im 3 Schicht System")[0], "3 turni (anche notti)")
verifica("turni: tre turni (italiano) segnala le notti", estrai.estrai_turni("disponibilità a lavorare su tre turni")[1].get("notti"), True)
verifica("turni: «3 Schichten» con le notti già scritte non si ripete",
         estrai.estrai_turni("Dreischichtbetrieb inklusive Nachtdienst")[0], "notti, 3 turni")
verifica("turni: 3 posti non sono 3 turni", estrai.estrai_turni("3 posti per infermieri, turni da concordare")[0], None)
# 20/11 sera: avviso Vannetti P.IVA, presenza «possibilmente non superiore a 10 ore» e 12 ore solo «in relazione
# al periodo emergenziale»: risultava «turni da 12 h» e prendeva tutti i punti dei turni.
_t12 = estrai.estrai_turni("La presenza giornaliera sarà possibilmente non superiore a 10 ore; in relazione al periodo "
                           "emergenziale potranno essere richiesti turni fino a 12 ore. Compenso per ore ordinarie, festive e notturne.")
verifica("turni: 12 ore solo per emergenza non sono turni da 12 h", (_t12[0], _t12[1].get("dodici")),
         ("notti, weekend/festivi", None))
verifica("turni: la frase scartata resta per la diagnostica", "emergenziale" in _t12[1].get("dodici_escluso", ""), True)
verifica("turni: «non oltre 12 ore» è un limite", estrai.estrai_turni("orario non oltre 12 ore consecutive")[0], None)
verifica("turni: turni da 12 ore veri restano", estrai.estrai_turni("Turni da 12 ore, notti e festivi")[1].get("dodici"), True)
verifica("turni: dopo un'eccezione conta un 12 ore vero", estrai.estrai_turni(
    "In via eccezionale 12 ore. Di norma turni di 12 ore diurni")[0], "turni da 12 h")
verifica("VdS: titolo leggibile dall'indirizzo (ore)",
         estrai.titolo_leggibile("Krankenpflegerinnen 7ter fe mit 18 20 und 22 wochenstunden"), "Infermiere/a – part-time (18, 20 o 22 ore/settimana)")
verifica("VdS: titolo leggibile dall'indirizzo (graduatoria con altri profili)",
         estrai.titolo_leggibile("Kundmachung befristete rangordnung sozialbetreuer pflegehelfer krankenpfleger"),
         "Infermiere/a – graduatoria, a tempo determinato (con altri profili)")
verifica("VdS: titolo senza dettagli", estrai.titolo_leggibile("Berufskrankenpflegerin berufsbild nr 64 der viiter funktionsebeneinfermierea"), "Infermiere/a")
verifica("VdS: altri ruoli restano come sono", estrai.titolo_leggibile("Befristete anstellung als sozialbetreuerin"), "Befristete anstellung als sozialbetreuerin")
# 13/11: cambiate le regole, 8 annunci risultavano «aggiornati» solo per il titolo riscritto dal Radar.
vecchio = {"id": "v1", "titolo": "Altenheim X", "regole": motore.VERSIONE_REGOLE - 1, "impronta": "a", "scadenza": "2026-11-20",
           "novita": "nuovo", "data_novita": "2026-11-12", "primo_visto": "2026-11-12", "punteggio": 30}
nuovo = dict(vecchio, titolo="Infermiere/a", regole=motore.VERSIONE_REGOLE, impronta="b")
esito_m = motore.aggiorna_memoria({"v1": dict(vecchio)}, [dict(nuovo)], set(), set(), set(), OGGI, CFG)
verifica("regole cambiate: il titolo riscritto non è una novità", len(esito_m["aggiornati"]), 0)
esito_m = motore.aggiorna_memoria({"v1": dict(vecchio)}, [dict(nuovo, scadenza="2026-11-30")], set(), set(), set(), OGGI, CFG)
verifica("regole cambiate: una proroga resta una novità", [x["cambi"] for x in esito_m["aggiornati"]], [["scadenza: 2026-11-20 → 2026-11-30"]])
# 19/11: Vinzenzhaus «tempo pieno, part-time» → «part-time» alle 14:24 e di nuovo «tempo pieno, part-time» alle 14:34
# (pagina che cambia da sola): risultava «aggiornato» oggi anche se era tornato tutto com'era.
_vz = {"id": "vz", "titolo": "Posizioni aperte", "regole": motore.VERSIONE_REGOLE, "turni": "tempo pieno, part-time",
       "novita": "aggiornato", "data_novita": "2026-11-10", "cambi": ["titolo: Jobs → Posizioni aperte"], "primo_visto": "2026-11-10"}
_vz["impronta"] = motore._impronta(_vz)
_mem_vz = {"vz": dict(_vz)}
_giro1 = dict(_vz, turni="part-time"); _giro1["impronta"] = motore._impronta(_giro1)
motore.aggiorna_memoria(_mem_vz, [dict(_giro1)], set(), set(), set(), OGGI, CFG)
verifica("va e torna: il primo cambio è un aggiornamento", _mem_vz["vz"]["cambi"], ["ore e turni: tempo pieno, part-time → part-time"])
esito_vz = motore.aggiorna_memoria(_mem_vz, [dict(_vz)], set(), set(), set(), OGGI, CFG)
verifica("va e torna: il ritorno com'era prima non è una novità",
         (len(esito_vz["aggiornati"]), _mem_vz["vz"]["novita"], _mem_vz["vz"]["data_novita"], _mem_vz["vz"]["cambi"]),
         (0, "aggiornato", "2026-11-10", ["titolo: Jobs → Posizioni aperte"]))
_giro3 = dict(_vz, turni="part-time"); _giro3["impronta"] = motore._impronta(_giro3)
_mem_vz2 = {"vz": dict(_vz, cambi=["ore e turni: part-time → tempo pieno, part-time"], data_novita="2026-11-01")}
verifica("va e torna: dopo più giorni un ritorno è un cambio vero",
         len(motore.aggiorna_memoria(_mem_vz2, [dict(_giro3)], set(), set(), set(), OGGI, CFG)["aggiornati"]), 1)

# 14/11: ASUIT SC 04/26–13/26 ha due sessioni (15/11 e 11/12): dopo la prima risultava scaduto.
man = {"id": "m1", "titolo": "Selezioni ASUIT", "origine": "manuale", "scadenza": "2026-11-15", "scadenze": ["2026-11-15", "2026-12-11"],
       "primo_visto": "2026-11-12", "ultimo_visto": "2026-11-12", "punteggio": 45, "cambi": []}
esito_m = motore.aggiorna_memoria({"m1": dict(man)}, [], set(), set(), set(), date(2026, 11, 15), CFG)
verifica("più sessioni: il giorno della prima resta la prima", esito_m["aggiornati"], [])
mem_s = {"m1": dict(man)}
esito_m = motore.aggiorna_memoria(mem_s, [], set(), set(), set(), date(2026, 11, 16), CFG)
verifica("più sessioni: passata la prima, vale la seconda (ed è un aggiornamento)",
         (mem_s["m1"]["scadenza"], [x["cambi"] for x in esito_m["aggiornati"]]),
         ("2026-12-11", [["scadenza: 2026-11-15 → 2026-12-11 (sessione successiva)"]]))
mem_s = {"m1": dict(man)}
motore.aggiorna_memoria(mem_s, [], set(), set(), set(), date(2026, 12, 15), CFG)
verifica("più sessioni: passate tutte, resta l'ultima (poi si toglie)", mem_s.get("m1", {}).get("scadenza"), "2026-12-11")

# 14/11: datore vuoto per Eurac («@Istituto per la Medicina…») e Annenberg («RESIDENZA PER ANZIANI…»).
verifica("datore: istituto nel titolo", estrai.estrai_datore("Study nurse @Bolzano @Istituto per la Medicina di Emergenza in Montagna – EURAC RESEARCH"),
         "Istituto per la Medicina di Emergenza in Montagna")
verifica("datore: residenza per anziani in maiuscolo", estrai.estrai_datore("Fondo Ospedale della S.S. Trinità RESIDENZA PER ANZIANI ANNENBERG LACES – Formazione di una graduatoria"),
         "Residenza per anziani Annenberg Laces")
verifica("datore: «residenza a Trento» resta una frase", estrai.estrai_datore("Infermiere in residenza a Trento"), None)

# 15/11: ASUIT SLP 15/26 risultava scaduto il 13/08 (data della delibera sotto «Date e scadenze»); il PDF diceva 10/09.
_ASUIT = "Tipo Argomenti Date e scadenze Cos'è In esecuzione della deliberazione del Direttore Generale n. 634 di data 13 agosto 2026 è indetto avviso"
verifica("scadenza: la data della delibera non è la scadenza", estrai.estrai_scadenza_frase(_ASUIT, OGGI), (None, None))
verifica("scadenza: dopo la delibera, la scadenza vera si trova",
         estrai.estrai_scadenza(_ASUIT + ". La domanda scade il giorno 10 settembre 2026 ad ore 23.59.", OGGI), date(2026, 9, 10))
verifica("scadenza: «entro il 20/11/2026» resta", estrai.estrai_scadenza("Domande entro il 20/11/2026 ore 12.", OGGI), date(2026, 11, 20))

# 15/11: ASUIT Cavalese (avviso aperto) risultava scaduto il 26/10 (valutazione periodica sulla pagina), il PDF chiude il 31/12.
_fonte_asuit = {"nome": "ASUIT", "tipo": "elenco", "affidabilita": "ufficiale", "datore": "ASUIT (Trentino)"}
_pdf_cav = {"caratteri": 9000, "scadenza": "2026-12-31", "scadenza_frase": "entro le ore 23.59 del giorno 31 dicembre 2026",
            "infermiere": True, "contratto": None, "compenso": None, "euro_ora": None, "turni": None, "zona": "Cavalese"}
_cav, _ = motore._costruisci({"titolo": "Selezione pubblica per infermieri – Cavalese", "url": "https://www.asuit.tn.it/bandi-concorsi/cav"},
                             "Avviso aperto per infermieri a Cavalese. Saranno valutate le candidature che perverranno entro il giorno lunedì 26 ottobre 2026. L'Azienda" + RIEMP,
                             None, _fonte_asuit, CFG, COMUNI, OGGI, [], da_pdf=_pdf_cav, pdf_letti=["https://www.asuit.tn.it/x.pdf"])
verifica("scadenza: pagina 26/10 e PDF 31/12 → vale il PDF, con avviso",
         (_cav["scadenza"], any(x.startswith("Scadenza dal bando PDF") for x in _cav["avvisi"])), ("2026-12-31", True))
_pro, _ = motore._costruisci({"titolo": "Incarichi libero-professionali infermieri", "url": "https://ente.it/lp"},
                             "Avviso per infermieri. Proroga termini di scadenza: 27/11/2026 ore 12.00." + RIEMP,
                             None, _fonte_asuit, CFG, COMUNI, OGGI, [], da_pdf=dict(_pdf_cav, scadenza="2026-11-13"), pdf_letti=["https://ente.it/x.pdf"])
verifica("scadenza: la proroga sulla pagina vince sul PDF", _pro["scadenza"], "2026-11-27")

print("Conti, posta e contatti")
from radar import conti, posta
par = conti.parametri({})
verifica("conti: di ogni euro restano 84 centesimi", round(conti.quota_netta(par), 4), 0.8424)
co = conti.conto_offerta({"euro_ora": 35, "km": 40, "minuti": 40}, par)
verifica("conti: turni al mese per 3.000 netti a 35 €/h da Rovereto", (co["turni_per_obiettivo"], co["netto_ora"]), (18, 26.99))
foglio = conti.scrivi_excel({"datore": "APSP Prova", "titolo": "Infermiere", "euro_ora": 35, "km": 40, "minuti": 40}, par, Path(tempfile.mkdtemp()) / "p.xlsx", [])
verifica("conti: foglio Excel creato", foglio.exists() and foglio.stat().st_size > 4000, True)
verifica("posta: incontro con data e ora", posta.trova_incontro("Possiamo fissare un colloquio martedì 24/11/2026 alle ore 10.30 in struttura.", OGGI), {"data": "2026-11-24", "ora": "10:30", "frase": "Possiamo fissare un colloquio martedì 24/11/2026 alle ore 10.30 in struttura."})
verifica("posta: una data senza invito non è un incontro", posta.trova_incontro("Il bando scade il 24/11/2026.", OGGI), None)
verifica("posta: la parte citata si toglie", posta.taglia_citazione("Il compenso è 38 euro l'ora.\n\nIl giorno 13 nov 2026 Michael ha scritto:\n> ciao"), "Il compenso è 38 euro l'ora.")
verifica("posta: annunci dall'avviso di un portale", [x["titolo"] for x in posta.annunci_da_avviso('<a href="https://it.indeed.com/x">Infermiere libero professionista</a><a href="https://it.indeed.com/y">Cuoco</a>', ["infermier"])], ["Infermiere libero professionista"])
mem = {"a1": {"id": "a1", "titolo": "LP", "email": "x@rsa.it", "punteggio": 60, "contratto": "P.IVA / libera professione"},
       "a2": {"id": "a2", "titolo": "LP bis", "email": "x@rsa.it", "punteggio": 55, "contratto": "P.IVA / libera professione"},
       "a3": {"id": "a3", "titolo": "Concorso", "email": "y@ente.it", "punteggio": 70, "contratto": "Concorso / graduatoria"},
       "a4": {"id": "a4", "titolo": "Già scritto", "email": "z@rsa.it", "punteggio": 65, "contratto": "P.IVA o dipendente"}}
scelte = uscite.scegli_da_contattare(mem, {"a4": {"inviata_il": "2026-11-10", "a": ["z@rsa.it"]}}, cfg, OGGI)
mem["a5"] = {"id": "a5", "titolo": "Assunzione", "email": "k@clinica.it", "punteggio": 90, "contratto": "Dipendente a tempo indeterminato"}
mem["a6"] = {"id": "a6", "titolo": "Senza contratto", "email": "j@coop.it", "punteggio": 80, "contratto": None}
scelte = uscite.scegli_da_contattare(mem, {"a4": {"inviata_il": "2026-11-10", "a": ["z@rsa.it"]}}, cfg, OGGI)
verifica("contatti: mai due volte, solo libera professione, un solo messaggio per indirizzo", [a["id"] for a in scelte], ["a1"])
# Giro del 15/11: «Da contattare oggi» proponeva l'APSP Vannetti, che Michael ha escluso (invio.escludi: risponde lui all'avviso via PEC).
mem_v = {"v1": {"id": "v1", "titolo": "Incarichi libero-professionali", "datore": "APSP «Clementino Vannetti»", "pec": "apspvannetti@pec.it",
                "punteggio": 62, "contratto": "P.IVA / libera professione"},
         "v2": {"id": "v2", "titolo": "Freiberufliche Tätigkeit", "datore": "Schloss Moos", "email": "info@moos.it",
                "punteggio": 55, "contratto": "P.IVA / libera professione"}}
verifica("contatti: le strutture escluse in config non si propongono",
         [a["id"] for a in uscite.scegli_da_contattare(mem_v, {}, dict(cfg, invio={"escludi": ["Vannetti"]}), OGGI)], ["v2"])

print("Strutture dall'Indice della PA")
from radar import strutture as st
codici = st.leggi_istat("Codice Comune formato alfanumerico;Denominazione in italiano\n022117;Mezzolombardo\n021037;Lana\n")
ipa = ("Codice_IPA;Denominazione_ente;Codice_comune_ISTAT;Mail1;Tipo_Mail1;Mail2;Tipo_Mail2;Sito_istituzionale\n"
       "a;AZIENDA PUBBLICA DI SERVIZI ALLA PERSONA SAN GIOVANNI;022117;protocollo@pec.sangiovanni.tn.it;Pec;info@sangiovanni.tn.it;Altro;www.rsa-sangiovanni.it\n"
       "b;Seniorenwohnheim Lorenzerhof ÖBPB;21037;lorenzerhof@pec.it;Pec;;;\n"
       "c;Comune di Lavis;022102;comune@pec.it;Pec;;;\n"
       "d;APSP Casa di riposo di Brescia;017029;x@pec.it;Pec;;;\n")
trovate = st.leggi_ipa(ipa, COMUNI, codici)[0]
verifica("IPA: solo enti per anziani di Trento e Bolzano, con comune, PEC ed email",
         [(x["nome"], x["comune"], x["pec"], x["email"]) for x in trovate],
         [("APSP San Giovanni", "Mezzolombardo", "protocollo@pec.sangiovanni.tn.it", "info@sangiovanni.tn.it"),
          ("Seniorenwohnheim Lorenzerhof ÖBPB", "Lana", "lorenzerhof@pec.it", None)])
verifica("email dal sito: solo indirizzi dello stesso dominio", (st._stesso_dominio("info@rsa-sangiovanni.it", "https://www.rsa-sangiovanni.it"), st._stesso_dominio("mario@gmail.com", "https://www.rsa-sangiovanni.it")), (True, False))
verifica("strutture: la stessa PEC è la stessa struttura", bool(st.chiavi({"nome": "APSP San Giovanni", "pec": "protocollo@pec.sangiovanni.tn.it"}) & st.chiavi(trovate[0])), True)

print("Lettere e resoconto")
from radar import lettere, invio
it = lettere.lettera({"nome": "APSP Cristani - de Luca", "tipo": "RSA", "minuti": 6, "provincia": "TN"}, "R-1")
de = lettere.lettera({"nome": "Fondazione Lorenzerhof APSP", "tipo": "RSA pubblica", "minuti": 35, "provincia": "BZ"}, "R-2")
verifica("lettera: italiano per il Trentino, con distanza e codice", ("6 minuti" in it["testo"], "Rif. R-1" in it["oggetto"], "Sehr geehrte" in it["testo"]), (True, True, False))
breve = lettere.lettera_breve({"nome": "APSP Prova", "minuti": 15}, "R-5")
verifica("lettera breve: distanza, riservatezza, niente «sto valutando»", ("15 minuti" in breve["testo"], "riservata" in breve["testo"], "valutando" in breve["testo"], "Rif. R-5" in breve["oggetto"]), (True, True, False, True))
verifica("lettera: tedesco e italiano per l'Alto Adige", ("Sehr geehrte" in de["testo"], "Versione italiana" in de["testo"]), (True, True))
str_prova = [{"chiave": "s:1", "nome": "RSA Uno", "email": "a@rsa.it", "pec": None, "tipo": "RSA", "minuti": 5, "rif": "R-1", "provincia": "TN"},
             {"chiave": "s:2", "nome": "RSA Due", "email": "a@rsa.it", "pec": None, "tipo": "RSA", "minuti": 9, "rif": "R-2", "provincia": "TN"},
             {"chiave": "s:3", "nome": "Carcere", "email": None, "pec": "x@pec.it", "tipo": "Sanità penitenziaria", "minuti": 20, "rif": "R-3"},
             {"chiave": "s:4", "nome": "RSA Quattro", "email": "q@rsa.it", "pec": None, "tipo": "RSA", "minuti": 30, "rif": "R-4", "provincia": "TN"}]
verifica("coda: un indirizzo una volta, niente carcere, niente già scritti",
         [v["nome"] for v in invio.coda(str_prova, {}, {"s:4": {"inviata_il": "2026-11-10", "a": ["q@rsa.it"]}}, {**cfg, "invio": {}}, OGGI)], ["RSA Uno"])
verifica("coda con selezione: solo le strutture scelte, con la lettera breve",
         [(v["nome"], "riservata" in v["testo"]) for v in invio.coda(str_prova, {}, {}, {**cfg, "invio": {"selezione": ["Quattro"]}}, OGGI)], [("RSA Quattro", True)])
verifica("resoconto: interessati con compenso e da quando",
         {k: invio.leggi_esito("Siamo interessati, compenso orario di 38 euro, da gennaio 2027.")[k] for k in ("esito", "euro_ora", "da_quando")},
         {"esito": "sì", "euro_ora": 38.0, "da_quando": "da gennaio 2027"})
verifica("resoconto: risposta negativa in tedesco", invio.leggi_esito("Leider haben wir derzeit keinen Bedarf.")["esito"], "no")
# Risposte vere del 17-19/11 (frasi accorciate), con l'esito deciso da Michael in data/esiti.json.
_risposte_vere = [
    ("In questo momento non abbiamo bisogno, in ogni caso sarebbero assai gradite una sua offerta per l'anno 2027 e curriculum vitae", "più avanti"),
    ("Al momento non abbiamo necessità ma può comunque inviarci il curriculum.", "più avanti"),
    ("Attualmente non abbiamo la necessità di infermieri liberi professionisti. Le chiedo comunque di mandarci curriculum per possibili future esigenze", "più avanti"),
    ("La nostra struttura collabora con infermieri in libera professione. Per il momento siamo al completo, però se ci gira il suo curriculum lo consideriamo.", "più avanti"),
    ("Buongiorno, chiediamo gentilmente l'invio di un cv.", "più avanti"),
    ("A fine di trasmettere la sua candidatura agli uffici competenti, Le chiediamo gentilmente di trasmetterci il Suo curriculum vitae.", "più avanti"),
    ("La invito a trasmettere il suo cv aggiornato. Sarà contattato compatibilmente con le esigenze di servizio, ma prioritariamente l'accesso è tramite procedure concorsuali. Si valuta libera professione su eventuali esigenze indifferibili e qualora non vi siano candidati disponibili all'assunzione.", "più avanti"),
    ("Confermo che la nostra struttura collabora con Infermieri in libera professione, Le chiedo cortesemente di inviarci il curriculum vitae aggiornato.", "sì"),
    ("Collaboriamo anche con infermieri libero professionisti e pertanto può inviare il curriculum nel caso ci fossero esigenze.", "sì"),
    ("Buon giorno, si collaboriamo con infermieri in libera professione, può inviarmi un curriculum?", "sì"),
    ("Stiamo ancora cercando infermieri in libera professione. Se mi lascia il suo numero ci sentiamo domani.", "sì"),
    ("Se interessato ad un colloquio le chiedo di rispondere a questa mail.", "sì"),
    ("Buongiorno possiamo vederci già oggi pomeriggio alle 14.30. Avrei una certa urgenza", "sì"),
    ("Siamo sempre in difficoltà a reperire infermieri, quindi la Sua candidatura non è certamente fuori luogo. Al momento dovremmo essere a posto.", "sì"),
    ("Al momento il servizio infermieristico è coperto da personale dipendente. Avremo piacere di ricontattarla in caso di future opportunità.", "no"),
    ("La nostra è una struttura residenziale per minori e non sanitaria.", "no"),
    ("La ringrazio per l'interessamento, ma al momento non vi è necessità di attivare collaborazioni in libera professione.", "no"),
    ("Le chiediamo la cortesia di compilare l'apposito modulo di domanda di assunzione/collaborazione, che le alleghiamo.", "da fare"),
]
verifica("resoconto: esito delle risposte vere come deciso da Michael",
         [(t[:40], invio.leggi_esito(t)["esito"]) for t, _ in _risposte_vere], [(t[:40], e) for t, e in _risposte_vere])

avviso_html = ("<table><tr><td><a href='https://it.indeed.com/rc/clk?jk=abc&utm_source=x&from=mail'>Infermiere/a libero professionista</a>"
               "<div>Cooperativa Sociale Esempio</div><div>Trento, Trentino-Alto Adige</div><div>35 € all'ora</div></td></tr>"
               "<tr><td><a href='https://www.linkedin.com/jobs/view/123?trk=eml'>Registered Nurse – Seniorenwohnheim</a><div>Meran</div></td></tr>"
               "<tr><td><a href='https://it.indeed.com/x'>Cuoco di cucina</a></td></tr><tr><td><a href='https://it.indeed.com/u'>Annulla l'iscrizione</a></td></tr></table>")
nota_avv = {}
presi = posta.annunci_da_avviso(avviso_html, ["infermier", "krankenpfleg"], nota_avv)
verifica("avvisi dei portali: annunci per infermieri (anche «Nurse»), link puliti, il resto annotato",
         ([x["titolo"] for x in presi], presi[0]["url"], "35 €" in presi[0]["sommario"], nota_avv["altri_link"]),
         (["Infermiere/a libero professionista", "Registered Nurse – Seniorenwohnheim"], "https://it.indeed.com/rc/clk?jk=abc", True, ["Cuoco di cucina"]))

from email.message import EmailMessage as _Em
# 17/11: un'email di Indeed letta con 0 annunci e solo «Cerca lavoro, Supporto…»: senza l'oggetto non si capisce
# se era un avviso con annunci non riconosciuti o la sola conferma dell'iscrizione.
_av = _Em(); _av["Subject"] = "=?utf-8?q?Il_tuo_avviso_=C3=A8_attivo?="
verifica("avvisi dei portali: l'oggetto dell'email resta nella diagnostica", posta.oggetto_avviso(_av), "Il tuo avviso è attivo")
_m = _Em(); _m["Subject"] = "Infermiere libero professionista - Clinica Esempio"; _m["Date"] = "Mon, 16 Nov 2026 17:20:00 +0100"
_m.set_content("Guarda questo annuncio:\nInfermiere/a turni notturni, Clinica Esempio, Trento, 38 €/h\nhttps://it.indeed.com/viewjob?jk=123&from=share\n\nInviato da iPhone")
seg = posta.annunci_segnalati(_m)
verifica("segnalati: link, titolo dalla riga sopra, riassunto con il compenso",
         [(x["url"], x["titolo"], "38 €/h" in x["sommario"]) for x in seg],
         [("https://it.indeed.com/viewjob?jk=123", "Infermiere/a turni notturni, Clinica Esempio, Trento, 38 €/h", True)])

print("Web app e calendario")
dest = uscite.costruisci_sito(cfg, date(2026, 11, 14), tmp2 / "dist")
dati = __import__("json").loads((dest / "dati.json").read_text(encoding="utf-8"))
verifica("web app costruita", ((dest / "index.html").exists(), dati["oggi_lungo"], len(dati["offerte"]) >= 4), (True, "sabato 14 novembre", True))
ics = sorted((dest / "ics").glob("*.ics"))
verifica("calendario: un file per ogni scadenza futura", (len(ics) >= 2, "BEGIN:VEVENT" in ics[0].read_text(encoding="utf-8"), "DTSTART;VALUE=DATE:2026" in ics[0].read_text(encoding="utf-8")), (True, True, True))
riga_lunga = uscite._ics_piega("SUMMARY:" + "à" * 100)
verifica("calendario: righe piegate a 75 byte", max(len(x.encode("utf-8")) for x in riga_lunga.split("\r\n")) <= 75, True)

print("Radar dell'app (etichette)")
import shutil, subprocess, json as _json
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <radar-etichette>"):_js.index("// </radar-etichette>")]
    # Bolzano (35 min) con il nome a sinistra finirebbe sopra la tacca «20′» dell'anello (giro del 15/11).
    _prova_js = _pezzo + """
var C = 180, R = 146; function raggio(m) { return R * Math.sqrt(Math.min(m, 90) / 90); }
var ost = [20, 45, 90].map(function (m) { var y = C - raggio(m) - 4; return { x1: C + 4, x2: C + 4 + String(m).length * 5.9 + 10, y1: y - 10, y2: y + 3 }; });
var punti = [{ nome: "Bolzano", c: { minuti: 35 }, x: 228.6, y: 103.0, raggio: 12.4 },
             { nome: "Cornedo all'Isarco", c: { minuti: 42 }, x: 240.6, y: 100.8, raggio: 9.2 },
             { nome: "Merano", c: { minuti: 55 }, x: 191.5, y: 66.4, raggio: 9.2 }];
etichetteRadar(punti, ost, 360);
var b = punti[0], e = b.etichetta, w = b.testo.length * 5.9 + 4;
var x1 = e ? (e.ancora === "start" ? e.x : e.ancora === "end" ? e.x - w : e.x - w / 2) : 0;
var sopra = e ? ost.some(function (t) { return t.x1 < x1 + w && t.x2 > x1 && t.y1 < e.y + 3 && t.y2 > e.y - 10; }) : false;
console.log(JSON.stringify({ sopra: sopra, nomi: ["Primiero San Martino di Castrozza", "Madonna di Campiglio", "Cornedo all'Isarco", "San Candido", "Pieve di Bono"].map(nomeCorto) }));
"""
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("radar: il nome di Bolzano non copre la tacca dei 20 minuti", _ris["sopra"], False)
    verifica("radar: nomi brevi senza «San» lasciato a metà", _ris["nomi"],
             ["Primiero", "Campiglio", "Cornedo", "San Candido", "Pieve di Bono"])
else:
    print("  --  node non c'è: prove del radar saltate")

print("\nRevisione del 17/11 (sera)")
# 17/11: Schloss Moos («Seniorenwohnheim») risultava «Disabilità o sociale»: il testo nomina la
# Sozialgenossenschaft che gestisce la casa, ma il posto di lavoro è una casa di riposo.
fonte_moos = {"nome": "Moos", "tipo": "pagina", "affidabilita": "struttura", "datore": "Seniorenwohnheim Schloss Moos", "zona": "Vipiteno"}
a_moos, _ = motore._costruisci({"url": "https://jobs.it/moos", "titolo": "Freiberufliche Tätigkeit in der Pflege (Krankenpfleger/in)"},
                               "Sozialgenossenschaft Vinzenz sucht Krankenpfleger/in freiberuflich, auch Nachtdienste." + RIEMP,
                               None, fonte_moos, CFG, COMUNI, OGGI, [])
verifica("struttura: il nome «Seniorenwohnheim» vale più della cooperativa citata nel testo", a_moos["struttura"], "RSA o casa di riposo")
fonte_camp = {"nome": "ASUIT", "tipo": "pagina", "affidabilita": "ente", "datore": "ASUIT (Trentino)", "zona": "Madonna di Campiglio"}
a_camp, _ = motore._costruisci({"url": "https://asuit.it/slp", "titolo": "Incarichi libero-professionali infermieri – stagione invernale"},
                               "Incarichi stagionali per il soccorso traumatologico di Campiglio." + RIEMP,
                               None, fonte_camp, CFG, COMUNI, OGGI, [])
verifica("struttura: «stagionale» detto dal testo resta (dice com'è il lavoro)", a_camp["struttura"], "Stagionale o turistico")
# 17/11: gli annunci scritti a mano (graduatoria ASDAA/SABES, selezioni ASUIT, KOS «centro di riabilitazione»)
# non vengono riletti e restavano senza tipo: sparivano dai filtri dell'app.
mem_t = {"m": {"id": "m", "titolo": "Graduatoria permanente infermieri", "datore": "ASDAA / SABES", "origine": "manuale",
               "struttura": None, "scadenza": "2027-01-31", "primo_visto": "2026-11-12", "ultimo_visto": "2026-11-12", "punteggio": 37, "cambi": []},
         "k": {"id": "k", "titolo": "Infermiere/a", "datore": "Paziente privato", "origine": "manuale",
               "struttura": None, "scadenza": None, "primo_visto": "2026-11-12", "ultimo_visto": "2026-11-12", "punteggio": 37, "cambi": []}}
esito_t = motore.aggiorna_memoria(mem_t, [], set(), set(), set(), OGGI, CFG)
verifica("struttura: anche agli annunci a mano la dice il nome del datore", (mem_t["m"]["struttura"], mem_t["k"]["struttura"]),
         ("Ospedale o azienda sanitaria", None))
verifica("struttura completata: non è un aggiornamento", esito_t["aggiornati"], [])
# 19/11: OPI Trento, Vannetti «l'avviso è… in calce alla pagina»: la diagnostica dei PDF mancanti
# mostrava solo le icone del sito (<link rel="icon">), quindi non diceva dove sta l'avviso.
_html_d = ("<html><head><link rel='icon' href='https://opi.tn.it/wp-content/uploads/2019/05/favicon.jpg'></head><body>"
           "<article><p>L'avviso è pubblicato sul sito e in calce alla pagina.</p>"
           "<a href='https://www.apspvannetti.it/Albo-pretorio/Avvisi/Incarichi-infermieri'>Incarichi infermieri</a>"
           "<a href='https://www.facebook.com/sharer.php?u=x'>Condividi</a><a href='/chi-siamo/'>Chi siamo</a></article></body></html>")
verifica("PDF mancanti: niente icone, sì al link dell'avviso su un altro sito",
         [x[2] for x in estrai.allegati_dubbi(_html_d, "https://opi.tn.it/a-p-s-p-c-vannetti-2-copy/")],
         ["https://www.apspvannetti.it/Albo-pretorio/Avvisi/Incarichi-infermieri"])
# 20/11: OPI Trento, Vannetti P.IVA: tre riquadri «scarica il pdf» (avviso e proroga) ma nessun PDF trovato:
# l'indirizzo sta in un attributo insolito o nello script del visualizzatore, non in href/src.
_html_v = ("<html><head><link rel='icon' href='https://opi.tn.it/x.ico'></head><body><article><h1>Vannetti – liberi professionisti</h1>"
           "<p>L'avviso è pubblicato in calce alla pagina.</p>"
           "<div class='pdf-box' data-source='https://opi.tn.it/wp-content/uploads/2026/10/Avviso-incarichi-LP-infermieri.pdf'>"
           "<span class='btn'>scarica il pdf</span></div>"
           "<script>var v={\"file\":\"https:\\/\\/opi.tn.it\\/wp-content\\/uploads\\/2026\\/11\\/PROROGA-termini.pdf\"};</script>"
           "<div data-x='/wp-content/uploads/2026/10/informativa-privacy.pdf'></div></article></body></html>")
verifica("PDF nel codice: avviso in un attributo insolito e proroga nello script, niente informativa",
         [x["url"] for x in estrai.leggi_pagina(_html_v, "https://opi.tn.it/a-p-s-p-c-vannetti-2-copy/")["pdf"]],
         ["https://opi.tn.it/wp-content/uploads/2026/10/Avviso-incarichi-LP-infermieri.pdf",
          "https://opi.tn.it/wp-content/uploads/2026/11/PROROGA-termini.pdf"])
verifica("PDF nel codice: la diagnostica elenca quelli lasciati fuori per il nome",
         estrai.pdf_scartati_nel_codice(_html_v, "https://opi.tn.it/v/"), ["https://opi.tn.it/wp-content/uploads/2026/10/informativa-privacy.pdf"])
_html_v2 = ("<div data-a='https://opi.tn.it/wp-content/uploads/2025/10/STAMPED20261016131231-DET_304_26_dd_15_10_Allegato_signed.pdf'></div>"
            "<div data-a='https://opi.tn.it/wp-content/uploads/2025/10/DET_294_26_dd__09_10_Allegato_domanda.pdf'></div>"
            "<div data-a='https://opi.tn.it/wp-content/uploads/2025/10/Determinato_allegato.pdf'></div>")
verifica("PDF nel codice: l'allegato di una determinazione è l'avviso (la domanda no)",
         [x["url"].rsplit("/", 1)[-1] for x in estrai.leggi_pagina(_html_v2, "https://opi.tn.it/v/")["pdf"]],
         ["STAMPED20261016131231-DET_304_26_dd_15_10_Allegato_signed.pdf"])
verifica("PDF nel codice: link normali hanno la precedenza",
         [x["url"] for x in estrai.leggi_pagina("<article><a href='/a/bando.pdf'>Bando</a><script>'https://x.it/avviso2.pdf'</script></article>",
                                                "https://opi.tn.it/p/")["pdf"]], ["https://opi.tn.it/a/bando.pdf"])
_html_b = ("<html><body><article><p>Avviso in calce.</p><div class='wpfd-file' data-id='77'><span>scarica il pdf</span></div>"
           "<button onclick='apri(77)'>Download</button></article></body></html>")
verifica("PDF mancanti: i pulsanti «scarica il pdf» senza indirizzo sono descritti",
         [x[:2] for x in estrai.allegati_dubbi(_html_b, "https://opi.tn.it/v/")], [["span", "scarica il pdf"], ["button", "Download"]])
verifica("PDF mancanti: si vedono gli attributi del pulsante",
         [x[2] for x in estrai.allegati_dubbi(_html_b, "https://opi.tn.it/v/")],
         ["div[class=wpfd-file; data-id=77] ↑ article[]", "onclick=apri(77) ↑ article[]"])
# 19/11: sei offerte in P.IVA scritte a mano (Italiassistenza ×2, Cerba, ParaMedica, IQVIA, Privatassistenza)
# erano senza tipo: il nome non lo dice, ma lo dicono il titolo («assistenza domiciliare», «RSA»)
# o l'elenco Strutture di Michael («Italiassistenza – Assistenza domiciliare»). Sparivano dal filtro «Domiciliare».
_el = [("italiassistenza", "Assistenza domiciliare"), ("cerba healthcare", "Prelievi e ambulatori"), ("paramedica", "Agenzia per RSA")]
_ss = lambda t, d: motore.struttura_senza_lettura({"titolo": t, "datore": d}, _el)
verifica("struttura a mano: dall'elenco Strutture (nome con spa)", _ss("Infermiere/a con partita IVA a Trento", "Italiassistenza spa"), "Domiciliare")
verifica("struttura a mano: dall'elenco Strutture (nome tra parentesi)", _ss("Infermiere P.IVA (TN)", "CHC Italy (Cerba HealthCare)"), "Clinica o ambulatorio")
verifica("struttura a mano: dal titolo (domiciliare)", _ss("Infermiere per attività domiciliari", "IQVIA Solutions Italy"), "Domiciliare")
verifica("struttura a mano: dal titolo (RSA)", _ss("Infermieri RSA zona Rovereto", "Ditta X"), "RSA o casa di riposo")
verifica("struttura a mano: nome simile ma diverso non conta", _ss("Infermiere/a", "Italia Servizi"), None)
verifica("struttura a mano: il nome del datore vince sull'elenco", _ss("Infermiere/a", "APSP Italiassistenza"), "RSA o casa di riposo")
verifica("elenco Strutture vero: Italiassistenza è domiciliare",
         dict(motore.tipi_dall_elenco(motore.RADICE / "data" / "strutture.csv")).get("italiassistenza"), "Assistenza domiciliare")
# 17/11: Fondazione Pitsch, due annunci diversi (graduatoria 2025 e ricerca di personale): quello mostrato
# non aveva né email né tipo di struttura, che il doppione nascosto aveva (personal@pitsch.it).
m8 = {"g": {"id": "g", "titolo": "Fondazione Pitsch cerca infermieri/e", "datore": "Fondazione Pitsch", "zona": "Merano", "email": None,
            "struttura": None, "compenso": None, "scadenza": None, "pubblicato": "2025-08-01", "punteggio": 30, "primo_visto": "2026-11-13",
            "fonte": "OPI Bolzano", "avvisi": []},
      "p": {"id": "p", "titolo": "Fondazione Pitsch cerca personale", "datore": "Fondazione Pitsch", "zona": "Merano", "email": "personal@pitsch.it",
            "struttura": "RSA o casa di riposo", "compenso": "30 €/h", "scadenza": None, "pubblicato": "2025-06-01", "punteggio": 30,
            "primo_visto": "2026-11-13", "fonte": "OPI Bolzano", "avvisi": []}}
motore.segna_doppioni(m8, OGGI)
verifica("stesso datore: email e struttura passano all'annuncio mostrato, il compenso no",
         (m8["p"].get("doppione_di"), m8["g"]["email"], m8["g"]["struttura"], m8["g"]["compenso"]),
         ("g", "personal@pitsch.it", "RSA o casa di riposo", None))
verifica("stesso datore: l'avviso dice da dove viene l'email", any(x.startswith(motore.AVVISO_DAL_DATORE) for x in m8["g"]["avvisi"])
         if hasattr(motore, "AVVISO_DAL_DATORE") else False, True)
motore.segna_doppioni(m8, OGGI)
verifica("stesso datore: l'avviso non si ripete a ogni giro", sum("stesso datore" in x for x in m8["g"]["avvisi"]), 1)

print("Revisione del 18/11 sera")
# 18/11: ASUIT ha scartato «AVVISO DI SELEZIONE PUBBLICA … INCARICHI LIBERO PROFESSIONA…» come «non riguarda infermieri»,
# ma lo scarto teneva solo 90 lettere e nessun indirizzo, e nei giri dopo non compariva più in diagnostica:
# impossibile capire se era un avviso per medici o un errore del Radar.
_tit_lp = ("AVVISO DI SELEZIONE PUBBLICA SELEZIONE PER IL CONFERIMENTO DI INCARICHI LIBERO PROFESSIONALI "
           "A MEDICI SPECIALISTI IN ANESTESIA PER LE ESIGENZE DELL'OSPEDALE DI CLES")
_el_lp = f'<html><body><ul><li><a href="https://asl.it/bandi/lp-medici">{_tit_lp}</a></li></ul></body></html>'
_f_lp = {"nome": "ASL", "tipo": "elenco", "url": "https://asl.it/bandi", "affidabilita": "ufficiale",
         "parole_link": ["libero profession", "infermier"]}
_rete_lp = ReteFinta({"https://asl.it/bandi": _el_lp,
                      "https://asl.it/bandi/lp-medici": art(_tit_lp, "Incarichi a medici anestesisti. " + "Requisiti: specializzazione. " * 20)})
_st_lp, _di_lp = {}, {}
motore.raccogli_fonte(_f_lp, _rete_lp, CFG, COMUNI, OGGI, {}, _st_lp, _di_lp)
_sc_lp = next(iter(_st_lp.get("scarti", {}).values()), {})
verifica("scarto: si ricorda l'indirizzo", _sc_lp.get("u"), "https://asl.it/bandi/lp-medici")
verifica("scarto: si ricorda il titolo intero", "MEDICI" in (_sc_lp.get("tl") or ""), True)
_di_lp2 = {}
motore.raccogli_fonte(_f_lp, _rete_lp, CFG, COMUNI, OGGI, {}, _st_lp, _di_lp2)
verifica("scarto ricordato: resta visibile in diagnostica con indirizzo",
         [(x[1], x[2]) for x in _di_lp2["ASL"].get("gia_scartati", [])], [(_sc_lp.get("m"), "https://asl.it/bandi/lp-medici")])

print("\nSentinella (posta personale)")
from datetime import date as _d
from sentinella import regole as _sr
_oggi = _d(2026, 11, 17)
verifica("airbnb prenotazione", _sr.categoria("Airbnb <automated@airbnb.com>", "Prenotazione confermata - Luca arriva il 3 dic", ""), "airbnb")
verifica("booking cancellazione", _sr.categoria("Booking.com <noreply@booking.com>", "Cancellazione prenotazione 123", "", True), "booking")
verifica("bolletta dolomiti energia", _sr.categoria("Dolomiti Energia <info@dolomitienergia.it>", "La tua bolletta di novembre", "scadenza 05/12/2026 importo € 84,30", True), "energia")
verifica("pubblicita luce scartata", _sr.categoria("Enel <promo@enel.it>", "Offerta speciale: 20% di sconto", "", True), None)
verifica("newsletter qualsiasi scartata", _sr.categoria("Zalando <news@zalando.it>", "Novità della settimana", "", True), None)
verifica("appuntamento", _sr.categoria("Studio dentistico <x@y.it>", "Promemoria appuntamento", ""), "appuntamento")
verifica("scadenza bollo", _sr.categoria("ACI <a@aci.it>", "Bollo auto in scadenza", ""), "scadenza")
verifica("date con etichetta", _sr.date_trovate("Check-in 3 dicembre 2026, check-out 06/12/2026", _oggi), [(_d(2026,12,3), "Check-in"), (_d(2026,12,6), "Check-out")])
verifica("data passata ignorata", _sr.date_trovate("scadenza 01/10/2026", _oggi), [])
verifica("importo", _sr.importo("Totale da pagare € 84,30 entro"), "84,30 €")

# Esiti scritti a mano: vincono sulla lettura automatica finché la struttura non scrive di nuovo.
from radar import invio as _inv
_tm = Path(tempfile.mkdtemp()) / "esiti.json"
_tm.write_text('{"_nota": "x", "s:a": {"esito": "più avanti", "aggiornato": "2026-11-18", "prossimo": "CV inviato"}}', encoding="utf-8")
verifica("esiti a mano: letti e senza le note", _inv.esiti_manuali(_tm), {"s:a": {"esito": "più avanti", "aggiornato": "2026-11-18", "prossimo": "CV inviato"}})
_orig = _inv.esiti_manuali
_inv.esiti_manuali = lambda percorso=None: _orig(_tm)
_c = {"s:a": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-11-18", "testo": "Al momento non abbiamo bisogno"}], "mie_risposte": [{"data": "2026-11-18"}]}}
_r = _inv.resoconto([{"chiave": "s:a", "nome": "A", "comune": "Mori", "minuti": 45}], {}, _c, CFG)[0]
verifica("esiti a mano: esito, prossimo passo e mia risposta", (_r["esito"], _r["prossimo"], _r["mia_risposta_il"]), ("più avanti", "CV inviato", "2026-11-18"))
_c["s:a"]["risposte"].append({"data": "2026-11-20", "testo": "Siamo interessati"})
_r = _inv.resoconto([{"chiave": "s:a", "nome": "A", "comune": "Mori", "minuti": 45}], {}, _c, CFG)[0]
# Dal 09/12 il passo dice che è arrivata una risposta nuova (prima restava vuoto).
verifica("esiti a mano: nuova risposta dopo l'aggiornamento li sospende", (_r["esito"] != "più avanti", _r["prossimo"]),
         (True, "Nuova risposta del 20/11, letta in automatico come «sì» (prima era «più avanti»): leggila e, se serve, correggi l'esito."))
# 21/11: Casa Laner restava «Tocca a te: compila il modulo» (esito del 18/11) anche dopo che Michael aveva risposto il 21/11.
_tm.write_text('{"s:b": {"esito": "da fare", "aggiornato": "2026-11-18", "prossimo": "Compila il loro modulo."}}', encoding="utf-8")
_cb = {"s:b": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-11-18", "testo": "le chiediamo di compilare l'apposito modulo"}],
               "mie_risposte": [{"data": "2026-11-21"}]}}
_r = _inv.resoconto([{"chiave": "s:b", "nome": "B"}], {}, _cb, CFG)[0]
verifica("esiti: «da fare» già fatto quando Michael ha risposto dopo", (_r["esito"], _r["prossimo"]),
         ("hai risposto", "Hai risposto il 21/11: ora tocca a loro. Passo scritto il 18/11: Compila il loro modulo."))
_cb["s:b"]["mie_risposte"] = [{"data": "2026-11-18"}]
_r = _inv.resoconto([{"chiave": "s:b", "nome": "B"}], {}, _cb, CFG)[0]
verifica("esiti: risposta di Michael dello stesso giorno, il passo resta", (_r["esito"], _r["prossimo"]), ("da fare", "Compila il loro modulo."))
_tm.write_text('{}', encoding="utf-8")
_cb["s:b"]["mie_risposte"] = [{"data": "2026-11-19"}]
_r = _inv.resoconto([{"chiave": "s:b", "nome": "B"}], {}, _cb, CFG)[0]
verifica("esiti: «da fare» letto in automatico, Michael ha risposto dopo", (_r["esito"], _r["prossimo"]),
         ("hai risposto", "Hai risposto il 19/11: ora tocca a loro."))
# 24/11: Città Azzurra («può inviarci gentilmente un CV…?») era solo «Interessati», senza passo: la richiesta del CV
# non compariva tra le cose da fare. Griesfeld («Potrebbe inviarci il curriculum») era «Più avanti» anche dopo il CV di Michael.
_cc = {"s:c": {"inviata_il": "2026-11-22", "risposte": [{"data": "2026-11-23", "testo": "Gentile sig. Panico,\npuò inviarci gentilmente un CV per valutare un possibile colloquio\nconoscitivo?"}]}}
_r = _inv.resoconto([{"chiave": "s:c", "nome": "C"}], {}, _cc, CFG)[0]
verifica("esiti: CV chiesto e non ancora mandato è da fare", (_r["esito"], _r["prossimo"]),
         ("da fare", "Ti hanno chiesto il CV il 23/11: se non l'hai ancora mandato, rispondi alla loro email con il CV."))
_cc["s:c"]["mie_risposte"] = [{"data": "2026-11-23", "allegato": "CV_Michael.pdf"}]
_r = _inv.resoconto([{"chiave": "s:c", "nome": "C"}], {}, _cc, CFG)[0]
verifica("esiti: CV chiesto e mandato, tocca a loro", (_r["esito"], _r["prossimo"]),
         ("hai risposto", "Hai risposto il 23/11 con il CV: ora tocca a loro."))
_cc["s:c"]["risposte"] = [{"data": "2026-11-23", "testo": "Grazie per averci inviato il curriculum, la terremo presente."}]
_cc["s:c"].pop("mie_risposte")
verifica("esiti: CV già ricevuto non è una richiesta",
         _inv.resoconto([{"chiave": "s:c", "nome": "C"}], {}, _cc, CFG)[0]["esito"] != "da fare", True)
_tm.write_text('{"s:c": {"esito": "più avanti", "aggiornato": "2026-11-23", "prossimo": "CV inviato il 23/11."}}', encoding="utf-8")
_cc["s:c"]["risposte"] = [{"data": "2026-11-23", "testo": "Potrebbe inviarci il curriculum"}]
_r = _inv.resoconto([{"chiave": "s:c", "nome": "C"}], {}, _cc, CFG)[0]
verifica("esiti: con l'esito scritto a mano la richiesta del CV non cambia nulla", (_r["esito"], _r["prossimo"]), ("più avanti", "CV inviato il 23/11."))
verifica("richiesta del CV: frasi vere", [bool(_inv.RE_CHIEDE_CV.search(t)) for t in (
    "Potrebbe inviarci il curriculum", "chiediamo gentilmente l'invio di un cv.", "Le chiediamo gentilmente di trasmetterci il Suo curriculum vitae.",
    "se ci gira il suo curriculum lo consideriamo", "può inviarmi un curriculum?", "Abbiamo ricevuto il suo CV", "Grazie per averci inviato il CV")],
    [True, True, True, True, True, False, False])
_inv.esiti_manuali = _orig

# Allarmi: un bando ASUIT sui centri traumatologici fa scattare l'allarme una volta sola; altri siti no.
from radar import uscite as _usc
_cfg_al = {"allarmi": [{"nome": "Trauma", "siti": ["asuit.tn.it"], "parole": ["traumatolog", "campiglio"]}]}
_mem = {"a1": {"titolo": "Avviso incarichi libero professionali infermieri centri traumatologici", "url": "https://www.asuit.tn.it/bandi-concorsi/x"},
        "a2": {"titolo": "Infermiere centro traumatologico", "url": "https://www.indeed.it/x"},
        "a3": {"titolo": "Concorso infermieri", "url": "https://www.asuit.tn.it/bandi-concorsi/y"},
        "a4": {"titolo": "Centro traumatologico Campiglio", "url": "https://www.asuit.tn.it/z", "sparito_dal": "2026-01-01"}}
verifica("allarmi: solo il bando giusto dal sito giusto", [x["id"] for x in _usc.trova_allarmi(_mem, _cfg_al)], ["a1"])
verifica("allarmi: bando scaduto ignorato", _usc.trova_allarmi({"s": {"titolo": "centri traumatologici", "url": "https://www.asuit.tn.it/s", "scadenza": "2020-01-01"}}, _cfg_al), [])
verifica("allarmi: non si ripetono", _usc.trova_allarmi(_mem, _cfg_al, {"Trauma": ["a1"]}), [])
_o, _t, _p = _usc.componi_allarme(_usc.trova_allarmi(_mem, _cfg_al))
verifica("allarmi: oggetto riconoscibile", _o.startswith("⚠️ ALLARME Radar: Trauma"), True)

# 22/11 sera: l'avviso invernale di Campiglio/Sèn Jan l'anno scorso è uscito anche su OPI Trento (pagina del 07/01),
# ma l'allarme guardava solo asuit.tn.it. Aggiungendo OPI, la pagina vecchia di gennaio (senza scadenza, «datata»)
# non deve far scattare l'allarme, e un bando visto su due siti (doppione) deve dare un allarme solo.
_cfg_al2 = {"giorni_annuncio_datato": 120,
            "allarmi": [{"nome": "Trauma", "siti": ["asuit.tn.it", "opi.tn.it"], "parole": ["traumatolog", "campiglio"]}]}
_oggi_al = date.today()
_mem2 = {"vecchio": {"titolo": "Avviso incarichi libero professionali infermieri ambulatori traumatologici Campiglio",
                     "url": "https://opi.tn.it/avviso-x/", "pubblicato": (_oggi_al - timedelta(days=300)).isoformat()},
         "nuovo": {"titolo": "Avviso incarichi libero professionali infermieri ambulatori traumatologici Campiglio",
                   "url": "https://opi.tn.it/avviso-y/", "pubblicato": _oggi_al.isoformat()},
         "copia": {"titolo": "SLP 20/26 centri traumatologici", "url": "https://www.asuit.tn.it/bandi-concorsi/slp",
                   "doppione_di": "nuovo"}}
verifica("allarmi: pagina OPI nuova sì, vecchia «datata» no, doppione no",
         [x["id"] for x in _usc.trova_allarmi(_mem2, _cfg_al2)], ["nuovo"])
verifica("allarmi: bando già segnalato, la sua copia su un altro sito non ripete l'allarme",
         _usc.trova_allarmi({"copia": {**_mem2["copia"], "doppione_di": None},
                             "nuovo": {**_mem2["nuovo"], "doppione_di": "copia"}}, _cfg_al2, {"Trauma": ["nuovo"]}), [])

# 20/11: primo avviso vero di Indeed («Infermieri ParaMedica srl Asiago, Veneto»): la diagnostica diceva solo
# «candidati 1, accettati 0», senza dire che cosa era stato scartato e perché.
_tmp_av = Path(tempfile.mkdtemp())
motore.FILE_ANNUNCI, motore.FILE_FONTI, motore.CARTELLA_REPORT = _tmp_av / "a.json", _tmp_av / "f.json", _tmp_av / "r"
motore.FILE_DIAGNOSTICA = _tmp_av / "d.json"
_cfg_av = dict(cfg5)
_cfg_av["fonti"], _cfg_av["feed_google_alerts"], _cfg_av["esplora"] = [], [], []
_av = {"Indeed": [{"url": "https://it.indeed.com/viewjob?jk=1", "titolo": "Infermieri",
                   "sommario": "Infermieri ParaMedica srl Asiago, Veneto"},
                  {"url": "https://it.indeed.com/viewjob?jk=2", "titolo": "Infermiere/a con partita IVA",
                   "sommario": "Infermiere/a con partita IVA Italiassistenza Trento, Trentino-Alto Adige"}]}
motore.giro(_cfg_av, ReteFinta({}), date(2026, 11, 20), registra=muto, avvisi=_av)
_d_av = motore.leggi_json(motore.FILE_DIAGNOSTICA, {})["fonti"]["Avvisi email – Indeed"]
verifica("avvisi email: la diagnostica dice cosa è stato scartato e perché",
         (_d_av["accettati"], [x[:2] for x in _d_av["scartati"]]),
         (1, [["Infermieri ParaMedica srl Asiago, Veneto", "fuori regione"]]))

# 21/11: Coop SOS (Indeed, Bolzano) era tra le novità senza datore: titolo «Infermiera / Infermiere Professionale»
# e basta, anche se l'oggetto dell'email diceva «… presso Coop SOS» e il riassunto «… Coop SOS Bolzano - Bozen».
_html_sos = ("<table><tr><td><a href='https://cts.indeed.com/v3/abc'>Infermiera / Infermiere Professionale</a>"
             "<div>Coop SOS</div><div>Bolzano - Bozen, Trentino-Alto Adige</div></td></tr></table>")
_sos = posta.annunci_da_avviso(_html_sos, ["infermier"], {}, "Infermiera / Infermiere Professionale presso Coop SOS")
verifica("avvisi dei portali: il datore dall'oggetto «… presso X» se il riassunto lo conferma",
         [x.get("datore") for x in _sos], ["Coop SOS"])
verifica("avvisi dei portali: oggetto di un altro annuncio, nessun datore",
         [x.get("datore") for x in posta.annunci_da_avviso(_html_sos, ["infermier"], {}, "Cuoco presso Hotel Alpi")], [None])
verifica("avvisi dei portali: datore che il riassunto non conferma, nessun datore",
         [x.get("datore") for x in posta.annunci_da_avviso(_html_sos, ["infermier"], {}, "Infermiera / Infermiere Professionale presso Clinica X")], [None])
_av2 = {"Indeed": [{**_sos[0], "id": "sos1"}]}
motore.giro(_cfg_av, ReteFinta({}), date(2026, 11, 21), registra=muto, avvisi=_av2)
_a_sos = motore.leggi_json(motore.FILE_ANNUNCI, {}).get("sos1") or {}
verifica("avvisi email: il datore dell'avviso arriva nell'annuncio", (_a_sos.get("datore"), _a_sos.get("zona")), ("Coop SOS", "Bolzano"))

# 22/11: l'unica novità del giorno (Indeed) aveva il datore tutto in maiuscolo, come lo scrive l'oggetto
# dell'email: «CITTA' AZZURRA SOC. COOP. BOLZANO». Sul telefono si legge male; «CITTA'» è «Città».
_html_ca = ("<table><tr><td><a href='https://cts.indeed.com/v3/xyz'>infermiere/a</a>"
            "<div>CITTA' AZZURRA SOC. COOP. BOLZANO</div><div>39100 Bolzano - Bozen</div></td></tr></table>")
verifica("avvisi dei portali: datore in maiuscolo riscritto leggibile",
         [x.get("datore") for x in posta.annunci_da_avviso(_html_ca, ["infermier"], {}, "infermiere/a presso CITTA' AZZURRA SOC. COOP. BOLZANO")],
         ["Città Azzurra Soc. Coop. Bolzano"])
# 22/11 sera: nell'app la novità si leggeva «infermiere/a», minuscolo come nel link di Indeed.
verifica("avvisi dei portali: il titolo comincia con la maiuscola",
         [x["titolo"] for x in posta.annunci_da_avviso(_html_ca, ["infermier"], {}, "")], ["Infermiere/a"])
# 24/11: unica novità del giorno «INFERMIERE M/F» di «Cerba Healthcare Corporate Servicelab S.R.L» (il punto finale della sigla tolto).
_html_cb = ("<table><tr><td><a href='https://cts.indeed.com/v3/abc'>INFERMIERE M/F</a>"
            "<div>CERBA HEALTHCARE CORPORATE SERVICELAB S.R.L.</div><div>Provincia di Trento, Trentino-Alto Adige</div></td></tr></table>")
_cb_av = posta.annunci_da_avviso(_html_cb, ["infermier"], {}, "INFERMIERE M/F presso CERBA HEALTHCARE CORPORATE SERVICELAB S.R.L.")
verifica("avvisi dei portali: titolo in maiuscolo leggibile, sigle intatte", [(x["titolo"], x.get("datore")) for x in _cb_av],
         [("Infermiere M/F", "Cerba Healthcare Corporate Servicelab S.R.L.")])
verifica("avvisi dei portali: titoli in maiuscolo di una parola o con (m/w/d)",
         [x["titolo"] for x in posta.annunci_da_avviso("<a href='https://it.indeed.com/x'>INFERMIERE</a><a href='https://it.indeed.com/y'>KRANKENPFLEGER (M/W/D)</a>",
                                                       ["infermier", "krankenpfleg"], {})], ["Infermiere", "Krankenpfleger (M/W/D)"])
verifica("nome leggibile: nomi già scritti bene restano uguali",
         [estrai.nome_leggibile(x) for x in ("Coop SOS", "ParaMedica srl", "INPS", None)], ["Coop SOS", "ParaMedica srl", "INPS", None])

# 22/11: INPS Bolzano aveva la PEC «direzione.provinciale.bolzano@postacert.i» (presa dal PDF, dove l'indirizzo
# va a capo); poco più avanti lo stesso PDF la scrive intera. Una PEC monca porterebbe una lettera nel vuoto.
verifica("email: indirizzo spezzato a capo, vale quello intero",
         estrai.trova_email("a mezzo PEC all'indirizzo direzione.provinciale.bolzano@postacert.i nps.gov.it. "
                            "Inviare a direzione.provinciale.bolzano@postacert.inps.gov.it entro il 26/12."),
         {"email": None, "pec": "direzione.provinciale.bolzano@postacert.inps.gov.it"})
verifica("email: indirizzo spezzato e mai scritto intero, meglio nessuno",
         estrai.trova_email("PEC: direzione.provinciale.bolzano@postacert.i nps.gov.it"), {"email": None, "pec": None})

# 23/11: nelle risposte vere resta il messaggio di Michael citato sotto, con intestazioni che la regola non
# riconosceva: «Il giorno … Michael Panico <» spezzata su due righe (Città Azzurra), «From:» di Outlook (Chiesa
# Serena), «Da "Michael Panico"» senza due punti (Borgo), la lettera incollata senza intestazione (Casa Laner).
verifica("posta: citazione con intestazione su due righe",
         posta.taglia_citazione("Può inviarci un CV?\n\nIl giorno dom 22 nov 2026 alle ore 15:51 Michael Panico <\ninfermiere@x.it> ha scritto:\n\nSono disponibile da subito."),
         "Può inviarci un CV?")
verifica("posta: citazione di Outlook «From:» e «Da \"…\"»",
         [posta.taglia_citazione(t) for t in ("Domani alle 10?\n________________________________\nFrom: Michael Panico <a@x.it>\nSent: …",
                                             "Saluti\n\nDa \"Michael Panico\" a@x.it\n\nA b@x.it\n\nSarei disponibile martedì")],
         ["Domani alle 10?", "Saluti"])
verifica("posta: la lettera di Michael incollata sotto senza intestazione",
         posta.taglia_citazione("Le chiediamo di compilare il modulo.\nCordiali saluti\nBuongiorno,\n\nmi chiamo Michael Panico e sono un infermiere iscritto all'OPI."),
         "Le chiediamo di compilare il modulo.\nCordiali saluti")
# 23/11: Città Azzurra chiedeva solo il CV, ma la lettura dava «libera professione» (dalla firma
# «C.F./P.Iva/St.Nr./MwSt – 01493930216») e «da subito» (dalla nota legale «cancellare il messaggio subito dopo»).
_citta_azzurra = ("Gentile sig. Panico,\npuò inviarci gentilmente un CV per valutare un possibile colloquio\nconoscitivo?\nCordiali saluti\n\n"
                  "Soc. Coop. Città Azzurra\n*C.F./P.Iva/St.Nr./MwSt – 01493930216 *\n\n"
                  "Questo documento è indirizzato esclusivamente al destinatario. Tutte le\ninformazioni sono soggette a\nriservatezza secondo i termini del D.Lgs. 196/2003. "
                  "Se avesse ricevuto per errore questo messaggio, La\npreghiamo di contattare il mittente e di\ncancellare il messaggio subito dopo.\n\n"
                  "Wer diese Mitteilung irrtuemlicherweise erhaelt ist\ngebeten uns umgehend zu informieren")
verifica("resoconto: firma e nota legale non dicono rapporto né data",
         {k: invio.leggi_esito(_citta_azzurra)[k] for k in ("esito", "rapporto", "da_quando")},
         {"esito": "sì", "rapporto": None, "da_quando": None})
verifica("resoconto: «da subito» detto davvero resta",
         invio.leggi_esito("Cerchiamo infermieri in libera professione da subito.\n\nLe informazioni contenute in questo messaggio sono riservate.")["da_quando"], "da subito")

# 23/11: l'avviso Indeed di IQVIA diceva solo «Provincia di Trento, Trentino-Alto Adige»: nell'app «Zona non
# riconosciuta», come se potesse essere fuori regione. Il comune resta n.d. (niente minuti inventati), ma si dice la provincia.
_iq = motore._costruisci({"titolo": "IQVIA Italia Infermiere per attività domiciliari", "url": "https://cts.indeed.com/v3/x",
                          "sommario": "IQVIA Italia Infermiere per attività domiciliari IQVIA Solutions Italy srl Provincia di Trento, Trentino-Alto Adige"},
                         "", None, _fa, CFG, COMUNI, OGGI, [])[0]
verifica("zona: solo la provincia, comune n.d.", (_iq["zona"], [x for x in _iq["avvisi"] if "ona" in x]),
         (None, ["Zona: provincia di Trento, comune non indicato"]))

# 24/11: per Cerba (Indeed, «Provincia di Trento») l'email diceva «zona n.d.» e l'app «zona n.d.», anche se
# l'avviso nella scheda diceva già la provincia: si perdeva l'informazione proprio nel riassunto che Michael legge.
_rg = motore._riga({**_iq, "punteggio": 26})
verifica("email: la provincia al posto di «zona n.d.»", uscite._dettagli(_rg),
         "contratto n.d., compenso n.d., provincia di Trento (comune n.d.)")
verifica("provincia: solo se manca il comune", (motore.provincia_senza_comune(_iq),
         motore.provincia_senza_comune({**_iq, "zona": "Trento"}), motore.provincia_senza_comune({"avvisi": []})), ("Trento", None, None))

# 24/11: la prima delle «5 migliori» (ASUIT Cles, 40 €/h) aveva il titolo tutto in maiuscolo, tagliato a metà
# parola («…DURANTE LA ST»): nell'email e nell'app si leggeva male. Sigle, numeri e nomi dei comuni restano.
_asuit_t = ("AVVISO DI SELEZIONE PUBBLICA PER IL CONFERIMENTO DI INCARICHI LIBERO PROFESSIONALI A INFERMIERI DA DESTINARE AL "
            "PERCORSO DI FAST TRACK ORTOPEDICO-TRAUMATOLOGICO PRESSO L’OSPEDALE DI CLES DURANTE LA STAGIONE INVERNALE 2026/2027")
verifica("titolo in maiuscolo: frase leggibile, comuni con la maiuscola",
         [estrai.titolo_leggibile_maiuscolo(t, COMUNI) for t in ("SC 03/26 AVVISO APERTO INFERMIERE CAVALESE",
          "INCARICHI A INFERMIERI PER MADONNA DI CAMPIGLIO E SEN JAN DI FASSA (ASUIT)", "Infermiere/a – part-time")],
         ["SC 03/26 Avviso aperto infermiere Cavalese",
          "Incarichi a infermieri per Madonna di Campiglio e Sen Jan di Fassa (ASUIT)", "Infermiere/a – part-time"])
verifica("titolo lungo: tagliato a fine parola, con i puntini",
         (len(estrai.taglia_titolo(_asuit_t)) <= 200, estrai.taglia_titolo(_asuit_t).endswith("DI CLES DURANTE LA…"), estrai.taglia_titolo("Breve")),
         (True, True, "Breve"))
_fp = {"nome": "ASUIT – bandi e concorsi", "tipo": "elenco", "url": "https://www.asuit.tn.it/bandi-concorsi", "affidabilita": "ufficiale"}
_as = motore._costruisci({"titolo": estrai.taglia_titolo(_asuit_t), "url": "https://www.asuit.tn.it/bandi-concorsi/avviso-15"},
                         "Incarichi libero professionali a infermieri presso l’Ospedale di Cles. Compenso orario 40 euro.", None, _fp, CFG, COMUNI, OGGI, [])[0]
verifica("annuncio: titolo in maiuscolo riscritto", _as["titolo"][:60], "Avviso di selezione pubblica per il conferimento di incarich")
verifica("annuncio: il comune nel titolo resta maiuscolo", "di Cles durante" in _as["titolo"], True)
# 25/11: l'unica novità (Indeed) era «INFERMIERE - Trento e provincia» di Sol spa: il titolo non era tutto
# in maiuscolo, quindi la regola del 24/11 non scattava. Anche i pezzi in maiuscolo dentro un titolo misto
# si riscrivono: parola del ruolo → frase; nomi di più parole («OPERA ROMANI», «EURAC RESEARCH») → nome leggibile.
# Sigle (ASUIT, CCNL AIOP, A.P.S.P.) e nomi singoli («Levico CURAE», «IQVIA Italia») restano come sono.
verifica("titolo misto: pezzi in maiuscolo riscritti",
         [estrai.titolo_leggibile_maiuscolo(t, COMUNI) for t in (
             "INFERMIERE - Trento e provincia", "Cercasi INFERMIERI a Trento",
             "A.P.S.P. “OPERA ROMANI” – Nomi TN – bando di concorso",
             "Study nurse @Bolzano – EURAC RESEARCH",
             "Fondo Ospedale della S.S. Trinità RESIDENZA PER ANZIANI ANNENBERG LACES – graduatoria",
             "A.P.S.P. “Levico CURAE” – Levico Terme (TN) – selezione", "IQVIA Italia Infermiere per attività domiciliari",
             "Personale infermieristico a tempo indeterminato (CCNL AIOP)", "INPS – Ricerca infermiere/a",
             "APSP di Primiero - Infermiere")],
         ["Infermiere - Trento e provincia", "Cercasi infermieri a Trento",
          "A.P.S.P. “Opera Romani” – Nomi TN – bando di concorso",
          "Study nurse @Bolzano – Eurac Research",
          "Fondo Ospedale della S.S. Trinità Residenza per anziani Annenberg Laces – graduatoria",
          "A.P.S.P. “Levico CURAE” – Levico Terme (TN) – selezione", "IQVIA Italia Infermiere per attività domiciliari",
          "Personale infermieristico a tempo indeterminato (CCNL AIOP)", "INPS – Ricerca infermiere/a",
          "APSP di Primiero - Infermiere"])

# 25/11: Casa Cristani (24/11) «Al momento non abbiamo necessità di ulteriore personale infermieristico; terremo
# comunque in debita considerazione la Sua disponibilità … per eventuali future esigenze»: Michael l'ha messa
# «più avanti», la lettura automatica diceva «no». Chi dice che terrà la disponibilità lascia una porta aperta;
# «coperto da personale dipendente» resta un no anche se promettono di ricontattare.
verifica("resoconto: «ora no, ma terremo la sua disponibilità» è più avanti",
         [invio.leggi_esito(t)["esito"] for t in (
             "Al momento non abbiamo necessità di ulteriore personale infermieristico; terremo comunque in debita "
             "considerazione la Sua disponibilità e la Sua proposta per eventuali future esigenze.",
             "Al momento non abbiamo bisogno, ma terremo presente la sua candidatura.",
             "Al momento il servizio infermieristico è coperto da personale dipendente. Terremo presente la sua disponibilità.",
             "Al momento non abbiamo necessità.")],
         ["più avanti", "più avanti", "no", "no"])

# 25/11 sera: le risposte di Benedetti («dai 7 ai 15 turni mensili per 8 h per un massimo di 195 h al mese») e
# Vannetti («un minimo di 60/80 ore/mese») davano turni «n.d.»: le ore al mese non si leggevano, né nelle
# risposte né negli avvisi. Per un libero professionista il monte ore mensile è il dato che decide il guadagno.
verifica("ore al mese: turni e massimo mensile (Benedetti)",
         invio.leggi_esito("Normalmente dai 7 ai 15 turni mensili per 8 h per un massimo di 195 h al mese.")["turni"],
         "7–15 turni/mese da 8 h, max 195 h/mese")
verifica("ore al mese: minimo con due cifre (Vannetti)",
         estrai.estrai_turni("Normalmente vengono indicate un minimo di 60/80 ore/mese.")[0], "min. 60–80 h/mese")
verifica("ore al mese: fino a … ore mensili",
         estrai.estrai_turni("per un impegno fino a 195 ore mensili")[1].get("ore_mese"), 195)
verifica("ore al mese: Monatsstunden", estrai.estrai_turni("ca. 120 Monatsstunden")[0], "120 h/mese")
verifica("ore al mese: uno stipendio mensile non sono ore", estrai.estrai_turni("2.229,40 euro lordi al mese")[0], None)
verifica("ore al mese: il punteggio non scende se c'è solo il monte ore",
         punteggio._turni(estrai.estrai_turni("minimo di 60 ore/mese")[1], "min. 60 h/mese")[0] >= 0.33, True)

# 25/11 sera: la pagina Martinsbrunn (Stiftung St. Elisabeth) ora elenca «Krankenpfleger/Krankenpflegerin (m/w/d)»
# ed è entrata tra le novità col titolo del sito «Karriere & Jobs - Stiftung St. Elisabeth», che non dice che c'è un
# posto da infermiere. Le pagine fisse con più offerte hanno il titolo scritto in config.yaml (regola del 14/11).
_cfg_fonti = {f["nome"]: f for f in yaml.safe_load(open(Path(__file__).resolve().parent.parent / "config.yaml", encoding="utf-8"))["fonti"]}
verifica("titolo fisso: Martinsbrunn dice che cercano un infermiere",
         "Krankenpfleger" in (_cfg_fonti["Martinsbrunn Merano – Job & Karriere"].get("titolo") or ""), True)

# 26/11: la conferma di Indeed «Candidatura inviata INFERMIERE - Trento e provincia Sol spa» (link apply.indeed.com/
# indeedapply/confirmemail) è entrata come novità del giorno, senza datore e doppione dell'annuncio Sol spa del 25/11.
# Una conferma di candidatura non è un annuncio: si conta a parte, gli altri annunci della stessa email restano.
_html_conf = ("<div><p>Candidatura inviata</p><a href='https://apply.indeed.com/indeedapply/confirmemail/viewjob?iaUid=1'>"
              "INFERMIERE - Trento e provincia</a><p>Sol spa - Italy,TN</p></div>"
              "<div><a href='https://it.indeed.com/rc/clk?jk=abc'>Infermiere RSA</a><p>Casa X - Trento</p></div>")
_nota_conf = {}
verifica("avvisi: la conferma di una candidatura non è un annuncio",
         [x["titolo"] for x in posta.annunci_da_avviso(_html_conf, ["infermier"], _nota_conf, "Candidatura inviata")], ["Infermiere RSA"])
verifica("avvisi: la conferma resta nella diagnostica", _nota_conf.get("conferme"), ["INFERMIERE - Trento e provincia"])

# 26/11: Residenza Molino «Posso chiederle un recapito telefonico in modo da poterci sentire telefonicamente?» restava
# «da leggere» senza passo. Chi chiede il numero aspetta Michael, come chi chiede il CV.
_cm = {"s:m": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-11-26", "testo": "Buongiorno,\nho ricevuto la sua e-mail.\n"
       "Posso chiederle un recapito telefonico in modo da poterci sentire telefonicamente?\n\nCordiali saluti,\n\nSelene Rossi"}]}}
_r = _inv.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG)[0]
verifica("esiti: chiedono il numero di telefono, tocca a Michael", (_r["esito"], _r["prossimo"]),
         ("da fare", "Ti hanno chiesto un recapito telefonico il 26/11: se non l'hai ancora fatto, rispondi alla loro email con il tuo numero."))
_cm["s:m"]["mie_risposte"] = [{"data": "2026-11-26"}]
verifica("esiti: numero chiesto e Michael ha risposto",
         _inv.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG)[0]["esito"], "hai risposto")
verifica("richiesta del telefono: frasi vere", [bool(_inv.RE_CHIEDE_TEL.search(t)) for t in (
    "Posso chiederle un recapito telefonico?", "mi lasci un suo numero di telefono", "Può comunicarci un contatto telefonico?",
    "Bitte teilen Sie uns Ihre Telefonnummer mit", "Tel. 0461/605303", "può chiamarci al numero 0461 754123")],
    [True, True, True, True, False, False])

# 26/11: APSP Avio, la coordinatrice chiede il CV, ma Michael l'aveva già mandato il 18/11 a info@apspavio.it.
# «Se non l'hai ancora mandato» non basta: il passo dice quando e a chi l'ha mandato, e a chi rimandarlo.
_ca = {"s:av": {"inviata_il": "2026-11-17", "mie_risposte": [{"data": "2026-11-18", "a": "info@apspavio.it", "allegato": "CV_Michael.pdf"}],
       "risposte": [{"data": "2026-11-18", "da": "info@apspavio.it", "testo": "Collaboriamo con infermieri liberi professionisti."},
                    {"data": "2026-11-26", "da": "morena.campostrini@apspavio.it",
                     "testo": "chiedo gentilmente di inviarmi il Suo curriculum vitae, così da poter valutare il Suo profilo."}]}}
_r = _inv.resoconto([{"chiave": "s:av", "nome": "A"}], {}, _ca, CFG)[0]
verifica("esiti: CV richiesto di nuovo dopo averlo già mandato", (_r["esito"], _r["prossimo"]),
         ("da fare", "Ti hanno chiesto il CV il 26/11 (morena.campostrini@apspavio.it). L'avevi già mandato il 18/11 a "
                     "info@apspavio.it: rispondi a questa email con il CV."))

print("\nRevisione del 26/11 (sera)")
# 26/11 sera: nell'email del 26/11 la prima delle «5 migliori» (ASUIT Cles, 40 €/h) finiva «…libero professionali a infer»:
# il titolo era tagliato a 90 lettere a metà parola, perdendo proprio «infermieri». Si taglia a fine parola, con «…».
_cles = {"id": "x", "punteggio": 82, "datore": "ASUIT (Trentino)", "contratto": "P.IVA / libera professione", "compenso": "40 €/h",
         "zona": "Cles", "minuti": 28, "scadenza": "2026-12-07", "url": "https://www.asuit.tn.it/x",
         "titolo": "Avviso di selezione pubblica per il conferimento di incarichi libero professionali a infermieri da destinare "
                   "al percorso di fast track ortopedico-traumatologico presso l’ospedale di Cles durante la…"}
verifica("email: titolo lungo tagliato a fine parola", uscite._riga_testo(_cles).split("\n")[0],
         "[82] ASUIT (Trentino) – Avviso di selezione pubblica per il conferimento di incarichi libero professionali a…")
verifica("email: titolo breve intatto", uscite._breve("Infermiere/a", 90), "Infermiere/a")
verifica("email (HTML): titolo lungo con «…» a fine parola",
         "conferimento di incarichi libero professionali a infermieri da destinare al percorso…" in uscite._riga_html(_cles, None), True)

# 26/11 sera: l'allarme scriveva la scadenza come «2026-12-31»; nelle email le date sono sempre «31/12/2026».
_o, _t, _h = uscite.componi_allarme([{"allarme": "Campiglio", "titolo": "Avviso Campiglio", "url": "https://x.it", "scadenza": "2026-12-31"}])
verifica("allarme: scadenza scritta come nelle altre email", ("Scadenza: 31/12/2026" in _t, "Scadenza: 31/12/2026" in _h), (True, True))

# 26/11 sera: il passo di Residenza Molino («glielo hai mandato (346 5787395)») dava nell'app il bottone
# «Chiama 346 5787395»: il numero di Michael. Il suo numero non diventa mai un numero da chiamare.
verifica("app: il numero di Michael arriva all'app", str(CFG["profilo"].get("telefono")), "346 5787395")
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <numeri-da-chiamare>"):_js.index("// </numeri-da-chiamare>")]
    _prova_js = _pezzo + """
var a = numeriDaChiamare([null], "26/11: Selene Rossi ha chiesto il tuo numero; glielo hai mandato (346 5787395). Aspetta.", "346 5787395");
var b = numeriDaChiamare(["0464 688044"], "Tel. 0464 688044, cell. +39 349 6424461; il tuo è +39 346 578 7395", "346 5787395");
console.log(JSON.stringify({ a: a.map(function (x) { return x.testo; }), b: b.map(function (x) { return x.testo; }) }));
"""
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("app: niente «Chiama» con il numero di Michael", _ris["a"], [])
    verifica("app: i numeri delle strutture restano", _ris["b"], ["0464 688044", "+39 349 6424461"])

print("\nRevisione del 27/11")
# 27/11: Residenza Molino ha scritto «La contatto oggi in giornata!» e poi «Ottimo, la chiamo alle 15!», ma l'app non
# mostrava nessun appuntamento; il 18/11 «possiamo vederci già oggi pomeriggio alle 14.30» era sfuggito allo stesso modo.
# Una telefonata fissata conta come un incontro (tipo «telefonata»); «oggi», «domani», «venerdì», «27/11» valgono come date.
_v = date(2026, 11, 27)
verifica("incontro: telefonata con l'ora, giorno della risposta", posta.trova_incontro("Ottimo, la chiamo alle 15!\nA dopo,\n\nSelene", _v),
         {"data": "2026-11-27", "ora": "15:00", "frase": "Ottimo, la chiamo alle 15! A dopo, Selene", "tipo": "telefonata"})
verifica("incontro: telefonata «oggi in giornata»", (posta.trova_incontro("Va bene, grazie!\nLa contatto oggi in giornata!", _v) or {}).get("data"), "2026-11-27")
verifica("incontro: «vederci oggi pomeriggio alle 14.30»",
         {k: v for k, v in (posta.trova_incontro("Buongiorno possiamo vederci già oggi pomeriggio alle 14.30", date(2026, 11, 18)) or {}).items() if k != "frase"},
         {"data": "2026-11-18", "ora": "14:30"})
verifica("incontro: colloquio venerdì senza data", (posta.trova_incontro("Possiamo fare un colloquio venerdì alle 10?", date(2026, 11, 25)) or {}).get("data"), "2026-11-27")
verifica("incontro: data senza anno", (posta.trova_incontro("Le propongo un colloquio il 2/12 alle 9.30.", _v) or {}).get("ora"), "09:30")
verifica("incontro: «la contatteremo» senza giorno non è una telefonata",
         posta.trova_incontro("Terremo presente la sua disponibilità e la contatteremo per eventuali future esigenze.", _v), None)
verifica("incontro: «chiamata in servizio» senza giorno no", posta.trova_incontro("Il bando prevede la chiamata in servizio a tempo determinato.", _v), None)
_ics = uscite.incontro_ics("Residenza Molino", {"data": "2026-11-27", "ora": "15:00", "frase": "la chiamo alle 15", "tipo": "telefonata"}, "x", datetime(2026, 11, 27, 9))
verifica("calendario: la telefonata si chiama così", ("SUMMARY:Telefonata: Residenza Molino" in _ics, "TRIGGER:-PT15M" in _ics), (True, True))
# 27/11: nell'email l'avviso Vannetti P.IVA (33 €/h) diceva «scade il 27/11» proprio il 27/11, mentre l'app dice «scade oggi»;
# e la proroga Vannetti ripeteva il datore: «APSP Vannetti di Rovereto – APSP Vannetti di Rovereto - Infermiere - Proroga termini».
_van = {"id": "y", "punteggio": 39, "datore": "APSP Vannetti di Rovereto", "contratto": "Concorso / graduatoria", "compenso": None,
        "zona": "Rovereto", "minuti": 40, "scadenza": "2026-11-27", "url": "https://www.upipa.tn.it/x",
        "titolo": "APSP Vannetti di Rovereto - Infermiere - Proroga termini"}
verifica("email: il datore non si ripete nel titolo", uscite._riga_testo(_van, _v).split("\n")[0],
         "[39] APSP Vannetti di Rovereto – Infermiere - Proroga termini")
verifica("email: scade oggi / domani / il", (uscite._dettagli(_van, _v).split(", ")[-1], uscite._dettagli(_van, date(2026, 11, 26)).split(", ")[-1],
                                             uscite._dettagli(_van, date(2026, 11, 20)).split(", ")[-1]), ("scade oggi", "scade domani", "scade il 27/11"))
verifica("email (HTML): scade oggi", "scade oggi" in uscite._riga_html(_van, None, "", _v), True)
verifica("email: titolo che continua senza trattino resta intero", uscite._ruolo({"titolo": "Fondazione Pitsch cerca infermieri/e", "datore": "Fondazione Pitsch"}),
         "Fondazione Pitsch cerca infermieri/e")
_o, _t, _h = uscite.componi_email({"data": "2026-11-27", "nuovi": [], "aggiornati": [], "scadenze7": [_van], "top5": [], "problemi": [],
                                   "attivi": 1, "attivi_piva": 0, "fonti_lette": 1, "fonti_totali": 1}, None)
verifica("email intera: scade oggi", "scade oggi" in _t, True)
# 27/11: dal Google Alert «infermiere partita IVA Trento» è entrato come offerta (ASUIT, «P.IVA o dipendente») un articolo
# di cronaca del Dolomiti su un infermiere che ha lasciato il posto fisso: il sommario conteneva le parole cercate.
_tz = "“Non voglio più ridurre i pazienti a numeri”. La scelta di Giuliano Zandonai, infermiere che ..."
_uz = "https://www.ildolomiti.it/cronaca/2026/non-voglio-piu-ridurre-i-pazienti-a-numeri-la-scelta-di-giuliano-zandonai-infermiere"
verifica("notizia: articolo di cronaca con «partita IVA» nel sommario",
         estrai.e_notizia(_tz, _uz, "… lasciato il posto fisso in ospedale per lavorare come infermiere con partita IVA a Trento …"), True)
verifica("notizia: annuncio sul giornale con «selezione» nel sommario resta",
         estrai.e_notizia("Ospedale di Cles, servono infermieri", "https://www.ildolomiti.it/cronaca/2026/x", "Asuit ha aperto una selezione per infermieri"), False)
verifica("notizia: fuori dalla sezione notizie «partita IVA» nel sommario resta un segno d'offerta",
         estrai.e_notizia("Infermiere a Trento", "https://www.esempio.it/lavoro/x", "infermiere con partita IVA per RSA"), False)

print("\nRevisione del 27/11 sera")
# 27/11: al telefono la coordinatrice di Cles ha fissato il colloquio per martedì 1/12 alle 11. Scritto con Michael
# nel passo di data/esiti.json, ma senza campo `incontro`: in app e nel calendario non c'era nessun appuntamento.
# Anche la lettura automatica prendeva la data prima della parola («27/11: … colloquio per martedì 1/12» → 27/11).
_cles = {"esito": "sì", "aggiornato": "2026-11-27",
         "prossimo": "27/11: al telefono Cattani ha fissato il colloquio conoscitivo per martedì 1/12 alle 11, APSP Santa Maria, via E. Chini 37, Cles. Chiedi turni, ore al mese e compenso."}
verifica("esito a mano: il colloquio scritto nel passo è un appuntamento",
         {k: v for k, v in (invio.incontro_manuale(_cles) or {}).items() if k != "frase"}, {"data": "2026-12-01", "ora": "11:00"})
verifica("incontro: vale la data dopo la parola", (posta.trova_incontro("Grazie della mail del 27/11, possiamo fare un colloquio martedì 1/12 alle 11?", _v) or {}).get("data"), "2026-12-01")
verifica("esito a mano: una proposta di Michael non è un appuntamento",
         invio.incontro_manuale({"aggiornato": "2026-11-27", "prossimo": "27/11: hai proposto il colloquio per giovedì 3/12 alle 9:00. Aspetta la conferma."}), None)
verifica("esito a mano: cose già successe non sono appuntamenti",
         [invio.incontro_manuale(m) for m in ({"aggiornato": "2026-11-24", "prossimo": "Colloquio del 24/11 andato molto bene (Laura Fratton)."},
                                              {"aggiornato": "2026-11-18", "prossimo": "CV inviato il 18/11: ti chiamano in caso di necessità."})], [None, None])
verifica("esito a mano: il campo incontro vince", invio.incontro_manuale({"aggiornato": "2026-11-27", "prossimo": "colloquio martedì 1/12 alle 11",
                                                                          "incontro": {"data": "2026-12-02", "ora": "10:00"}}), {"data": "2026-12-02", "ora": "10:00"})

print("\nRevisione del 28/11")
# 28/11: la Comunità comprensoriale Oltradige-Bassa Atesina (Altes Spital, Domus Meridiana, 27/11) risponde
# «Le strutture attualmente non hanno questo tipo di rapporto lavorativo. Spiacente non poter accogliere la sua
# richiesta»: Michael l'ha messa «no», la lettura automatica diceva «da leggere» (visto confrontando leggi_esito con esiti.json).
verifica("resoconto: «non hanno questo tipo di rapporto» è un no",
         [invio.leggi_esito(t)["esito"] for t in (
             "Ringraziamo per il Suo interesse. Le strutture attualmente non hanno questo tipo di rapporto lavorativo. "
             "Spiacente non poter accogliere la sua richiesta.",
             "Non prevediamo questa tipologia di collaborazione.",
             "Siamo spiacenti di non poter accogliere la Sua richiesta.",
             "Al momento non abbiamo necessità; siamo spiacenti di non poter accogliere la richiesta, ma può inviarci il curriculum.")],
         ["no", "no", "no", "più avanti"])
# 28/11: l'email del mattino diceva solo «3 scadenze vicine», ma martedì 1/12 alle 11 c'è il colloquio di Cles
# (in app e nel calendario dell'app, non nell'email). Gli appuntamenti dei prossimi 7 giorni vanno anche nell'email.
_inc = [{"id": None, "nome": "APSP Santa Maria", "data": "2026-12-01", "ora": "11:00", "frase": "…"},
        {"id": None, "nome": "A.P.S.P. Residenza Molino", "data": "2026-11-27", "ora": "15:00", "tipo": "telefonata"},
        {"id": None, "nome": "Lontano", "data": "2026-12-20", "ora": "09:00"},
        {"id": None, "nome": "APSP Santa Maria", "data": "2026-12-01", "ora": "11:00"}]
verifica("email: appuntamenti dei prossimi 7 giorni, senza quelli passati, lontani o ripetuti",
         [(x["nome"], x["data"]) for x in uscite.appuntamenti_vicini(_inc, date(2026, 11, 28))], [("APSP Santa Maria", "2026-12-01")])
_vuoto = {"data": "2026-11-28", "nuovi": [], "aggiornati": [], "scadenze7": [], "top5": [], "problemi": [], "attivi": 31,
          "fonti_lette": 46, "fonti_totali": 47}
_o, _t, _h = uscite.componi_email({**_vuoto, "appuntamenti": uscite.appuntamenti_vicini(_inc, date(2026, 11, 28))}, None)
verifica("email: l'appuntamento è nell'oggetto e nel testo",
         ("1 appuntamento" in _o, "martedì 1 dicembre alle 11:00 – colloquio: APSP Santa Maria" in _t, "APSP Santa Maria" in _h), (True, True, True))
_o, _t, _h = uscite.componi_email({**_vuoto, "appuntamenti": [{"nome": "Molino", "data": "2026-11-28", "ora": "15:00", "tipo": "telefonata"}]}, None)
verifica("email: telefonata di oggi", "oggi alle 15:00 – telefonata: Molino" in _t, True)
verifica("email: senza appuntamenti resta «niente di nuovo»", uscite.componi_email(_vuoto, None)[0], "Radar 28/11: niente di nuovo")
# 16/12: il giro del mattino recuperato alle 17:04 di Roma mandava «oggi alle 11:00 – colloquio: Città Azzurra», già passato.
_inc16 = [{"nome": "Città Azzurra", "data": "2026-12-16", "ora": "11:00"},
          {"nome": "Senza ora", "data": "2026-12-16"},
          {"nome": "Più tardi", "data": "2026-12-16", "ora": "18:30", "tipo": "telefonata"},
          {"nome": "Vannetti", "data": "2026-12-17", "ora": "11:00"}]
verifica("email partita tardi: niente appuntamenti di oggi con l'ora già passata",
         [x["nome"] for x in uscite.appuntamenti_vicini(_inc16, date(2026, 12, 16), adesso=datetime(2026, 12, 16, 17, 4))],
         ["Senza ora", "Più tardi", "Vannetti"])
verifica("email del mattino: l'appuntamento delle 11 di oggi resta",
         [x["nome"] for x in uscite.appuntamenti_vicini(_inc16, date(2026, 12, 16), adesso=datetime(2026, 12, 16, 7, 10))],
         ["Senza ora", "Città Azzurra", "Più tardi", "Vannetti"])
# 28/11: nel giro di prova delle 10:47 OPI Bolzano ha mandato al posto dell'elenco una pagina di controllo anti-robot
# («Un momento, per favore… Attendi che la tua richiesta venga verificata», 12.092 caratteri, zero link) e l'email
# avrebbe detto «Il sito potrebbe aver cambiato struttura». È un blocco passeggero: va detto così (gli annunci restano).
_blocco = ("<html><head><title>Un momento, per favore…</title></head><body><div>Loader</div>"
           "<p>Attendi che la tua richiesta venga verificata…</p><script>var x=1;</script></body></html>")
_f_bl = {"nome": "OPI Bolzano", "tipo": "elenco", "url": "https://www.opibz.it/?page_id=5109", "affidabilita": "ufficiale"}
_st_bl = {"massimo_candidati": 20, "ultimo_ok": "2026-11-27"}
_es_bl = motore.raccogli_fonte(_f_bl, ReteFinta({_f_bl["url"]: _blocco}), CFG, COMUNI, OGGI, {}, _st_bl, {})
verifica("elenco: una pagina di controllo anti-robot è un problema passeggero, non un sito cambiato",
         ("anti-robot" in (_es_bl["errore"] or ""), "cambiato struttura" in (motore.aggiorna_stato_fonti(_st_bl, _f_bl, _es_bl, OGGI) or "")), (True, False))
verifica("elenco: una pagina vera senza link resta «sito cambiato»",
         motore.raccogli_fonte(_f_bl, ReteFinta({_f_bl["url"]: "<html><head><title>Offerte di lavoro</title></head><body><p>Nessuna offerta</p></body></html>"}),
                               CFG, COMUNI, OGGI, {}, {"massimo_candidati": 20}, {})["errore"], None)
# 28/11 sera: Molino ha proposto «3 dicembre al mattino» (mese a parole, senza anno) e la conferma potrebbe dire
# «il colloquio il 3 dicembre alle 9»: non si leggeva. Peggio: «venerdì 11 dicembre» dava venerdì 4/12, perché il
# giorno della settimana vinceva sulla data scritta: appuntamento sbagliato in app, calendario ed email.
_s = date(2026, 11, 28)
verifica("incontro: giorno e mese a parole senza anno",
         {k: v for k, v in (posta.trova_incontro("Le confermo il colloquio il 3 dicembre alle 9.", _s) or {}).items() if k != "frase"},
         {"data": "2026-12-03", "ora": "09:00"})
verifica("incontro: la data scritta vince sul giorno della settimana",
         (posta.trova_incontro("Ci vediamo venerdì 11 dicembre alle 10 per il colloquio", _s) or {}).get("data"), "2026-12-11")
verifica("incontro: data in tedesco senza anno",
         (posta.trova_incontro("Gerne zum Gespräch am 3. Dezember um 9 Uhr", _s) or {}).get("data"), "2026-12-03")
verifica("incontro: gennaio scritto a dicembre è dell'anno dopo",
         (posta.trova_incontro("Possiamo fare il colloquio il 12 gennaio alle 10?", date(2026, 12, 20)) or {}).get("data"), "2027-01-12")
verifica("incontro: «3 dicembre» lontano dal colloquio e numeri civici non confondono",
         (posta.trova_incontro("Colloquio domani alle 9 in via 3 Novembre 12", _s) or {}).get("data"), "2026-11-29")
# 28/11 sera: Molino ha mandato i turni con le sigle («N: 21.00-6.10») e la lettura diceva solo «mattina» (da «al
# mattino»): un orario che passa la mezzanotte è una notte.
verifica("risposte: un turno 21-6 è una notte",
         "notte" in (invio.leggi_esito("I turni sono questi:\nSO: 6-11\nM: 6-13.30\nP:13.30-19.30\nSP:16.00-21.10\nN: 21.00-6.10\n")["turni"] or ""), True)
verifica("risposte: un orario d'ufficio non è una notte",
         invio.leggi_esito("Gli uffici sono aperti 8.30-12.30 e 14-17.")["turni"], None)
# 28/11 sera, giro di prova delle 21:52: novità «Infermiere lascia il posto fisso per la libera professione - Nurse24.it»
# (Google Alerts 4), la stessa storia del Dolomiti del 27/11. «Libera professione» nel titolo bastava a salvarla;
# la firma «Pubblicato il 28.11.26 di Redazione» dice che è un articolo.
_n24 = ('Libera professione infermiere "Stanco di vedere i pazienti come numeri", infermiere lascia il posto fisso '
        'Pubblicato il 28.11.26 di Redazione Aggiornato il 28.11.26 é un infermiere di Isera, in Vallagarina, che a 30 anni…')
verifica("notizie: articolo firmato con «libera professione» nel titolo",
         estrai.e_notizia("Infermiere lascia il posto fisso per la libera professione - Nurse24.it",
                          "https://www.nurse24.it/libera-professione/infermiere-lascia-posto-fisso-libera-professione-domicili.html",
                          "infermiere partita IVA Trento", _n24), True)
verifica("notizie: stessa storia con solo titolo e sommario (pagina non letta)",
         estrai.e_notizia("Infermiere lascia il posto fisso per la libera professione - Nurse24.it",
                          "https://www.nurse24.it/libera-professione/infermiere-lascia-posto-fisso-libera-professione-domicili.html",
                          "Oggi ne ha 33 e ha raccontato la sua scelta al quotidiano trentino il Dolomiti: ritmi di lavoro pesanti…", ""), True)
verifica("notizie: articolo firmato ma con un posto vero nel titolo resta",
         estrai.e_notizia("APSP di Lavis cerca infermieri in libera professione", "https://www.ildolomiti.it/lavoro/apsp-lavis",
                          "", "Pubblicato il 28.11.26 di Redazione. L'APSP cerca due infermieri…"), False)
verifica("notizie: annuncio senza firma con «libera professione» resta",
         estrai.e_notizia("Infermiere in libera professione - Trento", "https://www.bakeca.it/annuncio/infermiere", "", "Cerchiamo infermiere…"), False)
# 29/11: ASUIT SLP 17/26 (Cles, la migliore) proponeva la lettera a urp@asuit.tn.it, l'Ufficio relazioni con il pubblico
# dell'intestazione del PDF, mentre l'ufficio degli incarichi è un altro (SLP 15/26: incarichilp@asuit.tn.it).
verifica("email: l'URP dell'intestazione cede all'ufficio del bando",
         estrai.trova_email("Ufficio Relazioni con il Pubblico urp@asuit.tn.it PEC asuit@pec.asuit.tn.it … "
                            "Per informazioni: incarichilp@asuit.tn.it"), {"email": "incarichilp@asuit.tn.it", "pec": "asuit@pec.asuit.tn.it"})
verifica("email: l'URP resta se è l'unico indirizzo",
         estrai.trova_email("Per informazioni: urp@asuit.tn.it"), {"email": "urp@asuit.tn.it", "pec": None})
# 29/11 giro di prova: nel PDF SLP 17/26 dopo urp@ c'è solo il responsabile della protezione dei dati (informativa privacy).
verifica("email: il responsabile privacy non è mai il contatto",
         estrai.trova_email("urp@asuit.tn.it … Il Responsabile della protezione dei dati: responsabileprotezionedati@asuit.tn.it; dpo@apsp-x.it"),
         {"email": "urp@asuit.tn.it", "pec": None})
verifica("email: solo il responsabile privacy = nessun contatto",
         estrai.trova_email("RPD: rpd@ente.it, privacy@ente.it"), {"email": None, "pec": None})
# 29/11 sera, PDF SLP 17/26 letto con WebFetch: urp@ compare una volta sola, al punto 11 dell'informativa privacy
# («tel. 0461/904172 – urp@asuit.tn.it»), per i diritti sui dati; per il bando c'è solo il telefono dell'ufficio.
_corpo_bando = ("Avviso di selezione pubblica per incarichi libero professionali a infermieri. " * 30
                + "La domanda va inviata via PEC esclusivamente all'indirizzo asuit@pec.asuit.tn.it entro il 7 dicembre 2026. "
                + "Informazioni: Ufficio gestione contratti flessibili tel. 0461/904076. " * 5)
_privacy = ("INFORMATIVA ai sensi dell'art. 13 del Regolamento (UE) 2016/679 sul trattamento dei dati personali. "
            "1. Titolare del trattamento è l'Azienda. " + "I dati sono trattati per la procedura. " * 10
            + "11. Per esercitare i diritti l'interessato può rivolgersi all'URP tel. 0461/904172 – urp@asuit.tn.it. "
            "Il Responsabile della protezione dei dati: responsabileprotezionedati@asuit.tn.it.")
verifica("email: un indirizzo solo nell'informativa privacy in fondo al bando non è un contatto",
         estrai.trova_email(_corpo_bando + _privacy), {"email": None, "pec": "asuit@pec.asuit.tn.it"})
verifica("email: l'indirizzo del bando prima dell'informativa resta",
         estrai.trova_email(_corpo_bando + "Per informazioni: incarichilp@asuit.tn.it. " + _privacy)["email"], "incarichilp@asuit.tn.it")
verifica("email: «per informazioni» dentro la coda dell'informativa resta un contatto",
         estrai.trova_email(_corpo_bando + _privacy + " Per informazioni sulla selezione: personale@apsp-x.it")["email"], "personale@apsp-x.it")
verifica("email: informativa citata all'inizio non nasconde i contatti",
         estrai.trova_email("Si veda l'informativa sul trattamento dei dati personali allegata. " + _corpo_bando
                            + "Scrivere a personale@apsp-x.it")["email"], "personale@apsp-x.it")
# 29/11 sera, stesso PDF: «Il fabbisogno complessivo individuato corrisponde a 1296 ore totali, dal 14 dicembre 2026
# al 31 marzo 2027, con orario 8.00 – 20.00.» Il Radar diceva turni «n.d.» per l'offerta migliore.
_t, _s = estrai.estrai_turni("Il fabbisogno complessivo individuato corrisponde a 1296 ore totali, dal 14 dicembre 2026 "
                             "al 31 marzo 2027, con orario 8.00 – 20.00. Il compenso orario è pari ad € 40,00.")
verifica("turni: monte ore complessivo del bando, periodo e fascia oraria", _t, "1296 h in totale (14/12/2026–31/03/2027), fascia 8–20")
verifica("turni: il monte ore complessivo non abbassa il punteggio", punteggio._turni(_s, _t)[0] >= 0.33, True)
verifica("turni: «ore totali» senza numero plausibile non conta", estrai.estrai_turni("per un totale di 3 ore totali di formazione")[0], None)
# 29/11 sera: con VERSIONE_PDF 9 (stesse regole delle pagine) ASUIT SLP 17/26 è finito tra gli «aggiornati»
# («ore e turni: n.d. → 1296 h in totale…»): la differenza veniva dal Radar che rilegge il PDF, non dal bando.
_vp = {"id": "vp", "titolo": "Avviso SLP", "regole": motore.VERSIONE_REGOLE, "impronta": "a", "scadenza": "2026-12-07",
       "turni": None, "da_pdf": {"v": motore.VERSIONE_PDF - 1}, "novita": "nuovo", "data_novita": "2026-11-23",
       "primo_visto": "2026-11-23", "punteggio": 80}
_np = dict(_vp, turni="1296 h in totale", impronta="b", da_pdf={"v": motore.VERSIONE_PDF})
verifica("PDF riletto con regole nuove: i dati in più non sono un aggiornamento",
         len(motore.aggiorna_memoria({"vp": dict(_vp)}, [dict(_np)], set(), set(), set(), OGGI, CFG)["aggiornati"]), 0)
verifica("PDF riletto con regole nuove: una proroga resta una novità",
         [x["cambi"] for x in motore.aggiorna_memoria({"vp": dict(_vp)}, [dict(_np, scadenza="2026-12-14")], set(), set(), set(), OGGI, CFG)["aggiornati"]],
         [["scadenza: 2026-12-07 → 2026-12-14"]])
verifica("stesso PDF, stessa versione: un turno cambiato è un aggiornamento",
         len(motore.aggiorna_memoria({"vp": dict(_vp, da_pdf={"v": motore.VERSIONE_PDF})}, [dict(_np)], set(), set(), set(), OGGI, CFG)["aggiornati"]), 1)
# 30/11 Residenza Molino: «va bene giovedì alle 9.00» confermava il colloquio proposto da Michael, ma non diventava
# un appuntamento (niente parola «colloquio») e il «sì» scritto a mano tornava «da leggere» senza passo.
_mo = date(2026, 11, 30)
_tmo = "Buongiorno,\nva bene giovedì alle 9.00.\nLa struttura di trova in via Molino 11 a Dro.\n\nGrazie e buona giornata\n\nSelene"
verifica("conferma: «va bene giovedì alle 9» è un appuntamento",
         {k: v for k, v in (posta.trova_incontro(_tmo, _mo) or {}).items() if k != "frase"}, {"data": "2026-12-03", "ora": "09:00"})
verifica("conferma: giorno della settimana e data", (posta.trova_incontro("Va bene giovedì 3/12 alle 9", _mo) or {}).get("data"), "2026-12-03")
verifica("conferma: «ok» davanti a una scadenza non è un appuntamento", posta.trova_incontro("Ok, il bando scade lunedì alle 12", _mo), None)
verifica("conferma: un giorno più avanti nella frase no", posta.trova_incontro("Perfetto, grazie. Venerdì alle 10 siamo chiusi", _mo), None)
verifica("conferma: senza ora no", posta.trova_incontro("Va bene giovedì, la aspettiamo", _mo), None)
verifica("conferma: quella di Michael citata sotto non conta", posta.trova_incontro(
    "Grazie, a presto.\n\nIl giorno mer 18 nov 2026 alle 10:00 Michael Panico <m@x.it> ha scritto:\n> perfetto, domani alle 10 per me va bene", _mo), None)
from radar import invio as _invm
_tmm = Path(tempfile.mkdtemp()) / "esiti.json"
_tmm.write_text('{"s:m": {"esito": "sì", "aggiornato": "2026-11-27", "prossimo": "27/11: hai proposto il colloquio per giovedì 3/12 alle 9:00."}}', encoding="utf-8")
_origm = _invm.esiti_manuali
_invm.esiti_manuali = lambda percorso=None: _origm(_tmm)
_cm = {"s:m": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-11-27", "testo": "Ottimo"},
                                                         {"data": "2026-11-30", "testo": _tmo, "incontro": posta.trova_incontro(_tmo, _mo)}]}}
_rm = _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG, date(2026, 11, 30))[0]
verifica("esiti: conferma dopo il «sì» a mano, il «sì» resta e il passo dice l'appuntamento", (_rm["esito"], _rm["prossimo"], _rm["incontro"]["data"]),
         ("sì", "30/11: Colloquio confermato per giovedì 03/12 alle 09:00 (data letta in automatico: controllala).", "2026-12-03"))
_cm["s:m"]["risposte"][-1] = {"data": "2026-11-30", "testo": "Buongiorno, le giro la sua mail alla collega."}
_rm = _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG, date(2026, 11, 30))[0]
verifica("esiti: risposta nuova poco chiara dopo il «sì», resta «sì» da rileggere", (_rm["esito"], _rm["prossimo"]),
         ("sì", "Nuova risposta del 30/11: leggila (prima era «sì»)."))
_cm["s:m"]["risposte"][-1] = {"data": "2026-11-30", "testo": "Purtroppo abbiamo deciso di non procedere, non abbiamo più bisogno."}
verifica("esiti: un no dopo il «sì» resta un no", _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG)[0]["esito"] != "sì", True)
# 01/12 sera: dopo il colloquio di Cles (1/12 alle 11) il passo del 27/11 diceva ancora «ha fissato il colloquio… Chiedi turni».
_tmm.write_text('{"s:m": {"esito": "sì", "aggiornato": "2026-11-27", "prossimo": "27/11: al telefono ha fissato il colloquio per martedì 1/12 alle 11, Cles. Chiedi turni."}}', encoding="utf-8")
_cm = {"s:m": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-11-26", "testo": "Mi chiami pure."}]}}
_rm = _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG, date(2026, 12, 1))[0]
verifica("colloquio di oggi: il passo resta quello scritto", (_rm.get("dopo_incontro"), _rm["prossimo"].startswith("27/11: al telefono")), (None, True))
verifica("colloquio di oggi: la domanda è pronta per l'app (sera del colloquio)", _rm.get("domanda_dopo", "").startswith("Il colloquio di martedì 01/12 alle 11:00 è passato"), True)
# 25/12 sera: il giro con email parte verso le 13 di Roma; la visita di Molino del 29/12 alle 11:15 restava «fissata per…»
# nel «Tocca a te» dell'email a visita già fatta. Con l'ora di oggi, un appuntamento di oggi a ora passata è passato.
_rm = _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG, date(2026, 12, 1), ora="13:00")[0]
verifica("colloquio di oggi a ora passata: il Radar chiede com'è andato", (_rm.get("dopo_incontro"), _rm["prossimo"][:47]),
         (True, "Il colloquio di martedì 01/12 alle 11:00 è pass"))
_rm = _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG, date(2026, 12, 1), ora="10:30")[0]
verifica("colloquio di oggi prima dell'ora: il passo resta, la domanda pronta", (_rm.get("dopo_incontro"), _rm["prossimo"].startswith("27/11: al telefono"), "domanda_dopo" in _rm),
         (None, True, True))
_rm = _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG, date(2026, 12, 2))[0]
verifica("colloquio passato: il Radar chiede com'è andato", (_rm["esito"], _rm.get("dopo_incontro"), _rm["prossimo"]),
         ("sì", True, "Il colloquio di martedì 01/12 alle 11:00 è passato: com'è andato? Scrivi con Claude l'esito (turni, ore al mese, compenso, da quando)."))
_tmm.write_text('{"s:m": {"esito": "sì", "aggiornato": "2026-12-01", "prossimo": "Colloquio del 1/12 andato bene: 35 €/h."}}', encoding="utf-8")
_rm = _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG, date(2026, 12, 2))[0]
verifica("colloquio passato con l'esito già scritto: niente domanda", (_rm.get("dopo_incontro"), _rm["prossimo"]), (None, "Colloquio del 1/12 andato bene: 35 €/h."))
_cm = {"s:m": {"inviata_il": "2026-11-17", "risposte": [
    {"data": "2026-11-20", "testo": "Ok, ci vediamo il 24/11 alle 9", "incontro": {"data": "2026-11-24", "ora": "09:00"}},
    {"data": "2026-11-25", "testo": "Grazie per il colloquio di ieri, le mandiamo il contratto."}]}}
_tmm.write_text('{}', encoding="utf-8")
verifica("colloquio passato e poi risposta della struttura: niente domanda",
         _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, _cm, CFG, date(2026, 12, 2))[0].get("dopo_incontro"), None)
# 01/12 sera (Michael: «nel resoconto metti anche il prezzo pattuito»): il compenso scritto solo nel passo a mano va nel resoconto.
_tmm.write_text('{"s:m": {"esito": "sì", "aggiornato": "2026-12-01", "prossimo": "Colloquio del 1/12 andato bene: 36 €/h + 4% ENPAPI, turni da 8 ore."}}', encoding="utf-8")
_rm = _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, {"s:m": {"inviata_il": "2026-11-17", "risposte": []}}, CFG, date(2026, 12, 2))[0]
verifica("resoconto: il compenso pattuito scritto nel passo", (_rm["compenso"], _rm["euro_ora"], _rm["netto_ora"] is not None), ("36 €/h", 36.0, True))
_tmm.write_text('{"s:m": {"esito": "sì", "aggiornato": "2026-12-01", "prossimo": "Colloquio fatto, compenso da concordare.", "compenso": "da concordare"}}', encoding="utf-8")
_rm = _invm.resoconto([{"chiave": "s:m", "nome": "M"}], {}, {"s:m": {"inviata_il": "2026-11-17", "risposte": []}}, CFG, date(2026, 12, 2))[0]
verifica("resoconto: senza importo niente compenso inventato", (_rm["compenso"], _rm["euro_ora"]), ("da concordare", None))
_invm.esiti_manuali = _origm

# 30/11 sera: «Da contattare oggi» proponeva ASUIT SLP 17/26 (Cles) all'indirizzo PEC delle domande, unico del bando.
print("Da contattare: niente PEC delle domande")
_mp = {"p1": {"id": "p1", "titolo": "Avviso di selezione pubblica per incarichi libero professionali a infermieri", "datore": "ASUIT (Trentino)",
              "contratto": "P.IVA / libera professione", "punteggio": 82, "email": None, "pec": "asuit@pec.asuit.tn.it", "scadenza": "2026-12-07"},
       "p2": {"id": "p2", "titolo": "Freiberufliche Tätigkeit in der Pflege", "datore": "Schloss Moos",
              "contratto": "P.IVA / libera professione", "punteggio": 55, "email": "info@schlossmoos.it", "pec": None}}
verifica("da contattare: un annuncio con sola PEC non è proposto",
         [a["id"] for a in uscite.scegli_da_contattare(_mp, {}, CFG, date(2026, 11, 30))], ["p2"])
from radar import invio as _invp
verifica("coda lettere: un annuncio con sola PEC non entra",
         [v["chiave"] for v in _invp._coda([], _mp, {}, CFG, date(2026, 11, 30))], ["p2"])

# 30/11 sera: «40 ore totali di formazione» non è il monte ore dell'incarico (rischio segnato il 29/11 sera).
print("Monte ore: la formazione non conta")
_t, _s = estrai.estrai_turni("Gli incaricati dovranno frequentare un corso di formazione di 40 ore complessive. Turni in tempo pieno.")
verifica("turni: ore complessive di un corso non sono un monte ore", ("ore_totali" in _s, "in totale" in (_t or "")), (False, False))
_t, _s = estrai.estrai_turni("È previsto un percorso di 40 ore totali di formazione ECM obbligatoria.")
verifica("turni: «40 ore totali di formazione» non è un monte ore", "ore_totali" in _s, False)
_t, _s = estrai.estrai_turni("Il fabbisogno complessivo corrisponde a 1296 ore totali, dal 14 dicembre 2026 al 31 marzo 2027.")
verifica("turni: il monte ore vero resta", _s.get("ore_totali"), 1296)

# 30/11 sera: le strutture dell'Alto Adige possono rispondere in tedesco: «passt, Donnerstag um 9» non era un appuntamento.
print("Appuntamenti in tedesco")
_de = date(2026, 11, 30)
verifica("conferma in tedesco con il giorno della settimana",
         {k: v for k, v in (posta.trova_incontro("Passt, Donnerstag um 9 Uhr. Mit freundlichen Grüßen", _de) or {}).items() if k != "frase"},
         {"data": "2026-12-03", "ora": "09:00"})
verifica("colloquio in tedesco «am Dienstag um 10:30»",
         {k: v for k, v in (posta.trova_incontro("Gerne laden wir Sie zu einem Vorstellungsgespräch am Dienstag um 10:30 ein.", _de) or {}).items() if k != "frase"},
         {"data": "2026-12-01", "ora": "10:30"})
verifica("colloquio «morgen um 14 Uhr»", (posta.trova_incontro("Können wir uns morgen um 14 Uhr zu einem Gespräch treffen?", _de) or {}).get("data"), "2026-12-01")
verifica("«Guten Morgen» non è domani", posta.trova_incontro("Guten Morgen, wir melden uns für einen Termin.", _de), None)

print("Appuntamenti: citazioni e «per le»")
# 01/12: la risposta di Borgo Valsugana del 20/11 («va bene martedì per le 09.00?») dava un colloquio il 24/11 senza ora,
# preso dalla proposta di Michael citata sotto («Sarei disponibile martedì 24 novembre in mattinata»), e la conferma
# vera non veniva letta perché l'ora era scritta «per le 09.00».
_bo = ("Buongiorno, va bene martedì per le 09.00? \nPer quanto riguarda i seguenti punti le rispondo subito;\n\nLaura Fratton\n\n"
       "Da \"Michael Panico\" infermiere.michaelpanico@gmail.com\n\nOggetto Re: colloquio conoscitivo\n\n"
       "Gentile dott.ssa Fratton,\nla ringrazio per il messaggio, sono molto interessato a un colloquio conoscitivo. "
       "Sarei disponibile martedì 24 novembre in mattinata, all'orario che preferisce.")
verifica("conferma «va bene martedì per le 09.00?» (Borgo, 20/11)",
         {k: v for k, v in (posta.trova_incontro(_bo, date(2026, 11, 20)) or {}).items() if k != "frase"}, {"data": "2026-11-24", "ora": "09:00"})
verifica("la proposta di Michael citata sotto non è un appuntamento",
         posta.trova_incontro("Buongiorno, ci sentiamo.\n\nDa \"Michael Panico\" x@y.it\n\nSarei disponibile per un colloquio martedì 24 novembre in mattinata.",
                              date(2026, 11, 20)), None)
verifica("conferma «ok, verso le 10 di giovedì» resta no (giorno dopo l'ora)", posta.trova_incontro("Ok, verso le 10 di giovedì", _mo), None)
# 01/12: l'email del mattino diceva «oggi alle 11:00 – colloquio: APSP Santa Maria» senza il paese (Cles), e il file
# del calendario non aveva il luogo: chi legge dal telefono deve sapere dove andare.
_inc_l = [{"id": None, "nome": "APSP Santa Maria", "comune": "Cles", "data": "2026-12-01", "ora": "11:00"}]
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2026-12-01", "appuntamenti": uscite.appuntamenti_vicini(_inc_l, date(2026, 12, 1))}, None)
verifica("email: l'appuntamento dice il paese", ("oggi alle 11:00 – colloquio: APSP Santa Maria (Cles)" in _t, "APSP Santa Maria (Cles)" in _h), (True, True))
verifica("calendario: il luogo dell'incontro",
         "LOCATION:Cles" in uscite.incontro_ics("APSP Santa Maria", {"data": "2026-12-01", "ora": "11:00", "frase": "…"}, "x", datetime(2026, 11, 30, 9), "Cles"), True)
verifica("calendario: senza paese niente luogo",
         "LOCATION" in uscite.incontro_ics("X", {"data": "2026-12-01", "ora": "11:00"}, "x", datetime(2026, 11, 30, 9)), False)
_sito_l = Path(tempfile.mkdtemp()) / "sito"
uscite.costruisci_sito(CFG, date(2026, 12, 1), _sito_l)
_inc_sito = __import__("json").loads((_sito_l / "dati.json").read_text(encoding="utf-8"))["incontri"]
verifica("app: ogni appuntamento con il paese (dati veri)", all("comune" in x for x in _inc_sito), True)

print("Stipendi al mese e con i due punti")
# 01/12 sera: la novità del giorno (Seniorenwohnheim Lajen) aveva compenso «n.d.» anche se il bando dice
# «stipendio base mensile a tempo pieno 100% lordo Euro 1.342,34 e indennità integrativa Euro 1.450,68»;
# lo stesso per il concorso Vannetti («stipendio base iniziale: euro 23.001,72») e D.O.C. («retribuzione mensile di 2.229,40 euro lordi»).
verifica("stipendio base mensile + indennità integrativa (Lajen)",
         estrai.estrai_compenso("Trattamento economico: stipendio base mensile a tempo pieno 100% lordo Euro 1.342,34 e indennità integrativa Euro 1.450,68 e indennità di"),
         ("stipendio base 1.342,34 € al mese + indennità integrativa 1.450,68 €, più altre indennità", None))
verifica("stipendio in tedesco (Lajen)",
         estrai.estrai_compenso("Besoldung: monatliches Anfangsgehalt Vollzeit 100% brutto Euro 1.342,34 zuzüglich Sonderergänzungszulage Euro 1.450,68"),
         ("stipendio base 1.342,34 € al mese + indennità integrativa 1.450,68 €, più altre indennità", None))
verifica("stipendio base iniziale con i due punti (Vannetti)",
         estrai.estrai_compenso("• stipendio base iniziale: euro 23.001,72.=; • indennità integrativa speciale: euro 6.545,06."),
         ("stipendio base 23.001,72 € l'anno, più indennità", None))
verifica("retribuzione mensile di … euro lordi (D.O.C.)",
         estrai.estrai_compenso("- contratto a tempo determinato full-time; - retribuzione mensile di 2.229,40 euro lordi (comprensivi di 13esima"),
         ("retribuzione 2.229,40 € lordi al mese", None))
verifica("stipendio annuo resta com'era (Primiero)",
         estrai.estrai_compenso("stipendio base annuo di € 23.001,72 oltre all'indennità"), ("stipendio base 23.001,72 € l'anno, più indennità", None))

print("Datore «Casa …» davanti al tipo di struttura")
# 01/12 sera: la novità OPI «Casa Sacra Famiglia RSA e Centro diurno Alzheimer – Rovereto – Ricerca» aveva il datore
# «RSA e Centro diurno Alzheimer» e turni «notti, tempo pieno» anche se il testo dice «Tempo pieno o parziale».
verifica("datore: «Casa Sacra Famiglia RSA e …»",
         estrai.estrai_datore("Casa Sacra Famiglia RSA e Centro diurno Alzheimer – Rovereto – Ricerca"), "Casa Sacra Famiglia")
verifica("datore: «Casa di Cura Villa Sant'Anna» resta intero",
         estrai.estrai_datore("Casa di Cura Villa Sant'Anna – Merano – lavora con noi"), "Casa di Cura Villa Sant'Anna")
verifica("datore: «La casa di riposo di Silandro» resta", estrai.estrai_datore("La casa di riposo di Silandro cerca nuovi collaboratori/trici"),
         "Casa di riposo di Silandro")
verifica("turni: «Tempo pieno o parziale» è anche part-time",
         estrai.estrai_turni("Si offre: Tempo pieno o parziale; Contratto a tempo indeterminato")[0], "tempo pieno, part-time")

print("Indirizzo dell'incontro copiato dalla risposta")
# 02/12: Residenza Molino conferma il colloquio del 3/12 scrivendo «La struttura si trova in via Molino 11 a Dro», ma il
# calendario aveva solo «LOCATION:Dro» e l'email «(Dro)». La via si copia dal testo, solo se c'è anche il paese.
_fr_mo = "Buongiorno, va bene giovedì alle 9.00. La struttura di trova in via Molino 11 a Dro. Grazie e buona giornata Selene"
verifica("luogo: via e paese dalla risposta (Molino)", uscite.luogo_incontro({"frase": _fr_mo}, "Dro"), "via Molino 11, Dro")
verifica("luogo: senza via resta il paese", uscite.luogo_incontro({"frase": "va bene martedì alle 11"}, "Cles"), "Cles")
verifica("luogo: via di un altro paese non si usa", uscite.luogo_incontro({"frase": "ci vediamo in via Roma 3 a Trento"}, "Dro"), "Dro")
verifica("luogo: via tedesca (Kirchgasse 2, Lajen)",
         uscite.luogo_incontro({"frase": "Wir treffen uns am Montag um 10 Uhr in der Kirchgasse 2 in Lajen."}, "Laion", ["Lajen"]), "Kirchgasse 2, Laion")
verifica("luogo: piazza con il numero dopo la virgola", uscite.luogo_incontro({"frase": "presso la sede in Piazza Duomo, 5 - Cles"}, "Cles"),
         "Piazza Duomo 5, Cles")
verifica("luogo: senza paese niente", uscite.luogo_incontro({"frase": _fr_mo}, None), None)
verifica("calendario: la via nel luogo (Molino)",
         "LOCATION:via Molino 11\\, Dro" in uscite.incontro_ics("Residenza Molino", {"data": "2026-12-03", "ora": "09:00", "frase": _fr_mo}, "x",
                                                                datetime(2026, 12, 2, 9), uscite.luogo_incontro({"frase": _fr_mo}, "Dro")), True)
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2026-12-02", "appuntamenti": uscite.appuntamenti_vicini(
    [{"id": None, "nome": "A.P.S.P. Residenza Molino", "comune": "Dro", "luogo": "via Molino 11, Dro", "data": "2026-12-03", "ora": "09:00"}],
    date(2026, 12, 2))}, None)
verifica("email: l'appuntamento dice la via", "domani alle 09:00 – colloquio: A.P.S.P. Residenza Molino (via Molino 11, Dro)" in _t, True)

print("Annuncio tolto dalla bacheca prima della scadenza del bando")
# 02/12 sera: Lajen (VdS) «non più in elenco» dal 2/12 e finito tra le «chiuse», ma il bando dice «entro il 09.12.2026»:
# la bacheca VdS toglie gli annunci alla sua data. Con una scadenza futura l'annuncio resta aperto.
_lj = {"id": "lj", "titolo": "Infermiere/a", "scadenza": "2026-12-09", "sparito_dal": "2026-12-02", "primo_visto": "2026-12-01"}
verifica("sparito ma il bando scade il 9/12: non è chiuso", motore.sparito(_lj, date(2026, 12, 2)), False)
verifica("sparito e scadenza passata: chiuso", motore.sparito(_lj, date(2026, 12, 10)), True)
verifica("sparito senza scadenza: chiuso", motore.sparito({**_lj, "scadenza": None}, date(2026, 12, 2)), True)
verifica("mai sparito: non chiuso", motore.sparito({**_lj, "sparito_dal": None}, date(2026, 12, 2)), False)
_mem_lj = {"lj": {**_lj, "url": "https://www.vds-suedtirol.it/x", "datore": "Stiftung Seniorenwohnheim Lajen", "zona": "Laion",
                  "contratto": "P.IVA / libera professione", "email": "info@lajen.example", "punteggio": 60, "ultimo_visto": "2026-12-01"}}
verifica("da contattare: annuncio fuori bacheca ma con bando aperto resta proposto",
         [a["id"] for a in uscite.scegli_da_contattare(_mem_lj, {}, CFG, date(2026, 12, 2))], ["lj"])
_cart_lj = Path(tempfile.mkdtemp())
_vecchio_lj = motore.FILE_ANNUNCI
motore.FILE_ANNUNCI = _cart_lj / "annunci.json"
motore.scrivi_json(motore.FILE_ANNUNCI, _mem_lj)
try:
    import json as _json_lj
    _off_lj = {o["id"]: o for o in _json_lj.loads((uscite.costruisci_sito(CFG, date(2026, 12, 2), _cart_lj / "sito") / "dati.json")
                                                   .read_text(encoding="utf-8"))["offerte"]}["lj"]
finally:
    motore.FILE_ANNUNCI = _vecchio_lj
verifica("app: fuori bacheca ma aperto, non «non più in elenco»", (_off_lj["sparito_dal"], _off_lj.get("fuori_elenco_dal")), (None, "2026-12-02"))

print("Nomi delle strutture leggibili in app e nel resoconto")
# 03/12: nel resoconto dell'app c'erano «A.P.S.P. SUOR FILIPPINA Casa di Soggiorno», «…Residenziali Male' A.P.S.P.»,
# «Beato De Tschiderer Gia' Istituto…», «APSP Citta di Riva», «S.S.Trinita' di Laces»: nomi copiati dall'IPA così come sono.
for _grezzo, _atteso in [
        ("A.P.S.P. SUOR FILIPPINA Casa di Soggiorno", "A.P.S.P. Suor Filippina Casa di Soggiorno"),
        ("Centro Servizi Socio Sanitari e Residenziali Male' A.P.S.P.", "Centro Servizi Socio Sanitari e Residenziali Malè A.P.S.P."),
        ("A.P.S.P. Beato De Tschiderer Gia' Istituto Arcivescovile per Sordi", "A.P.S.P. Beato De Tschiderer Già Istituto Arcivescovile per Sordi"),
        ("APSP Citta di Riva", "APSP Città di Riva"),
        ("APSP Fondo Ospedale della S.S.Trinita' di Laces", "APSP Fondo Ospedale della S.S.Trinità di Laces"),
        ("A.P.S.P. Centro Residenziale 'Abelardo Collini' di Pinzolo", "A.P.S.P. Centro Residenziale 'Abelardo Collini' di Pinzolo"),
        ("APSP 'San Giuseppe' di Primiero", "APSP 'San Giuseppe' di Primiero"),
        ("CITTA' AZZURRA SOC. COOP. BOLZANO", "Città Azzurra Soc. Coop. Bolzano"),
        ("Altershilfe Tschögglberg ÖBPB", "Altershilfe Tschögglberg ÖBPB"),
        ("APSP S. Spirito - Fondazione Montel", "APSP S. Spirito - Fondazione Montel"),
        ("Casa Mia APSP", "Casa Mia APSP"), ("ASUIT", "ASUIT"), (None, None)]:
    verifica(f"nome da mostrare: {_grezzo}", estrai.nome_da_mostrare(_grezzo), _atteso)
_s_sf = {"id": "sf1", "chiave": "s:sf1", "rif": "R-SF1", "nome": "A.P.S.P. SUOR FILIPPINA Casa di Soggiorno", "comune": "Mezzolombardo",
         "minuti": 0, "km": 0, "email": "info@sf.example"}
_righe_sf = invio.resoconto([_s_sf], {}, {"s:sf1": {"inviata_il": "2026-11-18", "a": "info@sf.example"}}, CFG, date(2026, 12, 3))
verifica("resoconto: il nome si legge (Suor Filippina)", [r["nome"] for r in _righe_sf], ["A.P.S.P. Suor Filippina Casa di Soggiorno"])
verifica("resoconto: la chiave resta quella di prima", [r["chiave"] for r in _righe_sf], ["s:sf1"])

print("Annunci simili in fondo alla pagina in italiano (suedtirolerjobs)")
# 03/12: nel giro di prova suedtirolerjobs è arrivato in italiano; il riquadro «Posti di lavoro simili» non si tagliava
# e l'estratto di Schloss Moos mostrava gli annunci di altri datori (Caritas, un hotel in Sicilia, Pegasus).
_sm = ("Freiberufliche Tätigkeit in der Pflege Sozialgenossenschaft Zum Heiligen Vinzenz Wiesen, Pfitsch Vollzeit Teilzeit Freelancer "
       "Projektarbeit 17.11.2026 Sozialgenossenschaft Zum Heiligen Vinzenz Traustonstr. 190 , 39049 Wiesen-Pfitsch Personalabteilung "
       "+39 0472 765179 info@schlossmoos.it Al profilo aziendale Posti di lavoro simili Sozialarbeiter/in (23 Wochenstunden) Brixen "
       "Caritas Krankenpfleger:in (w/m/d) Siculiana, Sizilien ADLER Spa Resorts & Retreats Freiberufler / Freelancer (m/w) Bozen PEGASUS")
_sm_t = estrai.taglia_correlati(_sm)
verifica("simili: «Posti di lavoro simili» si taglia", ("Siculiana" in _sm_t, _sm_t.endswith("Al profilo aziendale")), (False, True))
verifica("simili: il contatto della struttura resta", "info@schlossmoos.it" in _sm_t, True)

print("Conti: le proposte vere delle strutture nel confronto")
# 03/12 sera: dopo il colloquio di Molino (37 €/h + 4% ENPAPI) la pagina Conti → «Offerte a confronto» mostrava solo
# gli annunci, quasi tutti con «compenso non dichiarato, stimo 35 €/h»; Borgo (40), Malè (38), Molino (37), Cles (35),
# Solatrix (35), Cerba (30) non c'erano, anche se il resoconto ha già compenso e netto all'ora col viaggio.
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <confronto-offerte>"):_js.index("// </confronto-offerte>")]
    _prova_js = _pezzo + """
var offerte = [
  { id: "a1", datore: "CHC Italy", zona: "Trento", conti: { netto_ora_porta_a_porta: 26.1, tariffa: 35, tariffa_stimata: true, turni_per_obiettivo: 17 } },
  { id: "36e85170a7c8", datore: "APSP Vannetti", zona: "Rovereto", conti: { netto_ora_porta_a_porta: 21.4, tariffa: 33, tariffa_stimata: false, turni_per_obiettivo: 20 } }];
var resoconto = [
  { chiave: "s:molino", nome: "A.P.S.P. Residenza Molino", comune: "Dro", esito: "sì", euro_ora: 37, netto_ora: 23.48,
    compenso: "37 €/h + 4% ENPAPI (offerto al colloquio del 3/12)", turni_obiettivo: 17, turni_max_mese: 6, basta_da_sola: false },
  { chiave: "s:borgo", nome: "Apsp Borgo", comune: "Borgo Valsugana", esito: "sì", euro_ora: 40, netto_ora: 25.85, compenso: "40 €/h proposti da te", turni_obiettivo: 14 },
  { chiave: "s:no", nome: "Casa X", comune: "Laives", esito: "no", euro_ora: 30, netto_ora: 20 },
  { chiave: "s:muta", nome: "Casa Y", comune: "Trento", esito: "più avanti", euro_ora: null, netto_ora: null },
  { chiave: "36e85170a7c8", nome: "APSP «Clementino Vannetti»", comune: "Rovereto", esito: "sì", euro_ora: 33, netto_ora: 21.42, compenso: "33 €/h", turni_obiettivo: 20 }];
var r = confrontoOfferte(offerte, resoconto);
console.log(JSON.stringify(r.map(function (x) { return [x.tipo, x.nome, Math.round(x.netto), x.nota]; })));
"""
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("conti: nel confronto entrano le proposte delle strutture, in ordine di netto", [x[:3] for x in _ris],
             [["offerta", "CHC Italy, Trento", 26], ["contatto", "Apsp Borgo, Borgo Valsugana", 26],
              ["contatto", "A.P.S.P. Residenza Molino, Dro", 23], ["contatto", "APSP «Clementino Vannetti», Rovereto", 21]])
    verifica("conti: la proposta dice da dove viene il compenso e se basta da sola", _ris[2][3],
             "37 €/h + 4% ENPAPI (offerto al colloquio del 3/12) · da sola non basta: servirebbero 17 turni, ne offre al massimo 6")
    verifica("conti: l'annuncio stimato resta com'era", _ris[0][3], "compenso non dichiarato, stimo 35 €/h, 17 turni")
    # 13/12: Malè (9/12 «al momento non abbiamo necessità», esito «più avanti», 38 €/h) stava sopra Cles, Stella Montis
    # e Molino con «26 turni», come un'offerta aperta per gennaio; Cristani - de Luca («più avanti») era addirittura primo.
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
var offerte = [{ id: "a1", datore: "CHC Italy", zona: "Trento", conti: { netto_ora_porta_a_porta: 26.1, tariffa: 35, tariffa_stimata: true, turni_per_obiettivo: 27 } }];
var resoconto = [
  { chiave: "s:male", nome: "Malè A.P.S.P.", comune: "Malè", esito: "più avanti", euro_ora: 38, netto_ora: 25.3,
    compenso: "38 €/h (quanto pagano a un loro collaboratore per le notti)", turni_obiettivo: 26 },
  { chiave: "s:cri", nome: "APSP Cristani - de Luca", comune: "Mezzocorona", esito: "più avanti", euro_ora: 35, netto_ora: 29.1,
    compenso: "35 €/h", turni_obiettivo: 26, turni_max_mese: 8, basta_da_sola: false },
  { chiave: "s:sm", nome: "Stella Montis", comune: "Borgo d'Anaunia", esito: "sì", euro_ora: 37, netto_ora: 24.3,
    compenso: "37-38 €/h", turni_obiettivo: 26, turni_max_mese: 20, basta_da_sola: false }];
console.log(JSON.stringify(confrontoOfferte(offerte, resoconto).map(function (x) { return [x.nome, x.nota]; })));
"""], capture_output=True, text=True, check=True).stdout)
    verifica("conti: i «più avanti» vanno dopo le offerte aperte", [x[0] for x in _ris],
             ["CHC Italy, Trento", "Stella Montis, Borgo d'Anaunia", "APSP Cristani - de Luca, Mezzocorona", "Malè A.P.S.P., Malè"])
    verifica("conti: un «più avanti» lo dice al posto dei turni", _ris[3][1],
             "38 €/h (quanto pagano a un loro collaboratore per le notti) · più avanti: per ora non contarci")

print("Avvisi email: «Registered Nurse» e «Krankenschwester» sono infermieri")
# 04/12: l'avviso Indeed «Registered Nurse presso Growman Research group – Lavoro da casa» era tra gli scarti con
# «non riguarda infermieri»: l'email lo prende per la parola «nurse», ma il filtro conosceva solo infermier/krankenpfleg.
# Un «Nurse» o una «Krankenschwester» a Bolzano sarebbero spariti allo stesso modo.
_fonte_email = {"nome": "Avvisi email – Indeed", "tipo": "rss", "affidabilita": "aggregatore", "solo_regione": True}
_rn, _rn_m = motore._costruisci({"titolo": "Registered Nurse", "url": "https://it.indeed.com/viewjob?jk=rn",
                                 "sommario": "Registered Nurse Growman Research group Lavoro da casa"},
                                "Registered Nurse Growman Research group Lavoro da casa", None, _fonte_email, CFG, COMUNI, OGGI, [])
verifica("email: «Registered Nurse» da casa è scartato perché fuori regione, non perché non è un infermiere", _rn_m, "fuori regione")
_ks, _ks_m = motore._costruisci({"titolo": "Krankenschwester (m/w/d)", "url": "https://it.indeed.com/viewjob?jk=ks",
                                 "sommario": "Krankenschwester (m/w/d) Seniorenheim Beispiel Bozen, Trentino-Alto Adige"},
                                "Krankenschwester (m/w/d) Seniorenheim Beispiel Bozen, Trentino-Alto Adige", None, _fonte_email, CFG, COMUNI, OGGI, [])
verifica("email: «Krankenschwester» a Bolzano è un annuncio", (_ks_m, (_ks or {}).get("zona")), (None, "Bolzano"))
_mg, _mg_m = motore._costruisci({"titolo": "Clinic Manager", "url": "https://it.indeed.com/viewjob?jk=cm",
                                 "sommario": "Clinic Manager Alberto Locarno Srl Bolzano"},
                                "Clinic Manager Alberto Locarno Srl Bolzano", None, _fonte_email, CFG, COMUNI, OGGI, [])
verifica("email: «Clinic Manager» resta fuori", _mg_m, "non riguarda infermieri")

print("Agenda: niente giorni da offrire finché Michael è dipendente")
# 04/12: «Giorni che puoi offrire» e il modello «Disponibilità del mese» proponevano tutti i giorni di dicembre,
# mentre Michael è dipendente ASDAA fino al 30/12: offrire turni prima non si può.
verifica("config: c'è l'ultimo giorno da dipendente", str(CFG["profilo"].get("dipendente_fino_al")), "2026-12-30")
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <giorni-da-offrire>"):_js.index("// </giorni-da-offrire>")]
    _prova_js = _pezzo + """
console.log(JSON.stringify([
  ["2026-12-04", "2026-12-15", "2026-12-30", "2026-12-31"].map(function (g) { return daOffrire(g, "2026-12", "2026-12-04", "2026-12-30"); }),
  ["2027-01-02"].map(function (g) { return daOffrire(g, "2027-01", "2026-12-04", "2026-12-30"); }),
  daOffrire("2026-12-15", "2026-12", "2026-12-04", ""),
  notaDipendente("2026-12", "2026-12-04", "2026-12-30"),
  notaDipendente("2027-01", "2026-12-04", "2026-12-30"),
  notaDipendente("2027-01", "2027-01-05", "2026-12-30")]));
"""
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("agenda: a dicembre solo dal 31", _ris[0], [False, False, False, True])
    verifica("agenda: gennaio si offre", _ris[1], [True])
    verifica("agenda: senza data nessun limite", _ris[2], True)
    verifica("agenda: la nota lo dice", _ris[3], "Fino al 30/12 sei dipendente: puoi offrire turni solo dal 31/12.")
    verifica("agenda: a gennaio nessuna nota", [_ris[4], _ris[5]], ["", ""])

print("Agenda: i giorni da offrire partono dalla disponibilità detta alle strutture")
# 09/12: l'8-9/12 Michael ha scritto a tutte le strutture «disponibile dal 5/1/2027», ma l'Agenda proponeva di
# offrire il 31/12 e l'1-4/01 (contava solo l'ultimo giorno da dipendente): copiando le disponibilità si sarebbe
# contraddetto. La data detta alle strutture sta in config.yaml → profilo.disponibile_dal.
verifica("config: c'è il primo giorno disponibile", str(CFG["profilo"].get("disponibile_dal")), "2027-01-05")
if shutil.which("node"):
    _prova_js = _pezzo + """
console.log(JSON.stringify([
  ["2026-12-31"].map(function (g) { return daOffrire(g, "2026-12", "2026-12-09", "2026-12-30", "2027-01-05"); }),
  ["2027-01-01", "2027-01-04", "2027-01-05", "2027-01-20"].map(function (g) { return daOffrire(g, "2027-01", "2026-12-09", "2026-12-30", "2027-01-05"); }),
  notaDipendente("2026-12", "2026-12-09", "2026-12-30", "2027-01-05"),
  notaDipendente("2027-01", "2026-12-09", "2026-12-30", "2027-01-05"),
  notaDipendente("2027-01", "2027-01-02", "2026-12-30", "2027-01-05"),
  notaDipendente("2027-01", "2027-01-05", "2026-12-30", "2027-01-05"),
  notaDipendente("2027-02", "2026-12-09", "2026-12-30", "2027-01-05"),
  daOffrire("2027-01-02", "2027-01", "2026-12-09", "2026-12-30", "")]));
"""
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("agenda: il 31/12 non si offre", _ris[0], [False])
    verifica("agenda: gennaio solo dal 5", _ris[1], [False, False, True, True])
    _nota_dal = "Fino al 30/12 sei dipendente e alle strutture hai detto che sei disponibile dal 05/01: puoi offrire turni solo da quel giorno."
    verifica("agenda: la nota lo dice a dicembre e a gennaio", [_ris[2], _ris[3]], [_nota_dal, _nota_dal])
    verifica("agenda: finito il lavoro da dipendente resta la data detta", _ris[4],
             "Alle strutture hai detto che sei disponibile dal 05/01: puoi offrire turni solo da quel giorno.")
    verifica("agenda: dal 5/01 e a febbraio nessuna nota", [_ris[5], _ris[6]], ["", ""])
    verifica("agenda: senza la data vale solo il lavoro da dipendente", _ris[7], True)

print("Contratto: «libero/a professionista» con la barra")
# 05/12: l'avviso Indeed «Infermiere/a libero/a professionista Trentino Alto Adige» (PHD Lifescience) era
# «contratto non indicato» (8/30 punti): la barra tra «libero» e «/a» rompeva la regola della libera professione.
verifica("libero/a professionista è P.IVA",
         estrai.estrai_contratto("Infermiere/a libero/a professionista Trentino Alto Adige PHD Lifescience Srl Trento, Trentino-Alto Adige"),
         "P.IVA / libera professione")
verifica("liberi/e professionisti è P.IVA", estrai.estrai_contratto("Cerchiamo infermieri liberi/e professionisti"),
         "P.IVA / libera professione")
verifica("libera/o professionista è P.IVA", estrai.estrai_contratto("Infermiera/e libera / o professionista"),
         "P.IVA / libera professione")
_phd, _phd_m = motore._costruisci({"titolo": "Infermiere/a libero/a professionista Trentino Alto Adige", "url": "https://it.indeed.com/viewjob?jk=phd",
                                   "sommario": "Infermiere/a libero/a professionista Trentino Alto Adige PHD Lifescience Srl Trento, Trentino-Alto Adige"},
                                  "Infermiere/a libero/a professionista Trentino Alto Adige PHD Lifescience Srl Trento, Trentino-Alto Adige",
                                  None, _fonte_email, CFG, COMUNI, OGGI, [])
verifica("email PHD: contratto P.IVA", (_phd_m, (_phd or {}).get("contratto")), (None, "P.IVA / libera professione"))

print("Avviso Indeed CHC Italy: sigle senza vocali e «M/F M/F»")
# 06/12: l'avviso Indeed «Infermiere P.IVA -(TN) M/F M/F presso CHC ITALY» è entrato con datore «Chc Italy»
# (la sigla CHC abbassata come una parola) e il titolo con «M/F» ripetuto e «-(TN)».
verifica("CHC ITALY → CHC Italy", estrai.nome_leggibile("CHC ITALY"), "CHC Italy")
verifica("sigle senza vocali restano, parole no",
         [estrai.nome_leggibile(x) for x in ("KSH SRL BOLZANO", "CITTA' AZZURRA SOC. COOP. BOLZANO", "CASA DI CURA EREMO")],
         ["KSH SRL Bolzano", "Città Azzurra Soc. Coop. Bolzano", "Casa di Cura Eremo"])
verifica("titolo: «M/F M/F» una volta sola, «-(TN)» → «(TN)»",
         estrai.titolo_leggibile_maiuscolo("Infermiere P.IVA -(TN) M/F M/F", COMUNI), "Infermiere P.IVA (TN) M/F")
verifica("titolo: parole ripetute di proposito restano",
         [estrai.titolo_leggibile_maiuscolo(t, COMUNI) for t in ("Infermiere/a – part-time 18, 20 o 22 h", "Notti 2-3 al mese")],
         ["Infermiere/a – part-time 18, 20 o 22 h", "Notti 2-3 al mese"])
_chc, _chc_m = motore._costruisci({"titolo": "Infermiere P.IVA -(TN) M/F M/F", "url": "https://it.indeed.com/viewjob?jk=chc",
                                   "sommario": "Infermiere P.IVA -(TN) M/F M/F CHC ITALY 38122 Trento"},
                                  "Infermiere P.IVA -(TN) M/F M/F CHC ITALY 38122 Trento",
                                  None, _fonte_email, CFG, COMUNI, OGGI, [])
verifica("email CHC: titolo pulito", (_chc_m, (_chc or {}).get("titolo")), (None, "Infermiere P.IVA (TN) M/F"))
verifica("oggetto CHC: datore con la sigla",
         posta._datore_da_oggetto("Infermiere P.IVA -(TN) M/F M/F presso CHC ITALY", "Infermiere P.IVA -(TN) M/F M/F",
                                  "Infermiere P.IVA -(TN) M/F M/F CHC ITALY 38122 Trento"), "CHC Italy")

# 07/12: nel giro delle 7, che rilegge la posta, l'avviso CHC è tornato senza datore. La prova del 06/12
# chiamava _datore_da_oggetto con il titolo grezzo, ma annunci_da_avviso gli passava il titolo già pulito
# («Infermiere P.IVA (TN) M/F»), diverso dall'oggetto e dal riassunto («… -(TN) M/F M/F»).
_html_chc = ("<table><tr><td><a href='https://cts.indeed.com/v3/chc'>Infermiere P.IVA -(TN) M/F M/F</a>"
             "<div>CHC ITALY</div><div>38122 Trento</div></td></tr></table>")
verifica("avviso CHC dall'email intera: titolo pulito e datore dall'oggetto",
         [(x["titolo"], x.get("datore")) for x in posta.annunci_da_avviso(_html_chc, ["infermier"], {}, "Infermiere P.IVA -(TN) M/F M/F presso CHC ITALY")],
         [("Infermiere P.IVA (TN) M/F", "CHC Italy")])

print("Lettere in coda: la coda vuota non dice «tutte contattate» se restano strutture fuori dalla selezione")
# 07/12 sera: Contatti → «Lettere in coda» diceva «tutte le strutture con un indirizzo sono già state contattate»,
# ma la coda era vuota solo perché `invio.selezione` limita le lettere alle strutture scelte da Michael:
# 58 strutture con un indirizzo (la più vicina a Mezzolombardo) non avevano mai ricevuto nulla.
_str_sel = [{"chiave": "s:a", "nome": "APSP Scelta", "email": "a@a.it", "minuti": 10, "rif": "R-A"},
            {"chiave": "s:b", "nome": "Clinica Vicina", "email": "b@b.it", "minuti": 0, "rif": "R-B"},
            {"chiave": "s:c", "nome": "Casa Lontana", "email": "c@c.it", "minuti": 90, "rif": "R-C"}]
_cfg_sel = {**CFG, "invio": {**(CFG.get("invio") or {}), "selezione": ["APSP Scelta"]}}
_cont_sel = {"s:a": {"inviata_il": "2026-11-17", "a": ["a@a.it"]}}
verifica("coda vuota con la selezione già contattata", invio.coda(_str_sel, {}, _cont_sel, _cfg_sel, OGGI), [])
verifica("fuori selezione: quante e la più vicina",
         [(x["nome"], x["minuti"]) for x in invio.fuori_selezione(_str_sel, {}, _cont_sel, _cfg_sel, OGGI)],
         [("Clinica Vicina", 0), ("Casa Lontana", 90)])
verifica("senza selezione nessuna è «fuori»",
         invio.fuori_selezione(_str_sel, {}, _cont_sel, {**CFG, "invio": {"selezione": []}}, OGGI), [])
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <coda-vuota>"):_js.index("// </coda-vuota>")]
    _prova_js = _pezzo + """
console.log(JSON.stringify([
  notaCodaVuota({fuori_selezione: 58, fuori_prima: {nome: "Centro di Medicina Integrata San Raffaele", minuti: 0}}),
  notaCodaVuota({fuori_selezione: 1, fuori_prima: {nome: "Clinica X", minuti: null}}),
  notaCodaVuota({fuori_selezione: 0}),
  notaCodaVuota({})]));
"""
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("coda vuota: dice quante restano fuori e la più vicina", _ris[0],
             "Le strutture che hai scelto per le lettere sono già state contattate. Altre 58 strutture con un indirizzo "
             "non hanno ancora ricevuto nulla (la più vicina: Centro di Medicina Integrata San Raffaele, 0 min): "
             "si aggiungono alla selezione solo se lo decidi tu.")
    verifica("coda vuota: una sola, senza minuti", _ris[1],
             "Le strutture che hai scelto per le lettere sono già state contattate. Un'altra struttura con un indirizzo "
             "non ha ancora ricevuto nulla (Clinica X): si aggiunge alla selezione solo se lo decidi tu.")
    verifica("coda vuota: davvero tutte contattate", [_ris[2], _ris[3]],
             ["Nessuna lettera in coda: tutte le strutture con un indirizzo sono già state contattate."] * 2)

# Sollecito (09/12): chi non ha mai risposto riceve un solo promemoria, mai alla PEC, mai due volte.
import smtplib as _smtp, os as _os
from datetime import date as _d
from radar import invio as _inv
class _FintoSMTP:
    mandati = []
    def __init__(self, *a, **k): pass
    def login(self, *a): pass
    def send_message(self, m): _FintoSMTP.mandati.append((m["To"], m["Subject"]))
    def quit(self): pass
_vecchio = _smtp.SMTP_SSL; _smtp.SMTP_SSL = _FintoSMTP
_os.environ.setdefault("GMAIL_USER", "prova@example.com"); _os.environ.setdefault("GMAIL_APP_PASSWORD", "x")
_cont = {"a": {"rif": "R-aaa", "inviata_il": "2026-11-17", "a": ["info@rsa.it"], "via": "gmail"},
         "p": {"rif": "R-ppp", "inviata_il": "2026-11-17", "a": ["rsa@pec.it"], "via": "pec"},
         "n": {"rif": "R-nnn", "a": ["x@rsa.it"]}}
_r1 = _inv.rispondi(_cont, "R-aaa", "Primo promemoria", _d(2026, 12, 9), {}, registra=lambda *_: None)
_r2 = _inv.rispondi(_cont, "R-aaa", "Secondo promemoria diverso", _d(2026, 12, 9), {}, registra=lambda *_: None)
_r3 = _inv.rispondi(_cont, "R-ppp", "Promemoria PEC", _d(2026, 12, 9), {}, registra=lambda *_: None)
_r4 = _inv.rispondi(_cont, "R-nnn", "Mai inviata", _d(2026, 12, 9), {}, registra=lambda *_: None)
_smtp.SMTP_SSL = _vecchio
verifica("sollecito: uno solo, all'indirizzo della lettera, mai PEC né senza lettera",
         [_r1, _r2, _r3, _r4, _FintoSMTP.mandati, _cont["a"]["mie_risposte"][0].get("sollecito")],
         [True, False, False, False, [("info@rsa.it", "Infermiere libero professionista – promemoria (Rif. R-aaa)")], True])

print("Appuntamenti: «disponibile dal 5/1» e «proposta una telefonata» non sono appuntamenti")
# 09/12: dopo i promemoria del 9/12 l'app mostrava in «Da fare» «Colloquio · 5 gen» (Stella Montis: «disponibile dal
# 5/1/2027, pronto a concordare i turni e a un colloquio») e «Telefonata · 5 gen» (Bontempelli: «disponibile dal 5/1,
# proposta una telefonata»): la data era l'inizio della disponibilità di Michael e la telefonata una sua proposta.
verifica("esito a mano: «disponibile dal 5/1/2027 … a un colloquio» non è un colloquio",
         invio.incontro_manuale({"aggiornato": "2026-12-09", "prossimo": "9/12: promemoria inviato: disponibile dal 5/1/2027, pronto a concordare i turni e a un colloquio. Aspetta la risposta."}), None)
verifica("esito a mano: «proposta una telefonata» non è una telefonata",
         invio.incontro_manuale({"aggiornato": "2026-12-09", "prossimo": "9/12: risposto alla richiesta di offerta 2027: disponibile dal 5/1, proposta una telefonata per definire le condizioni. Tariffe da proporre al telefono: 38 €/h."}), None)
verifica("risposta: «a partire dal 7 gennaio» non è il giorno del colloquio",
         posta.trova_incontro("Saremmo interessati a un colloquio, visto che è disponibile a partire dal 7 gennaio.", date(2026, 12, 10)), None)
verifica("risposta: il colloquio con la data resta",
         {k: v for k, v in (posta.trova_incontro("Va bene, colloquio il 7/1 alle 10, visto che è disponibile dal 5/1.", date(2026, 12, 10)) or {}).items() if k != "frase"},
         {"data": "2027-01-07", "ora": "10:00"})
verifica("esito a mano: «ha proposto il colloquio per martedì 15/12 alle 10» resta",
         {k: v for k, v in (invio.incontro_manuale({"aggiornato": "2026-12-09", "prossimo": "9/12: la coordinatrice ha proposto il colloquio per martedì 15/12 alle 10."}) or {}).items() if k != "frase"},
         {"data": "2026-12-15", "ora": "10:00"})

print("Resoconto: l'ultima risposta della struttura vince sulle prime")
# 09/12: Solatrix («Al momento stiamo riorganizzando i reparti … Ci faremo vivi noi in caso di necessità») e Malè
# («Al momento non abbiamo necessità, ma ci teniamo in contatto») restavano «Interessati», senza passo: l'esito si leggeva
# su tutte le risposte insieme e vincevano le prime («possiamo vederci», «siamo sempre in difficoltà a reperire infermieri»).
verifica("esito: «ci faremo vivi noi in caso di necessità» è più avanti",
         invio.leggi_esito("Buongiorno Al momento stiamo riorganizzando i reparti e rifacendo la pianta organica. Ci faremo vivi noi in caso di necessità.  Un cordiale saluto")["esito"], "più avanti")
verifica("esito: «non abbiamo necessità, ma ci teniamo in contatto» è più avanti",
         invio.leggi_esito("Grazie Michael. Al momento non abbiamo necessità, ma ci teniamo in contatto. Grazie Gianni Delpero")["esito"], "più avanti")
verifica("esito: «collaboriamo con liberi professionisti, la chiamiamo in caso di necessità» resta sì",
         invio.leggi_esito("Collaboriamo con infermieri liberi professionisti: la chiameremo in caso di necessità.")["esito"], "sì")
verifica("esito: «coperto da personale dipendente, ci teniamo in contatto» resta no",
         invio.leggi_esito("Il servizio infermieristico è coperto da personale dipendente, non abbiamo necessità. Ci teniamo in contatto.")["esito"], "no")
_s_ml = {"id": "ml1", "chiave": "s:ml1", "rif": "R-ML1", "nome": "Casa di Cura Prova", "comune": "Rovereto", "minuti": 40, "km": 30, "email": "info@ml.example"}
_c_ml = {"s:ml1": {"inviata_il": "2026-11-17", "a": "info@ml.example", "risposte": [
    {"data": "2026-11-18", "testo": "Buongiorno possiamo vederci già oggi pomeriggio alle 14.30"},
    {"data": "2026-11-19", "testo": "Va bene Meglio anche per me Se la prenda con calma"},
    {"data": "2026-12-09", "testo": "Buongiorno Al momento stiamo riorganizzando i reparti e rifacendo la pianta organica. Ci faremo vivi noi in caso di necessità."}]}}
_vecchi_manuali = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {}
    _r_ml = invio.resoconto([_s_ml], {}, _c_ml, CFG, date(2026, 12, 9))[0]
    verifica("resoconto: senza esito a mano vince l'ultima risposta", _r_ml["esito"], "più avanti")
    invio.esiti_manuali = lambda percorso=None: {"s:ml1": {"esito": "sì", "aggiornato": "2026-12-08", "prossimo": "8/12: promemoria inviato."}}
    _r_ml = invio.resoconto([_s_ml], {}, _c_ml, CFG, date(2026, 12, 9))[0]
    verifica("resoconto: dopo un «sì» a mano la risposta nuova cambia l'esito", _r_ml["esito"], "più avanti")
    verifica("resoconto: il passo dice che è arrivata una risposta nuova", _r_ml["prossimo"],
             "Nuova risposta del 09/12, letta in automatico come «più avanti» (prima era «sì»): leggila e, se serve, correggi l'esito.")
    _c_ml["s:ml1"]["risposte"][-1] = {"data": "2026-12-09", "testo": "Grazie, a presto."}
    _r_ml = invio.resoconto([_s_ml], {}, _c_ml, CFG, date(2026, 12, 9))[0]
    verifica("resoconto: una risposta nuova senza esito chiaro lascia il «sì»", [_r_ml["esito"], _r_ml["prossimo"]],
             ["sì", "Nuova risposta del 09/12: leggila (prima era «sì»)."])
finally:
    invio.esiti_manuali = _vecchi_manuali

# 09/12 (revisione notte): nel resoconto «38–42 €/h» (Suor Agnese) diventava «42 €/h» e «35–37 €/h» (San Giovanni) «37 €/h»:
# di una forbice si vedeva solo il numero più alto.
print("Compenso: una forbice resta forbice")
verifica("compenso: «38–42 €/h» resta forbice, conta il più basso",
         estrai.estrai_compenso("Usano P.IVA ogni mese a 38–42 €/h (max 10 h/giorno). Tel. 0461 594166."), ("38–42 €/h", 38.0))
verifica("compenso: «(35–37 €/h)»", estrai.estrai_compenso("A dicembre hanno 2 infermieri a P.IVA (35–37 €/h), incarichi in scadenza il 31/12."),
         ("35–37 €/h", 35.0))
verifica("compenso: «tra 30 e 35 €/h»", estrai.estrai_compenso("Pagano tra 30 e 35 €/h a seconda del turno."), ("30–35 €/h", 30.0))
verifica("compenso: una data prima non è una forbice", estrai.estrai_compenso("Colloquio dell'1/12 fatto (35 €/h)."), ("35 €/h", 35.0))
verifica("compenso: importo singolo invariato", estrai.estrai_compenso("Tariffa per liberi professionisti 33 €/h"), ("33 €/h", 33.0))

# 09/12 (revisione notte): Bontempelli aveva nel resoconto «40 €/h», preso da «Tariffe da proporre al telefono: 38/40 €/h + 4%»:
# erano le tariffe che Michael vuole proporre, non quanto paga la struttura.
print("Resoconto: le proposte di Michael non sono il compenso")
_vecchi_manuali = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:bt": {"esito": "in attesa", "aggiornato": "2026-12-09",
        "prossimo": "9/12: Holler aspetta la risposta definitiva dei liberi professionisti già in servizio nel 2026, poi saprà quanto gli servi. Tariffe da proporre al telefono: 38/40 €/h + 4%."}}
    _r_bt = invio.resoconto([{"chiave": "s:bt", "nome": "B"}], {}, {"s:bt": {"inviata_il": "2026-11-17", "risposte": []}}, CFG, date(2026, 12, 10))[0]
    verifica("resoconto: «tariffe da proporre» non è il compenso", (_r_bt["compenso"], _r_bt["euro_ora"]), (None, None))
    invio.esiti_manuali = lambda percorso=None: {"s:bt": {"esito": "sì", "aggiornato": "2026-12-09",
        "prossimo": "Colloquio fatto: pagano 36 €/h. Hai proposto 40 €/h, ci pensano."}}
    _r_bt = invio.resoconto([{"chiave": "s:bt", "nome": "B"}], {}, {"s:bt": {"inviata_il": "2026-11-17", "risposte": []}}, CFG, date(2026, 12, 10))[0]
    verifica("resoconto: vale quanto pagano, non quanto hai proposto", (_r_bt["compenso"], _r_bt["euro_ora"]), ("36 €/h", 36.0))
finally:
    invio.esiti_manuali = _vecchi_manuali

# 09/12 (revisione notte): «Apsp di Primiero» (novità UPIPA), «Apsp Ubaldo Campagnola», «Griesfeld Apsp»: la sigla in minuscolo.
print("Nomi: le sigle degli enti in maiuscolo")
verifica("datore: «Apsp di Primiero»", estrai.estrai_datore("Apsp di Primiero - Proroga termini bando Infermiere"), "APSP di Primiero")
verifica("nome: «Apsp Ubaldo Campagnola»", estrai.nome_da_mostrare("Apsp Ubaldo Campagnola"), "APSP Ubaldo Campagnola")
verifica("nome: «Griesfeld Apsp»", estrai.nome_da_mostrare("Griesfeld Apsp"), "Griesfeld APSP")
verifica("nome: «Apsp \"Redenta Floriani\"»", estrai.nome_da_mostrare('Apsp "Redenta Floriani"'), 'APSP "Redenta Floriani"')
verifica("nome: già giusto resta", estrai.nome_da_mostrare("Casa Mia APSP"), "Casa Mia APSP")
verifica("nome: «Rsa» dentro una parola non cambia", estrai.nome_da_mostrare("Residenza Orsa Bruna"), "Residenza Orsa Bruna")

# 10/12: Città Azzurra ha risposto «La ringrazio per l'invio del curriculum vitae. Saremmo lieti di organizzare un colloquio
# conoscitivo la prossima settimana. Le chiedo se avrebbe disponibilità per un incontro…», e il resoconto diceva
# «Ti hanno chiesto il CV … rispondi a questa email con il CV» (il ringraziamento sembrava una richiesta del CV).
print("Resoconto: un colloquio proposto senza data tocca a Michael")
verifica("CV: un ringraziamento non è una richiesta", [invio.chiede_cv(t) for t in (
    "La ringrazio per l'invio del curriculum vitae.", "Grazie per l'invio del CV, lo valutiamo.", "Potrebbe inviarci il curriculum",
    "chiediamo gentilmente l'invio di un cv.")], [False, False, True, True])
verifica("disponibilità per il colloquio: frasi", [bool(invio.RE_CHIEDE_DISP.search(t)) for t in (
    "Le chiedo se avrebbe disponibilità per un incontro, indicativamente di mattina",
    "Ci può indicare la sua disponibilità per un colloquio?", "Quando potrebbe venire per un colloquio?",
    "Terremo presente la sua disponibilità.", "La ringrazio per la disponibilità, al momento siamo al completo.")],
    [True, True, True, False, False])
_s_ca = {"chiave": "s:ca", "nome": "Città Azzurra Soc. Coop.", "comune": "Bolzano"}
_c_ca = {"s:ca": {"inviata_il": "2026-11-22", "risposte": [
    {"data": "2026-11-23", "testo": "Gentile sig. Panico,\npuò inviarci gentilmente un CV per valutare un possibile colloquio\nconoscitivo?"},
    {"data": "2026-12-10", "testo": "Gentile sig. Panico,\n\nLa ringrazio per l'invio del curriculum vitae.\n\nSaremmo lieti di organizzare un colloquio "
                                    "conoscitivo la prossima\nsettimana. Le chiedo se avrebbe disponibilità per un incontro,\nindicativamente di mattina o nel primo pomeriggio."}],
    "mie_risposte": [{"data": "2026-12-09", "a": "x@ca.example", "allegato": "CV_Michael.pdf"}]}}
_vecchi_manuali = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:ca": {"esito": "in attesa", "aggiornato": "2026-12-09", "prossimo": "9/12: CV inviato."}}
    _r_ca = invio.resoconto([_s_ca], {}, _c_ca, CFG, date(2026, 12, 10))[0]
    verifica("resoconto: colloquio proposto senza data → tocca a te, senza CV", (_r_ca["esito"], _r_ca["prossimo"]),
             ("da fare", "Il 10/12 ti hanno proposto un colloquio e chiedono quando puoi: rispondi alla loro email con giorni e orari."))
    _c_ca["s:ca"]["mie_risposte"].append({"data": "2026-12-10", "a": "x@ca.example"})
    _r_ca = invio.resoconto([_s_ca], {}, _c_ca, CFG, date(2026, 12, 11))[0]
    verifica("resoconto: dopo la tua risposta tocca a loro", (_r_ca["esito"], _r_ca["prossimo"]),
             ("hai risposto", "Hai risposto il 10/12: ora tocca a loro fissare il colloquio."))
finally:
    invio.esiti_manuali = _vecchi_manuali

# 10/12: Vannetti («domani si riunirà la commissione per la valutazione del CV. Sarà mia premura contattarla già domani in
# giornata») diventava «più avanti» per la sola parola «CV», e la riga perdeva il «sì» scritto con Michael.
print("Resoconto: chi annuncia di richiamare a giorni non rimanda")
_t_va = ("Come da telefonata intercorsa le comunico che domani si riunirà la commissione per la valutazione del CV.\n"
         "Sarà mia premura contattarla già domani in giornata.\nCordiali saluti\nAZ")
verifica("esito: «contattarla già domani» non è «più avanti»", invio.leggi_esito(_t_va)["esito"], "da leggere")
verifica("esito: «ci mandi il CV, la contatteremo in caso di necessità» resta «più avanti»",
         invio.leggi_esito("Ci mandi il CV, la contatteremo in caso di necessità.")["esito"], "più avanti")
_c_va = {"s:va": {"inviata_il": "2026-11-17", "risposte": [
    {"data": "2026-11-19", "testo": "Non c'è un numero minimo di ore. Solitamente prima di fare le notti passa un po' di tempo."},
    {"data": "2026-12-10", "testo": _t_va, "incontro": {"data": "2026-12-11", "ora": None, "tipo": "telefonata"}}]}}
_vecchi_manuali = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:va": {"esito": "sì", "aggiornato": "2026-12-08", "prossimo": "8/12: CV inviato."}}
    _r_va = invio.resoconto([{"chiave": "s:va", "nome": "V"}], {}, _c_va, CFG, date(2026, 12, 10))[0]
    verifica("resoconto: senza altro di chiaro il «sì» resta («Telefonata confermata», al femminile)", (_r_va["esito"], _r_va["prossimo"]),
             ("sì", "10/12: Telefonata confermata per venerdì 11/12 (data letta in automatico: controllala)."))
    _c_va["s:va"]["risposte"][0]["testo"] += " Possiamo fare un colloquio."
    _r_va = invio.resoconto([{"chiave": "s:va", "nome": "V"}], {}, _c_va, CFG, date(2026, 12, 10))[0]
    verifica("resoconto: il «sì» resta e il passo dice quando chiamano", (_r_va["esito"], _r_va["prossimo"]),
             ("sì", "Nuova risposta del 10/12: telefonata di venerdì 11/12 (letta in automatico: controllala)."))
finally:
    invio.esiti_manuali = _vecchi_manuali

# 10/12: Endrizzi (9/12) «in questo momento non siamo alla ricerca di infermieri, … la contatteremo nel caso avessimo bisogno»
# era «da leggere»; Michael l'ha classificata «no».
print("Esiti: «non siamo alla ricerca» è un no")
verifica("esito: Endrizzi 9/12", invio.leggi_esito("Buongiorno, in questo momento non siamo alla ricerca di infermieri, protocolliamo la sua "
         "richiesta e la contatteremo nel caso avessimo bisogno di integrare il nostro organico")["esito"], "no")
verifica("esito: «non stiamo cercando infermieri» è no", invio.leggi_esito("Al momento non stiamo cercando infermieri.")["esito"], "no")
verifica("esito: «siamo alla ricerca di infermieri» resta sì", invio.leggi_esito("Siamo alla ricerca di infermieri, possiamo sentirci?")["esito"], "sì")

# 10/12 (revisione sera): Città Azzurra «…verranno discussi direttamente in sede di colloquio.\n\nPossiamo fare settimana
# prossima alle ore 11? Il giorno 16?» aveva `incontro: null`: il giorno senza mese («il giorno 16») non si leggeva.
print("Appuntamenti: «il giorno 16» senza mese")
_t_ca16 = ("Le confermo che stiamo valutando collaborazioni con infermieri in libera professione con partita IVA.\n\n"
           "I turni saranno diurni, mentre il monte ore previsto, le mansioni e gli altri dettagli operativi verranno discussi "
           "direttamente in sede di colloquio.\n\nPossiamo fare settimana prossima alle ore 11? Il giorno 16?\nCordiali saluti,\n\n"
           "Simone Moser\n\n*dr. Simone Moser*\n☏* +39 **346 3035771*")
_inc = posta.trova_incontro(_t_ca16, date(2026, 12, 10)) or {}
verifica("Città Azzurra 10/12: colloquio mercoledì 16/12 alle 11", (_inc.get("data"), _inc.get("ora")), ("2026-12-16", "11:00"))
_inc = posta.trova_incontro("Possiamo fare un colloquio il giorno 3 alle 10?", date(2026, 12, 10)) or {}
verifica("«il giorno 3» già passato nel mese è del mese dopo", (_inc.get("data"), _inc.get("ora")), ("2027-01-03", "10:00"))
_inc = posta.trova_incontro("Wir könnten ein Gespräch am 16. um 10 Uhr machen.", date(2026, 12, 10)) or {}
verifica("«Gespräch am 16. um 10 Uhr»", (_inc.get("data"), _inc.get("ora")), ("2026-12-16", "10:00"))
verifica("«il giorno 16 dicembre» resta come prima", (posta.trova_incontro("Colloquio il giorno 16 dicembre alle 9", date(2026, 12, 10)) or {}).get("data"),
         "2026-12-16")
verifica("«turno di giorno 12 ore» non è una data", posta.trova_incontro("Il colloquio riguarda il turno di giorno 12 ore.", date(2026, 12, 10)), None)

# 10/12 (revisione sera): l'esito a mano di Città Azzurra (aggiornato 10/12, «Aspetta data e ora») vinceva sulle due risposte
# arrivate lo stesso giorno più tardi, con la data: il passo restava «Aspetta data e ora» accanto al colloquio del 16/12.
print("Esiti a mano: risposta dello stesso giorno con un appuntamento")
_c_ca16 = {"s:ca": {"inviata_il": "2026-11-22", "risposte": [
    {"data": "2026-12-10", "testo": "Saremmo lieti di organizzare un colloquio conoscitivo la prossima settimana."},
    {"data": "2026-12-10", "testo": _t_ca16, "incontro": {"data": "2026-12-16", "ora": "11:00"}},
    {"data": "2026-12-10", "testo": "Possiamo programmare in presenza?"}]}}
_vecchi_manuali = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:ca": {"esito": "sì", "aggiornato": "2026-12-10",
                                                          "prossimo": "10/12: propone un colloquio la settimana prossima. Aspetta data e ora."}}
    _r = invio.resoconto([{"chiave": "s:ca", "nome": "C"}], {}, _c_ca16, CFG, date(2026, 12, 10))[0]
    verifica("Città Azzurra: il passo dice il colloquio arrivato dopo", (_r["esito"], _r["prossimo"]),
             ("sì", "Risposta del 10/12: colloquio di mercoledì 16/12 alle 11:00 (letta in automatico: controllala). "
                    "Passo scritto il 10/12: propone un colloquio la settimana prossima. Aspetta data e ora."))
    # 12/12: «Passo scritto il 10/12: 10/12: Simone Moser…» in Contatti: la data uguale all'inizio del passo si scrive una volta.
    verifica("passo: la stessa data non si ripete", invio.passo_scritto("2026-12-10", "10/12: propone un colloquio."),
             "Passo scritto il 10/12: propone un colloquio.")
    verifica("passo: una data diversa all'inizio resta", invio.passo_scritto("2026-12-10", "9/12: lettera inviata."),
             "Passo scritto il 10/12: 9/12: lettera inviata.")
    invio.esiti_manuali = lambda percorso=None: {"s:ca": {"esito": "sì", "aggiornato": "2026-12-10",
                                                          "prossimo": "10/12: colloquio mercoledì 16/12 alle 11 in presenza."}}
    _r = invio.resoconto([{"chiave": "s:ca", "nome": "C"}], {}, _c_ca16, CFG, date(2026, 12, 10))[0]
    verifica("se il passo a mano ha già la data, resta com'è", _r["prossimo"], "10/12: colloquio mercoledì 16/12 alle 11 in presenza.")
finally:
    invio.esiti_manuali = _vecchi_manuali

# 11/12: «Infermiere P.IVA (TN)» di «CHC Italy (Cerba HealthCare)» (a mano, Indeed) e «Infermiere P.IVA (TN) M/F» di «CHC Italy»
# (avviso Indeed) erano due offerte P.IVA in elenco e nel confronto: è lo stesso annuncio. Il «M/F» e la parentesi
# nel nome del datore non lo rendono un annuncio diverso.
print("Doppioni: M/F nel titolo e parentesi nel datore")
m9 = {"m": {"id": "m", "titolo": "Infermiere P.IVA (TN)", "datore": "CHC Italy (Cerba HealthCare)", "zona": "Trento", "origine": "manuale",
            "contratto": "P.IVA / libera professione", "pubblicato": "2026-10-28", "punteggio": 55, "primo_visto": "2026-11-12"},
      "a": {"id": "a", "titolo": "Infermiere P.IVA (TN) M/F", "datore": "CHC Italy", "zona": "Trento",
            "contratto": "P.IVA / libera professione", "pubblicato": "2026-12-06", "punteggio": 55, "primo_visto": "2026-12-06"},
      "x": {"id": "x", "titolo": "Infermiere P.IVA (TN)", "datore": "Italiassistenza (Cerba)", "zona": "Trento",
            "contratto": "P.IVA / libera professione", "pubblicato": "2026-12-01", "punteggio": 55, "primo_visto": "2026-12-01"}}
motore.segna_doppioni(m9, date(2026, 12, 11))
verifica("CHC Italy: l'avviso «M/F» è doppione dell'annuncio a mano", (m9["m"].get("doppione_di"), m9["a"].get("doppione_di")), (None, "m"))
verifica("un altro datore con lo stesso titolo resta a sé", m9["x"].get("doppione_di"), None)
verifica("il segno di genere si toglie, «libero/a» no", (motore._chiave_titolo("Infermiere/a libero/a professionista M/F M/F"),
         motore._chiave_titolo("Pflegefachkraft (m/w/d)")), (estrai.chiave("Infermiere/a libero/a professionista"), "pflegefachkraft"))

# 11/12: APSP Anaunia compariva tre volte in Contatti e due volte in «Da richiamare» (economo@ il 17/11, info@ e coordinatore@
# il 24/11): stessa struttura, stesso dominio. Nel resoconto è una riga sola, con gli altri indirizzi a cui si è scritto.
print("Resoconto: una struttura scritta a più indirizzi è una riga sola")
_s_an = [{"chiave": "s:a1", "nome": "APSP Anaunia", "comune": "Predaia"}, {"chiave": "s:a2", "nome": "APSP Anaunia (coordinatore)", "comune": "Predaia"},
         {"chiave": "s:a3", "nome": "APSP Anaunia (info)", "comune": "Predaia"},
         {"chiave": "s:k1", "nome": "Seniorenwohnheim Benjamin Kofler (Salorno)", "comune": "Salorno"},
         {"chiave": "s:k2", "nome": "Casa di riposo St. Anna (Termeno)", "comune": "Termeno"}]
_c_an = {"s:a1": {"inviata_il": "2026-11-17", "a": ["economo@apsptaio.org"], "risposte": []},
         "s:a2": {"inviata_il": "2026-11-24", "a": ["coordinatore@apsptaio.org"], "risposte": [], "mie_risposte": [{"data": "2026-12-09"}]},
         "s:a3": {"inviata_il": "2026-11-24", "a": ["info@apsptaio.org"], "risposte": []},
         "s:k1": {"inviata_il": "2026-11-22", "a": ["info@kofler.it"], "risposte": []},
         "s:k2": {"inviata_il": "2026-11-22", "a": ["info@bzgue.org"], "risposte": []}}
_vecchi_manuali = invio.esiti_manuali
try:
    _passo_an = "10/12: rimandata la mail a info@ e coordinatore@ con il CV. Aspetta la chiamata."
    invio.esiti_manuali = lambda percorso=None: {k: {"esito": "in attesa", "aggiornato": "2026-12-10", "prossimo": _passo_an} for k in ("s:a2", "s:a3")}
    _rr = invio.resoconto(_s_an, {}, _c_an, CFG, date(2026, 12, 11))
    _an = [r for r in _rr if "Anaunia" in r["nome"]]
    verifica("Anaunia: una riga sola, col passo, il nome senza parentesi e la prima lettera",
             [(r["nome"], r["prossimo"], r["inviata_il"]) for r in _an], [("APSP Anaunia", _passo_an, "2026-11-17")])
    verifica("Anaunia: gli altri indirizzi restano a portata di mano", sorted(_an[0].get("anche_a") or []),
             sorted({"economo@apsptaio.org", "coordinatore@apsptaio.org", "info@apsptaio.org"} - set(_c_an[_an[0]["chiave"]]["a"])))
    verifica("Anaunia: il sollecito mandato a uno solo degli indirizzi si vede", _an[0]["mia_risposta_il"], "2026-12-09")
    verifica("strutture diverse con la parentesi restano due righe", len(_rr), 3)
    # 15/12: in Altro → Strutture (e tra i luoghi del Planner) APSP Anaunia era ancora tre schede, ognuna con la sua lettera
    # «già inviata». Le schede seguono la stessa unione del resoconto: una scheda col nome senza parentesi e gli altri indirizzi.
    _s_app = [{**s, "email": (_c_an[s["chiave"]]["a"] or [None])[0], "note": "Sede a Taio" if s["chiave"] == "s:a1" else None,
               "contatto": {"inviata_il": _c_an[s["chiave"]]["inviata_il"], "via": "gmail",
                            "risposte": [{"data": "2026-12-01", "testo": "ok"}] if s["chiave"] == "s:a1" else []}} for s in _s_an]
    _su = invio.strutture_unite(_s_app, _rr)
    _an_s = [s for s in _su if "Anaunia" in s["nome"]]
    verifica("Strutture: Anaunia una scheda sola, con il nome senza parentesi", [(s["chiave"], s["nome"]) for s in _an_s],
             [(_an[0]["chiave"], "APSP Anaunia")])
    verifica("Strutture: la scheda dice la prima lettera e tiene le risposte arrivate agli altri indirizzi",
             (_an_s[0]["contatto"]["inviata_il"], [r["data"] for r in _an_s[0]["contatto"]["risposte"]]), ("2026-11-17", ["2026-12-01"]))
    verifica("Strutture: gli altri indirizzi sono nella nota", all(x in (_an_s[0]["note"] or "") for x in _an[0]["anche_a"]), True)
    verifica("Strutture: le altre strutture restano", len(_su), 3)
    verifica("Strutture: l'elenco di partenza non cambia", (len(_s_app), _s_app[1]["nome"]), (5, "APSP Anaunia (coordinatore)"))
finally:
    invio.esiti_manuali = _vecchi_manuali

print("Agenda: perché non ci sono giorni da offrire")
# 11/12: a dicembre l'Agenda diceva «Nessun giorno da offrire in questo mese senza toccare i giorni liberi»:
# il motivo era la disponibilità dal 05/01, non i giorni liberi.
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <giorni-da-offrire>"):_js.index("// </giorni-da-offrire>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
console.log(JSON.stringify([testoNienteDaOffrire("2026-12", "2026-12-11", "2026-12-30", "2027-01-05"),
  testoNienteDaOffrire("2027-01", "2026-12-11", "2026-12-30", "2027-01-05"),
  notaDipendente("2026-12", "2026-12-04", "2026-12-30", "2026-12-31")]));
"""], capture_output=True, text=True, check=True).stdout)
    verifica("agenda: a dicembre il motivo è la data", _ris[0], "Nessun giorno da offrire in questo mese: puoi offrire turni dal 05/01.")
    verifica("agenda: a gennaio il motivo sono i giorni liberi", _ris[1], "Nessun giorno da offrire in questo mese senza toccare i giorni liberi.")
    verifica("agenda: disponibile dal giorno dopo le dimissioni, nota di prima", _ris[2], "Fino al 30/12 sei dipendente: puoi offrire turni solo dal 31/12.")

print("Esiti a mano: una proposta di Michael non è un appuntamento")
# 11/12 sera: due regole con lo stesso nome (RE_PROPOSTA_MIA); la seconda, per il compenso, sostituiva quella degli
# appuntamenti e «proposta una telefonata per giovedì 17/12 alle 10» tornava in app, calendario ed email.
for _p in ("9/12: proposta una telefonata per giovedì 17/12 alle 10.", "9/12: hai chiesto un colloquio per giovedì 17/12 alle 9.",
           "9/12: hai suggerito il colloquio per giovedì 17/12 alle 9."):
    verifica(f"nessun appuntamento: {_p}", invio.incontro_manuale({"aggiornato": "2026-12-09", "prossimo": _p}), None)
verifica("un colloquio fissato da loro resta", (invio.incontro_manuale({"aggiornato": "2026-12-09",
         "prossimo": "9/12: la coordinatrice ha proposto il colloquio per giovedì 17/12 alle 9."}) or {}).get("data"), "2026-12-17")

print("Compenso dal passo: la tariffa di riferimento di Michael non è la loro")
# 11/12 sera: Stella Montis «38 €/h» in Contatti e in «Offerte a confronto» dal passo «Al colloquio chiedi: … tariffa
# (riferimento 38 €/h giorno, 40 notti/festivi +4% ENPAPI)».
_passo_sm = ("Colloquio venerdì 11/12 ore 15 (Fondo). Copertura maternità: proposta indicativa 30-38 ore/settimana. Al colloquio "
             "chiedi: a P.IVA o contratto, durata, tipi di turni, data di inizio, tariffa (riferimento 38 €/h giorno, 40 notti/festivi +4% ENPAPI).")
verifica("Stella Montis: nessun compenso dalla domanda da fare", estrai.estrai_compenso(invio.senza_proposte_mie(_passo_sm))[1], None)
verifica("la loro tariffa di riferimento resta", estrai.estrai_compenso(invio.senza_proposte_mie(
         "10/12: telefonata. La loro tariffa di riferimento è 36 €/h."))[1], 36)
verifica("San Giovanni: «A voce 33 €/h» resta", estrai.estrai_compenso(invio.senza_proposte_mie(
         "10/12: telefonata. Le mail si erano perse; passano tutto al direttore. A voce 33 €/h. Sotto casa."))[1], 33)

print("Oggi: «Aspetta la chiamata» se chiamano loro, «Da richiamare» se tocca a Michael")
# 11/12 sera: Vannetti e Anaunia erano «Da richiamare» mentre il passo dice di aspettare la loro chiamata.
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <etichetta-telefono>"):_js.index("// </etichetta-telefono>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
console.log(JSON.stringify([
  etichettaTelefono({esito: "sì", prossimo: "10/12: telefonata con Zencher, a voce positivo. Per iscritto: l'11/12 la commissione valuta il CV e lui ti chiama in giornata. Non è ancora una conferma scritta: aspetta la sua chiamata/mail."}),
  etichettaTelefono({esito: "in attesa", prossimo: "10/12: rimandata la mail a info@ e coordinatore@ con il CV, chiesta richiamata del direttore. Aspetta la chiamata; tel. 0463 467617."}),
  etichettaTelefono({esito: "più avanti", prossimo: "9/12: richiamali a metà gennaio per i turni."}),
  etichettaTelefono({esito: "da fare", prossimo: "Ti hanno chiesto il numero: chiamali."})]));
"""], capture_output=True, text=True, check=True).stdout)
    verifica("Vannetti: aspetta la chiamata", _ris[0], "Aspetta la chiamata")
    verifica("Anaunia: aspetta la chiamata", _ris[1], "Aspetta la chiamata")
    verifica("richiamali: tocca a Michael", _ris[2], "Da richiamare")
    verifica("da fare resta «Tocca a te»", _ris[3], "Tocca a te")

print("Oggi: «Tocca a te» quando il passo chiede a Michael di fare qualcosa adesso")
# 12/12: Stella Montis («Manca la conferma scritta: chiedila con tariffa, turni e data di inizio») non era in «Da fare»:
# la lista guardava solo le parole del telefono. Un imperativo per adesso è un compito; non se è per il colloquio,
# per più avanti o in negativo.
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <etichetta-telefono>"):_js.index("// </etichetta-telefono>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
console.log(JSON.stringify([
  passoToccaATe("11/12 colloquio: 30-38 ore a settimana confermate a voce (copertura maternità), circa 37-38 €/h + 4% ENPAPI. Manca la conferma scritta: chiedila con tariffa, turni e data di inizio."),
  passoToccaATe("9/12: Selene conferma dal 5/1. Chiede le tue disponibilità di gennaio, altrimenti ti mette lei i turni. Tocca a te rispondere."),
  passoToccaATe("Colloquio venerdì 11/12 ore 15 (Fondo). Al colloquio chiedi: a P.IVA o contratto, durata, tariffa."),
  passoToccaATe("9/12: si faranno vivi loro. Non sollecitare: ricontatta a metà gennaio 2027."),
  passoToccaATe("A.P.S.P. Casa Laner: se serve il modulo, lo compili. Manca la conferma scritta."),
  passoToccaATe("10/12: Gli hai risposto sì e chiesto se è a P.IVA. Tariffa da chiedere al colloquio. Aspetta data e ora."),
  passoToccaATe("Niente da fare: non chiamarli."),
  etichettaTelefono({esito: "sì", prossimo: "Manca la conferma scritta: chiedila con tariffa, turni e data di inizio."})]));
"""], capture_output=True, text=True, check=True).stdout)
    verifica("Stella Montis: chiedila = tocca a te", _ris[0], True)
    verifica("Molino: «Tocca a te rispondere»", _ris[1], True)
    verifica("«Al colloquio chiedi» non è per adesso", _ris[2], False)
    verifica("«ricontatta a metà gennaio» non è per adesso", _ris[3], False)
    verifica("«la conferma» (nome) non è un imperativo", _ris[4], False)
    verifica("«da chiedere al colloquio» non è un imperativo", _ris[5], False)
    verifica("«non chiamarli» non è un compito", _ris[6], False)
    verifica("etichetta: Tocca a te", _ris[7], "Tocca a te")

print("Resoconto: i turni al mese scritti nel passo valgono come massimo")
# 12/12: in Conti → «Offerte a confronto» APSP Cristani - de Luca era prima con «35 €/h · 26 turni», come se da sola bastasse,
# mentre il passo dice «hanno un budget per circa 8 turni al mese a 35 €/h». Molino lo diceva solo perché `turni_max_mese`
# era scritto a mano. Se il campo manca, il resoconto legge dal passo «N turni al mese» (in una forbice il più alto).
_vecchi_manuali = invio.esiti_manuali
try:
    _passi = {"s:cd": "9/12: comunicata la disponibilità dal 5/1/2027. Secondo Memo hanno un budget per circa 8 turni al mese a 35 €/h.",
              "s:ma": "Collaborano con P.IVA (7–15 turni/mese da 8 h) a 35 €/h.",
              "s:va": "11/12: minimo di 80 ore al mese, aumentabili. 33 €/h.",
              "s:pr": "Tariffe a 35 €/h. Hai proposto 12 turni al mese."}
    invio.esiti_manuali = lambda percorso=None: {k: {"esito": "più avanti", "aggiornato": "2026-12-09", "prossimo": v} for k, v in _passi.items()}
    _cc = {k: {"inviata_il": "2026-11-17", "risposte": []} for k in _passi}
    _rr = {r["chiave"]: r for r in invio.resoconto([{"chiave": k, "nome": k, "km": 10, "minuti": 10} for k in _passi], {}, _cc, CFG, date(2026, 12, 12))}
    verifica("Cristani: circa 8 turni al mese = massimo 8", (_rr["s:cd"]["euro_ora"], _rr["s:cd"]["turni_max_mese"], _rr["s:cd"]["basta_da_sola"]), (35, 8, False))
    verifica("forbice 7–15 turni/mese: il più alto", _rr["s:ma"]["turni_max_mese"], 15)
    verifica("80 ore al mese non sono turni", _rr["s:va"]["turni_max_mese"], None)
    verifica("una proposta di Michael non è il loro massimo", _rr["s:pr"]["turni_max_mese"], None)
finally:
    invio.esiti_manuali = _vecchi_manuali

print("Resoconto: notti del mese e ore a settimana scritte nel passo valgono come massimo")
# 12/12 sera: in Conti → «Offerte a confronto» Borgo («fissare 8-10 notti di gennaio») diceva «22 turni» e Stella Montis
# («30-38 ore a settimana», circa 165 h al mese, 20 turni da 8 h) «26 turni», come se da sole bastassero.
_vecchi_manuali = invio.esiti_manuali
try:
    _passi = {"s:bo": ("10/12: telefonata a Laura Fratton per fissare 8-10 notti di gennaio ancora da chiudere. 10 notti da 9 h a 40 €/h = 3.600 €.", None, 9),
              "s:sm": ("11/12 colloquio: 30-38 ore a settimana confermate a voce (copertura maternità), circa 37-38 €/h.", None, None),
              "s:tu": ("Colloquio fatto. 37 €/h.", "copertura maternità, 30-38 h/settimana", None),
              "s:mi": ("Chiedono minimo 20 ore a settimana a 35 €/h.", None, None),
              "s:no": ("10 notti da 9 h a 40 €/h = 3.600 €.", None, 9)}
    invio.esiti_manuali = lambda percorso=None: {k: {"esito": "sì", "aggiornato": "2026-12-10", "prossimo": v[0],
                                                     **({"turni": v[1]} if v[1] else {}), **({"ore_turno": v[2]} if v[2] else {})}
                                                 for k, v in _passi.items()}
    _cc = {k: {"inviata_il": "2026-11-17", "risposte": []} for k in _passi}
    _rr = {r["chiave"]: r for r in invio.resoconto([{"chiave": k, "nome": k, "km": 10, "minuti": 10} for k in _passi], {}, _cc, CFG, date(2026, 12, 12))}
    verifica("Borgo: 8-10 notti di gennaio = massimo 10", (_rr["s:bo"]["turni_max_mese"], _rr["s:bo"]["basta_da_sola"]), (10, False))
    verifica("Stella Montis: 38 ore a settimana = 20 turni da 8 h", (_rr["s:sm"]["turni_max_mese"], _rr["s:sm"]["basta_da_sola"]), (20, False))
    verifica("ore a settimana anche dal campo turni", _rr["s:tu"]["turni_max_mese"], 20)
    verifica("un minimo di ore a settimana non è un massimo", _rr["s:mi"]["turni_max_mese"], None)
    verifica("«10 notti da 9 h» senza mese non è un massimo", _rr["s:no"]["turni_max_mese"], None)
finally:
    invio.esiti_manuali = _vecchi_manuali

print("Resoconto: una forbice scritta a mano vale nei conti col numero più basso")
# 12/12 sera: Stella Montis aveva compenso «37-38 €/h + 4% ENPAPI» ma `euro_ora` 38 scritto a mano: Conti e Planner
# contavano 38, contro la regola del 09/12 (di una forbice per i conti vale il più basso).
_vecchi_manuali = invio.esiti_manuali
try:
    _man = {"s:sm": {"compenso": "37-38 €/h + 4% ENPAPI (a voce, colloquio dell'11/12)", "euro_ora": 38},
            "s:bo": {"compenso": "40 €/h proposti da te (loro di media danno 35)", "euro_ora": 40},
            "s:mo": {"compenso": "37 €/h + 4% ENPAPI (offerto al colloquio del 3/12)", "euro_ora": 37}}
    invio.esiti_manuali = lambda percorso=None: {k: {"esito": "sì", "aggiornato": "2026-12-12", "prossimo": "Colloquio fatto.", **v}
                                                 for k, v in _man.items()}
    _cc = {k: {"inviata_il": "2026-11-17", "risposte": []} for k in _man}
    _rr = {r["chiave"]: r for r in invio.resoconto([{"chiave": k, "nome": k, "km": 10, "minuti": 10} for k in _man], {}, _cc, CFG, date(2026, 12, 12))}
    verifica("Stella Montis: 37-38 €/h conta 37", (_rr["s:sm"]["euro_ora"], _rr["s:sm"]["compenso"].startswith("37-38")), (37.0, True))
    verifica("Borgo: 40 proposti da te resta 40 (non è una forbice)", _rr["s:bo"]["euro_ora"], 40)
    verifica("Molino: 37 resta 37", _rr["s:mo"]["euro_ora"], 37)
finally:
    invio.esiti_manuali = _vecchi_manuali

print("Planner: consigli su riposi, giorni liberi, minimi, obiettivo e tetto")
# 12/12: Michael vuole un planner dove segna i turni giorno per giorno e riceve consigli. Prova con la settimana di
# Memo (ven Vannetti + notte Molino, sab pomeriggio Vannetti) ripetuta su gennaio 2027.
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <planner>"):_js.index("// </planner>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
function t(d, a, b) { return { dove: d, inizio: a, fine: b }; }
var G = {}, n, iso;
for (n = numGiorno("2027-01-04"); n <= numGiorno("2027-01-31"); n++) {
  iso = isoDaNum(n); var dow = (n + 3) % 7;
  if (dow <= 3) G[iso] = [t("Stella", "07:00", "15:00")];
  if (dow === 4) G[iso] = [t("Vannetti", "07:00", "15:00"), t("Molino", "21:00", "06:10")];
  if (dow === 5) G[iso] = [t("Vannetti", "14:00", "22:00")];
}
var S = { Stella: { tariffa: 38, km: 35, minuti: 45, min_ore_mese: 130 }, Vannetti: { tariffa: 33, km: 45, minuti: 40, min_ore_mese: 80 }, Molino: { tariffa: 37, km: 55, minuti: 50, max_turni_mese: 6 } };
var O = { giorni_liberi: 2, max_ore_sett: 48, max_ore_giorno: 13, mesi: 11, limite: 85000, limite_alto: 100000, quota: 0.842, costo_km: 0.25, spese: 250, fondo: 500, obiettivo: 5200, dal: "2027-01-05" };
var r = analizzaMese(G, "2027-01", S, O);
var leggero = {}; leggero["2027-01-05"] = [t("Stella", "07:00", "15:00")]; leggero["2027-01-07"] = [t("Stella", "07:00", "15:00"), t("Molino", "15:10", "21:10")];
var r2 = analizzaMese(leggero, "2027-01", S, O);
console.log(JSON.stringify({ avvisi: r.avvisi.map(function (a) { return a.livello + "|" + a.testo; }), turni: r.turni, ore: r.ore, problemi: r.problemi["2027-01-09"],
  liberi: r.settimane[1].liberi, settimane: r.settimane.length, avvisi2: r2.avvisi.map(function (a) { return a.livello + "|" + a.testo; }), offribili: r2.offribili.slice(0, 3) }));
"""], capture_output=True, text=True, check=True).stdout)
    _t = " || ".join(_ris["avvisi"])
    verifica("planner: riposo corto sabato dopo la notte", "rosso|Solo 7,8 ore di riposo tra Molino e Vannetti il sab 9 gen, sab 16 gen, sab 23 gen e sab 30 gen: ne servono almeno 11." in _t, True)
    verifica("planner: il sabato è segnato da sistemare", _ris["problemi"], ["meno di 11 ore di riposo"])
    verifica("planner: un solo giorno libero", "rosso|Settimane dal lun 4 gen, dal lun 11 gen, dal lun 18 gen e dal lun 25 gen: solo 1 giorno libero (lo smonto non conta). Ne vuoi 2." in _t, True)
    verifica("planner: venerdì troppo lungo", "giallo|17,2 ore di lavoro in un giorno: ven 8 gen, ven 15 gen, ven 22 gen e ven 29 gen." in _t, True)
    verifica("planner: Vannetti sotto il minimo", "giallo|Vannetti: 64 ore su 80 di minimo, mancano 16 ore (circa 2 turni da 8)." in _t, True)
    verifica("planner: ritmo sopra il tetto", "sopra gli 85.000 €" in _t, True)
    verifica("planner: i rossi vengono prima", _ris["avvisi"][0].startswith("rosso|"), True)
    verifica("planner: liberi della seconda settimana di lavoro", _ris["liberi"], ["2027-01-10"])
    verifica("planner: settimane di gennaio 2027", _ris["settimane"], 5)
    _t2 = " || ".join(_ris["avvisi2"])
    verifica("planner: doppio senza tempo di viaggio", "rosso|gio 7 gen: tra Stella e Molino hai 10 minuti, il viaggio ne chiede circa 50." in _t2, True)
    verifica("planner: obiettivo con giorni da offrire", "Al tuo obiettivo mancano" in _t2 and "Giorni liberi da offrire" in _t2, True)
    verifica("planner: non offre prima del 5/1 né i riposi", _ris["offribili"], ["2027-01-06", "2027-01-11", "2027-01-12"])

print("Strutture: ogni comune ha la sua distanza")
# 13/12: in Altro → Strutture («dalla più vicina») APSP Piccolo Spedale (Pieve Tesino), APSP S. Valburga (Ultimo) e
# SOLEA (Fai della Paganella, sopra Mezzolombardo) erano in fondo senza minuti: due comuni mancavano dalla tabella e
# l'IPA scrive «Ultimo» dove la tabella ha «Val d'Ultimo» (con Ulten e St. Walburg come altri nomi, non letti qui).
_senza = [(s["nome"], s["comune"]) for s in uscite.leggi_strutture(COMUNI) if s.get("comune") and s.get("minuti") is None]
verifica("strutture: nessuna struttura con il comune ma senza minuti", _senza, [])
verifica("comuni: «Ultimo» nel titolo senza provincia non è Val d'Ultimo",
         (estrai.trova_comune("Ultimo giorno per candidarsi: infermiere a Trento", "", COMUNI) or {}).get("nome"), "Trento")
verifica("comuni: «Ultimo (BZ)» è Val d'Ultimo",
         (estrai.trova_comune("Infermiere/a – Ultimo (BZ)", "", COMUNI) or {}).get("nome"), "Val d'Ultimo")

print("Contatti: la riga dice il fatto più recente")
# 13/12 sera: in Contatti Stella Montis diceva «Risposta 19/11» anche dopo il colloquio dell'11/12 scritto a mano
# il 12/12, e «Più recenti» non guardava gli esiti a mano. Il resoconto porta `aggiornato`, l'app sceglie il più recente.
_tm.write_text('{"s:a": {"esito": "sì", "aggiornato": "2026-12-12", "prossimo": "11/12 colloquio: 30-38 ore a settimana."}}', encoding="utf-8")
_c = {"s:a": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-11-19", "testo": "Siamo interessati"}], "mie_risposte": [{"data": "2026-12-09"}]}}
_inv.esiti_manuali = lambda percorso=None: _orig(_tm)
verifica("resoconto: c'è il giorno dell'esito a mano",
         _inv.resoconto([{"chiave": "s:a", "nome": "A"}], {}, _c, CFG)[0]["aggiornato"], "2026-12-12")
_inv.esiti_manuali = _orig
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <ultimo-fatto>"):_js.index("// </ultimo-fatto>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
console.log(JSON.stringify([
  ultimoFatto({inviata_il: "2026-11-17", risposta_il: "2026-11-19", mia_risposta_il: "2026-12-09", aggiornato: "2026-12-12"}),
  ultimoFatto({inviata_il: "2026-11-17", risposta_il: "2026-11-17", mia_risposta_il: "2026-11-17", aggiornato: "2026-11-18"}),
  ultimoFatto({inviata_il: "2026-12-09", risposta_il: null, mia_risposta_il: null, aggiornato: "2026-12-09"}),
  ultimoFatto({inviata_il: "2026-11-17", risposta_il: "2026-11-24", mia_risposta_il: "2026-12-09", aggiornato: "2026-12-09"}),
  ultimoFatto({inviata_il: "2026-11-22", risposta_il: "2026-12-10", mia_risposta_il: "2026-12-09", aggiornato: "2026-12-10"})]));
"""], capture_output=True, text=True, check=True).stdout)
    verifica("contatti: il fatto più recente, a pari giorno la risposta", [(x["etichetta"], x["data"]) for x in _ris],
             [("Aggiornato", "2026-12-12"), ("Aggiornato", "2026-11-18"), ("Invio", "2026-12-09"),
              ("Hai risposto", "2026-12-09"), ("Risposta", "2026-12-10")])

print("Offerte di una struttura a cui hai detto no")
# 14/12: «Infermiere P.IVA (TN)» di CHC Italy (Cerba HealthCare) era ogni mattina tra le 5 migliori dell'email e tra
# le «più adatte» dell'app, anche se l'8/12 Michael ha detto no a Cerba (esito a mano). Legame preciso: il campo
# `annunci` dell'esito a mano; i doppioni seguono l'annuncio. Restano visibili, fuori dalle migliori e dalle proposte.
_mem = {"a1": {"id": "a1"}, "a2": {"id": "a2", "doppione_di": "a1"}, "a3": {"id": "a3"}, "a4": {"id": "a4"}}
_es = {"_nota": "x", "s:x": {"esito": "no", "aggiornato": "2026-12-08", "annunci": ["a1"]},
       "s:y": {"esito": "sì", "annunci": ["a3"]}, "s:z": {"esito": "no", "aggiornato": "2026-12-01"}}
_no = motore.annunci_con_no(_mem, _es)
verifica("no: l'annuncio legato e il suo doppione", sorted(_no), ["a1", "a2"])
verifica("no: giorno e struttura", _no["a2"], {"data": "2026-12-08", "chiave": "s:x"})
_att = [{"id": i, "titolo": i, "punteggio": 60 - n} for n, i in enumerate(["a1", "a3", "a4", "a5", "a6", "a7", "a8"])]
verifica("no: fuori dalle 5 migliori", [r["id"] for r in motore.cinque_migliori(_att, _no)], ["a3", "a4", "a5", "a6", "a7"])
_mem2 = {"c1": {"id": "c1", "titolo": "Infermiere P.IVA", "datore": "Cerba", "email": "x@cerba.it", "punteggio": 60,
                "contratto": "P.IVA / libera professione", "primo_visto": "2026-11-10", "ultimo_visto": "2026-11-12"},
         "c2": {"id": "c2", "titolo": "Infermiere P.IVA", "datore": "Altra", "email": "y@altra.it", "punteggio": 50,
                "contratto": "P.IVA / libera professione", "primo_visto": "2026-11-10", "ultimo_visto": "2026-11-12"}}
verifica("no: non si propone di scrivere a chi hai detto no",
         [a["id"] for a in uscite.scegli_da_contattare(_mem2, {}, CFG, OGGI, esiti={"s:x": {"esito": "no", "annunci": ["c1"]}})], ["c2"])
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <da-proporre>"):_js.index("// </da-proporre>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
console.log(JSON.stringify([daProporre({id: "a"}), daProporre({id: "b", struttura_no: {data: "2026-12-08"}}),
  notaStrutturaNo({struttura_no: {data: "2026-12-08", nome: "Cerba HealthCare"}}), notaStrutturaNo({})]));
"""], capture_output=True, text=True, check=True).stdout)
    verifica("app: chi ha avuto un no non è tra le più adatte né nel confronto", _ris[:2], [True, False])
    verifica("app: la scheda dice perché", _ris[2:],
             ["Con Cerba HealthCare l'esito è «no» dal 08/12 (vedi Contatti): l'offerta resta qui per memoria, ma non è tra le più adatte né nel confronto.", None])

print("Oggi: un compito con una scadenza («Portare entro il 16/12…») è in «Da fare»")
# 14/12 sera: Vannetti «Portare entro il 16/12 codice fiscale, attestato di laurea e assicurazione RC» non era in «Da fare»:
# «Portare» (infinito) non era tra i verbi di un compito e «entro» contava come «non adesso». Una scadenza con la data
# è un compito; «entro gennaio / entro fine mese» resta per più avanti.
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <etichetta-telefono>"):_js.index("// </etichetta-telefono>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
console.log(JSON.stringify([
  passoToccaATe("14/12: Vannetti ha chiamato: fissati i turni di affiancamento (sono nel calendario). Portare entro il 16/12 codice fiscale, attestato di laurea e assicurazione RC professionale (promemoria mar 15/12 alle 9)."),
  passoToccaATe("Consegna entro il 20/12 il modulo firmato."),
  passoToccaATe("Rispondi entro gennaio con le disponibilità."),
  passoToccaATe("Manda entro fine mese la fattura."),
  passoToccaATe("Porta il CV al colloquio."),
  passoToccaATe("Non portare nulla: ci pensano loro."),
  etichettaTelefono({esito: "sì", prossimo: "14/12: Vannetti ha chiamato. Portare entro il 16/12 codice fiscale."})]));
"""], capture_output=True, text=True, check=True).stdout)
    verifica("Vannetti: portare i documenti entro il 16/12 = tocca a te", _ris[0], True)
    verifica("«Consegna entro il 20/12» = tocca a te", _ris[1], True)
    verifica("«entro gennaio» resta per più avanti", _ris[2], False)
    verifica("«entro fine mese» resta per più avanti", _ris[3], False)
    verifica("«al colloquio» non è per adesso", _ris[4], False)
    verifica("«Non portare» non è un compito", _ris[5], False)
    verifica("Vannetti: etichetta «Tocca a te», non «Da richiamare»", _ris[6], "Tocca a te")

print("App: avviso quando la posta delle strutture non viene letta da più di un giorno")
# 14/12 sera: GitHub non faceva partire i giri pianificati dal 13/12 mattina; il giro di prova del 14/12 aveva aggiornato
# l'app («Aggiornato il 14/12 11:53»), ma la posta era ferma al 13/12 e l'app non lo diceva: Michael poteva credere che
# nessuna struttura avesse risposto. Il sito porta il giorno dell'ultima lettura (`posta_letta`) e l'app avvisa.
with tempfile.TemporaryDirectory() as _t:
    uscite.costruisci_sito(CFG, OGGI, Path(_t))
    _dati = _json.loads((Path(_t) / "dati.json").read_text(encoding="utf-8"))
    verifica("sito: c'è il giorno dell'ultima lettura della posta",
             _dati.get("posta_letta") == (motore.leggi_json(RADICE / "data" / "posta_stato.json", {}).get("data") or None), True)
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <avviso-posta>"):_js.index("// </avviso-posta>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
console.log(JSON.stringify([
  avvisoPosta("2026-12-13", new Date(2026, 11, 14, 21, 45)),
  avvisoPosta("2026-12-13", new Date(2026, 11, 14, 9, 0)),
  avvisoPosta("2026-12-14", new Date(2026, 11, 14, 21, 45)),
  avvisoPosta("2026-12-10", new Date(2026, 11, 14, 7, 0)),
  avvisoPosta(null, new Date(2026, 11, 14, 21, 45))]));
"""], capture_output=True, text=True, check=True).stdout)
    verifica("posta del 13/12, sera del 14/12: avviso", (_ris[0] or "").startswith("Risposte delle strutture controllate l'ultima volta il 13/12"), True)
    verifica("posta del 13/12, mattina presto del 14/12: ancora niente avviso", _ris[1], None)
    verifica("posta di oggi: niente avviso", _ris[2], None)
    verifica("posta ferma da giorni: avviso anche al mattino", (_ris[3] or "").startswith("Risposte delle strutture controllate l'ultima volta il 10/12"), True)
    verifica("posta non configurata: niente avviso", _ris[4], None)

print("Incontro proposto con «ti proporrei / ha proposto» + giorno e ora, senza la parola colloquio")
# 15/12: Vannetti (14/12) «Ti proporrei il giorno 17/12 ad ore 11.00 qui in ufficio da me così ti diamo anche la divisa e
# badge» e il passo a mano «Grott ha proposto giovedì 17/12 alle 11 nel suo ufficio» non davano nessun appuntamento:
# mancava la parola «colloquio/incontro». In app, calendario ed email restava la vecchia telefonata dell'11/12.
_vt = ("Buongiorno Michael,\nho sentito la coordinatrice Gretel.\nTi proporrei il giorno 17/12 ad ore 11.00 qui in ufficio da me "
       "così ti diamo anche la divisa e badge e successivamente vai in RSA Fontana dalla Coordinatrice.")
verifica("Vannetti: «ti proporrei il giorno 17/12 ad ore 11.00» è un appuntamento",
         {k: v for k, v in (posta.trova_incontro(_vt, date(2026, 12, 14)) or {}).items() if k != "frase"}, {"data": "2026-12-17", "ora": "11:00"})
verifica("Vannetti: passo a mano «ha proposto giovedì 17/12 alle 11»",
         {k: v for k, v in (invio.incontro_manuale({"aggiornato": "2026-12-14", "prossimo": "14/12: Grott (Risorse umane) ha proposto giovedì 17/12 alle 11 nel suo ufficio (via Vannetti 6, Rovereto) per divisa e badge. Hai già risposto tu (14/12)."}) or {}).items() if k != "frase"},
         {"data": "2026-12-17", "ora": "11:00"})
verifica("proposta di Michael («hai proposto giovedì 17/12 alle 11») resta no",
         invio.incontro_manuale({"aggiornato": "2026-12-14", "prossimo": "14/12: hai proposto giovedì 17/12 alle 11. Aspetta la conferma."}), None)
verifica("«proponiamo 35 €/h dal 5/1» non è un appuntamento", posta.trova_incontro("Le proponiamo 35 €/h a partire dal 5/1 alle stesse condizioni.", date(2026, 12, 14)), None)
verifica("«proponiamo un compenso … il 20/12 le faremo sapere» no",
         posta.trova_incontro("Le proponiamo un compenso di 35 €/h; entro il 20/12 alle 12 le faremo sapere.", date(2026, 12, 14)), None)
verifica("«propongo sabato 19/12 alle 9» della struttura sì",
         (posta.trova_incontro("Le propongo sabato 19/12 alle 9 in struttura per conoscerci.", date(2026, 12, 14)) or {}).get("data"), "2026-12-19")
verifica("proposta senza ora no", posta.trova_incontro("Ti proporrei il giorno 17/12, fammi sapere.", date(2026, 12, 14)), None)

print("Rete: «HTTP 202» (Gruppo Bonvicini) è passeggero, si riprova")
# 15/12: Gruppo Bonvicini risponde ogni tanto «HTTP 202» (pagina accettata ma vuota) e un minuto dopo 200: 3 volte in 4 giorni
# il report e l'email dicevano «Problemi con le fonti: Gruppo Bonvicini – risposta HTTP 202», un falso allarme. Si riprova una
# volta come per i 5xx; se resta 202 l'annuncio già noto non viene dato per sparito né riletto male.
from radar import rete as _rete
class _Risp:
    def __init__(self, codice): self.status_code, self.headers, self.text, self.encoding = codice, {"Content-Type": "text/html"}, "<html>ok</html>", "utf-8"
    def close(self): pass
class _Sess:
    def __init__(self, codici): self.codici, self.headers = list(codici), {}
    def get(self, *a, **k): return _Risp(self.codici.pop(0))
_r = _rete.Rete({"pausa_secondi": 0})
_r.permesso = lambda url: True
_r.sessione = _Sess([202, 200])
_orig_sleep = _rete.time.sleep
_rete.time.sleep = lambda s: None
verifica("202 poi 200: la pagina si legge", _r.get("https://www.gruppobonvicini.it/lavora-con-noi/"), ("<html>ok</html>", None))
_r.sessione = _Sess([202, 202])
verifica("202 due volte: errore", _r.get("https://www.gruppobonvicini.it/lavora-con-noi/")[1], "risposta HTTP 202")
_r.sessione = _Sess([404, 200])
verifica("404: niente secondo tentativo", _r.get("https://example.org/x")[1], "risposta HTTP 404")
_rete.time.sleep = _orig_sleep
verifica("202 passeggero per la memoria degli annunci", motore._passeggero("risposta HTTP 202"), True)
verifica("404 non passeggero", motore._passeggero("risposta HTTP 404"), False)

print("Avvio: un controllo della posta pianificato fa il giro del mattino se oggi manca")
# 16/12: dal 14/12 GitHub fa partire gli avvii pianificati con ore di ritardo o per niente. Il controllo della posta delle
# 21:43 UTC del 15/12 è partito alle 04:31 UTC del 16/12 ed è stato saltato; i giri del mattino (05:13 e 06:13 UTC) alle 11:45
# di Roma non erano ancora partiti: niente email del mattino per il terzo giorno, proprio il giorno del colloquio di Città
# Azzurra. Ogni avvio pianificato che arriva dopo le 7 deve poter fare il giro del mattino, se oggi non è ancora stato fatto.
from radar.__main__ import decidi_giro
verifica("posta pianificata alle 11:45, mattino non fatto → mattino", decidi_giro(True, False, "schedule", 11, False), "mattino")
verifica("posta pianificata alle 11:45, mattino già fatto → posta", decidi_giro(True, False, "schedule", 11, True), "posta")
verifica("posta pianificata alle 05:31 → posta (si salta dopo)", decidi_giro(True, False, "schedule", 5, False), "posta")
verifica("posta pianificata alle 23 → posta (niente email del mattino di notte)", decidi_giro(True, False, "schedule", 23, False), "posta")
verifica("posta avviata a mano resta posta", decidi_giro(True, False, "workflow_dispatch", 11, False), "posta")
verifica("mattino pianificato alle 6 → salta", decidi_giro(False, True, "schedule", 6, False), "salta")
# 16/12: l'avvio delle 06:13 UTC arrivato alle 17:14 UTC, col giro del mattino già fatto, si fermava senza leggere la posta.
verifica("mattino pianificato già fatto → posta (le risposte si leggono comunque)", decidi_giro(False, True, "schedule", 18, True), "posta")
verifica("mattino pianificato già fatto alle 6 → posta (poi si salta per l'ora)", decidi_giro(False, True, "schedule", 6, True), "posta")
verifica("mattino pianificato alle 7 → mattino", decidi_giro(False, True, "schedule", 7, False), "mattino")
verifica("giro di prova (push) → normale", decidi_giro(False, False, "push", 11, False), "normale")

print("Esiti: un no dopo il colloquio non è un sì")
# 16/12: Borgo, dopo il colloquio del 24/11, scrive «mi dispiace informarLa che al momento non sarà possibile avviare una
# collaborazione. La ringrazio comunque per essere venuto al colloquio… Qualora in futuro dovessero presentarsi esigenze,
# non esiterò a ricontattarti»: il Radar lo leggeva «sì» per la sola parola «colloquio» (già fatto, non proposto).
from radar import invio as _inv
_borgo = ("Buongiorno,\ndopo essermi confrontata con il Direttore, mi dispiace informarLa che al momento non sarà possibile "
          "avviare una collaborazione.\nLa ringrazio comunque per essere venuto al colloquio e per la disponibilità dimostrata. "
          "Qualora in futuro dovessero presentarsi esigenze, non esiterò a ricontattarti.\nLe auguro una buona giornata")
verifica("Borgo 16/12: no per ora, porta aperta → più avanti", _inv.leggi_esito(_borgo)["esito"], "più avanti")
verifica("no dopo il colloquio senza porta aperta → no",
         _inv.leggi_esito("Mi dispiace comunicarLe che non sarà possibile avviare una collaborazione. Grazie per il colloquio.")["esito"], "no")
verifica("colloquio proposto resta sì", _inv.leggi_esito("Saremmo lieti di fissare un colloquio la prossima settimana.")["esito"], "sì")
verifica("«purtroppo non è possibile» il turno, ma colloquio → resta sì",
         _inv.leggi_esito("Possiamo fissare un colloquio? Purtroppo non è possibile il sabato.")["esito"], "sì")

print("Appuntamenti: due date a scelta non sono un colloquio fissato")
# 16/12: Campagnola (Avio) scrive «Propongo alcune date: * Giovedì 17 ore 14 * Lunedì 21 ore 10.30»; app, email e calendario
# dicevano «domani alle 14:00 – colloquio», ma Michael doveva ancora scegliere.
from radar import posta as _po
_avio = ("Ringrazio per il messaggio.\n\nMi farebbe piacere poterla incontrare personalmente per approfondire insieme la proposta.\n\n"
         "Resto volentieri in attesa di un riscontro per concordare un appuntamento.\n\nPropongo alcune date:\n\n"
         "*\tGiovedì 17 ore 14\n*\tLunedì 21 ore 10.30\n\nGrazie\n\nMorena")
verifica("Avio: due date a scelta", _po.date_proposte(_avio, date(2026, 12, 16)),
         [{"data": "2026-12-17", "ora": "14:00"}, {"data": "2026-12-21", "ora": "10:30"}])
verifica("Avio: nessun appuntamento fissato", _po.trova_incontro(_avio, date(2026, 12, 16)), None)
verifica("una sola data proposta resta un appuntamento",
         _po.trova_incontro("Ti proporrei il giorno 17/12 ad ore 11.00 qui in ufficio da me.", date(2026, 12, 14))["data"], "2026-12-17")
verifica("due date senza parola di scelta: nessuna scelta",
         _po.date_proposte("Colloquio giovedì 17 ore 14, affiancamento lunedì 21 ore 7.", date(2026, 12, 16)), [])
_c_av = {"s:av": {"inviata_il": "2026-11-18", "risposte": [{"data": "2026-12-16", "testo": _avio, "incontro": None}], "mie_risposte": []}}
_vecchi_manuali2 = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:av": {"esito": "in attesa", "aggiornato": "2026-12-09", "prossimo": "9/12: promemoria."}}
    _r_av = invio.resoconto([{"chiave": "s:av", "nome": "APSP Ubaldo Campagnola", "comune": "Avio"}], {}, _c_av, CFG, date(2026, 12, 16))[0]
    verifica("Avio: tocca a te scegliere la data", (_r_av["esito"], _r_av["prossimo"]),
             ("da fare", "Il 16/12 ti hanno proposto un colloquio a scelta: giovedì 17/12 alle 14:00 o lunedì 21/12 alle 10:30. "
                         "Scegline una e rispondi alla loro email (non è ancora fissato)."))
    _c_av["s:av"]["mie_risposte"] = [{"data": "2026-12-17", "a": "m@apspavio.example"}]
    _r_av = invio.resoconto([{"chiave": "s:av", "nome": "APSP Ubaldo Campagnola", "comune": "Avio"}], {}, _c_av, CFG, date(2026, 12, 17))[0]
    verifica("Avio: dopo la tua risposta tocca a loro confermare", (_r_av["esito"], _r_av["prossimo"]),
             ("hai risposto", "Hai risposto il 17/12: ora tocca a loro confermare il colloquio."))
finally:
    invio.esiti_manuali = _vecchi_manuali2

print("Risposte: i turni assegnati dalla struttura si leggono uno per uno")
# 16/12: Molino manda «ti comunico i turni di gennaio! 6 gennaio: sp / 7 gennaio: p / 17 gennaio: notte …»; email e app
# dicevano solo «notti» e «leggila».
_molino = ("Buona sera,\nti comunico i turni di gennaio!\n\n6 gennaio: sp\n7 gennaio: p\n17 gennaio: notte\n22 gennaio: m\n"
           "23 gennaio: so\n30 gennaio: so\n\nBuona serata\n\nSelene")
verifica("Molino: sei turni", _po.turni_assegnati(_molino), ["6/1 SP", "7/1 P", "17/1 notte", "22/1 M", "23/1 SO", "30/1 SO"])
verifica("Molino: turni della risposta", _inv.leggi_esito(_molino)["turni"],
         "6 turni assegnati: 6/1 SP, 7/1 P, 17/1 notte, 22/1 M, 23/1 SO, 30/1 SO")
verifica("una data sola non è un elenco di turni", _po.turni_assegnati("Va bene dal 5 gennaio.\n30 gennaio: so"), [])
verifica("orari del turno senza data: niente elenco", _po.turni_assegnati("M: 6.00-13.30\nN: 21.00-6.10"), [])
_c_mo = {"s:mo": {"inviata_il": "2026-11-18", "risposte": [{"data": "2026-12-16", "testo": _molino}], "mie_risposte": []}}
try:
    invio.esiti_manuali = lambda percorso=None: {"s:mo": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "Aspetta i turni di gennaio."}}
    _r_mo = invio.resoconto([{"chiave": "s:mo", "nome": "A.P.S.P. Residenza Molino", "comune": "Dro"}], {}, _c_mo, CFG, date(2026, 12, 16))[0]
    verifica("Molino: il passo elenca i turni", (_r_mo["esito"], _r_mo["prossimo"]),
             ("sì", "16/12: ti hanno mandato i turni: 6/1 SP, 7/1 P, 17/1 notte, 22/1 M, 23/1 SO, 30/1 SO. "
                    "Segnali nel calendario e controlla che non si sovrappongano agli altri."))
finally:
    invio.esiti_manuali = _vecchi_manuali2

print("Appuntamenti: le date a scelta già passate escono dal passo")
# 17/12: il giorno dopo la proposta di Campagnola il passo diceva «a scelta: lunedì 21/12 alle 10:30. Scegline una»
# (una data sola), e passate tutte e due la riga tornava «sì», «leggila e, se serve, correggi l'esito».
_c_av2 = {"s:av": {"inviata_il": "2026-11-18", "risposte": [{"data": "2026-12-16", "testo": _avio, "incontro": None}], "mie_risposte": []}}
try:
    invio.esiti_manuali = lambda percorso=None: {"s:av": {"esito": "in attesa", "aggiornato": "2026-12-09", "prossimo": "9/12: promemoria."}}
    _r_av = invio.resoconto([{"chiave": "s:av", "nome": "APSP Ubaldo Campagnola", "comune": "Avio"}], {}, _c_av2, CFG, date(2026, 12, 18))[0]
    verifica("Avio il 18/12: resta una data", (_r_av["esito"], _r_av["prossimo"]),
             ("da fare", "Il 16/12 ti hanno proposto 2 date per il colloquio: resta lunedì 21/12 alle 10:30 (l'altra è passata). "
                         "Rispondi alla loro email per confermarla (non è ancora fissato)."))
    _r_av = invio.resoconto([{"chiave": "s:av", "nome": "APSP Ubaldo Campagnola", "comune": "Avio"}], {}, _c_av2, CFG, date(2026, 12, 22))[0]
    verifica("Avio il 22/12: date tutte passate", (_r_av["esito"], _r_av["prossimo"]),
             ("da fare", "Le date proposte il 16/12 per il colloquio (giovedì 17/12 alle 14:00, lunedì 21/12 alle 10:30) "
                         "sono passate e il Radar non vede una tua risposta (vede solo quelle mandate dall'app): se il colloquio "
                         "l'hai fissato o fatto per conto tuo, scrivi con Claude l'esito; altrimenti scrivi alla loro email per fissarne un'altra."))
    _c_av2["s:av"]["mie_risposte"] = [{"data": "2026-12-18", "a": "m@apspavio.example"}]
    _r_av = invio.resoconto([{"chiave": "s:av", "nome": "APSP Ubaldo Campagnola", "comune": "Avio"}], {}, _c_av2, CFG, date(2026, 12, 22))[0]
    verifica("Avio: con la tua risposta resta «tocca a loro»", (_r_av["esito"], _r_av["prossimo"]),
             ("hai risposto", "Hai risposto il 18/12: ora tocca a loro confermare il colloquio."))
    # 20/12 (revisione sera): il 21/12 la data rimasta è oggi stesso. Il passo diceva «resta lunedì 21/12 alle 10:30 …
    # rispondi per confermarla» anche nel giro delle 11:45 (da una settimana il giro del mattino parte verso mezzogiorno),
    # quando l'ora era già passata. Ora: «oggi alle 10:30» prima dell'ora, «passate» dopo.
    _c_av2["s:av"]["mie_risposte"] = []
    _r_av = invio.resoconto([{"chiave": "s:av", "nome": "APSP Ubaldo Campagnola", "comune": "Avio"}], {}, _c_av2, CFG,
                            date(2026, 12, 21), ora="07:05")[0]
    verifica("Avio il 21/12 alle 7: la data rimasta è oggi", (_r_av["esito"], _r_av["prossimo"]),
             ("da fare", "Il 16/12 ti hanno proposto 2 date per il colloquio: resta oggi (lunedì 21/12) alle 10:30 (l'altra è passata). "
                         "Se vuoi andarci, conferma subito rispondendo alla loro email (non è ancora fissato)."))
    _r_av = invio.resoconto([{"chiave": "s:av", "nome": "APSP Ubaldo Campagnola", "comune": "Avio"}], {}, _c_av2, CFG,
                            date(2026, 12, 21), ora="11:45")[0]
    verifica("Avio il 21/12 alle 11:45: anche l'ultima è passata", (_r_av["esito"], _r_av["prossimo"]),
             ("da fare", "Le date proposte il 16/12 per il colloquio (giovedì 17/12 alle 14:00, lunedì 21/12 alle 10:30) "
                         "sono passate e il Radar non vede una tua risposta (vede solo quelle mandate dall'app): se il colloquio "
                         "l'hai fissato o fatto per conto tuo, scrivi con Claude l'esito; altrimenti scrivi alla loro email per fissarne un'altra."))
    _r_av = invio.resoconto([{"chiave": "s:av", "nome": "APSP Ubaldo Campagnola", "comune": "Avio"}], {}, _c_av2, CFG,
                            date(2026, 12, 18), ora="11:45")[0]
    verifica("Avio il 18/12: l'ora conta solo per le date di oggi", _r_av["prossimo"].startswith(
        "Il 16/12 ti hanno proposto 2 date per il colloquio: resta lunedì 21/12 alle 10:30"), True)
finally:
    invio.esiti_manuali = _vecchi_manuali2

print("Risposte: affiancamento e visita medica annunciati dalla struttura vanno nel passo")
# 17/12: Molino scrive «ho già inserito 5 turni di affiancamento… Ci sarà da fare la visita del medico competente: appena mi
# danno le disponibilità comunico la data!» e Contatti diceva solo «Nuova risposta del 17/12: leggila (prima era «sì»)».
_molino2 = ("Buongiorno,\nda turnistica ho già inserito 5 turni di affiancamento all\u2019interno delle date che ho comunicato.\n"
            "Ci sarà da fare la visita del medico competente: appena mi danno le disponibilità comunico la data!\n\n"
            "Buona giornata\n\nSelene Rossi")
verifica("Molino 17/12: cose annunciate", _po.cose_annunciate(_molino2),
         ["5 turni di affiancamento", "visita dal medico competente da fare (la data te la comunicano loro)"])
verifica("affiancamento a parole", _po.cose_annunciate("Faremo due giorni di affiancamento a gennaio."), ["2 turni di affiancamento"])
verifica("niente annunci: lista vuota", _po.cose_annunciate("Le comunico che al momento non abbiamo necessità."), [])
verifica("«non comunicheremo la data»: nessuna data da loro",
         _po.cose_annunciate("Serve la visita medica. Non comunicheremo la data prima di gennaio."), ["visita medica da fare"])
_c_mo2 = {"s:mo": {"inviata_il": "2026-11-18", "risposte": [{"data": "2026-12-16", "testo": _molino},
                                                             {"data": "2026-12-17", "testo": _molino2}], "mie_risposte": []}}
try:
    invio.esiti_manuali = lambda percorso=None: {"s:mo": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "Aspetta i turni di gennaio."}}
    _r_mo = invio.resoconto([{"chiave": "s:mo", "nome": "A.P.S.P. Residenza Molino", "comune": "Dro"}], {}, _c_mo2, CFG, date(2026, 12, 17))[0]
    verifica("Molino 17/12: il passo dice cosa è arrivato", (_r_mo["esito"], _r_mo["prossimo"]),
             ("sì", "Nuova risposta del 17/12: 5 turni di affiancamento; visita dal medico competente da fare "
                    "(la data te la comunicano loro). Resta «sì» (letta in automatico: controllala)."))
finally:
    invio.esiti_manuali = _vecchi_manuali2

print("Risposte: un no letto in automatico dice cosa hanno scritto")
# 18/12: Borgo ha scritto il 16/12 «mi dispiace informarLa che al momento non sarà possibile avviare una collaborazione…
# Qualora in futuro dovessero presentarsi esigenze, non esiterò a ricontattarti» e Contatti diceva solo «letta in automatico
# come «più avanti» (prima era «in attesa»): leggila e, se serve, correggi l'esito», senza dire che era un no.
_borgo = ("Buongiorno,\ndopo essermi confrontata con il Direttore, mi dispiace informarLa che al momento non sarà possibile avviare "
          "una collaborazione.\nLa ringrazio comunque per essere venuto al colloquio e per la disponibilità dimostrata. Qualora in "
          "futuro dovessero presentarsi esigenze, non esiterò a ricontattarti.\nLe auguro una buona giornata\n\nLaura Fratton\n"
          "Coordinatrice dei Servizi Sanitari\nPartita IVA 00988390225")
verifica("Borgo 16/12: frasi del no", invio.frasi_del_no(_borgo),
         ["dopo essermi confrontata con il Direttore, mi dispiace informarLa che al momento non sarà possibile avviare una collaborazione",
          "Qualora in futuro dovessero presentarsi esigenze, non esiterò a ricontattarti"])
verifica("Endrizzi: no senza porta aperta", invio.frasi_del_no("Buongiorno, in questo momento non siamo alla ricerca di infermieri. Cordiali saluti"),
         ["Buongiorno, in questo momento non siamo alla ricerca di infermieri"])
verifica("un sì non ha frasi del no", invio.frasi_del_no("Siamo interessati, possiamo fissare un colloquio?"), [])
_c_bo = {"s:bo": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-12-16", "testo": _borgo}], "mie_risposte": []}}
try:
    invio.esiti_manuali = lambda percorso=None: {"s:bo": {"esito": "in attesa", "aggiornato": "2026-12-10", "prossimo": "Notti di gennaio da fissare."}}
    _r_bo = invio.resoconto([{"chiave": "s:bo", "nome": "APSP S.Lorenzo e S.Maria della Misericordia", "comune": "Borgo Valsugana"}],
                            {}, _c_bo, CFG, date(2026, 12, 18))[0]
    verifica("Borgo: il passo dice il no con le loro parole", (_r_bo["esito"], _r_bo["prossimo"]),
             ("più avanti", "Nuova risposta del 16/12, letta in automatico come «più avanti» (prima era «in attesa»): "
                            "«dopo essermi confrontata con il Direttore, mi dispiace informarLa che al momento non sarà possibile "
                            "avviare una collaborazione»; «Qualora in futuro dovessero presentarsi "
                            "esigenze, non esiterò a ricontattarti». Per ora non contarci; se serve, correggi l'esito."))
finally:
    invio.esiti_manuali = _vecchi_manuali2

print("Email del mattino: le risposte che aspettano Michael")
# 18/12: Campagnola aspetta che Michael confermi lunedì 21/12 alle 10:30 (in app «Tocca a te»), ma l'email del mattino
# diceva «Radar 17/12: niente di nuovo»: Michael legge l'email ogni mattina, l'app non sempre.
_res_df = [{"nome": "APSP Ubaldo Campagnola", "esito": "da fare", "prossimo": "Il 16/12 ti hanno proposto 2 date per il colloquio: "
            "resta lunedì 21/12 alle 10:30 (l'altra è passata). Rispondi alla loro email per confermarla (non è ancora fissato)."},
           {"nome": "Stella Montis", "esito": "sì", "prossimo": "Da definire la divisione."},
           {"nome": "Casa Laner", "esito": "hai risposto", "prossimo": "Hai risposto il 21/11: ora tocca a loro."},
           {"nome": "Senza passo", "esito": "da fare", "prossimo": None}]
verifica("email: da fare solo le righe «da fare»", [x["nome"] for x in uscite.da_fare_email(_res_df)],
         ["APSP Ubaldo Campagnola", "Senza passo"])
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2026-12-18", "da_fare": uscite.da_fare_email(_res_df)}, None)
verifica("email: una risposta che aspetta te non è «niente di nuovo»",
         (_o, "TOCCA A TE" in _t, "- APSP Ubaldo Campagnola: Il 16/12 ti hanno proposto 2 date per il colloquio: resta lunedì 21/12 "
          "alle 10:30 (l'altra è passata). Rispondi alla loro email per confermarla (non è ancora fissato)." in _t,
          "- Senza passo: apri la scheda nell'app" in _t, "Tocca a te" in _h),
         ("Radar 18/12: 2 risposte da dare", True, True, True, True))

print("Novità: lo stesso bando ripubblicato su un altro sito non è nuovo")
# 18/12: il concorso Pergine-Levico-Folgaria (UPIPA, visto il 16/12, scade il 14/01/2027) è uscito anche su OPI Trento;
# la pagina OPI, più recente, è diventata quella visibile e il report del giro la dava tra le novità.
_mem_cp = {"up": {"id": "up", "titolo": "APSP di Pergine - Infermiere", "primo_visto": "2026-12-16", "novita": "nuovo",
                  "data_novita": "2026-12-16", "doppione_di": "opi"},
           "opi": {"id": "opi", "titolo": "A.P.S.P. S. Spirito … bando di concorso", "primo_visto": "2026-12-18", "novita": "nuovo",
                   "data_novita": "2026-12-18"},
           "vero": {"id": "vero", "titolo": "Altro bando", "primo_visto": "2026-12-18", "novita": "nuovo", "data_novita": "2026-12-18"},
           "copia_oggi": {"id": "copia_oggi", "titolo": "Copia di oggi", "primo_visto": "2026-12-18", "doppione_di": "vero"}}
_nuovi_cp = motore.togli_copie_gia_viste([_mem_cp["opi"], _mem_cp["vero"]], _mem_cp, date(2026, 12, 18))
verifica("copia di un bando già visto: fuori dalle novità", [a["id"] for a in _nuovi_cp], ["vero"])
verifica("copia di un bando già visto: prende la novità della prima volta",
         (_mem_cp["opi"]["novita"], _mem_cp["opi"]["data_novita"]), ("nuovo", "2026-12-16"))

print("Turni: un saluto non è un turno")
# 18/12 Molino: «Ho contattato la ditta. Appena mi danno la disponibilità ti faccio sapere! Buon weekend» era salvata con
# turni «weekend/festivi»; a dicembre «buone festività» e «buona notte» farebbero lo stesso.
verifica("«Buon weekend»: niente turni",
         estrai.estrai_turni("Ho contattato la ditta.\nAppena mi danno la disponibilità ti faccio sapere!\n\nBuon weekend\n\nSelene")[0], None)
verifica("«buone festività», «buona notte», «schönes Wochenende»: niente turni",
         [estrai.estrai_turni(t)[0] for t in ("Grazie, auguri di buone festività!", "Buona notte e a presto",
                                              "Schönes Wochenende!", "Buon fine settimana")], [None, None, None, None])
verifica("weekend e notti veri restano", estrai.estrai_turni("Cerchiamo copertura per notti, weekend e festivi.")[0],
         "notti, weekend/festivi")

print("Turni: date con il turno accanto, anche senza i due punti")
# 18/12 Vannetti (coordinatrice Gretel): «Ti propongo questi giorni in affiancamento: * 14/01 primo * 15/01 primo
# * 16/01 secondo * 17/01 secondo. Confermo il 26/01 e 27/01 con il primo, il 30/01 con il secondo.» era letto «notti»
# (dalla legenda «notte: dalle 22.00 alle 06.00») e Contatti diceva solo «Nuova risposta del 18/12: leggila».
_vannetti_t = ("Buongiorno Michael,\ngrazie per le disponibilità e per la mail.\nTi propongo questi giorni in affiancamento:\n\n"
               "  *   14/01 primo\n  *   15/01 primo\n  *   16/01 secondo\n  *   17/01 secondo\n  *\n"
               "Confermo il 26/01 e 27/01 con il primo, il 30/01 con il secondo.\n\nL\u2019orario dei turni è:\n"
               "primo: dalle 06.00 alle 14.00\nsecondo: dalle 14.00 alle 22.00\nnotte: dalle 22.00 alle 06.00\n\n"
               "Attendi tuo riscontro.\n\nGrazie\nGG\n\nDott.ssa Gretel Giordano\nCoordinatore dei servizi")
verifica("Vannetti 18/12: sette turni", _po.turni_assegnati(_vannetti_t),
         ["14/1 primo", "15/1 primo", "16/1 secondo", "17/1 secondo", "26/1 primo", "27/1 primo", "30/1 secondo"])
verifica("Vannetti 18/12: turni della risposta",
         invio.leggi_esito(_vannetti_t)["turni"],
         "7 turni assegnati: 14/1 primo, 15/1 primo, 16/1 secondo, 17/1 secondo, 26/1 primo, 27/1 primo, 30/1 secondo")
verifica("«con il direttore», una data sola o una riga senza turno: niente elenco",
         [_po.turni_assegnati(t) for t in ("Confermo il 26/01 con il direttore e il 27/01 con la coordinatrice.",
                                           "14/01 primo\nGrazie", "17/12 ore 11\n18/12 ore 9")], [[], [], []])
_vannetti_ok = "Benissimo grazie mille\nA presto\n\nGG\n\nDott.ssa Gretel Giordano\nCoordinatore dei servizi"
_c_va = {"s:va": {"inviata_il": "2026-11-18", "risposte": [{"data": "2026-12-14", "testo": "Ti proporrei il giorno 17/12 ad ore 11.00 qui in ufficio."},
                                                            {"data": "2026-12-18", "testo": _vannetti_t},
                                                            {"data": "2026-12-18", "testo": _vannetti_ok}], "mie_risposte": []}}
try:
    invio.esiti_manuali = lambda percorso=None: {"s:va": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "14/12: divisa e badge il 17/12."}}
    _r_va = invio.resoconto([{"chiave": "s:va", "nome": "APSP «Clementino Vannetti»", "comune": "Rovereto"}], {}, _c_va, CFG, date(2026, 12, 18))[0]
    verifica("Vannetti 18/12: il passo dice i turni anche se l'ultima risposta è un grazie", (_r_va["esito"], _r_va["prossimo"]),
             ("sì", "18/12: ti hanno mandato i turni: 14/1 primo, 15/1 primo, 16/1 secondo, 17/1 secondo, 26/1 primo, 27/1 primo, "
                    "30/1 secondo. Segnali nel calendario e controlla che non si sovrappongano agli altri."))
    # 19/12 sera: con l'esito sospeso sparivano compenso (33 €/h) e rapporto scritti a mano: Vannetti usciva da
    # Conti → «Offerte a confronto» e dal Planner. Se l'esito a mano resta, restano anche i suoi dati.
    invio.esiti_manuali = lambda percorso=None: {"s:va": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "14/12: divisa e badge il 17/12.",
                                                          "rapporto": "incarico libero professionale", "compenso": "33 €/h", "euro_ora": 33,
                                                          "turni": "minimo 80 ore/mese"}}
    _r_va = invio.resoconto([{"chiave": "s:va", "nome": "APSP «Clementino Vannetti»", "comune": "Rovereto"}], {}, _c_va, CFG, date(2026, 12, 20))[0]
    verifica("Vannetti dopo i turni: restano compenso e rapporto scritti a mano, i turni sono quelli nuovi",
             (_r_va["esito"], _r_va["compenso"], _r_va["euro_ora"], _r_va["rapporto"], _r_va["turni"][:17], bool(_r_va["netto_ora"])),
             ("sì", "33 €/h", 33, "incarico libero professionale", "7 turni assegnati", True))
    invio.esiti_manuali = lambda percorso=None: {"s:va": {"esito": "in attesa", "aggiornato": "2026-12-14", "compenso": "40 €/h proposti da te", "euro_ora": 40}}
    _c_no = {"s:va": {"inviata_il": "2026-11-18", "risposte": [{"data": "2026-12-16", "testo":
             "mi dispiace informarLa che al momento non sarà possibile avviare una collaborazione."}], "mie_risposte": []}}
    _r_no = invio.resoconto([{"chiave": "s:va", "nome": "APSP Borgo", "comune": "Borgo Valsugana"}], {}, _c_no, CFG, date(2026, 12, 20))[0]
    verifica("esito cambiato dalla risposta nuova: i dati a mano non restano", (_r_no["esito"], _r_no["euro_ora"]), ("no", None))
finally:
    invio.esiti_manuali = _vecchi_manuali2

print("Appuntamenti: la visita dal medico competente con data e ora")
# 18/12 Molino: «La visita del medico competente è: 28/12/2026 ore 13:30 amb TN, VIA VITTIME DELLE FOIBE 30.» non dava
# nessun appuntamento (app, calendario, email) e il passo diceva «Nuova risposta del 18/12: leggila (prima era «sì»)».
_molino_v = "Buongiorno.\nLa visita del medico competente è: 28/12/2026 ore 13:30 amb TN, VIA VITTIME DELLE FOIBE 30.\n\nBuona giornata\n\nSelene"
_molino_d = "Ho contattato la ditta.\nAppena mi danno la disponibilità ti faccio sapere!\n\nBuon weekend\n\nSelene"
_iv = _po.trova_incontro(_molino_v, date(2026, 12, 18)) or {}
verifica("Molino 18/12: visita medica", {k: _iv.get(k) for k in ("data", "ora", "tipo", "luogo")},
         {"data": "2026-12-28", "ora": "13:30", "tipo": "visita medica", "luogo": "amb TN, via Vittime delle Foibe 30"})
verifica("visita annunciata senza data: niente appuntamento", _po.trova_incontro(_molino2, date(2026, 12, 17)), None)
verifica("visita con data ma senza via: niente luogo",
         {k: v for k, v in (_po.trova_incontro("La visita medica sarà lunedì 11/01 alle 9.", date(2026, 12, 18)) or {}).items() if k != "frase"},
         {"data": "2027-01-11", "ora": "09:00", "tipo": "visita medica"})
verifica("luogo della visita: quello scritto, non il paese della struttura",
         (uscite.luogo_incontro(_iv, "Dro"), uscite.luogo_incontro({"data": "2027-01-11", "tipo": "visita medica"}, "Dro")),
         ("amb TN, via Vittime delle Foibe 30", None))
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2026-12-18", "appuntamenti": [
    {"nome": "A.P.S.P. Residenza Molino", "comune": "Dro", "luogo": "amb TN, via Vittime delle Foibe 30", **_iv}]}, None)
verifica("email: visita medica con il suo luogo",
         "- lunedì 28 dicembre alle 13:30 – visita medica: A.P.S.P. Residenza Molino (amb TN, via Vittime delle Foibe 30)" in _t, True)
verifica("calendario: «Visita medica» e luogo",
         [r for r in uscite.incontro_ics("Residenza Molino", _iv, "x", datetime(2026, 12, 18, 12, 0), "amb TN, via Vittime delle Foibe 30").split("\r\n")
          if r.startswith(("SUMMARY", "LOCATION"))],
         ["SUMMARY:Visita medica: Residenza Molino", "LOCATION:amb TN\\, via Vittime delle Foibe 30"])
_c_mv = {"s:mo": {"inviata_il": "2026-11-18", "risposte": [{"data": "2026-12-16", "testo": _molino}, {"data": "2026-12-17", "testo": _molino2},
                                                            {"data": "2026-12-18", "testo": _molino_v, "incontro": _iv},
                                                            {"data": "2026-12-18", "testo": _molino_d}], "mie_risposte": []}}
try:
    invio.esiti_manuali = lambda percorso=None: {"s:mo": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "Aspetta i turni di gennaio."}}
    _r_mv = invio.resoconto([{"chiave": "s:mo", "nome": "A.P.S.P. Residenza Molino", "comune": "Dro"}], {}, _c_mv, CFG, date(2026, 12, 18))[0]
    verifica("Molino 18/12: il passo dice la visita", (_r_mv["esito"], _r_mv["prossimo"]),
             ("sì", "18/12: Visita medica fissata per lunedì 28/12 alle 13:30 (amb TN, via Vittime delle Foibe 30) "
                    "(data letta in automatico: controllala)."))
    _r_mv = invio.resoconto([{"chiave": "s:mo", "nome": "A.P.S.P. Residenza Molino", "comune": "Dro"}], {}, _c_mv, CFG, date(2026, 12, 29))[0]
    verifica("Molino 29/12: dopo la visita la domanda giusta", _r_mv["prossimo"],
             "La visita medica di lunedì 28/12 alle 13:30 è passata: com'è andata? Scrivi con Claude l'esito (idoneità, inizio dei turni).")
finally:
    invio.esiti_manuali = _vecchi_manuali2

print("Appuntamenti: la data corretta a mano sostituisce quella letta nella risposta")
# 18/12 sera: Selene scrive la visita il 28/12 alle 13:30, ma Michael nella sua email l'aveva spostata al 29/12
# (il Radar non legge il testo delle email di Michael). Scritta a mano, la data vecchia non deve restare in app.
_ris_v = [{"data": "2026-12-03", "incontro": {"data": "2026-12-03", "ora": "09:00"}},
          {"data": "2026-12-18", "incontro": {"data": "2026-12-28", "ora": "13:30", "tipo": "visita medica"}}]
_mano_v = {"esito": "sì", "aggiornato": "2026-12-18", "incontro": {"data": "2026-12-29", "ora": None, "tipo": "visita medica"}}
verifica("visita spostata a mano: resta solo il 29/12 (il colloquio vecchio resta)",
         [(m["data"], m.get("tipo")) for m in invio.incontri_struttura(_ris_v, _mano_v)],
         [("2026-12-03", None), ("2026-12-29", "visita medica")])
verifica("senza esito a mano restano quelli letti", [m["data"] for m in invio.incontri_struttura(_ris_v, {})], ["2026-12-03", "2026-12-28"])
# 23/12 sera: Selene conferma «la visita del medico competente per 29/12 ore 11:15 a Trento», ma app, calendario ed email
# tenevano le 11:30 scritte a mano il 18/12 (stesso giorno: la risposta nuova veniva scartata). Una risposta arrivata dopo
# la nota a mano, sullo stesso tipo di appuntamento, è l'informazione più nuova e vince.
_ris_v2 = _ris_v + [{"data": "2026-12-23", "incontro": {"data": "2026-12-29", "ora": "11:15", "tipo": "visita medica",
                                                       "luogo": "a Trento in via Vittime delle Foibe 30"}}]
_mano_v2 = dict(_mano_v, incontro={"data": "2026-12-29", "ora": "11:30", "tipo": "visita medica", "luogo": "amb TN"})
verifica("Molino 23/12: la conferma della struttura dopo la nota a mano vince (11:15, non 11:30)",
         [(m["data"], m.get("ora"), m.get("tipo")) for m in invio.incontri_struttura(_ris_v2, _mano_v2)],
         [("2026-12-03", "09:00", None), ("2026-12-29", "11:15", "visita medica")])

print("Esiti: la presa d'atto del rifiuto di Michael resta un «no»")
# 23/12: Michael aveva rifiutato Campagnola (Ala) il 21/12; la coordinatrice risponde «La ringrazio per avermi comunicato la
# sua decisione e per il tempo dedicato al colloquio… le motivazioni che l'hanno portata a declinare la proposta». La parola
# «colloquio» la faceva leggere «sì» e Contatti diceva «letta in automatico come «sì» (prima era «no»)».
_camp_ok = ("Buongiorno Michael,\n\nLa ringrazio per avermi comunicato la sua decisione e per il tempo dedicato al colloquio.\n\n"
            "Comprendo perfettamente le sue valutazioni e le motivazioni che l'hanno portata a declinare la proposta.\n\n"
            "È stato un piacere conoscerla e confrontarmi con lei. Mi auguro che in futuro possano presentarsi altre occasioni di collaborazione.\n\nMorena")
verifica("Campagnola 23/12: presa d'atto del rifiuto = no", invio.leggi_esito(_camp_ok)["esito"], "no")
verifica("un colloquio proposto resta sì", invio.leggi_esito("Saremmo lieti di fissare un colloquio conoscitivo.")["esito"], "sì")
_c_cp = {"s:cp": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-12-23", "testo": _camp_ok}], "mie_risposte": []}}
_vecchi_manuali3 = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:cp": {"esito": "no", "aggiornato": "2026-12-21",
                                                          "prossimo": "21/12: hai rifiutato tu l'incarico. Chiusa.", "euro_ora": 35}}
    _r_cp = invio.resoconto([{"chiave": "s:cp", "nome": "APSP Ubaldo Campagnola", "comune": "Avio"}], {}, _c_cp, CFG, date(2026, 12, 23))[0]
    verifica("Campagnola 23/12: resta «no» con il passo di Michael", (_r_cp["esito"], _r_cp["prossimo"]),
             ("no", "Nuova risposta del 23/12: prendono atto della tua decisione, resta «no». "
                    "Passo scritto il 21/12: hai rifiutato tu l'incarico. Chiusa."))
finally:
    invio.esiti_manuali = _vecchi_manuali3

print("Risposte: un periodo di assenza non è un appuntamento; «14,30» è alle 14:30")
# 23/12 Eremo di Arco: «Le propongo sin d'ora un paio di date: 12 gennaio ore 14,30 oppure 14 gennaio ore 14,30» era letto
# alle 14:00, e nella risposta dopo «Io sarò assente dal 28 dicembre al 3 gennaio. Per il colloquio, lei posteggi…» il Radar
# metteva un colloquio domenica 3/01 (app, calendario) e «da quando: dal 28 dicembre».
from radar import posta as _po2
_eremo1 = ("Gentile Michael\nLa ringrazio per aver contattato la nostra struttura. Le chiedo gentilmente se, nel mese di gennaio, sarà "
           "disponibile per un colloquio conoscitivo. L'ideale per noi è il primo pomeriggio alle 14,30.\nLe propongo sin d'ora un paio di date:\n"
           "12 gennaio ore 14,30 oppure\n14 gennaio ore 14,30\nRimango in attesa di un suo riscontro")
_eremo2 = ("Benissimo. Io sarò assente dal 28 dicembre al 3 gennaio.\nPer il colloquio, lei posteggi vicino alla Casa di Cura e dica alla "
           "Portineria esterna che ha un colloquio con me. Poi mi aspetti sui divanetti di fronte all'Accettazione.\nBuona prosecuzione")
verifica("Eremo: due date a scelta alle 14:30", _po2.date_proposte(_eremo1, date(2026, 12, 23)),
         [{"data": "2027-01-12", "ora": "14:30"}, {"data": "2027-01-14", "ora": "14:30"}])
verifica("Eremo: «assente dal 28 dicembre al 3 gennaio» non è un colloquio", _po2.trova_incontro(_eremo2, date(2026, 12, 23)), None)
verifica("Eremo: l'assenza non è «da quando»", invio.leggi_esito(_eremo2)["da_quando"], None)
verifica("«disponibile dal 7 gennaio» resta «da quando»", invio.leggi_esito("Potrebbe iniziare dal 7 gennaio?")["da_quando"], "dal 7 gennaio")
verifica("un colloquio fissato dopo un periodo resta",
         (_po2.trova_incontro("Sono in ferie dal 28/12 al 3/1. Il colloquio è fissato per il 12/01 alle 14.30.", date(2026, 12, 23)) or {}).get("data"),
         "2027-01-12")

_c_er = {"s:er": {"inviata_il": "2026-12-09", "risposte": [{"data": "2026-12-23", "testo": _eremo1}, {"data": "2026-12-23", "testo": _eremo2}],
                  "mie_risposte": []}}
_r_er = invio.resoconto([{"chiave": "s:er", "nome": "Casa di Cura Eremo", "comune": "Arco"}], {}, _c_er, CFG, date(2026, 12, 24))[0]
verifica("Eremo 24/12: date proposte e «Benissimo» dopo: chiedi quale data hai scelto", (_r_er["esito"], _r_er["prossimo"], _r_er.get("incontro")),
         ("da fare", "Il 23/12 ti hanno proposto un colloquio a scelta (martedì 12/01 alle 14:30 o giovedì 14/01 alle 14:30) e poi hanno "
                     "risposto «Benissimo»: sembra che tu abbia scelto una data dalla tua casella, che il Radar non vede. "
                     "Scrivi con Claude quale, così entra negli appuntamenti.", None))
# 24/12 sera: provato nei giorni dopo. Il 12/01 alle 16 diceva ancora «a scelta (martedì 12/01 … o giovedì 14/01…)», il 13/01
# «a scelta (giovedì 14/01…)» con una data sola, e dal 15/01 la riga tornava «sì, leggila»: se Michael aveva scelto il 12/01,
# nessuno gli chiedeva com'è andato il colloquio.
_er = lambda g, ora=None: invio.resoconto([{"chiave": "s:er", "nome": "Casa di Cura Eremo", "comune": "Arco"}], {}, _c_er, CFG, g, ora=ora)[0]
_inizio_er = ("Il 23/12 ti hanno proposto un colloquio a scelta (martedì 12/01 alle 14:30 o giovedì 14/01 alle 14:30) e poi hanno "
              "risposto «Benissimo»: sembra che tu abbia scelto una data dalla tua casella, che il Radar non vede. ")
verifica("Eremo il 12/01 prima delle 14:30: ancora le due date", _er(date(2027, 1, 12), "10:00")["prossimo"],
         _inizio_er + "Scrivi con Claude quale, così entra negli appuntamenti.")
verifica("Eremo il 12/01 dopo le 14:30 e il 13/01: una data è passata",
         [(_er(date(2027, 1, 12), "16:00")["esito"], _er(date(2027, 1, 12), "16:00")["prossimo"]), _er(date(2027, 1, 13))["prossimo"]],
         [("da fare", _inizio_er + "Se era martedì 12/01, è passato: scrivi con Claude com'è andato il colloquio; se è giovedì 14/01 "
                       "alle 14:30, scrivilo con Claude, così entra negli appuntamenti.")] * 1
         + [_inizio_er + "Se era martedì 12/01, è passato: scrivi con Claude com'è andato il colloquio; se è giovedì 14/01 "
                         "alle 14:30, scrivilo con Claude, così entra negli appuntamenti."])
verifica("Eremo dal 15/01: tutte passate, chiedi com'è andato", (_er(date(2027, 1, 15))["esito"], _er(date(2027, 1, 15))["prossimo"]),
         ("da fare", _inizio_er + "Le date sono passate: se sei andato al colloquio, scrivi con Claude com'è andato "
                                  "(turni, ore al mese, compenso, da quando)."))

print("App: frase del Radar delle offerte")
# 19/12: in Oggi c'era «Nessuna novità dall'ultimo giro. nessuna scadenza entro una settimana.» (minuscola dopo il punto).
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <sommario-offerte>"):_js.index("// </sommario-offerte>")]
    _prova_js = ("function plurale(n, uno, molti) { return n + ' ' + (n === 1 ? uno : molti); }\n" + _pezzo +
                 "console.log(JSON.stringify([pezziSommario(0, 0, 36, 9).join(''), pezziSommario(2, 0, 36, 9).join(''), pezziSommario(0, 1, 5, 1).join('')]));")
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("sommario: maiuscola dopo il punto", _ris[0],
             "Nessuna novità dall'ultimo giro. Nessuna scadenza entro una settimana. In tutto 36 offerte attive, di cui 9 in libera professione.")
    verifica("sommario: dopo la virgola resta minuscola", _ris[1].split(".")[0], "2 novità dall'ultimo giro, nessuna scadenza entro una settimana")
    verifica("sommario: una scadenza", _ris[2], "Nessuna novità dall'ultimo giro. 1 scadenza entro una settimana. In tutto 5 offerte attive, di cui 1 in libera professione.")

print("Agenda: i turni assegnati dalle strutture non si offrono")
# 19/12 sera: l'Agenda di gennaio proponeva «mar 5, mer 6, gio 7, … gio 14, ven 15, … mar 26, mer 27…» da offrire con
# «Copia le disponibilità», mentre Molino (16/12) e Vannetti (18/12) li avevano già assegnati nelle loro email.
verifica("Vannetti 18/12: turni con la data intera (gennaio scritto a dicembre è del 2027)",
         [(t["data"], t["turno"]) for t in _po.date_turni_assegnati(_vannetti_t, date(2026, 12, 18))][:3] +
         [(t["data"], t["turno"]) for t in _po.date_turni_assegnati(_vannetti_t, date(2026, 12, 18))][-1:],
         [("2027-01-14", "primo"), ("2027-01-15", "primo"), ("2027-01-16", "secondo"), ("2027-01-30", "secondo")])
verifica("Molino 16/12: turni con la data intera",
         [(t["data"], t["turno"]) for t in _po.date_turni_assegnati(_molino, date(2026, 12, 16))],
         [("2027-01-06", "SP"), ("2027-01-07", "P"), ("2027-01-17", "notte"), ("2027-01-22", "M"), ("2027-01-23", "SO"), ("2027-01-30", "SO")])
try:
    invio.esiti_manuali = lambda percorso=None: {"s:va": {"esito": "sì", "aggiornato": "2026-12-14", "compenso": "33 €/h", "euro_ora": 33}}
    _r_va = invio.resoconto([{"chiave": "s:va", "nome": "APSP «Clementino Vannetti»", "comune": "Rovereto"}], {}, _c_va, CFG, date(2026, 12, 20))[0]
    verifica("resoconto: turni_date dell'ultima risposta con l'elenco", [t["data"] for t in _r_va["turni_date"]],
             ["2027-01-14", "2027-01-15", "2027-01-16", "2027-01-17", "2027-01-26", "2027-01-27", "2027-01-30"])
    invio.esiti_manuali = lambda percorso=None: {"s:va": {"esito": "no", "aggiornato": "2026-12-19"}}
    _r_va = invio.resoconto([{"chiave": "s:va", "nome": "APSP «Clementino Vannetti»", "comune": "Rovereto"}], {}, _c_va, CFG, date(2026, 12, 20))[0]
    verifica("resoconto: con esito «no» i turni non contano", _r_va["turni_date"], [])
finally:
    invio.esiti_manuali = _vecchi_manuali2
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <turni-assegnati>"):_js.index("// </turni-assegnati>")]
    _prova_js = ("var TIPI_TURNO = { M: ['Mattina', 7], P: ['Pomeriggio', 7], N: ['Notte', 10], G: ['Giornata', 12], X: ['Impegno personale', 0] };\n"
                 + _pezzo + "var m = turniAssegnati([{nome: 'Molino', euro_ora: 37, km: 30, turni_date: [{data: '2027-01-06', turno: 'SP'}, "
                 "{data: '2027-01-17', turno: 'notte'}, {data: '2027-01-23', turno: 'SO'}]}, {nome: 'Vannetti', euro_ora: 33, turni_date: "
                 "[{data: '2027-01-14', turno: 'primo'}, {data: '2027-01-16', turno: 'secondo'}, {data: '2027-01-17', turno: 'secondo'}]}, {nome: 'X'}]);\n"
                 "console.log(JSON.stringify(Object.keys(m).sort().map(function (g) { return [g, m[g].tipo, m[g].dove, m[g].tariffa, m[g].ore, !!m[g].doppio]; })));")
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("app: turni assegnati nell'Agenda con tipo, struttura e tariffa", _ris,
             [["2027-01-06", "P", "Molino", 37, 7, False], ["2027-01-14", "M", "Vannetti", 33, 7, False], ["2027-01-16", "P", "Vannetti", 33, 7, False],
              ["2027-01-17", "N", "Molino + Vannetti", 35.35, 17, True], ["2027-01-23", "M", "Molino", 37, 7, False]])

print("Agenda: le ore dei turni assegnati dall'orario scritto nella stessa email")
# 20/12: Vannetti ha scritto «primo: dalle 06.00 alle 14.00 / secondo: dalle 14.00 alle 22.00», ma l'Agenda contava i suoi
# 7 turni di gennaio come 7 ore (stima della Mattina/Pomeriggio): 49 ore invece di 56, circa 230 € in meno nel conto del mese.
verifica("orari letti dalla legenda", _po.orari_turni(_vannetti_t),
         {"primo": ["06:00", "14:00", 8.0], "secondo": ["14:00", "22:00", 8.0], "notte": ["22:00", "06:00", 8.0]})
verifica("orari anche nella forma «SO 6-11» e «notte 21-6»", _po.orari_turni("Orari:\nSO 6-11\nSP: 16-21.10\nnotte 21-6\n"),
         {"so": ["06:00", "11:00", 5.0], "sp": ["16:00", "21:10", 5.17], "notte": ["21:00", "06:00", 9.0]})
verifica("una data non è un orario", _po.orari_turni("6 gennaio: sp\n7 gennaio: p\nil 12-13 dicembre siamo chiusi"), {})
_dt = _po.date_turni_assegnati(_vannetti_t, date(2026, 12, 18))
verifica("Vannetti 18/12: ogni turno con orario e ore", [(t["data"], t.get("dalle"), t.get("alle"), t.get("ore")) for t in _dt][:1] + [(t["data"], t.get("dalle"), t.get("alle"), t.get("ore")) for t in _dt][-1:],
         [("2027-01-14", "06:00", "14:00", 8.0), ("2027-01-30", "14:00", "22:00", 8.0)])
verifica("Molino 16/12: senza orario scritto niente ore", [t.get("ore") for t in _po.date_turni_assegnati(_molino, date(2026, 12, 16))], [None] * 6)
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <turni-assegnati>"):_js.index("// </turni-assegnati>")]
    _prova_js = ("var TIPI_TURNO = { M: ['Mattina', 7], P: ['Pomeriggio', 7], N: ['Notte', 10], G: ['Giornata', 12], X: ['Impegno personale', 0] };\n"
                 + _pezzo + "var m = turniAssegnati([{nome: 'Vannetti', euro_ora: 33, turni_date: [{data: '2027-01-14', turno: 'primo', dalle: '06:00', alle: '14:00', ore: 8}, "
                 "{data: '2027-01-15', turno: 'primo'}]}]);\n"
                 "console.log(JSON.stringify([m['2027-01-14'].ore, m['2027-01-14'].orario, m['2027-01-15'].ore, m['2027-01-15'].orario || null]));")
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("app: le ore scritte dalla struttura valgono più della stima", _ris, [8, "06:00-14:00", 7, None])

print("Planner: i turni assegnati entrano una volta sola")
# 20/12: il Planner di gennaio diceva «Ancora nessun turno» con 13 turni assegnati da Molino e Vannetti: non vedeva
# la sovrapposizione del 17/01 (notte a Molino dalle 21, secondo a Vannetti fino alle 22).
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = (_js[_js.index("// <semina-assegnati>"):_js.index("// </semina-assegnati>")]
              + _js[_js.index("// <turni-assegnati>"):_js.index("// </turni-assegnati>")])
    _prova_js = (_pezzo + "function orari(n) { return /molino/i.test(n) ? [['SO', '06:00', '11:00'], ['N', '21:00', '06:10']] : [['Mattina', '07:00', '15:00']]; }\n"
                 "var res = [{nome: 'Molino', turni_date: [{data: '2027-01-17', turno: 'notte'}, {data: '2027-01-23', turno: 'SO'}, {data: '2027-01-22', turno: 'XY'}, {data: '2026-12-01', turno: 'SO'}]},"
                 " {nome: 'Vannetti', turni_date: [{data: '2027-01-17', turno: 'secondo', dalle: '14:00', alle: '22:00', ore: 8}, {data: '2027-01-26', turno: 'primo'}]}];\n"
                 "var a = turniDaSeminare(res, {}, {}, orari, '2026-12-20');\n"
                 "var b = turniDaSeminare(res, {'2027-01-23': [{dove: 'Molino', inizio: '06:00', fine: '13:30'}]}, {'2027-01-17|Molino': 1}, orari, '2026-12-20');\n"
                 "console.log(JSON.stringify([a.map(function (x) { return [x.data, x.turno.dove, x.turno.inizio, x.turno.fine, x.turno.tipo]; }), b.map(function (x) { return x.chiave; })]));")
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("planner: entrano con l'orario della loro email o quello noto; senza orario, già passati o già visti no", _ris,
             [[["2027-01-17", "Molino", "21:00", "06:10", "N"], ["2027-01-23", "Molino", "06:00", "11:00", "SO"],
               ["2027-01-17", "Vannetti", "14:00", "22:00", "P"]], ["2027-01-17|Vannetti"]])

print("Email: le offerte inserite a mano e mai ricontrollate lo dicono")
# 20/12 (revisione sera): nell'email del mattino 3 delle «5 migliori» (ParaMedica, Italiassistenza, Privatassistenza)
# erano offerte scritte a mano il 12/11, mai rilette dal Radar, con «Annuncio originale» che apre un elenco di Indeed/Bakeca.
# L'app mostrava la nota, l'email no: sembravano annunci freschi.
_man = {"id": "m1", "titolo": "Infermieri RSA zona Rovereto", "datore": "ParaMedica srl", "contratto": "P.IVA / libera professione",
        "zona": "Rovereto", "minuti": 40, "punteggio": 61, "url": "https://it.indeed.com/q-infermiere.html", "cambi": [],
        "origine": "manuale", "primo_visto": "2026-11-12", "letto_il": None,
        "nota_manuale": "Inserito a mano il 12/11/2026. Link all'elenco, non all'annuncio: cerca il nome dell'azienda."}
_rm = motore._riga(_man)
verifica("riga: nota per l'offerta a mano mai riletta", _rm.get("nota_email"),
         "Inserita a mano il 12/11 e mai ricontrollata: verifica che ci sia ancora; il link apre l'elenco del portale, cerca il nome.")
verifica("riga: offerta a mano già riletta dal Radar, nessuna nota",
         motore._riga({**_man, "letto_il": "2026-12-20"}).get("nota_email"), None)
verifica("riga: offerta trovata dal Radar, nessuna nota", motore._riga({**_man, "origine": None}).get("nota_email"), None)
_o, _t, _h = uscite.componi_email({"data": "2026-12-21", "nuovi": [], "aggiornati": [], "scadenze7": [], "top5": [_rm],
                                   "problemi": [], "attivi": 36, "fonti_lette": 47, "fonti_totali": 47,
                                   "da_fare": [{"nome": "X", "prossimo": "y"}]}, "https://app.esempio")
verifica("email: nota nel testo e nell'HTML, link «Elenco del portale»",
         ("mai ricontrollata" in _t, "mai ricontrollata" in _h, "Elenco del portale" in _h, "Annuncio originale" in _h), (True, True, True, False))

print("Esiti: un «no» scritto a mano dopo il passo vecchio non tiene il passo vecchio")
# 21/12: il 20/12 Michael ha segnato Borgo «no» dall'app desktop (solo esito e data), e Contatti mostrava «No» con il passo
# del 10/12 «telefonata a Laura Fratton per fissare 8-10 notti di gennaio … = 3.600 €». Un passo con una data più vecchia
# dell'esito «no» non vale più: il passo dice il no e, se c'è, la frase del no dell'ultima risposta.
_c_bo = {"s:bo": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-12-16", "testo":
         "Gentile Michael,\ndopo essermi confrontata con il Direttore, mi dispiace informarLa che al momento non sarà possibile "
         "avviare una collaborazione.\nQualora in futuro dovessero presentarsi esigenze, non esiterò a ricontattarti."}], "mie_risposte": []}}
_m_bo = {"esito": "no", "aggiornato": "2026-12-20", "euro_ora": 40,
         "prossimo": "10/12: telefonata a Laura Fratton per fissare 8-10 notti di gennaio ancora da chiudere. 10 notti da 9 h a 40 €/h = 3.600 €."}
_vecchi_manuali3 = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:bo": dict(_m_bo)}
    _r_bo = invio.resoconto([{"chiave": "s:bo", "nome": "APSP Borgo", "comune": "Borgo Valsugana"}], {}, _c_bo, CFG, date(2026, 12, 21))[0]
    verifica("Borgo «no» a mano il 20/12: passo nuovo", (_r_bo["esito"], _r_bo["prossimo"]),
             ("no", "20/12: esito «no». Ultima risposta (16/12): «dopo essermi confrontata con il Direttore, mi dispiace informarLa "
                    "che al momento non sarà possibile avviare una collaborazione»; «Qualora in futuro dovessero presentarsi esigenze, "
                    "non esiterò a ricontattarti». Il passo del 10/12 non vale più."))
    invio.esiti_manuali = lambda percorso=None: {"s:bo": {**_m_bo, "prossimo": "20/12: niente notti, hanno detto no."}}
    _r_bo = invio.resoconto([{"chiave": "s:bo", "nome": "APSP Borgo", "comune": "Borgo Valsugana"}], {}, _c_bo, CFG, date(2026, 12, 21))[0]
    verifica("passo scritto lo stesso giorno del «no»: resta", _r_bo["prossimo"], "20/12: niente notti, hanno detto no.")
    invio.esiti_manuali = lambda percorso=None: {"s:bo": {**_m_bo, "esito": "più avanti"}}
    _r_bo = invio.resoconto([{"chiave": "s:bo", "nome": "APSP Borgo", "comune": "Borgo Valsugana"}], {}, _c_bo, CFG, date(2026, 12, 21))[0]
    verifica("esito diverso dal «no»: il passo resta", _r_bo["prossimo"].startswith("10/12: telefonata"), True)
    invio.esiti_manuali = lambda percorso=None: {"s:bo": dict(_m_bo)}
    _r_bo = invio.resoconto([{"chiave": "s:bo", "nome": "APSP Borgo", "comune": "Borgo Valsugana"}], {},
                            {"s:bo": {"inviata_il": "2026-11-17", "risposte": [], "mie_risposte": []}}, CFG, date(2026, 12, 21))[0]
    verifica("«no» a mano senza risposte: solo il no", _r_bo["prossimo"], "20/12: esito «no». Il passo del 10/12 non vale più.")
    invio.esiti_manuali = lambda percorso=None: {"s:bo": {**_m_bo, "aggiornato": "2027-01-05", "prossimo": "28/12: aspetti le notti."}}
    _r_bo = invio.resoconto([{"chiave": "s:bo", "nome": "APSP Borgo", "comune": "Borgo Valsugana"}], {},
                            {"s:bo": {"inviata_il": "2026-11-17", "risposte": [], "mie_risposte": []}}, CFG, date(2027, 1, 6))[0]
    verifica("«no» a mano a gennaio, passo di dicembre", _r_bo["prossimo"], "05/01: esito «no». Il passo del 28/12 non vale più.")
finally:
    invio.esiti_manuali = _vecchi_manuali3

print("Esiti: un passo a mano che nomina una struttura poi passata a «no» lo segnala")
# 21/12: il passo di Stella Montis (14/12) diceva «Da definire la divisione con Vannetti, Molino e Borgo», ma Borgo ha detto
# no il 16/12. Il testo di Michael resta, con una nota.
_vecchi_manuali4 = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {
        "s:sm": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "14/12: Da definire la divisione con Vannetti, Molino e Borgo."},
        "s:bo": {"esito": "no", "aggiornato": "2026-12-20", "prossimo": "20/12: hanno detto no."},
        "s:ri": {"esito": "no", "aggiornato": "2026-11-19", "prossimo": "Al momento non hanno necessità."},
        "s:sa": {"esito": "no", "aggiornato": "2026-12-20", "prossimo": "20/12: no."}}
    _c_n = {k: {"inviata_il": "2026-11-17", "risposte": [], "mie_risposte": []} for k in ("s:sm", "s:bo", "s:ri", "s:sa")}
    _c_n["s:bo"]["risposte"] = [{"data": "2026-12-16", "testo": "al momento non sarà possibile avviare una collaborazione."}]
    _str_n = [{"chiave": "s:sm", "nome": "Stella Montis", "comune": "Fondo"}, {"chiave": "s:bo", "nome": "APSP Borgo", "comune": "Borgo Valsugana"},
              {"chiave": "s:ri", "nome": "APSP Molino", "comune": "Dro"}, {"chiave": "s:sa", "nome": "Villa X", "comune": "Santa Cristina Valgardena"}]
    _rn = {r["chiave"]: r for r in invio.resoconto(_str_n, {}, _c_n, CFG, date(2026, 12, 21))}
    verifica("Stella Montis: nota su Borgo, niente su un no più vecchio del passo", _rn["s:sm"]["prossimo"],
             "14/12: Da definire la divisione con Vannetti, Molino e Borgo. (Nota: Borgo Valsugana ha l'esito «no» dal 16/12.)")
    verifica("le righe «no» non prendono note", _rn["s:bo"]["prossimo"], "20/12: hanno detto no.")
finally:
    invio.esiti_manuali = _vecchi_manuali4

print("Pagine: il titolo scritto in config.yaml non basta a dire che la pagina cerca infermieri")
# 21/12: «Posizioni aperte al Vinzenzhaus (anche Krankenpfleger:in)» restava attiva (e «aggiornata» nell'email) anche se
# la pagina ormai cerca solo Sozialbetreuer:in e Pflegehelfer:in: la parola «Krankenpfleger» stava solo nel titolo a mano.
_testo_vz = ("<html><head><title>Vinzenzhaus – Jobs</title></head><body><article><h1>Zu den aktuellen Jobs</h1>"
             "<p>Sozialbetreuer:in und Pflegehelfer:in gesucht. Teilzeitoptionen und individuelle Absprachen. "
             "Pflege deine Talente, unser Pflegeteam freut sich auf dich. " * 3 + "</p></article></body></html>")
_fonte_vz = {"nome": "Vinzenzhaus", "tipo": "pagina", "url": "https://vz.it/jobs/", "affidabilita": "struttura",
             "titolo": "Posizioni aperte al Vinzenzhaus (anche Krankenpfleger:in)", "datore": "Seniorenwohnheim Vinzenzhaus",
             "zona": "Bolzano", "puo_essere_vuota": True}
_diag_vz = {}
_es_vz = motore.raccogli_fonte(_fonte_vz, ReteFinta({"https://vz.it/jobs/": _testo_vz}), CFG, COMUNI, OGGI, {}, {}, _diag_vz)
verifica("pagina senza infermieri nel testo: niente annuncio", (len(_es_vz["annunci"]), _es_vz["errore"]), (0, None))
verifica("pagina senza infermieri: lo scarto ha il motivo", _diag_vz["Vinzenzhaus"]["scartati"][0][1].startswith("la pagina oggi non nomina"), True)
_es_vz = motore.raccogli_fonte(_fonte_vz, ReteFinta({"https://vz.it/jobs/": _testo_vz.replace("Pflegehelfer:in", "Pflegehelfer:in und Krankenpfleger:in")}),
                               CFG, COMUNI, OGGI, {}, {}, {})
verifica("pagina che nomina il Krankenpfleger: annuncio", len(_es_vz["annunci"]), 1)
_es_vz = motore.raccogli_fonte({**_fonte_vz, "pagina_dedicata": True}, ReteFinta({"https://vz.it/jobs/": _testo_vz}), CFG, COMUNI, OGGI, {}, {}, {})
verifica("pagina dedicata (pagina_dedicata: true): basta esserci", len(_es_vz["annunci"]), 1)

print("Email del mattino: un colloquio passato senza esito è «Tocca a te» anche nell'email")
# 21/12: in app «Da fare» chiedeva da 5 giorni «Il colloquio di mercoledì 16/12 alle 11:00 è passato: com'è andato?»
# (Città Azzurra), ma l'email del mattino non lo diceva: per l'email contavano solo le righe «da fare».
_res_dopo = [{"nome": "Città Azzurra", "esito": "sì", "dopo_incontro": True,
              "prossimo": "Il colloquio di mercoledì 16/12 alle 11:00 è passato: com'è andato? Scrivi con Claude l'esito."},
             {"nome": "Molino", "esito": "sì", "domanda_dopo": "La visita medica di martedì 29/12 è passata: com'è andata?",
              "prossimo": "18/12: visita il 29/12."},
             {"nome": "Borgo", "esito": "no", "dopo_incontro": True, "prossimo": "20/12: esito «no»."}]
verifica("email: il colloquio passato senza esito entra, la visita futura e i «no» no",
         [(x["nome"], x.get("esito_da_scrivere")) for x in uscite.da_fare_email(_res_dopo)], [("Città Azzurra", True)])
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2026-12-22", "da_fare": uscite.da_fare_email(_res_dopo + _res_df[:1])}, None)
verifica("email: oggetto con risposta ed esito da scrivere contati a parte",
         (_o, "- Città Azzurra: Il colloquio di mercoledì 16/12 alle 11:00 è passato: com'è andato? Scrivi con Claude l'esito." in _t),
         ("Radar 22/12: 1 risposta da dare, 1 esito da scrivere", True))
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2026-12-22", "da_fare": uscite.da_fare_email(_res_dopo)}, None)
verifica("email: solo l'esito da scrivere", _o, "Radar 22/12: 1 esito da scrivere")

print("Avvisi di ricerca: la pagina di un'immagine allegata a un articolo non è un'offerta")
# 21/12: Google Alerts 4 ha portato come unica novità «Sanitadomani.com- Trento -Ci-sono-pochi- infermieri
# -e1675270958378-1 | Assocarenews.it»: la pagina WordPress di una foto allegata a un articolo su Nursing Up e la Cassazione.
_ta = "Sanitadomani.com- Trento -Ci-sono-pochi- infermieri -e1675270958378-1 | Assocarenews.it"
_ua = ("https://www.assocarenews.it/nursing-up-de-palma-la-corte-di-cassazione-lo-conferma-le-aziende-sanitarie-che-abusano-"
       "delle-reperibilita-si-espongono-al-pagamento-del-danno/sanitadomani-com-trento-ci-sono-pochi-infermieri-e1675270958378-1/")
verifica("immagine allegata (nome di file nel titolo) e «pochi infermieri»",
         [estrai.e_notizia(_ta, _ua, "", "Sanitadomani.com-Trento-Ci-sono-pochi-infermieri-e1675270958378-1"),
          estrai.e_notizia("foto-infermiera-rsa.jpg", "https://x.it/a/foto-infermiera-rsa-jpg/"),
          estrai.e_notizia("In Trentino ci sono pochi infermieri", "https://x.it/a"),
          estrai.e_notizia("APSP di Mori cerca infermieri - e1 turno", "https://x.it/a"),
          estrai.e_notizia("Infermiere/a – RSA Rovereto 2026-12-01", "https://x.it/annuncio-123456789012")],
         [True, True, True, False, False])

print("Stipendi al mese: l'indennità integrativa anche con «€» dopo la cifra")
# 22/12: St. Walburg (Ultimo, VdS) era «stipendio base 1.342,34 € al mese, più indennità»: il PDF del bando scrive
# «monatliches Anfangsgehalt brutto 1.342,34 € zuzüglich Sonderergänzungszulage 1.450,68 €» (€ dopo la cifra),
# e l'indennità più grande dello stipendio base si perdeva: in app sembrava metà paga.
verifica("Anfangsgehalt e Sonderergänzungszulage con € dopo la cifra, anche a capo",
         [estrai.estrai_compenso("Besoldung bei Vollzeit: monatliches Anfangsgehalt\nbrutto 1.342,34 € zuzüglich Sonderergänzungszulage\n1.450,68 € andere Zulagen falls zustehend."),
          estrai.estrai_compenso("stipendio base mensile lordo 1.342,34 € e indennità integrativa speciale 1.450,68 euro"),
          estrai.estrai_compenso("stipendio base mensile lordo 1.342,34 € e indennità integrativa da definire, 12 mensilità")],
         [("stipendio base 1.342,34 € al mese + indennità integrativa 1.450,68 €, più altre indennità", None),
          ("stipendio base 1.342,34 € al mese + indennità integrativa 1.450,68 €, più altre indennità", None),
          ("stipendio base 1.342,34 € al mese, più indennità", None)])

print("Bacheca VdS: «Deadline» è la scadenza, «provisorische Anstellung» è tempo determinato")
# 22/12: Villnöß (Funes) era senza scadenza e «Dipendente» generico, ma la pagina scrive «Villnöss | Deadline 31.12.2026
# Berufskrankenpfleger/in - VII.ter FE - in Vollzeit/Teilzeit für provisorische Anstellung gesucht».
_vf = ("Villnöss | Deadline 31.12.2026 Berufskrankenpfleger/in - VII.ter FE - in Vollzeit/Teilzeit für provisorische "
       "Anstellung gesucht ansuchen_provisorische_aufnahme-domanda_ass._provv.pdf")
verifica("Deadline letta come scadenza (se non c'è una scadenza più chiara)",
         [str(estrai.estrai_scadenza(_vf, OGGI)),
          str(estrai.estrai_scadenza("Deadline 01.12.2026. Le domande devono pervenire entro il 09/12/2026.", OGGI))],
         ["2026-12-31", "2026-12-09"])
verifica("assunzione provvisoria = tempo determinato",
         [estrai.estrai_contratto(_vf), estrai.estrai_contratto("Si cerca infermiere/a per assunzione provvisoria a tempo pieno"),
          estrai.estrai_contratto("Krankenpfleger/in für unbefristete Anstellung gesucht")],
         ["Dipendente a tempo determinato", "Dipendente a tempo determinato", "Dipendente a tempo indeterminato"])

print("Scadenza con l'ora: dopo l'ora il bando è chiuso")
# 23/12: Lagundo (Algund, VdS) scade «entro il 23/12/2026 - ore 12.00» («innerhalb 23.12.2026- 12.00 Uhr» nel PDF),
# ma il Radar conosceva solo il giorno: il giro con email, che parte dopo mezzogiorno, l'avrebbe messo tra le
# «Scadenze entro 7 giorni» come «scade oggi» a bando già chiuso, e l'app lo teneva tra le attive tutto il giorno.
_g = date(2026, 12, 23)
verifica("ora della scadenza accanto alla data (italiano, tedesco, prima o dopo la data)",
         [estrai.estrai_ora_scadenza("Le domande vanno presentate entro il 23/12/2026 - ore 12.00 all'ufficio", _g),
          estrai.estrai_ora_scadenza("Ansuchen innerhalb 23.12.2026- 12.00 Uhr einreichen", _g),
          estrai.estrai_ora_scadenza("entro le ore 12.00 del giorno 14 gennaio 2027", date(2027, 1, 14)),
          estrai.estrai_ora_scadenza("PROROGATA al 27 novembre 2026 ore 12:00. Compenso", date(2026, 11, 27)),
          estrai.estrai_ora_scadenza("Domande entro il 20/11/2026 ore 12.", date(2026, 11, 20)),
          estrai.estrai_ora_scadenza("entro le ore 23.59 del giorno 31 dicembre 2026", date(2026, 12, 31)),
          estrai.estrai_ora_scadenza("Deadline 31.12.2026 Sie beschäftigen", date(2026, 12, 31)),
          estrai.estrai_ora_scadenza("entro il 10/01/2027. Colloquio il 20/01/2027 ore 9.00", date(2027, 1, 10)),
          estrai.estrai_ora_scadenza("entro il 10/01/2027 ore 9.00", None),
          estrai.estrai_ora_scadenza("scade il giorno 10 settembre 2026 ad ore 23.5", date(2026, 9, 10))],
         ["12:00", "12:00", "12:00", "12:00", "12:00", "23:59", None, None, None, None])
verifica("ora della scadenza tra i campi", campi("Infermiere", "Domande entro il 13/11/2026 ore 12:30.")["scadenza_ora"], "12:30")
_lag = {"scadenza": "2026-12-23", "scadenza_ora": "12:00"}
verifica("scaduto dopo l'ora del giorno di scadenza, non prima; senza ora conta solo il giorno",
         [motore.e_scaduto(_lag, _g, datetime(2026, 12, 23, 13, 40)), motore.e_scaduto(_lag, _g, datetime(2026, 12, 23, 11, 0)),
          motore.e_scaduto(_lag, _g), motore.e_scaduto({"scadenza": "2026-12-23"}, _g, datetime(2026, 12, 23, 23, 0)),
          motore.e_scaduto({"scadenza": "2026-12-22", "scadenza_ora": "12:00"}, _g, datetime(2026, 12, 23, 8, 0))],
         [True, False, False, False, True])
verifica("email: «scade oggi alle 12:00» (23:59 è fine giornata e non si dice)",
         [uscite._scade("2026-12-23", _g, "12:00"), uscite._scade("2026-12-24", _g, "12:00"),
          uscite._scade("2027-01-14", _g, "12:00"), uscite._scade("2026-12-31", _g, "23:59"), uscite._scade("2026-12-31", _g)],
         ["scade oggi alle 12:00", "scade domani alle 12:00", "scade il 14/01 alle 12:00", "scade il 31/12", "scade il 31/12"])
# La pagina VdS dà «Deadline 23.12.2026», il PDF il giorno con l'ora: stesso giorno, l'ora viene dal PDF.
_pdf_lag = dict(_pdf_cav, scadenza="2026-12-23", scadenza_ora="12:00", zona="Lagundo")
_al, _ = motore._costruisci({"titolo": "Infermiere/a", "url": "https://www.vds-suedtirol.it/de/swh/445/job/k"},
                            "Algund | Deadline 23.12.2026 Krankenpfleger/in gesucht für befristete Aufnahme." + RIEMP,
                            None, _fonte_asuit, CFG, COMUNI, date(2026, 12, 20), [], da_pdf=_pdf_lag, pdf_letti=["https://x.it/b.pdf"])
_al2, _ = motore._costruisci({"titolo": "Infermiere/a", "url": "https://www.vds-suedtirol.it/de/swh/445/job/k"},
                             "Algund | Deadline 22.12.2026 Krankenpfleger/in gesucht." + RIEMP,
                             None, _fonte_asuit, CFG, COMUNI, date(2026, 12, 20), [], da_pdf=_pdf_lag, pdf_letti=["https://x.it/b.pdf"])
verifica("l'ora del PDF vale se il giorno coincide (o se la scadenza viene dal PDF)",
         [(_al["scadenza"], _al["scadenza_ora"]), (_al2["scadenza"], _al2["scadenza_ora"])],
         [("2026-12-23", "12:00"), ("2026-12-23", "12:00")])
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <ora-scadenza>"):_js.index("// </ora-scadenza>")]
    _prova_js = (_pezzo + "var o = [{scadenza:'2026-12-23', scadenza_ora:'12:00'}, {scadenza:'2026-12-23'}, {scadenza:'2026-12-24', scadenza_ora:'12:00'}];"
                 "var a = chiudiPerOra(JSON.parse(JSON.stringify(o)), new Date(2026, 11, 23, 13, 40)).map(function (x) { return !!x.scaduto; });"
                 "var b = chiudiPerOra(JSON.parse(JSON.stringify(o)), new Date(2026, 11, 23, 11, 59)).map(function (x) { return !!x.scaduto; });"
                 "console.log(JSON.stringify([a, b, alleOra(o[0]), alleOra({scadenza_ora:'23:59'})]));")
    verifica("app: passata l'ora del bando l'offerta è chiusa (prima no; senza ora resta aperta tutto il giorno)",
             _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout),
             [[True, False, False], [False, False, False], " alle 12:00", ""])
verifica("riga del report e dati dell'app portano l'ora",("scadenza_ora" in motore._riga(_al), "scadenza_ora" in uscite.CAMPI_APP), (True, True))

print("Turni: date e auguri non sono turni")
# 24/12: Molino «visita … per 29/12 ore 11:15» dava «turni da 12 h» («/12 ore»); Eremo «migliori auguri per le imminenti
# festività» dava «weekend/festivi». Né in estrai_turni né nella lettura di riserva di leggi_esito.
_t_mol = "Buongiorno! Ti confermo la visita del medico competente per 29/12 ore 11:15 a Trento. Buona giornata e buone feste"
_t_ere = "Sarà disponibile per un colloquio conoscitivo? L'ideale per noi è il primo pomeriggio alle 14,30. Le propongo 12 gennaio ore 14,30. Rimango in attesa di un suo riscontro e le porgo i migliori auguri per le imminenti festività"
verifica("«29/12 ore 11:15» e gli auguri per le festività: nessun turno",
         [estrai.estrai_turni(_t_mol)[0], estrai.estrai_turni(_t_ere)[0], invio.leggi_esito(_t_mol)["turni"], invio.leggi_esito(_t_ere)["turni"]],
         [None, None, None, None])
verifica("«Buon pomeriggio» in apertura non è un turno; «turni di pomeriggio» sì",
         [invio.leggi_esito("Buon pomeriggio. Ci sentiamo la prossima settimana.")["turni"],
          invio.leggi_esito("Ci servono turni di pomeriggio, per il colloquio la chiamo.")["turni"]], [None, "pomeriggio"])
verifica("i turni veri restano («turni da 12 ore anche nei festivi», «auguri» lontano)",
         [estrai.estrai_turni("Cerchiamo turni da 12 ore anche nei festivi.")[0],
          estrai.estrai_turni("Turni nelle festività natalizie. Auguri!")[0]],
         ["turni da 12 h, weekend/festivi", "weekend/festivi"])

print("Risposte: i documenti chiesti dalla struttura entrano nel passo")
# 24/12: Molino (Denise Berteotti, 23/12) «Chiedo gentilmente di inviarci carta d'identità, codice fiscale, diploma di laurea
# ed eventuali corsi di formazione obbligatoria»: il passo parlava solo della visita, l'email non lo metteva tra le cose da fare.
from radar import posta as _po2
verifica("documenti chiesti: cosa e come",
         [_po2.documenti_richiesti("Buon giorno\nChiedo gentilmente di inviarci carta d’identità, codice fiscale, diploma di laurea "
                                   "ed eventuali corsi di formazione obbligatoria.\n\ngrazie"),
          _po2.documenti_richiesti("Ti chiedo di portare con te documento di identità/codice fiscale e titolo di studio.\nAttendo conferma"),
          _po2.documenti_richiesti("Ci invii il suo curriculum vitae, grazie."),
          _po2.documenti_richiesti("Il codice fiscale della struttura è 0123.")],
         [{"verbo": "inviare", "cosa": "carta d’identità, codice fiscale, diploma di laurea ed eventuali corsi di formazione obbligatoria"},
          {"verbo": "portare", "cosa": "documento di identità/codice fiscale e titolo di studio"}, None, None])
_vecchi_manuali5 = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {
        "s:mo": {"esito": "sì", "aggiornato": "2026-12-18", "prossimo": "18/12: visita medica il 29/12 alle 11:30."}}
    _c_mo = {"s:mo": {"inviata_il": "2026-11-17", "mie_risposte": [{"data": "2026-12-08"}], "risposte": [
        {"data": "2026-12-23", "testo": _t_mol, "incontro": {"data": "2026-12-29", "ora": "11:15", "tipo": "visita medica"}},
        {"data": "2026-12-23", "testo": "Buon giorno\nChiedo gentilmente di inviarci carta d’identità, codice fiscale, diploma di laurea.\n\ngrazie"}]}}
    _rmo = invio.resoconto([{"chiave": "s:mo", "nome": "APSP Molino", "comune": "Dro"}], {}, _c_mo, CFG, date(2026, 12, 24))[0]
    verifica("Molino: il passo tiene la visita e aggiunge i documenti; l'email lo mette tra le cose da fare",
             (_rmo["esito"], _rmo["prossimo"], [x["nome"] for x in uscite.da_fare_email([_rmo])]),
             ("sì", "23/12: Visita medica fissata per martedì 29/12 alle 11:15 (data letta in automatico: controllala). "
                    "Il 23/12 ti hanno chiesto di inviare: carta d’identità, codice fiscale, diploma di laurea. "
                    "Se non l'hai già fatto dalla tua casella, rispondi con Claude allegandoli.", ["APSP Molino"]))
    _c_mo["s:mo"]["mie_risposte"].append({"data": "2026-12-24"})
    _rmo = invio.resoconto([{"chiave": "s:mo", "nome": "APSP Molino", "comune": "Dro"}], {}, _c_mo, CFG, date(2026, 12, 24))[0]
    verifica("Molino: dopo la risposta di Michael i documenti non si chiedono più",
             ("chiesto di inviare" in _rmo["prossimo"], uscite.da_fare_email([_rmo])), (False, []))
finally:
    invio.esiti_manuali = _vecchi_manuali5

print("Risposte: «Partiamo il 08.01» è la data d'inizio")
# 24/12: Stella Montis (23/12) «Partiamo il 08.01 per convenzione e dettagli entro prossima settimana»: il passo diceva
# «leggila» e «da quando» restava vuoto.
_t_sm = "Buon pomeriggio.  Partiamo il 08.01 per convenzione e dettagli entro prossima settimana.\n\nPer Il momento tanti auguri di Buon Natale"
verifica("da quando e cose annunciate",
         [invio.leggi_esito(_t_sm)["da_quando"], _po2.cose_annunciate(_t_sm),
          invio.leggi_esito("Si inizia dal 15/02/2027.")["da_quando"], invio.leggi_esito("Il turno inizia alle 7.")["da_quando"]],
         ["dall'8 gennaio", ["si parte l'8/01", "convenzione e dettagli entro la prossima settimana"], "dal 15 febbraio", None])
_vecchi_manuali6 = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:sm": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "14/12: copertura maternità."}}
    _c_sm = {"s:sm": {"inviata_il": "2026-11-17", "mie_risposte": [{"data": "2026-12-09"}], "risposte": [{"data": "2026-12-23", "testo": _t_sm}]}}
    _rsm = invio.resoconto([{"chiave": "s:sm", "nome": "Stella Montis", "comune": "Fondo"}], {}, _c_sm, CFG, date(2026, 12, 24))[0]
    verifica("Stella Montis: passo e da quando", (_rsm["esito"], _rsm["prossimo"], _rsm["da_quando"]),
             ("sì", "Nuova risposta del 23/12: si parte l'8/01; convenzione e dettagli entro la prossima settimana. "
                    "Resta «sì» (letta in automatico: controllala).", "dall'8 gennaio"))
finally:
    invio.esiti_manuali = _vecchi_manuali6

print("Risposte: l'ora di un incontro non è un turno, «turni diurni» sì")
# 24/12 sera: Città Azzurra aveva turni «mattina, pomeriggio» (dal 10/12 «un incontro, indicativamente di mattina o nel primo
# pomeriggio») ma la stessa coop scrive «I turni saranno diurni»; Solatrix «pomeriggio» da «possiamo vederci già oggi
# pomeriggio alle 14.30». La regola del 24/12 guardava il testo intero: con «turni» in un'altra risposta non scattava.
_t_ca = ("Saremmo lieti di organizzare un colloquio conoscitivo la prossima settimana. Le chiedo se avrebbe disponibilità per un "
         "incontro, indicativamente di mattina o nel primo pomeriggio.\n\nLe confermo che stiamo valutando collaborazioni. I\nturni "
         "saranno diurni, mentre il monte ore previsto verrà discusso in sede di colloquio.")
verifica("incontri e telefonate: mattina e pomeriggio non sono turni; «diurni» sì",
         [invio.leggi_esito(_t_ca)["turni"],
          invio.leggi_esito("Buongiorno possiamo vederci già oggi pomeriggio alle 14.30\nAvrei una certa urgenza")["turni"],
          invio.leggi_esito("Stiamo cercando infermieri. Se mi lascia il suo numero ci sentiamo domattina.")["turni"],
          invio.leggi_esito("Cerchiamo copertura per il pomeriggio e le notti.")["turni"],
          invio.leggi_esito("Le propongo un colloquio. Ci servono soprattutto turni di mattina.")["turni"]],
         ["diurni", None, None, "notti", "mattina"])

print("Risposte: una cosa annunciata «entro» una data che passa senza nulla va chiesta")
# 25/12: Stella Montis (23/12) «Partiamo il 08.01 per convenzione e dettagli entro prossima settimana»: dal 04/01 il passo
# avrebbe detto ancora «convenzione e dettagli entro la prossima settimana», anche il giorno dell'inizio senza convenzione.
verifica("attesa scaduta: date dell'annuncio",
         [posta.attesa_scaduta(_t_sm, date(2026, 12, 23), date(2027, 1, 3)),
          posta.attesa_scaduta(_t_sm, date(2026, 12, 23), date(2027, 1, 4)),
          posta.attesa_scaduta("Le mandiamo il contratto entro fine mese.", date(2026, 12, 10), date(2027, 1, 1)),
          posta.attesa_scaduta("Le mandiamo il contratto entro venerdì.", date(2026, 12, 10), date(2026, 12, 12)),
          posta.attesa_scaduta("Le mandiamo il contratto entro venerdì.", date(2026, 12, 10), date(2026, 12, 11)),
          posta.attesa_scaduta("Grazie, a presto.", date(2026, 12, 10), date(2027, 3, 1))],
         [None,
          {"cosa": "convenzione e dettagli", "entro": "2027-01-03", "inizio": "2027-01-08"},
          {"cosa": "contratto", "entro": "2026-12-31", "inizio": None},
          {"cosa": "contratto", "entro": "2026-12-11", "inizio": None},
          None, None])
_vecchi_manuali7 = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:sm": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "14/12: copertura maternità."}}
    _c_sm = {"s:sm": {"inviata_il": "2026-11-17", "mie_risposte": [{"data": "2026-12-09"}], "risposte": [{"data": "2026-12-23", "testo": _t_sm}]}}
    _st = [{"chiave": "s:sm", "nome": "Stella Montis", "comune": "Fondo"}]
    _r3, _r4, _r9 = (invio.resoconto(_st, {}, _c_sm, CFG, d)[0] for d in (date(2027, 1, 3), date(2027, 1, 4), date(2027, 1, 9)))
    _c_sm2 = {"s:sm": {**_c_sm["s:sm"], "risposte": _c_sm["s:sm"]["risposte"] + [{"data": "2026-12-30", "testo": "Grazie, buon anno."}]}}
    _r_dopo = invio.resoconto(_st, {}, _c_sm2, CFG, date(2027, 1, 4))[0]
    verifica("Stella Montis: prima e dopo la settimana annunciata",
             [_r3["prossimo"], _r3.get("attesa_scaduta"), _r4["prossimo"], _r4.get("attesa_scaduta"), _r9["prossimo"],
              _r_dopo.get("attesa_scaduta"), uscite.da_fare_email([_r4])],
             ["Nuova risposta del 23/12: si parte l'8/01; convenzione e dettagli entro la prossima settimana. "
              "Resta «sì» (letta in automatico: controllala).", None,
              "Nuova risposta del 23/12: si parte l'8/01; convenzione e dettagli entro la prossima settimana. "
              "Resta «sì» (letta in automatico: controllala). La settimana indicata è finita domenica 03/01 e il Radar non vede "
              "una loro email dopo il 23/12 (vede solo la casella del Radar). Se ti è già arrivata dalla tua casella, scrivilo con Claude. "
              "Altrimenti chiedi convenzione e dettagli prima di iniziare l'8/01.", True,
              "Nuova risposta del 23/12: si parte l'8/01; convenzione e dettagli entro la prossima settimana. "
              "Resta «sì» (letta in automatico: controllala). La settimana indicata è finita domenica 03/01 e il Radar non vede "
              "una loro email dopo il 23/12 (vede solo la casella del Radar). Se ti è già arrivata dalla tua casella, scrivilo con Claude. "
              "Altrimenti chiedi convenzione e dettagli.", None,
              [{"nome": "Stella Montis", "prossimo": _r4["prossimo"]}]])
finally:
    invio.esiti_manuali = _vecchi_manuali7

print("Contatti: «da quando» senza una data prende il primo turno assegnato")
# 25/12: Vannetti in Contatti diceva «Da quando: si può indicare una data successiva» (frase dell'avviso scritta a mano il 14/12),
# mentre i turni di gennaio assegnati il 18/12 cominciano il 14/01.
_vecchi_manuali8 = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {
        "s:va": {"esito": "sì", "aggiornato": "2026-12-14", "da_quando": "si può indicare una data successiva", "prossimo": "14/12: divisa."},
        "s:mo": {"esito": "sì", "aggiornato": "2026-12-14", "da_quando": "dal 5 gennaio", "prossimo": "14/12: colloquio fatto."}}
    _t_va = "Ti propongo questi giorni in affiancamento:\n* 14/01 primo\n* 15/01 primo\n* 16/01 secondo\n* 17/01 secondo"
    _t_mo = "ti comunico i turni di gennaio!\n6 gennaio: sp\n7 gennaio: p\n17 gennaio: notte"
    _c = {"s:va": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-12-18", "testo": _t_va}]},
          "s:mo": {"inviata_il": "2026-11-17", "risposte": [{"data": "2026-12-16", "testo": _t_mo}]}}
    _rr = {r["chiave"]: r for r in invio.resoconto([{"chiave": "s:va", "nome": "Vannetti", "comune": "Rovereto"},
                                                    {"chiave": "s:mo", "nome": "Molino", "comune": "Dro"}], {}, _c, CFG, date(2026, 12, 25))}
    verifica("da quando: primo turno assegnato solo se manca una data", [_rr["s:va"]["da_quando"], _rr["s:mo"]["da_quando"]],
             ["dal 14 gennaio (primo turno assegnato)", "dal 5 gennaio"])
finally:
    invio.esiti_manuali = _vecchi_manuali8

print("App: «Da fare» mostra anche i documenti chiesti e le attese scadute, come l'email")
# 26/12: Molino il 23/12 ha chiesto carta d'identità, codice fiscale, diploma… prima della visita del 29/12. L'email lo metteva in
# «Tocca a te» (da_fare_email guarda `documenti`), ma in app Oggi → «Da fare» c'era solo la riga della visita: il passo
# «Se non l'hai già fatto…, rispondi con Claude allegandoli» comincia con «se» e passoToccaATe non lo prende.
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = (_js[_js.index("// <etichetta-telefono>"):_js.index("// </etichetta-telefono>")]
              + _js[_js.index("// <da-fare-oggi>"):_js.index("// </da-fare-oggi>")])
    _mol = {"esito": "sì", "documenti": "carta d’identità, codice fiscale", "prossimo": "23/12: Visita medica fissata per martedì 29/12 alle 11:15. "
            "Il 23/12 ti hanno chiesto di inviare: carta d’identità, codice fiscale. Se non l'hai già fatto dalla tua casella, rispondi con Claude allegandoli."}
    _prova_js = _pezzo + "var righe = " + _json.dumps([
        _mol, {**_mol, "esito": "no"}, {**_mol, "dopo_incontro": True},
        {"esito": "sì", "attesa_scaduta": True, "prossimo": "Se ti è già arrivata, scrivilo con Claude."},
        {"esito": "sì", "prossimo": "18/12: ti hanno mandato i turni. Segnali nel calendario."},
        {"esito": "da fare", "prossimo": "Scegli una data."}], ensure_ascii=False) + """;
console.log(JSON.stringify(righe.map(function (r) { return inDaFare(r) ? azioneDaFare(r) : null; })));
"""
    _ris = _json.loads(subprocess.run(["node", "-e", _prova_js], capture_output=True, text=True, check=True).stdout)
    verifica("app da fare: documenti e attese come nell'email", _ris,
             [["posta", "Tocca a te"], None, ["calendario", "Com'è andato?"], ["posta", "Tocca a te"], None, ["telefono", "Tocca a te"]])

print("Fonti: un errore passeggero con una lettura buona da poco non va tra le «Fonti da controllare»")
# 26/12: l'email del giro delle 12:43 di Roma aveva «Fonti da controllare» con OPI Bolzano (anti-robot, «passeggero: annunci
# tenuti») e Gruppo Bonvicini «risposta HTTP 202», letti bene il giorno prima: le stesse due righe il 12, 22, 24, 25 e 26/12,
# senza niente da fare per Michael. Un errore passeggero diventa un problema solo se dura (ultima lettura buona più vecchia di 2 giorni).
_f_pg = {"nome": "Gruppo Bonvicini", "tipo": "pagina"}
_es_pg = {"annunci": [], "candidati": 0, "scartati": 0, "riusati": 0, "letti": 0, "errore": "risposta HTTP 202"}
_st_pg = {"massimo_candidati": 1, "ultimo_ok": "2026-12-25"}
verifica("fonti: HTTP 202 con lettura buona ieri non è un problema",
         motore.aggiorna_stato_fonti(_st_pg, _f_pg, _es_pg, date(2026, 12, 26)), None)
verifica("fonti: l'errore resta nello stato della fonte", _st_pg.get("ultimo_errore"), "risposta HTTP 202")
verifica("fonti: anti-robot passeggero con lettura buona ieri non è un problema",
         motore.aggiorna_stato_fonti({"ultimo_ok": "2026-12-25"}, {"nome": "OPI Bolzano"},
                                     {**_es_pg, "errore": "pagina di controllo anti-robot al posto dell'elenco (passeggero): annunci tenuti dall'ultima lettura buona"},
                                     date(2026, 12, 26)), None)
verifica("fonti: se dura da più di 2 giorni lo dice, con l'ultima lettura buona",
         motore.aggiorna_stato_fonti({"ultimo_ok": "2026-12-23"}, _f_pg, _es_pg, date(2026, 12, 26)),
         "Gruppo Bonvicini: risposta HTTP 202 (ultima lettura buona: 23/12)")
verifica("fonti: un 404 resta subito un problema",
         motore.aggiorna_stato_fonti({"ultimo_ok": "2026-12-25"}, _f_pg, {**_es_pg, "errore": "risposta HTTP 404"}, date(2026, 12, 26)),
         "Gruppo Bonvicini: risposta HTTP 404")
verifica("fonti: senza una lettura buona un errore passeggero resta un problema",
         motore.aggiorna_stato_fonti({}, _f_pg, _es_pg, date(2026, 12, 26)), "Gruppo Bonvicini: risposta HTTP 202")

print("App: l'avviso «il Radar non sta girando» aspetta il giro del giorno, che GitHub fa partire tardi")
# 27/12: dal 17/12 GitHub fa partire il primo giro pianificato del giorno tra le 11:41 e le 13:53 di Roma (elenco delle
# esecuzioni di Actions), mentre l'avviso scattava alle 11:00 se la posta era di ieri: ogni giorno, per 1-3 ore, Oggi diceva
# «il Radar non sta girando» a Radar funzionante. Con la posta di ieri l'avviso aspetta le 15; con la posta più vecchia resta subito.
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <avviso-posta>"):_js.index("// </avviso-posta>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + """
console.log(JSON.stringify([
  avvisoPosta("2026-12-26", new Date(2026, 11, 27, 11, 56)),
  avvisoPosta("2026-12-26", new Date(2026, 11, 27, 13, 50)),
  avvisoPosta("2026-12-26", new Date(2026, 11, 27, 15, 30)),
  avvisoPosta("2026-12-25", new Date(2026, 11, 27, 9, 0))]));
"""], capture_output=True, text=True, check=True).stdout)
    verifica("posta di ieri, 11:56: il giro di oggi può ancora arrivare", _ris[0], None)
    verifica("posta di ieri, 13:50: il giro di oggi può ancora arrivare", _ris[1], None)
    verifica("posta di ieri, 15:30: avviso", (_ris[2] or "").startswith("Risposte delle strutture controllate l'ultima volta il 26/12"), True)
    verifica("posta di due giorni fa: avviso anche al mattino", (_ris[3] or "").startswith("Risposte delle strutture controllate l'ultima volta il 25/12"), True)

print("Email: turni assegnati da due strutture che si sovrappongono")
# 27/12: Molino ha assegnato la notte del 17/01 (legenda del 27/11: «N: 21.00-6.10»), Vannetti il secondo dello stesso
# giorno (14:00–22:00): l'app lo segnava in rosso solo nel Planner di gennaio, l'email del mattino non lo diceva mai.
_r_mol = {"nome": "A.P.S.P. Residenza Molino", "esito": "sì", "turni_date": [
    {"data": "2027-01-06", "turno": "SP", "dalle": "16:00", "alle": "21:10", "ore": 5.17},
    {"data": "2027-01-17", "turno": "notte", "dalle": "21:00", "alle": "06:10", "ore": 9.17},
    {"data": "2027-01-30", "turno": "SO", "dalle": "06:00", "alle": "11:00", "ore": 5.0}]}
_r_van = {"nome": "APSP «Clementino Vannetti»", "esito": "sì", "turni_date": [
    {"data": "2027-01-17", "turno": "secondo", "dalle": "14:00", "alle": "22:00", "ore": 8.0},
    {"data": "2027-01-18", "turno": "primo", "dalle": "06:00", "alle": "14:00", "ore": 8.0},
    {"data": "2027-01-30", "turno": "secondo", "dalle": "14:00", "alle": "22:00", "ore": 8.0}]}
_sov = invio.turni_sovrapposti([_r_mol, _r_van], date(2026, 12, 28))
verifica("17/01: notte a Molino e secondo a Vannetti si sovrappongono (la notte che finisce il 18 alle 6:10 e il primo del 18 alle 6 pure)",
         [(x["data"], x["a"]["nome"][:8], x["b"]["nome"][:8], x["minuti"]) for x in _sov],
         [("2027-01-17", "APSP «Cl", "A.P.S.P.", 60), ("2027-01-18", "A.P.S.P.", "APSP «Cl", 10)])
verifica("30/01: SO fino alle 11 e secondo dalle 14 non si sovrappongono; passati o con «no» non contano",
         (invio.turni_sovrapposti([_r_mol, _r_van], date(2027, 1, 19)), invio.turni_sovrapposti([_r_mol, {**_r_van, "esito": "no"}], date(2026, 12, 28))), ([], []))
_df_sov = uscite.da_fare_email([_r_mol, _r_van], date(2026, 12, 28))
verifica("email: la sovrapposizione è in «Tocca a te»", _df_sov[0]["prossimo"],
         "domenica 17/01: APSP «Clementino Vannetti», secondo 14:00–22:00, e A.P.S.P. Residenza Molino, notte 21:00–06:10, "
         "si sovrappongono di 1 ora. Se non l'hai già sistemato dalla tua casella, avvisa una delle due strutture.")
verifica("email: la notte del giorno prima ha la sua data", "notte 21:00–06:10 del 17/01" in _df_sov[1]["prossimo"], True)
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2026-12-28", "da_fare": _df_sov}, None)
verifica("email: l'oggetto conta i giorni con turni sovrapposti, non «risposte da dare»", _o, "Radar 28/12: 2 giorni con turni sovrapposti")
verifica("senza oggi l'email resta com'era", uscite.da_fare_email([_r_mol, _r_van]), [])
_leg = invio.orari_noti([{"data": "2026-11-27", "testo": "I turni sono questi:\nSO: 6-11\nM: 6-13.30\nN: 21.00-6.10"},
                         {"data": "2026-12-16", "testo": "6 gennaio: SP\n17 gennaio: notte"}])
verifica("orari dalla legenda di un'altra email della stessa struttura", (_leg.get("n"), _leg.get("so")),
         (["21:00", "06:10", 9.17], ["06:00", "11:00", 5.0]))

print("Contatti: il passo dei turni assegnati conta solo quelli che restano")
# 27/12: il passo di Vannetti «18/12: ti hanno mandato i turni: 14/1 primo, … 30/1 secondo. Segnali nel calendario» sarebbe
# rimasto identico anche dopo il 30/01, con tutti i turni passati (visto ricostruendo il resoconto per il 15/01 e l'01/02).
_risp_van = {"data": "2026-12-18", "testo": "Buongiorno, le confermo i turni:\n* 14/01 primo\n* 15/01 primo\n* 16/01 secondo\n"
             "Confermo il 26/01 e 27/01 con il primo, il 30/01 con il secondo."}
verifica("turni tutti da fare: il passo di sempre", invio.passo_turni(_risp_van, date(2027, 1, 14)),
         "18/12: ti hanno mandato i turni: 14/1 primo, 15/1 primo, 16/1 secondo, 26/1 primo, 27/1 primo, 30/1 secondo. "
         "Segnali nel calendario e controlla che non si sovrappongano agli altri.")
verifica("turni in parte passati: restano quelli da oggi", invio.passo_turni(_risp_van, date(2027, 1, 16)),
         "18/12: ti hanno mandato 6 turni; ne restano 4: 16/1 secondo, 26/1 primo, 27/1 primo, 30/1 secondo.")
verifica("turni tutti passati: lo dice e chiede quelli nuovi", invio.passo_turni(_risp_van, date(2027, 1, 31)),
         "18/12: ti hanno mandato 6 turni (dal 14/01 al 30/01), ormai passati. Se ne hai concordati altri dalla tua casella, "
         "scrivili con Claude, così entrano nel calendario.")

print("Offerte a mano tolte dopo 45 giorni: l'email lo dice")
# 28/12: sette offerte a mano del 12/11 mai rilette (ParaMedica, Italiassistenza ×2…) uscivano tutte insieme e gli attivi
# scendevano da 35 a 28 (P.IVA da 9 a 3) senza una parola nell'email (problema aperto della sera del 27/12).
_man = {"id": "m1", "titolo": "Infermieri RSA zona Rovereto", "datore": "ParaMedica srl", "zona": "Rovereto", "minuti": 40,
        "contratto": "P.IVA / libera professione", "origine": "manuale", "primo_visto": "2026-11-12", "ultimo_visto": "2026-11-12",
        "url": "https://it.indeed.com/x", "punteggio": 61}
_man_sc = dict(_man, id="m2", scadenza="2026-11-27", titolo="Avviso scaduto")
_mem_t = {"m1": dict(_man), "m2": dict(_man_sc)}
_es_t = motore.aggiorna_memoria(_mem_t, [], set(), set(), set(), date(2026, 12, 28), CFG)
verifica("offerta a mano dopo 45 giorni: tolta ed elencata (lo scaduto no)",
         (sorted(_mem_t), [(r["id"], r["datore"], r["piva"], r["motivo"]) for r in _es_t["tolti"]]),
         ([], [("m1", "ParaMedica srl", True, "inserita a mano il 12/11 e mai ricontrollata")]))
_mem_t2 = {"m1": dict(_man)}
verifica("il giorno 45 resta e non è tra le tolte",
         (sorted(_mem_t2), motore.aggiorna_memoria(_mem_t2, [], set(), set(), set(), date(2026, 12, 27), CFG)["tolti"]), (["m1"], []))
verifica("le tolte da un giro di prova arrivano al giro con email dello stesso giorno",
         [r["id"] for r in motore.unisci_tolti([], {"data": "2026-12-28", "tolti": _es_t["tolti"]}, {}, date(2026, 12, 28))], ["m1"])
verifica("non quelle di ieri", motore.unisci_tolti([], {"data": "2026-12-27", "tolti": _es_t["tolti"]}, {}, date(2026, 12, 28)), [])
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2026-12-28", "tolti": _es_t["tolti"]}, None)
verifica("email: l'oggetto conta le offerte tolte", _o, "Radar 28/12: 1 offerta tolta")
verifica("email: spiega perché e le elenca",
         ("OFFERTE TOLTE" in _t, "mai ricontrollate da 45 giorni (1 in libera professione)" in _t,
          "- ParaMedica srl (Rovereto): Infermieri RSA zona Rovereto" in _t, "Offerte tolte" in _h), (True, True, True, True))

print("App: i turni sovrapposti vanno anche in Oggi → «Da fare», come nell'email")
# 28/12: la sovrapposizione del 17/01 (Molino notte dalle 21:00, Vannetti secondo fino alle 22:00) era in «Tocca a te» dell'email
# dal 27/12 sera, ma in app solo aprendo il Planner di gennaio (problema aperto (3) della sera del 27/12).
_sov_app = uscite.sovrapposti_app([_r_mol, _r_van], date(2026, 12, 28))
verifica("dati dell'app: le sovrapposizioni con il testo dell'email",
         [(x["data"], x["testo"]) for x in _sov_app][:1], [("2027-01-17", _df_sov[0]["prossimo"])])
verifica("dati dell'app: nessuna se una struttura ha detto no", uscite.sovrapposti_app([_r_mol, {**_r_van, "esito": "no"}], date(2026, 12, 28)), [])
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <da-fare-oggi>"):_js.index("// </da-fare-oggi>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + "console.log(JSON.stringify([sovrappostiDaFare("
        + _json.dumps(_sov_app, ensure_ascii=False) + ", '2026-12-28').length, sovrappostiDaFare("
        + _json.dumps(_sov_app, ensure_ascii=False) + ", '2027-01-19').length, sovrappostiDaFare(undefined, '2026-12-28').length]));"],
        capture_output=True, text=True, check=True).stdout)
    verifica("app: in «Da fare» fino al giorno del turno, poi no; senza dati niente", _ris, [len(_sov_app), 0, 0])

print("Offerte a mano rilette da una fonte: un errore passeggero della fonte non le cancella")
# 28/12: nel secondo giro di prova OPI Bolzano (anti-robot) e Bonvicini («HTTP 202») non rispondevano e quattro offerte scritte
# a mano il 12/11 ma rilette ogni giorno dalla loro fonte (Bonvicini, Ciasa de Palsa, Hotel Palace, emodialisi domiciliare)
# sono state cancellate dalla regola dei 45 giorni, pensata per quelle mai ricontrollate: al primo giro buono sarebbero
# tornate come «novità» (visto confrontando data/annunci.json prima e dopo il giro delle 10:57 UTC).
_man_r = dict(_man, id="r1", fonte="Gruppo Bonvicini – lavora con noi", tipo_fonte="pagina", letto_il="2026-12-27", ultimo_visto="2026-12-27")
_mem_r = {"r1": dict(_man_r)}
_es_r = motore.aggiorna_memoria(_mem_r, [], set(), {"Gruppo Bonvicini – lavora con noi"}, set(), date(2026, 12, 28), CFG)
verifica("riletta, fonte che oggi non risponde: resta e non è tra le tolte", (sorted(_mem_r), _es_r["tolti"]), (["r1"], []))
_mem_r2 = {"r1": dict(_man_r)}
motore.aggiorna_memoria(_mem_r2, [], {"Gruppo Bonvicini – lavora con noi"}, {"Gruppo Bonvicini – lavora con noi"}, set(), date(2026, 12, 28), CFG)
verifica("riletta, fonte letta e offerta non più in elenco: segnata sparita come le altre", _mem_r2["r1"].get("sparito_dal"), "2026-12-28")

print("Email e app: i turni assegnati dei prossimi 7 giorni")
# 28/12 (sera): dal 5/01 Michael comincia a lavorare (Molino 6/01 SP 16:00–21:10, 7/01 P), ma né l'email del mattino né
# Oggi in app dicevano «domani turno a Molino»: i turni assegnati stavano solo in Agenda/Planner e nel passo (visto
# ricostruendo il resoconto con i dati veri per il 05/01 e confrontando `appuntamenti_vicini` con `turni_date`).
# Regola del 28/11: ciò che fissa Michael a un giorno va nell'email per i 7 giorni dopo.
_tv = uscite.turni_vicini([_r_mol, _r_van, {**_r_van, "nome": "Borgo", "esito": "no"}], date(2027, 1, 5))
verifica("05/01: solo il turno del 6/01 di Molino (gli altri sono oltre 7 giorni, i «no» non contano)",
         [(x["data"], x["turno"], x["dalle"], x["alle"], x["nome"]) for x in _tv],
         [("2027-01-06", "SP", "16:00", "21:10", "A.P.S.P. Residenza Molino")])
_tv2 = uscite.turni_vicini([_r_mol, _r_van], date(2027, 1, 17), adesso=datetime(2027, 1, 17, 22, 30, tzinfo=uscite.ROMA))
verifica("17/01 alle 22:30: il secondo (fino alle 22) è finito, la notte no; poi il 18 e il 30 non oltre i 7 giorni",
         [(x["data"], x["turno"]) for x in _tv2], [("2027-01-17", "notte"), ("2027-01-18", "primo")])
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2027-01-05", "turni_vicini": _tv}, None)
verifica("email: l'oggetto conta il turno, non «niente di nuovo»", _o, "Radar 05/01: 1 turno nei prossimi giorni")
verifica("email: la riga del turno dice quando, orario e struttura", "- domani – turno SP 16:00–21:10: A.P.S.P. Residenza Molino" in _t, True)
verifica("senza turni l'email resta com'era", uscite.componi_email({**_vuoto, "data": "2027-01-05", "turni_vicini": []}, None)[0], "Radar 05/01: niente di nuovo")
if shutil.which("node"):
    _js = (RADICE / "webapp" / "app.js").read_text(encoding="utf-8")
    _pezzo = _js[_js.index("// <da-fare-oggi>"):_js.index("// </da-fare-oggi>")]
    _ris = _json.loads(subprocess.run(["node", "-e", _pezzo + "console.log(JSON.stringify([turniViciniOggi("
        + _json.dumps(_tv, ensure_ascii=False) + ", '2027-01-05').length, turniViciniOggi("
        + _json.dumps(_tv, ensure_ascii=False) + ", '2027-01-07').length, turniViciniOggi(undefined, '2027-01-05').length]));"],
        capture_output=True, text=True, check=True).stdout)
    verifica("app: il turno resta in Oggi fino al suo giorno, poi no; senza dati niente", _ris, [1, 0, 0])

print("Email e app: l'inizio annunciato da una struttura entra tra i turni dei prossimi giorni")
# 29/12: Stella Montis ha scritto il 23/12 «Partiamo il 08.01» (35 h/settimana, la copertura più grossa), ma senza un elenco
# di turni non c'erano `turni_date`: dal 01/01 l'email avrebbe detto solo i turni di Molino e Oggi in app nulla, proprio
# sul primo giorno di lavoro alla struttura più grande (visto ricostruendo il resoconto con i dati veri per il 01, 05 e 08/01).
_stella = [{"data": "2026-12-23", "testo": "Buongiorno Michael, Partiamo il 08.01 per convenzione e dettagli entro prossima settimana. Saluti"}]
verifica("inizio annunciato: «Partiamo il 08.01» del 23/12 è l'8 gennaio 2027", invio.inizio_annunciato(_stella), "2027-01-08")
verifica("inizio annunciato: senza frase d'inizio niente", invio.inizio_annunciato([{"data": "2026-12-23", "testo": "Grazie, a presto"}]), None)
verifica("inizio annunciato: la frase citata sotto (di Michael) non conta",
         invio.inizio_annunciato([{"data": "2026-12-23", "testo": "Va bene.\n\nIl giorno mar 22 dic 2026 Michael ha scritto:\n> partiamo il 08.01?"}]), None)
_r_ste = {"nome": "Cooperativa Sociale Stella Montis", "comune": "Fondo", "esito": "sì", "turni_date": [], "inizio_annunciato": "2027-01-08"}
_tv3 = uscite.turni_vicini([_r_mol, _r_ste, {**_r_ste, "nome": "Altra", "esito": "più avanti"}], date(2027, 1, 5))
verifica("05/01: Molino il 6/01 e l'inizio di Stella Montis l'8/01 (i «più avanti» no)",
         [(x["data"], x.get("turno"), x.get("inizio", False), x["nome"]) for x in _tv3],
         [("2027-01-06", "SP", False, "A.P.S.P. Residenza Molino"), ("2027-01-08", None, True, "Cooperativa Sociale Stella Montis")])
verifica("02/01: l'8/01 è a 6 giorni, c'è già", [x["data"] for x in uscite.turni_vicini([_r_ste], date(2027, 1, 2))], ["2027-01-08"])
verifica("con i turni assegnati l'inizio non si ripete (vale il primo turno)",
         [x.get("inizio", False) for x in uscite.turni_vicini([{**_r_mol, "inizio_annunciato": "2027-01-06"}], date(2027, 1, 5))], [False])
_o3, _t3, _h3 = uscite.componi_email({**_vuoto, "data": "2027-01-05", "turni_vicini": _tv3}, None)
verifica("email: l'oggetto conta il turno e l'inizio a parte", _o3, "Radar 05/01: 1 turno nei prossimi giorni, 1 inizio di collaborazione")
verifica("email: la riga dell'inizio dice il giorno, la struttura e che l'orario non è scritto",
         "- venerdì 8 gennaio – inizio annunciato: Cooperativa Sociale Stella Montis (Fondo); orario non scritto, chiedilo se non lo sai" in _t3, True)
verifica("email: solo l'inizio, l'oggetto non parla di turni",
         uscite.componi_email({**_vuoto, "data": "2027-01-02", "turni_vicini": uscite.turni_vicini([_r_ste], date(2027, 1, 2))}, None)[0],
         "Radar 02/01: 1 inizio di collaborazione")

print("Contatti: il campo «turni» dei turni assegnati conta solo quelli che restano")
# 29/12: problema aperto del 28/12 sera. In Contatti Molino ha «turni: 6 turni assegnati: 6/1 SP, 7/1 P, 17/1 notte, …» e dopo
# il 7/01 avrebbe elencato anche i turni già fatti, a febbraio tutti (visto ricostruendo il resoconto per l'08/01 e il 01/02).
# Stessa regola del passo (27/12, `passo_turni`): una frase con date si prova anche dopo le date.
_mol_t = "6 turni assegnati: 6/1 SP, 7/1 P, 17/1 notte, 22/1 M, 23/1 SO, 30/1 SO"
_mol_d = [{"data": d, "turno": t} for d, t in [("2027-01-06", "SP"), ("2027-01-07", "P"), ("2027-01-17", "notte"),
                                                ("2027-01-22", "M"), ("2027-01-23", "SO"), ("2027-01-30", "SO")]]
verifica("turni: prima del primo turno l'elenco è intero", invio.turni_da_mostrare(_mol_t, _mol_d, date(2027, 1, 5)), _mol_t)
verifica("turni: l'08/01 restano 4", invio.turni_da_mostrare(_mol_t, _mol_d, date(2027, 1, 8)),
         "6 turni assegnati, ne restano 4: 17/1 notte, 22/1 M, 23/1 SO, 30/1 SO")
verifica("turni: il giorno del turno conta ancora", invio.turni_da_mostrare(_mol_t, _mol_d, date(2027, 1, 30)),
         "6 turni assegnati, ne resta 1: 30/1 SO")
verifica("turni: a febbraio tutti passati", invio.turni_da_mostrare(_mol_t, _mol_d, date(2027, 2, 1)),
         "6 turni assegnati (dal 06/01 al 30/01), tutti passati")
verifica("turni: un testo che non è un elenco di turni resta com'è", invio.turni_da_mostrare("diurni", [], date(2027, 2, 1)), "diurni")
verifica("turni: se date e elenco non combaciano resta com'è", invio.turni_da_mostrare(_mol_t, _mol_d[:3], date(2027, 1, 8)), _mol_t)

print("Doppioni: un bando nuovo e aperto non resta nascosto dietro quello vecchio e scaduto")
# 29/12: il bando comune Eggental (Claraheim, Leoheim, Peter Paul Schrott) ripubblicato l'11/12 con scadenza 08/01 era
# segnato come doppione del bando di novembre (scaduto il 30/11): stesso datore, titolo e zona, e vinceva il più vecchio
# (visto nei dati: 27ecb992bacb, 1ecaaab78c3a, 65eb39c57947 con `doppione_di` = 21790443e949, scaduto). Dal 10/12 non si vedeva.
_D29 = date(2026, 12, 29)
_vds = "https://www.vds-suedtirol.it/sites/vds-suedtirol.it/files/job-documents/"
_eg = {}
for _k, _dat, _zona, _sc, _pdf, _pt, _pv in [
        ("c1", "Claraheim", "Cornedo all'Isarco", "2026-11-30", "20261104_kundmachung_berufskrankenpfleger_0.pdf", 37, "2026-11-13"),
        ("l1", "Leoheim", "Nova Levante", "2026-11-30", "20261104_kundmachung_berufskrankenpfleger_1.pdf", 30, "2026-11-13"),
        ("s1", "Peter Paul Schrott", "Nova Ponente", "2026-11-30", "20261104_kundmachung_berufskrankenpfleger.pdf", 30, "2026-11-13"),
        ("c2", "Claraheim", "Cornedo all'Isarco", "2027-01-08", "20261211_kundmachung_berufskrankenpfleger_0.pdf", 37, "2026-12-10"),
        ("l2", "Leoheim", "Nova Levante", "2027-01-08", "20261211_kundmachung_berufskrankenpfleger.pdf", 30, "2026-12-10"),
        ("s2", "Peter Paul Schrott", "Nova Ponente", "2027-01-08", "20261211_kundmachung_berufskrankenpfleger_1.pdf", 30, "2026-12-10")]:
    _eg[_k] = {"id": _k, "titolo": "Infermiere/a", "datore": f'Seniorenwohnheim "{_dat}"', "zona": _zona, "scadenza": _sc,
               "contratto": "Concorso / graduatoria", "pdf_letti": [_vds + _pdf], "punteggio": _pt, "primo_visto": _pv, "avvisi": []}
motore.segna_doppioni(_eg, _D29)
verifica("Eggental: il bando di dicembre (aperto) si vede, quello di novembre (scaduto) no",
         {k: _eg[k].get("doppione_di") for k in ["c1", "l1", "s1", "c2", "l2", "s2"]},
         {"c1": "c2", "l1": "c2", "s1": "c2", "c2": None, "l2": "c2", "s2": "c2"})
verifica("Eggental: il bando aperto è visibile e aperto", motore.aperto(_eg["c2"], _D29, CFG), True)
_rip = {"v": {"id": "v", "titolo": "Incarichi libero-professionali di infermiere", "datore": "APSP Vannetti", "zona": "Rovereto",
              "scadenza": "2026-11-27", "contratto": "P.IVA / libera professione", "punteggio": 70, "primo_visto": "2026-11-13", "origine": "manuale"},
        "n": {"id": "n", "titolo": "Incarichi libero-professionali di infermiere", "datore": "APSP Vannetti", "zona": "Rovereto",
              "scadenza": "2027-01-31", "contratto": "P.IVA / libera professione", "punteggio": 60, "primo_visto": "2026-12-20"}}
motore.segna_doppioni(_rip, _D29)
verifica("ripubblicato con nuova scadenza: vince l'avviso aperto anche sul vecchio scritto a mano",
         [_rip["v"].get("doppione_di"), _rip["n"].get("doppione_di")], ["n", None])

print("Resoconto: una risposta con un incontro e i turni dice entrambe le cose")
# 29/12: Stella Montis (29/12) propone l'incontro del 7/01 (chiavi e divisa) e i primi turni (8/1 mattina … 20/1 pomeriggio,
# «se per Lei va bene»). Il passo diceva solo «colloquio di giovedì 07/01»: i turni proposti, la notizia più grossa, mancavano
# (visto ricostruendo il resoconto con i dati veri del 29/12).
_t_sm = ("Buon pomeriggio,\nabbiamo iniziato a predisporre la convenzione e, se per Lei va bene, potremmo incontrarci il 7 gennaio per la "
         "consegna delle chiavi e della divisa e per condividere l'organizzazione dei primi sovraturni.\nL'ipotesi sarebbe la seguente:\n\n"
         "  *\n08/01 – mattina\n  *\n09/01 – mattina\n  *\n10/01 – mattina\n  *\n11/01 – mattina\n  *\n12/01 – pomeriggio\n  *\n20/01 – pomeriggio\n\n"
         "Un cordiale saluto.")
_c_sm = {"s:sm": {"inviata_il": "2026-11-17", "risposte": [
    {"data": "2026-12-14", "testo": "Confermo l'interesse a collaborare da gennaio."},
    {"data": "2026-12-29", "testo": _t_sm, "incontro": {"data": "2027-01-07", "ora": None}}]}}
_vecchi_manuali = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:sm": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "14/12: conferma scritta."}}
    _r_sm = invio.resoconto([{"chiave": "s:sm", "nome": "Stella Montis"}], {}, _c_sm, CFG, date(2026, 12, 29))[0]
    verifica("Stella Montis: il passo dice l'incontro e i turni proposti", (_r_sm["esito"], _r_sm["prossimo"]),
             ("da fare", "Nuova risposta del 29/12: colloquio di giovedì 07/01 (letta in automatico: controllala). "
                    "29/12: ti hanno mandato i turni: 8/1 mattina, 9/1 mattina, 10/1 mattina, 11/1 mattina, 12/1 pomeriggio, 20/1 pomeriggio. "
                    "Segnali nel calendario e controlla che non si sovrappongano agli altri. "
                    "È una proposta (colloquio e turni): chiedono se ti va bene. Rispondi alla loro email per confermare o proporre altro "
                    "e chiedi l'ora dell'incontro, che non è scritta; se hai già risposto dalla tua casella, scrivilo con Claude."))
    verifica("Stella Montis: i turni entrano nel calendario", [t["data"] for t in _r_sm["turni_date"]],
             ["2027-01-08", "2027-01-09", "2027-01-10", "2027-01-11", "2027-01-12", "2027-01-20"])
    _c_sm["s:sm"]["risposte"][1]["testo"] = _t_sm.split("L'ipotesi")[0]
    _r_sm = invio.resoconto([{"chiave": "s:sm", "nome": "Stella Montis"}], {}, _c_sm, CFG, date(2026, 12, 29))[0]
    verifica("senza elenco di turni il passo resta solo l'incontro", _r_sm["prossimo"],
             "Nuova risposta del 29/12: colloquio di giovedì 07/01 (letta in automatico: controllala). "
             "È una proposta (colloquio): chiedono se ti va bene. Rispondi alla loro email per confermare o proporre altro "
             "e chiedi l'ora dell'incontro, che non è scritta; se hai già risposto dalla tua casella, scrivilo con Claude.")
finally:
    invio.esiti_manuali = _vecchi_manuali

print("Resoconto: una proposta che chiede il sì di Michael è «Tocca a te»")
# 30/12: Stella Montis il 29/12 propone l'incontro del 7/01 e i primi turni «se per Lei va bene». La riga restava «sì» con
# «Segnali nel calendario»: nessun «Tocca a te», nessuna riga nell'email tra le cose da fare (visto ricostruendo il resoconto
# con i dati veri del 30/12). Dopo una risposta di Michael, o con un incontro confermato senza domanda, no.
verifica("«se per Lei va bene» chiede conferma", bool(invio.RE_CHIEDE_CONFERMA.search(_t_sm)), True)
verifica("«attendo sua conferma» chiede conferma", bool(invio.RE_CHIEDE_CONFERMA.search("Attendo sua cortese conferma.")), True)
verifica("«Le confermo l'incontro» non chiede conferma",
         bool(invio.RE_CHIEDE_CONFERMA.search("Le confermo l'incontro del 7 gennaio alle 10. Cordiali saluti")), False)
_c_cf = {"s:cf": {"inviata_il": "2026-11-17", "risposte": [
    {"data": "2026-12-14", "testo": "Confermo l'interesse a collaborare da gennaio."},
    {"data": "2026-12-29", "testo": _t_sm, "incontro": {"data": "2027-01-07", "ora": None}}]}}
_vecchi_manuali = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:cf": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "14/12: conferma scritta."}}
    _r_cf = invio.resoconto([{"chiave": "s:cf", "nome": "Stella Montis"}], {}, _c_cf, CFG, date(2026, 12, 30))[0]
    verifica("proposta con «se per Lei va bene»: Tocca a te", _r_cf["esito"], "da fare")
    verifica("i turni proposti restano nel calendario", len(_r_cf["turni_date"]), 6)
    _c_cf["s:cf"]["mie_risposte"] = [{"data": "2026-12-30", "a": "x@y.it"}]
    _r_cf = invio.resoconto([{"chiave": "s:cf", "nome": "Stella Montis"}], {}, _c_cf, CFG, date(2026, 12, 30))[0]
    verifica("dopo la risposta di Michael non è più «da fare»", _r_cf["esito"] != "da fare", True)
    _c_cf["s:cf"].pop("mie_risposte")
    _c_cf["s:cf"]["risposte"][1]["testo"] = "Le confermo l'incontro del 7 gennaio per la consegna delle chiavi."
    _r_cf = invio.resoconto([{"chiave": "s:cf", "nome": "Stella Montis"}], {}, _c_cf, CFG, date(2026, 12, 30))[0]
    verifica("incontro confermato senza domanda: resta «sì»", _r_cf["esito"], "sì")
    _c_cf["s:cf"]["risposte"][1]["testo"] = _t_sm
    _r_cf = invio.resoconto([{"chiave": "s:cf", "nome": "Stella Montis"}], {}, _c_cf, CFG, date(2027, 1, 8))[0]
    verifica("passato l'incontro, la domanda non è più «da fare»", _r_cf["esito"] != "da fare", True)
finally:
    invio.esiti_manuali = _vecchi_manuali

print("Resoconto: un incontro nello stesso giorno di un turno di un'altra struttura")
# 30/12: Stella Montis propone l'incontro del 7/01 a Fondo (ora non scritta) e il 7/01 Michael ha il pomeriggio a Molino
# (P, 13:30–19:30, Dro). Il controllo delle sovrapposizioni guarda solo i turni con orario: nessun avviso (problema aperto (2)).
_righe_it = [{"nome": "Stella Montis", "comune": "Fondo", "esito": "da fare", "prossimo": "Proposta.",
              "incontro": {"data": "2027-01-07", "ora": None}, "turni_date": []},
             {"nome": "A.P.S.P. Residenza Molino", "comune": "Dro", "esito": "sì", "prossimo": "Turni.", "incontro": None,
              "turni_date": [{"data": "2027-01-07", "turno": "P", "dalle": "13:30", "alle": "19:30"}]},
             {"nome": "Casa X", "comune": "Arco", "esito": "no", "prossimo": "No.", "incontro": None,
              "turni_date": [{"data": "2027-01-07", "turno": "M"}]}]
invio._nota_incontri_e_turni(_righe_it, date(2026, 12, 30))
verifica("incontro senza ora nel giorno di un turno: il passo lo dice", _righe_it[0]["prossimo"],
         "Proposta. Attenzione: il 07/01 hai anche il turno P di A.P.S.P. Residenza Molino (Dro, 13:30–19:30): "
         "l'ora dell'incontro non è scritta, concordala in modo che non si sovrapponga.")
verifica("le altre righe non cambiano", [r["prossimo"] for r in _righe_it[1:]], ["Turni.", "No."])
_righe_it[0]["prossimo"] = "Proposta."
invio._nota_incontri_e_turni(_righe_it, date(2027, 1, 8))
verifica("incontro passato: nessun avviso", _righe_it[0]["prossimo"], "Proposta.")

print("Resoconto: prova della divisa a scelta (Molino, 31/12)")
# 31/12: Selene (Molino) chiede i documenti e «se il 4 o il 5 gennaio riuscissi a passare per provare la divisa, preferibilmente
# intorno alle 9:00». Le due date con un'ora sola non erano lette: il passo diceva ancora «Visita medica fissata per martedì
# 29/12» (passata) e nessuno diceva a Michael di scegliere il giorno. In più i documenti finivano con «frequentato?.».
_t_div = ("Buonasera,\n\npotresti gentilmente inviarmi la tua partita IVA, una copia della carta d'identità, l'iscrizione all'Ordine e "
          "gli eventuali attestati relativi ai corsi di formazione che hai frequentato?\n\nInoltre, ti chiederei se il 4 o il 5 gennaio "
          "riuscissi a passare per provare la divisa, preferibilmente intorno alle 9:00..\n\nTi ringrazio e ti auguro un buon inizio "
          "del nuovo anno!\n\nSelene")
from radar import posta as _po3
verifica("«il 4 o il 5 gennaio … intorno alle 9:00»: due date a scelta", _po3.date_proposte(_t_div, date(2026, 12, 31)),
         [{"data": "2027-01-04", "ora": "09:00", "circa": True}, {"data": "2027-01-05", "ora": "09:00", "circa": True}])
verifica("«il 4 o il 5 gennaio» senza ora: due date a scelta",
         _po3.date_proposte("Puoi passare il 4 o il 5 gennaio per la divisa?", date(2026, 12, 31)),
         [{"data": "2027-01-04", "ora": None}, {"data": "2027-01-05", "ora": None}])
verifica("«dal 4 al 5 gennaio» non è una scelta", _po3.date_proposte("Sarò assente dal 4 al 5 gennaio.", date(2026, 12, 31)), [])
verifica("«3 o 4 turni al mese» non è una scelta",
         _po3.date_proposte("Ci servirebbero 3 o 4 turni a gennaio, alle 7.", date(2026, 12, 31)), [])
verifica("prova della divisa: nessun appuntamento fissato", _po3.trova_incontro(_t_div, date(2026, 12, 31)), None)
verifica("documenti senza «?.»", _po3.documenti_richiesti(_t_div)["cosa"].endswith("frequentato"), True)
_t_vis = "Buongiorno, ti confermo la visita del medico competente per 29/12 ore 11:15 a Trento.\nSelene"
_c_div = {"s:mo": {"inviata_il": "2026-11-18", "mie_risposte": [], "risposte": [
    {"data": "2026-12-23", "testo": _t_vis, "incontro": {"data": "2026-12-29", "ora": "11:15", "tipo": "visita medica"}},
    {"data": "2026-12-31", "testo": _t_div, "incontro": None}]}}
_vecchi_manuali = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:mo": {"esito": "sì", "aggiornato": "2026-12-18", "prossimo": "18/12: turni."}}
    _r_div = invio.resoconto([{"chiave": "s:mo", "nome": "Residenza Molino"}], {}, _c_div, CFG, date(2027, 1, 1))[0]
    verifica("prova della divisa a scelta: Tocca a te", _r_div["esito"], "da fare")
    verifica("prova della divisa a scelta: il passo", _r_div["prossimo"],
             "Il 31/12 ti hanno proposto la prova della divisa a scelta: lunedì 04/01 verso le 09:00 o martedì 05/01 verso le 09:00. "
             "Scegline una e rispondi alla loro email (non è ancora fissato). Il 31/12 ti hanno chiesto di inviare: la tua partita IVA, "
             "una copia della carta d'identità, l'iscrizione all'Ordine e gli eventuali attestati relativi ai corsi di formazione che "
             "hai frequentato. Se non l'hai già fatto dalla tua casella, rispondi con Claude allegandoli.")
    _r_div = invio.resoconto([{"chiave": "s:mo", "nome": "Residenza Molino"}], {}, _c_div, CFG, date(2027, 1, 6))[0]
    verifica("prova della divisa: date passate", _r_div["prossimo"].startswith(
        "Le date proposte il 31/12 per la prova della divisa (lunedì 04/01 verso le 09:00, martedì 05/01 verso le 09:00) sono passate"), True)
    # Senza la risposta del 31/12 con le date, la visita passata non resta «fissata per martedì 29/12».
    _c_div["s:mo"]["risposte"][1]["testo"] = "Ti auguro un buon inizio del nuovo anno!\nSelene"
    _r_div = invio.resoconto([{"chiave": "s:mo", "nome": "Residenza Molino"}], {}, _c_div, CFG, date(2027, 1, 1))[0]
    verifica("visita passata: non più «fissata per»", "fissata per" in _r_div["prossimo"], False)
    verifica("visita passata: lo dice", _r_div["prossimo"].startswith("23/12: Visita medica di martedì 29/12 alle 11:15 (passata)."), True)
finally:
    invio.esiti_manuali = _vecchi_manuali

print("Resoconto: «mi trovi sia il 4 che il 5» dopo la prova della divisa a scelta (Molino, 31/12 sera)")
# 01/01: dopo la proposta del 31/12 Selene ha riscritto «Va bene, grazie mille! Per le divise mi trovi sia il 4 che il 5, ti chiedo
# verso le 9.00». Il passo diceva «ti hanno proposto un colloquio a scelta … e poi hanno risposto «Va bene»: sembra che tu abbia
# scelto una data»: non è un colloquio e Michael non ha scelto, vanno bene tutti e due i giorni.
_t_div2 = ("Va bene , grazie mille!\nPer le divise mi trovi sia il 4 che il 5, ti chiedo verso le 9.00 così sono tranquille in "
           "lavanderia!\n\nGrazie\n\nSelene")
verifica("«sia il 4 che il 5»: tutti e due i giorni", bool(_po3.RE_TUTTI_E_DUE.search(_t_div2)), True)
verifica("«sia il CV che la lettera» non è una data", bool(_po3.RE_TUTTI_E_DUE.search("Mandi sia il CV che la lettera.")), False)
_c_div["s:mo"]["risposte"] = [
    {"data": "2026-12-31", "testo": _t_div, "incontro": None},
    {"data": "2026-12-31", "testo": _t_div2, "incontro": None}]
try:
    invio.esiti_manuali = lambda percorso=None: {}
    _r_div = invio.resoconto([{"chiave": "s:mo", "nome": "Residenza Molino"}], {}, _c_div, CFG, date(2027, 1, 1))[0]
    verifica("tutti e due i giorni: Tocca a te", _r_div["esito"], "da fare")
    verifica("tutti e due i giorni: il passo", _r_div["prossimo"].split(" Il 31/12 ti hanno chiesto")[0],
             "Il 31/12 ti hanno proposto la prova della divisa a scelta (lunedì 04/01 verso le 09:00 o martedì 05/01 verso le 09:00) "
             "e poi hanno scritto che vanno bene tutti e due i giorni: passa quello che preferisci, verso le 09:00.")
    _r_div = invio.resoconto([{"chiave": "s:mo", "nome": "Residenza Molino"}], {}, _c_div, CFG, date(2027, 1, 4), ora="12:00")[0]
    verifica("tutti e due i giorni, passato il primo", _r_div["prossimo"].split(" Il 31/12 ti hanno chiesto")[0].split(": ", 1)[1],
             "se sei passato lunedì 04/01, scrivi con Claude com'è andata la prova della divisa; altrimenti resta martedì 05/01 verso le 09:00.")
    _r_div = invio.resoconto([{"chiave": "s:mo", "nome": "Residenza Molino"}], {}, _c_div, CFG, date(2027, 1, 6))[0]
    verifica("tutti e due i giorni, passati", "Le date sono passate: se sei passato per la prova della divisa, scrivi con Claude com'è andata." in _r_div["prossimo"], True)
    # Con una sola conferma («Va bene»), senza «tutti e due», resta la scelta fatta dalla casella, ma col nome giusto.
    _c_div["s:mo"]["risposte"][1]["testo"] = "Va bene, grazie mille!\nSelene"
    _r_div = invio.resoconto([{"chiave": "s:mo", "nome": "Residenza Molino"}], {}, _c_div, CFG, date(2027, 1, 1))[0]
    verifica("conferma semplice: la prova della divisa, non un colloquio",
             _r_div["prossimo"].startswith("Il 31/12 ti hanno proposto la prova della divisa a scelta (") and "colloquio" not in _r_div["prossimo"], True)
finally:
    invio.esiti_manuali = _vecchi_manuali

print("Resoconto: date a scelta nello stesso giorno di un turno di un'altra struttura")
# 01/01 (problema aperto del 30/12): Eremo propone il colloquio il 12/01 o il 14/01 alle 14:30 e il 12/01 pomeriggio c'è il turno
# proposto da Stella Montis; le date a scelta non sono un `incontro` e nessuno lo diceva.
_righe_ds = [{"nome": "Casa di Cura Eremo", "comune": "Arco", "esito": "da fare", "prossimo": "Scegli.", "incontro": None,
              "date_a_scelta": [{"data": "2027-01-12", "ora": "14:30"}, {"data": "2027-01-14", "ora": "14:30"}], "turni_date": []},
             {"nome": "Cooperativa Sociale Stella Montis", "comune": "Borgo d'Anaunia", "esito": "da fare", "prossimo": "Turni.",
              "incontro": None, "turni_date": [{"data": "2027-01-12", "turno": "pomeriggio"}]},
             {"nome": "APSP Vannetti", "comune": "Rovereto", "esito": "sì", "prossimo": "Turni.", "incontro": None,
              "turni_date": [{"data": "2027-01-15", "turno": "primo", "dalle": "06:00", "alle": "14:00"}]}]
invio._nota_incontri_e_turni(_righe_ds, date(2027, 1, 1))
verifica("date a scelta nel giorno di un turno: il passo lo dice", _righe_ds[0]["prossimo"],
         "Scegli. Attenzione: il 12/01 hai anche il turno pomeriggio di Cooperativa Sociale Stella Montis (Borgo d'Anaunia): "
         "se scegli quel giorno, controlla che l'incontro delle 14:30 non si sovrapponga.")
verifica("le righe dei turni non cambiano", [r["prossimo"] for r in _righe_ds[1:]], ["Turni.", "Turni."])
_righe_ds[0]["prossimo"] = "Scegli."
_righe_ds[2]["turni_date"][0]["data"] = "2027-01-14"
invio._nota_incontri_e_turni(_righe_ds, date(2027, 1, 1))
verifica("due date a scelta con turni: una frase sola", _righe_ds[0]["prossimo"],
         "Scegli. Attenzione: il 12/01 hai anche il turno pomeriggio di Cooperativa Sociale Stella Montis (Borgo d'Anaunia); "
         "il 14/01 hai anche il turno primo di APSP Vannetti (Rovereto, 06:00–14:00): se scegli uno di quei giorni, "
         "controlla che l'incontro delle 14:30 non si sovrapponga.")
_righe_ds[0]["prossimo"] = "Scegli."
invio._nota_incontri_e_turni(_righe_ds, date(2027, 1, 13))
verifica("date a scelta passate: nessun avviso per quelle", _righe_ds[0]["prossimo"].startswith("Scegli. Attenzione: il 14/01"), True)

print("Appuntamenti: l'incontro per chiavi e divisa non è un colloquio (Stella Montis, 7/01)")
# 02/01 (problema aperto (1) dell'01/01): Stella Montis propone il 7/01 «la consegna delle chiavi e della divisa e … i primi
# sovraturni», ma app, email e passo dicevano «colloquio», e passato il 7/01 il passo avrebbe chiesto «turni, ore al mese,
# compenso, da quando», che in parte sono già arrivati (visto ricostruendo il resoconto con i dati veri per il 03/01 e l'08/01).
_fr_sm = ("predisporre la convenzione e, se per Lei va bene, potremmo incontrarci il 7 gennaio per la consegna delle chiavi e "
          "della divisa e per condividere l'organizzazione dei primi sovraturni, pensati per con")
verifica("chiavi e divisa: incontro", invio.cosa_incontro({"data": "2027-01-07", "ora": None, "frase": _fr_sm}), "incontro")
verifica("colloquio con la divisa: resta colloquio",
         invio.cosa_incontro({"data": "2027-01-07", "frase": "Le propongo un colloquio il 7 gennaio, così prova anche la divisa"}), "colloquio")
verifica("senza frase: colloquio", invio.cosa_incontro({"data": "2027-01-07"}), "colloquio")
verifica("telefonata resta telefonata", invio.cosa_incontro({"data": "2027-01-07", "tipo": "telefonata", "frase": _fr_sm}), "telefonata")
_c_inc = {"s:sm": {"inviata_il": "2026-11-17", "risposte": [
    {"data": "2026-12-14", "testo": "Confermo l'interesse a collaborare da gennaio."},
    {"data": "2026-12-29", "testo": _t_sm, "incontro": {"data": "2027-01-07", "ora": None, "frase": _fr_sm}}]}}
_vecchi_manuali = invio.esiti_manuali
try:
    invio.esiti_manuali = lambda percorso=None: {"s:sm": {"esito": "sì", "aggiornato": "2026-12-14", "prossimo": "14/12: conferma scritta."}}
    _r_inc = invio.resoconto([{"chiave": "s:sm", "nome": "Stella Montis"}], {}, _c_inc, CFG, date(2027, 1, 3))[0]
    verifica("il passo dice «incontro», non «colloquio»",
             (_r_inc["prossimo"].startswith("Nuova risposta del 29/12: incontro di giovedì 07/01"), "colloquio" in _r_inc["prossimo"],
              "È una proposta (incontro e turni)" in _r_inc["prossimo"]), (True, False, True))
    _r_inc = invio.resoconto([{"chiave": "s:sm", "nome": "Stella Montis"}], {}, _c_inc, CFG, date(2027, 1, 8))[0]
    verifica("passato l'incontro: la domanda giusta", _r_inc["prossimo"],
             "L'incontro di giovedì 07/01 è passato: com'è andato? Scrivi con Claude l'esito (orari dei turni, compenso, convenzione o contratto).")
finally:
    invio.esiti_manuali = _vecchi_manuali
_app_inc = uscite.appuntamenti_vicini([{"nome": "Stella Montis", "comune": "Fondo", "data": "2027-01-07", "ora": None, "frase": _fr_sm}],
                                      date(2027, 1, 3))
verifica("appuntamenti: il tipo passa all'email", _app_inc[0]["tipo"], "incontro")
_o, _t, _h = uscite.componi_email({**_vuoto, "data": "2027-01-03", "appuntamenti": _app_inc}, None)
verifica("email: «incontro: Stella Montis»", "– incontro: Stella Montis (Fondo)" in _t, True)

print("Appuntamenti: la prova della divisa a scelta, con tutti e due i giorni buoni, entra negli appuntamenti (Molino)")
# 02/01 (problema aperto (2) dell'01/01): Molino aspetta Michael lunedì 4 o martedì 5/01 verso le 9 per la divisa («mi trovi sia il 4
# che il 5»), ma l'email del 03/01 diceva «1 appuntamento» (Stella Montis) e la prova stava solo in fondo, nel «Tocca a te»
# (visto ricostruendo il resoconto e `appuntamenti_vicini` con i dati veri per il 03/01 e il 04/01).
_c_div["s:mo"]["risposte"] = [
    {"data": "2026-12-31", "testo": _t_div, "incontro": None},
    {"data": "2026-12-31", "testo": _t_div2, "incontro": None}]
try:
    invio.esiti_manuali = lambda percorso=None: {}
    _r_lib = invio.resoconto([{"chiave": "s:mo", "nome": "A.P.S.P. Residenza Molino", "comune": "Dro"}], {}, _c_div, CFG, date(2027, 1, 3))
    _r_lib[0]["comune"] = "Dro"
    _lib = uscite.appuntamenti_a_scelta(_r_lib, date(2027, 1, 3))
    verifica("un appuntamento solo, col primo giorno e l'altro",
             [(x["data"], x["ora"], x["tipo"], x["oppure"]) for x in _lib], [("2027-01-04", "09:00", "prova della divisa", ["2027-01-05"])])
    _o, _t, _h = uscite.componi_email({**_vuoto, "data": "2027-01-03", "appuntamenti": _lib}, None)
    verifica("email: la riga della prova", "- domani verso le 09:00 – prova della divisa (oppure martedì 5 gennaio): A.P.S.P. Residenza Molino (Dro)" in _t, True)
    verifica("email: nel titolo", "1 appuntamento" in _o, True)
    _lib = uscite.appuntamenti_a_scelta(invio.resoconto([{"chiave": "s:mo", "nome": "A.P.S.P. Residenza Molino"}], {}, _c_div, CFG,
                                                        date(2027, 1, 4), ora="14:30"), date(2027, 1, 4), adesso=datetime(2027, 1, 4, 14, 30))
    verifica("passato il primo giorno resta il secondo", [(x["data"], x["oppure"]) for x in _lib], [("2027-01-05", [])])
    _lib = uscite.appuntamenti_a_scelta(invio.resoconto([{"chiave": "s:mo", "nome": "A.P.S.P. Residenza Molino"}], {}, _c_div, CFG,
                                                        date(2027, 1, 6)), date(2027, 1, 6))
    verifica("passati tutti e due: niente", _lib, [])
    # Se Michael deve scegliere (semplice «Va bene»), non è un appuntamento: la data non si sa.
    _c_div["s:mo"]["risposte"][1]["testo"] = "Va bene, grazie mille!\nSelene"
    _lib = uscite.appuntamenti_a_scelta(invio.resoconto([{"chiave": "s:mo", "nome": "A.P.S.P. Residenza Molino"}], {}, _c_div, CFG,
                                                        date(2027, 1, 3)), date(2027, 1, 3))
    verifica("da scegliere: non è un appuntamento", _lib, [])
finally:
    invio.esiti_manuali = _vecchi_manuali

print("\n" +("TUTTO OK" if not errori else f"{len(errori)} PROVE FALLITE: {errori}"))
sys.exit(1 if errori else 0)
