import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "piazza-test"))
import piazza
casi = [("Giorgia Meloni", "Meloni al Senato: no a un bilancio Ue iniquo e ok al prestito a Kiev"),
        ("Giuseppe Conte", "Conte frena sull'invio di armi a Kiev e agita il campo largo"),
        ("Matteo Salvini", "Salvini attacca Vannacci ad Atreju"),
        ("Donald Trump", "Iran, Trump dichiara che gli Stati Uniti sono vicini alla vittoria"),
        ("Vladimir Putin", "Putin: arsenale nucleare superiore alla Nato"),
        ("Alessandro Giuli", "Giuli apre a Roma la decima edizione del Forum"),
        ("Chiara Colosimo", "Colosimo rivendica il modello antimafia italiano"),
        ("Vitali Klitschko", "Esplosione di un auto nel centro di Kiev"), ("Giuseppe Conte", "Conte attacca Meloni")]
usate = set()
import json
print(json.dumps(piazza._fetch_json_wm("https://it.wikipedia.org/w/api.php?action=query&titles=Giuseppe%20Conte&prop=pageimages|pageprops&format=json"))[:600])
for q, t in casi:
    m = piazza.cerca_foto_wikimedia(q, usate, t)
    print("FOTO" if m else "NO  ", q, "|", (m or {}).get("licenza", ""), (m or {}).get("autore", ""), (m or {}).get("url", "")[:90])
    if m: usate.add(piazza._chiave_foto(m["url"]))
