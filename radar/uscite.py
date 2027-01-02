"""Le uscite del Radar: email del mattino e web app."""
from __future__ import annotations

import html
import re
import json
import os
import shutil
import smtplib
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

import csv

from . import conti, estrai, invio, motore, posta
from . import strutture as strutture_auto

RADICE = motore.RADICE
FILE_CONTATTI = RADICE / "data" / "contatti.json"
FILE_STRUTTURE = RADICE / "data" / "strutture.csv"
FILE_STRUTTURE_AUTO = RADICE / "data" / "strutture_auto.json"
ROMA = ZoneInfo("Europe/Rome")
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
        "settembre", "ottobre", "novembre", "dicembre"]
ETICHETTE_CONTRATTO = {
    "P.IVA / libera professione": "Libera professione",
    "P.IVA o dipendente": "P.IVA possibile",
    "Collaborazione": "Collaborazione",
    "Concorso / graduatoria": "Concorso",
    "Dipendente a tempo determinato": "Tempo determinato",
    "Dipendente a tempo indeterminato": "Tempo indeterminato",
    "Dipendente": "Dipendente",
}


def _giorno(iso: str | None) -> str:
    if not iso:
        return "n.d."
    a, m, g = iso.split("-")
    return f"{g}/{m}/{a}"


def _breve(testo: str, n: int) -> str:
    """Accorcia a n lettere senza spezzare le parole (26/11: «…libero professionali a infer» nell'email)."""
    if len(testo) <= n:
        return testo
    pezzo = testo[:n]
    if not testo[n].isspace() and " " in pezzo:
        pezzo = pezzo.rsplit(" ", 1)[0]
    return pezzo.rstrip(" ,;:–-…") + "…"


def data_lunga(d: date) -> str:
    return f"{GIORNI[d.weekday()]} {d.day} {MESI[d.month - 1]}"


def appuntamenti_vicini(incontri: list[dict], oggi: date, giorni: int = 7, adesso: datetime | None = None) -> list[dict]:
    """Colloqui e telefonate da oggi ai prossimi `giorni` giorni, uno per struttura e ora, in ordine di data
    (28/11: il colloquio di Cles dell'1/12 era solo nell'app, l'email del mattino non lo diceva).
    Con `adesso` quelli di oggi con l'ora già passata restano fuori (16/12: email delle 17:04 con «oggi alle 11:00»)."""
    fine, visti, vicini = (oggi + timedelta(days=giorni)).isoformat(), set(), []
    ora_adesso = f"{adesso:%H:%M}" if adesso else None
    for inc in sorted(incontri, key=lambda x: (x.get("data") or "", x.get("ora") or "")):
        chiave = (inc.get("nome"), inc.get("data"), inc.get("ora"))
        if not inc.get("data") or not (oggi.isoformat() <= inc["data"] <= fine) or chiave in visti:
            continue
        if ora_adesso and inc["data"] == oggi.isoformat() and inc.get("ora") and inc["ora"] < ora_adesso:
            continue
        visti.add(chiave)
        # 02/01: il tipo si decide qui (anche dalla frase: «incontro» per chiavi e divisa), perché la frase non va all'email.
        vicini.append({**{k: inc.get(k) for k in ("nome", "comune", "luogo", "data", "ora")}, "tipo": invio.cosa_incontro(inc)})
    return vicini


def appuntamenti_a_scelta(resoconto: list[dict], oggi: date, giorni: int = 7, adesso: datetime | None = None) -> list[dict]:
    """02/01 Molino: «per le divise mi trovi sia il 4 che il 5 … verso le 9»: l'appuntamento c'è, il giorno lo sceglie Michael.
    Le date ancora buone (`date_a_scelta` delle righe con `date_tutte_buone`) dei prossimi `giorni` giorni diventano un
    appuntamento solo, col primo giorno e gli altri in `oppure`. Con `adesso` una data di oggi a ora passata resta fuori.
    Le date da scegliere (Michael deve rispondere) non sono appuntamenti: restano nel «Tocca a te»."""
    fine, ora_adesso, vicini = (oggi + timedelta(days=giorni)).isoformat(), f"{adesso:%H:%M}" if adesso else None, []
    for r in resoconto or []:
        if not r.get("date_tutte_buone") or r.get("esito") == "no":
            continue
        buone = [p for p in r.get("date_a_scelta") or [] if oggi.isoformat() <= (p.get("data") or "") <= fine
                 and not (ora_adesso and p["data"] == oggi.isoformat() and p.get("ora") and p["ora"] < ora_adesso)]
        if buone:
            vicini.append({"nome": estrai.nome_da_mostrare(r.get("nome") or ""), "comune": r.get("comune"), "luogo": None,
                           "data": buone[0]["data"], "ora": buone[0].get("ora"), "circa": bool(buone[0].get("circa")),
                           "tipo": r.get("cosa_a_scelta") or "colloquio", "oppure": [p["data"] for p in buone[1:]]})
    return vicini


def turni_vicini(resoconto: list[dict], oggi: date, giorni: int = 7, adesso: datetime | None = None) -> list[dict]:
    """28/12 sera: dal 5/01 Michael lavora (Molino 6/01 SP 16:00–21:10), ma i turni assegnati stavano solo in Agenda e
    Planner: né l'email né Oggi dicevano «domani turno a Molino». Turni assegnati (`turni_date` del resoconto) da oggi ai
    prossimi `giorni` giorni, esclusi i «no»/«più avanti»; con `adesso` quelli di oggi già finiti restano fuori
    (la notte che passa la mezzanotte non è finita)."""
    fine, ora_adesso, vicini = (oggi + timedelta(days=giorni)).isoformat(), f"{adesso:%H:%M}" if adesso else None, []
    for r in resoconto or []:
        if r.get("esito") in ("no", "più avanti"):
            continue
        for t in r.get("turni_date") or []:
            if not (oggi.isoformat() <= (t.get("data") or "") <= fine):
                continue
            dalle, alle = t.get("dalle"), t.get("alle")
            if (ora_adesso and t["data"] == oggi.isoformat() and dalle and alle and alle > dalle and alle <= ora_adesso):
                continue
            vicini.append({"nome": estrai.nome_da_mostrare(r.get("nome") or ""), "comune": r.get("comune"),
                           "data": t["data"], "turno": t.get("turno"), "dalle": dalle, "alle": alle})
        # 29/12 Stella Montis («Partiamo il 08.01»): il primo giorno annunciato senza turni assegnati è un impegno a giorno fisso.
        inizio = r.get("inizio_annunciato")
        if inizio and not r.get("turni_date") and oggi.isoformat() <= inizio <= fine:
            vicini.append({"nome": estrai.nome_da_mostrare(r.get("nome") or ""), "comune": r.get("comune"),
                           "data": inizio, "turno": None, "dalle": None, "alle": None, "inizio": True})
    return sorted(vicini, key=lambda x: (x["data"], x.get("dalle") or ""))


def _riga_turno(t: dict, oggi: date) -> str:
    if t.get("inizio"):
        return (f"{_quando({'data': t['data']}, oggi)} – inizio annunciato: {t.get('nome') or 'n.d.'}"
                + (f" ({t['comune']})" if t.get("comune") else "") + "; orario non scritto, chiedilo se non lo sai")
    orario = f" {t['dalle']}–{t['alle']}" if t.get("dalle") and t.get("alle") else ""
    return f"{_quando({'data': t['data']}, oggi)} – turno {t.get('turno') or ''}{orario}: {t.get('nome') or 'n.d.'}".replace("turno :", "turno:") + (
        f" ({t['comune']})" if t.get("comune") else "")


# 02/12 (Residenza Molino): «La struttura si trova in via Molino 11 a Dro». La via si copia dalla risposta, mai indovinata.
_RE_VIA = re.compile(
    r"\b((?i:via|viale|piazza|piazzale|corso|vicolo|largo|strada|località|loc\.)\s+[A-ZÀ-Ý][\w'’.]*(?:\s+[A-ZÀ-Ýd][\w'’.]*){0,3}"
    r"|[A-ZÄÖÜ][\wäöüß]*(?:straße|strasse|gasse|weg|platz))\s*,?\s*(\d{1,4}(?:/?[a-zA-Z])?)\b")


def luogo_incontro(incontro: dict, comune: str | None, altri_nomi: list[str] | None = None) -> str | None:
    """Via e paese dell'incontro se la risposta li scrive entrambi, altrimenti il solo paese.
    18/12: la visita dal medico competente (Molino) si fa altrove: vale solo il luogo scritto nella risposta."""
    if incontro.get("tipo") == "visita medica":
        return incontro.get("luogo")
    if not comune:
        return None
    frase = incontro.get("frase") or ""
    nomi = [n for n in [comune, *(altri_nomi or [])] if n]
    for m in _RE_VIA.finditer(frase):
        dopo = frase[m.end(): m.end() + 40].lower()
        if any(n.lower() in dopo for n in nomi):
            return f"{m.group(1).strip()} {m.group(2)}, {comune}"
    return comune


def _quando(inc: dict, oggi: date) -> str:
    d = date.fromisoformat(inc["data"])
    giorno = "oggi" if d == oggi else "domani" if (d - oggi).days == 1 else data_lunga(d)
    return giorno + ((" verso le " if inc.get("circa") else " alle ") + inc["ora"] if inc.get("ora") else "")


def _conta(n: int, uno: str, molti: str) -> str:
    return f"{n} {uno if n == 1 else molti}"


def _ruolo(r: dict) -> str:
    """Il titolo senza il nome del datore davanti, che nell'email è già scritto sopra
    (27/11: «APSP Vannetti di Rovereto – APSP Vannetti di Rovereto - Infermiere - Proroga termini»)."""
    titolo, datore = r["titolo"], (r.get("datore") or "").strip()
    if datore and titolo.lower().startswith(datore.lower()):
        resto = re.match(r"\s*[–—:|-]\s*(.+)", titolo[len(datore):], re.S)
        if resto:
            return resto.group(1)[0].upper() + resto.group(1)[1:]
    return titolo


def _scade(iso: str, oggi: date | None, ora: str | None = None) -> str:
    """«scade oggi», «scade domani», altrimenti «scade il 30/11» (come nell'app; 27/11: Vannetti P.IVA scadeva quel giorno).
    23/12: con l'ora del bando («ore 12.00», Lagundo) si aggiunge «alle 12:00»; 23:59 è fine giornata e non si dice."""
    alle = f" alle {ora}" if ora and ora < "23:59" else ""
    if oggi:
        giorni = (date.fromisoformat(iso) - oggi).days
        if giorni == 0:
            return "scade oggi" + alle
        if giorni == 1:
            return "scade domani" + alle
    return f"scade il {_giorno(iso)[:5]}" + alle


def _dettagli(r: dict, oggi: date | None = None) -> str:
    pezzi = [ETICHETTE_CONTRATTO.get(r.get("contratto"), "contratto n.d."),
             r.get("compenso") or "compenso n.d.",
             f"{r['zona']} ({r['minuti']} min)" if r.get("zona")
             else f"provincia di {r['provincia']} (comune n.d.)" if r.get("provincia") else "zona n.d."]
    if r.get("scadenza"):
        pezzi.append(_scade(r["scadenza"], oggi, r.get("scadenza_ora")))
    return ", ".join(pezzi)


def _riga_testo(r: dict, oggi: date | None = None) -> str:
    capo = f"[{r['punteggio']}] {r.get('datore') or r['titolo']}"
    if r.get("datore") and r["titolo"] != r["datore"]:
        capo += f" – {_breve(_ruolo(r), 90)}"
    return "\n   ".join([capo, _dettagli(r, oggi)] + ([r["nota_email"]] if r.get("nota_email") else []) + [r["url"]])


def _sicuro(url: str | None) -> str:
    return html.escape(url, quote=True) if url and url.startswith(("http://", "https://")) else "#"


def _riga_html(r: dict, url_app: str | None, extra: str = "", oggi: date | None = None) -> str:
    nome = html.escape(r.get("datore") or r["titolo"])
    ruolo = html.escape(_breve(_ruolo(r), 120)) if r.get("datore") and r["titolo"] != r["datore"] else ""
    legame = _sicuro(f"{url_app.rstrip('/')}/#o={r['id']}") if url_app else _sicuro(r["url"])
    colore = "#2F47C2" if r.get("piva") else "#5B6873"
    return (
        "<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='margin:0 0 14px'><tr>"
        f"<td width='46' valign='top' style=\"font:700 21px/1.1 'DIN Alternate','Helvetica Neue',Arial,sans-serif;color:{colore};padding-top:1px\">{r['punteggio']}</td>"
        "<td valign='top' style=\"font:15px/1.4 -apple-system,'Segoe UI',Roboto,Arial,sans-serif;color:#18222B\">"
        f"<a href='{legame}' style='color:#18222B;font-weight:600;text-decoration:none'>{nome}</a>"
        + (f"<br><span style='color:#3D4A55'>{ruolo}</span>" if ruolo else "")
        + f"<br><span style='font-size:13px;color:#5B6873'>{html.escape(_dettagli(r, oggi))}</span>"
        + (f"<br><span style='font-size:13px;color:#8A5300'>{html.escape(extra)}</span>" if extra else "")
        + (f"<br><span style='font-size:13px;color:#8A5300'>{html.escape(r['nota_email'])}</span>" if r.get("nota_email") else "")
        + f"<br><a href='{_sicuro(r['url'])}' style='font-size:13px;color:#2F47C2'>"
        + ("Elenco del portale" if r.get("link_elenco") else "Annuncio originale") + "</a>"
        "</td></tr></table>")


def _testo_sovrapposti(x: dict) -> str:
    g = date.fromisoformat(x["data"])
    minuti = x["minuti"]
    quanto = f"{minuti} minuti" if minuti < 60 else (f"{minuti // 60} ore" if minuti // 60 > 1 else "1 ora") + (f" e {minuti % 60} minuti" if minuti % 60 else "")
    turno = lambda t: (f"{t['nome']}, {t['turno']} {t['dalle']}–{t['alle']}"
                       + (f" del {t['data'][8:10]}/{t['data'][5:7]}" if t['data'] != x['data'] else ""))
    return (f"{invio._GIORNI[g.weekday()]} {x['data'][8:10]}/{x['data'][5:7]}: {turno(x['a'])}, e {turno(x['b'])}, "
            f"si sovrappongono di {quanto}. Se non l'hai già sistemato dalla tua casella, avvisa una delle due strutture.")


def sovrapposti_app(resoconto: list[dict], oggi: date) -> list[dict]:
    return [{"data": x["data"], "testo": _testo_sovrapposti(x)} for x in invio.turni_sovrapposti(resoconto, oggi)]


def da_fare_email(resoconto: list[dict], oggi: date | None = None) -> list[dict]:
    """18/12 Campagnola: le strutture che aspettano una risposta di Michael («da fare» nel resoconto dell'app), per l'email.
    27/12: con `oggi`, anche i turni assegnati da due strutture che si sovrappongono (Molino e Vannetti il 17/01)."""
    sovrapposti = [{"nome": "Turni sovrapposti", "prossimo": _testo_sovrapposti(x), "sovrapposti": True}
                   for x in invio.turni_sovrapposti(resoconto, oggi)] if oggi else []
    # 21/12 Città Azzurra: anche un colloquio passato senza esito scritto («Com'è andato?» in app) aspetta Michael.
    return sovrapposti + [{"nome": r.get("nome"), "prossimo": r.get("prossimo"), **({} if r.get("esito") == "da fare" or r.get("attesa_scaduta") or (r.get("documenti") and not r.get("dopo_incontro"))
                  else {"esito_da_scrivere": True})}
            for r in resoconto or []
            if r.get("esito") == "da fare" or (r.get("dopo_incontro") and r.get("esito") != "no")
            # 24/12 Molino: documenti chiesti dalla struttura e non ancora mandati.
            or (r.get("documenti") and r.get("esito") != "no")
            # 25/12 Stella Montis: la convenzione annunciata «entro la prossima settimana» non si vede: va chiesta.
            or r.get("attesa_scaduta")]


def componi_email(report: dict, url_app: str | None) -> tuple[str, str, str]:
    """Ritorna (oggetto, testo semplice, HTML)."""
    giorno = date.fromisoformat(report["data"])
    breve = _giorno(report["data"])[:5]
    nuovi, aggiornati = report["nuovi"], report["aggiornati"]
    nuovi_piva = [r for r in nuovi if r.get("piva")]
    altri_nuovi = [r for r in nuovi if not r.get("piva")]
    n, s, p = len(nuovi), len(report["scadenze7"]), len(report["problemi"])
    stato = f"{_conta(report['attivi'], 'offerta attiva', 'offerte attive')}, {report['fonti_lette']} fonti lette su {report['fonti_totali']}"

    risposte, proposte = report.get("risposte_nuove") or [], report.get("da_contattare") or []
    appuntamenti = report.get("appuntamenti") or []
    da_fare = report.get("da_fare") or []
    tolti = report.get("tolti") or []
    turni = report.get("turni_vicini") or []
    if not (n or s or p or aggiornati or risposte or appuntamenti or da_fare or tolti or turni):
        oggetto = f"Radar {breve}: niente di nuovo"
        riga = f"Niente di nuovo oggi. {stato[0].upper() + stato[1:]}."
        if url_app:
            riga += f" App: {url_app}"
        return oggetto, riga, f"<p style=\"font:15px/1.5 -apple-system,'Segoe UI',Arial,sans-serif;color:#18222B\">{html.escape(riga)}</p>"

    parti = []
    if appuntamenti:
        parti.append(_conta(len(appuntamenti), "appuntamento", "appuntamenti"))
    inizi = [t for t in turni if t.get("inizio")]
    if len(turni) > len(inizi):
        parti.append(_conta(len(turni) - len(inizi), "turno nei prossimi giorni", "turni nei prossimi giorni"))
    if inizi:
        parti.append(_conta(len(inizi), "inizio di collaborazione", "inizi di collaborazione"))
    if risposte:
        parti.append(_conta(len(risposte), "risposta arrivata", "risposte arrivate"))
    da_scrivere = [r for r in da_fare if r.get("esito_da_scrivere")]
    sovrapposti = [r for r in da_fare if r.get("sovrapposti")]
    if sovrapposti:
        parti.append(_conta(len(sovrapposti), "giorno con turni sovrapposti", "giorni con turni sovrapposti"))
    if len(da_fare) > len(da_scrivere) + len(sovrapposti):
        parti.append(_conta(len(da_fare) - len(da_scrivere) - len(sovrapposti), "risposta da dare", "risposte da dare"))
    if da_scrivere:
        parti.append(_conta(len(da_scrivere), "esito da scrivere", "esiti da scrivere"))
    if n:
        parti.append(_conta(n, "novità", "novità") + (f" ({len(nuovi_piva)} in libera professione)" if nuovi_piva else ""))
    if aggiornati:
        parti.append(_conta(len(aggiornati), "annuncio aggiornato", "annunci aggiornati"))
    if s:
        parti.append(_conta(s, "scadenza vicina", "scadenze vicine"))
    if tolti:
        parti.append(_conta(len(tolti), "offerta tolta", "offerte tolte"))
    if p and not parti:
        parti.append(_conta(p, "fonte da controllare", "fonti da controllare"))
    titolo = ", ".join(parti)
    oggetto = f"Radar {breve}: {titolo}"

    sezioni: list[tuple[str, list[dict], bool]] = []
    if nuovi_piva:
        sezioni.append(("Novità in libera professione", nuovi_piva[:10], False))
    if altri_nuovi:
        sezioni.append(("Altre novità", altri_nuovi[:10], False))
    if aggiornati:
        sezioni.append(("Annunci aggiornati", aggiornati[:10], True))
    if report["scadenze7"]:
        sezioni.append(("Scadenze entro 7 giorni", report["scadenze7"], False))
    if report["top5"]:
        sezioni.append(("Le 5 migliori per punteggio", report["top5"], False))

    testo = [titolo[0].upper() + titolo[1:] + ".", stato[0].upper() + stato[1:] + "."]
    if url_app:
        testo.append(f"Apri l'app: {url_app}")
    stile_base = "font-family:-apple-system,'Segoe UI',Roboto,Arial,sans-serif;color:#18222B"
    corpo = [
        f"<p style='margin:0;font-size:13px;color:#5B6873'>Radar infermiere, {html.escape(data_lunga(giorno))}</p>",
        f"<h1 style=\"margin:4px 0 6px;font:700 24px/1.2 'DIN Alternate','Helvetica Neue',Arial,sans-serif;color:#18222B\">{html.escape(titolo[0].upper() + titolo[1:])}</h1>",
        f"<p style='margin:0 0 16px;font-size:14px;color:#5B6873'>{html.escape(stato[0].upper() + stato[1:])}.</p>",
    ]
    if url_app:
        corpo.append(f"<p style='margin:0 0 22px'><a href='{_sicuro(url_app)}' style='display:inline-block;background:#2F47C2;"
                     "color:#ffffff;font-weight:600;font-size:15px;text-decoration:none;padding:11px 20px;border-radius:10px'>Apri l'app</a></p>")
    if appuntamenti:
        testo += ["", "APPUNTAMENTI DEI PROSSIMI GIORNI"]
        corpo.append("<h2 style='margin:22px 0 12px;padding-top:14px;border-top:1px solid #DCE2E7;font-size:16px;font-weight:700'>Appuntamenti dei prossimi giorni</h2>")
        for inc in appuntamenti:
            cosa = invio.cosa_incontro(inc)
            if inc.get("oppure"):  # 02/01 Molino: giorni a scelta, tutti buoni
                cosa += " (oppure " + ", ".join(data_lunga(date.fromisoformat(d)) for d in inc["oppure"]) + ")"
            # 01/12: senza il paese l'email non diceva dove andare (Cles).
            dove = inc.get("luogo") or inc.get("comune")  # 02/12: la via, se la risposta la scrive (Molino)
            chi = (inc.get("nome") or "n.d.") + (f" ({dove})" if dove else "")
            testo.append(f"- {_quando(inc, giorno)} – {cosa}: {chi}")
            corpo.append(f"<p style='margin:0 0 8px;font-size:14px'><b>{html.escape(_quando(inc, giorno))}</b> – "
                         f"{cosa}: {html.escape(chi)}</p>")
    if turni:
        # 28/12 sera: i turni assegnati dei prossimi 7 giorni (dal 6/01 Molino), come gli appuntamenti.
        testo += ["", "TURNI DEI PROSSIMI GIORNI"] + ["- " + _riga_turno(t, giorno) for t in turni]
        corpo.append("<h2 style='margin:22px 0 12px;padding-top:14px;border-top:1px solid #DCE2E7;font-size:16px;font-weight:700'>Turni dei prossimi giorni</h2>")
        for t in turni:
            quando, resto = _riga_turno(t, giorno).split(" – ", 1)
            corpo.append(f"<p style='margin:0 0 8px;font-size:14px'><b>{html.escape(quando)}</b> – {html.escape(resto)}</p>")
    if da_fare:
        testo += ["", "TOCCA A TE"]
        corpo.append("<h2 style='margin:22px 0 12px;padding-top:14px;border-top:1px solid #DCE2E7;font-size:16px;font-weight:700'>Tocca a te</h2>")
        for r in da_fare:
            passo = r.get("prossimo") or "apri la scheda nell'app"
            testo.append(f"- {r.get('nome') or 'n.d.'}: {passo}")
            corpo.append(f"<p style='margin:0 0 10px;font-size:14px'><b>{html.escape(r.get('nome') or 'n.d.')}</b><br>"
                         f"<span style='color:#5B6873'>{html.escape(passo)}</span></p>")
    if risposte:
        testo += ["", "RISPOSTE ARRIVATE"]
        corpo.append("<h2 style='margin:22px 0 12px;padding-top:14px;border-top:1px solid #DCE2E7;font-size:16px;font-weight:700'>Risposte arrivate</h2>")
        for r in risposte:
            fatti = [x for x in [r.get("compenso"), r.get("turni"),
                                 ("incontro proposto il " + _giorno(r["incontro"]["data"]) + (" alle " + r["incontro"]["ora"] if r["incontro"].get("ora") else "")) if r.get("incontro") else None] if x]
            riga = f"{r.get('nome') or r.get('da')}: " + (", ".join(fatti) if fatti else "leggi la risposta nell'app")
            testo.append("- " + riga)
            corpo.append(f"<p style='margin:0 0 10px;font-size:14px'><b>{html.escape(r.get('nome') or r.get('da') or '')}</b><br>"
                         f"<span style='color:#5B6873'>{html.escape(', '.join(fatti) if fatti else 'Leggi la risposta nella scheda dell’app')}</span></p>")
        nota_allegati = "In allegato: il foglio Excel costi-benefici." + (" Gli appuntamenti li segna la Sentinella nel calendario di lavoro: non aggiungerli a mano." if any(r.get("incontro") for r in risposte) else "")
        testo.append(nota_allegati)
        corpo.append(f"<p style='margin:0 0 6px;font-size:13px;color:#5B6873'>{nota_allegati}</p>")
    inviate_oggi = report.get("lettere_inviate") or []
    if inviate_oggi:
        riga_l = f"Lettere di primo contatto inviate stamattina: {len(inviate_oggi)} ({', '.join(inviate_oggi[:6])}{'…' if len(inviate_oggi) > 6 else ''})."
        testo += ["", riga_l]
        corpo.append(f"<p style='margin:18px 0 6px;font-size:14px;color:#5B6873'>{html.escape(riga_l)}</p>")
    if proposte:
        riga = f"Da contattare oggi: {_conta(len(proposte), 'email pronta', 'email pronte')} nell'app (le invii tu con un tocco)."
        testo += ["", riga] + [f"- {r.get('datore') or r['titolo']}" for r in proposte]
        corpo.append(f"<h2 style='margin:22px 0 8px;padding-top:14px;border-top:1px solid #DCE2E7;font-size:16px;font-weight:700'>Da contattare oggi</h2>"
                     f"<p style='margin:0 0 8px;font-size:14px;color:#5B6873'>{html.escape(riga)}</p>"
                     + "".join(f"<p style='margin:0 0 4px;font-size:14px'>{html.escape(r.get('datore') or r['titolo'])}</p>" for r in proposte))
    for nome, righe, con_cambi in sezioni:
        testo += ["", nome.upper()]
        corpo.append(f"<h2 style='margin:22px 0 12px;padding-top:14px;border-top:1px solid #DCE2E7;font-size:16px;font-weight:700'>{html.escape(nome)}</h2>")
        for r in righe:
            extra = ("Cambiato: " + "; ".join(r.get("cambi") or [])) if con_cambi and r.get("cambi") else ""
            testo.append("- " + _riga_testo(r, giorno) + (f"\n   {extra}" if extra else ""))
            corpo.append(_riga_html(r, url_app, extra, giorno))
    if tolti:
        # 28/12: le offerte a mano mai ricontrollate escono dopo 45 giorni; senza questa riga gli attivi calavano senza motivo.
        piva_t = sum(1 for r in tolti if r.get("piva"))
        spiega = (f"Tolte oggi perché inserite a mano e mai ricontrollate da 45 giorni"
                  + (f" ({piva_t} in libera professione)" if piva_t else "")
                  + ". Se una è ancora aperta, segnalala di nuovo e torna nel Radar.")
        testo += ["", "OFFERTE TOLTE", spiega] + [
            f"- {r.get('datore') or r['titolo']}" + (f" ({r['zona']})" if r.get("zona") else "") + f": {r['titolo']}" for r in tolti]
        corpo.append("<h2 style='margin:22px 0 8px;padding-top:14px;border-top:1px solid #DCE2E7;font-size:16px;font-weight:700'>Offerte tolte</h2>"
                     f"<p style='margin:0 0 8px;font-size:13px;color:#5B6873'>{html.escape(spiega)}</p>"
                     + "".join(f"<p style='margin:0 0 4px;font-size:14px'><b>{html.escape(r.get('datore') or r['titolo'])}</b>"
                               + (f" ({html.escape(r['zona'])})" if r.get("zona") else "")
                               + f"<br><span style='font-size:13px;color:#5B6873'>{html.escape(r['titolo'])}</span></p>" for r in tolti))
    if report["problemi"]:
        testo += ["", "FONTI DA CONTROLLARE"] + [f"- {x}" for x in report["problemi"]]
        corpo.append("<h2 style='margin:22px 0 10px;padding-top:14px;border-top:1px solid #DCE2E7;font-size:16px;font-weight:700'>Fonti da controllare</h2>")
        corpo += [f"<p style='margin:0 0 8px;font-size:13px;color:#8A5300'>{html.escape(x)}</p>" for x in report["problemi"]]
    nota = "I dati sono estratti in automatico: apri sempre l'annuncio prima di muoverti."
    testo += ["", nota]
    corpo.append(f"<p style='margin:22px 0 0;font-size:12px;color:#7A8791'>{nota}</p>")
    pagina = f"<div style=\"max-width:560px;margin:0 auto;padding:8px 4px;{stile_base}\">" + "".join(corpo) + "</div>"
    return oggetto, "\n".join(testo), pagina


def invia_email(oggetto: str, testo: str, pagina: str, registra=print, allegati: list[Path] | None = None) -> bool:
    """Invia con Gmail. Servono i segreti GMAIL_USER e GMAIL_APP_PASSWORD (EMAIL_TO è facoltativo)."""
    utente = os.environ.get("GMAIL_USER", "").strip()
    chiave = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    destinatario = os.environ.get("EMAIL_TO", "").strip() or utente
    if not utente or not chiave:
        registra("Email non inviata: mancano i segreti GMAIL_USER e GMAIL_APP_PASSWORD.")
        return False
    msg = EmailMessage()
    msg["Subject"] = oggetto
    msg["From"] = f"Radar Infermiere <{utente}>"
    msg["To"] = destinatario
    msg.set_content(testo)
    msg.add_alternative(pagina, subtype="html")
    for file in allegati or []:
        tipo = ("text", "calendar") if file.suffix == ".ics" else ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        msg.add_attachment(file.read_bytes(), maintype=tipo[0], subtype=tipo[1], filename=file.name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
        smtp.login(utente, chiave)
        smtp.send_message(msg)
    registra(f"Email inviata: {oggetto}")
    return True


# --------------------------------------------------------------------------
# Calendario (.ics) per le scadenze
# --------------------------------------------------------------------------

def _ics_testo(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _ics_piega(riga: str) -> str:
    """Le righe .ics non devono superare 75 byte: quelle lunghe si spezzano con uno spazio iniziale."""
    pezzi, corrente = [], ""
    for carattere in riga:
        if len((corrente + carattere).encode("utf-8")) > 73:
            pezzi.append(corrente)
            corrente = " " + carattere
        else:
            corrente += carattere
    pezzi.append(corrente)
    return "\r\n".join(pezzi)


def evento_ics(a: dict, adesso: datetime) -> str:
    giorno = date.fromisoformat(a["scadenza"])
    nome = a.get("datore") or a["titolo"]
    descrizione = "\n".join(x for x in [a["titolo"], a.get("contratto"), a["url"]] if x)
    righe = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Radar Infermiere//IT", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{a['id']}@radar-infermiere",
        f"DTSTAMP:{adesso.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}",
        f"DTSTART;VALUE=DATE:{giorno:%Y%m%d}",
        f"DTEND;VALUE=DATE:{giorno + timedelta(days=1):%Y%m%d}",
        f"SUMMARY:{_ics_testo('Scadenza: ' + nome)}",
        f"DESCRIPTION:{_ics_testo(descrizione)}",
        f"URL:{a['url']}",
        "BEGIN:VALARM", "TRIGGER:-P2D", "ACTION:DISPLAY", "DESCRIPTION:Scadenza tra 2 giorni", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(_ics_piega(r) for r in righe) + "\r\n"


def incontro_ics(nome: str, incontro: dict, uid: str, adesso: datetime, luogo: str | None = None) -> str:
    tel = incontro.get("tipo") == "telefonata"
    visita = incontro.get("tipo") == "visita medica"
    giorno = date.fromisoformat(incontro["data"])
    if incontro.get("ora"):
        h, m = (int(x) for x in incontro["ora"].split(":"))
        inizio = datetime(giorno.year, giorno.month, giorno.day, h, m)
        quando = [f"DTSTART;TZID=Europe/Rome:{inizio:%Y%m%dT%H%M%S}", f"DTEND;TZID=Europe/Rome:{inizio + timedelta(hours=1):%Y%m%dT%H%M%S}"]
    else:
        quando = [f"DTSTART;VALUE=DATE:{giorno:%Y%m%d}", f"DTEND;VALUE=DATE:{giorno + timedelta(days=1):%Y%m%d}"]
    righe = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Radar Infermiere//IT", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "BEGIN:VEVENT", f"UID:incontro-{uid}@radar-infermiere", f"DTSTAMP:{adesso.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}",
             *quando, f"SUMMARY:{_ics_testo(('Telefonata: ' if tel else 'Visita medica: ' if visita else 'Incontro: ') + nome)}",
             f"DESCRIPTION:{_ics_testo('Dalla risposta: ' + (incontro.get('frase') or '') + ' (data letta in automatico: controllala)')}",
             *([f"LOCATION:{_ics_testo(luogo)}"] if luogo and not tel else []),
             "BEGIN:VALARM", "TRIGGER:-PT15M" if tel else "TRIGGER:-P1D", "ACTION:DISPLAY",
             "DESCRIPTION:Telefonata tra 15 minuti" if tel else "DESCRIPTION:Visita medica domani" if visita else "DESCRIPTION:Incontro domani", "END:VALARM",
             "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_ics_piega(r) for r in righe) + "\r\n"


# --------------------------------------------------------------------------
# Contatti: strutture sempreverdi, proposte del giorno, risposte
# --------------------------------------------------------------------------

def _comune(nome: str | None, comuni: list[dict]) -> dict | None:
    """Il comune della struttura, anche se scritto con un altro nome (13/12: l'IPA dice «Ultimo», la tabella «Val d'Ultimo»)."""
    nome = (nome or "").strip().lower()
    if not nome:
        return None
    return (next((c for c in comuni if c["nome"].lower() == nome), None)
            or next((c for c in comuni if any(n.lower() == nome for n in c.get("nomi") or [])), None))


def leggi_strutture(comuni: list[dict]) -> list[dict]:
    if not FILE_STRUTTURE.exists():
        return []
    strutture = []
    with FILE_STRUTTURE.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if not (r.get("nome") or "").strip():
                continue
            sid = estrai.id_annuncio("struttura:" + r["nome"].strip())
            c = _comune(r.get("comune"), comuni)
            strutture.append({"id": sid, "chiave": "s:" + sid, "rif": posta.rif(sid),
                              **{k: (r.get(k) or "").strip() or None for k in ("nome", "tipo", "comune", "email", "pec", "sito", "note")},
                              "provincia": (r.get("provincia") or "").strip() or (c.get("provincia") if c else None),
                              "km": c["km"] if c else None, "minuti": c["minuti"] if c else None})
    # Si aggiungono le strutture trovate in automatico (IPA e siti), senza doppioni di quelle scritte a mano.
    viste = set()
    for s in strutture:
        viste |= strutture_auto.chiavi(s)
    for r in motore.leggi_json(FILE_STRUTTURE_AUTO, {}).get("strutture", []):
        if strutture_auto.chiavi(r) & viste:
            # Già scritta a mano: si completano solo i contatti mancanti.
            for s in strutture:
                if strutture_auto.chiavi(s) & strutture_auto.chiavi(r):
                    for campo in ("email", "pec", "sito"):
                        s[campo] = s.get(campo) or r.get(campo)
                    break
            continue
        viste |= strutture_auto.chiavi(r)
        sid = estrai.id_annuncio("struttura:" + r["nome"])
        c = _comune(r.get("comune"), comuni)
        strutture.append({"id": sid, "chiave": "s:" + sid, "rif": posta.rif(sid),
                          **{k: r.get(k) for k in ("nome", "tipo", "comune", "email", "pec", "sito")},
                          "provincia": r.get("provincia") or (c.get("provincia") if c else None),
                          "note": "Dati dall'Indice della Pubblica Amministrazione" + (" e dal sito dell'ente" if r.get("email") and r.get("sito_controllato") else ""),
                          "km": c["km"] if c else None, "minuti": c["minuti"] if c else None})
    return sorted(strutture, key=lambda x: (x["minuti"] is None, x["minuti"] or 0, x["nome"]))


def chiavi_rif(memoria: dict, strutture: list[dict]) -> dict[str, str]:
    chiavi = {posta.rif(i).lower().replace("r-", "R-"): i for i in memoria}
    chiavi.update({s["rif"]: s["chiave"] for s in strutture})
    return chiavi


def scegli_da_contattare(memoria: dict, contatti: dict, cfg: dict, oggi: date, esiti: dict | None = None) -> list[dict]:
    """Le offerte migliori a cui non si è ancora scritto. Mai due volte la stessa offerta o lo stesso indirizzo."""
    regole = cfg.get("contatti") or {}
    # 14/12: mai proporre di scrivere per un'offerta di una struttura a cui Michael ha detto no.
    no = motore.annunci_con_no(memoria, invio.esiti_manuali() if esiti is None else esiti)
    gia_scritti = {x for c in contatti.values() if c.get("inviata_il") for x in c.get("a", [])}
    # Strutture a cui Michael scrive da sé (config: invio.escludi), come la Vannetti per il suo avviso.
    escluse = [x.lower() for x in ((cfg.get("invio") or {}).get("escludi") or []) if x]
    scelte, indirizzi = [], set()
    for a in sorted(memoria.values(), key=lambda a: -a.get("punteggio", 0)):
        # Solo un'email ordinaria: la PEC di un annuncio è il canale delle domande (ASUIT SLP 17/26, 30/11), non delle informazioni.
        indirizzo = (a.get("email") or "").lower()
        if not indirizzo or indirizzo in gia_scritti or indirizzo in indirizzi or contatti.get(a["id"], {}).get("inviata_il"):
            continue
        if not motore.aperto(a, oggi, cfg) or motore.sparito(a, oggi) or a["id"] in no:
            continue
        if any(x in f"{a.get('datore') or ''} {a.get('titolo') or ''}".lower() for x in escluse):
            continue
        if regole.get("solo_libera_professione", True) and not motore.e_piva(a):
            continue  # si chiedono informazioni solo per le offerte in libera professione
        indirizzi.add(indirizzo)
        scelte.append(a)
        if len(scelte) >= int(regole.get("al_giorno", 5)):
            break
    return scelte


def aggiorna_posta(cfg: dict, oggi: date, registra=print) -> tuple[list[dict], dict]:
    """Legge posta inviata e risposte. Ritorna (risposte nuove con il nome, avvisi dei portali)."""
    if not (cfg.get("posta") or {}).get("leggi", True) or not posta.conti_di_posta():
        return [], {}
    comuni = estrai.carica_comuni(RADICE / "data" / "comuni.csv")
    memoria = motore.leggi_json(motore.FILE_ANNUNCI, {})
    strutture = leggi_strutture(comuni)
    contatti = motore.leggi_json(FILE_CONTATTI, {})
    note = []

    stampa = registra

    def annota(riga):
        note.append(riga)
        stampa(riga)
    registra = annota
    nuove = posta.aggiorna_contatti(contatti, chiavi_rif(memoria, strutture), oggi, registra)
    motore.scrivi_json(FILE_CONTATTI, contatti)
    nomi = {s["chiave"]: estrai.nome_da_mostrare(s["nome"]) for s in strutture}
    for r in nuove:
        a = memoria.get(r["chiave"])
        r["nome"] = (a.get("datore") or a.get("titolo")) if a else nomi.get(r["chiave"], r["da"])
    registra(f"• Posta: {sum(1 for c in contatti.values() if c.get('inviata_il'))} contatti inviati, {len(nuove)} risposte nuove")
    avvisi = posta.avvisi_portali(cfg, oggi, registra)
    for nome, candidati in avvisi.items():
        registra(f"• Avvisi di {nome}: {len(candidati)} annunci per infermieri nelle email degli ultimi giorni")
    motore.scrivi_json(RADICE / "data" / "posta_stato.json", {"data": oggi.isoformat(), "note": note,
                                                             "avvisi": posta.DIAGNOSTICA_AVVISI})
    return nuove, avvisi


def _contatto_per_app(c: dict | None) -> dict | None:
    if not c or not c.get("inviata_il"):
        return None
    return {"inviata_il": c["inviata_il"], "via": c.get("via"),
            "risposte": [{k: r.get(k) for k in ("data", "da", "oggetto", "compenso", "turni", "incontro")} | {"testo": (r.get("testo") or "")[:1500]}
                         for r in c.get("risposte", [])]}


# --------------------------------------------------------------------------
# Web app
# --------------------------------------------------------------------------

CAMPI_APP = ["id", "url", "titolo", "datore", "contratto", "compenso", "euro_ora", "turni", "zona", "km",
             "minuti", "scadenza", "pubblicato", "fonte", "affidabilita", "punteggio", "dettaglio_punteggio",
             "avvisi", "estratto", "primo_visto", "ultimo_visto", "novita", "data_novita", "cambi",
             "sparito_dal", "origine", "nota_manuale", "struttura", "email", "pec", "in_tedesco", "scadenza_frase", "scadenza_ora", "pdf_letti"]


def costruisci_sito(cfg: dict, oggi: date, destinazione: Path | None = None) -> Path:
    dest = destinazione or RADICE / "dist"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(RADICE / "webapp", dest)
    adesso = datetime.now(ROMA)

    memoria = motore.leggi_json(motore.FILE_ANNUNCI, {})
    comuni_tutti = estrai.carica_comuni(RADICE / "data" / "comuni.csv")
    contatti = motore.leggi_json(FILE_CONTATTI, {})
    strutture = leggi_strutture(comuni_tutti)
    parametri = conti.parametri(cfg)
    proposte = {a["id"] for a in scegli_da_contattare(memoria, contatti, cfg, oggi)}
    esiti = invio.esiti_manuali()
    con_no = motore.annunci_con_no(memoria, esiti)
    incontri = []
    altri_nomi = {c["nome"]: c.get("nomi") or [] for c in comuni_tutti}  # Laion/Lajen: la risposta può usare il nome tedesco
    offerte = []
    (dest / "ics").mkdir(exist_ok=True)
    for a in memoria.values():
        if not motore.visibile(a, cfg):
            continue
        # Le scadenze passate da tempo non servono più: restano in memoria ma non nell'app.
        if a.get("scadenza") and (oggi - date.fromisoformat(a["scadenza"])).days > int(cfg.get("giorni_scaduti_visibili", 60)):
            continue
        o = {k: a.get(k) for k in CAMPI_APP}
        o["provincia"] = motore.provincia_senza_comune(a)
        if a.get("sparito_dal") and not motore.sparito(a, oggi):
            # Tolto dalla bacheca prima della scadenza del bando (Lajen, VdS, 02/12): resta aperto, l'app lo dice.
            o["fuori_elenco_dal"], o["sparito_dal"] = a["sparito_dal"], None
        o["datato"] = motore.e_datato(a, oggi, cfg)
        o["scaduto"] = motore.e_scaduto(a, oggi, adesso) or o["datato"]
        o["dipendente"] = motore.e_dipendente(a)
        o["piva"] = motore.e_piva(a)
        o["etichetta"] = ETICHETTE_CONTRATTO.get(a.get("contratto"))
        o["calendario"] = bool(a.get("scadenza")) and not o["scaduto"]
        if o["calendario"]:
            (dest / "ics" / f"{a['id']}.ics").write_text(evento_ics(a, adesso), encoding="utf-8", newline="")
        o["rif"] = posta.rif(a["id"])
        o["contatto"] = _contatto_per_app(contatti.get(a["id"]))
        o["da_contattare"] = a["id"] in proposte
        if a["id"] in con_no:
            # 14/12: Cerba (no dell'08/12) restava tra le «più adatte»: l'app la toglie e lo dice nella scheda.
            st = con_no[a["id"]]
            nome = next((x["nome"] for x in strutture if x["chiave"] == st["chiave"]), None)
            o["struttura_no"] = {"data": st["data"], "nome": estrai.nome_da_mostrare(nome) if nome else None}
        o["conti"] = conti.conto_offerta(a, parametri) if (o["piva"] or o["contatto"]) else None
        risposte = (contatti.get(a["id"]) or {}).get("risposte", [])
        tariffa = next((r["euro_ora"] for r in reversed(risposte) if r.get("euro_ora")), None)
        if tariffa and not a.get("euro_ora"):
            o["conti"] = conti.conto_offerta({**a, "euro_ora": tariffa}, parametri)
        if o["conti"] and not o["scaduto"]:
            try:
                conti.scrivi_excel({**a, "euro_ora": a.get("euro_ora") or tariffa}, parametri, dest / "report" / f"{a['id']}.xlsx", risposte)
                o["excel"] = f"report/{a['id']}.xlsx"
            except Exception as e:  # il foglio non deve bloccare l'app
                print(f"⚠ Excel non creato per {a['id']}: {type(e).__name__}: {e}")
        for r in risposte:
            if r.get("incontro") and r["incontro"]["data"] >= oggi.isoformat():
                nome = a.get("datore") or a["titolo"]
                luogo = luogo_incontro(r["incontro"], a.get("zona"), altri_nomi.get(a.get("zona")))
                (dest / "ics" / f"incontro-{a['id']}.ics").write_text(incontro_ics(nome, r["incontro"], a["id"], adesso, luogo),
                                                                       encoding="utf-8", newline="")
                incontri.append({"id": a["id"], "nome": nome, "comune": a.get("zona"), "luogo": luogo, **r["incontro"],
                                 "ics": f"ics/incontro-{a['id']}.ics"})
        offerte.append(o)
    offerte.sort(key=lambda o: -o["punteggio"])
    for s in strutture:
        c = contatti.get(s["chiave"])
        s["contatto"] = _contatto_per_app(c)
        fissati = invio.incontri_struttura((c or {}).get("risposte", []), invio.esiti_manuali().get(s["chiave"]) or {})
        for inc in fissati:
            r = {"incontro": inc}
            if r.get("incontro") and r["incontro"]["data"] >= oggi.isoformat():
                luogo = luogo_incontro(r["incontro"], s.get("comune"), altri_nomi.get(s.get("comune")))
                (dest / "ics" / f"incontro-{s['id']}.ics").write_text(incontro_ics(estrai.nome_da_mostrare(s["nome"]), r["incontro"], s["id"], adesso, luogo),
                                                                       encoding="utf-8", newline="")
                incontri.append({"id": None, "nome": s["nome"], "comune": s.get("comune"), "luogo": luogo, **r["incontro"],
                                 "ics": f"ics/incontro-{s['id']}.ics"})

    report = []
    for f in sorted(motore.CARTELLA_REPORT.glob("*.json"), reverse=True)[:60]:
        report.append(json.loads(f.read_text(encoding="utf-8")))

    comuni = [{k: c[k] for k in ("nome", "km", "minuti", "lat", "lon")}
              for c in estrai.carica_comuni(RADICE / "data" / "comuni.csv")]
    # Lettere di primo contatto (coda e data prevista) e resoconto delle risposte.
    regole_invio = cfg.get("invio") or {}
    attivo, al_giorno = bool(regole_invio.get("attivo")), int(regole_invio.get("al_giorno", 12))
    in_coda = invio.coda(strutture, memoria, contatti, cfg, oggi)
    lettere_app = [{**{k: v[k] for k in ("chiave", "nome", "a", "via_pec", "minuti", "origine", "oggetto", "testo")},
                    "prevista": invio.data_prevista(n, oggi, al_giorno, attivo)} for n, v in enumerate(in_coda)]
    for s in strutture:
        lettera_s = next((v for v in in_coda if v["chiave"] == s["chiave"]), None)
        if lettera_s:
            s["lettera"] = {"oggetto": lettera_s["oggetto"], "testo": lettera_s["testo"]}
    righe_resoconto = invio.resoconto(strutture, memoria, contatti, cfg, oggi,
                                      ora=f"{adesso:%H:%M}" if adesso.date() == oggi else None)
    if righe_resoconto:
        invio.scrivi_resoconto_excel(righe_resoconto, dest / "report" / "resoconto-contatti.xlsx")
    fuori = invio.fuori_selezione(strutture, memoria, contatti, cfg, oggi)
    invio_info = {"attivo": attivo, "al_giorno": al_giorno, "in_coda": len(in_coda),
                  "fuori_selezione": len(fuori),
                  "fuori_prima": {"nome": estrai.nome_da_mostrare(fuori[0]["nome"]), "minuti": fuori[0].get("minuti")} if fuori else None,
                  "inviate": sum(1 for c in contatti.values() if c.get("inviata_il")),
                  "excel": "report/resoconto-contatti.xlsx" if righe_resoconto else None}
    dati = {"generato": adesso.strftime("%d/%m/%Y %H:%M"), "ora": adesso.strftime("%H:%M"),
            "oggi": oggi.isoformat(), "oggi_lungo": data_lunga(oggi),
            "casa": cfg.get("profilo", {}).get("casa", "Mezzolombardo"),
            "mio_telefono": str(cfg.get("profilo", {}).get("telefono") or ""),
            # Fino a questo giorno Michael è dipendente: l'Agenda non propone giorni da offrire prima (04/12).
            "dipendente_fino_al": str(cfg.get("profilo", {}).get("dipendente_fino_al") or ""),
            # Disponibilità detta alle strutture (09/12: «dal 5/1/2027»): l'Agenda non offre giorni prima.
            "disponibile_dal": str(cfg.get("profilo", {}).get("disponibile_dal") or ""),
            "email_contatto": cfg.get("email_contatto") or {},
            # 14/12: giorno dell'ultima lettura della posta. Se GitHub non fa partire i giri pianificati, l'app lo dice.
            "posta_letta": motore.leggi_json(RADICE / "data" / "posta_stato.json", {}).get("data") or None,
            "offerte": offerte, "report": report, "comuni": comuni,
            # Nomi da mostrare leggibili (03/12: «SUOR FILIPPINA», «Male'»); le chiavi restano quelle di sempre.
            # 15/12: una struttura scritta a più indirizzi (Anaunia) è una scheda sola, come nel resoconto.
            "strutture": [{**s, "nome": estrai.nome_da_mostrare(s["nome"])} for s in invio.strutture_unite(strutture, righe_resoconto)],
            "incontri": sorted(({**i, "nome": estrai.nome_da_mostrare(i["nome"]), "tipo": invio.cosa_incontro(i)} for i in incontri),
                               key=lambda x: x["data"]),
            "lettere": [{**v, "nome": estrai.nome_da_mostrare(v["nome"])} for v in lettere_app], "resoconto": righe_resoconto, "invio": invio_info,
            # 28/12: la sovrapposizione del 17/01 (Molino notte, Vannetti secondo) era in «Tocca a te» dell'email ma in app
            # solo nel Planner: Oggi → «Da fare» la prende da qui, con lo stesso testo e la stessa regola dell'email.
            "sovrapposti": sovrapposti_app(righe_resoconto, oggi),
            # 28/12 sera: i turni assegnati dei prossimi 7 giorni anche in Oggi → «Da fare», come nell'email.
            "turni_vicini": turni_vicini(righe_resoconto, oggi),
            "conti": {**parametri, "quota_netta": round(conti.quota_netta(parametri), 5)}}
    (dest / "dati.json").write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")

    # Ogni pubblicazione ha una versione nuova: così il telefono scarica i file aggiornati.
    sw = dest / "sw.js"
    sw.write_text(sw.read_text(encoding="utf-8").replace("__VERSIONE__", adesso.strftime("%Y%m%d%H%M")),
                  encoding="utf-8")
    return dest

FILE_ALLARMI = motore.RADICE / "data" / "allarmi_inviati.json"


def trova_allarmi(memoria: dict, cfg: dict, gia: dict | None = None) -> list[dict]:
    """Annunci che fanno scattare un allarme di config.yaml («allarmi»): tutte le parole di un gruppo
    («tutte») e almeno una di «parole» nel titolo/datore/link, solo dai siti in «siti» se indicati.
    Ogni annuncio fa scattare lo stesso allarme una volta sola (registro in data/allarmi_inviati.json)."""
    gia = gia or {}
    trovati = []
    for al in cfg.get("allarmi") or []:
        parole = [x.lower() for x in al.get("parole") or []]
        siti = [x.lower() for x in al.get("siti") or []]
        segnalati = set(gia.get(al["nome"]) or [])
        for aid, a in memoria.items():
            if motore.sparito(a, date.today()) or a.get("doppione_di"):
                continue  # una copia dello stesso bando su un altro sito non fa un secondo allarme
            if a.get("scadenza") and str(a["scadenza"]) < date.today().isoformat():
                continue  # bando già scaduto: nessun allarme
            if motore.e_datato(a, date.today(), cfg):
                continue  # pagina vecchia senza scadenza (es. OPI di gennaio sul bando passato)
            copie = {k for k, b in memoria.items() if b.get("doppione_di") == aid}
            if copie & segnalati:
                continue  # lo stesso bando è già stato segnalato quando si vedeva l'altra copia
            testo = " ".join(str(a.get(k) or "") for k in ("titolo", "datore", "url", "testo")).lower()
            url = str(a.get("url") or "").lower()
            if siti and not any(s in url for s in siti):
                continue
            if not any(w in testo for w in parole):
                continue
            if aid in segnalati:
                continue
            trovati.append({"allarme": al["nome"], "id": aid, "titolo": a.get("titolo"), "url": a.get("url"),
                            "scadenza": a.get("scadenza"), "nota": al.get("nota", "")})
    return trovati


def componi_allarme(trovati: list[dict]) -> tuple[str, str, str]:
    nomi = sorted({t["allarme"] for t in trovati})
    oggetto = "⚠️ ALLARME Radar: " + ", ".join(nomi)
    righe = []
    for t in trovati:
        righe.append(f"{t['titolo']}\n{t['url']}" + (f"\nScadenza: {_giorno(t['scadenza'])}" if t.get("scadenza") else ""))
    note = sorted({t["nota"] for t in trovati if t.get("nota")})
    testo = "È uscito un bando che stavi aspettando.\n\n" + "\n\n".join(righe) + ("\n\n" + "\n".join(note) if note else "")
    pagina = ("<div style=\"font:15px/1.5 -apple-system,'Segoe UI',Arial,sans-serif;color:#18222B\">"
              "<p style='font-size:18px;color:#B3261E'><b>⚠️ È uscito un bando che stavi aspettando</b></p>"
              + "".join(f"<p><b>{html.escape(t['titolo'] or '')}</b><br><a href='{_sicuro(t['url'] or '')}'>Apri il bando</a>"
                        + (f"<br>Scadenza: {html.escape(_giorno(t['scadenza']))}" if t.get('scadenza') else "") + "</p>" for t in trovati)
              + "".join(f"<p style='color:#5B6770'>{html.escape(n)}</p>" for n in note) + "</div>")
    return oggetto, testo, pagina
