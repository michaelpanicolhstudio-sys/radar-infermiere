"""Invio delle lettere di primo contatto, poche al giorno, e resoconto delle risposte.

Regole:
- parte solo se in config.yaml c'è `invio.attivo: true` e solo nel giro pianificato del mattino;
- al massimo `invio.al_giorno` lettere per giro, con una pausa tra l'una e l'altra;
- mai due volte allo stesso indirizzo; chi ha già ricevuto una lettera (anche inviata a mano) è saltato;
- si usa l'email normale; la PEC solo se la struttura non ha altro (dalla Gmail può essere respinta).
"""
from __future__ import annotations

import hashlib
import os
import json
import re
import smtplib
import time
from datetime import date, timedelta
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

from . import conti, estrai, lettere, motore, posta

ESCLUDI_TIPI = re.compile(r"penitenziar", re.I)
RE_NO = re.compile(r"non\s+(?:abbiamo|cerchiamo|ricerchiamo|necessitiamo|è\s+previst|sono\s+previst|ci\s+avvaliamo|utilizziamo|collaboriamo)|"
                   # «In questo momento non siamo alla ricerca di infermieri» (Endrizzi 09/12)
                   r"non\s+siamo\s+(?:alla|in)\s+(?:ricerca|cerca)|non\s+stiamo\s+(?:cercando|ricercando)|"
                   r"al\s+momento\s+no|non\s+ci\s+sono\s+(?:posizioni|esigenze)|keinen\s+bedarf|derzeit\s+(?:nicht|kein)|"
                   r"leider\s+(?:nicht|kein)|nur\s+(?:angestellt|festangestellt)|"
                   # «Spiacente non poter accogliere la sua richiesta» (Oltradige-Bassa Atesina 27/11)
                   r"spiacent\w*\s+(?:di\s+)?non\s+poter\w*\s+accogliere|non\s+(?:possiamo|potendo)\s+accogliere", re.I)
RE_SI = re.compile(r"(?<!non\s)siamo\s+(?:alla|in)\s+(?:ricerca|cerca)\s+(?:di\s+)?(?:un\w*\s+|nuov\w+\s+)?infermier|siamo\s+interessat|interessat[oi]\s+a|volentieri|saremmo\s+lieti|ben\s+volentieri|abbiamo\s+bisogno|"
                   r"cerchiamo|ricerchiamo|(?<!candidati\s)disponibili\s+a|gerne|interesse\s+an|wir\s+suchen|bedarf\s+besteht|freuen\s+uns", re.I)
RE_LP = re.compile(r"libera\s+profession|libero\s+professionist|partita\s+iva|p\.\s?iva|freiberuf|mwst", re.I)
RE_DIP = re.compile(r"assunzion|tempo\s+(?:in)?determinato|dipendente|contratto\s+di\s+lavoro|anstellung|festanstellung|angestellt", re.I)


def coda(strutture: list[dict], memoria: dict, contatti: dict, cfg: dict, oggi: date) -> list[dict]:
    """Chi deve ancora ricevere la lettera, nell'ordine di invio: prima chi ha un annuncio in libera professione,
    poi le strutture dalla più vicina. Se in config c'è `invio.selezione`, solo quelle strutture e con la lettera breve."""
    selezione = [x.lower() for x in (cfg.get("invio") or {}).get("selezione") or []]
    conosciute = [x.lower() for x in (cfg.get("invio") or {}).get("gia_conosciute") or []]
    dedicate = (cfg.get("invio") or {}).get("dedicate") or {}
    voci = _coda(strutture, memoria, contatti, cfg, oggi)
    if not selezione:
        return voci
    scelte = []
    for v in voci:
        if any(x in v["nome"].lower() for x in selezione):
            rif = v["oggetto"].rsplit("Rif. ", 1)[-1].rstrip(")")
            dedicata = next((t for k, t in dedicate.items() if k.lower() in v["nome"].lower()), None)
            if dedicata:
                scelte.append({**v, **lettere.lettera_dedicata(dedicata, rif)})
                continue
            scrivi = lettere.lettera_conosciuta if any(x in v["nome"].lower() for x in conosciute) else lettere.lettera_breve
            scelte.append({**v, **scrivi({"nome": v["nome"], "minuti": v.get("minuti"), "provincia": v.get("provincia")}, rif)})
    return scelte


def fuori_selezione(strutture: list[dict], memoria: dict, contatti: dict, cfg: dict, oggi: date) -> list[dict]:
    """Strutture con un indirizzo mai contattate che restano fuori da `invio.selezione`, dalla più vicina.
    Servono solo a dirlo nell'app (07/12: la coda vuota diceva «tutte contattate», ma ne mancavano 58);
    non entrano mai in coda da sole: la selezione la decide Michael."""
    selezione = [x.lower() for x in (cfg.get("invio") or {}).get("selezione") or []]
    if not selezione:
        return []
    return [v for v in _coda(strutture, memoria, contatti, cfg, oggi)
            if v["origine"] == "struttura" and not any(x in v["nome"].lower() for x in selezione)]


def _provincia(comune: str | None) -> str | None:
    """Provincia (TN/BZ) di un comune, da data/comuni.csv; None se non lo conosciamo."""
    if not comune:
        return None
    import csv
    try:
        with open(motore.RADICE / "data" / "comuni.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                nomi = [r["nome"]] + [x.strip() for x in (r.get("altri_nomi") or "").split(";") if x.strip()]
                if comune.strip().lower() in (n.lower() for n in nomi):
                    return (r.get("provincia") or "").strip() or None
    except OSError:
        return None
    return None


def _coda(strutture: list[dict], memoria: dict, contatti: dict, cfg: dict, oggi: date) -> list[dict]:
    gia = {x.lower() for c in contatti.values() if c.get("inviata_il") for x in c.get("a", [])}
    voci, visti = [], set()
    modello = cfg.get("email_contatto") or {}
    for a in sorted(memoria.values(), key=lambda a: -a.get("punteggio", 0)):
        # Per un annuncio la PEC è il canale delle domande, non delle informazioni (ASUIT SLP 17/26, 30/11).
        indirizzo = (a.get("email") or "").lower()
        if not indirizzo or not motore.e_piva(a) or not motore.aperto(a, oggi, cfg) or motore.sparito(a, oggi) or a.get("doppione_di"):
            continue
        if indirizzo in gia or indirizzo in visti or (contatti.get(a["id"]) or {}).get("inviata_il"):
            continue
        visti.add(indirizzo)
        voci.append({"chiave": a["id"], "nome": a.get("datore") or a["titolo"], "a": indirizzo, "via_pec": False,
                     "minuti": a.get("minuti"), "provincia": "BZ" if a.get("in_tedesco") else _provincia(a.get("zona")), "origine": "annuncio", **lettere.lettera_annuncio(a, modello, posta.rif(a["id"]))})
    for s in strutture:
        indirizzo = (s.get("email") or s.get("pec") or "").lower()
        if not indirizzo or ESCLUDI_TIPI.search(s.get("tipo") or "") or s.get("non_scrivere"):
            continue
        if indirizzo in gia or indirizzo in visti or (contatti.get(s["chiave"]) or {}).get("inviata_il"):
            continue
        visti.add(indirizzo)
        voci.append({"chiave": s["chiave"], "nome": s["nome"], "a": indirizzo, "via_pec": not s.get("email"),
                     "minuti": s.get("minuti"), "provincia": s.get("provincia"), "origine": "struttura", **lettere.lettera(s, s["rif"])})
    return voci


def data_prevista(posizione: int, oggi: date, al_giorno: int, attivo: bool) -> str | None:
    if not attivo or al_giorno <= 0:
        return None
    return (oggi + timedelta(days=1 + posizione // al_giorno)).isoformat()


def invia(voci: list[dict], contatti: dict, cfg: dict, oggi: date, registra=print,
          forza: bool = False, massimo: int | None = None) -> list[dict]:
    regole = cfg.get("invio") or {}
    utente = os.environ.get("GMAIL_USER", "").strip()
    chiave = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    if not ((regole.get("attivo") or forza) and utente and chiave):
        return []
    inviate = []
    try:
        smtp = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=40)
        smtp.login(utente, chiave)
    except Exception as e:
        registra(f"⚠ Lettere non inviate: accesso a Gmail non riuscito ({type(e).__name__})")
        return []
    try:
        for v in voci[: massimo if massimo is not None else int(regole.get("al_giorno", 12))]:
            msg = EmailMessage()
            msg["Subject"] = v["oggetto"]
            msg["From"] = formataddr((regole.get("mittente") or "Michael Panico", utente))
            msg["To"] = v["a"]
            msg["Message-ID"] = make_msgid(domain=utente.split("@")[-1])
            msg.set_content(v["testo"])
            try:
                smtp.send_message(msg)
            except Exception as e:
                registra(f"⚠ Lettera a {v['nome']} non inviata ({type(e).__name__})")
                continue
            contatti[v["chiave"]] = {**contatti.get(v["chiave"], {}), "inviata_il": oggi.isoformat(), "a": [v["a"]],
                                     "via": "gmail", "rif": v["oggetto"].rsplit("Rif. ", 1)[-1].rstrip(")"),
                                     "automatica": True, "risposte": (contatti.get(v["chiave"]) or {}).get("risposte", [])}
            inviate.append(v)
            time.sleep(float(regole.get("pausa_secondi", 20)))
    finally:
        try:
            smtp.quit()
        except Exception:
            pass
    registra(f"• Lettere di primo contatto inviate oggi: {len(inviate)}")
    return inviate


def rispondi(contatti: dict, rif: str, testo: str, oggi: date, cfg: dict, registra=print, allegato: str = "") -> bool:
    """Risponde una volta, su richiesta esplicita di Michael, all'ultima risposta ricevuta dal contatto con quel Rif.
    Stessa conversazione (Re: + In-Reply-To). Il testo arriva dall'avvio a mano del workflow, non sta nel repository.
    Se il contatto non ha mai risposto manda un solo sollecito all'indirizzo della lettera (mai alla PEC)."""
    utente = os.environ.get("GMAIL_USER", "").strip()
    chiave_gmail = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    chiave = next((k for k, v in contatti.items() if v.get("rif") == rif.strip()), None)
    if not (utente and chiave_gmail and chiave and testo.strip()):
        registra(f"⚠ Risposta non inviata: contatto {rif} non trovato o testo vuoto")
        return False
    voce = contatti[chiave]
    impronta = hashlib.sha256(estrai.chiave(testo).encode()).hexdigest()[:16]   # solo un'impronta: il testo non si salva
    if any(m.get("impronta") == impronta for m in voce.get("mie_risposte", [])):
        registra("⚠ Risposta già inviata: non la rimando")
        return False
    if voce.get("risposte"):
        ultima = sorted(voce["risposte"], key=lambda r: r.get("data") or "")[-1]
        oggetto = ultima.get("oggetto") or ""
        oggetto = oggetto if oggetto.lower().startswith(("r:", "re:")) else "Re: " + oggetto
        destinatario, sollecito = ultima["da"], False
    else:
        # Sollecito (dal 09/12, chiesto da Michael): chi non ha mai risposto riceve UN solo promemoria,
        # allo stesso indirizzo della lettera, solo con l'avvio a mano e mai sulla PEC (le PEC le manda lui).
        ultima = {}
        indirizzi = [x for x in voce.get("a") or [] if "pec" not in x.lower()]
        if not voce.get("inviata_il") or not indirizzi or voce.get("via") == "pec":
            registra(f"⚠ Sollecito non inviato: {rif} senza lettera inviata o solo PEC")
            return False
        if any(m.get("sollecito") for m in voce.get("mie_risposte", [])):
            registra(f"⚠ Sollecito non inviato: {rif} ha già avuto il suo sollecito")
            return False
        destinatario, sollecito = indirizzi[0], True
        oggetto = f"Infermiere libero professionista – promemoria (Rif. {voce.get('rif') or rif.strip()})"
    msg = EmailMessage()
    msg["Subject"] = oggetto
    msg["From"] = formataddr(((cfg.get("invio") or {}).get("mittente") or "Michael Panico", utente))
    msg["To"] = destinatario
    msg["Message-ID"] = make_msgid(domain=utente.split("@")[-1])
    if ultima.get("mid"):
        msg["In-Reply-To"] = ultima["mid"]
        msg["References"] = ultima["mid"]
    msg.set_content(testo.strip())
    if allegato:
        # Solo file della cartella data/allegati (es. il CV), mai altro.
        percorso = (motore.RADICE / "data" / "allegati" / Path(allegato).name)
        if not percorso.is_file():
            registra(f"⚠ Risposta non inviata: allegato {Path(allegato).name} non trovato")
            return False
        tipo = "pdf" if percorso.suffix.lower() == ".pdf" else "octet-stream"
        msg.add_attachment(percorso.read_bytes(), maintype="application", subtype=tipo, filename=percorso.name)
    try:
        smtp = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=40)
        smtp.login(utente, chiave_gmail)
        smtp.send_message(msg)
        smtp.quit()
    except Exception as e:
        registra(f"⚠ Risposta non inviata ({type(e).__name__})")
        return False
    voce.setdefault("mie_risposte", []).append({"data": oggi.isoformat(), "a": destinatario, "impronta": impronta,
                                               **({"allegato": Path(allegato).name} if allegato else {}),
                                               **({"sollecito": True} if sollecito else {})})
    registra(f"{'Sollecito' if sollecito else 'Risposta'} inviat{'o' if sollecito else 'a'} a {destinatario}")
    return True


# --------------------------------------------------------------------------
# Resoconto delle risposte
# --------------------------------------------------------------------------

# Lettura dell'esito, tarata sulle risposte vere del 17-19/11 classificate da Michael (data/esiti.json).
RE_DA_FARE = re.compile(r"compilare\s+(?:l['’]\s*)?(?:apposit[oa]\s+)?(?:modulo|scheda|domanda)|modulo\s+(?:di\s+domanda\s+)?da\s+compilare|"
                        r"formular\s+aus(?:zu)?f[üu]ll", re.I)
RE_SI_FORTE = re.compile(r"colloqui|vederci|incontrarci|(?<!non\s)stiamo\s+(?:ancora\s+)?cercando|(?<!non\s)ancora\s+cercando|"
                         r"difficolt[àa]\s+a\s+(?:reperire|trovare)|vorstellungsgespr[äa]ch|kennenlern", re.I)
RE_NO_ORA = re.compile(r"non\s+(?:abbiamo|vi\s+è|c['’]\s*è|ci\s+sono|si\s+ravvisa)\s+(?:al\s+momento\s+)?(?:la\s+|alcun[ao]?\s+)?(?:necessit|bisogno|esigenz)|"
                       r"al\s+completo|copert[oi]\s+da\s+personale|non\s+(?:è|e)\s+(?:una\s+struttura\s+)?sanitaria|non\s+sanitari[ao]", re.I)
# «Le strutture non hanno questo tipo di rapporto lavorativo» (Oltradige-Bassa Atesina 27/11): non usano la libera professione.
RE_NO_DEFINITIVO = re.compile(r"non\s+sanitari[ao]|non\s+(?:è|e)\s+(?:una\s+struttura\s+)?sanitaria|non\s+collaboriamo|"
                              r"non\s+(?:hanno|abbiamo|prevediamo|prevedono|attiviamo|utilizziamo)\s+(?:attualmente\s+|al\s+momento\s+)?"
                              r"(?:questo|questa|tale|tali|questi|queste)\s+(?:tipo|tipi|tipologi\w+|form\w)\s+(?:di\s+)?(?:rapport|collaborazion|contratt|incaric)|"
                              r"non\s+(?:ci\s+avvaliamo|utilizziamo)\s+(?:di\s+)?(?:liberi|libero|infermieri)", re.I)
# 16/12 Borgo: rifiuto dopo il colloquio.
RE_RIFIUTO = re.compile(r"\bmi\s+dispiace\s+(?:informar|comunicar|dover\w*\s+comunicar)\w*|\bsiamo\s+spiacenti\s+di\s+(?:informar|comunicar)|"
                        r"\bnon\s+(?:sarà|sara|è|e|risulta)\s+(?:al\s+momento\s+)?possibile\s+(?:avviare|attivare|instaurare|iniziare|procedere\s+con)"
                        r"[^.!?\n]{0,30}?(?:collaborazion|rapport|incaric)", re.I)
# 23/12 Campagnola: dopo il rifiuto di Michael (21/12) la coordinatrice scrive «La ringrazio per avermi comunicato la sua
# decisione e per il tempo dedicato al colloquio… le motivazioni che l'hanno portata a declinare la proposta»: è la presa
# d'atto di un no di Michael, non un sì (la parola «colloquio» parla di quello già fatto).
RE_PRESA_ATTO_RIFIUTO = re.compile(r"\b(?:comunicato|comunicarmi|comunicarci|informat[oa]\w*|fatto\s+sapere)\s+(?:la\s+)?(?:sua|tua)\s+decisione|"
                                   r"\bprendo\s+atto\s+della\s+(?:sua|tua)\s+(?:decisione|rinuncia|scelta)|\b(?:sua|tua)\s+rinuncia\b|"
                                   r"\bportat[oa]\s+a\s+(?:declinare|rinunciare|rifiutare)|\b(?:ha|hai)\s+(?:deciso\s+di\s+)?(?:declinat|rinunciat|rifiutat)\w*", re.I)
# «Terremo (in debita considerazione / presente) la Sua disponibilità / candidatura» (Cristani 24/11).
RE_TERREMO = re.compile(r"\bterr(?:emo|ò|o)\s+(?:comunque\s+)?(?:in\s+(?:debita\s+|dovuta\s+)?considerazione|presente|conto)[^.!?\n]{0,40}?"
                        r"(?:disponibilit|candidatur|propost|curricul|nominativ)", re.I)
RE_CV = re.compile(r"curricul|\bcv\b|lebenslauf", re.I)
# 09/12: «Ci faremo vivi noi in caso di necessità» (Solatrix), «non abbiamo necessità, ma ci teniamo in contatto» (Malè):
# ora no, ma la porta resta aperta.
RE_PORTA_APERTA = re.compile(r"\bci\s+faremo\s+viv[io]|\bnon\s+esiter\w*\s+a\s+(?:ri)?contattar|"
                             r"\bqualora\s+(?:in\s+futuro\s+)?(?:dovessero|dovesse)\s+(?:presentarsi|esserci|nascere)|\b(?:ci\s+)?(?:teniamo|terremo|restiamo|rimaniamo)\s+in\s+contatto|"
                             r"\b(?:la|vi|ti)\s+(?:ri)?contatter(?:emo|ò)\s+(?:noi\s+)?(?:in\s+caso\s+di|se|qualora|appena)|"
                             r"\bin\s+caso\s+di\s+(?:future\s+)?(?:necessit|bisogno|esigenz)|\bmelden\s+uns\b", re.I)
# Una richiesta del CV è un passo per Michael (Città Azzurra, Griesfeld 23/11); «averci inviato il CV» no.
RE_CHIEDE_CV = re.compile(r"(?:\binviar\w*|\binvii\b|\bmandar\w*|\bmandi\b|\btrasmetter\w*|\btrasmetta\b|\bgir[ai]\b|\ballegar\w*|"
                          r"\bl['’]\s*invio\s+d|\bschicken|\bzusenden|\bübermitteln)[^.?!\n]{0,60}?(?:curricul|\bcv\b|lebenslauf)", re.I)
# Chi chiede il numero per sentirsi al telefono aspetta Michael (Residenza Molino 26/11); «può chiamarci al …» no.
RE_CHIEDE_TEL = re.compile(r"(?:recapito|numero|contatto)\s+(?:di\s+)?telefonic\w*|(?:recapito|numero|contatto)\s+(?:di\s+)?telefono|"
                           r"(?:suo|sua|vostro|un)\s+(?:numero|recapito)\b[^.?!\n]{0,30}?(?:telefon|cellular|sentir)|telefonnummer|handynummer", re.I)
# 10/12 Città Azzurra: «La ringrazio per l'invio del curriculum vitae» non chiede il CV: lo ringrazia.
RE_GRAZIE_PRIMA = re.compile(r"grazi\w*|ringrazi\w*|ricevut\w*|per\s+aver\w*|danke|erhalten", re.I)


def chiede_cv(testo: str) -> bool:
    """La risposta chiede il CV (e non ringrazia per averlo ricevuto)."""
    return any(not RE_GRAZIE_PRIMA.search(testo[max(0, m.start() - 30):m.start()]) for m in RE_CHIEDE_CV.finditer(testo))


# 10/12 Città Azzurra: «Saremmo lieti di organizzare un colloquio conoscitivo la prossima settimana. Le chiedo se avrebbe
# disponibilità per un incontro»: vogliono un colloquio e aspettano che Michael dica quando può.
RE_CHIEDE_DISP = re.compile(r"(?:chied\w*|indic\w*|comunic\w*|far\w*\s+sapere|segnal\w*)[^.?!\n]{0,40}?disponibilit[àa]"
                            r"[^.?!\n]{0,40}?(?:colloqui|incontr|vederci|conoscerci)|"
                            r"(?:quando|quali\s+giorn\w*|che\s+giorn\w*)[^.?!\n]{0,40}?(?:potrebbe|può|sarebbe|preferisce)\b[^.?!\n]{0,40}?"
                            r"(?:colloqui|incontr|venire|passare)|"
                            r"wann\s+(?:hätten|haben)\s+sie\s+zeit", re.I)
# 30/12 Stella Montis: «se per Lei va bene, potremmo incontrarci il 7 gennaio» e l'elenco dei primi turni: è una proposta che
# aspetta il sì di Michael, non un appuntamento già fissato.
RE_CHIEDE_CONFERMA = re.compile(r"\bse\s+(?:per\s+(?:lei|te|voi)\s+)?(?:le|ti|vi)?\s*va\s+bene|\bse\s+(?:è|e['’]?)\s+d['’]\s*accordo|"
                                r"(?:attendo|attendiamo|aspetto|aspettiamo|in\s+attesa\s+d\w*)\s+(?:(?:una|sua|tua|vostra|cortese|gentile)\s+)*conferma|"
                                r"\b(?:mi|ci)\s+(?:faccia|fai|fate)\s+sapere\s+se|\bpu(?:ò|o'|oi)\s+confermar|\bconfermi\b|"
                                r"wenn\s+es\s+(?:ihnen|dir)\s+passt|bitte\s+um\s+(?:kurze\s+)?best[äa]tigung", re.I)
RE_RICHIAMA_A_GIORNI = re.compile(r"\b(?:contattar|chiamar|richiamar|ricontattar|sentir)\w*[^.?!\n]{0,30}?"
                                  r"\b(?:oggi|domani|dopodomani|in\s+giornata|a\s+breve|lunedì|martedì|mercoledì|giovedì|venerdì)\b", re.I)
RE_COLLABORA_LP = re.compile(r"(?<!non\s)collabor\w*\s+(?:anche\s+|già\s+)?con\s+(?:gli\s+|degli\s+|dei\s+)?(?:infermier\w*|liberi\s+professionist)", re.I)


def _esito(testo: str, euro_ora) -> str:
    """sì / più avanti / no / da fare / da leggere, come li sceglierebbe Michael leggendo la risposta."""
    if RE_DA_FARE.search(testo):
        return "da fare"
    if RE_NO_DEFINITIVO.search(testo):
        return "no"
    # 16/12 Borgo: «mi dispiace informarLa che… non sarà possibile avviare una collaborazione. La ringrazio per essere venuto
    # al colloquio»: un rifiuto detto chiaro vale più della parola «colloquio» (già fatto).
    if RE_RIFIUTO.search(testo):
        return "più avanti" if (RE_PORTA_APERTA.search(testo) or RE_TERREMO.search(testo)) else "no"
    if RE_PRESA_ATTO_RIFIUTO.search(testo):
        return "no"
    if RE_SI_FORTE.search(testo) or euro_ora:
        return "sì"
    no_ora = RE_NO_ORA.search(testo) or RE_NO.search(testo)
    if no_ora:
        # «Ora no, ma mandi il CV / un'offerta / terremo la sua disponibilità»: resta una porta aperta
        # (Cristani 24/11). «Coperto da personale dipendente» resta un no anche se promettono di ricontattare.
        if RE_CV.search(testo) or re.search(r"offerta\s+per", testo, re.I):
            return "più avanti"
        if (RE_TERREMO.search(testo) or RE_PORTA_APERTA.search(testo)) and not re.search(r"copert[oai]\s+da\s+personale", testo, re.I):
            return "più avanti"
        return "no"
    if RE_COLLABORA_LP.search(testo) or RE_SI.search(testo):
        return "sì"
    # 10/12 Vannetti: «domani si riunirà la commissione per la valutazione del CV. Sarà mia premura contattarla già domani»
    # diventava «più avanti» per la sola parola «CV». Chi annuncia di richiamare a giorni non rimanda: la risposta va letta.
    if RE_RICHIAMA_A_GIORNI.search(testo):
        return "da leggere"
    if RE_PORTA_APERTA.search(testo):
        return "più avanti"
    if RE_CV.search(testo):
        return "più avanti"
    return "da leggere"


# Note legali in fondo alle email: «cancellare subito», «informarci immediatamente» non dicono quando si comincia (23/11).
# Un paragrafo è una nota legale se ne ha almeno due segni («massima riservatezza» da solo è una frase vera, Riva 23/11).
RE_NOTA_LEGALE = re.compile(r"d\.\s?lgs|gdpr|reg(?:olamento)?\.?\s*\(?ue\)?|196/2003|679|privacy|riservat|confidenzial|per\s+errore|"
                            r"destinatari|non\s+stampare|empf(?:ae|ä)nger|irrt(?:ue|ü)mlich|vertraulich|datenschutz", re.I)


def solo_risposta(testo: str) -> str:
    """Il testo scritto dalla struttura: senza il messaggio citato, le note legali e le righe con P.IVA e codice fiscale."""
    testo = posta.taglia_citazione(testo or "")
    paragrafi = [p for p in re.split(r"\n\s*\n", testo) if len({m.group(0).lower() for m in RE_NOTA_LEGALE.finditer(p)}) < 2]
    tenuti = ["\n".join(r for r in p.split("\n") if not re.search(r"\b\d{11}\b", r)) for p in paragrafi]
    return "\n\n".join(p for p in tenuti if p.strip())


def frasi_del_no(testo: str) -> list[str]:
    """18/12 Borgo: le frasi con cui la struttura dice di no (e, se c'è, quella della porta aperta), così come le ha scritte,
    per il passo di un no letto in automatico. Vuota se nessuna frase dice di no."""
    frasi = [f.strip().rstrip(".!").strip() for f in re.split(r"(?<=[.!?])\s+|\n+", solo_risposta(testo)) if f.strip()]
    no = next((f for f in frasi if RE_RIFIUTO.search(f) or RE_NO_DEFINITIVO.search(f) or RE_NO_ORA.search(f) or RE_NO.search(f)), None)
    if not no:
        return []
    porta = next((f for f in frasi if f != no and (RE_PORTA_APERTA.search(f) or RE_TERREMO.search(f))), None)
    return [_corta(f) for f in (no, porta) if f]


def _corta(frase: str, n: int = 200) -> str:
    return frase if len(frase) <= n else frase[:n].rsplit(" ", 1)[0] + "…"


def leggi_esito(testo: str) -> dict:
    """Cosa dice una risposta: esito, tipo di rapporto, compenso, turni, quando."""
    testo = solo_risposta(testo)
    compenso, euro_ora = estrai.estrai_compenso(testo)
    turni = posta.testo_turni_assegnati(posta.turni_assegnati(testo)) or estrai.estrai_turni(testo)[0]
    if not turni:
        parole = []
        # 24/12: gli auguri («buone feste», «auguri per le imminenti festività») e le date («29/12 ore 11:15») non sono turni.
        senza_saluti = re.sub(r"\bbuon\s*(?:pomeriggio|mattino|giorno)\b", " ", estrai._RE_SALUTI.sub(" ", testo), flags=re.I)
        # 24/12 Eremo: «L'ideale per noi è il primo pomeriggio alle 14,30» è l'ora del colloquio, non un turno: in una risposta
        # che parla di colloquio e non di turni, mattina e pomeriggio non contano.
        solo_colloquio = bool(re.search(r"colloqui|appuntament|gespräch|vorstellung", testo, re.I)) \
            and not re.search(r"\bturn[oi]\b|dienst|schicht", testo, re.I)
        # 24/12 sera: anche frase per frase. Città Azzurra «un incontro, indicativamente di mattina o nel primo pomeriggio»
        # (e in un'altra risposta «I turni saranno diurni»), Solatrix «possiamo vederci già oggi pomeriggio alle 14.30»,
        # Cerba «ci sentiamo domattina»: è l'ora di un incontro o di una telefonata, non un turno.
        frasi = re.split(r"(?<=[.!?])\s+|\n\s*\n", senza_saluti)
        per_orari = " ".join(f for f in frasi if re.search(r"\bturn[oi]\b|dienst|schicht", f, re.I) or not re.search(
            r"colloqui|incontr|appuntament|vederci|vedersi|sentiamo|sentirci|risentirci|chiamar|telefon|gespräch|vorstellung|treffen",
            f, re.I))
        # «Centro Diurno» è il nome di un servizio, non l'orario dei turni.
        if re.search(r"\bdiurn[io]\b|tagdienst", re.sub(r"centr[oi]\s+diurn[io]", " ", senza_saluti, flags=re.I), re.I):
            parole.append("diurni")
        for rx, nome in ((r"mattin|frühdienst|früh", "mattina"), (r"pomerigg|spätdienst|spät", "pomeriggio"), (r"nott|nachtdienst|nacht", "notte"),
                         (r"fine\s+settimana|weekend|wochenende|festiv", "fine settimana"),
                         (r"(?<![/.\-\d])\b12\s*ore|12-?stunden", "turni da 12 ore")):
            dove = per_orari if nome in ("mattina", "pomeriggio") else senza_saluti
            if not (solo_colloquio and nome in ("mattina", "pomeriggio")) and re.search(rx, dove, re.I):
                parole.append(nome)
        # Un orario che passa la mezzanotte («N: 21.00-6.10», Molino 27/11) è una notte, anche senza la parola.
        if "notte" not in parole and any(19 <= int(a) <= 23 and 4 <= int(b) <= 8 for a, b in re.findall(
                r"(?<![\d.,:/])(\d{1,2})(?:[.:]\d{2})?\s*[-–]\s*(\d{1,2})(?:[.:]\d{2})?(?![\d.,:/]*\d)", testo)):
            parole.append("notte")
        ore = re.search(r"(\d{1,2})\s*(?:ore|stunden)\s*(?:settimanal|a\s+settimana|pro\s+woche|wöchentlich)", testo, re.I)
        if ore:
            parole.append(f"{ore.group(1)} ore a settimana")
        turni = ", ".join(parole) or None
    esito = _esito(testo, euro_ora)
    rapporto = "libera professione" if RE_LP.search(testo) else ("dipendente" if RE_DIP.search(testo) else None)
    # «subito» da solo non basta: «le rispondo subito» (Borgo, 23/11) non è una data d'inizio.
    # 23/12 Eremo: «Io sarò assente dal 28 dicembre al 3 gennaio» è l'assenza di chi scrive, non da quando si comincia.
    testo_dq = re.sub(r"[^.!?\n]*\b(?:assent[ei]|in\s+ferie|non\s+(?:sarò|saremo|ci\s+sarò)\s+(?:in\s+(?:ufficio|sede)|presente|reperibile)|"
                      r"chius[oi]\s+(?:dal|per)|abwesend|im\s+urlaub)\b[^.!?\n]*", " ", testo, flags=re.I)
    m = re.search(r"(?:da\s+subito|(?:disponibil\w*|inizi\w*|iniziare|cominciare|partire|anche)\s+(?:da\s+)?(?:subito|immediatamente)|"
                  r"decorrenza\s+immediata|ab\s+sofort|da(?:l)?\s+(?:\d{1,2}\s+)?(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|"
                  r"agosto|settembre|ottobre|novembre|dicembre)(?:\s+\d{4})?)", testo_dq, re.I)
    da_quando = m.group(0) if m else None
    # 24/12 Stella Montis: «Partiamo il 08.01 per convenzione e dettagli…» è la data d'inizio (giorno e mese in cifre).
    if not da_quando:
        inizio = posta.data_inizio(testo_dq)
        if inizio:
            g, me = inizio
            da_quando = ("dall'" if g in (8, 11) else "dal ") + f"{g} {_MESI_NOMI[me - 1]}"
    return {"esito": esito, "rapporto": rapporto, "compenso": compenso, "euro_ora": euro_ora, "turni": turni,
            "da_quando": da_quando}


def esiti_manuali(percorso: Path | None = None) -> dict:
    """Esiti e prossimi passi scritti a mano in data/esiti.json (chiave della struttura → esito, prossimo, aggiornato)."""
    percorso = percorso or motore.RADICE / "data" / "esiti.json"
    try:
        dati = json.loads(percorso.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in dati.items() if not k.startswith("_") and isinstance(v, dict)}


_GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
_MESI_NOMI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
              "novembre", "dicembre"]
# 09/12: «proposta una telefonata per definire le condizioni» (Bontempelli) era una proposta di Michael, non fissata;
# «la coordinatrice ha proposto il colloquio per…» invece è loro e resta.
# 11/12 sera: questa regola si chiamava come quella del compenso qui sotto (RE_PROPOSTA_MIA) e la seconda la sostituiva:
# «proposta una telefonata…», «hai chiesto/suggerito un colloquio…» tornavano appuntamenti. Nomi diversi.
RE_PROPOSTA_INCONTRO = re.compile(r"\bhai\s+(?:proposto|chiesto|suggerito)\b|\bproponi\b|\bproporre\b|"
                                  r"(?<!\bha\s)(?<!\bhanno\s)\bpropost[ao]\s+(?:un|una|il|la)\b", re.I)


def incontri_struttura(risposte: list[dict], esito_mano: dict) -> list[dict]:
    """Gli appuntamenti di una struttura: quelli letti nelle risposte e quello scritto a mano, che vale di più.
    18/12 Molino: la risposta diceva la visita medica il 28/12, Michael l'aveva spostata al 29/12 nella sua email
    (che il Radar non legge): scritta a mano, la data letta in automatico dalle risposte fino a quel giorno
    per lo stesso tipo di appuntamento non deve restare accanto a quella giusta."""
    fissati = [(r.get("data") or "", r["incontro"]) for r in risposte or [] if r.get("incontro")]
    mano = incontro_manuale(esito_mano)
    if not (isinstance(mano, dict) and mano.get("data")):
        return [m for _, m in fissati]
    fino = esito_mano.get("aggiornato") or ""
    tipo = cosa_incontro(mano)
    # 23/12 Molino: Selene conferma la visita «per 29/12 ore 11:15», la nota a mano del 18/12 diceva 11:30. Una risposta
    # arrivata dopo la nota, sullo stesso tipo di appuntamento, è più nuova: vince lei e la nota a mano non si mostra.
    if any(quando > fino and cosa_incontro(m) == tipo for quando, m in fissati):
        return [m for quando, m in fissati if not (quando <= fino and cosa_incontro(m) == tipo)]
    return [m for quando, m in fissati
            if m.get("data") != mano["data"] and not (quando <= fino and cosa_incontro(m) == tipo)] + [mano]


def incontro_manuale(mano: dict) -> dict | None:
    """L'appuntamento di un esito scritto a mano: il campo `incontro`, o quello scritto nel passo
    («27/11: al telefono … ha fissato il colloquio per martedì 1/12 alle 11», Cles 27/11), contato dal giorno
    `aggiornato`. Una proposta di Michael non ancora confermata («hai proposto il colloquio…») non è un appuntamento."""
    if not mano:
        return None
    if isinstance(mano.get("incontro"), dict) and mano["incontro"].get("data"):
        return mano["incontro"]
    testo = re.sub(r"^\s*\d{1,2}/\d{1,2}(?:/\d{2,4})?\s*:\s*", "", mano.get("prossimo") or "")
    if not testo or not mano.get("aggiornato"):
        return None
    for frase in re.split(r"(?<=[^\W_]{2}[.!?])\s+", testo):  # «via E. Chini» non chiude la frase
        if RE_PROPOSTA_INCONTRO.search(frase):
            continue
        try:
            trovato = posta.trova_incontro(frase, date.fromisoformat(mano["aggiornato"]))
        except ValueError:
            return None
        # Nei passi a mano le date fino al giorno della nota raccontano cose già successe
        # («Colloquio del 24/11 andato molto bene», «Telefonata del direttore (19/11)»).
        if trovato and trovato["data"] > mano["aggiornato"]:
            return trovato
    return None


# 09/12 (revisione notte): Bontempelli aveva nel resoconto «40 €/h» da «Tariffe da proporre al telefono: 38/40 €/h + 4%»,
# cioè quanto Michael vuole chiedere, non quanto paga la struttura. Le frasi con una proposta di Michael non danno il compenso.
# 11/12 sera: Stella Montis era a «38 €/h» in Contatti e in «Offerte a confronto» da «Al colloquio chiedi: … tariffa
# (riferimento 38 €/h giorno, 40 notti/festivi)»: la tariffa di riferimento di Michael, non la loro. Anche «chiedi» e
# «riferimento» (non «di riferimento», che può essere della struttura) sono frasi di Michael.
RE_PROPOSTA_MIA = re.compile(r"\b(?:chiedi(?:gli|le)?|(?<!\bdi\s)riferimento|"
                             r"da\s+proporre|da\s+chiedere|propost[oaie]\s+da\s+te|hai\s+propost\w*|ho\s+propost\w*|"
                             r"tua\s+proposta|(?:vuoi|puoi)\s+(?:proporre|chiedere))\b", re.I)


def senza_proposte_mie(passo: str) -> str:
    """Il passo scritto a mano senza le frasi dove è Michael a proporre una tariffa."""
    frasi = re.split(r"(?<=[.;!?])\s+", passo)
    return " ".join(f for f in frasi if not RE_PROPOSTA_MIA.search(f))


# 12/12: Cristani - de Luca era prima in «Offerte a confronto» con «35 €/h · 26 turni», come se da sola bastasse, ma il passo
# dice «budget per circa 8 turni al mese». Se `turni_max_mese` non è scritto, vale il numero di turni al mese del passo
# (in una forbice il più alto); mai le ore al mese, mai una proposta di Michael.
RE_TURNI_MESE = re.compile(r"(?<![\d,.])(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s+turni\s*(?:al|/|a)\s*mese\b", re.I)


# 12/12 sera: Borgo («fissare 8-10 notti di gennaio») e Stella Montis («30-38 ore a settimana») erano in Conti con
# «22 turni» e «26 turni», come se da sole bastassero. Valgono anche le notti di un mese («al mese» o col nome del mese)
# e le ore a settimana (in una forbice la più alta), convertite in turni del mese: ore × 52 / 12 / ore del turno, per difetto.
# Mai un minimo («minimo/almeno 20 ore a settimana»), mai «10 notti da 9 h» senza mese.
_MESI = "gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre"
RE_NOTTI_MESE = re.compile(rf"(?<![\d,.])(\d{{1,2}})(?:\s*[-–]\s*(\d{{1,2}}))?\s+notti\s+(?:al\s+mese|/\s*mese|(?:di|a|per)\s+(?:{_MESI}))\b", re.I)
RE_ORE_SETTIMANA = re.compile(r"(?<![\d,.])(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s*(?:ore|h)\s*(?:a|alla|per|/)\s*settimana\b", re.I)
RE_MINIMO = re.compile(r"\b(?:minimo|almeno|min\.?)(?:\s+(?:di|da))?\s*$", re.I)


def turni_mese_dal_passo(passo: str, ore_turno: float = 8) -> int | None:
    testo = senza_proposte_mie(passo or "")
    m = RE_TURNI_MESE.search(testo) or RE_NOTTI_MESE.search(testo)
    if m:
        return int(m.group(2) or m.group(1))
    for m in RE_ORE_SETTIMANA.finditer(testo):
        if RE_MINIMO.search(testo[max(0, m.start() - 15):m.start()]):
            continue
        ore = int(m.group(2) or m.group(1))
        return int(ore * 52 / 12 / (ore_turno or 8)) or None
    return None


# 12/12: in Contatti Città Azzurra diceva «Passo scritto il 10/12: 10/12: Simone Moser…»: la data con cui comincia
# il passo, se è la stessa, si scrive una volta.
# 02/01: Stella Montis propone il 7/01 «la consegna delle chiavi e della divisa e … i primi sovraturni»: non è un colloquio.
# Un appuntamento la cui frase parla di chiavi, divisa o badge senza nominare un colloquio è un «incontro».
RE_INCONTRO_PRATICO = re.compile(r"\b(?:chiavi|divis[ae]|badge|Dienstkleidung|Schlüssel)\b", re.I)


def cosa_incontro(inc: dict) -> str:
    """«telefonata», «visita medica», «incontro» (chiavi, divisa: 02/01 Stella Montis) o «colloquio»
    (18/12: la visita dal medico competente di Molino)."""
    if inc.get("tipo") in ("telefonata", "visita medica", "incontro", "prova della divisa"):
        return inc["tipo"]
    frase = inc.get("frase") or ""
    if RE_INCONTRO_PRATICO.search(frase) and not re.search(r"colloqui|vorstellungsgespr", frase, re.I):
        return "incontro"
    return "colloquio"


def passo_scritto(giorno_iso: str, testo: str) -> str:
    g, m = int(giorno_iso[8:10]), int(giorno_iso[5:7])
    testo = re.sub(rf"^0?{g}\s*/\s*0?{m}(?:\s*/\s*(?:20)?\d\d)?\s*:\s*", "", testo or "")
    return f"Passo scritto il {giorno_iso[8:10]}/{giorno_iso[5:7]}: {testo}"


def resoconto(strutture: list[dict], memoria: dict, contatti: dict, cfg: dict, oggi: date | None = None,
              ora: str | None = None) -> list[dict]:
    """ora: «HH:MM» di Roma quando il resoconto è per oggi; le date proposte per oggi a un'ora già passata contano come passate."""
    oggi = oggi or date.today()
    nomi = {s["chiave"]: s for s in strutture}
    par = conti.parametri(cfg)
    manuali = esiti_manuali()
    righe = []
    for chiave, c in contatti.items():
        if not c.get("inviata_il"):
            continue
        s = nomi.get(chiave) or {}
        a = memoria.get(chiave) or {}
        risposte = c.get("risposte") or []
        ultima = risposte[-1] if risposte else None
        # Ogni risposta si pulisce da sola: tagliare la citazione sul testo unito perderebbe le risposte dopo la prima.
        esito = leggi_esito("\n\n".join(solo_risposta(r.get("testo") or "") for r in risposte)) if risposte else {}
        # 09/12: Solatrix e Malè restavano «sì» per le prime risposte («possiamo vederci») anche dopo un «ora no» nuovo.
        # Se l'ultima risposta da sola dice qualcosa di chiaro, l'esito è il suo; altrimenti valgono tutte insieme.
        if len(risposte) > 1:
            esito_ultima = leggi_esito(ultima.get("testo") or "")["esito"]
            if esito_ultima != "da leggere":
                esito = {**esito, "esito": esito_ultima}
        incontro = next((r["incontro"] for r in reversed(risposte) if r.get("incontro")), None)
        mano = manuali.get(chiave) or {}
        mano_prima = mano
        if mano and ultima and ultima.get("data", "") > mano.get("aggiornato", ""):
            mano = {}  # la struttura ha scritto di nuovo: l'esito scritto a mano va riletto
        mie = c.get("mie_risposte") or []
        riga = {"chiave": chiave, "nome": estrai.nome_da_mostrare(s.get("nome")) or a.get("datore") or a.get("titolo") or chiave,
                "comune": s.get("comune") or a.get("zona"), "minuti": s.get("minuti", a.get("minuti")), "km": s.get("km", a.get("km")),
                "inviata_il": c["inviata_il"], "risposta_il": ultima.get("data") if ultima else None,
                "esito": esito.get("esito") or "in attesa", "rapporto": esito.get("rapporto"),
                "compenso": esito.get("compenso"), "euro_ora": esito.get("euro_ora"), "turni": esito.get("turni"),
                "da_quando": esito.get("da_quando"), "incontro": incontro, "netto_ora": None, "turni_obiettivo": None,
                "mia_risposta_il": mie[-1].get("data") if mie else None, "prossimo": mano.get("prossimo"),
                "aggiornato": mano_prima.get("aggiornato")}
        if mano.get("esito"):
            riga["esito"] = mano["esito"]
        # 21/12 Borgo: il 20/12 Michael ha segnato «no» dall'app desktop (solo esito e data) e Contatti mostrava «No» con il
        # passo del 10/12 «fissare 8-10 notti di gennaio … = 3.600 €». Un passo con una data più vecchia del «no» non vale più.
        if mano.get("esito") == "no" and mano.get("prossimo") and mano.get("aggiornato"):
            d_passo = re.match(r"\s*(\d{1,2})\s*/\s*(\d{1,2})(?:\s*/\s*(?:20)?\d\d)?\s*:", mano["prossimo"])
            agg = date.fromisoformat(mano["aggiornato"])
            try:
                quando_passo = date(agg.year, int(d_passo.group(2)), int(d_passo.group(1))) if d_passo else None
            except ValueError:
                quando_passo = None
            if quando_passo and quando_passo > agg:  # «28/12:» scritto prima di un «no» del 5/01
                quando_passo = quando_passo.replace(year=agg.year - 1)
            if quando_passo and quando_passo < agg:
                frasi = frasi_del_no(ultima.get("testo") or "") if ultima else []
                riga["prossimo"] = (f"{mano['aggiornato'][8:10]}/{mano['aggiornato'][5:7]}: esito «no»."
                                    + (f" Ultima risposta ({ultima['data'][8:10]}/{ultima['data'][5:7]}): "
                                       + "; ".join(f"«{f}»" for f in frasi) + "." if frasi else "")
                                    + f" Il passo del {int(d_passo.group(1)):02d}/{int(d_passo.group(2)):02d} non vale più.")
        for campo in ("da_quando", "turni", "rapporto", "compenso", "euro_ora", "comune", "km", "minuti"):
            if mano.get(campo):
                riga[campo] = mano[campo]
        # 12/12 sera: Stella Montis aveva «37-38 €/h» ma `euro_ora` 38 scritto a mano, e Conti e Planner contavano 38.
        # Se il compenso scritto a mano è una forbice, per i conti vale il numero più basso (regola del 09/12).
        if mano.get("compenso") and mano.get("euro_ora"):
            mostra, basso = estrai.estrai_compenso(senza_proposte_mie(str(mano["compenso"])))
            if basso and "–" in (mostra or "") and basso < float(mano["euro_ora"]):
                riga["euro_ora"] = basso
        if incontro_manuale(mano):
            riga["incontro"] = incontro_manuale(mano)
        # 10/12 sera, Città Azzurra: l'esito a mano del 10/12 («Aspetta data e ora») vinceva sulle risposte arrivate lo stesso
        # giorno più tardi («Possiamo fare … alle ore 11? Il giorno 16?»): le date non hanno l'ora, quindi non si sa chi viene prima.
        # Se una risposta dello stesso giorno porta un appuntamento futuro che il passo a mano non nomina, il passo lo dice.
        elif mano.get("prossimo") and incontro and incontro.get("data", "") >= oggi.isoformat():
            r_inc = next(r for r in reversed(risposte) if r.get("incontro"))
            g_inc = date.fromisoformat(incontro["data"])
            nominato = re.search(rf"(?<!\d)0?{g_inc.day}\s*/\s*0?{g_inc.month}(?!\d)|(?<!\d){g_inc.day}\s+{_MESI_NOMI[g_inc.month - 1]}",
                                 mano["prossimo"], re.I)
            if r_inc.get("data") == mano.get("aggiornato") and not nominato:
                gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
                cosa = cosa_incontro(incontro)
                riga["prossimo"] = (f"Risposta del {gg(r_inc['data'])}: {cosa} di {_GIORNI[g_inc.weekday()]} {gg(incontro['data'])}"
                                    + (f" alle {incontro['ora']}" if incontro.get("ora") else "")
                                    + f" (letta in automatico: controllala). {passo_scritto(mano['aggiornato'], mano['prossimo'])}")
        # 01/12 sera (Michael: «nel resoconto metti anche il prezzo pattuito»): il compenso detto al telefono o al colloquio
        # spesso è scritto solo nel passo a mano («Tariffa per liberi professionisti 33 €/h», «pagano 38 €/h … per le notti»).
        # Se i campi `compenso`/`euro_ora` mancano, si legge dal passo; solo un importo orario scritto, mai stimato.
        if mano.get("prossimo") and not riga["compenso"] and not riga["euro_ora"]:
            testo_passo, euro = estrai.estrai_compenso(senza_proposte_mie(mano["prossimo"]))
            if euro:
                riga["compenso"], riga["euro_ora"] = testo_passo, euro
        # 30/11 Residenza Molino: «va bene giovedì alle 9.00» sospendeva il «sì» scritto con Michael e la riga tornava
        # «da leggere», senza passo. Se la risposta nuova non dice niente di chiaro, il «sì» / «più avanti» resta
        # e il passo dice cosa è arrivato (l'appuntamento, se c'è).
        # 18/12: Vannetti ha mandato i turni e subito dopo «Benissimo grazie mille»; Molino la data della visita medica e poi
        # «Ho contattato la ditta…». Il passo guardava solo l'ultima risposta e diceva «leggila». Tra le risposte arrivate
        # dopo l'esito a mano vale la più recente che porta qualcosa (appuntamento futuro, turni, cose annunciate).
        utile = ultima
        if mano_prima and not mano and ultima:
            nuove = [r for r in risposte if (r.get("data") or "") > (mano_prima.get("aggiornato") or "")]
            utile = next((r for r in reversed(nuove)
                          if ((r.get("incontro") or {}).get("data") or "") >= oggi.isoformat()
                          or posta.turni_assegnati(r.get("testo") or "") or posta.cose_annunciate(r.get("testo") or "")), ultima)
        if mano_prima and not mano and riga["esito"] == "da leggere" and mano_prima.get("esito") in ("sì", "più avanti"):
            gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
            riga["esito"] = mano_prima["esito"]
            inc = utile.get("incontro")
            if inc and inc.get("data"):
                giorno = date.fromisoformat(inc["data"])
                cosa = cosa_incontro(inc).capitalize()
                maschile = cosa in ("Colloquio", "Incontro")
                if inc["data"] < oggi.isoformat():
                    # 31/12 Molino: dopo una risposta nuova senza novità il passo diceva ancora «Visita medica fissata per
                    # martedì 29/12» a visita fatta. Un appuntamento passato si dice passato.
                    riga["prossimo"] = (f"{gg(utile['data'])}: {cosa} di {_GIORNI[giorno.weekday()]} {gg(inc['data'])}"
                                        + (f" alle {inc['ora']}" if inc.get("ora") else "") + f" (passat{'o' if maschile else 'a'}).")
                else:
                    riga["prossimo"] = (f"{gg(utile['data'])}: {cosa} {'confermato' if maschile else 'fissata' if cosa == 'Visita medica' else 'confermata'} per {_GIORNI[giorno.weekday()]} {gg(inc['data'])}"
                                        + (f" alle {inc['ora']}" if inc.get("ora") else "") + (f" ({inc['luogo']})" if inc.get("luogo") else "")
                                        + " (data letta in automatico: controllala).")
                if posta.turni_assegnati(utile.get("testo") or ""):
                    riga["prossimo"] += " " + passo_turni(utile, oggi)
            elif posta.turni_assegnati(utile.get("testo") or ""):
                riga["prossimo"] = passo_turni(utile, oggi)
            elif posta.cose_annunciate(utile.get("testo") or ""):
                riga["prossimo"] = (f"Nuova risposta del {gg(utile['data'])}: {'; '.join(posta.cose_annunciate(utile.get('testo') or ''))}. "
                                    f"Resta «{mano_prima['esito']}» (letta in automatico: controllala).")
            else:
                riga["prossimo"] = f"Nuova risposta del {gg(ultima['data'])}: leggila (prima era «{mano_prima['esito']}»)."
        # 09/12: dopo l'esito a mano la struttura ha riscritto (Solatrix, Malè) e la riga restava senza passo.
        if mano_prima and not mano and not riga.get("prossimo") and ultima:
            gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
            inc = utile.get("incontro") or {}
            # 10/12 Vannetti: «Sarà mia premura contattarla già domani»: il passo dice quando aspettarsi la chiamata.
            if riga["esito"] == mano_prima.get("esito") and inc.get("data") and inc["data"] >= oggi.isoformat():
                giorno = date.fromisoformat(inc["data"])
                riga["prossimo"] = (f"Nuova risposta del {gg(utile['data'])}: {cosa_incontro(inc)} di {_GIORNI[giorno.weekday()]} {gg(inc['data'])}"
                                    + (f" alle {inc['ora']}" if inc.get("ora") else "") + (f" ({inc['luogo']})" if inc.get("luogo") else "")
                                    + " (letta in automatico: controllala).")
                # 29/12 Stella Montis: l'incontro del 7/01 e i primi turni (8/1 … 20/1) nella stessa email; il passo diceva solo
                # l'incontro. Se la stessa risposta porta anche i turni, il passo li dice.
                if posta.turni_assegnati(utile.get("testo") or ""):
                    riga["prossimo"] += " " + passo_turni(utile, oggi)
            elif riga["esito"] == mano_prima.get("esito") and posta.turni_assegnati(utile.get("testo") or ""):
                riga["prossimo"] = passo_turni(utile, oggi)
            elif riga["esito"] == mano_prima.get("esito") and posta.cose_annunciate(utile.get("testo") or ""):
                riga["prossimo"] = (f"Nuova risposta del {gg(utile['data'])}: {'; '.join(posta.cose_annunciate(utile.get('testo') or ''))}. "
                                    f"Resta «{riga['esito']}» (letta in automatico: controllala).")
            elif riga["esito"] == "no" == mano_prima.get("esito") and RE_PRESA_ATTO_RIFIUTO.search(solo_risposta(ultima.get("testo") or "")):
                # 23/12 Campagnola: il saluto dopo il no di Michael non è una novità da leggere: resta il suo passo.
                riga["prossimo"] = (f"Nuova risposta del {gg(ultima['data'])}: prendono atto della tua decisione, resta «no». "
                                    + passo_scritto(mano_prima.get("aggiornato") or ultima["data"], mano_prima.get("prossimo") or ""))
            elif riga["esito"] in ("no", "più avanti") and riga["esito"] != mano_prima.get("esito") \
                    and frasi_del_no(ultima.get("testo") or ""):
                # 18/12 Borgo: un no letto in automatico diceva solo «leggila»: il passo riporta le loro parole.
                riga["prossimo"] = (f"Nuova risposta del {gg(ultima['data'])}, letta in automatico come «{riga['esito']}» "
                                    f"(prima era «{mano_prima.get('esito')}»): "
                                    + "; ".join(f"«{f}»" for f in frasi_del_no(ultima.get("testo") or "")) + ". "
                                    + ("Per ora non contarci; se serve, correggi l'esito." if riga["esito"] == "più avanti"
                                       else "Se serve, correggi l'esito."))
            else:
                riga["prossimo"] = (f"Nuova risposta del {gg(ultima['data'])}: leggila (prima era «{mano_prima.get('esito')}»)."
                                if riga["esito"] == mano_prima.get("esito") else
                                f"Nuova risposta del {gg(ultima['data'])}, letta in automatico come «{riga['esito']}» "
                                f"(prima era «{mano_prima.get('esito')}»): leggila e, se serve, correggi l'esito.")
        # 25/12 Stella Montis: «convenzione e dettagli entro prossima settimana» (23/12) restava uguale anche dopo quella
        # settimana, fino al giorno dell'inizio. Passato il termine senza una loro email dopo, il passo dice di chiederla.
        if mano_prima and not mano and utile and riga.get("prossimo") and riga["esito"] in ("sì", "più avanti") \
                and not any((r.get("data") or "") > (utile.get("data") or "") for r in risposte):
            attesa = posta.attesa_scaduta(utile.get("testo") or "", date.fromisoformat(utile["data"]), oggi)
            if attesa:
                fine, gg = date.fromisoformat(attesa["entro"]), (lambda iso: f"{iso[8:10]}/{iso[5:7]}")
                inizio = attesa["inizio"] if attesa["inizio"] and attesa["inizio"] > oggi.isoformat() else None
                termine = (f"La settimana indicata è finita {_GIORNI[fine.weekday()]} {gg(attesa['entro'])}"
                           if "settimana" in (posta.RE_CONVENZIONE.search(posta.taglia_citazione(utile.get("testo") or "")).group(2).lower())
                           else f"Il termine indicato è passato ({_GIORNI[fine.weekday()]} {gg(attesa['entro'])})")
                riga["prossimo"] += (f" {termine} e il Radar non vede una loro email dopo il {gg(utile['data'])} (vede solo la casella "
                                     f"del Radar). Se ti è già arrivata dalla tua casella, scrivilo con Claude. Altrimenti chiedi "
                                     f"{attesa['cosa']}" + (f" prima di iniziare {'l' + chr(39) if int(attesa['inizio'][8:10]) in (1, 8, 11) else 'il '}"
                                                            f"{int(attesa['inizio'][8:10])}/{attesa['inizio'][5:7]}" if inizio else "") + ".")
                riga["attesa_scaduta"] = True
        # 19/12 sera, Vannetti: dopo i turni del 18/12 l'esito «sì» restava, ma compenso (33 €/h) e ore scritti a mano
        # sparivano con l'esito sospeso: Conti → «Offerte a confronto» e Planner perdevano proprio l'unica struttura con i
        # turni di gennaio. Se l'esito a mano resta, restano anche i suoi dati, salvo quelli che la risposta nuova dice da sé.
        mano_conti = mano
        if mano_prima and not mano and riga["esito"] == mano_prima.get("esito"):
            mano_conti = mano_prima
            for campo in ("rapporto", "compenso", "euro_ora", "turni", "da_quando"):
                if not riga.get(campo) and mano_prima.get(campo):
                    riga[campo] = mano_prima[campo]
            if riga.get("compenso") == mano_prima.get("compenso") and mano_prima.get("compenso") and mano_prima.get("euro_ora"):
                mostra, basso = estrai.estrai_compenso(senza_proposte_mie(str(mano_prima["compenso"])))
                if basso and "–" in (mostra or "") and basso < float(mano_prima["euro_ora"]):
                    riga["euro_ora"] = basso
        # 21/11 Casa Laner: «Tocca a te» restava anche dopo la risposta di Michael. Se lui ha scritto dopo
        # che il passo «da fare» è stato deciso (o dopo l'ultima risposta della struttura), ora tocca a loro.
        riferimento = mano.get("aggiornato") if mano else (ultima.get("data") if ultima else None)
        if riga["esito"] == "da fare" and riga["mia_risposta_il"] and riferimento and riga["mia_risposta_il"] > riferimento:
            gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
            riga["esito"] = "hai risposto"
            riga["prossimo"] = f"Hai risposto il {gg(riga['mia_risposta_il'])}: ora tocca a loro." + (
                " " + passo_scritto(riferimento, riga["prossimo"]) if riga.get("prossimo") else "")
        # 24/11: chi chiede il CV aspetta Michael. Senza un esito scritto a mano: «Tocca a te» finché lui non risponde,
        # poi «Hai risposto» (le sue risposte partono sempre sull'ultima email della struttura, anche lo stesso giorno).
        # 26/11: lo stesso vale per chi chiede un recapito telefonico (Molino); se il CV era già partito prima
        # verso un altro indirizzo (Avio: info@ il 18/11, poi lo chiede la coordinatrice), il passo lo dice.
        testo_ultima = solo_risposta(ultima.get("testo") or "") if ultima else ""
        vuole_cv, chiede_tel = chiede_cv(testo_ultima), bool(RE_CHIEDE_TEL.search(testo_ultima))
        # 10/12 Città Azzurra: propongono un colloquio senza data e chiedono quando può: tocca a Michael.
        # 16/12 Campagnola: «Propongo alcune date: Giovedì 17 ore 14, Lunedì 21 ore 10.30»: tocca a Michael sceglierne una.
        # 17/12 Campagnola: il giorno dopo restava «a scelta: lunedì 21/12 alle 10:30. Scegline una» (una data sola), e passate
        # tutte le date la riga tornava «sì», «leggila». Le date passate escono, e il passo dice quante ne restano.
        proposte = posta.date_proposte(testo_ultima, date.fromisoformat(ultima["data"])) if ultima and ultima.get("data") else []
        # 20/12: il giorno stesso conta anche l'ora (il giro del mattino arriva anche dopo le 11).
        a_scelta = [p for p in proposte if p["data"] > oggi.isoformat()
                    or (p["data"] == oggi.isoformat() and not (ora and (p.get("ora") or "99:99") <= ora))]
        # 23/12 Eremo di Arco: «12 gennaio ore 14,30 oppure 14 gennaio ore 14,30», poi lo stesso giorno «Benissimo. … Per il
        # colloquio, lei posteggi…»: Michael ha scelto dalla sua casella (il Radar non la vede) e la riga diceva solo «leggila».
        scelta_fuori = []
        if ultima and not proposte and len(risposte) >= 2 and posta.RE_CONFERMA.match(testo_ultima.lstrip()) \
                and not ultima.get("incontro") and not any((m.get("data") or "") >= (ultima.get("data") or "") for m in mie):
            prec = risposte[-2]
            if prec.get("data") and (date.fromisoformat(ultima["data"]) - date.fromisoformat(prec["data"])).days <= 7:
                scelta_fuori = posta.date_proposte(solo_risposta(prec.get("testo") or ""), date.fromisoformat(prec["data"]))
        if scelta_fuori and not mano and riga["esito"] not in ("no", "da fare", "hai risposto"):
            gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
            quando = lambda p: f"{_GIORNI[date.fromisoformat(p['data']).weekday()]} {gg(p['data'])}"
            parola = posta.RE_CONFERMA.match(testo_ultima.lstrip()).group(0).strip(" ,!.:").capitalize()
            # 24/12 sera: provato nei giorni dopo. Le date restano tutte nella frase (Michael può averne scelta una già passata);
            # una data di oggi conta come passata dopo la sua ora; passate tutte, si chiede com'è andato il colloquio.
            ancora = [p for p in scelta_fuori if p["data"] > oggi.isoformat()
                      or (p["data"] == oggi.isoformat() and not (ora and (p.get("ora") or "99:99") <= ora))]
            passate = [p for p in scelta_fuori if p not in ancora]
            # 01/01 Molino: la proposta era la prova della divisa, non un colloquio, e la conferma diceva «mi trovi sia il 4 che
            # il 5»: vanno bene tutti e due i giorni, Michael non ha scelto nulla.
            un, il_ = posta.cosa_proposta(solo_risposta(risposte[-2].get("testo") or ""))
            com_e = f"com'è andat{'a' if il_.startswith('la ') else 'o'}"
            andato = f"{com_e} {il_}"
            tutti = bool(posta.RE_TUTTI_E_DUE.search(testo_ultima))
            ora_tutti = posta.ora_proposta(scelta_fuori[0]) if len({posta.ora_proposta(p) for p in scelta_fuori}) == 1 else ""
            if tutti and not passate:
                coda = f"passa quello che preferisci{',' + ora_tutti if ora_tutti else ''}."
            elif tutti and ancora:
                coda = (f"se sei passato {' o '.join(quando(p) for p in passate)}, scrivi con Claude {andato}; "
                        f"altrimenti resta {' o '.join(quando(p) + posta.ora_proposta(p) for p in ancora)}.")
            elif tutti:
                coda = f"Le date sono passate: se sei passato per {il_}, scrivi con Claude {com_e}."
            elif not passate:
                coda = "Scrivi con Claude quale, così entra negli appuntamenti."
            elif ancora:
                coda = (f"Se era {' o '.join(quando(p) for p in passate)}, è passato: scrivi con Claude {andato}; "
                        f"se è {' o '.join(quando(p) + posta.ora_proposta(p) for p in ancora)}, scrivilo con Claude, "
                        f"così entra negli appuntamenti.")
            elif il_ == "il colloquio":
                coda = ("Le date sono passate: se sei andato al colloquio, scrivi con Claude com'è andato "
                        "(turni, ore al mese, compenso, da quando).")
            else:
                coda = f"Le date sono passate: se sei passato per {il_}, scrivi con Claude {com_e}."
            riga["esito"] = "da fare"
            riga["date_a_scelta"] = ancora
            # 02/01: con tutti e due i giorni buoni l'appuntamento c'è (manca solo il giorno): va tra gli appuntamenti dell'email.
            riga["date_tutte_buone"], riga["cosa_a_scelta"] = tutti, re.sub(r"^(?:il|la|lo|l')\s*", "", il_)
            proposta = (f"Il {gg(risposte[-2]['data'])} ti hanno proposto {un} a scelta ("
                        + " o ".join(quando(p) + posta.ora_proposta(p) for p in scelta_fuori) + ")")
            if tutti:
                riga["prossimo"] = (f"{proposta} e poi hanno scritto che vanno bene tutti e due i giorni"
                                    + (f": {coda}" if ancora else f". {coda}"))
            else:
                riga["prossimo"] = (f"{proposta} e poi hanno risposto «{parola}»: sembra che tu abbia scelto una data dalla tua "
                                    f"casella, che il Radar non vede. {coda}")
        chiede_quando = (bool(RE_CHIEDE_DISP.search(testo_ultima)) or bool(proposte)) and not (ultima or {}).get("incontro")
        if not mano and ultima and riga["esito"] not in ("no", "da fare", "hai risposto") and chiede_quando:
            gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
            dopo = [m for m in mie if (m.get("data") or "") >= (ultima.get("data") or "")]
            if dopo:
                riga["esito"] = "hai risposto"
                riga["prossimo"] = (f"Hai risposto il {gg(dopo[-1]['data'])}: ora tocca a loro "
                                    f"{'confermare' if proposte else 'fissare'} il colloquio.")
            elif proposte:
                # 31/12 Molino: «il 4 o il 5 gennaio … per provare la divisa, intorno alle 9:00»: non è un colloquio e l'ora è indicativa.
                un, il_ = posta.cosa_proposta(testo_ultima)
                quando = lambda p: f"{_GIORNI[date.fromisoformat(p['data']).weekday()]} {gg(p['data'])}{posta.ora_proposta(p)}"
                quando_ora = lambda p: (f"oggi ({_GIORNI[oggi.weekday()]} {gg(p['data'])}){posta.ora_proposta(p)}"
                                        if p["data"] == oggi.isoformat() else quando(p))
                riga["esito"] = "da fare"
                riga["date_a_scelta"] = a_scelta
                if len(a_scelta) >= 2:
                    riga["prossimo"] = (f"Il {gg(ultima['data'])} ti hanno proposto {un} a scelta: "
                                        f"{' o '.join(quando_ora(p) for p in a_scelta)}. "
                                        f"Scegline una e rispondi alla loro email (non è ancora fissato).")
                elif a_scelta:
                    passate = "l'altra è passata" if len(proposte) == 2 else "le altre sono passate"
                    riga["prossimo"] = (f"Il {gg(ultima['data'])} ti hanno proposto {len(proposte)} date per {il_}: "
                                        f"resta {quando_ora(a_scelta[0])} ({passate}). "
                                        + ("Se vuoi andarci, conferma subito rispondendo alla loro email (non è ancora fissato)."
                                           if a_scelta[0]["data"] == oggi.isoformat() else
                                           "Rispondi alla loro email per confermarla (non è ancora fissato)."))
                else:
                    riga["prossimo"] = (f"Le date proposte il {gg(ultima['data'])} per {il_} "
                                        f"({', '.join(quando(p) for p in proposte)}) sono passate e il Radar non vede una tua risposta "
                                        f"(vede solo quelle mandate dall'app): se {il_} l'hai {'fissata o fatta' if il_.startswith('la ') else 'fissato o fatto'} per conto tuo, "
                                        f"scrivi con Claude l'esito; altrimenti scrivi alla loro email per fissarne un'altra.")
            else:
                riga["esito"] = "da fare"
                riga["prossimo"] = (f"Il {gg(ultima['data'])} ti hanno proposto un colloquio e chiedono quando puoi: "
                                    f"rispondi alla loro email con giorni e orari.")
        if not mano and ultima and riga["esito"] not in ("no", "da fare", "hai risposto") and (vuole_cv or chiede_tel):
            gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
            dopo = [m for m in mie if (m.get("data") or "") >= (ultima.get("data") or "")]
            cv_prima = [m for m in mie if "cv" in (m.get("allegato") or "").lower() and (m.get("data") or "") < (ultima.get("data") or "")]
            if dopo:
                con_cv = any("cv" in (m.get("allegato") or "").lower() for m in dopo)
                riga["esito"] = "hai risposto"
                riga["prossimo"] = f"Hai risposto il {gg(dopo[-1]['data'])}{' con il CV' if con_cv else ''}: ora tocca a loro."
            elif vuole_cv and cv_prima:
                chi = ultima.get("da")
                gia = cv_prima[-1]
                riga["esito"] = "da fare"
                riga["prossimo"] = (f"Ti hanno chiesto il CV il {gg(ultima['data'])}{f' ({chi})' if chi else ''}. L'avevi già mandato il "
                                    f"{gg(gia['data'])}{' a ' + gia['a'] if gia.get('a') else ''}: rispondi a questa email con il CV.")
            else:
                riga["esito"] = "da fare"
                cosa = ("il CV e un recapito telefonico", "con il CV e il tuo numero") if vuole_cv and chiede_tel else \
                       (("il CV", "con il CV") if vuole_cv else ("un recapito telefonico", "con il tuo numero"))
                fatto = "mandato" if vuole_cv and not chiede_tel else "fatto"
                riga["prossimo"] = (f"Ti hanno chiesto {cosa[0]} il {gg(ultima['data'])}: se non l'hai ancora {fatto}, "
                                    f"rispondi alla loro email {cosa[1]}.")
        # 01/12 sera: dopo il colloquio di Cles (1/12 alle 11) il passo scritto il 27/11 diceva ancora «ha fissato il colloquio…
        # Chiedi turni, ore al mese e compenso». Un appuntamento passato senza nulla di nuovo dopo (né un passo a mano dal
        # giorno dell'incontro, né una risposta della struttura) chiede a Michael com'è andato.
        # 01/12 sera (2): la sera stessa del colloquio l'app non chiedeva ancora nulla (il sito si costruisce con la data
        # del giro). Per l'appuntamento di oggi o dei prossimi giorni la domanda è pronta in `domanda_dopo`:
        # l'app la mostra da sola quando, sull'orologio del telefono, l'appuntamento è passato.
        inc = riga.get("incontro") or {}
        if (inc.get("data") and riga["esito"] in ("sì", "più avanti", "in attesa")
                and not (mano and (mano.get("aggiornato") or "") >= inc["data"])
                and not (ultima and (ultima.get("data") or "") > inc["data"])):
            giorno = date.fromisoformat(inc["data"])
            cosa, o = {"telefonata": ("La telefonata", "a"), "visita medica": ("La visita medica", "a"),
                       "incontro": ("L'incontro", "o")}.get(cosa_incontro(inc), ("Il colloquio", "o"))
            # 18/12: dopo la visita dal medico competente non si chiedono compenso e turni, ma come è andata.
            # 02/01: dopo l'incontro per chiavi e divisa (Stella Montis) i turni ci sono già: restano orari, compenso e accordi.
            cosa_scrivere = {"visita medica": "idoneità, inizio dei turni",
                             "incontro": "orari dei turni, compenso, convenzione o contratto"}.get(cosa_incontro(inc), "turni, ore al mese, compenso, da quando")
            domanda = (f"{cosa} di {_GIORNI[giorno.weekday()]} {inc['data'][8:10]}/{inc['data'][5:7]}"
                       + (f" alle {inc['ora']}" if inc.get("ora") else "")
                       + f" è passat{o}: com'è andat{o}? Scrivi con Claude l'esito ({cosa_scrivere}).")
            # 25/12 sera: il giro con email parte verso le 13 di Roma; la visita di Molino (29/12 alle 11:15) sarebbe rimasta
            # «fissata per…» nel «Tocca a te» a visita fatta. Oggi, a ora passata (se si sa che ora è), è passato.
            if inc["data"] < oggi.isoformat() or (ora and inc.get("ora") and inc["data"] == oggi.isoformat() and inc["ora"] <= ora):
                riga["dopo_incontro"], riga["prossimo"] = True, domanda
            else:
                riga["domanda_dopo"] = domanda
        # 24/12 Molino: il 23/12 Denise chiede «carta d'identità, codice fiscale, diploma di laurea…», ma il passo parlava solo
        # della visita (arrivata lo stesso giorno) e l'email non lo metteva tra le cose da fare. Una richiesta di documenti più
        # nuova dell'esito a mano e senza una risposta di Michael dopo si aggiunge al passo (il Radar non vede la sua casella).
        if riga["esito"] != "no":
            for r in reversed(risposte):
                if (r.get("data") or "") <= (mano_prima.get("aggiornato") or ""):
                    break
                doc = posta.documenti_richiesti(r.get("testo") or "")
                if doc:
                    if not any((m.get("data") or "") >= r["data"] for m in mie):
                        verbo = "portare" if doc["verbo"] == "portare" else "inviare"
                        riga["documenti"] = doc["cosa"]
                        riga["prossimo"] = ((riga["prossimo"] + " ") if riga.get("prossimo") else "") + (
                            f"Il {r['data'][8:10]}/{r['data'][5:7]} ti hanno chiesto di {verbo}: {doc['cosa']}. "
                            + ("Se non l'hai già fatto dalla tua casella, rispondi con Claude allegandoli." if verbo == "inviare"
                               else "Preparali per il giorno dell'appuntamento."))
                    break
        # 30/12 Stella Montis: il 29/12 propongono l'incontro del 7/01 e i primi turni «se per Lei va bene»; la riga restava
        # «sì» con «Segnali nel calendario», e nessuno diceva a Michael che aspettano la sua conferma. Una proposta (incontro
        # futuro o turni) che chiede il suo sì, senza una sua risposta dopo né un esito a mano più nuovo, è «Tocca a te».
        if ultima and ultima.get("data") and riga["esito"] in ("sì", "più avanti", "in attesa", "da leggere") \
                and not riga.get("dopo_incontro") and RE_CHIEDE_CONFERMA.search(solo_risposta(ultima.get("testo") or "")) \
                and not any((m.get("data") or "") >= ultima["data"] for m in mie) \
                and not (mano and (mano.get("aggiornato") or "") >= ultima["data"]):
            inc_u = ultima.get("incontro") or {}
            futuro = (inc_u.get("data") or "") >= oggi.isoformat()
            if futuro or posta.turni_assegnati(ultima.get("testo") or ""):
                cosa = " e ".join(x for x in (cosa_incontro(inc_u) if futuro else "",
                                               "turni" if posta.turni_assegnati(ultima.get("testo") or "") else "") if x)
                riga["esito"] = "da fare"
                riga["prossimo"] = ((riga["prossimo"] + " ") if riga.get("prossimo") else "") + (
                    f"È una proposta ({cosa}): chiedono se ti va bene. Rispondi alla loro email per confermare o proporre altro"
                    + (" e chiedi l'ora dell'incontro, che non è scritta" if futuro and not inc_u.get("ora") else "")
                    + "; se hai già risposto dalla tua casella, scrivilo con Claude.")
        if riga["euro_ora"]:
            dal_passo = {}
            if mano_conti.get("prossimo") and not mano_conti.get("turni_max_mese"):
                dal_passo = {"turni_max_mese": turni_mese_dal_passo(mano_conti["prossimo"] + ". " + str(mano_conti.get("turni") or ""),
                                                                   float(mano_conti.get("ore_turno") or par["ore_turno"]))}
            calcolo = conti.conto_offerta({"euro_ora": riga["euro_ora"], "km": riga["km"] or 0, "minuti": riga["minuti"] or 0,
                                           **{k: v for k, v in dal_passo.items() if v},
                                           **{k: mano_conti[k] for k in ("ore_turno", "ore_pagate", "turni_max_mese") if mano_conti.get(k)}}, par)
            riga["netto_ora"], riga["turni_obiettivo"] = calcolo["netto_ora_porta_a_porta"], calcolo["turni_per_obiettivo"]
            riga["ore_turno"], riga["ore_pagate"] = calcolo["ore_turno"], calcolo["ore_pagate"]
            riga["turni_max_mese"], riga["basta_da_sola"] = calcolo["turni_max_mese"], calcolo["basta_da_sola"]
        # 19/12 sera: l'Agenda proponeva di offrire alle altre strutture il 6, 7, 14, 15, 22, 26 e 27/01, già assegnati da
        # Molino e Vannetti. I turni assegnati (l'ultima risposta che ne porta un elenco) vanno all'app con la data intera.
        riga["turni_date"] = []
        if riga["esito"] not in ("no", "più avanti"):
            for r in reversed(risposte):
                if r.get("data") and posta.turni_assegnati(r.get("testo") or ""):
                    riga["turni_date"] = posta.date_turni_assegnati(r.get("testo") or "", date.fromisoformat(r["data"]))
                    break
            # 27/12 Molino: i turni (6/1 SP, 17/1 notte…) sono arrivati il 16/12 senza orari, che stavano nella
            # legenda del 27/11 («N: 21.00-6.10»): l'orario si prende dalla legenda più recente della stessa struttura.
            legenda = orari_noti(risposte)
            for t in riga["turni_date"]:
                o = legenda.get(str(t.get("turno") or "").lower()) or (
                    legenda.get("n") if re.fullmatch(r"nott[ei]", str(t.get("turno") or ""), re.I) else None)
                if not t.get("dalle") and o:
                    t["dalle"], t["alle"], t["ore"] = o
        # 25/12 Vannetti: «Da quando: si può indicare una data successiva» (frase dell'avviso, scritta a mano) mentre i turni
        # assegnati cominciano il 14/01. Se «da quando» non ha una data, vale il primo turno assegnato.
        if riga["turni_date"] and not re.search(r"\d|" + "|".join(_MESI_NOMI) + r"|subito", str(riga.get("da_quando") or ""), re.I):
            primo = min(t["data"] for t in riga["turni_date"])
            g, me = int(primo[8:10]), int(primo[5:7])
            riga["da_quando"] = ("dall'" if g in (8, 11) else "dal ") + f"{g} {_MESI_NOMI[me - 1]} (primo turno assegnato)"
        riga["turni"] = turni_da_mostrare(riga.get("turni"), riga["turni_date"], oggi)
        # 29/12 Stella Montis: l'inizio annunciato senza turni assegnati va tra i turni dei prossimi giorni (email e Oggi).
        riga["inizio_annunciato"] = inizio_annunciato(risposte) if riga["esito"] not in ("no", "più avanti") else None
        righe.append(riga)
    ordine = {"da fare": 0, "sì": 1, "hai risposto": 1.5, "da leggere": 2, "più avanti": 3, "in attesa": 4, "no": 5}
    righe = _unisci_stessa_struttura(righe, contatti, ordine)
    _nota_strutture_con_no(righe)
    _nota_incontri_e_turni(righe, oggi)
    return sorted(righe, key=lambda r: (ordine.get(r["esito"], 9), -(r["euro_ora"] or 0), r["minuti"] if r["minuti"] is not None else 999))


def turni_da_mostrare(turni: str | None, turni_date: list[dict], oggi: date) -> str | None:
    """29/12 Molino: «6 turni assegnati: 6/1 SP, 7/1 P, …» in Contatti avrebbe elencato anche i turni già fatti. Come il passo
    (`passo_turni`), dal giorno dopo il primo turno si contano solo quelli da oggi; se elenco e date non combaciano resta com'è."""
    m = re.match(r"(\d+) turni assegnati: (.+)$", str(turni or ""))
    if not m or not turni_date:
        return turni
    voci = [v.strip() for v in m.group(2).split(",")]
    if len(voci) != len(turni_date) or int(m.group(1)) != len(voci):
        return turni
    restano = [v for v, d in zip(voci, turni_date) if (d.get("data") or "") >= oggi.isoformat()]
    if len(restano) == len(voci):
        return turni
    gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
    if restano:
        return f"{len(voci)} turni assegnati, ne rest{'a' if len(restano) == 1 else 'ano'} {len(restano)}: {', '.join(restano)}"
    giorni = [d["data"] for d in turni_date]
    return f"{len(voci)} turni assegnati (dal {gg(min(giorni))} al {gg(max(giorni))}), tutti passati"


def inizio_annunciato(risposte: list[dict]) -> str | None:
    """29/12 Stella Montis: «Partiamo il 08.01» (23/12) senza un elenco di turni: il primo giorno di lavoro non entrava tra i
    turni dei prossimi giorni (email e Oggi). Data intera dell'inizio scritto nella risposta più recente che lo dice."""
    for r in reversed(risposte or []):
        if r.get("data"):
            iso = posta.inizio_iso(solo_risposta(r.get("testo") or ""), date.fromisoformat(r["data"]))
            if iso:
                return iso
    return None


def passo_turni(risposta: dict, oggi: date) -> str:
    """Il passo per i turni mandati da una struttura. 27/12 Vannetti: «ti hanno mandato i turni: 14/1 primo, … 30/1 secondo.
    Segnali nel calendario» sarebbe rimasto uguale anche a febbraio, con tutti i turni passati. Si contano solo quelli da oggi."""
    gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
    testo = risposta.get("testo") or ""
    tutti = posta.turni_assegnati(testo)
    date_t = posta.date_turni_assegnati(testo, date.fromisoformat(risposta["data"]))
    if len(date_t) != len(tutti) or not date_t:
        restano = tutti
    else:
        restano = [t for t, d in zip(tutti, date_t) if d["data"] >= oggi.isoformat()]
    if restano == tutti:
        return (f"{gg(risposta['data'])}: ti hanno mandato i turni: {', '.join(tutti)}. "
                f"Segnali nel calendario e controlla che non si sovrappongano agli altri.")
    if restano:
        return (f"{gg(risposta['data'])}: ti hanno mandato {len(tutti)} turni; ne restano {len(restano)}: {', '.join(restano)}.")
    return (f"{gg(risposta['data'])}: ti hanno mandato {len(tutti)} turni (dal {gg(min(d['data'] for d in date_t))} al {gg(max(d['data'] for d in date_t))}), "
            f"ormai passati. Se ne hai concordati altri dalla tua casella, scrivili con Claude, così entrano nel calendario.")


def orari_noti(risposte: list[dict]) -> dict:
    """Le legende degli orari scritte da una struttura in tutte le sue risposte; la più recente vince."""
    orari = {}
    for r in sorted(risposte or [], key=lambda x: x.get("data") or ""):
        orari.update(posta.orari_turni(r.get("testo") or ""))
    return orari


def turni_sovrapposti(righe: list[dict], oggi: date) -> list[dict]:
    """27/12: Molino ha assegnato la notte del 17/01 (21:00–06:10) e Vannetti il secondo dello stesso giorno (14:00–22:00).
    L'app lo segnava in rosso solo nel Planner di gennaio; l'email no. Ritorna i turni assegnati (da oggi in poi) di due
    strutture diverse che si sovrappongono: [{"data", "a": {nome, turno, dalle, alle}, "b": {…}, "minuti"}]."""
    turni = []
    for r in righe or []:
        if r.get("esito") in ("no", "più avanti"):
            continue
        for t in r.get("turni_date") or []:
            if not (t.get("dalle") and t.get("alle")) or t["data"] < oggi.isoformat():
                continue
            base = date.fromisoformat(t["data"]).toordinal() * 1440
            h1, m1 = (int(x) for x in t["dalle"].split(":"))
            h2, m2 = (int(x) for x in t["alle"].split(":"))
            inizio = base + h1 * 60 + m1
            fine = base + h2 * 60 + m2 + (1440 if h2 * 60 + m2 <= h1 * 60 + m1 else 0)
            turni.append((inizio, fine, {"nome": estrai.nome_da_mostrare(r.get("nome") or ""), "turno": t.get("turno"),
                                         "dalle": t["dalle"], "alle": t["alle"], "data": t["data"]}))
    turni.sort(key=lambda x: x[0])
    fuori = []
    for i, (ia, fa, a) in enumerate(turni):
        for ib, fb, b in turni[i + 1:]:
            if ib >= fa:
                break
            if a["nome"] != b["nome"]:
                fuori.append({"data": b["data"], "a": a, "b": b, "minuti": min(fa, fb) - ib})
    return fuori


def _nota_incontri_e_turni(righe: list[dict], oggi: date) -> None:
    """30/12: Stella Montis propone l'incontro del 7/01 a Fondo senza ora, e il 7/01 pomeriggio Michael è di turno a Molino
    (Dro, 13:30–19:30). Nessuno lo diceva: il controllo delle sovrapposizioni guarda solo turni con orario. Se un incontro
    futuro cade lo stesso giorno di un turno assegnato da un'altra struttura, il passo dell'incontro lo dice."""
    gg = lambda iso: f"{iso[8:10]}/{iso[5:7]}"

    def turni_stesso_giorno(r: dict, giorno: str) -> list[str]:
        stessi = []
        for altra in righe:
            if altra is r or altra.get("esito") in ("no", "più avanti"):
                continue
            for t in altra.get("turni_date") or []:
                if t.get("data") == giorno:
                    tra = ", ".join(x for x in (altra.get("comune"), f"{t['dalle']}–{t['alle']}" if t.get("dalle") and t.get("alle") else "") if x)
                    stessi.append(" ".join(x for x in ("il turno", t.get("turno") or "", "di", estrai.nome_da_mostrare(altra.get("nome") or "")) if x)
                                  + (f" ({tra})" if tra else ""))
        return stessi

    for r in righe or []:
        if r.get("esito") in ("no",) or not r.get("prossimo"):
            continue
        inc = r.get("incontro") or {}
        if inc.get("data") and inc["data"] >= oggi.isoformat():
            stessi = turni_stesso_giorno(r, inc["data"])
            if stessi:
                r["prossimo"] += (f" Attenzione: il {gg(inc['data'])} hai anche {' e '.join(stessi)}"
                                  + (": l'ora dell'incontro non è scritta, concordala in modo che non si sovrapponga."
                                     if not inc.get("ora") else f": controlla che l'incontro delle {inc['ora']} non si sovrapponga."))
            continue
        # 01/01 (problema aperto del 30/12): Eremo propone il 12/01 o il 14/01 alle 14:30 e il 12/01 pomeriggio c'è il turno
        # proposto da Stella Montis. Anche le date ancora a scelta si confrontano con i turni delle altre strutture.
        pezzi, ore = [], set()
        for p in r.get("date_a_scelta") or []:
            if not p.get("data") or p["data"] < oggi.isoformat():
                continue
            stessi = turni_stesso_giorno(r, p["data"])
            if stessi:
                pezzi.append(f"il {gg(p['data'])} hai anche {' e '.join(stessi)}")
                ore.add(p.get("ora"))
        if pezzi:
            quale = "quel giorno" if len(pezzi) == 1 else "uno di quei giorni"
            ora_inc = next(iter(ore)) if len(ore) == 1 else None
            r["prossimo"] += (f" Attenzione: {'; '.join(pezzi)}: se scegli {quale}, "
                              + (f"controlla che l'incontro delle {ora_inc} non si sovrapponga." if ora_inc
                                 else "controlla che l'incontro non si sovrapponga."))


_PAROLE_COMUNI = {"santa", "santo", "sankt", "castel", "castello", "monte", "villa", "valle", "terme", "nuovo", "nuova"}


def _nota_strutture_con_no(righe: list[dict]) -> None:
    """21/12: il passo a mano di Stella Montis (14/12) diceva «Da definire la divisione con Vannetti, Molino e Borgo», ma Borgo
    ha detto no il 16/12 (esito «no» scritto il 20/12). Il testo di Michael resta; se nomina il comune di una struttura che
    dopo quel passo è passata a «no», il passo lo segnala tra parentesi."""
    no = [r for r in righe if r["esito"] == "no" and r.get("comune")]
    for r in righe:
        if r["esito"] == "no" or not r.get("prossimo") or not r.get("aggiornato"):
            continue
        note = []
        for n in no:
            if n is r or estrai.chiave(n["comune"]) == estrai.chiave(r.get("comune")):
                continue
            quando = [d for d in (n.get("risposta_il"), n.get("aggiornato")) if d and d > r["aggiornato"]]
            if not quando:
                continue
            nomi = [n["comune"]] + [p for p in n["comune"].split()[:1] if len(p) >= 5 and p.lower() not in _PAROLE_COMUNI]
            if any(re.search(rf"(?<![^\W\d_]){re.escape(x)}(?![^\W\d_])", r["prossimo"]) for x in nomi):
                d = min(quando)
                note.append(f"{n['comune']} ha l'esito «no» dal {d[8:10]}/{d[5:7]}")
        if note:
            r["prossimo"] = f"{r['prossimo'].rstrip()} (Nota: {'; '.join(note)}.)"


def _unisci_stessa_struttura(righe: list[dict], contatti: dict, ordine: dict) -> list[dict]:
    """11/12: APSP Anaunia era tre righe (economo@, poi info@ e coordinatore@ su richiesta di Michael) e due volte
    «Da richiamare». Stesso nome tolta la parentesi finale, stesso comune e stesso dominio email = stessa struttura:
    resta la riga più avanti (esito, passo scritto a mano, risposta più recente), con la prima lettera e gli altri indirizzi."""
    def base(nome: str) -> str:
        return estrai.chiave(re.sub(r"\s*\([^()]*\)\s*$", "", nome or ""))

    def domini(chiave: str) -> set[str]:
        return {x.split("@")[-1].lower() for x in (contatti.get(chiave) or {}).get("a") or []
                if "@" in x and not any(p in x.split("@")[-1].lower() for p in posta._POSTA_COMUNE)}

    gruppi: dict[tuple, list[dict]] = {}
    for r in righe:
        for dominio in sorted(domini(r["chiave"]))[:1]:
            gruppi.setdefault((base(r["nome"]), estrai.chiave(r.get("comune")), dominio), []).append(r)
    via = set()
    for gruppo in gruppi.values():
        if len(gruppo) < 2:
            continue
        gruppo.sort(key=lambda r: (ordine.get(r["esito"], 9), not r.get("prossimo"), -(date.fromisoformat(r["risposta_il"]).toordinal() if r.get("risposta_il") else 0),
                                   r["inviata_il"]))
        capo = gruppo[0]
        capo["nome"] = re.sub(r"\s*\([^()]*\)\s*$", "", capo["nome"])
        capo["inviata_il"] = min(r["inviata_il"] for r in gruppo)
        for campo in ("risposta_il", "mia_risposta_il"):  # il sollecito del 9/12 era andato solo a coordinatore@
            capo[campo] = max((r[campo] for r in gruppo if r.get(campo)), default=None)
        propri = set((contatti.get(capo["chiave"]) or {}).get("a") or [])
        capo["anche_a"] = sorted({x for r in gruppo[1:] for x in (contatti.get(r["chiave"]) or {}).get("a") or []} - propri)
        via.update(id(r) for r in gruppo[1:])
    return [r for r in righe if id(r) not in via]


def strutture_unite(strutture: list[dict], righe: list[dict]) -> list[dict]:
    """15/12: in Altro → Strutture e tra i luoghi del Planner APSP Anaunia era ancora tre schede (economo@, info@, coordinatore@),
    anche se nel resoconto è una riga sola dall'11/12. Le schede seguono la stessa unione del resoconto (`anche_a`):
    resta la scheda della riga del resoconto, col nome senza parentesi, la prima lettera, tutte le risposte e gli altri
    indirizzi nella nota. L'elenco di partenza non si tocca (chiavi e selezioni restano quelle di sempre)."""
    def base(nome: str) -> str:
        return estrai.chiave(re.sub(r"\s*\([^()]*\)\s*$", "", nome or ""))

    per_chiave = {s["chiave"]: s for s in strutture}
    nuove: dict[str, dict] = {}
    via: set[str] = set()
    for r in righe:
        altri = set(r.get("anche_a") or [])
        capo = per_chiave.get(r.get("chiave"))
        if not altri or not capo:
            continue
        compagne = [s for s in strutture if s is not capo and base(s["nome"]) == base(r["nome"])
                    and estrai.chiave(s.get("comune")) == estrai.chiave(r.get("comune"))
                    and ({s.get("email"), s.get("pec")} & altri)]
        if not compagne:
            continue
        contatto = dict(capo.get("contatto") or {})
        risposte = [x for s in [capo] + compagne for x in ((s.get("contatto") or {}).get("risposte") or [])]
        contatto["risposte"] = sorted(risposte, key=lambda x: x.get("data") or "")
        contatto["inviata_il"] = r.get("inviata_il") or contatto.get("inviata_il")
        nota = "Lettere mandate anche a: " + ", ".join(sorted(altri))
        nuove[capo["chiave"]] = {**capo, "nome": re.sub(r"\s*\([^()]*\)\s*$", "", capo["nome"]), "contatto": contatto,
                                 "note": ". ".join(x.rstrip(" .") for x in (capo.get("note"), nota) if x), "anche_a": sorted(altri)}
        via.update(s["chiave"] for s in compagne)
    return [nuove.get(s["chiave"], s) for s in strutture if s["chiave"] not in via]


def scrivi_resoconto_excel(righe: list[dict], percorso: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Resoconto contatti"
    intestazione = ["Struttura", "Comune", "Minuti", "Inviata il", "Risposta il", "Esito", "Prossimo passo", "Rapporto", "Compenso",
                    "€/h", "Netto €/h col viaggio", "Turni/mese per l'obiettivo", "Turni e orari", "Da quando", "Incontro"]
    ws.append(intestazione)
    for cella in ws[1]:
        cella.font = Font(bold=True)
    colori = {"sì": "E3F1E3", "no": "F6E1E1", "da leggere": "FFF4CC", "da fare": "FFE2C2", "hai risposto": "E3F1E3", "più avanti": "E6EEF7"}
    for r in righe:
        ws.append([r["nome"], r["comune"], r["minuti"], r["inviata_il"], r["risposta_il"], r["esito"], r.get("prossimo"), r["rapporto"],
                   r["compenso"], r["euro_ora"], r["netto_ora"], r["turni_obiettivo"], r["turni"], r["da_quando"],
                   (r["incontro"]["data"] + (" " + r["incontro"]["ora"] if r["incontro"].get("ora") else "")) if r["incontro"] else None])
        if r["esito"] in colori:
            for cella in ws[ws.max_row]:
                cella.fill = PatternFill("solid", fgColor=colori[r["esito"]])
    for colonna, larghezza in zip("ABCDEFGHIJKLMN", (42, 18, 8, 11, 11, 11, 18, 22, 7, 12, 12, 30, 14, 16)):
        ws.column_dimensions[colonna].width = larghezza
    ws.freeze_panes = "B2"
    percorso.parent.mkdir(parents=True, exist_ok=True)
    wb.save(percorso)
    return percorso
