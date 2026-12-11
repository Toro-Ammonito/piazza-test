"""Prova una lista di indirizzi RSS e stampa quali rispondono con articoli."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "piazza-test"))
import piazza
URLS = [l.strip() for l in open(sys.argv[1]) if l.strip() and not l.startswith("#")]
for u in URLS:
    try:
        b, _ = piazza.scarica(u, timeout=15)
        a = piazza.leggi_feed(b)
        print(f"OK {len(a):>3} {u} | {a[0]['titolo'][:60] if a else ''}")
    except Exception as e:
        try:
            f = piazza.scopri_feed(u) if not u.endswith(('.xml','.rss','/feed/','/feed')) else None
        except Exception:
            f = None
        print(f"NO     {u} | {e.__class__.__name__} {str(e)[:60]}" + (f" | pagina indica feed: {f}" if f else ""))
