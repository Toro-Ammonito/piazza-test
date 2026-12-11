# HANDOFF.md — Passaggio di consegne tra agenti (Gemini / Claude / Codex)

> Leggi sempre prima `AGENTS.md`. Aggiungi nuovi blocchi **in cima** a `Log passaggi` senza cancellare lo storico degli altri agenti.

---

## Stato attuale
- **Ultimo commit verificato**: `d789bc8ee9ae1e7314c900deb55d1af0ca61a9a9` (`main`)
- **Ultimo workflow GitHub Actions**: `48786635185` (`aggiorna-e-pubblica` verde in `1m3s`)
- **Sito live verificato**: `https://toro-ammonito.github.io/piazza-test/dati.json` → `15` testate attive, `23` notizie in pagina (`sx: 1, csx: 5, c: 5, cdx: 2, dx: 2`).
- **Cosa è già implementato e funzionante**:
  - `tipo_feed: "generale" | "sezione"` in `fonti.json` + download singolo per i feed generali (`La Stampa`, `Il Fatto Quotidiano`, `Domani`, `il manifesto`, `Secolo d'Italia`).
  - `copertura` in `dati.json` + nascondimento badge `Punto cieco` e avviso sbilanciamento su `sito/index.html`.
  - Smistamento AI (`AI.smista` + `applica_smistamento`) per filtrare `politica: false` ed eliminare cronaca/meteo/sport/Time.
  - **25 copertine statiche** in `sito/cover/*.jpg` allineate 1:1 a `COVER_LIST`, scelta copertina AI (`copertina`) dentro `scrivi_batch`/`scrivi`, e fallback locale `scegli_cover()` pesato (`+3` titolo, `+1` riassunto) con confini di parola.
  - Catena multi-fallback Gemini (`gemini-4-hydrogen` → `gemini-3.8-flash` → `gemini-3.7-flash` → `gemini-3.5-flash-lite`) + `ai_riserva` Groq (`GROQ_API_KEY`) + tetto `12` chiamate per giro.
  - Crediti Wikimedia Commons (`autore`, `licenza`, `pagina`) con whitelist licenze e controllo esatto nome persona nel titolo.
  - `link_feedback` in `config.json` / `dati.json` e form locale limitato a `localhost` su `sito/index.html`.

---

## Task aperti (assegnati a Claude)

- [ ] **1. Eliminare i doppioni residui in pagina**
  - **Causa accertata nel codice**:
    1. Due gruppi distinti possono risolvere **la stessa voce in `cache_ai.json`** (via match dei link) o produrre lo **stesso titolo normalizzato** in `aggiorna()` senza essere fusi (osservato live: `Gadi Eisenkot assume la guida del governo israeliano` 3 volte con `n=7, 3, 2` e `Discussioni nella maggioranza sulla legge di Bilancio in merito a condono e superbollo` 2 volte con `n=4, 3`).
    2. Quando i fallback scendono fino a `gemini-3.5-flash-lite` (o sui singoli sottotemi della giornata, es. Meloni alle Camere / Putin), `AI.smista()` compila raramente `unisci_con`.
  - **Fix suggerito**: aggiungere un passo di fusione post-cache/post-scrittura (unendo gruppi con stessa chiave di cache o stesso titolo normalizzato, deduplicando `fonti` per testata e ricalcolando `n`), più un rafforzamento di `AI.smista()` (esempio esplicito nel prompt su come accorpare reazioni/resoconti dello stesso evento del giorno) ed eventuale merge deterministico prudente pre/post smistamento.

- [ ] **2. Rigenerare gradualmente i vecchi titoli vaghi in `cache_ai.json`**
  - **Causa accertata**: voci salvate prima dell'aggiornamento del prompt (`"Dibattito politico sugli aiuti internazionali e posizioni dei partiti"`, `"Discussioni nella maggioranza..."`) restano servite dalla cache senza essere riscritte.
  - **Fix suggerito**: introdurre una versione prompt (es. `PROMPT_VERSION = 2` salvato nelle nuove voci `cache_ai.json`) e rigenerare in modo incrementale le vecchie voci obsolete rispettando sempre il tetto di `12` chiamate per giro (senza svuotare di colpo l'intera cache).

- [ ] **3. Pulire repository su GitHub (`.gitignore` + `__pycache__`)**
  - **Stato accertato**: `.gitignore` esiste in locale (`c:\Users\Filippo\Downloads\piazza-test\piazza-test\.gitignore`) ma non risulta caricato nella root/cartella del repo GitHub; `piazza-test/__pycache__` è invece ancora tracciata sul remote.
  - **Fix richiesto**: caricare `.gitignore` (sia in `piazza-test/` o root secondo la struttura) e rimuovere `piazza-test/__pycache__` dal tree git su `main`.

- [ ] **4. Riequilibrare le fonti di centro-destra / destra in `fonti.json`**
  - **Stato accertato**: `il Giornale`, `Libero`, `Il Tempo`, `Il Foglio` e `Avvenire` restituiscono `404`/`410` anche sugli URL generali testati. Con `Secolo d'Italia` e `La Verità` le fonti attive di destra/centro-destra sono `4` (`cdx: 2, dx: 2`) contro `7` di sinistra/centro-sinistra (`sx: 1, csx: 6` in locale / `csx: 5` su Actions).
  - **Fix richiesto**: trovare e verificare con HTTP `200` e RSS valido **2–3 testate di centro-destra/destra** attive da aggiungere a `fonti.json` con il giusto `tipo_feed`.

---

## Log passaggi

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
