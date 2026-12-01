"""
Tests für Erkennung und Polymarket-Abgleich. Ausführen (im Projektordner):

    .\\.venv\\Scripts\\python.exe -m unittest discover -s tests -v

Gut nach Änderungen an geonews/lexikon.py: Die Tests zeigen, ob die Erkennung noch wie erwartet greift.
Es wird nichts aus dem Internet geladen; die Datenbank ist eine Wegwerf-Datei.
"""

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from geonews import polymarket  # noqa: E402
from geonews.analyse import Erkenner  # noqa: E402
from geonews.datenbank import Datenbank  # noqa: E402
from geonews.quellen import Kandidat, gdelt_abfrage, normalisiere_link  # noqa: E402
from geonews.sammler import analysiere  # noqa: E402

E = Erkenner()


def schluessel(text: str) -> set[str]:
    return {s for *_, s in E._entitaeten_in(text)}


class Erkennung(unittest.TestCase):
    def test_deutsche_formen(self):
        self.assertIn("land:RU", schluessel("Russlands Außenminister warnt"))
        self.assertIn("land:US", schluessel("US-amerikanische Diplomaten reisen ab"))
        self.assertIn("land:UA", schluessel("Die ukrainische Armee meldet Erfolge"))

    def test_mehrdeutiges_wird_ignoriert(self):
        self.assertNotIn("land:US", schluessel("Elections in Latin America"))
        self.assertNotIn("land:DE", schluessel("Laut Deutsche Welle"))

    def test_laengster_name_gewinnt(self):
        self.assertEqual(schluessel("Fighting in South Sudan"), {"land:SS"})

    def test_person_bringt_land_mit(self):
        m = E.merkmale("Kim Jong-un arrives in Beijing", "en")
        self.assertTrue({"person:kim_jong_un", "land:KP", "land:CN"} <= m)

    def test_signale_sprachunabhaengig(self):
        de = E.merkmale("Waffenruhe zwischen Israel und Iran hält", "de")
        en = E.merkmale("Israel-Iran ceasefire holds", "en")
        self.assertTrue({"land:IL", "land:IR", "signal:waffenruhe"} <= de & en)

    def test_sport_ist_nicht_politisch(self):
        a = E.analysiere("Bayern schlägt Dortmund 3:1",
                         "Im Spitzenspiel der Bundesliga traf Kane zweimal. Trainer Kompany lobte die "
                         "Offensive, die Tabelle führt weiter Bayern an. Die Saison ist noch lang.", "de")
        self.assertFalse(a.politisch)

    def test_politik_wird_erkannt(self):
        a = E.analysiere("Merz trifft Macron: EU-Gipfel zu Zöllen", "Bundeskanzler Merz sprach über US-Strafzölle.",
                         "de")
        self.assertTrue(a.politisch)
        self.assertIn("handel", a.themen)
        self.assertTrue(a.signale["zoelle"]["relevant"])


class Hilfen(unittest.TestCase):
    def test_gdelt_abfrage(self):
        self.assertEqual(gdelt_abfrage("Strait of Hormuz", None), "Strait Hormuz")
        self.assertEqual(gdelt_abfrage('"Strait of Hormuz" tanker', None), '"Strait of Hormuz" tanker')
        self.assertEqual(gdelt_abfrage("(Maduro OR Venezuela) vote", ["en"]),
                         "(Maduro OR Venezuela) vote sourcelang:english")

    def test_link_ohne_tracking(self):
        self.assertEqual(normalisiere_link("https://Example.com/a/b/?utm_source=x&id=5#oben"),
                         "https://example.com/a/b?id=5")


class PolymarketAbgleich(unittest.TestCase):
    """Prüft die beiden Pflichtbedingungen: WER (Namen) und WAS (Kernmerkmal) müssen im Artikel stehen."""

    @classmethod
    def setUpClass(cls):
        cls.ordner = tempfile.TemporaryDirectory()
        cls.db = Datenbank(Path(cls.ordner.name) / "test.db")
        jetzt = datetime.now(timezone.utc).replace(microsecond=0)
        titel = [
            "Kim Jong Un arrives in Beijing for first state visit to China",
            "Xi Jinping welcomes Kim Jong Un in Beijing",
            "Trump touts US space tests after report of Chinese weapon",
            "Israel's Eisenkot agrees coalition deal in key step to ousting Netanyahu",
        ] + [f"Senate debates budget bill number {i} as Trump pushes lawmakers" for i in range(25)]
        kandidaten = [Kandidat(link=f"https://example.com/{i}", quelle=f"Quelle {i % 5}", sprache="en", titel=t,
                               datum=(jetzt - timedelta(hours=1 + i)).isoformat())
                      for i, t in enumerate(titel)]
        cls.ids = cls.db.neue_einfuegen(kandidaten)
        analysiere(cls.db, E)

        def markt(mid, frage):
            return {"id": mid, "frage": frage, "slug": mid, "event_titel": "", "event_slug": "", "ergebnisse":
                    ["Yes", "No"], "preise": [0.5, 0.5], "preis_ja": 0.5, "aenderung_24h": 0.0, "volumen": 1e5,
                    "volumen_24h": 1e4, "liquiditaet": 1e4, "ende": None, "beschreibung": "",
                    "kategorien": ["politics"]}

        cls.db.speichere_maerkte([
            markt("kim", "Kim Jong Un visits China by December 31, 2026?"),
            markt("xi", "Xi Jinping divorce before 2027?"),
            markt("trump", "Trump out as President before 2027?"),
            markt("bibi", "Netanyahu out by end of 2026?"),
        ])
        polymarket.abgleichen(cls.db, E, stunden=72)

    @classmethod
    def tearDownClass(cls):
        cls.db.schliessen()
        cls.ordner.cleanup()

    def treffer(self, markt_id: str) -> set[str]:
        return {a["titel"] for a in self.db.treffer(markt_id)}

    def test_besuch_passt(self):
        self.assertIn("Kim Jong Un arrives in Beijing for first state visit to China", self.treffer("kim"))

    def test_kernwort_fehlt(self):
        self.assertEqual(self.treffer("xi"), set())          # keine Xi-Meldung handelt von einer Scheidung

    def test_nur_person_reicht_nicht(self):
        self.assertNotIn("Trump touts US space tests after report of Chinese weapon", self.treffer("trump"))

    def test_abgang(self):
        self.assertIn("Israel's Eisenkot agrees coalition deal in key step to ousting Netanyahu",
                      self.treffer("bibi"))


if __name__ == "__main__":
    unittest.main()
