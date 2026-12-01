"""
Einstellungen und Quellen des Politik-/Geopolitik-News-Scrapers.

Hier kannst du Quellen hinzufügen/entfernen und Pausen, Grenzen und den Polymarket-Abgleich anpassen.
Die Wortlisten (Länder, Akteure, Themen, Signale) stehen in lexikon.py.
"""

from dataclasses import dataclass
from pathlib import Path

VERSION = "1.0"
ROBOTS_NAME = "GeoNewsScraper"
USER_AGENT = f"Mozilla/5.0 (compatible; {ROBOTS_NAME}/{VERSION}; lokales Lernprojekt)"

PROJEKT = Path(__file__).resolve().parent.parent
DATEN = PROJEKT / "daten"
DB_DATEI = DATEN / "geonews.db"
ALARM_LOG = DATEN / "alarme.log"

# --- Höflichkeit & Robustheit ---
PAUSE_PRO_DOMAIN = 1.5        # Sekunden zwischen zwei Anfragen an dieselbe Website
DOMAIN_PAUSEN = {             # Websites mit eigenen Regeln (Sekunden zwischen zwei Anfragen)
    "api.gdeltproject.org": 6.0,           # GDELT erlaubt höchstens 1 Anfrage pro 5 Sekunden
    "gamma-api.polymarket.com": 1.0,
}
TIMEOUT = 20                  # Sekunden pro Anfrage
PAUSE_BEI_429 = 20 * 60       # so lange wird eine Website pausiert, wenn sie "zu viele Anfragen" meldet
MAX_PAUSE = 6 * 3600
MAX_VOLLTEXT_VERSUCHE = 3     # danach gibt der Scraper bei einem Artikel auf
MIN_FEED_VOLLTEXT = 1500      # liefert der Feed so viel Text, wird die Artikelseite nicht geladen
MAX_ALTER_TAGE = 14           # ältere Feed-Einträge werden gar nicht erst ins Archiv übernommen
VOLLTEXT_MAX_ALTER_TAGE = 3   # Artikelseiten nur für Artikel der letzten 3 Tage laden
MAX_VOLLTEXT_PRO_WEBSITE = 15 # pro Lauf höchstens so viele Artikelseiten je Website (Rest beim nächsten Lauf)

# --- Analyse ---
ESKALATION_SCHWELLE = 0.2     # ab +0.2 "eskalierend", ab -0.2 "deeskalierend"
THEMA_MIN_PUNKTE = 3          # Treffer im Titel zählen 3 Punkte, im Text 1 Punkt

# --- GDELT (weltweite Nachrichtensuche, für 'tiefensuche') ---
GDELT_API = "https://api.gdeltproject.org/api/v2/doc/doc"

# --- Polymarket (nur LESEN: öffentliche Marktdaten, kein Konto, kein Handel) ---
POLYMARKET_API = "https://gamma-api.polymarket.com"
POLYMARKET_TAGS = ("politics", "geopolitics")   # Polymarket-Kategorien, die geladen werden
POLYMARKET_MAX_PRO_TAG = 500                     # die umsatzstärksten N offenen Märkte pro Kategorie
POLYMARKET_MIN_VOLUMEN = 10_000                  # Märkte mit weniger Gesamtvolumen (USD) ignorieren
POLYMARKET_MAX_ALTER_STUNDEN = 3                 # so lange gelten geladene Marktdaten als aktuell
ABGLEICH_MIN_PUNKTE = 0.5                        # ab hier gilt ein Artikel als "passend" zu einem Markt


@dataclass(frozen=True)
class Quelle:
    name: str
    feeds: tuple[str, ...]          # ein oder mehrere RSS/Atom-Feeds derselben Website
    sprache: str = "en"
    region: str = "Welt"            # Schwerpunkt der Quelle
    art: str = "Nachrichten"        # Nachrichten | Analyse | Institution
    seiten_laden: bool = True       # Artikelseiten für den Volltext abrufen?


QUELLEN: list[Quelle] = [
    # --- international, englisch ---
    Quelle("BBC", ("https://feeds.bbci.co.uk/news/world/rss.xml",
                   "https://feeds.bbci.co.uk/news/politics/rss.xml",
                   "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml")),
    Quelle("Al Jazeera", ("https://www.aljazeera.com/xml/rss/all.xml",), region="Nahost"),
    Quelle("New York Times", ("https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
                              "https://rss.nytimes.com/services/xml/rss/nyt/Politics.xml"),
           region="USA", seiten_laden=False),          # Paywall
    Quelle("NPR", ("https://feeds.npr.org/1004/rss.xml", "https://feeds.npr.org/1014/rss.xml"), region="USA"),
    Quelle("Politico", ("https://rss.politico.com/politics-news.xml",), region="USA"),
    Quelle("Politico Europe", ("https://www.politico.eu/feed/",), region="Europa"),
    Quelle("The Hill", ("https://thehill.com/news/feed/",), region="USA"),
    Quelle("CBS News", ("https://www.cbsnews.com/latest/rss/politics",
                        "https://www.cbsnews.com/latest/rss/world"), region="USA"),
    Quelle("ABC News", ("https://abcnews.go.com/abcnews/politicsheadlines",), region="USA"),
    Quelle("NBC News", ("https://feeds.nbcnews.com/nbcnews/public/politics",), region="USA"),
    Quelle("Fox News", ("https://moxie.foxnews.com/google-publisher/politics.xml",
                        "https://moxie.foxnews.com/google-publisher/world.xml"), region="USA"),
    Quelle("CNBC", ("https://www.cnbc.com/id/10000113/device/rss/rss.html",
                    "https://www.cnbc.com/id/100727362/device/rss/rss.html"), region="USA"),
    Quelle("Semafor", ("https://www.semafor.com/rss.xml",)),
    Quelle("DW English", ("https://rss.dw.com/rdf/rss-en-world",), region="Europa"),
    Quelle("France 24", ("https://www.france24.com/en/rss",), region="Europa"),
    Quelle("Euronews", ("https://www.euronews.com/rss?format=mrss&level=theme&name=news",), region="Europa"),
    Quelle("Le Monde (EN)", ("https://www.lemonde.fr/en/international/rss_full.xml",), region="Europa",
           seiten_laden=False),                        # Paywall (HTTP 402)
    Quelle("UN News", ("https://news.un.org/feed/subscribe/en/news/all/rss.xml",), art="Institution"),
    Quelle("Meduza", ("https://meduza.io/rss/en/all",), region="Russland"),
    Quelle("SCMP", ("https://www.scmp.com/rss/4/feed", "https://www.scmp.com/rss/91/feed"), region="Asien"),
    Quelle("Japan Times", ("https://www.japantimes.co.jp/feed/",), region="Asien"),
    Quelle("The Diplomat", ("https://thediplomat.com/feed/",), region="Asien", art="Analyse"),
    # --- Analyse, Sicherheit & Militär ---
    Quelle("Foreign Policy", ("https://foreignpolicy.com/feed/",), art="Analyse", seiten_laden=False),
    Quelle("Foreign Affairs", ("https://www.foreignaffairs.com/rss.xml",), art="Analyse", seiten_laden=False),
    Quelle("War on the Rocks", ("https://warontherocks.com/feed/",), art="Analyse"),
    Quelle("Crisis Group", ("https://www.crisisgroup.org/rss.xml",), art="Analyse"),
    Quelle("Defense News", ("https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml",),
           art="Analyse"),
    Quelle("Breaking Defense", ("https://breakingdefense.com/feed/",), art="Analyse"),
    # --- Institutionen (Primärquellen) ---
    Quelle("White House", ("https://www.whitehouse.gov/news/feed/",), region="USA", art="Institution"),
    Quelle("Federal Reserve", ("https://www.federalreserve.gov/feeds/press_all.xml",),
           region="USA", art="Institution"),
    Quelle("EZB", ("https://www.ecb.europa.eu/rss/press.html",), region="Europa", art="Institution"),
    # --- deutschsprachig ---
    Quelle("Tagesschau", ("https://www.tagesschau.de/ausland/index~rss2.xml",
                          "https://www.tagesschau.de/inland/index~rss2.xml"), sprache="de", region="Europa"),
    Quelle("Spiegel", ("https://www.spiegel.de/politik/index.rss", "https://www.spiegel.de/ausland/index.rss"),
           sprache="de", region="Europa"),
    Quelle("FAZ", ("https://www.faz.net/rss/aktuell/politik/",), sprache="de", region="Europa"),
    Quelle("Süddeutsche", ("https://rss.sueddeutsche.de/rss/Politik",), sprache="de", region="Europa"),
    Quelle("DW Deutsch", ("https://rss.dw.com/xml/rss-de-all",), sprache="de", region="Europa"),
    Quelle("NZZ", ("https://www.nzz.ch/international.rss",), sprache="de", region="Europa"),
    Quelle("Welt", ("https://www.welt.de/feeds/section/politik.rss",), sprache="de", region="Europa"),
    Quelle("n-tv", ("https://www.n-tv.de/politik/rss",), sprache="de", region="Europa"),
    Quelle("ZDFheute", ("https://www.zdf.de/rss/zdf/nachrichten",), sprache="de", region="Europa"),
]
# Bewusst NICHT enthalten: The Guardian (blockt Bots mit 403), Times of Israel, Axios, Zeit Online
# (deren robots.txt verbietet Scraper). Reuters/AP bieten keine offenen Feeds mehr an – deren
# Artikel findet 'tiefensuche' über GDELT.
