"""Lettura della posta (solo lo stretto necessario).

1. Nella posta inviata cerca le email di primo contatto partite dall'app: hanno nell'oggetto un codice «Rif. R-…».
2. Nella posta in arrivo cerca SOLO le risposte degli indirizzi contattati (o con quel codice nell'oggetto).
3. Legge gli avvisi di lavoro che i portali (Indeed, LinkedIn…) mandano per email, se in config sono indicati.

Serve la stessa password per le app di Gmail già usata per inviare il report. La PEC è facoltativa
(segreti PEC_USER, PEC_PASSWORD, PEC_IMAP_HOST).
"""
from __future__ import annotations

import email
import imaplib
import os
import re
from datetime import date, datetime, timedelta
from email.header import decode_header, make_header
from email.utils import getaddresses, parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlparse

from bs4 import BeautifulSoup

from . import estrai

DIAGNOSTICA_AVVISI: dict[str, dict] = {}   # per la messa a punto: email lette, link scartati, esempi
RE_RIF = re.compile(r"R-([0-9a-f]{6,12})", re.I)
_MESI_IMAP = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_POSTA_COMUNE = ("gmail.com", "googlemail.com", "libero.it", "hotmail.", "outlook.", "yahoo.", "icloud.com", "live.",
                 "virgilio.it", "alice.it", "tiscali.it", "pec.it", "legalmail.it", "postecert.it", "arubapec.it")
RE_INCONTRO = re.compile(r"colloqui\w*|incontr\w+|appuntament\w*|vederci|conoscerci|conoscerla|venire\s+(?:a\s+trovarci|in\s+struttura)|"
                         r"gespr[äa]ch\w*|termin\b|vorstellung\w*|kennenlernen|treffen", re.I)
# 27/11 Residenza Molino: «La contatto oggi in giornata!», «Ottimo, la chiamo alle 15!» è una telefonata fissata.
RE_TELEFONATA = re.compile(r"\b(?:la|le|lo|ti|vi)\s+(?:ri)?(?:chiam|contatt|telefon)\w*|\bci\s+sentiamo\b|\bsentirci\b|"
                           r"\btelefonat\w*|\bchiamata\b|\banrufen\b|\btelefonisch\w*", re.I)
_GIORNI_SETT = ["luned", "marted", "mercoled", "gioved", "venerd", "sabat", "domenic"]
# 30/11 sera: le strutture dell'Alto Adige possono rispondere in tedesco («passt, Donnerstag um 9»).
_TAGE = ["montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"]
RE_GIORNO_RELATIVO = re.compile(r"\b(?:(dopodomani|übermorgen)|(domani|(?<!guten\s)(?<!am\s)(?<!jeden\s)morgen)|"
                                r"(oggi|in\s+giornata|stamattina|stamani|stasera|questo\s+pomeriggio|heute)|"
                                r"(luned|marted|mercoled|gioved|venerd|sabat|domenic)\w*|(montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag))\b", re.I)
RE_GIORNO_MESE = re.compile(r"(?<![\d/.])(\d{1,2})/(\d{1,2})(?![\d/])")
# «il 3 dicembre», «am 3. Dezember» senza anno (Molino 27/11); non «via 3 Novembre» né il «mai» italiano.
RE_GIORNO_MESE_PAROLE = re.compile(r"(?<![\d/.])(?<!via\s)(?<!viale\s)(?<!piazza\s)(?<!corso\s)(?<!largo\s)(\d{1,2})(?:\s*°|\.)?\s*("
                                   + "|".join(m for m in estrai.MESI if m != "mai") + r"|(?<=\.)\s*mai|(?<=\.\s)mai)\b(?!\s+\d{4})", re.I)
# 10/12 Città Azzurra: «Possiamo fare settimana prossima alle ore 11? Il giorno 16?» (giorno senza mese). Solo dopo
# «il giorno» / «am N.» (non «turno di giorno 12 ore»): è il primo giorno N da oggi in avanti, in questo mese o nel prossimo.
RE_GIORNO_SOLO = re.compile(r"\b(?:il|lo|del|per\s+il)\s+giorno\s+(\d{1,2})\b(?![./:]\d)(?!\s*(?:ore|h)\b)|"
                            r"\bam\s+(\d{1,2})\.(?!\d)", re.I)
# Conferma di un giorno proposto da Michael: la parola e, subito dopo (al massimo «per / allora / il»), giorno e ora.
RE_CONFERMA = re.compile(r"\b(?:va\s+bene|ok(?:ay)?|perfetto|confermo|confermiamo|d'accordo|benissimo|ottimo|"
                         r"passt|einverstanden)\b[\s,!.:]*(?:(?:per|allora|quindi|anche)\s+)?(?:il\s+|am\s+)?", re.I)
# 01/01: dopo le date a scelta per la divisa Selene (Molino) ha scritto «mi trovi sia il 4 che il 5, ti chiedo verso le 9.00»:
# non è una scelta fatta da Michael, vanno bene tutti e due i giorni. Solo con numeri di giorno o «entrambi/tutti e due i giorni».
RE_TUTTI_E_DUE = re.compile(r"\bsia\s+(?:il\s+|l')?\d{1,2}\b[^.\n]{0,25}?\bche\s+(?:il\s+|l')?\d{1,2}\b|"
                            r"\b(?:entramb[ei]|tutti\s+e\s+due)\s+(?:i\s+)?(?:giorni|le\s+date|date)\b|"
                            r"\bin\s+entramb[ei]\s+(?:i\s+)?giorni\b|\bvanno\s+bene\s+entramb[ei]\b", re.I)
# 15/12 Vannetti: «Ti proporrei il giorno 17/12 ad ore 11.00 qui in ufficio da me» (e nel passo a mano «Grott ha proposto
# giovedì 17/12 alle 11») non dava nessun appuntamento: manca la parola «colloquio». Una proposta della struttura seguita
# subito da giorno e ora è un appuntamento, come una conferma. «hai proposto» (Michael) non c'è: «(?<!hai )».
RE_PROPOSTA_GIORNO = re.compile(r"(?<!\bhai\s)(?<!\bho\s)\b(?:(?:ti|le|vi|gli)\s+)?(?:propo(?:rrei|rremmo|ngo|niamo)|"
                                r"(?:ha|hanno|abbiamo)\s+(?:propost[oa]|fissat[oa]))\b[\s,:]*(?:(?:per|allora)\s+)?", re.I)
RE_ORA = re.compile(r"(?:ore|alle|um|h\.?)\s*(\d{1,2})(?:[:.,](\d{2}))?|\b(\d{1,2})[:.](\d{2})\s*(?:uhr)?", re.I)
RE_VIA_VISITA = re.compile(r"\b(?:via|viale|piazza|corso|strada|località)\s+[^\d\n,]{3,50}?\s*,?\s*\d{1,4}(?:/?[a-z])?\b", re.I)


def rif(id_annuncio: str) -> str:
    return "R-" + id_annuncio[:8]


def conti_di_posta() -> list[dict]:
    conti = []
    utente, chiave = os.environ.get("GMAIL_USER", "").strip(), os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    if utente and chiave:
        conti.append({"nome": "gmail", "host": "imap.gmail.com", "utente": utente, "chiave": chiave})
    utente, chiave, host = (os.environ.get(k, "").strip() for k in ("PEC_USER", "PEC_PASSWORD", "PEC_IMAP_HOST"))
    if utente and chiave and host:
        conti.append({"nome": "pec", "host": host, "utente": utente, "chiave": chiave})
    return conti


def _data_imap(d: date) -> str:
    return f"{d.day:02d}-{_MESI_IMAP[d.month - 1]}-{d.year}"


def _intestazione(valore) -> str:
    try:
        return str(make_header(decode_header(valore or "")))
    except Exception:
        return str(valore or "")


def testo_messaggio(msg) -> tuple[str, str]:
    """(testo leggibile senza la parte citata, HTML se c'è)."""
    semplice, pagina = "", ""
    for parte in (msg.walk() if msg.is_multipart() else [msg]):
        if parte.get_content_maintype() != "text" or parte.get_filename():
            continue
        try:
            contenuto = parte.get_payload(decode=True).decode(parte.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if parte.get_content_subtype() == "plain" and not semplice:
            semplice = contenuto
        elif parte.get_content_subtype() == "html" and not pagina:
            pagina = contenuto
    testo = semplice or BeautifulSoup(pagina, "html.parser").get_text("\n")
    return taglia_citazione(testo), pagina


def taglia_citazione(testo: str) -> str:
    """Tiene la risposta e toglie il messaggio originale citato sotto."""
    righe = testo.replace("\r", "").split("\n")
    tenute = []
    for i, riga in enumerate(righe):
        pulita = riga.strip()
        # L'intestazione può andare a capo: «Il giorno … Michael Panico <» / «indirizzo> ha scritto:» (Città Azzurra, 23/11).
        con_dopo = f"{pulita} {righe[i + 1].strip()}" if i + 1 < len(righe) else pulita
        if (pulita.startswith(">")
                or re.match(r"^(?:Il\s.{4,90}ha scritto:|Am\s.{4,90}schrieb.*:|On\s.{4,90}wrote:|-{3,}\s*(?:Messaggio originale|Original)|"
                            r"(?:Da|Von|From):\s.+|Da\s+\"[^\"]+\")", pulita, re.I)
                or re.match(r"^(?:Il|Am|On)\s.{4,160}(?:ha scritto|schrieb|wrote)\s*:", con_dopo, re.I)
                # La lettera di Michael incollata sotto senza intestazione (Casa Laner, 23/11).
                or re.match(r"^(?:mi chiamo|mein name ist)\s+michael\s+panico", pulita, re.I)):
            break
        tenute.append(riga)
    # Il saluto iniziale della lettera citata e la riga «______» di Outlook prima dell'intestazione.
    while tenute and (not tenute[-1].strip() or re.fullmatch(r"\s*(?:_{5,}|-{5,}|Buongiorno,?|Sehr geehrte.*|Gentil\w*\s.*,)\s*", tenute[-1], re.I)):
        if tenute[-1].strip() and len(tenute) == 1:
            break
        tenute.pop()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(tenute)).strip()


# 09/12: «disponibile dal 5/1/2027, pronto a … un colloquio» dava un colloquio il 5/1 (Stella Montis, Bontempelli).
# Una data dopo «dal / a partire dal / fino al / entro il / ab / bis» è l'inizio o la fine di un periodo, non un giorno fissato.
# 23/12 Eremo di Arco: «Io sarò assente dal 28 dicembre al 3 gennaio. Per il colloquio…» dava un colloquio il 3/01:
# anche la fine del periodo («… al 3 gennaio», «… - 3/1») si copre.
_DATA_PERIODO = (r"(?:(?:luned|marted|mercoled|gioved|venerd|sabat|domenic)\w*\s+)?"
                 r"\d{1,2}(?:\s*[./-]\s*\d{1,2}(?:\s*[./-]\s*\d{2,4})?|\.?\s*°?\s+(?:" + "|".join(estrai.MESI) + r")(?:\s+\d{4})?)")
RE_PERIODO = re.compile(r"\b(?:(?:a\s+partire\s+)?dal|dall'|fino\s+al|entro\s+il|ab|bis(?:\s+zum)?)\s*" + _DATA_PERIODO
                        + r"(?:\s*(?:al|all'|-|–|fino\s+al|bis(?:\s+zum)?)\s*" + _DATA_PERIODO + r")?", re.I)


def _giorno_vicino(finestra: str, oggi: date) -> tuple[date | None, re.Match | None]:
    """La data dell'incontro: completa («24/11/2026»), senza anno («27/11») o detta a parole («oggi», «domani», «venerdì»)."""
    # Le date di un periodo si coprono con spazi (stessa lunghezza: le posizioni restano quelle del testo).
    finestra = RE_PERIODO.sub(lambda m: " " * len(m.group(0)), finestra)
    d = estrai.RE_DATA.search(finestra)
    if d:
        return estrai._data_da_match(d), d
    # La data scritta vince sul giorno della settimana: «venerdì 11 dicembre» dava venerdì 4/12 (28/11).
    candidati = [x for x in (RE_GIORNO_MESE.search(finestra), RE_GIORNO_MESE_PAROLE.search(finestra)) if x]
    d = min(candidati, key=lambda x: x.start()) if candidati else None
    if d:
        mese = int(d.group(2)) if d.re is RE_GIORNO_MESE else estrai.MESI[d.group(2).strip().lower()]
        try:
            g = date(oggi.year, mese, int(d.group(1)))
            if g < oggi - timedelta(days=30):
                g = date(oggi.year + 1, g.month, g.day)
            return g, d
        except ValueError:
            pass
    d = RE_GIORNO_SOLO.search(finestra)
    if d:
        n = int(d.group(1) or d.group(2))
        anno, mese = oggi.year, oggi.month
        if n < oggi.day:
            anno, mese = (anno + 1, 1) if mese == 12 else (anno, mese + 1)
        try:
            return date(anno, mese, n), d
        except ValueError:
            pass
    d = RE_GIORNO_RELATIVO.search(finestra)
    if d:
        if d.group(1):
            return oggi + timedelta(days=2), d
        if d.group(2):
            return oggi + timedelta(days=1), d
        if d.group(3):
            return oggi, d
        n = _GIORNI_SETT.index(d.group(4).lower()) if d.group(4) else _TAGE.index(d.group(5).lower())
        avanti = (n - oggi.weekday()) % 7 or 7
        return oggi + timedelta(days=avanti), d
    return None, None


# 16/12 Campagnola (Avio): «Propongo alcune date: * Giovedì 17 ore 14 * Lunedì 21 ore 10.30». Due date a scelta non sono
# un appuntamento: il Radar metteva «domani alle 14:00 – colloquio» in app, email e calendario, mentre Michael doveva ancora scegliere.
_MESI_OPZ = "gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre"
RE_OPZIONE_DATA = re.compile(r"(?:\b(?:luned|marted|mercoled|gioved|venerd|sabat|domenic)\w*\s+(?:il\s+)?)?"
                             r"\b(\d{1,2})(?:\s*/\s*(\d{1,2})(?:\s*/\s*\d{2,4})?|\s+(" + _MESI_OPZ + r"))?"
                             r"\s*,?\s*(?:ore|alle(?:\s+ore)?|h\.?)\s*(\d{1,2})(?:[:.,](\d{2}))?\b", re.I)  # «ore 14,30» (Eremo 23/12)
RE_DATE_A_SCELTA = re.compile(r"alcune\s+date|(?:le\s+)?seguenti\s+date|pi[uù]\s+date|date\s+possibili|in\s+alternativa|"
                              r"\boppure\b|a\s+scelta|quale\s+(?:data|giorno)\s+(?:preferisce|le\s+va)|folgende\s+termine", re.I)


def _due_giorni_a_scelta(testo: str, oggi: date) -> list[dict]:
    """31/12 Molino: «se il 4 o il 5 gennaio riuscissi a passare per provare la divisa, preferibilmente intorno alle 9:00».
    Due giorni uniti da «o/oppure» con un mese solo, e al più un'ora per tutti e due (nella stessa frase, dopo)."""
    for m in RE_DUE_GIORNI.finditer(testo):
        mese = int(m.group(3)) if m.group(3) else estrai.MESI[m.group(4).lower()]
        anno = oggi.year + (1 if mese < oggi.month - 1 else 0)
        frase = re.split(r"\n|[.!?](?:\s|$)", testo[m.end():], maxsplit=1)[0][:120]
        o = RE_ORA_PROPOSTA.search(frase)
        ora = None
        if o:
            h, minuti = int(o.group(2)), int(o.group(3) or 0)
            if 6 <= h <= 21 and minuti < 60:
                ora = f"{h:02d}:{minuti:02d}"
        fuori = []
        for n in (int(m.group(1)), int(m.group(2))):
            try:
                giorno = date(anno, mese, n)
            except ValueError:
                break
            if not 0 <= (giorno - oggi).days <= 120:
                break
            voce = {"data": giorno.isoformat(), "ora": ora}
            if ora and o.group(1):
                voce["circa"] = True
            fuori.append(voce)
        if len(fuori) == 2 and fuori[0] != fuori[1]:
            return fuori
    return []


# «ore 14,30 oppure 14 gennaio» (Eremo) non è «30 o 14 gennaio»: prima del primo giorno niente ora né separatori.
RE_DUE_GIORNI = re.compile(r"(?<![\d,.:/])(?<!ore )(?<!alle )\b(?:il\s+)?(\d{1,2})(?:\s*/\s*\d{1,2})?\s+(?:o|oppure)\s+(?:il\s+)?(\d{1,2})"
                           r"(?:\s*/\s*(\d{1,2})|\s+(" + _MESI_OPZ + r"))\b", re.I)
RE_ORA_PROPOSTA = re.compile(r"\b(?:(intorno\s+alle|verso\s+le|circa\s+alle)|alle(?:\s+ore)?|ore)\s+(\d{1,2})(?:[:.,](\d{2}))?\b", re.I)


def cosa_proposta(testo: str) -> tuple[str, str]:
    """Che cosa propongono con le date a scelta: ("un colloquio", "il colloquio"), salvo che la risposta parli della divisa
    senza nominare un colloquio (31/12 Molino: «passare per provare la divisa» → "la prova della divisa")."""
    testo = taglia_citazione(testo or "")
    if re.search(r"\bdivis[ae]\b", testo, re.I) and not re.search(r"colloqui|vorstellungsgespr", testo, re.I):
        return "la prova della divisa", "la prova della divisa"
    return "un colloquio", "il colloquio"


def ora_proposta(p: dict) -> str:
    """« alle 10:30», « verso le 09:00» (ora indicativa) o "" se la proposta non ha l'ora."""
    if not p.get("ora"):
        return ""
    return (" verso le " if p.get("circa") else " alle ") + p["ora"]


def date_proposte(testo: str, oggi: date) -> list[dict]:
    """Le date (con l'ora) che la struttura propone a scelta; vuota se non sono almeno due o se non c'è una parola di scelta.
    Vale solo una data con il giorno della settimana o il mese accanto («Giovedì 17 ore 14», «21/12 alle 10.30»).
    Anche due giorni con un mese e un'ora soli («il 4 o il 5 gennaio … intorno alle 9»): lì l'ora può mancare (None)
    e «circa» dice che l'ora è indicativa."""
    testo = taglia_citazione(testo or "")
    due = _due_giorni_a_scelta(testo, oggi)
    if due:
        return due
    if not RE_DATE_A_SCELTA.search(testo):
        return []
    viste = []
    for m in RE_OPZIONE_DATA.finditer(testo):
        if not (m.group(2) or m.group(3) or re.match(r"[a-zà-ü]", m.group(0), re.I)):
            continue
        n = int(m.group(1))
        mese = int(m.group(2)) if m.group(2) else (estrai.MESI[m.group(3).lower()] if m.group(3) else None)
        anno = oggi.year
        if mese is None:
            mese = oggi.month
            if n < oggi.day:
                anno, mese = (anno + 1, 1) if mese == 12 else (anno, mese + 1)
        elif mese < oggi.month - 1:
            anno += 1
        h, minuti = int(m.group(4)), int(m.group(5) or 0)
        try:
            giorno = date(anno, mese, n)
        except ValueError:
            continue
        if not (6 <= h <= 21 and minuti < 60) or not (0 <= (giorno - oggi).days <= 120):
            continue
        voce = {"data": giorno.isoformat(), "ora": f"{h:02d}:{minuti:02d}"}
        if voce not in viste:
            viste.append(voce)
    return viste if len(viste) >= 2 else []


def trova_incontro(testo: str, oggi: date) -> dict | None:
    """Se la risposta propone un incontro o una telefonata con un giorno, la restituisce (con l'ora, se c'è).
    `oggi` è il giorno della risposta: «domani» e «venerdì» si contano da lì."""
    # Solo il testo della struttura: la proposta di Michael citata sotto («Sarei disponibile martedì 24 novembre»)
    # dava a Borgo Valsugana (20/11) un colloquio senza ora al posto della loro conferma (01/12).
    testo = taglia_citazione(testo)
    if date_proposte(testo, oggi):
        return None  # date a scelta: tocca a Michael sceglierne una (resoconto → «da fare»)
    # 18/12 Molino: «La visita del medico competente è: 28/12/2026 ore 13:30 amb TN, VIA VITTIME DELLE FOIBE 30.» non era un
    # appuntamento (mancano «colloquio» e «telefonata»). Per la visita vale solo la data scritta dopo, e il luogo è quello
    # scritto nella risposta (di solito non è la struttura): mai il paese della struttura.
    for m in RE_VISITA_MEDICA.finditer(testo):
        dopo = testo[m.start(): m.end() + 120]
        giorno, d = _giorno_vicino(dopo, oggi)
        if not giorno or not (0 <= (giorno - oggi).days <= 120):
            continue
        trovato = {"data": giorno.isoformat(), "ora": None, "frase": estrai.pulisci(testo[max(0, m.start() - 20): m.end() + 160])[:200],
                   "tipo": "visita medica"}
        o = RE_ORA.search(dopo[d.end():d.end() + 30])
        if o:
            h, minuti = int(o.group(1) or o.group(3)), int(o.group(2) or o.group(4) or 0)
            if 6 <= h <= 21 and minuti < 60:
                trovato["ora"] = f"{h:02d}:{minuti:02d}"
        resto = re.split(r"\n|\.(?:\s|$)", dopo[(d.end() + o.end()) if o else d.end():], maxsplit=1)[0]
        via = RE_VIA_VISITA.search(resto)
        if via:
            indirizzo = via.group(0)
            if indirizzo.isupper():  # «VIA VITTIME DELLE FOIBE 30» → «via Vittime delle Foibe 30»
                indirizzo = estrai.nome_leggibile(indirizzo) or indirizzo
                indirizzo = indirizzo[0].lower() + indirizzo[1:]
            trovato["luogo"] = (resto[: via.start()] + indirizzo).strip(" ,:;-–")
        return trovato
    trovati = sorted([(m, "incontro") for m in RE_INCONTRO.finditer(testo)] + [(m, "telefonata") for m in RE_TELEFONATA.finditer(testo)],
                     key=lambda x: x[0].start())
    for m, tipo in trovati:
        finestra = frase = testo[max(0, m.start() - 60): m.end() + 160]
        # Prima la data che segue la parola («colloquio … martedì 1/12»), poi quella prima: «27/11: … fissato
        # il colloquio per martedì 1/12» dava il 27/11 (Cles, 27/11).
        dopo = testo[m.start(): m.end() + 160]
        giorno, d = _giorno_vicino(dopo, oggi)
        if d:
            finestra = dopo
        else:
            giorno, d = _giorno_vicino(finestra, oggi)
        o = None
        if d:
            o = RE_ORA.search(finestra[d.end():]) or RE_ORA.search(finestra[:d.start()])
        elif tipo == "telefonata":
            # «La chiamo alle 15!» senza giorno: è lo stesso giorno della risposta.
            o = RE_ORA.search(testo[m.end(): m.end() + 40])
            giorno = oggi if o else None
        if not giorno or not (0 <= (giorno - oggi).days <= 120):
            continue
        ora = None
        if o:
            h, minuti = int(o.group(1) or o.group(3)), int(o.group(2) or o.group(4) or 0)
            if 6 <= h <= 21 and minuti < 60:
                ora = f"{h:02d}:{minuti:02d}"
        if tipo == "telefonata" and not ora and not d:
            continue
        trovato = {"data": giorno.isoformat(), "ora": ora, "frase": estrai.pulisci(frase)[:200]}
        if tipo == "telefonata":
            trovato["tipo"] = "telefonata"
        return trovato
    # 30/11 Residenza Molino: «va bene giovedì alle 9.00. La struttura si trova in via Molino 11 a Dro» conferma il
    # colloquio proposto da Michael senza ripetere la parola. Una conferma seguita subito da giorno e ora è un appuntamento.
    # La conferma di Michael citata sotto («perfetto, domani alle 10») non conta: `testo` è già senza citazione.
    proprio = testo
    for m in sorted(list(RE_CONFERMA.finditer(proprio)) + list(RE_PROPOSTA_GIORNO.finditer(proprio)), key=lambda x: x.start()):
        dopo = proprio[m.end(): m.end() + 80]
        giorno, d = _giorno_vicino(dopo, oggi)
        # Davanti alla data può esserci solo il giorno della settimana («giovedì 3/12 alle 9») o «il giorno».
        if not d or not re.fullmatch(r"(?:il\s+giorno\s+|il\s+)?(?:(?:luned|marted|mercoled|gioved|venerd|sabat|domenic|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\w*[\s,]+)?(?:il\s+|am\s+)?", dopo[:d.start()], re.I) \
                or not (0 <= (giorno - oggi).days <= 120):
            continue
        resto = re.sub(r"^ad?\s+(?=ore\b)", "", dopo[d.end():].lstrip(" ,"), flags=re.I)  # «17/12 ad ore 11.00»
        o = RE_ORA.match(resto)
        if not o:
            # «va bene martedì per le 09.00?» (Borgo Valsugana, 20/11): l'ora dopo «per le» / «verso le».
            o = re.match(r"(?:per|verso)\s+le\s+(\d{1,2})(?:[:.](\d{2}))?\b", resto, re.I)
        if not o:
            continue
        g = [x for x in o.groups()] + [None, None]
        h, minuti = int(g[0] or g[2]), int(g[1] or g[3] or 0)
        if not (6 <= h <= 21 and minuti < 60):
            continue
        frase = estrai.pulisci(proprio[max(0, m.start() - 20): m.end() + 160])[:200]
        return {"data": giorno.isoformat(), "ora": f"{h:02d}:{minuti:02d}", "frase": frase}
    return None


# 16/12 Molino: «ti comunico i turni di gennaio! 6 gennaio: sp / 7 gennaio: p / 17 gennaio: notte / …». Era letto «notti»
# (per la sola parola «notte») e l'email diceva «Residenza Molino: notti»: i primi turni veri di Michael, nascosti.
RE_TURNO_ASSEGNATO = re.compile(r"^[\s*•\-–]*(?:(?:luned|marted|mercoled|gioved|venerd|sabat|domenic)\w*\s+)?(\d{1,2})"
                                r"(?:\s*/\s*(\d{1,2})|\s+(" + _MESI_OPZ + r"))\s*[:\-–]\s*"
                                r"([a-zà-ü]{1,12}(?:\s+[a-zà-ü]{1,12})?|\d{1,2}[.:]?\d{0,2}\s*[-–]\s*\d{1,2}[.:]?\d{0,2})\s*$", re.I | re.M)
# 18/12 Vannetti: «* 14/01 primo / * 15/01 primo / * 16/01 secondo» (senza i due punti) e «Confermo il 26/01 e 27/01 con il
# primo, il 30/01 con il secondo» erano letti «notti» (dalla legenda degli orari). Senza i due punti vale solo il nome di un turno.
_NOMI_TURNO = r"(primo|secondo|terzo|notte|mattina|mattino|pomeriggio|giornata|lungo|frühdienst|spätdienst|nachtdienst)"
RE_TURNO_RIGA = re.compile(r"^[\s*•\-–]*(?:(?:luned|marted|mercoled|gioved|venerd|sabat|domenic)\w*\s+)?(\d{1,2})\s*/\s*(\d{1,2})"
                           r"\s+(?:turno\s+(?:di\s+)?)?" + _NOMI_TURNO + r"\s*[.;,]?\s*$", re.I | re.M)
RE_TURNI_IN_FRASE = re.compile(r"(?<![\d/])(\d{1,2}\s*/\s*\d{1,2}(?:\s*(?:,|e|ed)\s*(?:il\s+)?\d{1,2}\s*/\s*\d{1,2})*)"
                               r"\s+con\s+il\s+(?:turno\s+(?:di\s+)?)?" + _NOMI_TURNO + r"\b", re.I)


def turni_assegnati(testo: str) -> list[str]:
    """I turni già messi in calendario dalla struttura, uno per riga («6 gennaio: sp», «14/01 primo») o in una frase
    («il 26/01 e 27/01 con il primo») → ["6/1 SP", …]; vuota se meno di due."""
    testo = taglia_citazione(testo or "")
    trovati = []  # (posizione, turno): nell'ordine del testo
    for m in RE_TURNO_ASSEGNATO.finditer(testo):
        mese = int(m.group(2)) if m.group(2) else estrai.MESI[m.group(3).lower()]
        sigla = m.group(4).strip()
        sigla = sigla.upper() if len(sigla) <= 3 else sigla.lower()
        trovati.append((m.start(), f"{int(m.group(1))}/{mese} {sigla}"))
    for m in RE_TURNO_RIGA.finditer(testo):
        trovati.append((m.start(), f"{int(m.group(1))}/{int(m.group(2))} {m.group(3).lower()}"))
    for m in RE_TURNI_IN_FRASE.finditer(testo):
        for g, me in re.findall(r"(\d{1,2})\s*/\s*(\d{1,2})", m.group(1)):
            trovati.append((m.start(), f"{int(g)}/{int(me)} {m.group(2).lower()}"))
    turni = []
    for _, t in sorted(trovati, key=lambda x: x[0]):
        g, me = (int(x) for x in t.split(" ")[0].split("/"))
        if 1 <= g <= 31 and 1 <= me <= 12 and t not in turni:
            turni.append(t)
    return turni if len(turni) >= 2 else []


# 17/12 Molino: «ho già inserito 5 turni di affiancamento… Ci sarà da fare la visita del medico competente: appena mi danno
# le disponibilità comunico la data!» diventava «Nuova risposta: leggila». Le cose pratiche che la struttura annuncia
# (affiancamento, visita medica, una data che manderanno loro) vanno dette nel passo.
_NUMERI = {"un": 1, "uno": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10}
RE_AFFIANCAMENTO = re.compile(r"\b(\d{1,2}|un|uno|due|tre|quattro|cinque|sei|sette|otto|nove|dieci)\s+"
                              r"(?:turni|giorni|giornate)\s+(?:di\s+)?affiancamento", re.I)
RE_VISITA_MEDICA = re.compile(r"visita\s+(?:(?:del|dal|con\s+il)\s+)?medic[oa]\s+(?:competente|del\s+lavoro)|visita\s+medica|"
                              r"visita\s+(?:di\s+)?idoneit|betriebsarzt|arbeitsmedizin", re.I)
RE_DATA_DA_LORO = re.compile(r"(?<!non\s)(?:le\s+|ti\s+|vi\s+)?(?:comunic|far\w*\s+sapere|mand|invi|dar)\w*\s+(?:io\s+|noi\s+)?"
                             r"(?:la\s+|le\s+)?(?:data|date|giorno|appuntamento)\b", re.I)


# 24/12 Stella Montis: «Partiamo il 08.01 per convenzione e dettagli entro prossima settimana» diceva solo «leggila».
RE_INIZIO = re.compile(r"\b(?:partiamo|iniziamo|cominciamo|si\s+parte|si\s+inizia|si\s+comincia|(?:data\s+di\s+)?inizio|avvio|"
                       r"partenza|inizierai|inizierà|comincerai|comincerà)\s+(?:(?:il|dal|da|l[’'])\s*)?"
                       r"(\d{1,2})\s*(?:[./]\s*(\d{1,2})(?:\s*[./]\s*(?:20)?\d\d)?(?![\d.:])|\s+(" + "|".join(estrai.MESI) + r")\b)", re.I)
RE_CONVENZIONE = re.compile(r"\b((?:convenzione|contratto|lettera\s+d[’']\s*incarico|incarico)(?:\s+e\s+(?:dettagli|documenti|turni|condizioni))?)"
                            r"\s+(?:\w+\s+){0,3}?entro\s+(?:la\s+)?(prossima\s+settimana|fine\s+(?:mese|settimana|anno)|"
                            r"(?:luned|marted|mercoled|gioved|venerd)ì)\b", re.I)


def data_inizio(testo: str) -> tuple[int, int] | None:
    """(giorno, mese) dell'inizio annunciato («Partiamo il 08.01», «si inizia dal 15 febbraio»); None se non c'è."""
    m = RE_INIZIO.search(testo or "")
    if not m:
        return None
    g = int(m.group(1))
    me = int(m.group(2)) if m.group(2) else estrai.MESI[m.group(3).lower()]
    return (g, me) if 1 <= g <= 31 and 1 <= me <= 12 else None


def cose_annunciate(testo: str) -> list[str]:
    """Le cose pratiche annunciate dalla struttura, in breve: ["5 turni di affiancamento", "visita dal medico competente
    da fare (la data te la comunicano loro)"]; vuota se non ce ne sono."""
    testo = taglia_citazione(testo or "")
    cose = []
    m = RE_AFFIANCAMENTO.search(testo)
    if m:
        n = _NUMERI.get(m.group(1).lower()) or int(m.group(1))
        cose.append(f"{n} {'turno' if n == 1 else 'turni'} di affiancamento")
    data_loro = bool(RE_DATA_DA_LORO.search(testo))
    v = RE_VISITA_MEDICA.search(testo)
    if v:
        cosa = "visita dal medico competente" if re.search(r"competente|del\s+lavoro|betriebsarzt|arbeitsmedizin", v.group(0), re.I) \
            else "visita medica"
        cose.append(f"{cosa} da fare" + (" (la data te la comunicano loro)" if data_loro else ""))
    elif data_loro and cose:
        cose.append("la data te la comunicano loro")
    inizio = data_inizio(testo)
    if inizio:
        cose.append(("si parte l'" if inizio[0] in (1, 8, 11) else "si parte il ") + f"{inizio[0]}/{inizio[1]:02d}")
    conv = RE_CONVENZIONE.search(testo)
    if conv:
        cose.append(f"{conv.group(1).lower()} entro " + ("la " if conv.group(2).lower().startswith("prossima") else "") + conv.group(2).lower())
    return cose


_GIORNO_ENTRO = {"luned": 0, "marted": 1, "mercoled": 2, "gioved": 3, "venerd": 4}


def attesa_scaduta(testo: str, giorno_risposta: date, oggi: date) -> dict | None:
    """25/12 Stella Montis: «convenzione e dettagli entro prossima settimana» (23/12). Passato il termine annunciato,
    {"cosa": "convenzione e dettagli", "entro": "2027-01-03", "inizio": "2027-01-08" | None}; None se non è ancora passato
    o se la risposta non annuncia nulla «entro». Il termine conta fino alla sua fine (domenica, ultimo del mese…)."""
    testo = taglia_citazione(testo or "")
    m = RE_CONVENZIONE.search(testo)
    if not m:
        return None
    quando = m.group(2).lower()
    if quando.startswith("prossima"):
        entro = giorno_risposta + timedelta(days=13 - giorno_risposta.weekday())
    elif quando == "fine settimana":
        entro = giorno_risposta + timedelta(days=6 - giorno_risposta.weekday())
    elif quando == "fine mese":
        entro = (giorno_risposta.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    elif quando == "fine anno":
        entro = date(giorno_risposta.year, 12, 31)
    else:
        entro = giorno_risposta + timedelta(days=(_GIORNO_ENTRO[quando[:-1]] - giorno_risposta.weekday() - 1) % 7 + 1)
    if oggi <= entro:
        return None
    return {"cosa": m.group(1).lower(), "entro": entro.isoformat(), "inizio": inizio_iso(testo, giorno_risposta)}


def inizio_iso(testo: str, giorno_risposta: date) -> str | None:
    """Data intera dell'inizio annunciato («Partiamo il 08.01» il 23/12 → "2027-01-08"): un mese prima di quello della
    risposta è dell'anno dopo. Solo il testo della struttura, senza la citazione sotto."""
    inizio = data_inizio(taglia_citazione(testo or ""))
    if not inizio:
        return None
    anno = giorno_risposta.year + (1 if inizio[1] < giorno_risposta.month else 0)
    try:
        return date(anno, inizio[1], inizio[0]).isoformat()
    except ValueError:
        return None


# 24/12 Molino (Denise Berteotti, 23/12): «Chiedo gentilmente di inviarci carta d'identità, codice fiscale, diploma di laurea ed
# eventuali corsi di formazione obbligatoria»: il passo parlava solo della visita medica. I documenti chiesti sono una cosa da fare.
_RE_DOC = re.compile(r"carta\s+d[’']\s*identit|documento\s+(?:di\s+|d[’']\s*)identit|codice\s+fiscale|tessera\s+sanitaria|diploma|"
                     r"\blaurea\b|titolo\s+di\s+studio|attestat|assicurazion|iscrizione\s+(?:all[’']\s*)?(?:opi|albo|ordine)|\biban\b|"
                     r"partita\s+iva|corsi\s+di\s+formazione|certificat|ausweis|steuernummer|studientitel", re.I)
_RE_DOC_VERBO = re.compile(r"\b(?:(invi|mand|trasmett|allega|alleg)\w*|(port|consegn)\w*)(?:\s+(?:con\s+(?:te|s[eé])|via\s+(?:e-?)?mail))?\s+", re.I)


def documenti_richiesti(testo: str) -> dict | None:
    """{"verbo": "inviare" | "portare", "cosa": "carta d'identità, codice fiscale, …"} se la struttura chiede documenti
    (almeno uno che non sia il CV, in una frase che chiede di mandarli o portarli); None altrimenti."""
    for frase in re.split(r"(?<=[.!?])\s+|\n+", taglia_citazione(testo or "")):
        if not re.search(r"\bchied|\bpreg|\bgentilmente|\bcortesemente|\bdovr|\bserv(?:e|ono)\b|\bnecessari|\bbitte\b", frase, re.I):
            continue
        for v in _RE_DOC_VERBO.finditer(frase):
            cosa = frase[v.end():].strip(" .;:!?")  # 31/12 Molino: «…che hai frequentato?» dava «frequentato?.»
            cosa = re.sub(r"^(?:(?:ci|mi|a\s+noi|anche|i\s+seguenti\s+documenti|questi\s+documenti)\s*:?\s+)+", "", cosa, flags=re.I)
            if _RE_DOC.search(cosa[:80]):
                return {"verbo": "portare" if v.group(2) else "inviare", "cosa": cosa[:200]}
    return None


# 20/12 Vannetti: «L'orario dei turni è: primo: dalle 06.00 alle 14.00 / secondo: dalle 14.00 alle 22.00 / notte: dalle 22.00
# alle 06.00», ma l'Agenda contava i turni assegnati con le ore stimate (7 h): l'orario scritto dalla struttura vale di più.
RE_ORARIO_TURNO = re.compile(r"^[\s*•\-–]*([a-zà-ü]{1,12})\s*[:=]?\s*(?:dalle\s+(?:ore\s+)?)?(\d{1,2})(?:[.:](\d{2}))?\s*"
                             r"(?:alle\s+(?:ore\s+)?|-|–)\s*(\d{1,2})(?:[.:](\d{2}))?\s*$", re.I | re.M)


def orari_turni(testo: str) -> dict:
    """La legenda degli orari scritta dalla struttura: {"primo": ["06:00", "14:00", 8.0], …}; vuota se non c'è.
    Una notte che passa la mezzanotte («dalle 22 alle 6») dura 8 ore."""
    orari = {}
    for m in RE_ORARIO_TURNO.finditer(taglia_citazione(testo or "")):
        nome = m.group(1).lower()
        if nome in estrai.MESI or nome in ("il", "dal", "ore", "orario", "turno", "turni"):
            continue
        h1, m1, h2, m2 = int(m.group(2)), int(m.group(3) or 0), int(m.group(4)), int(m.group(5) or 0)
        if not (h1 <= 24 and h2 <= 24 and m1 < 60 and m2 < 60):
            continue
        durata = ((h2 * 60 + m2) - (h1 * 60 + m1)) % (24 * 60)
        if 0 < durata <= 16 * 60:
            orari[nome] = [f"{h1:02d}:{m1:02d}", f"{h2:02d}:{m2:02d}", round(durata / 60, 2)]
    return orari


def date_turni_assegnati(testo: str, giorno_risposta: date) -> list[dict]:
    """19/12 sera: i turni assegnati con la data intera, per l'Agenda dell'app: [{"data": "2027-01-06", "turno": "SP"}, …].
    Un mese prima di quello della risposta è dell'anno dopo (gennaio scritto a dicembre). Se la stessa email scrive
    l'orario del turno (20/12), ci sono anche «dalle», «alle» e «ore»."""
    fuori, orari = [], orari_turni(testo)
    for t in turni_assegnati(testo):
        gm, sigla = t.split(" ", 1)
        g, m = (int(x) for x in gm.split("/"))
        anno = giorno_risposta.year + (1 if m < giorno_risposta.month else 0)
        try:
            voce = {"data": date(anno, m, g).isoformat(), "turno": sigla}
        except ValueError:
            continue
        if sigla.lower() in orari:
            voce["dalle"], voce["alle"], voce["ore"] = orari[sigla.lower()]
        fuori.append(voce)
    return fuori


def testo_turni_assegnati(turni: list[str]) -> str | None:
    return f"{len(turni)} turni assegnati: " + ", ".join(turni) if turni else None


def leggi_risposta(msg, oggi: date) -> dict:
    testo, _ = testo_messaggio(msg)
    try:
        quando = parsedate_to_datetime(msg.get("Date")).date().isoformat()
    except Exception:
        quando = oggi.isoformat()
    compenso, euro_ora = estrai.estrai_compenso(testo)
    turni = testo_turni_assegnati(turni_assegnati(testo)) or estrai.estrai_turni(testo)[0]
    return {"mid": (msg.get("Message-ID") or "").strip(), "data": quando,
            "da": (getaddresses([_intestazione(msg.get("From"))]) or [("", "")])[0][1].lower(),
            "oggetto": _intestazione(msg.get("Subject"))[:160], "testo": testo[:4000],
            "compenso": compenso, "euro_ora": euro_ora, "turni": turni, "incontro": trova_incontro(testo, date.fromisoformat(quando))}


def _cartella_speciale(M, segno: str) -> str | None:
    """Nome della cartella con un attributo speciale IMAP (\\Sent, \\All…), qualunque sia la lingua di Gmail."""
    esito, righe = M.list()
    for riga in righe or []:
        s = riga.decode("utf-8", errors="replace")
        if segno in s:
            return s.rsplit(' "', 1)[-1].strip('"') if s.endswith('"') else s.rsplit(" ", 1)[-1]
    return None


def _cartella_inviati(M) -> str | None:
    esito, righe = M.list()
    for riga in righe or []:
        s = riga.decode("utf-8", errors="replace")
        if "\\Sent" in s:
            return s.rsplit(' "', 1)[-1].strip('"') if s.endswith('"') else s.rsplit(" ", 1)[-1]
    for nome in ("Sent", "INBOX.Sent", "Posta inviata", "INBOX.Posta inviata"):
        if M.select(f'"{nome}"', readonly=True)[0] == "OK":
            return nome
    return None


def _messaggi(M, criteri: list[str], massimo: int = 40):
    esito, dati = M.search(None, *criteri)
    if esito != "OK" or not dati or not dati[0]:
        return
    for numero in dati[0].split()[-massimo:]:
        esito, pezzi = M.fetch(numero, "(BODY.PEEK[])")
        if esito == "OK" and pezzi and isinstance(pezzi[0], tuple):
            yield email.message_from_bytes(pezzi[0][1])


def aggiorna_contatti(contatti: dict, chiavi: dict[str, str], oggi: date, registra=print) -> list[dict]:
    """Aggiorna contatti = {chiave: {inviata_il, a, via, risposte}}. chiavi: codice «R-…» -> chiave.
    Ritorna le risposte nuove di questo giro."""
    nuove = []
    dal = _data_imap(oggi - timedelta(days=90))
    for conto in conti_di_posta():
        try:
            M = imaplib.IMAP4_SSL(conto["host"], 993, timeout=40)
            M.login(conto["utente"], conto["chiave"])
        except Exception as e:
            registra(f"⚠ Posta {conto['nome']}: accesso non riuscito ({type(e).__name__}). "
                     "Per Gmail controlla che IMAP sia attivo nelle impostazioni.")
            continue
        try:
            inviati = _cartella_inviati(M)
            if inviati and M.select(f'"{inviati}"', readonly=True)[0] == "OK":
                for msg in _messaggi(M, ["SINCE", dal, "SUBJECT", '"Rif. R-"'], 200):
                    m = RE_RIF.search(_intestazione(msg.get("Subject")))
                    chiave = chiavi.get("R-" + m.group(1).lower()) if m else None
                    if not chiave:
                        continue
                    indirizzi = [x[1].lower() for x in getaddresses(msg.get_all("To", []) + msg.get_all("Cc", [])) if "@" in x[1]]
                    try:
                        quando = parsedate_to_datetime(msg.get("Date")).date().isoformat()
                    except Exception:
                        quando = oggi.isoformat()
                    voce = contatti.setdefault(chiave, {"risposte": []})
                    voce.setdefault("inviata_il", quando)
                    voce["via"] = conto["nome"]
                    voce["a"] = sorted(set(voce.get("a", [])) | set(indirizzi))
                    voce["rif"] = "R-" + m.group(1).lower()
            # Si cerca in «Tutti i messaggi» (Gmail): una risposta archiviata, finita in una scheda o con un'etichetta
            # non sta più in Posta in arrivo. Se la cartella non c'è si usa la Posta in arrivo.
            tutti = _cartella_speciale(M, "\\All")
            if not (tutti and M.select(f'"{tutti}"', readonly=True)[0] == "OK") and M.select("INBOX", readonly=True)[0] != "OK":
                continue
            for chiave, voce in contatti.items():
                if not voce.get("inviata_il"):
                    continue
                dopo = _data_imap(date.fromisoformat(voce["inviata_il"]))
                # Codice nell'oggetto o nel testo citato: così si trova anche chi risponde da un altro indirizzo.
                ricerche = [["SINCE", dopo, "SUBJECT", f'"{voce["rif"]}"'], ["SINCE", dopo, "TEXT", f'"{voce["rif"]}"']] if voce.get("rif") else []
                for indirizzo in voce.get("a", []):
                    ricerche.append(["SINCE", dopo, "FROM", f'"{indirizzo}"'])
                    dominio = indirizzo.split("@")[-1]
                    if not any(x in dominio for x in _POSTA_COMUNE):
                        ricerche.append(["SINCE", dopo, "FROM", f'"@{dominio}"'])
                gia = {r.get("mid") for r in voce.get("risposte", [])}
                for criteri in ricerche:
                    for msg in _messaggi(M, criteri, 10):
                        risposta = leggi_risposta(msg, oggi)
                        if risposta["mid"] in gia or risposta["da"] == conto["utente"].lower():
                            continue
                        gia.add(risposta["mid"])
                        voce.setdefault("risposte", []).append(risposta)
                        nuove.append({"chiave": chiave, **risposta})
        except Exception as e:
            registra(f"⚠ Posta {conto['nome']}: lettura interrotta ({type(e).__name__}: {e})")
        finally:
            try:
                M.logout()
            except Exception:
                pass
    return nuove


PAROLE_PORTALI = ["nurse", "krankenschwester", "pflegerin", "pfleger/in", "pflegefachfrau", "pflegefachmann", "oss/infermier"]
_RE_RUMORE_LINK = re.compile(r"annulla|unsubscribe|abmelden|impostazioni|settings|privacy|condizioni|termini|"
                             r"vedi tutti|see all|alle anzeigen|scarica l'app|download|aiuto|help|accedi|log ?in", re.I)


# Conferme di candidatura (Indeed «Candidatura inviata», link apply.indeed.com/indeedapply, 26/11): non sono annunci.
_RE_CONFERMA = re.compile(r"candidatura\s+(?:inviata|completata|ricevuta)|application\s+submitted|bewerbung\s+(?:gesendet|eingegangen)", re.I)
_RE_URL_CONFERMA = re.compile(r"/indeedapply/|confirmemail", re.I)


def _url_pulito(url: str) -> str:
    """Toglie i parametri di tracciamento più comuni, tenendo quelli che identificano l'annuncio (jk, id…)."""
    p = urlparse(url)
    tieni = [(k, v) for k, v in parse_qsl(p.query) if not re.match(r"utm_|trk|refId|trackingId|from|tk$|alid|ref$", k, re.I)]
    return p._replace(query=urlencode(tieni), fragment="").geturl()


_RE_PRESSO = re.compile(r"^(.{8,140}?)\s+(?:presso|bei|at)\s+(.{2,80})$", re.I)


def _datore_da_oggetto(oggetto: str, titolo: str, sommario: str) -> str | None:
    """Indeed manda un'email per annuncio con oggetto «<titolo> presso <datore>» (21/11: Coop SOS).
    Vale solo se il titolo è proprio quello del link e il datore compare nel riassunto subito dopo il titolo."""
    m = _RE_PRESSO.match(estrai.pulisci(oggetto or ""))
    if not m or estrai.chiave(m.group(1)) != estrai.chiave(titolo):
        return None
    datore = m.group(2).strip(" !-–")
    if not re.search(r"\b[A-Za-z]\.(?:[A-Za-z]\.?)+$", datore):
        datore = datore.rstrip(" .")  # il punto finale di una sigla resta («S.R.L.», 24/11)
    resto = sommario[len(titolo):] if sommario.lower().startswith(titolo.lower()) else ""
    if not datore or not resto.strip().lower().startswith(datore.lower()):
        return None
    return estrai.nome_leggibile(datore)  # «CITTA' AZZURRA SOC. COOP.» → «Città Azzurra Soc. Coop.» (22/11)


def annunci_da_avviso(pagina: str, parole: list[str], note: dict | None = None, oggetto: str = "") -> list[dict]:
    """Dall'email di un portale (Indeed, LinkedIn…) prende i link agli annunci per infermieri,
    con il blocco di testo intorno (struttura, luogo, compenso) da cui il Radar estrae i dati."""
    soup = BeautifulSoup(pagina, "html.parser")
    parole = list(parole) + PAROLE_PORTALI
    trovati, visti = [], set()
    for a in soup.find_all("a", href=True):
        titolo = estrai.pulisci(a.get_text(" "))
        if not a["href"].startswith("http") or not (8 <= len(titolo) <= 140) or _RE_RUMORE_LINK.search(titolo):
            continue
        if not estrai.contiene(titolo, parole):
            if note is not None and len(note.setdefault("altri_link", [])) < 12:
                note["altri_link"].append(titolo[:80])
            continue
        blocco = a
        for _ in range(5):
            su = blocco.parent
            if su is None or len(estrai.pulisci(su.get_text(" "))) > 450:
                break
            # il blocco di un annuncio non deve inglobare gli altri annunci dell'email
            altri = [x for x in su.find_all("a", href=True) if x is not a and estrai.contiene(estrai.pulisci(x.get_text(" ")), parole)]
            if altri:
                break
            blocco = su
        intorno = estrai.pulisci(blocco.get_text(" "))
        if _RE_URL_CONFERMA.search(a["href"]) or _RE_CONFERMA.search(intorno[:200]):
            if note is not None:
                note.setdefault("conferme", []).append(titolo[:80])
            continue
        chiave = estrai.chiave(intorno[:160])
        if chiave in visti:
            continue
        visti.add(chiave)
        # Il datore si confronta con il titolo del link così com'è: oggetto e riassunto lo ripetono grezzo
        # («Infermiere P.IVA -(TN) M/F M/F presso CHC ITALY»); il titolo pulito non combacia più (07/12).
        datore = _datore_da_oggetto(oggetto, titolo, intorno)
        titolo = estrai.titolo_leggibile_maiuscolo(titolo)
        if titolo[:1].islower():
            titolo = titolo[:1].upper() + titolo[1:]  # «infermiere/a» del link → «Infermiere/a» (22/11)
        voce = {"titolo": titolo, "url": _url_pulito(a["href"]), "sommario": intorno[:450]}
        if datore:
            voce["datore"] = datore
        trovati.append(voce)
    return trovati


RE_URL = re.compile(r"https?://[^\s<>\"')\]]+")
_RE_URL_INUTILE = re.compile(r"apple\.com|icloud\.com|google\.com/maps|mailto:|\.(?:png|jpe?g|gif)(?:\?|$)", re.I)


def annunci_segnalati(msg) -> list[dict]:
    """Email mandata da Michael all'indirizzo «+radar»: ogni link è un annuncio da seguire.
    Titolo dalla riga del link o dall'oggetto; il testo dell'email fa da riassunto (struttura, luogo, compenso)."""
    testo, pagina = testo_messaggio(msg)
    oggetto = _intestazione(msg.get("Subject")).strip()
    if pagina and len(testo) < 30:
        testo = BeautifulSoup(pagina, "html.parser").get_text("\n")
    righe = [r.strip() for r in testo.replace("\r", "").split("\n")]
    trovati, visti = [], set()
    for i, riga in enumerate(righe):
        for m in RE_URL.finditer(riga):
            url = m.group(0).rstrip(".,;")
            if _RE_URL_INUTILE.search(url) or url in visti:
                continue
            visti.add(url)
            prima = riga[: m.start()].strip(" :-–") or next((r for r in reversed(righe[max(0, i - 3):i]) if r and not RE_URL.search(r)), "")
            titolo = estrai.pulisci(prima) if 8 <= len(estrai.pulisci(prima)) <= 140 else ""
            titolo = titolo or re.sub(r"^(?:fwd?|i|r|re|wg)\s*:\s*", "", oggetto, flags=re.I) or "Annuncio segnalato"
            vicino = " ".join(r for r in righe[max(0, i - 4): i + 5] if r)
            trovati.append({"titolo": titolo[:140], "url": _url_pulito(url),
                            "sommario": estrai.pulisci(f"{oggetto} {vicino}")[:600]})
    return trovati


def oggetto_avviso(msg) -> str:
    """Oggetto leggibile di un'email di un portale, per la diagnostica (avviso con annunci o sola conferma?)."""
    return estrai.pulisci(_intestazione(msg.get("Subject")))[:100]


def avvisi_portali(cfg: dict, oggi: date, registra=print) -> dict[str, list[dict]]:
    """{nome del portale: [candidati]} dagli avvisi arrivati negli ultimi giorni."""
    mittenti = (cfg.get("posta") or {}).get("avvisi_da") or {}
    conto = next((c for c in conti_di_posta() if c["nome"] == "gmail"), None)
    if not mittenti or not conto:
        return {}
    risultati: dict[str, list[dict]] = {}
    try:
        M = imaplib.IMAP4_SSL(conto["host"], 993, timeout=40)
        M.login(conto["utente"], conto["chiave"])
        # «Tutti i messaggi»: così gli avvisi si trovano anche se un filtro di Gmail li archivia o li etichetta.
        tutti = _cartella_speciale(M, "\\All")
        if not (tutti and M.select(f'"{tutti}"', readonly=True)[0] == "OK"):
            M.select("INBOX", readonly=True)
        dal = _data_imap(oggi - timedelta(days=int((cfg.get("posta") or {}).get("giorni_avvisi", 3))))
        for nome, mittente in mittenti.items():
            candidati, note = [], {"email": 0}
            for msg in _messaggi(M, ["SINCE", dal, "FROM", f'"{mittente}"'], 15):
                note["email"] += 1
                if len(note.setdefault("oggetti", [])) < 5:
                    note["oggetti"].append(oggetto_avviso(msg))
                _, pagina = testo_messaggio(msg)
                try:
                    quando = parsedate_to_datetime(msg.get("Date")).date()
                except Exception:
                    quando = oggi
                for c in annunci_da_avviso(pagina, cfg["parole"]["infermiere"], note, estrai.pulisci(_intestazione(msg.get("Subject")))):
                    candidati.append({**c, "pubblicato": quando, "id": estrai.id_annuncio("avviso:" + estrai.chiave(c["sommario"][:120]))})
            risultati[nome] = candidati
            DIAGNOSTICA_AVVISI[nome] = {**note, "annunci": len(candidati), "esempi": [c["sommario"][:200] for c in candidati[:3]]}
        # Annunci segnalati da Michael: email all'indirizzo «nome+radar@gmail.com» (arrivano nella stessa casella).
        locale, dominio = conto["utente"].split("@", 1)
        segnalati, gia = [], set()
        for msg in _messaggi(M, ["SINCE", _data_imap(oggi - timedelta(days=int((cfg.get("posta") or {}).get("giorni_segnalati", 30)))),
                                 "TO", f'"{locale}+radar@{dominio}"'], 60):
            mid = (msg.get("Message-ID") or "").strip()
            if mid in gia:
                continue
            gia.add(mid)
            try:
                quando = parsedate_to_datetime(msg.get("Date")).date()
            except Exception:
                quando = oggi
            for c in annunci_segnalati(msg):
                segnalati.append({**c, "pubblicato": quando, "id": estrai.id_annuncio("segnalato:" + c["url"])})
        if segnalati:
            risultati["Segnalati da Michael"] = segnalati
        DIAGNOSTICA_AVVISI["Segnalati da Michael"] = {"email": len(gia), "annunci": len(segnalati),
                                                       "esempi": [s_["titolo"] for s_ in segnalati[:5]]}
        M.logout()
    except Exception as e:
        registra(f"⚠ Avvisi dei portali: lettura non riuscita ({type(e).__name__})")
    return risultati
