"""Regressioni offline. Eseguire con python -m unittest test_piazza da piazza-test/."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import piazza as p


class Notizie(unittest.TestCase):
    def test_date_feed(self):
        xml = b"""<feed><entry><title>Titolo test</title><link href="https://esempio.it/a"/>
        <updated>2026-12-12T12:00:00Z</updated><published>2026-12-11T13:00:00+01:00</published>
        </entry></feed>"""
        quando = p.leggi_feed(xml)[0]["quando"]
        self.assertEqual(quando, p._data("11 dic 2026 13:00:00 CET"))
        self.assertEqual(quando, p._data("Fri, 11 Dec 2026 12:00:00 GMT"))
        self.assertIsNone(p._data("senza data"))

    def test_ordine_e_finestre(self):
        ora = 200000
        casi = [(5, 23), (4, 20), (3, 2), (2, 12), (2, 1), (2, 13), (1, 0), (7, -1), (8, 25)]
        notizie = [dict(id=i, sez=sez, n=n, ultima=ora - ore * 3600, pos=3)
                   for sez in ("it", "es") for i, (n, ore) in enumerate(casi)]
        finali = p.scegli(notizie, ora, {"max_ultimora": 5})
        for sez in ("it", "es"):
            voci = [x for x in finali if x["sez"] == sez]
            self.assertEqual([x["id"] for x in voci], [4, 3, 0, 1, 2])
            self.assertEqual([x["blocco"] for x in voci], ["ultimora"] * 2 + ["giorno"] * 3)
            self.assertEqual([x.get("pos") for x in voci], [None, None, 1, 2, 3])

    def test_link(self):
        base = "https://esempio.it/articolo?id=1"
        fonte = {"pagine": {"it": "https://www.esempio.it/"}}
        feed = "https://esempio.it/rss"
        self.assertTrue(p._fonte_coerente(base, fonte, feed))
        for url in ("https://esempio.it/", "https://esempio.it.falso.it/a", "https://esempio.it@altro.it/a"):
            self.assertFalse(p._fonte_coerente(url, fonte, feed))
        self.assertEqual(p._link_articolo(base + "&utm_source=rss#fine"), base)
        self.assertNotEqual(p._link_articolo(base), p._link_articolo(base[:-1] + "2"))

    def test_aggiornamento_senza_rete(self):
        cfg = {"ai": {"tipo": "nessuna", "media_attivi": False}, "ore_finestra": 36, "max_ultimora": 5}
        ora = 1800000000
        with tempfile.TemporaryDirectory() as cartella:
            root = Path(cartella)
            fonti = [dict(id=i, nome=i, pagine={"it": f"https://{i}.it/"}) for i in ("ANSA", "Due")]
            (root / "fonti.json").write_text(json.dumps({"fonti": fonti}), encoding="utf-8")
            dati = root / "dati.json"
            risultati = []
            for f in fonti:
                dominio = f["pagine"]["it"]
                articoli = [dict(titolo="Il Senato approva la nuova legge sul bilancio",
                                 link=dominio + str(i), quando=q,
                                 descr="" if f["nome"] == "ANSA" else "Un altro sommario da non attribuire ad ANSA")
                            for i, q in enumerate([ora - 600, None, ora + 60])]
                risultati.append(dict(fonte=f, sez="it", url=dominio + "feed", articoli=articoli))
            with (patch.object(p, "BASE", cartella), patch.object(p, "DATI", str(dati)),
                  patch.object(p, "leggi_tutto", return_value=risultati), patch.object(p, "ora", return_value=ora),
                  patch.object(p, "aggiorna_archivio"), patch.object(p.AI, "prepara")):
                p.aggiorna(cfg, scrivi_stato=False)
                prima = dati.read_bytes()
                x, = json.loads(prima)["notizie"]
                self.assertEqual((x["n"], x["ultima"], x["titolo_di"], x["riassunto"]), (2, ora - 600, "ANSA", ""))
                risultati.clear()
                p.aggiorna(cfg, scrivi_stato=False)
                self.assertEqual(prima, dati.read_bytes())


class Sintesi(unittest.TestCase):
    def setUp(self):
        with patch.object(p, "carica_json", return_value={}):
            self.ai = p.AI({})
        self.ai.tipo = "gemini"
        self.voci = [
            dict(nome="Uno", link="https://uno.it/a", titolo="Senato, rinviato il voto sul bilancio"),
            dict(nome="Due", link="https://due.it/b", titolo="Slitta il voto sul bilancio",
                 descr="Il Senato voterà il 15 dicembre.")
        ]
        self.risposta = dict(indice=0, fuori_tema=[], titolo="Il Senato rinvia il voto sul bilancio", fonti_titolo=[1],
                            riassunto="Il voto in Senato è previsto per il 15 dicembre.", fonti_riassunto=[2],
                            sez="it", tema="parlamento", copertina="fisco", immagine_query="")

    def test_batch_cache_e_fonti(self):
        with patch.object(self.ai, "_chiama_json", return_value={"risultati": [self.risposta]}) as modello:
            esito = self.ai.scrivi_batch([("g", self.voci)])["g"]
            self.assertIn("Fonte 2 [Due]", modello.call_args.args[0])
        self.assertEqual(esito["fonti_riassunto"], ["https://due.it/b"])
        self.assertIsNotNone(self.ai._trova_cache("g", self.voci)[1])
        self.assertIsNone(self.ai._trova_cache("g", self.voci[:1])[1])
        self.voci[1]["descr"] = "La data è ancora da definire."
        self.assertIsNone(self.ai._trova_cache("g", self.voci)[1])

    def test_blocco_con_piu_testate_e_risposta_parziale(self):
        voci = [dict(nome=f"Testata {i}", link=f"https://sito.it/?id={i}", titolo=f"Notizia {i}",
                     descr=f"Dettagli della fonte {i}", quando=1000 + i) for i in range(20)]
        blocco = p._righe_voci_prompt(voci)
        self.assertIn("Fonte 20 [Testata 19]", blocco)
        self.assertEqual(blocco.count("Dettagli della fonte"), 8)
        risposta = {"risultati": [self.risposta, {**self.risposta, "indice": 1}]}
        with patch.object(self.ai, "_chiama_json", return_value=risposta):
            salvati = self.ai.scrivi_batch([("ok", self.voci), ("estraneo", voci)], _riprova=False)
        self.assertEqual(list(salvati), ["ok"])

    def test_scarti(self):
        for modifica in (dict(fonti_titolo=[3]), dict(fonti_riassunto=[1]), dict(fonti_titolo=[True]),
                         dict(riassunto="Voto del Senato previsto per il 16 dicembre."),
                         dict(titolo="Il Giappone annuncia nuove elezioni"), dict(fonti_riassunto=[])):
            with self.subTest(modifica=modifica):
                self.assertIsNone(self.ai._valida_uscita({**self.risposta, **modifica}, self.voci))

    def test_quantita_e_unita_restano_abbinate(self):
        estratti = ["Fondo da 15 milioni di euro e prestiti per 2 miliardi", "Auto fino a 200 kW"]
        verifica = lambda testo: p._riscontri(testo, [1, 2], self.voci, estratti)
        self.assertTrue(verifica("Fondo da 15 mln e prestiti per 2 mld"))
        self.assertFalse(verifica("Fondo da 15 miliardi di euro"))
        self.assertFalse(verifica("Auto fino a 200 kWh"))

    def test_mesi_non_intercambiabili(self):
        estratti = ["Bilancio, voto il 15 dicembre", "Bilancio, rinvio al 19 gennaio"]
        self.assertIsNone(p._riscontri("Bilancio, voto il 15 gennaio", [1, 2], self.voci, estratti))
        self.assertTrue(p._riscontri("Bilancio, voto il 15 dicembre", [1], self.voci, estratti))

    def test_esclusione_dopo_fusione(self):
        voci = [dict(v, quando=i) for i, v in enumerate(self.voci, 1)]
        voci.append(dict(nome="Tre", titolo="Bagarre alla festa di partito", link="https://tre.it/c", quando=3))
        scheda = dict(id="g", fonti=voci, n=3, prima=1, ultima=3)
        dati = {**self.risposta, "fuori_tema": [3]}
        sintesi = self.ai._valida_uscita(dati, voci)
        p._applica_esclusioni(scheda, sintesi)
        self.assertEqual((scheda["n"], scheda["ultima"]), (2, 2))
        self.assertEqual(scheda["fonti"], voci[:2])
        self.assertIsNone(self.ai._valida_uscita({**dati, "fuori_tema": [2]}, voci))

    def test_budget(self):
        self.ai.chiamate_effettuate = 12
        with patch.object(self.ai, "_chiama_json") as chiamata:
            self.assertEqual(self.ai.scrivi_batch([("g", self.voci)]), {})
            chiamata.assert_not_called()

    def test_budget_inclusi_errori(self):
        self.ai.tentativi_totali = 12
        self.assertFalse(self.ai._ha_budget())
        with patch.object(self.ai, "_post") as post:
            self.ai.api_key = "test"
            self.ai.genera_svg("x", "", "", "")
            self.ai.scrivi_gruppi([("x", self.voci)], 5)
            post.assert_not_called()

    def test_prima_tutte_le_notizie_poi_recupero_unico(self):
        gruppi = [(str(i), self.voci) for i in range(4)]
        esiti = [{"0": {}}, {"2": {}}, {"1": {}, "3": {}}]
        with patch.object(self.ai, "scrivi_batch", side_effect=esiti) as chiamate:
            self.ai.scrivi_gruppi(gruppi, 2)
        self.assertEqual([c.args[0] for c in chiamate.call_args_list],
                         [gruppi[:2], gruppi[2:], [gruppi[1], gruppi[3]]])
        self.assertTrue(chiamate.call_args_list[-1].kwargs["recupero"])

    def test_bilanci_diversi_e_cifre_scambiate(self):
        self.assertTrue(p._bilanci_incoerenti("Raid, almeno 20 morti", "Il bilancio sale a 27 morti."))
        self.assertFalse(p._bilanci_incoerenti("Raid, 20 morti", "Si contano 27 feriti."))
        self.assertIsNone(p._riscontri("Raid, 27 morti", [1], self.voci, ["Raid, 27 feriti e 2 morti"]))
        self.assertTrue(p._riscontri("Raid, 27 morti", [1], self.voci, ["Raid, sono 27 i morti"]))

    def test_orari_per_la_cronologia_non_come_prova(self):
        voci = [dict(v, quando=1797075859) for v in self.voci]
        self.assertIn("2026-12-12 11:44 UTC", p._righe_voci_prompt(voci))
        self.assertIsNone(p._riscontri("Bilancio 2026", [1], voci, p._estratti_prompt(voci)))


    def test_quota_ridotta_compatta_lotti(self):
        gruppi = [(str(i), self.voci) for i in range(6)]
        self.ai.tentativi_totali = 10
        with patch.object(self.ai, "scrivi_batch", return_value=dict(gruppi)) as chiamata:
            self.ai.scrivi_gruppi(gruppi, 5)
        chiamata.assert_called_once_with(gruppi, _riprova=False)

    def test_scadenza_distinta_dal_pagamento(self):
        testo = "Bonus auto, contributi erogati fino a esaurimento delle risorse entro il 31 gennaio 2027."
        self.assertFalse(p._scadenze_valide(testo, ["Bonus auto, domande entro il 31 gennaio 2027"]))
        self.assertTrue(p._scadenze_valide(testo, ["Bonus auto, contributi erogati entro il 31 gennaio 2027"]))

    def test_ripiego_senza_titoli_troncati(self):
        testo = "Il Senato si riunisce per discutere la proposta del governo."
        fonti = [dict(nome="AGI", quando=2, titolo="Il Senato...", descr="Estratto diverso"),
                 dict(nome="Due", quando=1, titolo="Voto in Senato", descr=testo + " I partiti…")]
        self.assertEqual(p._fonte_ripiego(fonti), ("Voto in Senato", testo, "Due"))

    def test_eventi_distinti_in_una_diretta(self):
        titoli = ["Autobomba a nord", "Esplode auto in centro. Bus colpito a sud",
                  "Raid sul minibus", "Autobus colpito a sud", "Altro evento a ovest"]
        fonti = [dict(titolo=t, quando=i, link=f"https://example.org/{i}") for i,t in enumerate(titoli)]
        gruppo = dict(id="uno", fonti=fonti, n=len(fonti))
        parti = p._separa_eventi(gruppo)
        self.assertEqual([x["n"] for x in parti], [2, 2, 1])
        self.assertTrue(parti[-1]["_evento_incerto"])
        self.assertEqual(len({x["id"] for x in parti}), 3)
        self.assertEqual([x["ultima"] for x in parti], [1, 3, 4])
        fonti[0]["titolo"] = "Autobomba contro un autobus"
        self.assertEqual(p._separa_eventi(gruppo), [gruppo])


class Immagini(unittest.TestCase):
    def test_catalogo(self):
        cartella = Path(p.__file__).parent / "sito" / "cover"
        self.assertEqual({f.stem for f in cartella.glob("*.jpg")}, set(p.COVER_LIST))
        self.assertEqual(len(p.COVER_LIST), len(set(p.COVER_LIST)))
        for nome in p.COVER_LIST:
            self.assertRegex(nome, r"^[a-z_]+$")
            self.assertIn(nome, p.ISTRUZIONI_SINTESI)

    def test_contesto(self):
        casi = [
            ("La BCE taglia i tassi", "finanza"),
            ("Piazza Affari chiude in rialzo", "finanza"),
            ("Ucraina, tregua per le feste dopo un raid", "guerra_confine"),
            ("Gaza, raid su tende di sfollati", "guerra_orizzonte"),
            ("Ucraina, attacco russo nella notte", "guerra_orizzonte"),
        ]
        for titolo, scelta in casi:
            self.assertEqual(p.scegli_cover(titolo, "", "esteri", "es", cover_ai="usa"), scelta)
        for titolo in ("Guerra commerciale sui dazi", "Guardia di Finanza in Comune",
                       "Attacco politico alla Russia", "Guerra dei prezzi", "Borsa di studio per gli studenti"):
            self.assertNotIn(p.scegli_cover(titolo, "", "altro", "it", cover_ai="guerra_confine"),
                             p._NUOVE_COVER)

    def test_non_basta_una_citazione_secondaria(self):
        self.assertFalse(p._query_pertinente("Giorgia Meloni", "Superbollo, proposta di esenzione"))
        self.assertFalse(p._query_pertinente("Palazzo Chigi", "Voto al Quirinale"))
        self.assertTrue(p._query_pertinente("Palazzo del Quirinale", "Voto al Quirinale"))
        self.assertTrue(p._query_pertinente("Sergio Mattarella", "Mattarella parla alle Camere"))
