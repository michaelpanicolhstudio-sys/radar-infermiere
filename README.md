# Radar Infermiere P.IVA

Ogni mattina alle 7 circa questo programma:

1. legge le fonti elencate in `config.yaml` (OPI Trento e Bolzano, UPIPA, ASUIT, cliniche, i tuoi Google Alerts);
2. apre ogni annuncio e i **PDF allegati** (bandi e avvisi) ed estrae datore, contratto, compenso, ore e turni, zona, scadenza, email di contatto;
3. dà un punteggio da 0 a 100 (contratto, compenso, distanza da Mezzolombardo, turni, fonte);
4. scarta i ruoli che non sono da infermiere, gli annunci fuori regione e i doppioni, confronta con il giorno prima e ti manda **un'email** con novità, scadenze e le 5 offerte migliori;
5. aggiorna la **web app** da tenere sulla schermata Home dell'iPhone.

Gira da solo su GitHub, gratis. Non serve tenere acceso niente.

> **Cosa non fa.** Non legge social, LinkedIn con accesso o siti che richiedono login. Non si candida
> e non contatta nessuno. I dati sono estratti in automatico e possono contenere errori:
> apri sempre l'annuncio originale. Se un dato manca trovi «n.d.».

Il contesto del progetto (obiettivi, tariffe, vincoli, fonti già controllate) è in [`CONTESTO.md`](CONTESTO.md).

---

## Messa in funzione (una volta sola, circa 40 minuti)

Conviene farla da un computer. I passi 1–3 bastano per ricevere l'email; 4–6 aggiungono l'app.

### 1. Carica il programma su GitHub

1. Su github.com: **+** in alto a destra → **New repository**. Nome `radar-infermiere`, scegli **Private**, poi **Create repository**.
2. Scompatta lo zip sul computer.
3. Nella pagina del repository: **uploading an existing file** → trascina **tutto il contenuto** della cartella scompattata → **Commit changes**.
4. La cartella `.github` è nascosta e spesso non viene trascinata. Controlla se nel repository la vedi. Se manca:
   **Add file → Create new file**, come nome scrivi `.github/workflows/radar.yml`, incolla il contenuto di
   `workflow-da-copiare.txt` e fai **Commit changes**.

### 2. Password per le app di Gmail

1. Vai su https://myaccount.google.com/apppasswords (serve la verifica in due passaggi attiva).
2. Nome dell'app: `Radar`. Google mostra una password di 16 lettere: copiala.
   Non è la tua password normale e puoi revocarla quando vuoi.

### 3. Segreti su GitHub

Nel repository: **Settings → Secrets and variables → Actions → New repository secret**. Crea:

| Nome | Valore |
| --- | --- |
| `GMAIL_USER` | il tuo indirizzo Gmail (quello della password per le app) |
| `GMAIL_APP_PASSWORD` | la password di 16 lettere |
| `EMAIL_TO` | facoltativo: l'indirizzo che riceve il report, se diverso |

**Prima prova:** scheda **Actions** → **Radar giornaliero** → **Run workflow**. Dopo qualche minuto arriva l'email.
Il primo report elenca anche le fonti che non si riescono a leggere: è normale, vedi «Se una fonte non funziona».

### 4. Cloudflare: chiave per pubblicare l'app

1. Su dash.cloudflare.com copia l'**Account ID** (pagina iniziale dell'account o **Workers & Pages**, colonna a destra).
2. **Profilo (in alto a destra) → API Tokens → Create Token → Custom token**.
   Permesso: **Account → Cloudflare Pages → Edit**. Crea e copia il token.
3. Su GitHub aggiungi altri due segreti: `CLOUDFLARE_ACCOUNT_ID` e `CLOUDFLARE_API_TOKEN`.
4. Avvia di nuovo il workflow (**Run workflow**). Crea il progetto `radar-infermiere` e pubblica l'app.
5. In Cloudflare, **Workers & Pages → radar-infermiere**: lì trovi l'indirizzo dell'app
   (di solito `https://radar-infermiere.pages.dev`; se il nome era già preso avrà qualche lettera in più).
6. Se l'indirizzo è diverso da `https://radar-infermiere.pages.dev`, scrivilo in `config.yaml` alla voce `app_url`:
   è il collegamento che compare nelle email.

### 5. Proteggi l'app con Cloudflare Access (subito dopo il passo 4)

Finché non fai questo passo, chi conosce l'indirizzo può vedere l'elenco delle offerte
(le tue note no: restano solo sul telefono).

1. **Workers & Pages → radar-infermiere → Settings → Enable access policy**.
2. Tocca **Manage** sulla regola appena creata, poi **Access → Applications →** il tuo progetto → **Configure**.
3. In **Public hostname**, campo **Subdomain**, cancella l'asterisco `*` e salva
   (se dà errore, cambia anche il nome dell'applicazione). Ora è protetto l'indirizzo principale.
4. Torna in **Settings → General** del progetto e premi di nuovo **Enable access policy**
   (protegge anche le anteprime).
5. Nella regola (policy) controlla che sia ammessa solo la tua email.
   All'apertura dell'app Cloudflare ti manderà un codice via email.
6. Nella stessa applicazione imposta **Session duration** su **1 month**: così il codice ti viene chiesto una volta al mese e non ogni giorno.

Cloudflare cambia spesso i menu: la guida ufficiale aggiornata è
https://developers.cloudflare.com/pages/platform/known-issues/ (sezione «Enable Access on your *.pages.dev domain»).

### 6. Installa l'app sull'iPhone

1. Apri l'indirizzo dell'app in **Safari** e accedi con il codice.
2. Tocca **Condividi** (quadrato con la freccia) → **Aggiungi alla schermata Home** → **Aggiungi**.
3. L'icona «Radar» apre l'app a tutto schermo. Senza rete mostra gli ultimi dati scaricati.

Gli stati (interessante / contattato / scartato) e le note restano **solo su quel telefono**.
Se cancelli i dati di Safari o reinstalli l'icona possono andare persi.
Per averli su più dispositivi servirebbe un piccolo archivio in rete (ad esempio Cloudflare KV con una
funzione di Pages protetta da Access): si può aggiungere in seguito.

---

## Uso quotidiano

- **Email:** arriva dopo le 7. GitHub può ritardare l'avvio anche di 15–30 minuti. Se non c'è nulla di nuovo è una riga sola.
  Ogni offerta nell'email apre direttamente la sua scheda nell'app.
- **App → Oggi:** il riepilogo del giorno, il radar delle zone, le novità, le scadenze entro 7 giorni
  e le offerte in libera professione più adatte.
- **App → Offerte:** ricerca per parola; filtri per stato, contratto, distanza, struttura e fonte;
  ordinamento per punteggio, più recenti, scadenza o distanza.
- **App → Scadenze:** tutte le scadenze dichiarate, dalla più vicina.
- **App → Zone:** dove sono le offerte rispetto a casa (il centro del radar è Mezzolombardo, più lontano dal centro = più minuti d'auto).
- **App → Report:** quante offerte per tipo di contratto, novità giorno per giorno e archivio degli ultimi 60 giorni.
- **Scheda di un'offerta:** annuncio originale, indicazioni stradali, scadenza da aggiungere al calendario,
  email di richiesta informazioni già scritta (parte dal tuo telefono solo se la invii tu), stato e appunti.
- **Avvio a mano:** GitHub → **Actions → Radar giornaliero → Run workflow** (manda anche l'email).
- **Dopo una modifica** a `config.yaml` o al programma parte da solo un giro di prova, senza email, e l'app si aggiorna.

Le prime 21 offerte in elenco sono quelle trovate a mano il 12/11/2026 (hanno la nota «Inserito a mano»).
Restano finché non scadono, o per 45 giorni.

## Modifiche senza programmare

Tutto si cambia in `config.yaml`: su GitHub apri il file, tocca la **matita**, modifica, **Commit changes**.
Rispetta gli spazi a inizio riga.

### Aggiungere i feed di Google Alerts

1. Su google.com/alerts, accanto a ogni avviso con consegna «Feed RSS» c'è la piccola icona RSS (grigia): tieni premuto e copia il link.
2. In `config.yaml` aggiungi il link all'elenco `feed_google_alerts` (tre sono già inseriti):

```yaml
feed_google_alerts:
  - "https://www.google.com/alerts/feeds/…primo link…"
  - "https://www.google.com/alerts/feeds/…secondo link…"
```

Gli avvisi che non riguardano il Trentino-Alto Adige vengono scartati.

### Aggiungere una fonte

Copia un blocco sotto `fonti:` e cambia i valori:

```yaml
  - nome: Nome che vuoi vedere nell'app
    tipo: pagina            # pagina = una sola pagina "lavora con noi"; elenco = lista di annunci; rss = feed
    url: https://indirizzo-della-pagina
    affidabilita: struttura # ufficiale | struttura | aggregatore
    datore: Nome della struttura   # facoltativo
    zona: Arco                     # facoltativo: un comune presente in data/comuni.csv
    attiva: true
```

Con `tipo: elenco` puoi aggiungere `parole_link:` (un elenco di parole) per aprire solo i link che le contengono,
come fa la fonte ASUIT.

Con `tipo: pagina` l'annuncio resta attivo solo finché il testo della pagina nomina gli infermieri
(infermiere, Krankenpfleger…): il `titolo:` scritto a mano non basta. Se la pagina è un annuncio unico per infermieri
ma la parola non si legge (testo caricato in modo dinamico), aggiungi `pagina_dedicata: true`.

### Cercare la pagina giusta di un sito

Sotto `esplora:` puoi mettere l'indirizzo di un sito (una APSP, una clinica). A ogni giro il Radar lo apre e
scrive in `data/diagnostica.json` i link che parlano di lavoro, concorsi e avvisi: da lì si sceglie la pagina
da aggiungere alle fonti. Lo stesso file dice, fonte per fonte, quante pagine sono state lette e perché
un annuncio è stato scartato.

### Cambiare i pesi del punteggio

Sezione `pesi:` (la somma dovrebbe restare 100). I punteggi si aggiornano al giro successivo.

### Altre impostazioni utili

- `profilo.tedesco`: `no`, `base` oppure `b2`. Con `no` gli annunci che citano il tedesco perdono punti.
- `profilo.includi_dipendenti`: `false` per vedere solo P.IVA e collaborazioni.
- `profilo.minuti_massimi`: ad esempio `90` per nascondere le offerte più lontane.
- `pdf.leggi`: `false` per non aprire i PDF allegati (il giro è più veloce, ma bandi e avvisi restano con molti «n.d.»).
- `email_contatto`: oggetto e testo dell'email di richiesta informazioni proposta dall'app.
- `giorni_annuncio_datato`: dopo quanti giorni un annuncio senza scadenza è considerato vecchio (ora 120).
- `parole.escludi_titolo` e `parole.fuori_regione`: ruoli e luoghi da scartare.
- Distanze: `data/comuni.csv` (km e minuti da Mezzolombardo, 129 comuni). **Sono stime**: correggile se vuoi.

## Se una fonte non funziona

Il report ha la sezione «Fonti non lette o da controllare». I casi tipici:

| Messaggio | Cosa significa | Cosa fare |
| --- | --- | --- |
| `risposta HTTP 403/404` | il sito rifiuta i programmi o l'indirizzo è cambiato | apri l'indirizzo a mano; se è cambiato, aggiornalo in `config.yaml` |
| `bloccata da robots.txt` | il sito chiede di non essere letto in automatico | il Radar lo rispetta: metti `attiva: false` e seguila con Google Alerts |
| `pagina quasi vuota` | pagina caricata in modo dinamico | come sopra |
| `oggi nessun annuncio… potrebbe aver cambiato struttura` | prima funzionava, ora no | se il messaggio resta per più giorni, chiedi a Claude di sistemare quella fonte |
| `nessun link ad annunci trovato` | non ha mai funzionato | controlla l'indirizzo |

Un annuncio che sparisce dall'elenco della fonte resta visibile 30 giorni con un avviso.
Se il workflow fallisce del tutto, GitHub ti manda un'email.

## Novità: contatti, conti e agenda

- **Da contattare oggi:** ogni giorno l'app propone fino a 5 offerte a cui scrivere (mai concorsi, mai due volte la stessa
  struttura). Apri l'offerta e tocca **Prepara l'email**: si apre Mail con il testo pronto, e la invii tu.
  Se la struttura ha una PEC c'è anche **Scrivi alla PEC**: in Mail scegli la tua casella PEC come mittente.
- **Risposte:** il Radar riconosce le tue email dal codice «Rif. R-…» nell'oggetto (non toglierlo) e legge in Gmail
  solo le risposte di quegli indirizzi. Serve che in Gmail sia attivo IMAP (Impostazioni → Inoltro e POP/IMAP).
  A ogni risposta ricevi il **foglio Excel costi-benefici** e, se propongono un incontro con una data, l'invito
  da aggiungere al calendario con un tocco. Per leggere anche le risposte sulla PEC aggiungi su GitHub i segreti
  `PEC_USER`, `PEC_PASSWORD` e `PEC_IMAP_HOST` (facoltativi).
- **Indeed, LinkedIn e simili:** non si lasciano leggere dai programmi. Attiva sul loro sito un avviso email
  («infermiere partita IVA Trento», «infermiere Bolzano»…) verso la tua Gmail: il Radar legge quegli avvisi.
- **Segnalare un annuncio:** manda il link (da Indeed, Facebook, ovunque) a `infermiere.michaelpanico+radar@gmail.com`,
  anche con «Condividi → Mail». Arriva nella stessa casella; la mattina dopo il Radar lo inserisce tra le offerte.
- **Strutture** (Altro → Strutture): i posti che cercano quasi sempre. Si modificano in `data/strutture.csv`.
- **Conti:** quanti turni servono per l'obiettivo netto; i numeri di partenza sono in `config.yaml` alla voce `conti`.
- **Agenda:** segni i turni; l'app tiene due giorni liberi a settimana e li sposta da sola, preferendo il weekend.
  Turni, stati e appunti restano sul telefono: fanne una copia da Altro → I miei dati.

**Nota onesta:** le regole sono verificate con circa 60 prove su pagine finte (`python tests/prova.py`) e con i giri
veri su GitHub. I siti però cambiano: quando una fonte smette di rendere lo vedi nel report e in `data/diagnostica.json`.

## Com'è fatto

```
config.yaml              impostazioni, fonti, pesi
CONTESTO.md              contesto del progetto
radar/rete.py            scaricamento educato (robots.txt, pause, niente login)
radar/estrai.py          lettura di pagine, feed e PDF, estrazione dei dati
radar/punteggio.py       punteggio 0–100
radar/motore.py          giro quotidiano e memoria (data/annunci.json)
radar/uscite.py          email e costruzione della web app
webapp/                  la web app (HTML, CSS, JavaScript, senza librerie esterne)
data/                    memoria: annunci, stato delle fonti, report, diagnostica, distanze
tests/prova.py           prove offline
.github/workflows/       automazione giornaliera
```

Sul computer: `pip install -r requirements.txt`, poi `python -m radar --senza-email`.

## Fatture, email pronte, avvio (dal 16/11/2026)

Nella scheda Altro dell'app, tutto salvato solo sul telefono (e nel backup di «I miei dati»):

- **Fatture**: registro con numerazione, 4% ENPAPI e bollo calcolati, stati (da emettere, emessa, pagata), ritardi con sollecito pronto, bozze create dai turni in Agenda, file per il commercialista. Non emette fatture elettroniche: prepara i dati da copiare nel portale.
- **Email pronte**: nove modelli che si riempiono con turni, giorni liberi e fatture. Partono solo dal telefono di Michael.
- **Avvio**: lista dei passi per mettersi in proprio, scadenze dei documenti con avviso su Oggi 60 giorni prima, collegamenti a guida e CV.
- **Conti**: confronto dei turni necessari con imposta al 5% e al 15%.

## Sentinella: posta personale (dal 17/11/2026)

`python -m sentinella`, workflow `sentinella.yml` (circa 7:20 e 19:20 di Roma). Legge la mail principale di Michael in sola lettura e manda un avviso a quella stessa casella solo se ci sono bollette e contratti di luce e gas, prenotazioni Airbnb e Booking, appuntamenti o scadenze. Allega un file .ics con le date. Secrets: `SENTINELLA_USER`, `SENTINELLA_APP_PASSWORD`. Nel repository salva solo impronte dei messaggi già visti.
