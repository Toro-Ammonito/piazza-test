#!/usr/bin/env python3
"""
Piazza - versione di prova.

Cosa fa:
  1. ogni tot minuti legge i feed RSS delle testate elencate in fonti.json
  2. raggruppa gli articoli che parlano della stessa notizia
  3. (facoltativo) chiede a un'AI locale (Ollama o LM Studio) un titolo e un riassunto neutrali
  4. scrive sito/dati.json e serve la pagina su http://localhost:8000

Usa solo la libreria standard di Python (3.9 o più recente): non serve installare niente.

Comandi:
  python piazza.py                avvia tutto (aggiornamento + pagina)
  python piazza.py --test-fonti   controlla quali feed funzionano e esce
  python piazza.py --una-volta    aggiorna una volta i dati e esce
  python piazza.py --rete         rende la pagina visibile anche agli altri dispositivi di casa
"""
import argparse
import hashlib
import html
import json
import math
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, urljoin

BASE = os.path.dirname(os.path.abspath(__file__))
SITO = os.path.join(BASE, "sito")
DATI = os.path.join(SITO, "dati.json")
CACHE_AI = os.path.join(BASE, "cache_ai.json")
# Aumentare questo numero quando cambia il prompt di titoli e riassunti: le voci della cache
# scritte con un prompt vecchio vengono ignorate e le notizie vengono riscritte.
VERSIONE_PROMPT = 3
# Lo smistamento vede fino a tante testate per gruppo, ognuna con una lettera (a, b, c...)
MAX_VOCI_SMISTA = 15
LETTERE = "abcdefghijklmnopqrstuvwxyz"
FEEDBACK = os.path.join(BASE, "feedback.jsonl")
STATO = os.path.join(BASE, "stato_fonti.txt")
UA = "Mozilla/5.0 (compatible; PiazzaTest/0.1; lettore RSS per uso privato)"

CONFIG_PREDEFINITA = {
    "porta": 8000,
    "minuti_tra_aggiornamenti": 15,
    "ore_finestra": 36,
    "max_articoli_sezione": 30,
    "max_articoli_generale": 60,
    "min_fonti_giorno": 3,
    "min_fonti_ultimora": 2,
    "max_ultimora": 12,
    "link_feedback": "",
    "ai": {
        "tipo": "auto",
        "url": "",
        "modello": "",
        "modello_fallback": "gemini-3.8-flash",
        "modelli_fallback": ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash-lite"],
        "modello_svg": "gemini-3.5-flash-lite",
        "api_key": "",
        "thinking_level": "LOW",
        "max_gruppi_smista": 40,
        "max_gruppi_smista_extra": 30,
        "batch_size": 5,
        "pausa_secondi": 13,
        "max_chiamate_per_giro": 12,
        "max_svg_per_giro": 0,
        "media_attivi": True,
    },
    "ai_riserva": {
        "tipo": "openai",
        "url": "https://api.groq.com/openai/v1",
        "modello": "",
        "chiave_env": "GROQ_API_KEY",
    },
}

TEMI = ["europa", "parlamento", "ucraina", "manovra", "partiti", "sondaggi",
        "russia", "israele", "digitale", "giustizia", "esteri", "altro"]

PAROLE_TEMA = {
    "sondaggi": ["sondagg", "intenzioni di voto", "swg", "ipsos", "youtrend"],
    "manovra": ["manovra", "legge di bilancio", "tasse", "irpef", "pension", "condono", "emendament", "bollett"],
    "ucraina": ["ucrain", "kiev", "kyiv", "zelensk"],
    "russia": ["putin", "mosca", "cremlino", "russ"],
    "israele": ["israel", "gaza", "netanyahu", "hamas", "cisgiordania", "eisenkot"],
    "europa": [" ue ", "ue,", "bruxelles", "europe", "von der leyen", "consiglio europeo", "commissione europea"],
    "giustizia": ["magistrat", "procura", "giustizia", "nordio", "tribunale", "indagat", "csm"],
    "partiti": ["pd ", "fdi", "lega ", "m5s", "forza italia", "schlein", "conte", "salvini", "tajani",
                "congresso", "primarie", "atreju", "campo largo", "partito"],
    "parlamento": ["senato", "camera", "aula", "parlament", "decreto", "fiducia", "legge"],
    "digitale": ["digitale", "intelligenza artificiale", " ai ", "tech", "social"],
}

STOP = set("""
a ad agli ai al alla alle allo anche ancora avere aveva ben che chi ci come con contro cosa così cui da dal dalla
dalle dallo degli dei del della delle dello dentro dopo dove e ecco ed era essere fa fra gli ha hanno ho i il in
infatti io la le lei lo loro lui ma mai me mentre mi molto ne nei nel nella nelle nello noi non nostro o oggi ieri
domani ora per perché però più poi può quale quando quanto quello questa queste questi questo qui se sei senza
si sia siamo sono sta stato su sua sue sui sul sulla sulle suo tra tre tu tutti tutto un una uno vi voi già solo
sempre ultime ultima ultimo notizie news live diretta video foto ore anni anno dice detto dopo prima nuovo nuova
cosa fare fatto fino verso altro altri altra italia italiano italiana italiani governo politica premier presidente
ministro aggiornamenti oggi bene male due quattro cinque sei mila milioni miliardi euro
""".split())


# ------------------------------------------------------------------ utilità

def ora():
    return time.time()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def carica_json(percorso, predefinito):
    try:
        with open(percorso, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return predefinito


def salva_json(percorso, dati):
    tmp = percorso + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dati, f, ensure_ascii=False, indent=1)
    os.replace(tmp, percorso)


def carica_config():
    cfg = json.loads(json.dumps(CONFIG_PREDEFINITA))
    utente = carica_json(os.path.join(BASE, "config.json"), {})
    for k, v in utente.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        elif not k.startswith("_"):
            cfg[k] = v
    return cfg


def scarica(url, timeout=20, max_byte=4_000_000):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, text/xml;q=0.9, text/html;q=0.7, */*;q=0.5",
        "Accept-Language": "it-IT,it;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(max_byte), r.headers.get_content_charset()


def pulisci(testo):
    testo = re.sub(r"<[^>]+>", " ", testo or "")
    testo = html.unescape(testo)
    return re.sub(r"\s+", " ", testo).strip()


def taglia(testo, n):
    testo = testo or ""
    return testo if len(testo) <= n else testo[: n - 1].rsplit(" ", 1)[0] + "…"


# ------------------------------------------------------------------ lettura feed

def _nome(tag):
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _data(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.timestamp()
    except (TypeError, ValueError, IndexError):
        pass
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.astimezone()
        return d.timestamp()
    except ValueError:
        return None


def _titolo_principale(tag):
    """True per <title> senza namespace (RSS) o nel namespace Atom; False per media:title, itunes:title..."""
    if not isinstance(tag, str) or not tag.startswith("{"):
        return True
    return tag[1:].split("}", 1)[0].rstrip("/") == "http://www.w3.org/2005/Atom"


def leggi_feed(byte):
    try:
        radice = ET.fromstring(byte)
    except ET.ParseError:
        m = re.search(rb'encoding=["\']([\w.-]+)', byte[:300])
        enc = m.group(1).decode("ascii", "ignore") if m else "utf-8"
        try:
            t = byte.decode(enc, "replace")
        except LookupError:
            t = byte.decode("utf-8", "replace")
        t = re.sub(r"^\s*<\?xml[^>]*\?>", "", t)
        t = re.sub(r"<!DOCTYPE[^>]*>", "", t, flags=re.I)
        t = re.sub(r"&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", t)
        radice = ET.fromstring(t.encode("utf-8"))

    articoli = []
    for el in radice.iter():
        tipo = _nome(el.tag)
        if tipo not in ("item", "entry"):
            continue
        titolo = link = descr = ""
        quando = None
        for f in el:
            n = _nome(f.tag)
            if n == "title":
                # solo il titolo vero dell'articolo: <media:title> e simili (didascalie delle foto,
                # es. "Giorgia Meloni e Francesco Lollobrigida" nel feed di Open) non devono sostituirlo
                if not titolo and _titolo_principale(f.tag):
                    titolo = pulisci("".join(f.itertext()))
            elif n == "link":
                href = f.get("href")
                rel = f.get("rel", "alternate")
                if href and rel == "alternate":
                    link = href.strip()
                elif not href and (f.text or "").strip():
                    link = f.text.strip()
            elif n in ("description", "summary") and not descr:
                descr = pulisci("".join(f.itertext()))
            elif n == "encoded" and not descr:
                descr = pulisci("".join(f.itertext()))
            elif n in ("pubdate", "published", "updated", "date") and quando is None:
                quando = _data(f.text)
            elif n == "guid" and not link and (f.text or "").startswith("http"):
                link = f.text.strip()
        if titolo and link.startswith("http"):
            articoli.append({"titolo": titolo, "link": link, "descr": taglia(descr, 400), "quando": quando})
    return articoli


def scopri_feed(pagina):
    byte, cs = scarica(pagina)
    t = byte.decode(cs or "utf-8", "replace")
    for m in re.finditer(r"<link\b[^>]*>", t, re.I):
        tag = m.group(0)
        if re.search(r"application/(rss|atom)\+xml", tag, re.I):
            h = re.search(r'href=["\']([^"\']+)', tag, re.I)
            if h:
                return urljoin(pagina, html.unescape(h.group(1)))
    return None


def leggi_fonte(fonte, sez):
    """Prova gli indirizzi in ordine; se nessuno va, cerca il feed nella pagina della sezione."""
    errori = []
    candidati = list(fonte.get("feed", {}).get(sez, []))
    pagina = fonte.get("pagine", {}).get(sez)
    provati = set()

    def prova(url):
        provati.add(url)
        byte, _ = scarica(url)
        art = leggi_feed(byte)
        if not art:
            raise ValueError("feed vuoto o non riconosciuto")
        if "news.google.com" in url:
            # ripiego per le testate senza RSS: Google News aggiunge " - Nome testata" al titolo
            # e mette nel sommario solo un link, che non serve
            for a in art:
                a["titolo"] = re.sub(r"\s+[-–|]\s+[^-–|]{2,40}$", "", a["titolo"]).strip()
                a["descr"] = ""
        return art

    for url in candidati:
        try:
            return url, prova(url), None
        except Exception as e:  # noqa: BLE001 - qualsiasi errore di rete o di formato
            errori.append(f"{url}: {e.__class__.__name__} {str(e)[:80]}")
    if pagina:
        try:
            trovato = scopri_feed(pagina)
            if trovato and trovato not in provati:
                return trovato, prova(trovato), None
            errori.append(f"{pagina}: nessun feed trovato nella pagina")
        except Exception as e:  # noqa: BLE001
            errori.append(f"{pagina}: {e.__class__.__name__} {str(e)[:80]}")
    return None, [], "; ".join(errori) or "nessun indirizzo indicato"


def leggi_tutto(fonti):
    lavori = []
    for f in fonti:
        if f.get("tipo_feed") == "generale":
            sez = "gen" if (f.get("feed", {}).get("gen") or f.get("pagine", {}).get("gen")) else "it"
            if f.get("feed", {}).get(sez) or f.get("pagine", {}).get(sez):
                lavori.append((f, sez))
        else:
            for s in ("it", "es"):
                if f.get("feed", {}).get(s) or f.get("pagine", {}).get(s):
                    lavori.append((f, s))
    risultati = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for (f, s), (url, art, err) in zip(lavori, pool.map(lambda fs: leggi_fonte(*fs), lavori)):
            risultati.append({"fonte": f, "sez": s, "url": url, "articoli": art, "errore": err})
    return risultati


# ------------------------------------------------------------------ raggruppamento

def senza_accenti(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def parole(testo):
    t = senza_accenti(testo.lower())
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    out = set()
    for w in t.split():
        if len(w) < 3 or w in STOP or w.isdigit() and len(w) < 4:
            continue
        out.add(w[:7])
    return out


def raggruppa(articoli):
    """Unisce gli articoli che condividono abbastanza parole importanti nel titolo."""
    if not articoli:
        return []
    for a in articoli:
        a["_p"] = parole(a["titolo"])
    df = {}
    for a in articoli:
        for w in a["_p"]:
            df[w] = df.get(w, 0) + 1
    n = len(articoli)
    peso = {w: math.log((n + 1) / c) + 0.2 for w, c in df.items()}

    tetto = max(8, 0.1 * n)  # parole troppo frequenti non bastano per unire due articoli

    def somiglianza(a, b):
        comuni = a["_p"] & b["_p"]
        if sum(1 for w in comuni if df[w] <= tetto) < 2:
            return 0.0
        pc = sum(peso[w] for w in comuni)
        pa = sum(peso[w] for w in a["_p"]) or 1
        pb = sum(peso[w] for w in b["_p"]) or 1
        return pc / min(pa, pb)

    gruppi = []
    for a in sorted(articoli, key=lambda x: -x["quando"]):
        migliore, valore = None, 0.0
        for g in gruppi:
            v = max(somiglianza(a, b) for b in g[:3])  # confronta con i primi articoli del gruppo, evita catene
            if v > valore:
                migliore, valore = g, v
        if migliore is not None and valore >= 0.42:
            migliore.append(a)
        else:
            gruppi.append([a])
    return gruppi


def tema_da_parole(testo, sez):
    t = " " + senza_accenti(testo.lower()) + " "
    for tema, chiavi in PAROLE_TEMA.items():
        if any(senza_accenti(k) in t for k in chiavi):
            return tema
    return "esteri" if sez == "es" else "altro"


COVER_LIST = [
    "banche", "clima", "difesa", "digitale", "diplomazia", "diritti",
    "economia_esteri", "elezioni", "energia", "esteri", "europa", "fisco",
    "giustizia", "governo", "lavoro", "medio_oriente",
    "parlamento", "partiti", "piazza", "russia", "sicurezza", "sondaggi",
    "ucraina", "usa", "welfare",
]

ART = {
    "europa": "europa", "parlamento": "parlamento", "ucraina": "ucraina",
    "manovra": "fisco", "partiti": "partiti", "sondaggi": "sondaggi",
    "russia": "russia", "israele": "medio_oriente", "digitale": "digitale",
    "giustizia": "giustizia", "esteri": "esteri", "altro": "governo",
}

PAROLE_COVER = [
    ("clima", ["ciclon", "terremot", "terremoto", "sismico", "sisma", "alluvion", "maltemp", "clima", "climatic", "uragano", "tempesta", "siccita", "co2", "emission"]),
    ("energia", ["bollett", "energi", "gas", "petrolio", "rinnovabil", "nucleare civile", "elettric"]),
    ("digitale", ["digitale", "euro digitale", "portafoglio digitale", "social", "minori", "under 13", "under 16", "tiktok", "smartphone", "intelligenza artificiale", "nvidia", "chip", "privacy", "tech"]),
    ("difesa", ["missil", "dron", "esercit", "nato", "arsenal", "nucleare", "armamenti", "difesa", "raid", "bombardament", "tank", "flotta", "militar"]),
    ("medio_oriente", ["israel", "gaza", "netanyahu", "hamas", "eisenkot", "knesset", "cisgiordania", "hezbollah", "libano", "beirut", "iran", "teheran", "medio oriente"]),
    ("usa", ["trump", "casa bianca", "washington", "stati uniti", "pentagono", "congresso usa", "biden", "dazi usa"]),
    ("welfare", ["sanita", "ospedal", "medici", "scuola", "universita", "student", "pensioni", "welfare", "inps", "ricover"]),
    ("lavoro", ["lavor", "sciopero", "sindacat", "salari", "stipend", "cassa integrazione", "licenziament", "ex ilva", "fabbric", "occupazione"]),
    ("diritti", ["diritti", "dovere coniugale", "divorzio", "aborto", "fine vita", "parita", "lgbt", "cittadinanza", "eutanasia", "migrant", "immigraz", "mediterraneo", "scafist", "asilo", "centri in albania", "sbarchi", "rimpatri"]),
    ("piazza", ["protest", "corteo", "manifestazion", "scioperanti", "piazza", "scontri in strada"]),
    ("elezioni", ["elezion", "referendum", "urne", "ballottagg", "seggi", "voto regional", "voto amministrativ"]),
    ("giustizia", ["giustizi", "arrest", "mandato di cattura", "procura", "magistrat", "tribunal", "grazia", "detenut", "indagat", "reato", "via d'amelio", "nordio", "csm"]),
    ("sondaggi", ["sondagg", "intenzioni di voto", "swg", "ipsos", "youtrend", "consensi"]),
    ("fisco", ["manovra", "legge di bilancio", "tasse", "irpef", "condono", "superbonus", "spalma-crediti", "superbollo", "fisco", "fiscale", "iva", "aliquot", "rottamazione"]),
    ("banche", ["banca centrale", "banche", "tassi", "bce", "fed", "inflazion", "spread", "borsa", "monetari", "mercati", "credito", "mutui"]),
    ("economi_ph", []),
    ("economia_esteri", ["dazi", "commercio globale", "wto", "materie prime", "rotte marittime", "export", "importazioni", "recessione"]),
    ("diplomazia", ["vertice", "g7", "g20", "onu", "trattato", "negoziat", "tregua", "cessate il fuoco", "ambasciat"]),
    ("sicurezza", ["sicurezza", "polizia", "carabinieri", "terrorismo", "mafia", "criminalita", "cyber", "attacco informatico"]),
    ("ucraina", ["ucrain", "kiev", "kyiv", "zelensk", "zaporizhzhia", "dnipro", "donbass"]),
    ("russia", ["putin", "mosca", "cremlino", "russ", "kaliningrad", "lavrov"]),
    ("europa", ["consiglio europeo", "bilancio ue", "parlamento ue", "consiglio ue", "bruxelles", "commissione europea", "unione europea", "ue", "von der leyen"]),
    ("partiti", ["opposizion", "maggioranz", "partit", "campo largo", "atreju", "schlein", "conte", "calenda", "vannacci", "salvini", "forza italia", "m5s", "fdi", "pd", "lega"]),
    ("governo", ["palazzo chigi", "consiglio dei ministri", "quirinale", "mattarella", "governo", "decreto legge", "meloni"]),
    ("parlamento", ["parlamento", "camera", "senato", "aula", "montecitorio", "palazzo madama", "fiducia", "risoluzion"]),
    ("esteri", ["esteri", "mondo", "colombia", "cina", "pechino", "francia", "parigi", "germania", "berlino", "londra", "regno unito"]),
]
PAROLE_COVER = [(c, k) for c, k in PAROLE_COVER if c in COVER_LIST and k]

INDIZI_IT = (
    "italian", "meloni", "mattarella", "parlamento italiano", "montecitorio", "palazzo madama",
    "quirinale", "palazzo chigi", "salvini", "tajani", "schlein", "giuseppe conte", "calenda",
    " pd ", " fdi ", " m5s ", " lega ", "forza italia", "manovra", "condono",
    "superbonus", "atreju", "roma", "milano", "bollett",
)
INDIZI_ES = (
    "maldive", "sri lanka", "venezuela", "caracas", "canton vallese", "svizzera",
    "trump", "stati uniti", "washington", "knesset", "israele", "gaza", "netanyahu",
    "eisenkot", "putin", "mosca", "cremlino", "iran", "teheran", "colombia", "nvidia",
    "huang", " fbi ", "patel", " afd ", "weidel", "regno unito", "diana", "amodei",
    "chernihiv", "banche centrali",
)


def classifica_sez(titolo, riassunto, tema, sez_feed, sez_ai=None):
    if sez_ai in ("it", "es"):
        return sez_ai
    t = " " + senza_accenti((titolo + " " + riassunto).lower()) + " "
    ha_it = any(k in t for k in INDIZI_IT)
    ha_es = any(k in t for k in INDIZI_ES)
    if tema in ("esteri", "ucraina", "russia", "israele") and not ha_it:
        return "es"
    if ha_es and not ha_it:
        return "es"
    if ha_it and not ha_es:
        return "it"
    if tema in ("esteri", "ucraina", "russia", "israele"):
        return "es"
    return sez_feed


def _match_chiave_cover(testo_norm, chiave):
    k = senza_accenti(chiave or "").strip().lower()
    if not k:
        return False
    if " " not in k and len(k) <= 3:
        return bool(re.search(rf"\b{re.escape(k)}\b", testo_norm))
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(k)}", testo_norm))


def scegli_cover(titolo, riassunto, tema, sez, ultima_cover=None, cover_ai=None):
    if cover_ai in COVER_LIST:
        return cover_ai
    t_tit = " " + senza_accenti((titolo or "").lower()) + " "
    t_ria = " " + senza_accenti((riassunto or "").lower()) + " "
    punteggi = []
    for idx, (cov, chiavi) in enumerate(PAROLE_COVER):
        score = 0
        for k in chiavi:
            if _match_chiave_cover(t_tit, k):
                score += 3
            elif _match_chiave_cover(t_ria, k):
                score += 1
        if score > 0:
            punteggi.append((score, -idx, cov))
    if punteggi:
        punteggi.sort(reverse=True)
        top_score, _, top_cov = punteggi[0]
        if top_cov == ultima_cover and len(punteggi) > 1 and punteggi[1][0] >= top_score - 1:
            return punteggi[1][2]
        return top_cov
    base = ART.get(tema, "esteri" if sez == "es" else "governo")
    if base == ultima_cover:
        if sez == "it":
            return "parlamento" if base == "governo" else "governo"
        return "diplomazia" if base == "esteri" else "esteri"
    return base


# ------------------------------------------------------------------ AI (Gemini API o locale)

def _leggi_chiave_env(nome_env, cfg=None, chiave_cfg="api_key"):
    chiave = os.environ.get(nome_env, "").strip()
    if chiave:
        return chiave
    if isinstance(cfg, dict):
        chiave = str(cfg.get(chiave_cfg, "")).strip()
        if chiave:
            return chiave
    env_path = os.path.join(BASE, ".env")
    if os.path.isfile(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for riga in f:
                    s = riga.strip()
                    if not s or s.startswith("#"):
                        continue
                    if s.startswith(nome_env + "="):
                        val = s.split("=", 1)[1].strip()
                        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                            val = val[1:-1].strip()
                        if val:
                            return val
        except OSError:
            pass
    return ""


def _dividi_chiavi(raw):
    viste, out = set(), []
    for parte in re.split(r"[,;\r\n]+", str(raw or "")):
        val = parte.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1].strip()
        if val and val not in viste:
            viste.add(val)
            out.append(val)
    return out


def _leggi_chiavi_gemini(cfg):
    chiavi, viste = [], set()

    def aggiungi(raw):
        for c in _dividi_chiavi(raw):
            if c not in viste:
                viste.add(c)
                chiavi.append(c)

    for nome_env in ("GEMINI_API_KEYS", "GEMINI_API_KEY"):
        aggiungi(_leggi_chiave_env(nome_env, cfg))
    if not chiavi and isinstance(cfg, dict):
        aggiungi(cfg.get("api_key", ""))
    txt_path = os.path.join(BASE, "chiave_gemini.txt")
    if os.path.isfile(txt_path):
        try:
            with open(txt_path, "r", encoding="utf-8") as f:
                for riga in f:
                    s = riga.strip()
                    if s and not s.startswith("#"):
                        aggiungi(s)
        except OSError:
            pass
    return chiavi


def _leggi_chiave_gemini(cfg):
    chiavi = _leggi_chiavi_gemini(cfg)
    return chiavi[0] if chiavi else ""


WIKIMEDIA_UA = "PiazzaNewsApp/0.2 (https://github.com/Toro-Ammonito/piazza-test)"
MEDIA_SCARTA = (
    ".svg", ".gif", ".tif", ".tiff", ".pdf", ".ogv", ".webm",
    "logo", "flag_of", "flag ", "bandiera", "coat_of_arms", "stemma",
    "emblem", "seal", "icon", "map", "mappa", "locator", "diagram",
    "chart", "graph", "blank", "screenshot", "signature", "firma",
    "autograph", "wikinews", "commons-logo", "consiglio_regionale",
    "floatplane", "skyline",
)
_NO_QUERY = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "di", "da", "in",
    "su", "per", "con", "tra", "fra", "del", "della", "dei", "delle", "al",
    "alla", "nel", "nella", "sul", "sulla", "nuovo", "nuova", "nuovi", "due",
    "tre", "intesa", "scontro", "stretta", "riunione", "scossa", "venduto",
    "dichiarazioni", "decisioni", "conferenza", "attacchi", "riduzione",
    "opposizione", "tensione", "viaggio", "consiglio", "bilancio", "manovra",
    "fiducia", "governo", "decreto", "stato", "paese", "leader", "rivista",
    "condono", "superbonus", "aula", "parlamento", "camera", "senato",
}
_ALIAS_QUERY = {"ue": "European Union", "fbi": "FBI", "nato": "NATO", "ceo": ""}


def _chiave_foto(url):
    return (url or "").split("?", 1)[0].rsplit("/", 1)[-1].lower()


def _media_valida(url, etichetta, w, h, usate):
    if not url or not url.startswith("https://") or url in usate or _chiave_foto(url) in usate:
        return False
    if w < 420 or h < 240:
        return False
    ratio = w / float(h)
    if ratio < 0.55 or ratio > 2.6:
        return False
    testo = (url + " " + (etichetta or "")).lower()
    return not any(b in testo for b in MEDIA_SCARTA)


def _fetch_json_wm(url):
    req = urllib.request.Request(url, headers={"User-Agent": WIKIMEDIA_UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


_LUOGHI_ISTITUZIONI = (
    "palazzo", "montecitorio", "madama", "quirinale", "chigi", "parlamento", "parliament",
    "senato", "camera", "knesset", "consiglio", "commissione", "unione", "european",
    "banca", "bank", "casa bianca", "white house", "cremlino", "kremlin", "nato", "onu",
)


def _licenza_ammessa(licenza):
    s = re.sub(r"\s+", " ", (licenza or "").strip()).lower()
    if not s:
        return False
    if s in ("cc0", "cc-zero", "public domain", "pd") or s.startswith(("cc0 ", "public domain", "pd-")):
        return True
    if "nc" in s or "nd" in s:
        return False
    return bool(re.match(r"^cc[- ]by(?:[- ]sa)?(?:[- ]\d+(?:\.\d+)?)?(?:[ -].*)?$", s))


def _estrai_crediti_imageinfo(ii):
    em = ii.get("extmetadata") or {}
    autore_raw = (em.get("Artist") or {}).get("value") or (em.get("Credit") or {}).get("value") or ""
    autore = taglia(pulisci(autore_raw), 60) or "Wikimedia Commons"
    licenza = taglia(pulisci((em.get("LicenseShortName") or {}).get("value", "")), 40)
    pagina = ii.get("descriptionurl") or ""
    if not _licenza_ammessa(licenza) or not pagina.startswith("https://"):
        return None
    return {"autore": autore, "licenza": licenza, "pagina": pagina}


def _metadati_commons(nome_file):
    if not nome_file:
        return None
    titolo_file = nome_file if nome_file.startswith("File:") else "File:" + nome_file
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query"
        f"&titles={quote(titolo_file)}&prop=imageinfo&iiprop=url|extmetadata&format=json"
    )
    try:
        d = _fetch_json_wm(url)
        pages = d.get("query", {}).get("pages", {}).values()
        for p in pages:
            if p.get("missing") is not None:
                continue
            ii = (p.get("imageinfo") or [None])[0]
            if ii:
                return _estrai_crediti_imageinfo(ii)
    except Exception:  # noqa: BLE001
        pass
    return None


def _titolo_combacia(titolo, toks):
    t = senza_accenti((titolo or "").lower())
    if not toks:
        return False
    trovati = sum(1 for tok in toks if re.search(rf"\b{re.escape(tok)}\b", t))
    if len(toks) == 1:
        return trovati == 1
    if len(toks) == 2:
        return trovati == 2
    return trovati >= max(2, len(toks) - 1)


def _persona_coincide(page_title, query, titolo_notizia):
    pt = senza_accenti(re.sub(r"\s*\([^)]*\)$", "", page_title or "").strip().lower())
    qn = senza_accenti((query or "").strip().lower())
    if not pt:
        return False
    if any(k in pt or k in qn for k in _LUOGHI_ISTITUZIONI):
        return pt == qn or _titolo_combacia(page_title, [w for w in re.findall(r"[a-z0-9]+", qn) if len(w) >= 3])
    if pt != qn or "(" in (page_title or ""):
        # "Giuseppe Conte (1945)" è un omonimo: per le persone serve la pagina con il nome esatto
        return False
    if titolo_notizia:
        # i titoli citano quasi sempre solo il cognome ("Meloni al Senato"): basta quello
        tn = senza_accenti(titolo_notizia.lower())
        cognome = pt.split()[-1]
        return bool(re.search(rf"\b{re.escape(pt)}\b", tn) or
                    (len(cognome) >= 4 and re.search(rf"\b{re.escape(cognome)}\b", tn)))
    return True


def cerca_foto_wikimedia(query, usate=None, titolo_notizia=""):
    q = pulisci(query)
    if not q:
        return None
    toks = [t for t in re.findall(r"[a-z0-9]+", senza_accenti(q.lower())) if len(t) >= 3]
    if not toks:
        return None
    usate = usate if usate is not None else set()
    for host in ("it.wikipedia.org", "en.wikipedia.org"):
        url = (
            f"https://{host}/w/api.php?action=query&generator=search"
            f"&gsrsearch={quote(q)}&gsrlimit=2&prop=pageimages|pageprops&piprop=thumbnail|name&pithumbsize=900"
            f"&ppprop=disambiguation&format=json"
        )
        try:
            d = _fetch_json_wm(url)
            pages = sorted(d.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
            for p in pages:
                ptitle = p.get("title", "")
                if "disambiguation" in (p.get("pageprops") or {}):
                    continue  # pagina di disambiguazione: la foto può essere di un omonimo
                if not _titolo_combacia(ptitle, toks):
                    continue
                if not _persona_coincide(ptitle, q, titolo_notizia):
                    continue
                th = p.get("thumbnail") or {}
                src = th.get("source", "")
                w, h = int(th.get("width") or 0), int(th.get("height") or 0)
                eti = ptitle + " " + (p.get("pageimage") or "")
                if not _media_valida(src, eti, w, h, usate):
                    continue
                cred = _metadati_commons(p.get("pageimage"))
                if not cred:
                    continue
                return {
                    "tipo": "foto", "url": src,
                    "autore": cred["autore"], "licenza": cred["licenza"], "pagina": cred["pagina"],
                    "ritratto": h > w * 1.05,
                }
        except Exception:  # noqa: BLE001
            pass

    qn = senza_accenti(q.lower())
    if not any(k in qn for k in _LUOGHI_ISTITUZIONI):
        return None
    commons_url = (
        "https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrnamespace=6"
        f"&gsrsearch={quote('filetype:bitmap ' + q)}&gsrlimit=8&prop=imageinfo&iiprop=url|size|mime|extmetadata&iiurlwidth=900&format=json"
    )
    try:
        d = _fetch_json_wm(commons_url)
        pages = sorted(d.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for p in pages:
            if not _titolo_combacia(p.get("title", ""), toks):
                continue
            ii = (p.get("imageinfo") or [{}])[0]
            if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
                continue
            src = ii.get("thumburl") or ii.get("url") or ""
            w = int(ii.get("thumbwidth") or ii.get("width") or 0)
            h = int(ii.get("thumbheight") or ii.get("height") or 0)
            if not _media_valida(src, p.get("title") or "", w, h, usate):
                continue
            cred = _estrai_crediti_imageinfo(ii)
            if not cred:
                continue
            return {
                "tipo": "foto", "url": src,
                "autore": cred["autore"], "licenza": cred["licenza"], "pagina": cred["pagina"],
                "ritratto": h > w * 1.05,
            }
    except Exception:  # noqa: BLE001
        pass
    return None


def _query_da_titolo(titolo):
    parole_t = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'-]{1,}", titolo or "")
    scelte = []
    for idx, w in enumerate(parole_t):
        low = w.lower().strip("'-")
        if low in _ALIAS_QUERY:
            val = _ALIAS_QUERY[low]
            if val and val not in scelte:
                scelte.append(val)
            continue
        if not w[0].isupper() or low in _NO_QUERY:
            continue
        if idx == 0 and len(low) < 5:
            continue
        if w not in scelte:
            scelte.append(w)
        if len(scelte) >= 3:
            break
    return " ".join(scelte)


def pulisci_svg(raw, prefisso):
    if not raw or not isinstance(raw, str):
        return None
    m = re.search(r"<svg\b[^>]*>.*?</svg>", raw, re.I | re.S)
    if not m:
        return None
    svg = m.group(0).strip()
    if len(svg) > 14000:
        return None
    svg = re.sub(r"<\s*(script|foreignObject|iframe|object|embed|image)\b[^>]*>.*?</\s*\1\s*>", "", svg, flags=re.I | re.S)
    svg = re.sub(r"<\s*(script|foreignObject|iframe|object|embed|image)\b[^>]*/>", "", svg, flags=re.I)
    svg = re.sub(r"\s+on[a-z]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", "", svg, flags=re.I)
    svg = re.sub(r"javascript:", "", svg, flags=re.I)
    svg = re.sub(
        r"^<svg\b[^>]*>",
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 240" preserveAspectRatio="xMidYMid slice">',
        svg,
        count=1,
        flags=re.I,
    )
    safe_p = re.sub(r"[^a-zA-Z0-9_-]", "", str(prefisso or "x"))[:12] or "x"
    ids = re.findall(r'\bid\s*=\s*["\']([^"\']+)["\']', svg)
    for oid in sorted(set(ids), key=len, reverse=True):
        nid = f"s{safe_p}_{oid}"
        svg = re.sub(rf'\bid\s*=\s*(["\']){re.escape(oid)}\1', f'id="{nid}"', svg)
        svg = svg.replace(f"url(#{oid})", f"url(#{nid})")
        svg = re.sub(rf'href\s*=\s*(["\'])#{re.escape(oid)}\1', f'href="#{nid}"', svg)
    return svg


# Titoli che non dicono chi ha fatto cosa: vengono scartati e la notizia viene richiesta di nuovo.
TITOLO_VAGO = re.compile(
    r"^(il |la |lo |i |gli |le |un |una )?(dibattit|discussion|confront|tension|dichiarazion|variazion|"
    r"posizion|polemich|reazion|aggiornament|svilupp|novita|scontro politic)"
)


class AI:
    def __init__(self, cfg, cfg_riserva=None):
        self.cfg = cfg
        self.riserva_cfg = cfg_riserva or {}
        self.tipo = None
        self.url = None
        self.modello = None
        self.api_key = None
        self.api_keys = []
        self.idx_chiave = 0
        self.ultima_chiamata = 0.0
        self.ultima_svg = 0.0
        self.bloccata_quota = False
        self.usando_riserva = False
        self.riserva_url = str(self.riserva_cfg.get("url") or "https://api.groq.com/openai/v1").rstrip("/")
        self.riserva_modello = str(self.riserva_cfg.get("modello") or "").strip()
        chiave_env = str(self.riserva_cfg.get("chiave_env") or "GROQ_API_KEY").strip()
        self.riserva_key = _leggi_chiave_env(chiave_env, self.riserva_cfg) if self.riserva_cfg else ""
        self.chiamate_effettuate = 0
        self.lenti = 0
        self.tentativi_totali = 0
        self.max_chiamate = max(1, int(cfg.get("max_chiamate_ai") or cfg.get("max_chiamate_per_giro") or 12))
        self.max_tentativi = max(24, self.max_chiamate * 3)
        self.modelli_usati = []
        self.cache = {k: v for k, v in carica_json(CACHE_AI, {}).items() if isinstance(v, dict)}
        vecchie = sum(1 for v in self.cache.values() if not self._aggiornata(v))
        if vecchie:
            log(f"AI: cache, {vecchie} riassunti scritti con un prompt vecchio: verranno riscritti "
                f"man mano che le notizie tornano in pagina (versione prompt {VERSIONE_PROMPT})")

    def _ha_budget(self):
        return self.chiamate_effettuate < self.max_chiamate and self.tentativi_totali < self.max_tentativi

    def _get(self, url):
        byte, _ = scarica(url, timeout=4)
        return json.loads(byte.decode("utf-8"))

    def _post(self, url, corpo, timeout=120, headers=None):
        hdrs = {"Content-Type": "application/json"}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, data=json.dumps(corpo).encode("utf-8"), headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def prepara(self):
        tipo = self.cfg.get("tipo", "auto")
        modello = self.cfg.get("modello", "")
        self.tipo = None
        self.api_key = None
        self.api_keys = []
        self.idx_chiave = 0
        self.bloccata_quota = False
        if tipo == "nessuna":
            return
        if tipo in ("auto", "gemini"):
            chiavi = _leggi_chiavi_gemini(self.cfg)
            if chiavi:
                self.tipo = "gemini"
                self.api_keys = chiavi
                self.idx_chiave = 0
                self.api_key = chiavi[0]
                self.url = (self.cfg.get("url") or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
                self.modello = modello or "gemini-4-hydrogen"
                if len(chiavi) > 1:
                    log(f"AI: caricate {len(chiavi)} chiavi Gemini")
                return
            if tipo == "gemini":
                log("AI: chiave Gemini mancante (imposta GEMINI_API_KEY o crea .env)")
                return
        if tipo in ("auto", "ollama"):
            url = self.cfg.get("url") or "http://localhost:11434"
            try:
                nomi = [m["name"] for m in self._get(url + "/api/tags").get("models", [])]
                nomi = [m for m in nomi if "embed" not in m.lower()]
                if nomi:
                    self.tipo, self.url = "ollama", url
                    self.modello = modello if modello in nomi or modello else nomi[0]
                    return
            except Exception:  # noqa: BLE001
                pass
        if tipo in ("auto", "openai"):
            url = self.cfg.get("url") if tipo == "openai" and self.cfg.get("url") else "http://localhost:1234"
            try:
                nomi = [m["id"] for m in self._get(url + "/v1/models").get("data", [])]
                nomi = [m for m in nomi if "embed" not in m.lower()]
                if nomi:
                    self.tipo, self.url = "openai", url
                    self.modello = modello or nomi[0]
                    return
            except Exception:  # noqa: BLE001
                pass

    def nome(self):
        if self.usando_riserva:
            return f"{self.riserva_modello or 'Groq'} (riserva)"
        if self.tipo == "gemini":
            etichetta = "Vertex AI" if "aiplatform.googleapis.com" in (self.url or "") else "Gemini API"
            return f"{self.modello} ({etichetta})"
        if self.tipo == "ollama":
            return f"{self.modello} (Ollama)"
        if self.tipo == "openai":
            return f"{self.modello} (server locale)"
        return None

    def _chiave_cache(self, gruppo_id, voci):
        return hashlib.sha1((gruppo_id + "|" + "|".join(sorted(v["link"] for v in voci))).encode()).hexdigest()

    def _links_voci(self, voci):
        return sorted({v["link"].split("?")[0] for v in voci if v.get("link")})

    @staticmethod
    def _aggiornata(voce):
        try:
            return int(voce.get("v") or voce.get("prompt_v") or 0) >= VERSIONE_PROMPT
        except (TypeError, ValueError):
            return False

    def _trova_cache(self, gruppo_id, voci, stretto=False):
        """Cerca un riassunto già scritto per questa notizia.

        Preferisce sempre le voci scritte con il prompt attuale.
        stretto=True (si usa per decidere cosa riscrivere): va bene solo una voce col prompt attuale
        che copriva almeno metà degli articoli di adesso. Le voci vecchie restano usabili come ripiego
        (stretto=False) finché l'AI non le riscrive, così la cache si rinnova a poco a poco
        senza superare il tetto di chiamate per giro.
        """
        links_set = set(self._links_voci(voci))
        migliore, k_migliore, punteggio_max = None, None, (0, 0)
        for k, v in self.cache.items():
            if not isinstance(v, dict):
                continue
            comuni = len(links_set.intersection(v.get("links") or ()))
            if k == gruppo_id:
                comuni = max(comuni, 1)
            if not comuni:
                continue
            punteggio = (1 if self._aggiornata(v) else 0, comuni)
            if punteggio > punteggio_max:
                migliore, k_migliore, punteggio_max = v, k, punteggio
        if migliore is None:
            return None, None
        if stretto:
            aggiornata, _ = punteggio_max
            # "links" cresce a ogni giro con i nuovi articoli, "links_scritti" sono quelli che l'AI
            # aveva davvero letto: se ora meno di metà degli articoli era tra quelli letti, la notizia
            # è cambiata (es. si è aggiunta la tregua Trump-Putin a un gruppo sull'autobomba a Kiev)
            # e il titolo va riscritto.
            letti = len(links_set.intersection(migliore.get("links_scritti") or migliore.get("links") or ()))
            if not aggiornata or (links_set and letti * 2 < len(links_set)):
                return None, None
        return k_migliore, migliore

    def _unisci_links(self, entry, voci):
        if not isinstance(entry, dict):
            return
        esistenti = list(entry.get("links") or ())
        visti = set(esistenti)
        for lnk in self._links_voci(voci):
            if lnk not in visti:
                esistenti.append(lnk)
                visti.add(lnk)
        if esistenti:
            entry["links"] = esistenti[:20]

    def _catena_modelli(self):
        catena = []
        candidati = [self.modello]
        extra = self.cfg.get("modelli_fallback")
        if isinstance(extra, list):
            candidati.extend(extra)
        fb = self.cfg.get("modello_fallback")
        if fb:
            candidati.append(fb)
        for m in candidati:
            s = str(m or "").strip()
            if s and s not in catena:
                catena.append(s)
        return catena

    def _timeout_gemini(self, modello="", lungo=None):
        # Gemini sovraccarico risponde con timeout: dopo due lentezze nel giro aspettiamo meno.
        # Per le richieste pesanti (smistamento) i modelli gemini-4, che ragionano di più,
        # hanno un timer dedicato più lungo; i modelli di riserva usano quello normale.
        base = int(self.cfg.get("timeout_secondi", 45) or 45)
        if lungo and "gemini-4" in modello:
            return max(base, int(lungo))
        return max(20, base // 2) if self.lenti >= 2 else base

    def _passa_a_riserva(self, prompt, motivo):
        """Tutta la catena Gemini ha fallito per sovraccarico: passa a Groq per il resto del giro."""
        if not self.cfg.get("riserva_se_gemini_lento", False):
            log(f"AI: tutta la catena Gemini non risponde ({motivo})")
            return None
        if self.riserva_key and self.riserva_url:
            log(f"AI: tutta la catena Gemini non risponde ({motivo}), attivo ai_riserva per il resto del giro")
            self.usando_riserva = True
            self.tipo = "riserva"
            return self._chiama_riserva(prompt)
        log(f"AI: tutta la catena Gemini non risponde ({motivo}) e la riserva Groq non è configurata")
        return None

    def _chiama_gemini(self, prompt, schema, timeout_lungo=None):
        pausa = float(self.cfg.get("pausa_secondi", 13) or 0)
        if pausa > 0 and self.ultima_chiamata > 0:
            attesa = pausa - (ora() - self.ultima_chiamata)
            if attesa > 0:
                time.sleep(attesa)

        catena = self._catena_modelli()
        if not catena:
            return None

        def costruisci_corpo(mod):
            gen_cfg = {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "responseSchema": schema,
            }
            tl = str(self.cfg.get("thinking_level", "")).strip().upper()
            if "gemini-4" in mod and tl in ("LOW", "MEDIUM", "HIGH", "XHIGH"):
                gen_cfg["thinkingConfig"] = {"thinkingLevel": tl}
            return {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gen_cfg}

        idx = 0
        ritentato_429 = False
        ritentato_err = False
        chiavi_provate = 0
        while idx < len(catena):
            modello_corrente = catena[idx]
            if not self._ha_budget():
                log(f"AI: raggiunto budget massimo di {self.max_chiamate} chiamate per giro (tentativi {self.tentativi_totali})")
                self.bloccata_quota = True
                return None
            endpoint = f"{self.url}/models/{modello_corrente}:generateContent"
            corpo = costruisci_corpo(modello_corrente)
            try:
                self.tentativi_totali += 1
                r = self._post(endpoint, corpo, timeout=self._timeout_gemini(modello_corrente, timeout_lungo), headers={"x-goog-api-key": self.api_key})
                self.ultima_chiamata = ora()
                parti = (r or {}).get("candidates", [{}])[0].get("content", {}).get("parts", [])
                testo = "".join(p.get("text", "") for p in parti if not p.get("thought"))
                m = re.search(r"\{.*\}", testo, re.S)
                dati = json.loads(m.group(0)) if m else {}
                if not isinstance(dati, dict) or not dati:
                    raise ValueError("risposta JSON vuota")
                self.chiamate_effettuate += 1
                if modello_corrente not in self.modelli_usati:
                    self.modelli_usati.append(modello_corrente)
                return dati
            except urllib.error.HTTPError as e:
                self.ultima_chiamata = ora()
                dettaglio = e.read().decode("utf-8", "replace")
                if e.code == 429:
                    if len(self.api_keys) > 1 and chiavi_provate < len(self.api_keys) - 1:
                        prev = self.idx_chiave
                        self.idx_chiave = (self.idx_chiave + 1) % len(self.api_keys)
                        self.api_key = self.api_keys[self.idx_chiave]
                        chiavi_provate += 1
                        log(f"AI: quota 429 su {modello_corrente} (chiave {prev + 1}/{len(self.api_keys)}), "
                            f"passo alla chiave {self.idx_chiave + 1}/{len(self.api_keys)}")
                        continue
                    quota_zero = "limit: 0" in dettaglio
                    quota_giorno = "per day" in dettaglio.lower()
                    if not quota_zero and not quota_giorno and not ritentato_429:
                        ritentato_429 = True
                        m_wait = re.search(r"retry in (\d+)", dettaglio, re.I)
                        attesa_429 = min(35, max(15, int(m_wait.group(1)) if m_wait else 20))
                        log(f"AI: limite RPM 429 su {modello_corrente}, attendo {attesa_429}s e riprovo")
                        time.sleep(attesa_429)
                        continue
                    idx += 1
                    if idx < len(catena):
                        prossimo = catena[idx]
                        log(f"AI: quota 429 su {modello_corrente}, passo a {prossimo}")
                        self.modello = prossimo
                        ritentato_429 = False
                        ritentato_err = False
                        chiavi_provate = 0
                        continue
                    if self.riserva_key and self.riserva_url:
                        log("AI: quota 429 su tutta la catena Gemini, attivo ai_riserva per il resto del giro")
                        self.usando_riserva = True
                        self.tipo = "riserva"
                        return self._chiama_riserva(prompt)
                    log("AI: quota esaurita su tutta la catena Gemini (HTTP 429)", dettaglio[:240])
                    self.bloccata_quota = True
                    return None
                if e.code in (401, 403):
                    if len(self.api_keys) > 1 and chiavi_provate < len(self.api_keys) - 1:
                        prev = self.idx_chiave
                        self.idx_chiave = (self.idx_chiave + 1) % len(self.api_keys)
                        self.api_key = self.api_keys[self.idx_chiave]
                        chiavi_provate += 1
                        log(f"AI: chiave {prev + 1}/{len(self.api_keys)} rifiutata (HTTP {e.code}), "
                            f"provo chiave {self.idx_chiave + 1}/{len(self.api_keys)}")
                        continue
                    log("AI: errore HTTP", e.code, dettaglio[:240])
                    self.bloccata_quota = True
                    return None
                if e.code in (500, 502, 503, 504):
                    if not ritentato_err:
                        ritentato_err = True
                        log(f"AI: errore HTTP {e.code} su {modello_corrente}, attendo 6s e riprovo")
                        time.sleep(6)
                        continue
                    idx += 1
                    if idx < len(catena):
                        log(f"AI: errore HTTP {e.code} su {modello_corrente}, passo a {catena[idx]} per questo blocco")
                        ritentato_err = False
                        chiavi_provate = 0
                        continue
                    return self._passa_a_riserva(prompt, f"errore HTTP {e.code}")
                self.chiamate_effettuate += 1
                log("AI: errore HTTP", e.code, dettaglio[:240])
                return None
            except Exception as e:  # noqa: BLE001
                self.ultima_chiamata = ora()
                lento = isinstance(e, TimeoutError) or "timed out" in str(e)
                if lento:
                    self.lenti += 1
                if not ritentato_err and not lento:
                    ritentato_err = True
                    log(f"AI: {e.__class__.__name__} su {modello_corrente}, attendo 6s e riprovo")
                    time.sleep(6)
                    continue
                idx += 1
                if idx < len(catena):
                    log(f"AI: {e.__class__.__name__} su {modello_corrente}, passo a {catena[idx]} per questo blocco")
                    ritentato_err = False
                    chiavi_provate = 0
                    continue
                return self._passa_a_riserva(prompt, e.__class__.__name__)
        return None

    def _scegli_modello_riserva(self):
        if self.riserva_modello:
            return self.riserva_modello
        try:
            req = urllib.request.Request(
                f"{self.riserva_url}/models",
                headers={"Authorization": f"Bearer {self.riserva_key}", "User-Agent": UA},
            )
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8"))
            nomi = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
            escludi = ("whisper", "guard", "embed", "tts", "prompt")
            chat = [n for n in nomi if not any(x in n.lower() for x in escludi)]
            for pref in ("llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
                if pref in chat:
                    self.riserva_modello = pref
                    return pref
            if chat:
                self.riserva_modello = chat[0]
                return self.riserva_modello
        except Exception:  # noqa: BLE001
            pass
        self.riserva_modello = "llama-3.3-70b-versatile"
        return self.riserva_modello

    def _chiama_riserva(self, prompt):
        if not self.riserva_key or not self.riserva_url:
            self.bloccata_quota = True
            return None
        if not self._ha_budget():
            log(f"AI riserva: raggiunto budget massimo di {self.max_chiamate} chiamate per giro")
            self.bloccata_quota = True
            return None
        if self.ultima_chiamata > 0:
            attesa = 2.0 - (ora() - self.ultima_chiamata)
            if attesa > 0:
                time.sleep(attesa)
        modello = self._scegli_modello_riserva()
        corpo = {
            "model": modello,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {"Authorization": f"Bearer {self.riserva_key}", "User-Agent": UA}
        try:
            self.chiamate_effettuate += 1
            r = self._post(f"{self.riserva_url}/chat/completions", corpo, timeout=90, headers=headers)
            self.ultima_chiamata = ora()
            testo = ((r or {}).get("choices") or [{}])[0].get("message", {}).get("content", "")
            m = re.search(r"\{.*\}", testo, re.S)
            dati = json.loads(m.group(0)) if m else {}
            if not isinstance(dati, dict) or not dati:
                raise ValueError("risposta JSON riserva vuota")
            return dati
        except urllib.error.HTTPError as e:
            self.ultima_chiamata = ora()
            dettaglio = e.read().decode("utf-8", "replace")[:240]
            log("AI riserva: errore HTTP", e.code, dettaglio)
            if e.code in (401, 403, 429):
                self.bloccata_quota = True
            return None
        except Exception as e:  # noqa: BLE001
            self.ultima_chiamata = ora()
            log("AI riserva: errore", e.__class__.__name__, str(e)[:120])
            return None

    def _chiama_json(self, prompt, schema, timeout_lungo=None):
        if self.usando_riserva or self.tipo == "riserva":
            return self._chiama_riserva(prompt)
        if self.tipo == "gemini":
            return self._chiama_gemini(prompt, schema, timeout_lungo)
        return None

    def _valida_uscita(self, dati):
        titolo = pulisci(str(dati.get("titolo", "")))
        riassunto = pulisci(str(dati.get("riassunto", "")))
        tema = str(dati.get("tema", "")).strip().lower()
        sez = str(dati.get("sez", "")).strip().lower()
        cop = str(dati.get("copertina", "")).strip().lower()
        img_q = pulisci(str(dati.get("immagine_query", "")))[:80]
        if not (8 <= len(titolo) <= 140):
            return None
        if TITOLO_VAGO.match(senza_accenti(titolo.lower())):
            log(f"AI: titolo troppo vago scartato: {titolo[:90]}")
            return None
        out = {"titolo": taglia(titolo, 90), "riassunto": taglia(riassunto, 340),
               "tema": tema if tema in TEMI else None, "immagine_query": img_q,
               "copertina": cop if cop in COVER_LIST else None}
        if sez in ("it", "es"):
            out["sez"] = sez
        return out

    def genera_svg(self, gid, titolo, riassunto, tema):
        if self.tipo != "gemini" or not self.api_key:
            return None
        modello_svg = str(self.cfg.get("modello_svg") or "gemini-3.5-flash-lite").strip()
        if not modello_svg:
            return None
        if self.ultima_svg > 0:
            attesa = 2.2 - (ora() - self.ultima_svg)
            if attesa > 0:
                time.sleep(attesa)
        prompt = (
            "Disegna un'illustrazione editoriale d'impatto in SVG (viewBox=\"0 0 400 240\"), stile copertina di rivista "
            "moderna (The Economist / Il Post / Monocle), per questa notizia politica.\n"
            f"Titolo: {titolo}\nRiassunto: {riassunto}\nTema: {tema}\n\n"
            "Regole visive:\n"
            "- Sfondo con gradiente scuro drammatico (<defs><linearGradient>), forte metafora visiva centrale legata "
            "alla notizia specifica (es. edifici, sagome, simboli politici, onde, orbite, mappe stilizzate, aule).\n"
            "- Contrasto alto con accenti (#f1ece3, #c8362e, #f0c867, #4f8fe0, #38bdf8) e luce/profondità geometrica.\n"
            "- Usa tra 12 e 26 elementi SVG puliti (rect, circle, ellipse, path, polygon, line).\n"
            "- VIETATO inserire testo o lettere (<text>) nell'SVG.\n"
            'Rispondi solo con JSON: {"svg": "<svg viewBox=\\"0 0 400 240\\">...</svg>"}'
        )
        corpo = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.55,
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "properties": {"svg": {"type": "STRING"}},
                    "required": ["svg"],
                },
            },
        }
        endpoint = f"{self.url}/models/{modello_svg}:generateContent"
        try:
            r = self._post(endpoint, corpo, timeout=60, headers={"x-goog-api-key": self.api_key})
            self.ultima_svg = ora()
            parti = (r or {}).get("candidates", [{}])[0].get("content", {}).get("parts", [])
            testo = "".join(p.get("text", "") for p in parti if not p.get("thought"))
            m = re.search(r"\{.*\}", testo, re.S)
            dati = json.loads(m.group(0)) if m else {}
            svg = pulisci_svg(dati.get("svg", ""), gid)
            return {"tipo": "svg", "svg": svg} if svg else None
        except Exception as e:  # noqa: BLE001
            self.ultima_svg = ora()
            log("AI SVG: errore", e.__class__.__name__, str(e)[:100])
            return None

    def completa_query_immagini(self, elementi):
        if self.tipo != "gemini" or not self.api_key or not elementi or not self._ha_budget():
            return
        modello_svg = str(self.cfg.get("modello_svg") or "gemini-3.5-flash-lite").strip()
        if not modello_svg:
            return
        righe = "\n".join(f"[{i}] {tit} — {taglia(rias, 140)}" for i, (_, tit, rias) in enumerate(elementi))
        prompt = (
            "Per ciascuna notizia [0], [1], ... indica `immagine_query`: 2-3 parole chiave esatte per cercare una FOTO "
            "reale su Wikipedia/Wikimedia SOLO se la notizia ha un protagonista specifico con nome completo "
            "(es. 'Giorgia Meloni', 'Sergio Mattarella', 'Matteo Salvini', 'Donald Trump', 'Vladimir Putin', "
            "'Jensen Huang', 'Carlo Calenda', 'Gadi Eisenkot', 'Alice Weidel') oppure un palazzo/istituzione iconica "
            "(es. 'Palazzo Montecitorio', 'Palazzo Madama', 'Palazzo del Quirinale', 'European Parliament hemicycle', "
            "'Knesset'). Se parla di meteo, disastri, leggi astratte, partiti generici o soggetti incerti, lascia \"\".\n"
            'Rispondi solo con JSON: {"risultati": [{"indice": 0, "immagine_query": "..."}]}\n\nNotizie:\n' + righe
        )
        corpo = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "properties": {
                        "risultati": {
                            "type": "ARRAY",
                            "items": {
                                "type": "OBJECT",
                                "properties": {
                                    "indice": {"type": "INTEGER"},
                                    "immagine_query": {"type": "STRING"},
                                },
                                "required": ["indice", "immagine_query"],
                            },
                        }
                    },
                    "required": ["risultati"],
                },
            },
        }
        endpoint = f"{self.url}/models/{modello_svg}:generateContent"
        try:
            self.chiamate_effettuate += 1
            r = self._post(endpoint, corpo, timeout=60, headers={"x-goog-api-key": self.api_key})
            parti = (r or {}).get("candidates", [{}])[0].get("content", {}).get("parts", [])
            testo = "".join(p.get("text", "") for p in parti if not p.get("thought"))
            m = re.search(r"\{.*\}", testo, re.S)
            dati = json.loads(m.group(0)) if m else {}
            for item in dati.get("risultati", []):
                try:
                    idx = int(item.get("indice"))
                except (TypeError, ValueError):
                    continue
                if 0 <= idx < len(elementi):
                    chiave = elementi[idx][0]
                    if chiave in self.cache:
                        self.cache[chiave]["immagine_query"] = pulisci(str(item.get("immagine_query", "")))[:80]
        except Exception as e:  # noqa: BLE001
            log("AI query immagini: errore", e.__class__.__name__, str(e)[:100])

    def _pronta(self):
        return self.tipo in ("gemini", "riserva") and not self.bloccata_quota and self._ha_budget()

    @staticmethod
    def _schema_storie():
        return {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "ids": {"type": "ARRAY", "items": {"type": "STRING"}}}, "required": ["ids"]}}

    @staticmethod
    def _leggi_storie(dati, validi):
        """Dalla risposta AI ricava le liste di id (brevi) che sono la stessa notizia."""
        storie = []
        for st in (dati or {}).get("storie") or []:
            ids = st.get("ids") if isinstance(st, dict) else st
            if not isinstance(ids, list):
                continue
            pulite = []
            for i in ids:
                i = str(i).strip().strip("[]").lower()
                if i in validi and i not in pulite:
                    pulite.append(i)
            if len(pulite) >= 2:
                storie.append(pulite)
        return storie

    def smista(self, gruppi):
        """Una chiamata AI: quali gruppi sono politica, in che sezione, e quali raccontano la stessa notizia.

        Ai gruppi diamo id brevi (n1, n2, ...): con gli id lunghi il modello sbagliava a ricopiarli
        e le unioni andavano perse senza nessun messaggio.
        Restituisce (decisioni per id del gruppo, lista di gruppi di id da unire) oppure None.
        """
        if not gruppi:
            return None
        if not self._pronta():
            log("Smistamento AI saltato: AI non disponibile o quota esaurita")
            return None
        max_g = max(10, int(self.cfg.get("max_gruppi_smista", 40) or 40))
        candidati = gruppi[:max_g]
        brevi = {f"n{i + 1}": g["id"] for i, g in enumerate(candidati)}
        righe = []
        for breve, g in zip(brevi, candidati):
            # tutte le testate del gruppo (non solo le prime 6), ognuna con una lettera per poterla
            # togliere se non c'entra; il sommario breve aiuta a capire di cosa parla davvero
            voci = []
            for j, v in enumerate(g["fonti"][:MAX_VOCI_SMISTA]):
                d = taglia(v.get("descr", ""), 90)
                voci.append(f"  {LETTERE[j]}) [{v['nome']}] {taglia(v['titolo'], 110)}" + (f" — {d}" if d else ""))
            righe.append(f"{breve}\n" + "\n".join(voci))
        prompt = (
            "Sei il caporedattore di Piazza, un'app che confronta come le testate italiane coprono "
            "le notizie POLITICHE. Ti do un elenco di gruppi di articoli; ogni gruppo ha un id breve (n1, n2, ...) "
            "e i titoli delle testate. Il raggruppamento automatico è grezzo: spesso la STESSA notizia è "
            "divisa in più gruppi perché le testate usano parole diverse.\n\n"
            "1) Per ogni gruppo indica in \"gruppi\":\n"
            "- politica: true se riguarda politica, istituzioni, governo, partiti, elezioni, leggi, "
            "economia pubblica, relazioni internazionali, guerre e diplomazia; false per cronaca nera, "
            "meteo, disastri naturali senza risvolto politico, sport, spettacolo, costume, e per le notizie "
            "LOCALI di un singolo comune senza rilievo nazionale (tributi comunali, lavori, avvisi ai cittadini).\n"
            '- sezione: "it" se riguarda soprattutto la politica italiana, "es" se riguarda soprattutto '
            "altri Paesi (anche se ne parla un politico italiano, scegli in base al fatto principale).\n"
            "- fuori: le lettere degli articoli che NON parlano del fatto principale del gruppo e sono "
            "finiti lì solo perché il titolo ha parole simili (es. in un gruppo sull'accoltellamento in una "
            "scuola, l'intervento di un ministro a una festa di partito su altri temi). Lista vuota se tutti "
            "gli articoli parlano dello stesso fatto. Non togliere mai tutti gli articoli.\n\n"
            "2) In \"storie\" elenca i gruppi che vanno UNITI perché raccontano la stessa notizia: "
            "lo stesso evento o la stessa vicenda dello stesso giorno, comprese le reazioni e i diversi momenti. "
            "Esempi da unire: le comunicazioni della premier alla Camera e al Senato prima del Consiglio europeo, "
            "con le polemiche in aula e i voti sulle risoluzioni; la conferenza stampa di Putin e le sue frasi "
            "sul nucleare o sull'Ucraina dette in quella conferenza; il nuovo governo di un Paese e le "
            "congratulazioni dei leader stranieri; due bozze o due articoli sulla stessa misura della manovra. "
            "NON unire fatti diversi che hanno solo il tema in comune (ad esempio due attacchi in città diverse "
            "in giorni diversi). Ogni id compare in al massimo una storia; i gruppi da soli non vanno elencati.\n\n"
            'Rispondi solo con JSON nel formato {"gruppi": [{"id": "n1", "politica": true, "sezione": "it", "fuori": ["c"]}], '
            '"storie": [{"ids": ["n1", "n4", "n9"]}]}.\n\n'
            "Gruppi:\n" + "\n".join(righe)
        )
        schema = {
            "type": "OBJECT",
            "properties": {
                "gruppi": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "id": {"type": "STRING"},
                            "politica": {"type": "BOOLEAN"},
                            "sezione": {"type": "STRING", "enum": ["it", "es"]},
                            "fuori": {"type": "ARRAY", "items": {"type": "STRING"}},
                        },
                        "required": ["id", "politica", "sezione", "fuori"],
                    },
                },
                "storie": self._schema_storie(),
            },
            "required": ["gruppi", "storie"],
        }
        dati = self._chiama_json(prompt, schema, timeout_lungo=self.cfg.get("timeout_smista_secondi", 180))
        if not isinstance(dati, dict) or not isinstance(dati.get("gruppi"), list):
            log("Smistamento AI NON riuscito: risposta mancante o illeggibile")
            return None
        decisioni = {}
        for d in dati["gruppi"]:
            if not isinstance(d, dict):
                continue
            breve = str(d.get("id", "")).strip().lower()
            if breve in brevi:
                decisioni[brevi[breve]] = d
        tolti = sum(len(_lettere_fuori(d)) for d in decisioni.values())
        storie = [[brevi[i] for i in st] for st in self._leggi_storie(dati, brevi)]
        log(f"Smistamento AI: {len(decisioni)}/{len(candidati)} gruppi valutati, "
            f"{sum(1 for d in decisioni.values() if d.get('politica') is False)} non politici, "
            f"{len(storie)} storie da unire ({sum(len(st) for st in storie)} gruppi coinvolti), "
            f"{tolti} articoli tolti da gruppi a cui non appartenevano")
        return decisioni, storie

    def controlla_doppioni(self, schede):
        """Ultimo controllo: tra le schede candidate alla pagina, quali sono la stessa notizia?"""
        if len(schede) < 2:
            return []
        if not self._pronta():
            log("Controllo doppioni AI saltato: AI non disponibile o quota esaurita")
            return []
        brevi = {f"s{i + 1}": x["id"] for i, x in enumerate(schede)}
        righe = []
        for breve, x in zip(brevi, schede):
            _, cached = self._trova_cache(x["id"], x["fonti"])
            tit = f"«{cached['titolo']}» " if cached else ""
            titoli = " ; ".join(taglia(v["titolo"], 100) for v in x["fonti"][:4])
            righe.append(f"{breve} [{x['sez']}] {tit}{titoli}")
        prompt = (
            "Sei il caporedattore di Piazza. Queste sono le schede che stanno per andare in pagina. "
            "Ogni scheda deve essere una notizia diversa: se due o più schede raccontano la stessa notizia "
            "(stesso evento o stessa vicenda del giorno, anche se da punti di vista o momenti diversi, "
            "comprese reazioni e commenti allo stesso fatto), elencale insieme in \"storie\". "
            "Esempio: \"Meloni alla Camera sul Consiglio europeo\", \"bagarre in Senato durante le "
            "comunicazioni della premier\" e \"Meloni: sì agli aiuti a Kiev\" sono la stessa storia. "
            "Non unire notizie diverse con lo stesso tema. Ogni id al massimo in una storia.\n"
            'Rispondi solo con JSON: {"storie": [{"ids": ["s1", "s5"]}]} (lista vuota se non ci sono doppioni).\n\n'
            "Schede:\n" + "\n".join(righe)
        )
        schema = {"type": "OBJECT", "properties": {"storie": self._schema_storie()}, "required": ["storie"]}
        dati = self._chiama_json(prompt, schema)
        if not isinstance(dati, dict) or not isinstance(dati.get("storie"), list):
            log("Controllo doppioni AI NON riuscito: risposta mancante o illeggibile")
            return []
        return [[brevi[i] for i in st] for st in self._leggi_storie(dati, brevi)]

    def scrivi_batch(self, elementi, _riprova=True):
        if self.tipo not in ("gemini", "riserva") or self.bloccata_quota or not elementi or not self._ha_budget():
            return {}
        blocchi = []
        for idx, (_, voci) in enumerate(elementi):
            blocchi.append(f"[{idx}]\n" + _righe_voci_prompt(voci))
        prompt = (
            "Sei la redazione di Piazza. Qui sotto ci sono vari blocchi numerati [0], [1], ... ciascuno con i titoli di TUTTE le testate "
            "che hanno parlato della stessa notizia (per alcune c'è anche il sommario). Leggili tutti: il titolo deve raccontare "
            "il fatto di cui parla la maggior parte delle testate, non quello di una sola.\n"
            "Per OGNI blocco scrivi in italiano:\n"
            "- indice: il numero intero del blocco\n"
            "- titolo: massimo 85 caratteri. Deve dire CHI ha fatto COSA, con almeno un dettaglio concreto "
            "(un nome, un numero, un luogo, una decisione). Il soggetto è una persona o un'istituzione precisa "
            "e il verbo è un'azione (approva, rinvia, propone, vota, attacca, firma). "
            "Vietato iniziare con parole generiche come \"Dibattito\", \"Discussioni\", \"Confronto\", "
            "\"Tensioni\", \"Dichiarazioni\", \"Variazioni\", \"Posizioni\". "
            "Esempio sbagliato: \"Dibattito politico sugli aiuti internazionali e posizioni dei partiti\". "
            "Esempio giusto: \"Meloni alla Camera: sì agli aiuti a Kiev, no al bilancio Ue così com'è\". "
            "Usa i fatti riportati dalle testate, preferendo quelli confermati da più testate o da un'agenzia "
            "(ANSA, AGI, Adnkronos, LaPresse). Niente aggettivi di giudizio, "
            "niente virgolette prese dai titoli, non copiare il titolo di nessuna testata.\n"
            "- riassunto: due frasi, massimo 300 caratteri in tutto. La prima: il fatto. La seconda: il "
            "contesto o la reazione principale, attribuita (\"secondo l'opposizione...\", \"il governo "
            "sostiene...\"). Se le testate riportano versioni diverse dei fatti, scrivilo nel riassunto invece di scegliere.\n"
            "- tema: una sola parola fra " + ", ".join(TEMI) + "\n"
            "- sez: 'it' se riguarda soprattutto la politica italiana, 'es' se riguarda soprattutto altri Paesi\n"
            "- copertina: scegli la più adatta tra " + ", ".join(COVER_LIST) + " in base all'argomento principale della notizia "
            "(es. usa per Stati Uniti/Trump, medio_oriente per Israele/Iran/Gaza/Libano, digitale per social/AI/tech/euro digitale, "
            "difesa per missili/droni/NATO/guerra, fisco per manovra/tasse/condono/superbonus, diritti per diritti civili/leggi sociali, "
            "piazza per proteste/cortei, diplomazia per vertici/G7/ONU)\n"
            "- immagine_query: 1-3 parole chiave precise per trovare una FOTO reale su Wikipedia/Wikimedia SOLO se c'è un protagonista con nome completo (es. 'Giorgia Meloni', 'Donald Trump', 'Jensen Huang') o un palazzo/istituzione iconica (es. 'Palazzo Montecitorio', 'European Parliament hemicycle', 'Knesset'); altrimenti lascia stringa vuota \"\"\n"
            'Rispondi solo con JSON nel formato: {"risultati": [{"indice": 0, "titolo": "...", "riassunto": "...", "tema": "...", "sez": "it", "copertina": "...", "immagine_query": "..."}]}\n\n'
            "Notizie:\n" + "\n\n".join(blocchi)
        )
        schema = {
            "type": "OBJECT",
            "properties": {
                "risultati": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "indice": {"type": "INTEGER"},
                            "titolo": {"type": "STRING"},
                            "riassunto": {"type": "STRING"},
                            "tema": {"type": "STRING", "enum": TEMI},
                            "sez": {"type": "STRING", "enum": ["it", "es"]},
                            "copertina": {"type": "STRING", "enum": COVER_LIST},
                            "immagine_query": {"type": "STRING"},
                        },
                        "required": ["indice", "titolo", "riassunto", "tema", "sez", "copertina", "immagine_query"],
                    },
                }
            },
            "required": ["risultati"],
        }
        dati = self._chiama_json(prompt, schema)
        if not isinstance(dati, dict):
            log(f"Titoli AI NON riusciti per un blocco di {len(elementi)} notizie (useranno il titolo di un'agenzia)")
            return {}
        salvati, salvati_idx = {}, set()
        for item in dati.get("risultati", []):
            if not isinstance(item, dict):
                continue
            try:
                idx = int(item.get("indice"))
            except (TypeError, ValueError):
                continue
            if not (0 <= idx < len(elementi)):
                continue
            uscita = self._valida_uscita(item)
            if not uscita:
                continue
            gid, voci = elementi[idx]
            uscita["links"] = self._links_voci(voci)
            uscita["links_scritti"] = list(uscita["links"])
            uscita["v"] = VERSIONE_PROMPT
            self.cache[gid] = uscita
            salvati[gid] = uscita
            salvati_idx.add(idx)
        mancanti = [elementi[i] for i in range(len(elementi)) if i not in salvati_idx]
        if _riprova and mancanti and len(mancanti) < len(elementi) and not self.bloccata_quota and self._ha_budget():
            salvati.update(self.scrivi_batch(mancanti, _riprova=False))
        return salvati

    def scrivi(self, gruppo_id, voci):
        if not self.tipo:
            return None
        _, cached = self._trova_cache(gruppo_id, voci, stretto=True)
        if cached is not None:
            self._unisci_links(cached, voci)
            return cached
        if self.bloccata_quota:
            return None
        righe = _righe_voci_prompt(voci)
        prompt = (
            "Sei la redazione di Piazza. Qui sotto ci sono titoli e sommari di articoli di testate diverse sulla stessa notizia.\n"
            "Scrivi in italiano:\n"
            "- titolo: massimo 85 caratteri. Deve dire CHI ha fatto COSA, con almeno un dettaglio concreto "
            "(un nome, un numero, un luogo, una decisione). Il soggetto è una persona o un'istituzione precisa "
            "e il verbo è un'azione (approva, rinvia, propone, vota, attacca, firma). "
            "Vietato iniziare con parole generiche come \"Dibattito\", \"Discussioni\", \"Confronto\", "
            "\"Tensioni\", \"Dichiarazioni\", \"Variazioni\", \"Posizioni\". "
            "Esempio sbagliato: \"Dibattito politico sugli aiuti internazionali e posizioni dei partiti\". "
            "Esempio giusto: \"Meloni alla Camera: sì agli aiuti a Kiev, no al bilancio Ue così com'è\". "
            "Usa i fatti riportati dalle testate, preferendo quelli confermati da più testate o da un'agenzia "
            "(ANSA, AGI, Adnkronos, LaPresse). Niente aggettivi di giudizio, "
            "niente virgolette prese dai titoli, non copiare il titolo di nessuna testata.\n"
            "- riassunto: due frasi, massimo 300 caratteri in tutto. La prima: il fatto. La seconda: il "
            "contesto o la reazione principale, attribuita (\"secondo l'opposizione...\", \"il governo "
            "sostiene...\"). Se le testate riportano versioni diverse dei fatti, scrivilo nel riassunto invece di scegliere.\n"
            "- tema: una sola parola fra " + ", ".join(TEMI) + "\n"
            "- sez: 'it' se riguarda soprattutto la politica italiana, 'es' se riguarda soprattutto altri Paesi\n"
            "- copertina: scegli la più adatta tra " + ", ".join(COVER_LIST) + " in base all'argomento principale della notizia\n"
            "- immagine_query: 1-3 parole chiave precise per trovare una FOTO reale su Wikipedia/Wikimedia SOLO se c'è un protagonista con nome completo o un palazzo/istituzione iconica (es. 'Palazzo Montecitorio', 'European Parliament hemicycle'); altrimenti lascia stringa vuota \"\"\n"
            'Rispondi solo con JSON: {"titolo": "...", "riassunto": "...", "tema": "...", "sez": "it", "copertina": "...", "immagine_query": "..."}\n\nArticoli:\n' + righe
        )
        if self.tipo in ("gemini", "riserva"):
            schema = {
                "type": "OBJECT",
                "properties": {
                    "titolo": {"type": "STRING"},
                    "riassunto": {"type": "STRING"},
                    "tema": {"type": "STRING", "enum": TEMI},
                    "sez": {"type": "STRING", "enum": ["it", "es"]},
                    "copertina": {"type": "STRING", "enum": COVER_LIST},
                    "immagine_query": {"type": "STRING"},
                },
                "required": ["titolo", "riassunto", "tema", "sez", "copertina", "immagine_query"],
            }
            dati = self._chiama_json(prompt, schema)
            if not isinstance(dati, dict):
                return None
            uscita = self._valida_uscita(dati)
            if not uscita:
                return None
            uscita["links"] = self._links_voci(voci)
            uscita["links_scritti"] = list(uscita["links"])
            uscita["v"] = VERSIONE_PROMPT
            self.cache[gruppo_id] = uscita
            return uscita
        try:
            if self.tipo == "ollama":
                r = self._post(self.url + "/api/generate", {"model": self.modello, "prompt": prompt, "stream": False,
                                                           "format": "json", "options": {"temperature": 0.2}})
                testo = r.get("response", "")
            else:
                r = self._post(self.url + "/v1/chat/completions", {"model": self.modello, "temperature": 0.2,
                                                                  "messages": [{"role": "user", "content": prompt}]})
                testo = r["choices"][0]["message"]["content"]
            m = re.search(r"\{.*\}", testo, re.S)
            dati = json.loads(m.group(0)) if m else {}
            uscita = self._valida_uscita(dati)
            if not uscita:
                return None
            uscita["links"] = self._links_voci(voci)
            uscita["links_scritti"] = list(uscita["links"])
            uscita["v"] = VERSIONE_PROMPT
            self.cache[gruppo_id] = uscita
            return uscita
        except urllib.error.HTTPError as e:
            dettaglio = e.read().decode("utf-8", "replace")[:240]
            log("AI: errore HTTP", e.code, dettaglio)
            if e.code in (401, 403):
                self.bloccata_quota = True
            return None
        except Exception as e:  # noqa: BLE001
            log("AI: errore", e.__class__.__name__, str(e)[:120])
            return None

    def salva(self):
        if len(self.cache) > 3000:
            self.cache = dict(list(self.cache.items())[-2000:])
        salva_json(CACHE_AI, self.cache)


# ------------------------------------------------------------------ un giro di aggiornamento

def unisci_storie(notizie, storie, dec=None):
    """Fonde in una sola notizia i gruppi indicati come la stessa storia. Restituisce (lista, n. unioni)."""
    dec = dec or {}
    per_id = {g["id"]: g for g in notizie}
    parent = {gid: gid for gid in per_id}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    unioni = 0
    for st in storie:
        ids = [i for i in st if i in per_id]
        for altro in ids[1:]:
            ra, rb = find(ids[0]), find(altro)
            if ra != rb:
                parent[rb] = ra
                unioni += 1

    componenti = {}
    for g in notizie:
        componenti.setdefault(find(g["id"]), []).append(g)

    risultato = []
    for comp in componenti.values():
        if len(comp) == 1 and not dec:
            risultato.append(comp[0])
            continue
        comp.sort(key=lambda x: (-x["n"], -x["ultima"]))
        rep = comp[0]
        per_nome = {}
        for g in comp:
            for v in g["fonti"]:
                prev = per_nome.get(v["nome"])
                if prev is None or v["quando"] > prev["quando"]:
                    per_nome[v["nome"]] = v
        voci = sorted(per_nome.values(), key=lambda v: v["quando"])
        sez = dec.get(rep["id"], {}).get("sezione")
        if sez not in ("it", "es"):
            sez = next((dec.get(g["id"], {}).get("sezione") for g in comp
                        if dec.get(g["id"], {}).get("sezione") in ("it", "es")), None)
        merged = dict(rep)
        merged["fonti"] = voci
        merged["n"] = len(voci)
        merged["prima"] = min(g["prima"] for g in comp)
        merged["ultima"] = max(g["ultima"] for g in comp)
        if sez in ("it", "es"):
            merged["sez"] = sez
            merged["_sez_smista"] = sez
        elif any(g.get("_sez_smista") for g in comp):
            merged["_sez_smista"] = next(g["_sez_smista"] for g in comp if g.get("_sez_smista"))
        risultato.append(merged)
    risultato.sort(key=lambda x: (-x["n"], -x["ultima"]))
    return risultato, unioni


def applica_smistamento(notizie, decisioni, storie=()):
    """Filtra i gruppi non politici, unisce quelli sulla stessa notizia e assegna la sezione."""
    dec = dict(decisioni or {})
    tenuti = [togli_fuori(g, dec.get(g["id"])) for g in notizie if dec.get(g["id"], {}).get("politica", True) is not False]
    risultato, unioni = unisci_storie(tenuti, storie, dec)
    log(f"Smistamento applicato: {len(notizie)} gruppi -> {len(notizie) - len(tenuti)} scartati come "
        f"non politici, {unioni} unioni, {len(risultato)} notizie")
    return risultato


def _lettere_fuori(d):
    """Indici (0, 1, ...) degli articoli che l'AI ha indicato come estranei al gruppo."""
    if not isinstance(d, dict) or not isinstance(d.get("fuori"), list):
        return set()
    out = set()
    for x in d["fuori"]:
        x = str(x).strip().strip(")").lower()
        if len(x) == 1 and x in LETTERE:
            out.add(LETTERE.index(x))
    return out


def togli_fuori(g, d):
    """Toglie da un gruppo gli articoli estranei (mai tutti, e mai sotto un articolo)."""
    fuori = {i for i in _lettere_fuori(d) if i < min(len(g["fonti"]), MAX_VOCI_SMISTA)}
    if not fuori or len(fuori) >= len(g["fonti"]):
        return g
    restano = [v for i, v in enumerate(g["fonti"]) if i not in fuori]
    for i in sorted(fuori):
        log(f"  tolto dal gruppo: [{g['fonti'][i]['nome']}] {taglia(g['fonti'][i]['titolo'], 70)}")
    nuovo = dict(g)
    nuovo["fonti"] = restano
    nuovo["n"] = len(restano)
    nuovo["prima"] = min(v["quando"] for v in restano)
    nuovo["ultima"] = max(v["quando"] for v in restano)
    return nuovo


def doppioni_evidenti(schede, ai):
    """Senza AI: schede con lo stesso titolo già scritto, o con un articolo in comune."""
    per_chiave, storie = {}, []
    for x in schede:
        chiave_c, cached = ai._trova_cache(x["id"], x["fonti"])
        chiavi = {"l:" + v["link"].split("?")[0] for v in x["fonti"]}
        if chiave_c:
            chiavi.add("c:" + chiave_c)
        if cached and cached.get("titolo"):
            chiavi.add("t:" + titolo_normale(cached["titolo"]))
        for k in chiavi:
            per_chiave.setdefault(k, []).append(x["id"])
    for ids in per_chiave.values():
        ids = list(dict.fromkeys(ids))
        if len(ids) >= 2 and ids not in storie:
            storie.append(ids)
    return storie


def titolo_normale(t):
    return re.sub(r"\W+", " ", senza_accenti((t or "").lower())).strip()


def fondi_titoli_uguali(schede):
    """Rete di sicurezza dopo la scrittura dei titoli: schede con lo stesso titolo diventano una sola."""
    tenute, per_titolo, fuse = [], {}, 0
    for x in sorted(schede, key=lambda x: (-x["n"], -x["ultima"])):
        k = titolo_normale(x.get("titolo"))
        rep = per_titolo.get(k) if k else None
        if rep is None:
            per_titolo[k] = x
            tenute.append(x)
            continue
        per_nome = {v["nome"]: v for v in rep["fonti"]}
        for v in x["fonti"]:
            if v["nome"] not in per_nome or v["quando"] > per_nome[v["nome"]]["quando"]:
                per_nome[v["nome"]] = v
        rep["fonti"] = sorted(per_nome.values(), key=lambda v: v["quando"])
        rep["n"] = len(rep["fonti"])
        rep["prima"] = min(rep["prima"], x["prima"])
        rep["ultima"] = max(rep["ultima"], x["ultima"])
        fuse += 1
    if fuse:
        log(f"Doppioni con lo stesso titolo fusi dopo la scrittura: {fuse}")
    return tenute


_COMUNI_MAIUSCOLE = {
    "Italia", "Governo", "Camera", "Senato", "Stato", "Paese", "Roma", "Milano",
    "Europa", "Unione", "Consiglio", "Parlamento", "Partito", "Partiti",
    "Legge", "Decreto", "Manovra", "Esteri", "Mondo",
}


def _righe_voci_prompt(voci, max_titoli=15, con_sommario=6):
    """Righe per il prompt dei titoli: il titolo di ogni testata (fino a 15) e il sommario di 6 di loro.

    Prima Gemini leggeva solo 4 testate: su una notizia con 13 testate poteva scrivere il titolo
    su un fatto secondario (es. l'autobomba a Kiev invece della tregua Trump-Putin).
    """
    voci = sorted(voci, key=lambda x: x.get("quando", 0))
    scelte = {id(v) for v in _seleziona_voci_prompt(voci, con_sommario)}
    if len(voci) > max_titoli:
        tenute = [v for v in voci if id(v) in scelte]
        tenute += [v for v in reversed(voci) if id(v) not in scelte][: max_titoli - len(tenute)]
        voci = sorted(tenute, key=lambda x: x.get("quando", 0))
    righe = []
    for v in voci:
        d = taglia(v.get("descr", ""), 200) if id(v) in scelte else ""
        righe.append(f"  - [{v['nome']}] {v['titolo']}" + (f" — {d}" if d else ""))
    return "\n".join(righe)


def _seleziona_voci_prompt(voci, max_n=4):
    """Sceglie fino a max_n fonti rappresentative (agenzia + aree politiche diverse + più recenti)."""
    if len(voci) <= max_n:
        return list(voci)
    scelte, visti = [], set()

    def prendi(v):
        if v and id(v) not in visti and len(scelte) < max_n:
            scelte.append(v)
            visti.add(id(v))

    prendi(next((v for v in voci if v.get("nome") in ("ANSA", "AGI", "Adnkronos", "LaPresse")), None))
    for gruppo in (("sx", "csx"), ("c",), ("cdx", "dx")):
        prendi(next((v for v in sorted(voci, key=lambda x: -x.get("quando", 0))
                     if v.get("orientamento") in gruppo and id(v) not in visti), None))
    for v in sorted(voci, key=lambda x: -x.get("quando", 0)):
        if len(scelte) >= max_n:
            break
        prendi(v)
    return sorted(scelte, key=lambda x: x.get("quando", 0))


def _ha_possibili_doppioni(schede):
    """Ritorna True se almeno due schede della stessa sezione condividono protagonisti o 2+ parole chiave."""
    estratti = []
    for x in schede:
        t = " ".join(v.get("titolo", "") for v in x.get("fonti", [])[:3])
        tok = parole(t)
        nomi = {w for w in re.findall(r"\b[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{3,}\b", t) if w not in _COMUNI_MAIUSCOLE}
        estratti.append((x.get("sez"), tok, nomi))
    for i in range(len(estratti)):
        si, ti, ni = estratti[i]
        for j in range(i + 1, len(estratti)):
            sj, tj, nj = estratti[j]
            if si != sj:
                continue
            if len(ti & tj) >= 2 or (ni & nj):
                return True
    return False


def scegli(notizie, adesso, cfg, extra=0):
    """Del giorno (3 per sezione, ultime 24 ore) + Ultim'ora (ultime 12 ore, almeno N testate)."""
    min_g = int(cfg.get("min_fonti_giorno", 3) or 1)
    min_f = int(cfg.get("min_fonti_ultimora", 2) or 1)
    scelte = []
    for sez in ("it", "es"):
        base_g = [x for x in notizie if x["sez"] == sez and x["ultima"] >= adesso - 24 * 3600]
        cand = [x for x in base_g if x["n"] >= min_g] or base_g
        cand.sort(key=lambda x: (-x["n"], -x["ultima"]))
        giorno = cand[:3]
        ids = {x["id"] for x in giorno}
        resto = [x for x in notizie if x["sez"] == sez and x["id"] not in ids
                 and x["ultima"] >= adesso - 12 * 3600 and x["n"] >= min_f]
        resto.sort(key=lambda x: -x["ultima"])
        for i, x in enumerate(giorno):
            scelte.append({**x, "blocco": "giorno", "pos": i + 1})
        for x in resto[: cfg["max_ultimora"] + extra]:
            scelte.append({**x, "blocco": "ultimora"})
    return scelte


def aggiorna(cfg, scrivi_stato=True):
    fonti = carica_json(os.path.join(BASE, "fonti.json"), {}).get("fonti", [])
    if not fonti:
        log("fonti.json mancante o vuoto")
        return
    t0 = ora()
    risultati = leggi_tutto(fonti)
    adesso = ora()
    limite = adesso - cfg["ore_finestra"] * 3600

    articoli, righe_stato, attive, url_per_fonte = [], [], set(), {}
    for r in risultati:
        f = r["fonte"]
        if r["url"]:
            attive.add(f["id"])
            url_per_fonte.setdefault(f["id"], {})[r["sez"]] = r["url"]
            righe_stato.append(f"OK   {f['nome']:<24} {r['sez']:<3} {len(r['articoli']):>3} articoli  {r['url']}")
        else:
            righe_stato.append(f"NO   {f['nome']:<24} {r['sez']:<3} {r['errore']}")
        for a in r["articoli"]:
            q = a["quando"] or adesso
            if q > adesso + 3600:
                q = adesso
            if q < limite:
                continue
            articoli.append({**a, "quando": q, "sez": r["sez"], "fonte": f["id"], "nome": f["nome"],
                             "orientamento": f.get("orientamento", "c"), "base": f.get("base", "Stima interna"),
                             "proprieta": f.get("proprieta", "")})

    fonti_miste = {fid for fid, m in url_per_fonte.items() if m.get("it") and m.get("it") == m.get("es")}

    # stessa testata, stesso link: tienine uno, poi limita i feed molto voluminosi
    visti, unici = set(), []
    for a in sorted(articoli, key=lambda x: -x["quando"]):
        k = a["link"].split("?")[0]
        if k not in visti:
            visti.add(k)
            unici.append(a)
    tipo_per_fonte = {f["id"]: f.get("tipo_feed", "sezione") for f in fonti}
    tetto_sez = int(cfg.get("max_articoli_sezione", cfg.get("max_articoli_per_fonte", 30)) or 0)
    tetto_gen = int(cfg.get("max_articoli_generale", 60) or 0)
    if tetto_sez > 0 or tetto_gen > 0:
        per_f, limitati = {}, []
        for a in unici:
            fid = a["fonte"]
            tetto = tetto_gen if tipo_per_fonte.get(fid) == "generale" else tetto_sez
            if tetto <= 0 or per_f.get(fid, 0) < tetto:
                per_f[fid] = per_f.get(fid, 0) + 1
                limitati.append(a)
        unici = limitati

    notizie = []
    for g in raggruppa(unici):
        per_fonte = {}
        for a in sorted(g, key=lambda x: -x["quando"]):
            per_fonte.setdefault(a["fonte"], a)
        voci = sorted(per_fonte.values(), key=lambda x: x["quando"])
        non_misti = [a for a in g if a["sez"] in ("it", "es") and a["fonte"] not in fonti_miste]
        if non_misti:
            sez_it = sum(1 for a in non_misti if a["sez"] == "it")
            sez = "it" if sez_it * 2 >= len(non_misti) else "es"
        else:
            sez = "it"
        testo_pre = " ".join(v["titolo"] + " " + v["descr"] for v in voci)
        tema_pre = tema_da_parole(testo_pre, sez)
        sez = classifica_sez(" ".join(v["titolo"] for v in voci), " ".join(v["descr"] for v in voci), tema_pre, sez)
        prima = min(a["quando"] for a in g)
        gid = hashlib.sha1(voci[0]["link"].encode()).hexdigest()[:12]
        notizie.append({
            "id": gid, "sez": sez, "n": len(voci), "prima": prima, "ultima": max(a["quando"] for a in g),
            "fonti": [{"nome": v["nome"], "orientamento": v["orientamento"], "base": v["base"],
                       "proprieta": v.get("proprieta", ""),
                       "titolo": taglia(v["titolo"], 160), "link": v["link"], "quando": v["quando"],
                       "descr": v["descr"]} for v in voci],
        })

    ai = AI(cfg["ai"], cfg.get("ai_riserva"))
    ai.prepara()
    smista_eseguito = False
    if ai.tipo in ("gemini", "riserva") and notizie:
        notizie.sort(key=lambda x: (x["ultima"] < adesso - 24 * 3600, -x["n"], -x["ultima"]))
        max_g = max(10, int(cfg["ai"].get("max_gruppi_smista", 40) or 40))
        candidati_smista = notizie[:max_g]
        esito = ai.smista(candidati_smista)
        if esito is None and cfg["ai"].get("tieni_pagina_se_ai_ko", True) and os.path.exists(DATI):
            # Gemini non risponde: meglio la pagina del giro prima che una con notizie non politiche
            # e titoli d'agenzia. Si riprova al prossimo giro.
            log("Smistamento non riuscito: NON aggiorno la pagina, restano online le notizie del giro precedente")
            if scrivi_stato:
                with open(STATO, "w", encoding="utf-8") as f:
                    f.write(f"Controllo del {time.strftime('%d/%m/%Y %H:%M')}\n\n" + "\n".join(righe_stato) + "\n")
            return
        if esito is not None:
            smista_eseguito = True
            decisioni, storie = esito
            # Seconda chiamata (al massimo una in più) per i gruppi rimasti fuori dai primi max_g: senza questa
            # le notizie con poche testate, soprattutto degli Esteri, venivano scartate senza essere lette.
            # Prima gli Esteri, poi l'Italia; solo gruppi delle ultime 24 ore con almeno min_fonti_ultimora testate.
            max_extra = int(cfg["ai"].get("max_gruppi_smista_extra", 30) or 0)
            min_f = int(cfg.get("min_fonti_ultimora", 2) or 1)
            extra = [x for x in notizie[max_g:] if x["n"] >= min_f and x["ultima"] >= adesso - 24 * 3600]
            extra.sort(key=lambda x: (x["sez"] != "es", -x["n"], -x["ultima"]))
            extra = extra[:max_extra]
            if extra and ai._pronta():
                log(f"Smistamento extra: {len(extra)} gruppi rimasti fuori "
                    f"({sum(1 for x in extra if x['sez'] == 'es')} di Esteri)")
                esito2 = ai.smista(extra)
                if esito2 is not None:
                    decisioni = {**decisioni, **esito2[0]}
                    storie = list(storie) + list(esito2[1])
                    candidati_smista = candidati_smista + extra
            notizie = applica_smistamento(candidati_smista, decisioni, storie)

    # ultimo controllo dei doppioni sulle schede candidate (con un po' di margine per riempire i buchi)
    pool = scegli(notizie, adesso, cfg, extra=6)
    pool_ids = {x["id"] for x in pool}
    storie = doppioni_evidenti(pool, ai)
    if ai.tipo in ("gemini", "riserva"):
        if not smista_eseguito or _ha_possibili_doppioni(pool):
            storie += ai.controlla_doppioni(pool)
        elif len(pool) >= 2:
            log(f"Controllo doppioni AI saltato: nessun sospetto doppione tra le {len(pool)} schede")
    if storie:
        prima_n = len(pool)
        uniti, unioni = unisci_storie([x for x in notizie if x["id"] in pool_ids], storie)
        notizie = uniti + [x for x in notizie if x["id"] not in pool_ids]
        log(f"Controllo doppioni: {prima_n} schede candidate, {unioni} unioni")
        for st in storie:
            tit = [next((v["titolo"] for x in pool if x["id"] == i for v in x["fonti"][:1]), i) for i in st]
            log("  unite: " + " | ".join(taglia(t, 50) for t in tit))
    else:
        log(f"Controllo doppioni: {len(pool)} schede candidate, nessun doppione trovato")

    if smista_eseguito:
        try:
            registra_storico(notizie, adesso)
        except Exception as e:  # noqa: BLE001 - lo storico non deve mai fermare il giro
            log("storico testate non aggiornato:", e.__class__.__name__, e)

    scelte = scegli(notizie, adesso, cfg)

    if ai.tipo in ("gemini", "riserva"):
        batch_size = max(1, int(cfg["ai"].get("batch_size", 8)))
        da_fare = []
        for x in scelte:
            _, cached = ai._trova_cache(x["id"], x["fonti"], stretto=True)
            if cached is not None:
                ai._unisci_links(cached, x["fonti"])
                continue
            da_fare.append((x["id"], x["fonti"]))
        log(f"Titoli e riassunti: {len(scelte) - len(da_fare)} già pronti in cache, {len(da_fare)} da scrivere")
        for i in range(0, len(da_fare), batch_size):
            if ai.bloccata_quota or not ai._ha_budget():
                break
            ai.scrivi_batch(da_fare[i:i + batch_size])

    media_attivi = bool(cfg["ai"].get("media_attivi", True))
    if ai.tipo == "gemini" and media_attivi and not ai.bloccata_quota and ai._ha_budget():
        mancanti_q, visti_q = [], set()
        for x in scelte:
            chiave_q, cached = ai._trova_cache(x["id"], x["fonti"])
            if cached is not None and chiave_q not in visti_q and "immagine_query" not in cached:
                visti_q.add(chiave_q)
                mancanti_q.append((chiave_q, cached.get("titolo", ""), cached.get("riassunto", "")))
        if mancanti_q:
            ai.completa_query_immagini(mancanti_q)

    chiamate = 0
    foto_usate = set()
    svg_fatti = 0
    ultima_cover = None
    max_svg = int(cfg["ai"].get("max_svg_per_giro", 0))
    for x in scelte:
        testo_tutto = " ".join(v["titolo"] + " " + v["descr"] for v in x["fonti"])
        scritto = None
        if ai.tipo in ("gemini", "riserva"):
            _, scritto = ai._trova_cache(x["id"], x["fonti"])
        elif ai.tipo and chiamate < ai.max_chiamate:
            prima_in_cache = len(ai.cache)
            scritto = ai.scrivi(x["id"], x["fonti"])
            if len(ai.cache) != prima_in_cache or scritto is None:
                chiamate += 1
        if scritto and not ai._aggiornata(scritto) and TITOLO_VAGO.match(senza_accenti(scritto["titolo"].lower())):
            scritto = None  # titolo vecchio e vago: meglio il titolo di un'agenzia finché l'AI non lo riscrive
        sez_smista = x.pop("_sez_smista", None)
        if scritto:
            x["titolo"], x["riassunto"], x["titolo_di"] = scritto["titolo"], scritto["riassunto"], None
            x["tema"] = scritto["tema"] or tema_da_parole(testo_tutto, x["sez"])
            x["sez"] = classifica_sez(x["titolo"], x["riassunto"], x["tema"], sez_smista or x["sez"], scritto.get("sez") or sez_smista)
        else:
            agenzia = next((v for v in x["fonti"] if v["nome"] in ("ANSA", "AGI", "Adnkronos", "LaPresse")), x["fonti"][0])
            descr_fb = next(
                (v["descr"] for v in [agenzia, *x["fonti"]]
                 if v.get("descr") and len(v["descr"]) > 25 and v["descr"].lower()[:40] != agenzia["titolo"].lower()[:40]),
                "",
            )
            x["titolo"], x["riassunto"], x["titolo_di"] = agenzia["titolo"], taglia(descr_fb, 260), agenzia["nome"]
            x["tema"] = tema_da_parole(testo_tutto, x["sez"])
            x["sez"] = classifica_sez(x["titolo"], testo_tutto, x["tema"], sez_smista or x["sez"], sez_smista)
        x["art"] = scegli_cover(x["titolo"], x["riassunto"], x["tema"], x["sez"], ultima_cover,
                                cover_ai=(scritto.get("copertina") if scritto else None))

        entry = scritto
        media = entry.get("media") if entry else None
        if media and media.get("tipo") == "svg":
            media = None
        if media and media.get("tipo") == "foto" and (not media.get("licenza") or not media.get("pagina")):
            media = None
        if media and (media.get("tipo") != "foto" or _chiave_foto(media.get("url")) not in foto_usate):
            if media.get("tipo") == "foto":
                foto_usate.add(_chiave_foto(media["url"]))
        elif media_attivi:
            q = entry.get("immagine_query") if (entry and "immagine_query" in entry) else _query_da_titolo(x["titolo"])
            media = cerca_foto_wikimedia(q, foto_usate, x["titolo"]) if q else None
            if media:
                foto_usate.add(_chiave_foto(media["url"]))
            elif ai.tipo == "gemini" and svg_fatti < max_svg:
                media = ai.genera_svg(x["id"], x["titolo"], x["riassunto"], x["tema"])
                svg_fatti += 1
            if entry is not None:
                if media:
                    entry["media"] = media
                elif "media" in entry:
                    entry.pop("media", None)
        if media:
            x["media"] = media
        else:
            ultima_cover = x["art"]

        for v in x["fonti"]:
            v.pop("descr", None)

    scelte = fondi_titoli_uguali(scelte)
    scelte_finali = []
    for sez in ("it", "es"):
        sez_list = [x for x in scelte if x["sez"] == sez]
        cand_g = [x for x in sez_list if x["ultima"] >= adesso - 24 * 3600]
        cand_g = [x for x in cand_g if x["n"] >= int(cfg.get("min_fonti_giorno", 3) or 1)] or cand_g
        cand_g.sort(key=lambda x: (-x["n"], -x["ultima"]))
        giorno = cand_g[:3]
        ids_g = {x["id"] for x in giorno}
        resto = [x for x in sez_list if x["id"] not in ids_g]
        resto.sort(key=lambda x: -x["ultima"])
        for i, x in enumerate(giorno):
            x["blocco"], x["pos"] = "giorno", i + 1
            scelte_finali.append(x)
        for x in resto[: cfg["max_ultimora"]]:
            x["blocco"] = "ultimora"
            x.pop("pos", None)
            scelte_finali.append(x)
    scelte = scelte_finali

    if ai.tipo or ai.usando_riserva:
        ai.salva()

    copertura = {"sx": 0, "csx": 0, "c": 0, "cdx": 0, "dx": 0}
    for f in fonti:
        if f["id"] in attive:
            o = f.get("orientamento", "c")
            if o in copertura:
                copertura[o] += 1

    dati = {
        "aggiornato": adesso,
        "fonti_attive": len(attive),
        "fonti_totali": len(fonti),
        "copertura": copertura,
        "link_feedback": str(cfg.get("link_feedback", "") or "").strip(),
        "testate": [{"nome": f["nome"], "orientamento": f.get("orientamento", "c"), "base": f.get("base", ""),
                     "proprieta": f.get("proprieta", ""), "attiva": f["id"] in attive} for f in fonti],
        "ai": ai.nome(),
        "notizie": scelte,
    }
    try:
        dati["schede"] = calcola_schede(fonti, carica_json(STORICO, {}), carica_json(ESTERNE, {}), adesso)
    except Exception as e:  # noqa: BLE001 - senza schede la pagina funziona lo stesso
        log("schede testate non calcolate:", e.__class__.__name__, e)
    salva_json(DATI, dati)
    try:
        aggiorna_archivio(scelte, adesso)
    except Exception as e:  # noqa: BLE001 - l'archivio dei giorni prima non deve mai fermare il giro
        log("archivio non aggiornato:", e.__class__.__name__, e)
    if scrivi_stato:
        with open(STATO, "w", encoding="utf-8") as f:
            f.write(f"Controllo del {time.strftime('%d/%m/%Y %H:%M')}\n\n" + "\n".join(righe_stato) + "\n")
    senza_ai = sum(1 for x in scelte if x.get("titolo_di"))
    if senza_ai:
        log(f"Attenzione: {senza_ai} notizie su {len(scelte)} mostrano il titolo di una testata invece di quello AI")
    mod_usati = ", ".join(ai.modelli_usati) or (ai.nome() or "nessuna")
    log(f"aggiornato: {len(unici)} articoli, {len(scelte)} notizie in pagina, "
        f"{len(attive)}/{len(fonti)} testate attive, modelli: {mod_usati}, "
        f"chiamate AI {ai.chiamate_effettuate}/{ai.max_chiamate} (tentativi {ai.tentativi_totali}) ({ora() - t0:.0f}s)")


# ------------------------------------------------------------------ archivio dei giorni precedenti
# Le notizie già pubblicate restano in sito/archivio.json, divise per giorno (ora italiana), così in fondo al
# feed si possono rileggere quelle di ieri e dei giorni prima. Nessuna chiamata AI: titoli e riassunti sono
# quelli già scritti. Ogni notizia sta nel giorno in cui è stata mostrata l'ultima volta.
ARCHIVIO = os.path.join(SITO, "archivio.json")
GIORNI_ARCHIVIO = 3          # giorni prima di oggi da tenere
MAX_ARCHIVIO_SEZ = 15        # notizie per sezione e per giorno (le più riprese)


def giorno_italiano(t):
    try:
        from zoneinfo import ZoneInfo
        return datetime.fromtimestamp(t, ZoneInfo("Europe/Rome")).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001 - senza tzdata: ora solare italiana
        return time.strftime("%Y-%m-%d", time.gmtime(t + 3600))


def aggiorna_archivio(scelte, adesso, percorso=None):
    percorso = percorso or ARCHIVIO
    arch = carica_json(percorso, {})
    giorni = {}
    for g in arch.get("giorni", []) if isinstance(arch, dict) else []:
        if isinstance(g, dict) and g.get("data") and isinstance(g.get("notizie"), list):
            giorni[g["data"]] = g
    nuove = []
    for x in scelte:
        y = {k: v for k, v in x.items() if k not in ("pos", "blocco") and not k.startswith("_")}
        if isinstance(y.get("media"), dict) and y["media"].get("tipo") == "svg":
            y.pop("media")  # gli SVG pesano: in archivio basta la copertina
        nuove.append(y)
    ids = {x["id"] for x in nuove}
    titoli = {titolo_normale(x.get("titolo", "")) for x in nuove}
    link_nuovi = {v.get("link") for x in nuove for v in x.get("fonti", []) if v.get("link")}

    def gia_in_pagina(x):
        # stessa notizia di una già in pagina: stesso id, stesso titolo o almeno metà degli articoli in comune
        if x.get("id") in ids or titolo_normale(x.get("titolo", "")) in titoli:
            return True
        links = {v.get("link") for v in x.get("fonti", []) if isinstance(v, dict) and v.get("link")}
        return bool(links) and len(links & link_nuovi) * 2 >= len(links)

    for g in giorni.values():
        g["notizie"] = [x for x in g["notizie"] if isinstance(x, dict) and not gia_in_pagina(x)]
    oggi = giorno_italiano(adesso)
    g_oggi = giorni.setdefault(oggi, {"data": oggi, "notizie": []})
    g_oggi["notizie"] = nuove + g_oggi["notizie"]
    for g in giorni.values():
        tenute = []
        for sez in ("it", "es"):
            lista = [x for x in g["notizie"] if x.get("sez") == sez]
            lista.sort(key=lambda x: (-int(x.get("n", 0) or 0), -float(x.get("ultima", 0) or 0)))
            tenute += lista[:MAX_ARCHIVIO_SEZ]
        g["notizie"] = tenute
    date = [d for d in sorted(giorni, reverse=True) if d <= oggi][:GIORNI_ARCHIVIO + 1]
    salva_json(percorso, {"aggiornato": adesso, "giorni": [giorni[d] for d in date if giorni[d]["notizie"]]})


# ------------------------------------------------------------------ scheda testata (griglia di Astra)
# Cinque criteri con pesi fissi. Ogni criterio dà un voto da -2 (sinistra) a +2 (destra); la stima è la media
# pesata dei soli criteri che hanno già dati. Linguaggio ed editoriali li valuterà l'AI (non ancora attivi).
STORICO = os.path.join(BASE, "storico_testate.json")
ESTERNE = os.path.join(BASE, "valutazioni_esterne.json")
POLITICI = os.path.join(BASE, "politici.json")
GIORNI_STORICO = 30
MIN_GIORNI_SELEZIONE = 7
MIN_NOTIZIE_SELEZIONE = 10
PESI_GRIGLIA = {"esterne": 35, "linguaggio": 20, "selezione": 20, "editoriali": 15, "trattamento": 10}
POS_ORIENTAMENTO = {"sx": -2, "csx": -1, "c": 0, "cdx": 1, "dx": 2}


def etichetta_voto(v):
    if v is None:
        return None
    return "sx" if v < -1.5 else "csx" if v < -0.5 else "c" if v <= 0.5 else "cdx" if v <= 1.5 else "dx"


def _regex_nomi(nomi):
    alt = "|".join(re.escape(n) for n in sorted(set(nomi), key=len, reverse=True) if n)
    return re.compile(r"(?<!\w)(?:%s)(?!\w)" % alt) if alt else None


def _bandiera_politici(titolo, re_m, re_o):
    b = ""
    if re_m and re_m.search(titolo or ""):
        b += "m"
    if re_o and re_o.search(titolo or ""):
        b += "o"
    return b


def registra_storico(notizie, adesso, politici=None, percorso=None):
    """Annota per oggi quali testate hanno raccontato ogni notizia politica (almeno 2 testate)
    e se il loro titolo nomina maggioranza (m) o opposizione (o). Tiene gli ultimi GIORNI_STORICO+5 giorni."""
    percorso = percorso or STORICO
    politici = politici if politici is not None else carica_json(POLITICI, {})
    re_m, re_o = _regex_nomi(politici.get("maggioranza", [])), _regex_nomi(politici.get("opposizione", []))
    storico = carica_json(percorso, {})
    giorni = storico.setdefault("giorni", {})
    oggi = datetime.fromtimestamp(adesso, timezone.utc).strftime("%Y-%m-%d")
    g = giorni.setdefault(oggi, {})
    for x in notizie:
        nomi = {}
        for v in x.get("fonti", []):
            nomi[v["nome"]] = _bandiera_politici(v.get("titolo", ""), re_m, re_o)
        if len(nomi) < 2:
            continue
        agenzia = next((v for v in x["fonti"] if v["nome"] in ("ANSA", "AGI", "Adnkronos", "LaPresse")), x["fonti"][0])
        voce = g.setdefault(x["id"], {"t": taglia(agenzia.get("titolo", ""), 110), "sez": x.get("sez", "it"), "f": {}})
        voce["f"].update(nomi)
    for k in sorted(giorni)[:-(GIORNI_STORICO + 5)]:
        giorni.pop(k, None)
    salva_json(percorso, storico)
    return storico


def calcola_schede(fonti, storico, esterne, adesso):
    """Una scheda per testata con i cinque criteri. Restituisce {nome: scheda}."""
    giorni_tutti = sorted((storico or {}).get("giorni", {}))[-GIORNI_STORICO:]
    storie = {}  # stessa notizia su più giorni = una sola notizia (testate unite)
    for d in giorni_tutti:
        for gid, v in storico["giorni"][d].items():
            s = storie.setdefault(gid, {"t": v.get("t", ""), "f": {}, "d": d})
            for nome, flag in v.get("f", {}).items():
                s["f"][nome] = "".join(sorted(set(s["f"].get(nome, "") + flag)))
            s["d"] = d
    n_giorni = len(giorni_tutti)
    recenti = set(giorni_tutti[-7:])
    orient = {f["nome"]: f.get("orientamento", "c") for f in fonti}
    coperte = {nome: {k for k, v in storie.items() if nome in v["f"]} for nome in orient}

    def lato(o):
        return "L" if o in ("sx", "csx") else "R" if o in ("cdx", "dx") else "C"

    tot_m = sum(1 for v in storie.values() for b in v["f"].values() if "m" in b)
    tot_o = sum(1 for v in storie.values() for b in v["f"].values() if "o" in b)
    media_magg = round(100 * tot_m / (tot_m + tot_o)) if (tot_m + tot_o) else None

    schede = {}
    for f in fonti:
        nome = f["nome"]
        mie = coperte[nome]
        crit = {}

        # 1. valutazioni esterne
        val = [e for e in (esterne or {}).get("testate", {}).get(f["id"], []) if isinstance(e.get("voto"), (int, float))]
        crit["esterne"] = {"voto": round(sum(e["voto"] for e in val) / len(val), 2) if val else None,
                           "fonti": [{k: e.get(k, "") for k in ("fonte", "giudizio", "aggiornata", "link")} for e in val]}

        # 2. selezione delle notizie: somiglianza delle scelte con le testate di sinistra e di destra
        sim = {}
        for altro, c in coperte.items():
            if altro == nome or not c or lato(orient[altro]) == "C":
                continue
            u = mie | c
            sim[altro] = len(mie & c) / len(u) if u else 0.0
        sL = [j for a, j in sim.items() if lato(orient[a]) == "L"]
        sR = [j for a, j in sim.items() if lato(orient[a]) == "R"]
        mL = sum(sL) / len(sL) if sL else 0.0
        mR = sum(sR) / len(sR) if sR else 0.0
        voto_sel = None
        if n_giorni >= MIN_GIORNI_SELEZIONE and len(mie) >= MIN_NOTIZIE_SELEZIONE and (mL + mR) > 0:
            voto_sel = round(max(-2.0, min(2.0, 2 * (mR - mL) / (mR + mL))), 2)
        ignorate = []
        for k, v in storie.items():
            if v["d"] not in recenti or nome in v["f"] or len(v["f"]) < 4:
                continue
            lati = [lato(orient.get(a, "c")) for a in v["f"]]
            ignorate.append({"t": v["t"], "n": len(v["f"]), "L": lati.count("L"), "C": lati.count("C"), "R": lati.count("R")})
        ignorate.sort(key=lambda x: -x["n"])
        crit["selezione"] = {"voto": voto_sel, "coperte": len(mie), "totali": len(storie),
                             "sim_sx": round(100 * mL), "sim_dx": round(100 * mR),
                             "vicine": [a for a, _ in sorted(sim.items(), key=lambda x: -x[1])[:3] if sim[a] > 0],
                             "ignorate": ignorate[:2] if mie else []}

        # 3-4. linguaggio ed editoriali: li valuterà l'AI una volta a settimana (non ancora attivi)
        crit["linguaggio"] = {"voto": None}
        crit["editoriali"] = {"voto": None}

        # 5. trattamento: per ora solo lo spazio nei titoli, il tono non è misurato -> nessun voto
        m = sum(1 for k in mie if "m" in storie[k]["f"][nome])
        o = sum(1 for k in mie if "o" in storie[k]["f"][nome])
        crit["trattamento"] = {"voto": None, "magg": m, "opp": o, "media_magg": media_magg}

        con_voto = {c: crit[c]["voto"] for c in PESI_GRIGLIA if crit[c]["voto"] is not None}
        peso = sum(PESI_GRIGLIA[c] for c in con_voto)
        stima = round(sum(v * PESI_GRIGLIA[c] for c, v in con_voto.items()) / peso, 2) if peso else None
        if not val and len(con_voto) < 2:
            stima, peso = None, 0  # un solo criterio misurato da noi è troppo poco per pubblicare una stima
        if (len(con_voto) >= 4 and n_giorni >= GIORNI_STORICO and len(val) >= 2
                and all(abs(v - stima) <= 1 for v in con_voto.values())):
            solidita = "molto"
        elif len(con_voto) >= 2 and n_giorni >= 14:
            solidita = "abbastanza"
        else:
            solidita = "poco"
        schede[nome] = {"stima": stima, "etichetta": etichetta_voto(stima), "peso_usato": peso,
                        "solidita": solidita, "giorni": n_giorni, "criteri": crit}
    return schede


def ciclo(cfg):
    while True:
        try:
            aggiorna(cfg)
        except Exception as e:  # noqa: BLE001 - il ciclo non deve mai fermarsi
            log("errore durante l'aggiornamento:", e.__class__.__name__, e)
        time.sleep(max(5, cfg["minuti_tra_aggiornamenti"]) * 60)


# ------------------------------------------------------------------ pagina e feedback

class Gestore(SimpleHTTPRequestHandler):
    invii = {}
    blocco = threading.Lock()

    def __init__(self, *a, **k):
        super().__init__(*a, directory=SITO, **k)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def do_POST(self):
        if self.path != "/feedback":
            return self.send_error(404)
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > 5000:
            return self.send_error(413)
        chi = self.headers.get("CF-Connecting-IP") or self.client_address[0]
        adesso = ora()
        with self.blocco:
            recenti = [t for t in self.invii.get(chi, []) if adesso - t < 600]
            if len(recenti) >= 10:
                return self.send_error(429)
            self.invii[chi] = recenti + [adesso]
            if os.path.exists(FEEDBACK) and os.path.getsize(FEEDBACK) > 2_000_000:
                return self.send_error(507)
        try:
            corpo = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self.send_error(400)
        testo = str(corpo.get("testo", "")).strip()[:2000]
        if not testo:
            return self.send_error(400)
        riga = {"quando": time.strftime("%Y-%m-%d %H:%M"), "nome": str(corpo.get("nome", ""))[:60],
                "notizia": str(corpo.get("notizia", ""))[:200], "testo": testo}
        with self.blocco, open(FEEDBACK, "a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
        log("nuovo feedback ricevuto")
        self.send_response(204)
        self.end_headers()


def _dati_freschi(cfg, margine_min=15):
    dati = carica_json(DATI, {})
    agg = dati.get("aggiornato") if isinstance(dati, dict) else None
    if not agg:
        return False, 0
    soglia = max(10, int(cfg.get("minuti_tra_aggiornamenti", 180) or 180) - margine_min) * 60
    eta = ora() - float(agg)
    return 0 <= eta < soglia, int(max(0, eta) // 60)


def main():
    p = argparse.ArgumentParser(description="Piazza - versione di prova")
    p.add_argument("--test-fonti", action="store_true", help="controlla i feed e esce")
    p.add_argument("--una-volta", action="store_true", help="aggiorna una volta e esce")
    p.add_argument("--solo-se-scaduto", action="store_true", help="salta --una-volta se dati.json è ancora fresco")
    p.add_argument("--rete", action="store_true", help="visibile anche agli altri dispositivi di casa")
    arg = p.parse_args()
    cfg = carica_config()
    os.makedirs(SITO, exist_ok=True)

    if arg.test_fonti:
        fonti = carica_json(os.path.join(BASE, "fonti.json"), {}).get("fonti", [])
        for r in leggi_tutto(fonti):
            f = r["fonte"]
            if r["url"]:
                esempio = taglia(r["articoli"][0]["titolo"], 70) if r["articoli"] else ""
                print(f"OK  {f['nome']:<24} {r['sez']}  {len(r['articoli']):>3} articoli  {r['url']}  | es.: {esempio}")
            else:
                print(f"NO  {f['nome']:<24} {r['sez']}  {r['errore']}")
        ai = AI(cfg["ai"])
        ai.prepara()
        print("\nAI:", ai.nome() or "nessuna trovata (Piazza funziona lo stesso, con i titoli delle agenzie)")
        return
    if arg.una_volta:
        if arg.solo_se_scaduto:
            fresco, minuti = _dati_freschi(cfg)
            if fresco:
                log(f"Dati ancora freschi (aggiornati {minuti}m fa): salto questo giro")
                gh_out = os.environ.get("GITHUB_OUTPUT")
                if gh_out:
                    with open(gh_out, "a", encoding="utf-8") as f:
                        f.write("salto=1\n")
                return
        aggiorna(cfg)
        return

    threading.Thread(target=ciclo, args=(cfg,), daemon=True).start()
    host = "0.0.0.0" if arg.rete else "127.0.0.1"
    porta = int(os.environ.get("PORT") or cfg["porta"])
    server = ThreadingHTTPServer((host, porta), Gestore)
    log(f"Piazza è su http://localhost:{porta}  (Ctrl+C per fermarla)")
    log(f"Per gli amici: cloudflared tunnel --url http://localhost:{porta}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("Piazza fermata.")


if __name__ == "__main__":
    sys.exit(main())
