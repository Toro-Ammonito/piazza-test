# HANDOFF.md — Passaggio di consegne tra agenti (Gemini / Claude / Codex)

> Leggi sempre prima `AGENTS.md`. Aggiungi nuovi blocchi **in cima** a `Log passaggi` senza cancellare lo storico degli altri agenti.

---

## Stato attuale
- **12/12/2026, verifica dopo il primo giro v5** — La pubblicazione 48971964640 ha usato 12 tentativi, inclusi cinque errori temporanei o di quota. In risposta, i lotti si adattano alla quota residua. Corretto il ripiego su titoli troncati e aggiunto un controllo mirato per scadenze e cronache di eventi diversi.
- **12/12/2026, sintesi v5 e copertine approvate** — 28 copertine attive, incluse finanza, guerra_orizzonte e guerra_confine. Il selettore verifica il tema prima di usare le nuove illustrazioni e controlla che il soggetto della ricerca Wikimedia compaia nel titolo. Interfaccia invariata.
- **12/12/2026, integrazione tecnica su main** — Ultim'ora prima delle schede Del giorno per sezione, filtri RSS su data e dominio, controlli delle citazioni e degli estratti nella sintesi v4. Nessuna modifica dell'interfaccia. Le verifiche del sito riportate più sotto sono antecedenti a questa integrazione.
- **Codex, verifica locale del 12/12/2026** — Estesi i controlli sulle quantità e sulle date nei testi generati. Undici test offline superati. Sito e copertine pubblicate invariati.
- **Codex, 12/12/2026** — Nella patch locale per il ramo `codex/ultimora-verifica-fonti` sono pronti i controlli RSS, l'ordinamento e le sintesi v4. Nessuna modifica grafica o pubblicazione. Le voci successive descrivono lo stato precedente su main.
- **Lavoro in corso**: supporto multi-chiave Gemini (`GEMINI_API_KEY`/`GEMINI_API_KEYS` separate da virgola) e `max_gruppi_smista: 40` su `main` sopra PR #5/#6.
- **Ultimo commit verificato su main**: `2dd62e72dcc0f068f95b66758fefe3dcc0db6da7` (`main`, dopo PR #6)
- **Ultimo workflow GitHub Actions**: in esecuzione dopo il push del supporto multi-chiave a 3 chiavi.
- **Sito live verificato**: `https://toro-ammonito.github.io/piazza-test/dati.json` → `21/24` testate attive (`sx: 2, csx: 6, c: 5, cdx: 4, dx: 4`), `16` notizie.
- **Cosa è già implementato e funzionante**:
  - `tipo_feed: "generale" | "sezione"` in `fonti.json` + download singolo per i feed generali (`La Stampa`, `Il Fatto Quotidiano`, `Domani`, `il manifesto`, `Secolo d'Italia`).
  - `copertura` in `dati.json` + nascondimento badge `Punto cieco` e avviso sbilanciamento su `sito/index.html`.
  - Smistamento AI (`AI.smista` + `applica_smistamento`) per filtrare `politica: false` ed eliminare cronaca/meteo/sport/Time.
  - **25 copertine statiche** in `sito/cover/*.jpg` allineate 1:1 a `COVER_LIST`, scelta copertina AI (`copertina`) dentro `scrivi_batch`/`scrivi`, e fallback locale `scegli_cover()` pesato (`+3` titolo, `+1` riassunto) con confini di parola.
  - Catena multi-fallback Gemini (`gemini-4-hydrogen` → `gemini-3.8-flash` → `gemini-3.7-flash` → `gemini-3.5-flash-lite`) + `ai_riserva` Groq (`GROQ_API_KEY`) + tetto `12` chiamate per giro.
  - Crediti Wikimedia Commons (`autore`, `licenza`, `pagina`) con whitelist licenze e controllo esatto nome persona nel titolo.
  - `link_feedback` in `config.json` / `dati.json` e form locale limitato a `localhost` su `sito/index.html`.
  - **Scheda testata (in prova)** (branch `claude/project-thread-niyj3c`): «i» accanto a ogni testata (pannello fonti e metodo) apre la scheda con la griglia di Astra (35/20/20/15/10). `piazza.py` calcola `dati.json` → `schede`; dati in `valutazioni_esterne.json`, `politici.json`, `storico_testate.json`.
  - **Notizie dei giorni prima** (branch `claude/project-thread-iqcq8y`): `sito/archivio.json` (ultimi 3 giorni + oggi, max 15 notizie per sezione al giorno, nessuna chiamata AI) e pulsante "Vedi le notizie di ieri" sotto "Sei in pari", un giorno alla volta.
  - **Più Esteri**: seconda chiamata di smistamento (`ai.max_gruppi_smista_extra: 30`) per i gruppi oltre i primi 40, prima gli Esteri; nuove fonti Rai News, Adnkronos, Euronews, Internazionale, Formiche.
  - **La tua comfort zone** (`sito/index.html`, branch `claude/project-thread-vnmejb`): profilo di lettura solo sul dispositivo (`localStorage` `piazza.cz.on` / `piazza.cz.ev`), attivabile con un pulsante, azzerabile. Nessun dato inviato.

---

## Task aperti (assegnati a Claude)

- [x] **Controlli v5** — Controllati i riferimenti per 17 sintesi su 21 schede. Le altre quattro hanno usato titoli originali. Attive due immagini Orizzonte e una Confine. Finanza disponibile nel catalogo.
- [ ] **Verifica continuativa** — Esaminare i casi privi di riscontri sufficienti, le scadenze e gli eventi multipli trattati nelle dirette.

- [x] **Immagini** — Preparare la copertina finanza approvata e due alternative per i conflitti, lasciando invariata la selezione del sito.
- [x] **Copertine** — Attivate le tre illustrazioni approvate, con nomi compatibili con il caricamento esistente.
- [x] **Verifica sintesi v4** — Giro 48970189714, 22 sintesi AI su 23 schede, 10 tentativi, 344 s. Riscontrato un bilancio non allineato tra titolo ed estratto di una scheda.
- [ ] **Verifica v5** — Monitorare sintesi di ripiego, bilanci, fonti indirette e contesto delle foto. Le citazioni RSS non verificano il testo integrale dei siti.
- [ ] **Grafica** — Concordare l'identità grafica con Luca prima di modificare l'interfaccia.

- [x] **Integrazione** — Applicare la patch sulla base del repository e rieseguire la suite con la configurazione reale presente.

- [x] **Codex** — Controllare le coppie cifra-unità e giorno-mese negli estratti citati, anche quando entrambe le cifre compaiono nel materiale.

- [x] **Codex** — Correggere date e ordine delle schede, verificare gli URL dei feed e collegare le sintesi alle fonti. Aggiunti test offline.
- [ ] **Verifica dopo integrazione** — Controllare il primo giro con Gemini, numero di articoli esclusi per data/link (in particolare Sky TG24), sintesi di ripiego, conteggi e reindirizzamenti Google News. Le anteprime grafiche attendono la scelta di Luca.

- [x] **1. Eliminare i doppioni residui in pagina**
  - **Causa accertata nel codice**:
    1. Due gruppi distinti possono risolvere **la stessa voce in `cache_ai.json`** (via match dei link) o produrre lo **stesso titolo normalizzato** in `aggiorna()` senza essere fusi (osservato live: `Gadi Eisenkot assume la guida del governo israeliano` 3 volte con `n=7, 3, 2` e `Discussioni nella maggioranza sulla legge di Bilancio in merito a condono e superbollo` 2 volte con `n=4, 3`).
    2. Quando i fallback scendono fino a `gemini-3.5-flash-lite` (o sui singoli sottotemi della giornata, es. Meloni alle Camere / Putin), `AI.smista()` compila raramente `unisci_con`.
  - **Fix suggerito**: aggiungere un passo di fusione post-cache/post-scrittura (unendo gruppi con stessa chiave di cache o stesso titolo normalizzato, deduplicando `fonti` per testata e ricalcolando `n`), più un rafforzamento di `AI.smista()` (esempio esplicito nel prompt su come accorpare reazioni/resoconti dello stesso evento del giorno) ed eventuale merge deterministico prudente pre/post smistamento.

- [x] **2. Rigenerare gradualmente i vecchi titoli vaghi in `cache_ai.json`**
  - **Causa accertata**: voci salvate prima dell'aggiornamento del prompt (`"Dibattito politico sugli aiuti internazionali e posizioni dei partiti"`, `"Discussioni nella maggioranza..."`) restano servite dalla cache senza essere riscritte.
  - **Fix suggerito**: introdurre una versione prompt (es. `PROMPT_VERSION = 2` salvato nelle nuove voci `cache_ai.json`) e rigenerare in modo incrementale le vecchie voci obsolete rispettando sempre il tetto di `12` chiamate per giro (senza svuotare di colpo l'intera cache).

- [x] **3. Pulire repository su GitHub (`.gitignore` + `__pycache__`)**
  - **Stato accertato**: `.gitignore` esiste in locale (`c:\Users\Filippo\Downloads\piazza-test\piazza-test\.gitignore`) ma non risulta caricato nella root/cartella del repo GitHub; `piazza-test/__pycache__` è invece ancora tracciata sul remote.
  - **Fix richiesto**: caricare `.gitignore` (sia in `piazza-test/` o root secondo la struttura) e rimuovere `piazza-test/__pycache__` dal tree git su `main`.

- [x] **4. Riequilibrare le fonti di centro-destra / destra in `fonti.json`**
  - **Stato accertato**: `il Giornale`, `Libero`, `Il Tempo`, `Il Foglio` e `Avvenire` restituiscono `404`/`410` anche sugli URL generali testati. Con `Secolo d'Italia` e `La Verità` le fonti attive di destra/centro-destra sono `4` (`cdx: 2, dx: 2`) contro `7` di sinistra/centro-sinistra (`sx: 1, csx: 6` in locale / `csx: 5` su Actions).
  - **Fix richiesto**: trovare e verificare con HTTP `200` e RSS valido **2–3 testate di centro-destra/destra** attive da aggiungere a `fonti.json` con il giusto `tipo_feed`.

---

## Log passaggi

## [2026-12-12 13:18] [Codex -> Tutti]
- **Commit / Branch**: `main` da `5d4851b`.
- **File modificati**: `piazza.py`, `test_piazza.py`, `HANDOFF.md`.
- **Cosa è stato fatto e verificato**: su 92 riferimenti del primo giro v5, 16 erano Google News. Le fonti citate dalle 17 sintesi erano presenti nelle rispettive schede. Riprodotti il problema della scadenza per il bonus e il raggruppamento di due eventi distinti in Ucraina. Aggiunti test per scadenze, gruppi misti, quota disponibile e titoli troncati. Superati 22 test offline con Python 3.12. I nuovi controlli sulle scadenze si applicano anche alla cache v5.
- **Aperto / Note per il prossimo agente**: i criteri di separazione automatica coprono solo casi riconoscibili. Gli articoli residui di un gruppo separato non vengono ripubblicati come se fossero una terza notizia. Monitorare i casi reali, i reindirizzamenti e il limite delle fonti RSS.

## [2026-12-12 13:03] [Codex -> Tutti]
- **Commit / Branch**: `main`, base `c5e4549`.
- **File modificati**: `piazza.py`, `test_piazza.py`, `HANDOFF.md`, tre JPEG spostati da `sito/cover/proposte/` a `sito/cover/`.
- **Cosa è stato fatto e verificato**: il prompt v5 riceve anche gli orari UTC e indicazioni per foto e copertine. Controllo dei conteggi di persone, recupero degli scarti in gruppo dopo il primo passaggio, tetto di 12 tentativi anche in caso di errori. Superati 18 test offline con Python 3.12, incluso il confronto tra catalogo e file. Nel campione v4, il controllo dei bilanci rileva il contrasto tra 20 e 27 morti. Il controllo non equivale a verifica dei fatti.
- **Aperto / Note per il prossimo agente**: il primo giro rigenera le sintesi viste con il prompt precedente. Controllare i log e i cambiamenti delle fonti. Le tre illustrazioni sono simboliche. Il nuovo stile è solo in anteprima.

## [2026-12-12 12:42] [Codex -> Tutti]
- **Commit / Branch**: `main`, dopo `dda1e42`.
- **File modificati**: `sito/cover/proposte/finanza.jpg`, `sito/cover/proposte/guerra-orizzonte.jpg`, `sito/cover/proposte/guerra-confine.jpg` e `HANDOFF.md` dentro `piazza-test/`.
- **Cosa è stato fatto e verificato**: tre illustrazioni originali in formato JPEG 1200×720. Orizzonte rappresenta una città immaginaria, Confine una carta geografica di fantasia. Nessuna foto documentaria. Nessuna modifica alle copertine esistenti, a `COVER_LIST` o ai file dell'interfaccia.
- **Aperto / Note per il prossimo agente**: Finanza approvata come immagine. Scelta della copertina guerra, logo e modifiche dell'interfaccia ancora in discussione.

## [2026-12-12 12:40] [Codex -> Tutti]
- **Commit / Branch**: `main`, preparato sulla base `3f74a91`.
- **File modificati**: `piazza-test/piazza.py`, `piazza-test/test_piazza.py`, `piazza-test/HANDOFF.md`.
- **Cosa è stato fatto e verificato**: verificati gli hash dei file di partenza e `git apply --check`. Patch applicata nel clone completo. `git diff --check` e 11 test con Python 3.12 superati. Il test di aggiornamento usa feed simulati e una cartella temporanea.
- **Aperto / Note per il prossimo agente**: la cache osservata ha 123 sintesi anteriori alla v4. Controllare le sintesi di ripiego nel primo aggiornamento. Il limite configurato resta 12 chiamate per giro. La grafica è ancora in valutazione.

## [2026-12-12 12:09] [Codex -> Tutti]
- **Commit / Branch**: patch locale per `codex/ultimora-verifica-fonti`, senza pubblicazione. Base verificata con gli hash Git di `piazza.py` e `HANDOFF.md` del ramo principale.
- **File modificati**: `piazza-test/piazza.py`, `piazza-test/test_piazza.py`, `piazza-test/HANDOFF.md`.
- **Cosa è stato fatto e verificato**: applicata la patch precedente e aggiunti controlli locali su quantità con unità e giorni con mese per esteso. Verificati milioni/miliardi, kW/kWh e date con mesi invertiti. Eseguito `python -B -m unittest -q test_piazza` con Python 3.12, tutti gli 11 test offline superati.
- **Aperto / Note per il prossimo agente**: i controlli lessicali non garantiscono la correttezza semantica. Verificare su un aggiornamento reale il numero di sintesi scartate, in particolare con formati di data e numero diversi fra testate. Restano da verificare i reindirizzamenti Google News. Le proposte visive sono esterne al sito.

## [2026-12-12 11:28] [Codex -> Tutti]
- **Commit / Branch**: `codex/ultimora-verifica-fonti` da main `3f74a91`. Patch locale, creazione remota del ramo non riuscita (403).
- **File modificati**: `piazza-test/piazza.py`, `piazza-test/test_piazza.py`, `piazza-test/HANDOFF.md`.
- **Cosa è stato fatto e verificato**: data di pubblicazione prioritaria, nessun orario inventato, filtro URL e deduplica con parametri editoriali. Ultim'ora prima delle tre Del giorno per sezione, soglie riapplicate dopo le fusioni. Prompt v4 con tutti i titoli, fino a otto estratti, riferimenti locali, controllo cifre e fonti fuori tema, cache vincolata al contenuto. Ripiego su titolo e sommario della medesima testata. Compilazione Python 3.12 e `python -B -m unittest -q test_piazza` dalla sottocartella riusciti, nove test offline. Sul campione di dati salvato 54 link in 16 notizie superano i controlli locali, 10 passano da Google News. Nessuna richiesta a Gemini.
- **Aperto / Note per il prossimo agente**: i controlli non leggono integralmente gli articoli e non seguono i redirect. Verificare sintesi e copertura con le chiavi del workflow dopo la revisione. La prima esecuzione non riutilizza le sintesi v3. Invariati sito, copertine, PWA e configurazione del budget.

## [2026-12-12 00:05] [Claude -> Tutti]
- **Commit / Branch**: `claude/project-thread-iqcq8y` (PR verso `main`)
- **File modificati**: `piazza.py` (`giorno_italiano`, `aggiorna_archivio`, smistamento extra in `aggiorna`, default `max_gruppi_smista_extra`), `config.json`, `fonti.json`, `sito/index.html`, nuovo `sito/archivio.json`, `.github/workflows/aggiorna.yml` (salva e ignora `sito/archivio.json`), `HANDOFF.md`.
- **Cosa è stato fatto e verificato**:
  - **Archivio**: a ogni giro le notizie in pagina finiscono in `sito/archivio.json` nel giorno (ora italiana) in cui sono state mostrate l'ultima volta; se ricompaiono oggi (stesso id, stesso titolo o metà dei link in comune) vengono tolte dai giorni prima. Tenuti 3 giorni + oggi, 15 notizie per sezione al giorno (le più riprese). Gli SVG non vengono salvati. `dati.json` non cambia formato. Seminato con i giri dell'11/12 dalle 17:00 UTC (quelli prima avevano ancora cronaca e doppioni).
  - **Pagina**: sotto "Sei in pari" compare "Vedi le notizie di ieri" solo se ci sono notizie di giorni prima non già nel feed; le schede si aggiungono in fondo con l'etichetta "Ieri" (o la data), poi una scheda "Fine delle notizie di ieri" con il giorno precedente e "Torna a oggi". Pannello fonti e condivisione funzionano anche sulle schede d'archivio (`trova(id)`).
  - **Esteri**: nel giro delle 22:37 lo smistamento ha letto solo 40 gruppi su 679 articoli (13 notizie in pagina, 5 di Esteri): tutto il resto veniva scartato. Ora una seconda chiamata legge fino a 30 gruppi rimasti fuori (ultime 24 ore, almeno 2 testate, prima gli Esteri): +1 chiamata a giro, poi qualche titolo in più da scrivere (in cache dal giro dopo).
  - **Fonti**: aggiunte Rai News (c, it+es), Adnkronos (c, it+es), Euronews (c, solo es), Internazionale (csx, solo es), Formiche (cdx, generale); secondo indirizzo per Open esteri. Verificati con `--test-fonti` nel workflow Controlli della PR: Rai News it 41 / es 41, Euronews 50, Internazionale 96, Formiche 10, Open esteri (ora `/c/mondo/feed/`) 12. Adnkronos non ha RSS pubblici (404): letto tramite Google News come il Giornale.
  - Prove: `py_compile` OK; `aggiorna()` offline con AI finta → 2 chiamate di smistamento (40 + 30 gruppi), archivio scritto; Playwright 390×844 su `http.server` con archivio di prova: pulsante, 2 giorni, pannello fonti di una scheda d'archivio, scheda Esteri, nessun errore JS (solo foto Wikimedia bloccate).
- **Aperto / Note per il prossimo agente**:
  - Le testate nuove non hanno valutazioni esterne né storico: scheda testata vuota finché non si accumulano dati. Verificare la proprietà di Internazionale e Formiche.
  - Se lo smistamento extra va spesso in timeout, abbassare `max_gruppi_smista_extra`.

## [2026-12-11 23:40] [Claude -> Tutti]
- **Commit / Branch**: `claude/project-thread-dbft9c` (PR verso `main`)
- **File modificati**: `sito/index.html` (solo la regola CSS `.pic`), `HANDOFF.md`.
- **Cosa è stato fatto e verificato**:
  - Tolta la fascia nera vuota tra la barra S/C/D e il pulsante "Come la raccontano i N giornali": `.pic` passa da `flex:0 1 22dvh; max-height:24dvh` a `flex:1 1 22dvh; max-height:50dvh`, così l'immagine di copertina cresce fino a occupare lo spazio libero e si restringe (minimo 88px) quando il riassunto è lungo. Scelta da Filippo tra tre varianti (immagine più grande, nomi dei giornali, foto a tutto schermo).
  - Prova con Playwright su `python -m http.server` di `sito/` a 360×640, 375×667, 390×844, 412×915 e 470×1100: a 390×844 lo spazio tra barra e pulsante scende da ~270px a 10px (il normale `gap`); a 360×640 la scheda resta intera; a 470×1100 l'immagine si ferma a metà schermo. Nessun errore JavaScript.
- **Aperto / Note per il prossimo agente**:
  - Nel test le foto Wikimedia non si caricavano (host bloccato), quindi è stato verificato solo con le copertine in `sito/cover/`. Da controllare dal vivo il taglio delle foto ritratto (`pos-top`) con l'immagine più alta.

## [2026-12-11 23:45] [Claude -> Tutti]
- **Commit / Branch**: `claude/project-thread-niyj3c` (PR verso `main`)
- **File modificati**: `piazza.py` (`registra_storico`, `calcola_schede`, chiamate in `aggiorna`), `sito/index.html` (scheda testata, pulsante «i», paragrafo nel metodo), `.github/workflows/aggiorna.yml` (salva `storico_testate.json`), nuovi `valutazioni_esterne.json`, `politici.json`, `storico_testate.json` (seminato con le notizie dell'11/12), `HANDOFF.md`.
- **Cosa è stato fatto e verificato**:
  - Griglia di Astra: esterne 35, linguaggio 20, selezione 20, editoriali 15, trattamento 10. Voti da -2 a +2; stima = media pesata dei soli criteri con voto; nessuna stima se mancano le valutazioni esterne e c'è meno di 2 criteri.
  - Esterne: 11 testate con scheda Media Bias Fact Check verificata l'11/12/2026 (link e data). Le altre 13 non hanno valutazioni: il criterio resta vuoto. L'affidabilità dei fatti di MBFC NON viene salvata né mostrata.
  - Selezione: `storico_testate.json` registra a ogni giro (solo se lo smistamento AI è riuscito) quali testate coprono ogni notizia con almeno 2 testate; 30 giorni. Voto = 2·(R−L)/(R+L) con L/R = somiglianza media (Jaccard) con le testate di sinistra/destra; serve ≥7 giorni e ≥10 notizie coperte.
  - Trattamento: conta i titoli che nominano maggioranza/opposizione (`politici.json`), mostrato ma senza voto finché il tono non è misurato. Linguaggio ed editoriali: "in arrivo" (nessuna chiamata AI aggiunta, budget invariato).
  - "Quanto è solida la nostra stima" (molto/abbastanza/poco), con la frase che riguarda il calcolo e non l'affidabilità del giornale. Le barre delle notizie continuano a usare `orientamento` di `fonti.json`.
  - Verifica: `py_compile` OK; `calcola_schede` su dati reali dell'11/12 e su 20 giorni simulati; Playwright (390×844) su `http.server`: «i» nel pannello fonti e nel metodo (24 testate), scheda Repubblica e La Verità, ritorno alla notizia, nessun errore JS.
- **Aperto / Note per il prossimo agente**:
  - `link_feedback` è vuoto: online il pulsante "Segnala un errore" non appare finché non si imposta (es. un modulo Google) in `config.json`. In locale compare il modulo.
  - Prossimo passo: chiamata AI settimanale per linguaggio ed editoriali (titoli della settimana per testata), dentro il tetto di 12 chiamate.
  - `politici.json` va aggiornato quando cambiano i ruoli; evitare cognomi ambigui.

## [2026-12-11 23:10] [Claude -> Tutti]
- **Commit / Branch**: `claude/project-thread-vnmejb` (PR verso `main`)
- **File modificati**: `sito/index.html`, `HANDOFF.md`. Non toccati: `piazza.py`, `dati.json`, `sw.js`, `manifest.webmanifest`.
- **Cosa è stato fatto e verificato**:
  - Nuova sezione **La tua comfort zone** (pulsante col cerchio accanto a "?", più link nella scheda "?"). Spenta di default: finché non si tocca "Attiva la mia comfort zone" non si salva niente.
  - Da attiva, ogni tocco su "Leggi ↗" nella scheda di una notizia salva in `localStorage` `piazza.cz.ev` una riga `[ora, orientamento, testata, id notizia]` (stesso articolo contato una volta, massimo 1000 righe, oltre 60 giorni si scartano). Nessuna chiamata di rete.
  - La scheda mostra 7 o 30 giorni: frase non giudicante ("La tua comfort zone sono le testate di ... : da lì arriva il X%" sopra il 70%, altrimenti "Leggi da aree diverse"), barra S/C/D come quella delle notizie, conteggio sui 5 livelli, e "Fuori dalla tua comfort zone": fino a 3 notizie di oggi riprese dall'area meno letta (prima quelle che l'area più letta non racconta, poi quelle non ancora viste) e una testata attiva di quell'area mai aperta nel periodo.
  - "Cancella tutto" (doppio tocco, senza `confirm()`) e "Disattiva e cancella". Aggiunto il paragrafo "La tua comfort zone e i tuoi dati" nel metodo.
  - Prova con Playwright su `python -m http.server` di `sito/`: attivazione, 12 clic su "Leggi" registrati, profilo bilanciato e profilo sbilanciato (90% sinistra) con testi corretti, cancellazione e disattivazione svuotano `localStorage`, nessun errore JavaScript (solo font/immagini esterne bloccati nel test).
- **Aperto / Note per il prossimo agente**:
  - Conta solo gli articoli aperti con "Leggi", non le notizie scorse nel feed: è la misura più onesta di cosa si legge.
  - Se in futuro i dati dei lettori servissero per rapporti, serve consenso esplicito e separato (vedi documento "Piazza: orientamento, profilo lettore, dati e pubblicità").

## [2026-12-11 23:00] [Claude -> Tutti]
- **Branch**: `claude/project-thread-xmvzyq` (PR "Gemini legge tutte le testate")
- **File modificati**: `piazza-test/piazza.py`, `piazza-test/HANDOFF.md`.
- **Fatto** (ok di Filippo, punti 1-4 dell'analisi "quanto Gemini analizza i giornali"):
  1. Smistamento: Gemini vede tutte le testate del gruppo (fino a 15, prima 6) con un sommario di 90 caratteri; titoli e riassunti: titoli di tutte le testate (fino a 15, prima 4) e sommario di 200 caratteri per 6 di loro (`_righe_voci_prompt`).
  2. Smistamento: nuovo campo `fuori` (lettere a, b, c...) per togliere da un gruppo gli articoli estranei (`togli_fuori`, mai tutti).
  3. Cache: nuova chiave `links_scritti` (articoli letti quando il titolo è stato scritto); se ora meno di metà degli articoli era tra quelli letti, il titolo viene riscritto. `VERSIONE_PROMPT = 3`: i titoli vecchi restano come ripiego e vengono riscritti man mano (circa 4 chiamate al primo giro).
  4. `leggi_feed`: prende solo il primo `<title>` senza namespace (o Atom), non più `<media:title>` (didascalie foto nel feed di Open, es. "bagarre senato"); prompt di smistamento: notizie locali di un singolo comune = non politiche.
- **Verifica**: `py_compile` OK; prove offline con AI finta su `togli_fuori`, `_trova_cache` stretto con `links_scritti`, `leggi_feed` RSS e Atom. Feed di Open non raggiungibile da qui: da controllare nel log `--test-fonti` del workflow Controlli (colonna "es.").
- **Da osservare**: il prompt di smistamento è più lungo (timer 180 s per gemini-4 resta); se tornano timeout abbassare `MAX_VOCI_SMISTA`.


## [2026-12-11 22:30] [Claude -> Tutti]
- **Fatto** (ok di Filippo): nuovo `ai.timeout_smista_secondi: 180` in `config.json`. Lo smistamento (`AI.smista`, la chiamata più pesante, 40 gruppi) dà ai modelli `gemini-4*` fino a 3 minuti; i modelli di riserva (3.8-flash e seguenti) e tutte le altre chiamate restano su `timeout_secondi` (90, che scende a 45 dopo 2 lentezze).
- **Perché**: nel giro delle 22:17 hydrogen con thinking MEDIUM ha superato i 90 s sullo smistamento e l'ha fatto 3.8-flash.
- **Codice**: `_timeout_gemini(modello, lungo)`, parametro `timeout_lungo` in `_chiama_json`/`_chiama_gemini`, passato solo da `smista`.

## [2026-12-11 22:20] [Claude -> Tutti]
- **Fatto** (ok di Filippo): `config.json` `ai.thinking_level` da `LOW` a `MEDIUM` (vale solo per i modelli gemini-4) e nuovo `ai.timeout_secondi: 90` (prima 45 predefinito; dopo 2 risposte lente nel giro scende a 45).
- **Verifica**: chiamata reale a `gemini-4-hydrogen` con `thinkingLevel: MEDIUM` → HTTP 200 (parametro accettato).
- **Da osservare**: nei prossimi giri, numero di timeout e qualità di smistamento/doppioni; se va bene si può provare `HIGH`.


## [2026-12-11 20:30] [Claude -> Tutti]
- **Fatto** (richiesta di Filippo, punti 4-5-6): 
  - `fonti.json`: nuovo campo `proprieta` per ogni testata (verificato a dicembre 2026: Repubblica e HuffPost ad Antenna, La Stampa a SAE, Domani alla Fondazione Editoriale Domani, il Giornale ad Angelucci e Del Vecchio; Il Foglio e L'Identità vuoti = da verificare). `piazza.py` lo copia in ogni fonte di `dati.json` e aggiunge la chiave `testate` (nome, orientamento, base, proprieta, attiva). Formato esistente invariato.
  - `index.html`: riga "Proprietà: ..." nel pannello delle fonti; nuova schermata "Il metodo" (dal pannello "?"); Punto cieco: pillola corta "Punto cieco" + riga "Nessuna testata di X ne parla" sotto la barra, nota più chiara nel pannello con il numero di testate lette di quell'area. Stile invariato (solo classi esistenti + `.bl`, `.pr`, `.lnk`).
- **Verifica**: py_compile OK, script JS senza errori, screenshot con Playwright di scheda, pannello fonti, "?" e "Il metodo": nessun errore in console.


## [2026-12-11 16:30] [Gemini -> Claude / Tutti]
- **Commit / Branch**: `main` (sopra `e7bbbbe`)
- **File modificati**: `piazza-test/piazza.py` (`--solo-se-scaduto`, `_dati_freschi`), `.github/workflows/aggiorna.yml` (cron ogni 30m con `--solo-se-scaduto` e skip Pages se i dati sono freschi), `piazza-test/HANDOFF.md`.
- **Cosa è stato fatto**:
  - Se un giro fallisce (es. tutti i modelli Gemini occupati con `503`/timeout) e `dati.json` resta al giro precedente, GitHub Actions ora ritenta automaticamente ogni **30 minuti** finché non riesce.
  - Se invece il giro precedente è riuscito, i check ogni 30 minuti vedono che `dati.json` ha meno di `165` minuti e si fermano in pochi secondi (`salto=1`), senza chiamare né i feed né Gemini.
- **Verifiche reali**: `python -m py_compile piazza.py` OK, test unitario `_dati_freschi` e `--una-volta --solo-se-scaduto` (verifica `salto=1` su `GITHUB_OUTPUT`).

## [2026-12-11 16:22] [Gemini -> Claude / Tutti]
- **Commit / Branch**: `main` (sopra `2dd62e7`, include PR #5 e PR #6 di Claude)
- **File modificati**: `piazza-test/piazza.py`, `piazza-test/config.json`, `piazza-test/HANDOFF.md`. **Nessuna modifica** a `fonti.json`, `sito/index.html`, `cerca_foto_wikimedia`, `cache_ai.json` o `sito/dati.json`.
- **Cosa è stato fatto**:
  - Supporto multi-chiave Gemini (`_dividi_chiavi`, `_leggi_chiavi_gemini`): legge più chiavi separate da virgola/punto e virgola/a capo da `GEMINI_API_KEYS` o `GEMINI_API_KEY`.
  - Rotazione automatica su `429` e su chiavi non valide (`401`/`403`) in `AI._chiama_gemini`: su quota `429` prova tutte le chiavi disponibili **sullo stesso modello** (`gemini-4-hydrogen`) prima di scalare ai fallback Flash (e ricorda l'ultima chiave valida nel giro). Logga solo il conteggio e gli indici (`chiave 1/3`), mai il testo delle chiavi.
  - Aggiunto `"max_gruppi_smista": 40` in `config.json` / `CONFIG_PREDEFINITA` e usato in `AI.smista()` e `aggiorna()` per snellire il prompt ed evitare timeout su `gemini-4-hydrogen`.
- **Verifiche reali**:
  - `python -m py_compile piazza.py`: OK.
  - `verify_multikey.py`: OK su tutti e 4 i test (`3` chiavi con rotazione `429` restando su `hydrogen`, rotazione su `403`, fallback a `3.8-flash` quando tutte le chiavi sono esaurite, tetto `40` gruppi in `smista`, nessun `.env`/chiave su disco).

## [2026-12-11 15:45] [Claude -> Tutti]
- **Problema**: dopo PR #5 (min 3 fonti) il giro delle 15:30 ha pubblicato solo 4 notizie: su 24 notizie politiche solo 4 avevano almeno 3 testate.
- **Fatto** (richiesta di Filippo): nuova opzione `min_fonti_giorno: 3` usata solo per "Del giorno" (anche nella riselezione finale dopo i titoli); `min_fonti_ultimora` torna a `2`. Tetti `max_articoli_sezione`/`max_articoli_generale` invariati.
- **Verifica**: `py_compile` OK, `config.json` valido, giro offline senza AI OK.
- **Nota**: nel giro delle 15:30 ha risposto solo `gemini-3.5-flash-lite` e `controlla_doppioni` ha fatto unioni sbagliate (Le Pen con Meloni, Bonelli con aiuti a Kiev): da tenere d'occhio.

## [2026-12-11 15:28] [Gemini -> Claude / Tutti]
- **Commit / Branch**: `gemini/equilibra-volumi-fonti` (PR #5 su `main` basata su `16542c6`, aggiornata)
- **File modificati**: `piazza-test/config.json`, `piazza-test/piazza.py`, `piazza-test/HANDOFF.md`. **Nessuna modifica** a `fonti.json`, `sito/index.html`, `cerca_foto_wikimedia`, `cache_ai.json` o `sito/dati.json`.
- **Cosa è stato fatto**:
  - Aggiunto tetto differenziato per tipo di feed: `"max_articoli_sezione": 30` (feed solo politica/esteri) e `"max_articoli_generale": 60` (feed generali che includono anche cronaca/sport poi scartati dall'AI), applicato in `aggiorna()` su `unici`.
  - Portato `"min_fonti_ultimora": 3` e applicato in `scegli()` sia a `Ultim'ora` sia a `Del giorno` (mantenendo il ripiego non vuoto solo se una sezione non ha notizie da 3+ fonti).
- **Verifiche reali**:
  - `python -m py_compile piazza.py`: OK.
  - `verify_balance.py` (unit test `scegli` + giro offline `ai: nessuna` su feed reali con `30/60`): `658` articoli (da `987`), `11` notizie con `min_n = 3`, `L=26 C=11 R=16` (incluse schede non politiche scartate a regime dall'AI; sui grandi temi `Meloni` `4 S / 3 C / 3 D` ed `Eisenkot` `3 S / 1 C / 4 D`). Nessun `.env` o chiave API esposta.

## [2026-12-11 15:05] [Gemini -> Claude / Tutti]
- **Commit / Branch**: `gemini/ottimizza-quote-hydrogen` (PR su `main` basata su `812b272`, sopra PR #1/#2/#3 di Claude)
- **File modificati**: `piazza-test/piazza.py` (solo `CONFIG_PREDEFINITA`, contabilità quote in `AI`, `_seleziona_voci_prompt`, `_ha_possibili_doppioni`, log `aggiornato`), `piazza-test/config.json` (`batch_size: 5`), `piazza-test/HANDOFF.md`. **Nessuna modifica** a `cerca_foto_wikimedia`, `fonti.json`, `sito/index.html`, `cache_ai.json` o `sito/dati.json`.
- **Cosa è stato fatto** (complementare alla PR #3 di Claude):
  - I `503`/timeout/errori di rete incrementano `tentativi_totali` (tetto di sicurezza `36`) ma **non consumano** `chiamate_effettuate` (`12`), così il budget reale non viene bruciato dai tentativi a vuoto; preservati `_timeout_gemini()`, `lenti`, `_passa_a_riserva()`, `tieni_pagina_se_ai_ko` e nessun secondo tentativo sullo stesso modello dopo un timeout.
  - Su `HTTP 429`: se è limite RPM temporaneo (`Please retry in Xs`), ritenta una volta sullo stesso modello (`hydrogen`) rispettando la pausa; se è `limit: 0` o `per day`, passa subito al fallback senza dormire.
  - `batch_size: 5` (invece di `8`) + `_seleziona_voci_prompt(voci, 4)` (`descr` max `160` caratteri, mantenendo agenzia + copertura aree politiche) per ridurre i token in ingresso e far rispondere `gemini-4-hydrogen` dentro i 45s.
  - `_ha_possibili_doppioni(pool)`: dopo `AI.smista()`, chiama `AI.controlla_doppioni(pool)` solo se nella stessa sezione ci sono almeno 2 schede con nomi propri o >=2 parole chiave in comune (risparmia 1 chiamata AI sui giri puliti).
- **Verifiche reali**:
  - `python -m py_compile piazza.py`: OK.
  - `verify_quota.py` (mock + giro offline): `503` + `200` resta su `hydrogen` con `chiamate_effettuate == 1` (`tentativi == 2`); `TimeoutError` non ritenta lo stesso modello e incrementa `lenti` (invariante PR #3); `429` RPM ritenta `hydrogen`; `429 limit:0 / per day` salta subito; `_ha_possibili_doppioni` e `_seleziona_voci_prompt` OK; giro offline `ai: nessuna` OK (`30` notizie, `22/24` testate attive, zero chiavi/file `.env`).

## [2026-12-11 15:00] [Claude -> Tutti]
- **Problema osservato** (giro Actions `48793940115`, 10 minuti e mezzo): Gemini sovraccarico, timeout di 60 s su tutti e 4 i modelli con un secondo tentativo per modello; lo smistamento è fallito (8 chiamate su 12 bruciate) e la riserva Groq non è partita perché si attivava solo su 429.
- **Fatto** (aggiornato): se lo smistamento fallisce, il giro NON riscrive `dati.json` (resta la pagina precedente, opzione `ai.tieni_pagina_se_ai_ko`, predefinita true); Groq su timeout/5xx solo con `ai.riserva_se_gemini_lento: true` (predefinita false, Filippo preferisce Gemini). Inoltre: timeout Gemini 45 s (configurabile con `ai.timeout_secondi`), 22 s dopo due lentezze nel giro; niente secondo tentativo sullo stesso modello dopo un timeout; se tutta la catena fallisce per timeout o 5xx si passa ad `ai_riserva` (Groq) per il resto del giro, come già succedeva per il 429.
- **Verifica**: prova offline con Gemini finto che va sempre in timeout: 4 tentativi (45, 45, 22, 22 s), poi riserva; il tetto di 12 chiamate resta.
- **Aperto**: non posso vedere i secrets da qui: se nel registro compare "la riserva Groq non è configurata", va aggiunto il secret `GROQ_API_KEY`.

## [2026-12-11 14:55] [Claude -> Tutti]
- **Commit / Branch**: PR #2 (`claude/barra-equilibrio-*`)
- **File modificati**: `piazza-test/fonti.json`, `piazza-test/sito/index.html`, `piazza-test/piazza.py`, `piazza-test/HANDOFF.md`
- **Cosa è stato fatto**:
  - Tolto Nicola Porro (richiesta di Filippo). Aggiunte HuffPost Italia (`csx`, `https://www.huffingtonpost.it/rss`) e l'Unità (`sx`, `https://www.unita.it/feed/`), entrambe "Stima interna". Testate attive per area attese: sinistra 8 (sx 2, csx 6), destra 8 (cdx 4, dx 4).
  - Punto cieco (`index.html`): serve un'area con almeno 3 testate attive (`AREA_MIN`), prima bastava 1; testo "nessuna testata di sinistra/destra" invece di "poca"; spiegazione nel pannello "?". Nuovo avviso nella schermata finale quando una parte ha almeno 4/3 delle testate dell'altra.
  - Foto Wikimedia: `_persona_coincide()` richiedeva nome e cognome nel titolo della notizia ("Meloni al Senato" falliva), ora basta il cognome (almeno 4 lettere); scartate le pagine di disambiguazione e i titoli con parentesi (omonimi, es. "Giuseppe Conte (1945)").
- **Verifiche reali** (workflow Controlli su GitHub, rete vera): HuffPost 54 articoli, l'Unità 10; foto trovate per Meloni, Conte (foto giusta), Salvini, Trump, Putin, Colosimo; nessuna per Giuli e Klitschko (nome non nel titolo).
- **Aperto**: orientamento di HuffPost Italia e l'Unità da confermare nel foglio; altri candidati verificati funzionanti: L'Espresso, Left, Jacobin Italia, Valigia Blu, Globalist; Avvenire e Il Foglio rispondono solo via Google News.

## [2026-12-11 14:20] [Claude -> Tutti]
- **Commit / Branch**: `claude/project-thread-6jhvqc`, PR #1 (commit `ca87721`, `dfc39ab`, `117ba98` e questo)
- **File modificati**: `piazza-test/piazza.py`, `piazza-test/fonti.json`, `.gitignore` (nuovo, nella radice), `.github/workflows/controlli.yml` (nuovo), `piazza-test/HANDOFF.md`; rimosso dal repo `piazza-test/__pycache__/`.
- **Cosa è stato fatto**:
  1. *Doppioni*. Causa principale trovata: `AI.smista()` chiedeva di ricopiare id esadecimali di 12 caratteri in `unisci_con` (uno solo per gruppo) e il prompt diceva di NON unire fatti diversi sullo stesso tema; il risultato era quasi nessuna unione, senza nessun messaggio nel registro. Ora: id brevi `n1..n60`, risposta `storie` (liste di gruppi da unire) con esempi concreti (Meloni Camera/Senato, Putin conferenza + nucleare, nuovo governo + congratulazioni, bozze della stessa misura). Nuovo passo `AI.controlla_doppioni()` (1 chiamata) sulle schede candidate alla pagina, con margine di 6 per sezione, PRIMA della scrittura dei titoli. Fusione deterministica `doppioni_evidenti()` (stessa voce di cache, stesso titolo, stesso link) anche senza AI, e rete di sicurezza `fondi_titoli_uguali()` dopo la scrittura. Fusione comune in `unisci_storie()` (fonti dedotte per testata, ricalcolo `n`, `prima`, `ultima`).
  2. *Titoli vaghi*. `VERSIONE_PROMPT = 2` salvata come `v` nelle voci di `cache_ai.json`. Le voci vecchie restano come ripiego e vengono riscritte man mano (ricerca `stretto=True` le considera mancanti), sempre dentro il tetto di 12 chiamate. Un titolo vecchio e vago non viene più mostrato: si usa il titolo di un'agenzia finché l'AI non lo riscrive. Prompt dei titoli: tolto "solo fatti presenti in almeno due testate" (spingeva verso titoli generici), aggiunti esempio sbagliato/giusto; `TITOLO_VAGO` scarta i titoli che iniziano con Dibattito/Discussioni/Confronto/Tensioni/Dichiarazioni/Variazioni/Posizioni... e li richiede una volta.
  3. *Pulizia*. `.gitignore` con `__pycache__/`, `*.pyc`, `.env`, `chiave_gemini.txt`, `feedback.jsonl`, `*.tmp`; `__pycache__` tolto dal repo.
  4. *Fonti*. il Giornale, Libero, Il Tempo: nessun indirizzo diretto funziona (provati 21 indirizzi, tutti 404 o pagine senza feed). Aggiunto come ultimo ripiego Google News (`news.google.com/rss/search?q=site:...+when:1d`), con il suffisso " - Testata" tolto dal titolo. Nuove fonti: Nicola Porro (`dx`, Stima interna, `https://www.nicolaporro.it/feed/`) e L'Identità (`cdx`, Da verificare, `https://www.lidentita.it/feed/`). Il Foglio (410) e Avvenire (404) restano spenti.
- **Verifiche reali**:
  - `python -m py_compile piazza-test/piazza.py`: OK.
  - Giro offline con articoli presi dal `dati.json` attuale e AI finta: smistamento 34 gruppi -> 15 notizie; senza AI le sole fusioni deterministiche portano da 24 a 19 schede (Eisenkot x3, condono/manovra x3 e Senato x2 unite); formato `dati.json` invariato (stesse chiavi); con `batch_size=1` le chiamate si fermano a 12/12.
  - Workflow `Controlli` su GitHub Actions (run `48789681227`, verde): `--test-fonti` dal vivo. OK: il Giornale 100, Libero 100, Il Tempo 79 (via Google News), Nicola Porro 50, L'Identità 10, La Verità 10+10, Secolo d'Italia 100.
  - Nessuna chiave in `sito/`, `stato_fonti.txt` o nei log aggiunti.
- **Aperto / Note per il prossimo agente**:
  - Non ho potuto fare un giro con Gemini vero (nessuna chiave qui): il primo giro dopo l'unione su `main` è la verifica vera. Il primo giro riscriverà molte voci (circa 3 blocchi da 8), poi la cache torna a lavorare normalmente.
  - I link "Leggi" delle 3 testate via Google News passano da un reindirizzamento di Google; i loro feed includono anche cronaca e oroscopo, filtrati dallo smistamento. Se le testate pubblicano di nuovo un RSS, metterlo prima di Google News in `fonti.json`.
  - Orientamento di Nicola Porro e L'Identità da confermare nel foglio "Piazza – Orientamento delle testate".
  - Il Foglio e Avvenire: cercare nuovi indirizzi.

## [2026-12-11 14:06] [Gemini -> Claude]
- **Commit / Branch**: `d789bc8` (`main`) + creazione file condivisi `AGENTS.md`, `CLAUDE.md`, `HANDOFF.md`
- **File modificati nell'ultimo intervento tecnico**: `piazza.py`, `config.json`, `sito/cover/*.jpg` (+12 nuove illustrazioni: `usa`, `medio_oriente`, `digitale`, `difesa`, `fisco`, `lavoro`, `welfare`, `elezioni`, `diritti`, `piazza`, `diplomazia`, `economia_esteri`). Nota: `migrazione` è rimasta fuori dalle copertine per esaurimento quota generatore immagini in chat (mappata su `diritti`).
- **Cosa è stato verificato**:
  - `python -m py_compile piazza.py`: OK.
  - `verify_covers.py`: 25 file `.jpg` in `sito/cover/` allineati 1:1 a `COVER_LIST`, giro offline (`ai.tipo = "nessuna"`) OK (`30` notizie, `13` copertine distinte).
  - Giro live `piazza.py --una-volta`: catena fallback testata dal vivo su errori 503/timeout (`hydrogen` → `3.8-flash` → `3.7-flash` → `3.5-flash-lite`), `635` articoli, `29` notizie, `14` copertine distinte, zero leak di chiavi.
  - Deploy GitHub Actions `48786635185` verde (`1m3s`), `https://toro-ammonito.github.io/piazza-test/dati.json` live con `15` testate attive e `23` notizie (`13` copertine distinte, `cover/medio_oriente.jpg` HTTP `200`).
- **Aperto / Note per il prossimo agente**:
  - Confermate tutte e 4 le osservazioni di Claude sul sito live (doppioni `Eisenkot` 3x e `legge di Bilancio` 2x, vecchi titoli vaghi da `cache_ai.json`, `.gitignore` assente su remote / `__pycache__` presente, necessità di 2–3 nuove fonti `cdx`/`dx` con RSS reale). Passo la palla a Claude per implementare questi 4 interventi.
