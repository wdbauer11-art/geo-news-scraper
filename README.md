# Geo-News-Scraper

Sammelt Nachrichten zu **Politik und Geopolitik** aus rund 40 Quellen (englisch und deutsch), erkennt darin
Länder, Akteure, Themen und konkrete **Ereignis-Signale** (Waffenruhe, Rücktritt, Wahlergebnis, Militärschlag, …)
und speichert alles in einem durchsuchbaren SQLite-Archiv.

Damit man es später mit **Polymarket** verbinden kann, gibt es schon jetzt:

- einen Abgleich, der offene Polymarket-Märkte lädt (**nur lesen**: kein Konto, kein Handel) und jedem Markt die
  passenden Artikel zuordnet,
- einen versionierten JSON-Export (`signale.json`), den ein späteres Programm direkt einlesen kann.

## Einrichtung

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Befehle

```powershell
.\.venv\Scripts\python.exe geo_news.py                                  # News sammeln (wie 'sammeln')
.\.venv\Scripts\python.exe geo_news.py trends                           # Lage: Länder, Akteure, Signale, Top-Storys
.\.venv\Scripts\python.exe geo_news.py liste --land iran                # neueste Artikel zum Iran
.\.venv\Scripts\python.exe geo_news.py liste --signal waffenruhe        # Meldungen über Waffenruhen
.\.venv\Scripts\python.exe geo_news.py liste --akteur putin --stunden 72
.\.venv\Scripts\python.exe geo_news.py suchen hormuz blockade           # Volltextsuche im Archiv
.\.venv\Scripts\python.exe geo_news.py tiefensuche "Strait of Hormuz"   # weltweit über GDELT suchen (auch Reuters, AP …)
.\.venv\Scripts\python.exe geo_news.py lesen 123                        # Artikel 123 komplett + passende Märkte
.\.venv\Scripts\python.exe geo_news.py maerkte                          # Polymarket-Märkte mit passenden News
.\.venv\Scripts\python.exe geo_news.py markt 6333385                    # ein Markt mit allen passenden Artikeln
.\.venv\Scripts\python.exe geo_news.py export --inhalt signale          # Lage + Märkte als JSON (Schnittstelle)
.\.venv\Scripts\python.exe geo_news.py export --format csv --land ukraine   # Artikel für Excel
.\.venv\Scripts\python.exe geo_news.py beobachten --alarm putsch IR eisenkot  # alle 15 Min. sammeln, Alarm bei Treffern
.\.venv\Scripts\python.exe geo_news.py status                           # Archiv- und Quellenstatus
.\.venv\Scripts\python.exe geo_news.py --help                           # alle Optionen
```

Filter für `liste`, `suchen` und `export`: `--land`, `--akteur`, `--thema`, `--signal`, `--quelle`, `--stunden`.
Alle Daten (Archiv, Exporte, Alarm-Log) landen im Ordner `daten/`.

## Was erkannt wird

| | Beispiele | Wo einstellbar |
|---|---|---|
| **Länder** (95) | „Russlands“, „US-amerikanische“, „Kreml“, „Kyiv“ → Russland/USA/Ukraine | `lexikon.py` → `LAENDER` |
| **Organisationen & Parteien** | NATO, EU, UN, Fed, EZB, Hamas, AfD, Republikaner … | `ORGANISATIONEN` |
| **Personen** (Beobachtungsliste) | Trump, Putin, Selenskyj, Xi, Netanjahu, Merz … – bringen ihr Land mit | `PERSONEN` |
| **Themen** | Wahlen, Krieg & Militär, Diplomatie, Sanktionen & Handel, Justiz, Atom … | `THEMEN` |
| **Ereignis-Signale** | Waffenruhe, Rücktritt/Sturz, Wahlergebnis, Militärschlag, Zinsentscheid, Putsch … | `SIGNALE` |
| **Eskalation** | −1 (Entspannung: Verhandlungen, Waffenruhe) … +1 (Zuspitzung: Drohungen, Angriffe) | `ESKALATION` |

Signale sind sprachunabhängig: „Waffenruhe zwischen Israel und Iran“ und „Israel-Iran ceasefire“ ergeben beide
`land:IL`, `land:IR`, `signal:waffenruhe`. Deshalb fasst `trends` deutsche und englische Meldungen zur selben
Story zusammen. Sportmeldungen aus allgemeinen Feeds werden als „nicht politisch“ aussortiert (`--alle` zeigt sie).

Nach Änderungen an `lexikon.py`: `geo_news.py analysieren` wertet das ganze Archiv neu aus.

## Polymarket-Abgleich (nur lesen)

`maerkte` lädt die umsatzstärksten offenen Märkte der Kategorien *Politics* und *Geopolitics* über die öffentliche
Gamma-API und ordnet jedem Markt die passenden Artikel der letzten 72 Stunden zu. Der Preis von „Yes“ entspricht der
Wahrscheinlichkeit, die der Markt schätzt.

So entscheidet der Abgleich:

1. Seltene Merkmale zählen viel, häufige wenig. „Eisenkot“ ist aussagekräftiger als „Israel“.
2. **Wer:** Nennt die Frage eine Person oder Organisation, muss sie im Artikel vorkommen.
3. **Was:** Mindestens ein Kernmerkmal der Frage muss vorkommen, also ein Signal oder ein Sachwort. Deshalb passt
   „Xi Jinping divorce before 2027?“ nicht zu jeder Xi-Meldung. „Netanyahu out by …?“ wird als Signal
   *Rücktritt/Sturz* verstanden.

`markt <ID>` zeigt, wonach gesucht wird und welche Artikel mit wie viel Prozent passen. Der Abgleich beruht auf
Wortlisten, nicht auf KI-Sprachverständnis: Er findet zuverlässig, *worüber* berichtet wird, kann aber nicht
beurteilen, ob eine Meldung einen Markt Richtung „Yes“ oder „No“ bewegt.

## Schnittstelle für ein späteres Polymarket-Programm

`export --inhalt signale` schreibt `daten/signale.json` (Schema `geonews.signale/1`):

```jsonc
{
  "schema": "geonews.signale/1",
  "zeitraum": {"von": "…", "bis": "…", "stunden": 24},
  "lage":     {"anzahl": 496, "eskalation": 0.09, "eskalierend": 140, "entspannend": 75, "neutral": 281},
  "laender":  [{"schluessel": "land:RU", "name": "Russland", "artikel": 90, "veraenderung": 25, "eskalation": 0.25}],
  "storys":   [{"id": "92ff97489b39", "titel": "…", "anzahl_quellen": 15, "laender": ["CN", "KP"],
                "signale": ["gipfel"], "eskalation": -0.12, "artikel": [{"id": 1, "titel": "…", "link": "…"}]}],
  "maerkte":  [{"id": "6333385", "frage": "Next Israeli government a minority government?", "preis_ja": 0.81,
                "aenderung_24h": 0.255, "nachrichten": {"artikel": 8, "quellen": 5, "letzte_24h": 4},
                "artikel": [{"titel": "…", "punkte": 0.67, "gemeinsam": ["person:eisenkot", "government"]}]}]
}
```

Alternativ direkt aus der Datenbank `daten/geonews.db` lesen: Die Tabellen `artikel`, `artikel_entitaeten`,
`artikel_signale`, `maerkte` und `markt_treffer` enthalten alles. Ein Handelsprogramm müsste nur noch entscheiden, was
es mit diesen Signalen macht. Das ist bewusst **nicht** Teil dieses Projekts.

> Prediction-Markets sind nicht überall erlaubt. Prüfe vor echtem Handel, ob Polymarket in deinem Land zulässig
> ist. Die Analyse hier ist keine Anlageberatung.

## Regelmäßig laufen lassen

Entweder `beobachten` offen lassen (sammelt alle 15 Minuten, gleicht Märkte ab, Alarm bei Treffern) oder per
Windows-Aufgabenplanung z. B. alle 30 Minuten sammeln:

```powershell
# im Projektordner ausführen (der Pfad darf keine Leerzeichen enthalten)
schtasks /Create /SC MINUTE /MO 30 /TN "GeoNews sammeln" /TR "$PWD\.venv\Scripts\python.exe $PWD\geo_news.py sammeln --anzeigen 0"
schtasks /Delete /TN "GeoNews sammeln"     # wieder entfernen
```

## Quellen & Fairness

BBC, Al Jazeera, New York Times, NPR, Politico (US/EU), The Hill, CBS, ABC, NBC, Fox News, CNBC, Semafor, DW,
France 24, Euronews, Le Monde, UN News, Meduza, SCMP, Japan Times, The Diplomat, Foreign Policy, Foreign Affairs,
War on the Rocks, Crisis Group, Defense News, Breaking Defense, White House, Federal Reserve, EZB, Tagesschau,
Spiegel, FAZ, Süddeutsche, NZZ, Welt, n-tv, ZDFheute (Liste in `config.py`).

Der Scraper meldet sich mit eigenem User-Agent, hält `robots.txt` ein und wartet zwischen Anfragen an dieselbe Website.
Feeds werden mit ETag-Cache abgefragt, unveränderte Feeds kosten also fast nichts. Bei „zu viele Anfragen“ pausiert
er die Website. Artikelseiten lädt er nur für die letzten 3 Tage und höchstens 15 pro Website und Lauf. Bewusst
nicht enthalten: The Guardian (blockt Bots), Times of Israel, Axios und Zeit Online (deren `robots.txt` verbietet
Scraper). Reuters und AP haben keine offenen Feeds, ihre Meldungen findet `tiefensuche` über GDELT. GDELT ist
manchmal überlastet; dann einfach ein paar Minuten später erneut versuchen.

## Code

| Datei | Aufgabe |
|---|---|
| `geonews/config.py` | Quellen, Pfade, Pausen, Polymarket-Einstellungen |
| `geonews/lexikon.py` | Wortlisten: Länder, Akteure, Themen, Signale, Eskalation |
| `geonews/netz.py` | HTTP-Abrufe, Pausen pro Website, `robots.txt`, Wiederholungen |
| `geonews/quellen.py` | Feeds und GDELT einlesen |
| `geonews/volltext.py` | Artikeltext extrahieren (trafilatura) |
| `geonews/analyse.py` | Erkennung, Themen, Signale, Eskalation, Storys, Trends |
| `geonews/datenbank.py` | SQLite-Archiv mit Volltextsuche |
| `geonews/sammler.py` | Sammel-Ablauf |
| `geonews/polymarket.py` | Märkte laden (nur lesen) und mit News abgleichen |
| `geonews/export.py` | JSON/JSONL/CSV und `signale.json` |
| `geonews/cli.py` | Kommandozeile |
| `tests/` | Tests für Erkennung und Abgleich: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` |
