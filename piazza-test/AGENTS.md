# AGENTS.md — Piazza (Regole condivise per Gemini, Claude e Codex)

Questo repository contiene **Piazza**, un aggregatore di notizie politiche italiane che confronta la copertura delle testate per orientamento (`sx`, `csx`, `c`, `cdx`, `dx`) su una UI mobile statica pubblicata su GitHub Pages (`https://toro-ammonito.github.io/piazza-test/`).

---

## Vincoli tecnici non negoziabili

- **Runtime e dipendenze**: solo **Python 3.12** libreria standard — nessun `pip install`.
- **Esecuzione cloud**: GitHub Actions (`.github/workflows/aggiorna.yml`) ogni 3 ore tramite `python piazza-test/piazza.py --una-volta`; pubblica `piazza-test/sito/` su GitHub Pages e salva `cache_ai.json`, `sito/dati.json`, `stato_fonti.txt`.
- **Budget AI (Free Tier)**: massimo **12 chiamate AI per giro** (`max_chiamate_per_giro: 12`).
- **Catena modelli**: `gemini-4-hydrogen` → `gemini-3.8-flash` → `gemini-3.7-flash` → `gemini-3.5-flash-lite` → `ai_riserva` (Groq OpenAI-compatibile via `GROQ_API_KEY`).
  - *Nota verificata*: `gemini-4-neon` e `gemini-4-carbon` hanno quota `limit: 0` sul Free Tier; non impostarli come principali/fallback.
- **Asset da non rompere**:
  - `cache_ai.json` (cache per link/gruppo)
  - 25 copertine statiche in `sito/cover/*.jpg` allineate 1:1 a `COVER_LIST` in `piazza.py`
  - Crediti foto Wikimedia Commons (`autore`, `licenza` whitelist `CC0`/`Public domain`/`CC BY`/`CC BY-SA`, `pagina`)
  - PWA (`manifest.webmanifest`, `sw.js`, icone) e formato di `sito/dati.json` (`copertura`, `link_feedback`, `notizie`)
- **Sicurezza**: mai scrivere `.env`, `chiave_gemini.txt` o chiavi API nel repository, in `dati.json`, `sito/` o nei log. Non committare `__pycache__/`.

---

## Protocollo di comunicazione tra agenti (Gemini / Claude / Codex)

1. **Prima di iniziare qualsiasi modifica**: leggere `AGENTS.md` e `HANDOFF.md`.
2. **Dopo ogni intervento** (prima di consegnare o fare push):
   - Aggiornare la sezione **Stato attuale** e la checklist **Task aperti** in `HANDOFF.md`.
   - Aggiungere **in cima** alla sezione **Log passaggi** di `HANDOFF.md` un blocco firmato nel formato:
     ```markdown
     ## [YYYY-MM-DD HH:MM] [<TuoAgente> -> <ProssimoAgente o Tutti>]
     - **Commit / Branch**: ...
     - **File modificati**: ...
     - **Cosa è stato fatto e verificato**: ... (comandi eseguiti ed esiti reali osservati)
     - **Aperto / Note per il prossimo agente**: ...
     ```
3. **Regola di integrità**: non cancellare né riscrivere i blocchi storici degli altri agenti nel **Log passaggi**.
