---
name: "radar-infermiere"
description: "Usa per il Radar Infermiere P.IVA di Michael: invio lettere alle strutture, controllo risposte, risposte con CV, aggiunta strutture al Radar, report lavoro."
---

# Radar Infermiere P.IVA

Michael Panico è infermiere ASDAA (Bolzano, Medicina interna I) dal 10/08/2026 e vive a Mezzolombardo (TN). Vuole passare alla libera professione in Trentino (disponibile dal 05/01/2027): obiettivo fatturare il più possibile, minimo 85.000 € l'anno (oltre si esce dal forfettario), con disponibilità flessibile su giorni, durata dei turni e notti, caso per caso. Rispondi in italiano, breve, con la risposta per prima (usa l'iPhone).

Repository privato `michaelpanicolhstudio-sys/radar-infermiere` (branch main). App: https://radar-infermiere.pages.dev. Casella di lavoro: infermiere.michaelpanico@gmail.com, letta solo dal Radar via GitHub Actions.

## Regole che non si toccano
- Nessuna email a una struttura senza il «invia» esplicito di Michael. Mai due volte allo stesso indirizzo. Le PEC le invia lui. APSP Vannetti: esclusa (risponde lui via PEC). Brixsana: «per ora no».
- È ancora dipendente pubblico: niente candidature né accettazione di turni prima dell'autorizzazione ASDAA o delle dimissioni. Nelle risposte si può proporre un colloquio o una telefonata conoscitiva, mai una data di inizio.
- Segreti (password per le app, token) solo nei GitHub Secrets, mai in chat. Non condividere le email di Michael con servizi esterni senza il suo ok.
- Il Radar non legge siti dietro login e non inventa dati: se manca, «n.d.».
- Niente subagenti. Fatti presi dal web sempre citati.

## Comandi
- Prima di ogni commit: `python3 tests/prova.py | tail -1 | grep -q "TUTTO OK" &&` …
- Commit: `git -c user.name="Michael" -c user.email="noreply@users.noreply.github.com" commit …`, messaggio in italiano con le righe di attribuzione della sessione.
- Push: `git pull -q --rebase origin main` poi `git -c push.negotiate=true push -q origin main`.
- Avvio a mano del workflow (gh workflow run fallisce per un errore GraphQL): `gh api -X POST repos/michaelpanicolhstudio-sys/radar-infermiere/actions/workflows/radar.yml/dispatches --input file.json` con `{"ref":"main","inputs":{...}}`. Input: solo_posta, rispondi_rif, rispondi_testo, rispondi_allegato.

## Workflow radar.yml
- 7:07 `--pianificato` (report sulla mail di lavoro); ogni 2 ore 7-21 a :37 `--solo-posta` (email solo se ci sono novità, attivo 8-22); su push `--senza-email` (NON legge la posta).
- Salvataggio con `git pull --rebase -X theirs`.

## Inviare lettere (solo dopo «invia»)
Prima di tutto: «preparami / prepariamo» NON è «invia». Prepara la lettera, mostrala e aspetta.

### Apertura (invio unico di una o poche strutture)
1. Aspetta che non ci siano giri in corso (`gh run list -L 1` = completed), poi `git pull`.
2. Salva la selezione completa: copia di config.yaml e della riga `selezione: [...]` in /tmp.
3. In config.yaml metti TEMPORANEAMENTE `selezione: ["<solo i nomi da inviare>"]` (MAI lasciare la selezione completa: dentro ci sono ~20 lettere pronte non autorizzate). Testi su misura in `invio.dedicate`; `invio.gia_conosciute` per chi conosce già Michael (es. Cristani).
4. Imposta `una_tantum` alla data di oggi e cancella `data/invio_una_tantum.txt` se ha già quella data.
5. Prova a secco con `invio.coda(...)`: deve uscire SOLO la struttura autorizzata (assert sul numero). Poi test, commit, push: il giro su push invia (l'invio unico parte anche con `--senza-email`), non serve dispatch.
6. Aspetta la fine del giro, `git pull` e verifica in data/contatti.json `inviata_il` e `rif`.

### Chiusura (obbligatoria, in un solo blocco)
- Usa `set -e` e mai `git commit -a`: aggiungi i file per nome.
- Se `git pull` si blocca per un file non tracciato (es. data/invio_una_tantum.txt creato dal giro), toglilo e rifai il pull PRIMA di toccare altro.
- Rimetti la selezione completa e `una_tantum: ""`; data/invio_una_tantum.txt deve esistere con la data di oggi.
- Prima del push verifica con grep: `una_tantum: ""`, la selezione completa è tornata (es. contiene "Stella Montis"), nessun «TEMPORANEO» in config.yaml.
- Dopo il push controlla il registro: in data/contatti.json gli invii di oggi devono essere solo quelli autorizzati.
- Se qualcosa è andato storto, dillo subito a Michael in parole semplici (cosa, conseguenze, cosa hai controllato).
- Lettera breve: chiede solo se collaborano con partite IVA e se hanno bisogno; la distanza compare solo fino a 50 minuti.
- Prima di proporre una lettera controlla l'indirizzo: va all'ufficio che segue il bando o il personale, non a urp@ (sportello per il pubblico), al responsabile privacy (dpo@, rpd@, …protezionedati…) né a un indirizzo citato solo nell'informativa sul trattamento dei dati. La PEC delle domande di un avviso pubblico non serve per chiedere informazioni: se l'avviso dà solo quella, dillo a Michael e indica il recapito per informazioni scritto nel bando (es. ASUIT SLP 17/26: Ufficio gestione contratti flessibili, tel. 0461/904076; incarichi LP: incarichilp@asuit.tn.it, dalla pagina dell'SLP 15/26).

## Controllare le risposte
- `git pull`, poi leggi TUTTO data/contatti.json: per ogni struttura `risposte` (da, data, oggetto, testo, mid) e `mie_risposte`. Non dire mai «non c'è niente» senza averlo letto tutto.
- Una risposta è in attesa se non c'è una `mie_risposte` con data uguale o successiva.
- Conta solo ciò che ha scritto la struttura: il testo salvato può contenere sotto la lettera di Michael citata («Il giorno … ha scritto:» anche su due righe, «From:», «Da "…"», o la lettera incollata senza intestazione), la firma con P.IVA e la nota legale. «Immediatamente / subito» della nota legale, «P.IVA» della firma e «libero professionista» dell'oggetto citato non dicono né il rapporto né la data d'inizio: se la struttura non lo scrive, «n.d.».
- Esito: decide l'ultima risposta della struttura, se da sola è chiara (le prime contano solo se l'ultima è una frase di conversazione): un «possiamo vederci» di novembre non vale più dopo un «ora no» di dicembre. «Ora no, ma mandi il CV / un'offerta / terremo presente la sua disponibilità / ci teniamo in contatto / ci faremo vivi noi in caso di necessità» è «più avanti»; «coperto da personale dipendente», «non collaboriamo con liberi professionisti», «non hanno questo tipo di rapporto» o «spiacenti di non poter accogliere» (senza richiesta di CV) è «no», anche se promettono di ricontattare. Leggi ogni parola del «sì» anche con un «non» davanti: «non siamo alla ricerca / non stiamo cercando» è «no». Chi annuncia di richiamare a giorni («sarà mia premura contattarla domani in giornata») non rimanda: l'esito resta quello di prima e la chiamata è un appuntamento; la sola parola «CV» non rende una risposta «più avanti».
- Riporta sempre turni e monte ore al mese se la struttura li scrive («7–15 turni/mese da 8 h, max 195 h/mese», «min. 60–80 h/mese»): per la partita IVA sono il dato che decide il guadagno. Un orario che passa la mezzanotte («N: 21.00-6.10») è una notte. Se non li scrive, «n.d.».

## Rispondere a una struttura (solo dopo «invia»)
- Dispatch con rispondi_rif = codice R-xxxx, rispondi_testo = testo, rispondi_allegato = nome file in data/allegati/ (es. CV_Michael_Panico_infermiere.pdf).
- Sollecito a chi non ha mai risposto (dal 09/12, chiesto da Michael): stesso dispatch con il Rif. della lettera; parte UNA sola volta, all'indirizzo email della lettera, mai alla PEC. Resta vietata una seconda lettera di presentazione.
- Più risposte: una alla volta, aspettando che il giro precedente sia finito (la concurrency di GitHub tiene un solo giro in attesa: un secondo dispatch lo sostituirebbe). Dopo ogni giro verifica `mie_risposte`.
- Il codice Rif. va sempre letto da data/contatti.json, mai scritto a memoria.
- Dopo l'invio aggiorna data/esiti.json (esito e prossimo passo) e, se c'era un promemoria in calendario per rispondere, toglilo.
- La risposta parte come «Re:» con In-Reply-To; nel registro va solo un'impronta sha256, mai il testo né il numero.
- Cellulare da usare nei contatti di lavoro: 346 5787395.
- Disponibilità e turni: proponi solo giorni dopo l'ultimo giorno da dipendente (`profilo.dipendente_fino_al`, oggi 30/12/2026) e dal primo giorno che Michael ha già detto alle strutture (`profilo.disponibile_dal`, oggi 05/01/2027), entrambi in config.yaml. Se una delle due date cambia, aggiornala lì: l'Agenda dell'app le usa per «Giorni che puoi offrire».

## App e stato delle strutture
- data/esiti.json: per ogni chiave della struttura `esito` (da fare, sì, più avanti, no, da leggere, in attesa), `prossimo` (una frase) e `aggiornato`. Vince sulla lettura automatica finché la struttura non riscrive. Aggiornalo dopo ogni risposta letta o inviata e subito dopo ogni colloquio o telefonata che Michael racconta (in qualunque chat: se non lo scrivi qui, l'app resta ferma su «Com'è andato?»), con compenso, `euro_ora`, turni e `turni_max_mese` se detti: è ciò che Michael vede in Oggi e Contatti. Nel `prossimo` scrivi i numeri della struttura (diventano bottoni «Chiama»), non quello di Michael. Scrivi chiaro chi deve telefonare: «aspetta la chiamata / ti chiama» → in Oggi «Aspetta la chiamata»; «richiamali / chiamala» → «Da richiamare». Se tocca a Michael fare qualcosa adesso, scrivilo all'imperativo («chiedila…», «scrivi…», «Tocca a te: …») → in Oggi «Tocca a te»; un compito per più avanti va con la data («ricontatta a metà gennaio») e non entra in «Da fare». I turni al mese che una struttura offre al massimo vanno in `turni_max_mese` o nel passo come «N turni al mese» (mai le ore al mese): così i conti dicono «da sola non basta».
- Chi chiede il CV o un recapito telefonico aspetta Michael: senza esito a mano l'app mostra «Tocca a te» finché in `mie_risposte` non c'è una sua risposta dello stesso giorno o dopo, poi «Hai risposto». Se il CV era già partito prima verso un altro indirizzo, di' quando e a chi, e che va rimandato a chi lo chiede ora (non che se n'è dimenticato). Un numero scritto da loro («può chiamarci al …») e un ringraziamento («grazie per l'invio del CV») non sono richieste. Chi propone un colloquio senza data e chiede quando può («avrebbe disponibilità per un incontro?») aspetta Michael: prepara una risposta con giorni e orari (da mandare solo dopo «invia») e, fissato il giorno, scrivilo in data/esiti.json. Le risposte mandate dal telefono il Radar non le vede: se Michael dice di aver già mandato CV o numero, scrivilo in data/esiti.json.
- Gli appuntamenti fissati (colloqui, telefonate) vanno nel calendario personale in arancione (colorId 6), una sola volta: prima cerca se esiste già. Come luogo metti via e paese se la struttura li scrive accanto («via Molino 11 a Dro» → «via Molino 11, Dro»), altrimenti solo il paese: mai una via indovinata. Anche una telefonata promessa è un appuntamento («la chiamo alle 15», «la contatto oggi»); «oggi», «domani», «venerdì» si contano dal giorno della risposta, non da oggi; una data scritta (gg/mm o «3 dicembre», anche senza anno) vince sempre sul giorno della settimana («venerdì 11 dicembre» è l'11, non il venerdì dopo); un giorno senza mese («il giorno 16?», «am 16.») è il primo 16 dal giorno della risposta in avanti; «la contatteremo» senza giorno né ora non lo è. Vale anche in tedesco («passt, Donnerstag um 9», «am Dienstag um 10:30», «morgen um 14 Uhr»); «Guten Morgen» e «am Morgen» non sono «domani».
- Per confrontare le offerte (quale conviene, quanti turni servono) parti dalle proposte vere delle strutture (compenso detto in risposta, al telefono o al colloquio, in data/esiti.json e nel resoconto), non dalla stima di 35 €/h degli annunci senza compenso; dì sempre quale numero è stimato. In app sono insieme in Conti → «Offerte a confronto». Se una struttura offre pochi turni al mese, dillo («da sola non basta»). Le tariffe verificate da determine e atti stanno in data/tariffe.json con la fonte e lo stato (verificata / da verificare / proposta in chat): citale con la fonte, distinguendo la tariffa che la struttura paga di solito dall'offerta fatta a Michael.
- Un esito scritto a mano resta valido se la struttura riscrive lo stesso giorno (le risposte non hanno l'ora): prima di aggiornare data/esiti.json leggi tutte le risposte di quel giorno, così il passo non è già vecchio; se dopo ne arriva un'altra con un appuntamento che il passo non nomina, l'app lo mette in testa al passo («Risposta del …: colloquio di …»): conferma con Michael e riscrivi l'esito. Se riscrive dopo, l'app mostra «Nuova risposta del …, letta in automatico come …»: leggila con Michael e riscrivi l'esito.
- Un colloquio o una telefonata fissati (anche al telefono) vanno in data/esiti.json con giorno e ora nel `prossimo` («martedì 1/12 alle 11») o nel campo `incontro` ({"data": "AAAA-MM-GG", "ora": "HH:MM", "tipo": "telefonata"} se è una chiamata): così compaiono in app e nel calendario dell'app. Una proposta di Michael non ancora confermata («hai proposto / chiesto / suggerito…», «proposta una telefonata») non è un appuntamento, e nemmeno una data di periodo («disponibile dal 5/1», «entro il 15/12»): nei passi scritti a mano metti giorno e ora solo per appuntamenti fissati; la conferma della struttura lo è anche senza la parola «colloquio» («va bene giovedì alle 9», «va bene martedì per le 09.00?»): allora aggiorna l'esito (resta «sì») con giorno, ora e indirizzo se lo danno. Giorno e ora si leggono solo nel testo della struttura, mai nella proposta di Michael citata sotto. Dopo l'incontro l'app chiede «Com'è andato?» finché non scrivi l'esito: chiedilo a Michael e aggiorna data/esiti.json con `aggiornato` dal giorno dell'incontro in poi (turni, ore al mese, compenso, da quando). Il prezzo pattuito o detto al colloquio/telefono va sempre anche nei campi `compenso` (testo, con il contesto: «38 €/h per le notti», «40 €/h proposti da te») ed `euro_ora` (numero), così entra nel resoconto e nei conti; mai un importo non detto. Una forbice detta dalla struttura resta forbice («38–42 €/h») con `euro_ora` = il numero più basso; le tariffe che Michael vuole ancora proporre o chiedere («da proporre al telefono: 38/40 €/h», «al colloquio chiedi… tariffa (riferimento 38 €/h)») non sono un compenso: restano nel passo e non vanno in `compenso`/`euro_ora`.

## Report e allarmi
- Per dire cosa c'è di nuovo leggi `data/report/<oggi>.json` (nuovi, aggiornati, problemi) e `data/annunci.json`; per le risposte vale la sezione «Controllare le risposte».
- Nel report metti per primi gli appuntamenti dei prossimi 7 giorni (colloqui e telefonate, da `incontri` dell'app o da data/esiti.json): l'email del mattino li elenca in cima e nell'oggetto, il riassunto in chat deve fare lo stesso. Ogni appuntamento dice anche dove (comune della struttura, o via se l'hanno scritta loro; mai indovinata).
- Lo stesso annuncio visto due volte conta una volta: il segno di genere nel titolo («M/F», «(m/w/d)») e la parentesi nel nome del datore («CHC Italy (Cerba HealthCare)» = «CHC Italy») non lo rendono un'offerta diversa.
- Le email dei portali che confermano una candidatura («Candidatura inviata», link /indeedapply/) non sono offerte nuove: non riportarle come novità.
- Gli articoli di giornale e dei siti per infermieri (cronaca, interviste, storie come «lascia il posto fisso per la libera professione») non sono offerte, anche se il titolo dice partita IVA o libera professione: dalle «novità» toglili, senza prendere datore o contratto dal testo dell'articolo.
- Per gli avvisi con un monte ore complessivo riporta ore, periodo e fascia oraria come scritti («1296 h in totale, 14/12/2026–31/03/2027, fascia 8–20»), senza dedurne turni da 12 h o il numero di posti. Le ore di un corso di formazione, tirocinio o ECM non sono il monte ore dell'incarico.
- Un annuncio «non più in elenco» (`sparito_dal`) ma con la scadenza del bando ancora futura è aperto: le bacheche (es. VdS) tolgono gli annunci a una data loro. Nel report trattalo come aperto fino alla scadenza del bando; senza scadenza scritta, «potrebbe essere chiuso».
- Se un annuncio dice solo la provincia («Provincia di Trento»), nel report scrivi «provincia di Trento (comune n.d.)», non «zona n.d.»: mai il capoluogo né i suoi minuti.
- Titoli in maiuscolo, anche solo in parte («INFERMIERE - Trento e provincia»): riportali come frase leggibile, i nomi di struttura con le iniziali maiuscole («Opera Romani»), sigle (anche quelle senza vocali: «CHC Italy», non «Chc Italy»), numeri e comuni intatti, senza cambiare cosa dicono; una sigla ripetuta («M/F M/F») si scrive una volta; se sono troncati, tagliali a fine parola e chiudili con «…». Se il titolo comincia con il nome del datore già scritto, non ripeterlo. Date sempre «gg/mm/aaaa»; per le scadenze vicine «scade oggi / domani».
- Allarmi in `config.yaml` → `allarmi` (oggi: bando invernale ASUIT di Campiglio / Sèn Jan, guardato su asuit.tn.it, apss.tn.it e opi.tn.it). Scattano una volta per bando (registro `data/allarmi_inviati.json`); non scattano per bandi scaduti, pagine «datate» senza scadenza (oltre 120 giorni) e copie dello stesso bando su un altro sito.
- Aggiungendo un sito o una parola a un allarme, prova prima `uscite.trova_allarmi` sui dati veri con il registro: non deve uscire nessun bando vecchio.

## Aggiungere strutture
- Riga in data/strutture.csv con note «Scelta N …» o «Scartata per ora: motivo». Se il nome esiste già, correggi la riga esistente (altrimenti la lettera non entra in coda).
- Per scrivere a un altro indirizzo della stessa struttura aggiungi una riga «Nome (ufficio)» (es. «APSP Anaunia (info)») con un indirizzo dello stesso dominio: in Contatti e nel resoconto resta una riga sola, con tutti gli indirizzi.
- Le mail mandate fuori dal Radar (dal telefono o tramite Memo) non hanno il codice Rif.: il Radar ne legge la risposta solo se la struttura è nell'elenco con quell'indirizzo e con il contatto registrato. Scrivi comunque l'esito in data/esiti.json e, se Michael vuole seguirla, aggiungi la struttura con l'indirizzo vero (chiedilo, non indovinarlo).
- Non rinominare mai una struttura già in elenco o già contattata, nemmeno per correggere accenti o maiuscole: il nome fa da chiave per contatti, esiti e `invio.selezione`. Nei report, nelle lettere e in chat scrivilo leggibile («Malè», «Già», «Città di Riva», «Suor Filippina» al posto di «Male'», «Gia'», «Citta», «SUOR FILIPPINA»), come fa l'app.
- «Lettere in coda» vuota vuol dire solo che le strutture di `invio.selezione` sono già state contattate, non tutte: le altre con un indirizzo (`invio.fuori_selezione`, dalla più vicina; il 07/12 erano 58) non hanno mai ricevuto nulla. Se Michael chiede a chi scrivere ancora, elencale da lì; entrano nella selezione solo con la sua scelta, nome per nome.
- Una pagina «lavora con noi» aggiunta come fonte in config.yaml ha sempre un `titolo:` che dice che cercano (anche) un infermiere, ricavato solo da ciò che dice la pagina; se la struttura ha più sedi e la pagina non dice quale, la zona va segnata come da verificare.

## Lezioni
Leggi LEZIONI.md e README.md del repo prima di cambiare codice; aggiungi lì ogni nuovo errore con la regola generale.