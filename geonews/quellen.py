"""Quellen lesen: RSS/Atom-Feeds der Nachrichtenseiten und die GDELT-Nachrichtensuche."""

from __future__ import annotations

import json
import re
import time
from calendar import timegm
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
from bs4 import BeautifulSoup

from . import config
from .config import Quelle
from .netz import Antwort, Client, domain_von

TRACKING = {"ref", "source", "fbclid", "gclid", "mc_cid", "mc_eid", "cmpid", "rss", "feed", "at_medium",
            "at_campaign", "at_custom1", "at_custom2", "at_custom3", "at_custom4", "xtor", "ito", "smid"}
BLOCK_TAGS = ["p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "tr", "pre", "section"]
BOILERPLATE = re.compile(
    r"^(the post .+ appeared first on .+|read more\b.*|continue reading\b.*|weiterlesen\b.*|mehr lesen\b.*"
    r"|der beitrag .+ erschien zuerst auf .+)$", re.I)
GDELT_SPRACHEN = {"English": "en", "German": "de", "French": "fr", "Spanish": "es", "Italian": "it",
                  "Russian": "ru", "Ukrainian": "uk", "Arabic": "ar", "Chinese": "zh", "Hebrew": "he"}


@dataclass
class Kandidat:
    link: str
    quelle: str
    sprache: str
    region: str = ""
    titel: str = ""
    datum: str | None = None       # ISO, UTC
    zusammenfassung: str = ""
    feed_text: str = ""            # (Voll-)Text, den der Feed selbst mitliefert
    autor: str = ""
    tags: list[str] = field(default_factory=list)
    herkunft: str = "feed"         # feed | gdelt
    seiten_laden: bool = True


@dataclass
class QuellenErgebnis:
    name: str
    status: str
    kandidaten: list[Kandidat] = field(default_factory=list)


# ---------- Hilfsfunktionen ----------

def normalisiere_link(url: str) -> str:
    """Entfernt Tracking-Parameter, Anker und Schrägstrich am Ende -> gleiche Artikel = gleicher Link."""
    teile = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(teile.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in TRACKING]
    pfad = teile.path.rstrip("/") or "/"
    return urlunsplit((teile.scheme.lower(), teile.netloc.lower(), pfad, urlencode(query), ""))


def zu_iso(wert) -> str | None:
    """Wandelt Datumsangaben aus Feeds in ISO-Zeit (UTC) um."""
    if not wert:
        return None
    try:
        if isinstance(wert, time.struct_time):
            dt = datetime.fromtimestamp(timegm(wert), tz=timezone.utc)
        elif isinstance(wert, datetime):
            dt = wert
        else:
            s = str(wert).strip()
            if re.fullmatch(r"\d{8}T\d{6}Z", s):          # GDELT: 20261201T194500Z
                dt = datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            else:
                try:
                    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
                except ValueError:
                    dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(timezone.utc).replace(microsecond=0)
        jetzt = datetime.now(timezone.utc).replace(microsecond=0)
        if dt > jetzt + timedelta(hours=2):     # Datum in der Zukunft -> unplausibel
            dt = jetzt
        return dt.isoformat()
    except (ValueError, TypeError, OverflowError):
        return None


def html_zu_text(html: str) -> str:
    if not html:
        return ""
    if "<" not in html:
        text = unescape(html)
    else:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "figure", "figcaption", "iframe", "noscript", "img"]):
            tag.decompose()
        for br in soup.find_all("br"):
            br.replace_with("\n")
        for tag in soup.find_all(BLOCK_TAGS):
            tag.insert_before("\n")
            tag.insert_after("\n")
        text = soup.get_text()
    zeilen = (re.sub(r"\s+", " ", z).strip() for z in text.splitlines())
    return "\n".join(z for z in zeilen if z and not BOILERPLATE.match(z))


def kuerze(text: str, laenge: int = 400) -> str:
    text = " ".join(text.split())
    if len(text) <= laenge:
        return text
    return text[: laenge - 1].rsplit(" ", 1)[0] + "…"


def _status_text(a: Antwort) -> str:
    if a.ok:
        return "ok"
    if a.unveraendert:
        return "unverändert"
    return {
        "pausiert": "pausiert (zu viele Anfragen)",
        "gesperrt": "blockt Bots",
        "robots": "robots.txt verbietet",
        "netzwerk": "Netzwerkfehler",
        "http_429": "429 – pausiert",
        "http_403": "403 – blockt Bots",
    }.get(a.grund, a.grund.replace("http_", "HTTP "))


# ---------- RSS/Atom ----------

def lies_feed(antwort: Antwort, quelle: Quelle) -> list[Kandidat]:
    feed = feedparser.parse(antwort.inhalt)
    ergebnis = []
    for e in feed.entries:
        link = e.get("link")
        if not link or not link.startswith("http"):
            continue
        inhalt_html = max((c.get("value", "") for c in e.get("content", []) or []), key=len, default="")
        inhalt = html_zu_text(inhalt_html)
        zusammenfassung = html_zu_text(e.get("summary", ""))
        feed_text = max(inhalt, zusammenfassung, key=len)
        ergebnis.append(Kandidat(
            link=normalisiere_link(link),
            quelle=quelle.name,
            sprache=quelle.sprache,
            region=quelle.region,
            titel=" ".join(html_zu_text(e.get("title", "")).split()),
            datum=zu_iso(e.get("published_parsed") or e.get("updated_parsed")),
            zusammenfassung=kuerze(zusammenfassung or inhalt),
            feed_text=feed_text,
            autor=e.get("author", "") or "",
            tags=[t.get("term") for t in e.get("tags", []) or [] if t.get("term")],
            seiten_laden=quelle.seiten_laden,
        ))
    return ergebnis


def hole_quelle(client: Client, quelle: Quelle) -> QuellenErgebnis:
    """Alle Feeds einer Quelle abrufen (mit ETag-Cache: unveränderte Feeds kosten fast nichts)."""
    try:
        kandidaten: list[Kandidat] = []
        status = []
        for feed in quelle.feeds:
            a = client.get(feed, bedingt=True)
            status.append(_status_text(a))
            if a.ok:
                kandidaten += lies_feed(a, quelle)
        einzig = list(dict.fromkeys(status))
        return QuellenErgebnis(quelle.name, einzig[0] if len(einzig) == 1 else ", ".join(status), kandidaten)
    except Exception as fehler:  # eine kaputte Quelle darf den Lauf nicht stoppen
        return QuellenErgebnis(quelle.name, f"Fehler: {type(fehler).__name__}")


# ---------- GDELT ----------

def gdelt_abfrage(begriff: str, sprachen: list[str] | None) -> str:
    """Suchbegriff -> GDELT-Abfrage. Mehrere Wörter = alle müssen vorkommen; "..." = genaue Wortfolge;
    (a OR b) = eines von beiden. Optional nur bestimmte Sprachen."""
    # GDELT lehnt Wörter unter 3 Buchstaben ab ("Strait of Hormuz") -> außerhalb von "..." weglassen
    teile = re.split(r'("[^"]*")', begriff.strip())
    abfrage = " ".join(
        t if t.startswith('"') else " ".join(w for w in t.split()
                                             if len(w.strip("()")) >= 3 or w.strip("()") in ("", "OR", "AND", "NOT"))
        for t in teile if t.strip())
    if sprachen:
        namen = {"en": "english", "de": "german", "fr": "french", "es": "spanish"}
        teile = [f"sourcelang:{namen.get(s, s)}" for s in sprachen]
        abfrage += " " + (teile[0] if len(teile) == 1 else "(" + " OR ".join(teile) + ")")
    return abfrage


def hole_gdelt(client: Client, begriff: str, stunden: float = 72, max_treffer: int = 100,
               sprachen: list[str] | None = ("en", "de")) -> QuellenErgebnis:
    """Durchsucht über GDELT Nachrichtenseiten weltweit (auch Reuters, AP, ...) nach einem Begriff.
    GDELT liefert Titel, Link, Datum und Sprache – den Text lädt danach der Volltext-Schritt."""
    parameter = {
        "query": gdelt_abfrage(begriff, list(sprachen) if sprachen else None),
        "mode": "artlist", "format": "json", "sort": "datedesc",
        "maxrecords": max(1, min(int(max_treffer), 250)),
        "timespan": f"{max(1, round(stunden))}h",
    }
    a = client.get(f"{config.GDELT_API}?{urlencode(parameter)}")
    if a.grund in ("http_429", "pausiert"):
        return QuellenErgebnis("GDELT", "GDELT ist gerade überlastet (429) – in ein paar Minuten erneut versuchen")
    if not a.ok:
        return QuellenErgebnis("GDELT", _status_text(a))
    try:
        daten = json.loads(a.inhalt.decode("utf-8", "replace"))
    except ValueError:
        # GDELT meldet Fehler (z. B. "Ihr Suchbegriff ist zu kurz") als Klartext
        meldung = " ".join(a.inhalt.decode("utf-8", "replace").split())[:120]
        return QuellenErgebnis("GDELT", f"GDELT: {meldung}")

    kandidaten, titel_gesehen = [], set()
    for art in daten.get("articles", []) or []:
        link = art.get("url") or ""
        titel = " ".join(unescape(art.get("title") or "").split())
        titel = re.sub(r"\s+([,.:;!?%])", r"\1", titel)          # GDELT: "deal , Gadi" -> "deal, Gadi"
        if not link.startswith("http") or not titel or titel.lower() in titel_gesehen:
            continue                     # dieselbe Agenturmeldung auf vielen Lokalseiten nur einmal
        titel_gesehen.add(titel.lower())
        kandidaten.append(Kandidat(
            link=normalisiere_link(link),
            quelle=art.get("domain") or domain_von(link),
            sprache=GDELT_SPRACHEN.get(art.get("language", ""), (art.get("language") or "??")[:2].lower()),
            region=art.get("sourcecountry") or "",
            titel=titel,
            datum=zu_iso(art.get("seendate")),
            herkunft="gdelt",
        ))
    return QuellenErgebnis("GDELT", "ok" if kandidaten else "keine Treffer", kandidaten)
