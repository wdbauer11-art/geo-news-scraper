"""
Polymarket – nur LESEN: offene Politik-/Geopolitik-Märkte laden und mit den gesammelten News abgleichen.

Es wird nichts gehandelt, es braucht kein Konto und keine Wallet. Die Daten kommen aus der öffentlichen
Gamma-API. Die Preise eines Marktes sind Wahrscheinlichkeiten: 0.42 für "Yes" = der Markt schätzt 42 %.

Abgleich: Für jeden Markt werden die Merkmale der Frage (Länder, Akteure, Ereignis-Signale, Wörter) mit
denen der Artikel verglichen. Seltene Merkmale zählen deutlich mehr als häufige: Ein Artikel, der
"Eisenkot" erwähnt, passt besser zu "Will Gadi Eisenkot be the next PM of Israel?" als einer, der nur
"Israel" erwähnt – und "Xi Jinping divorce before 2027?" passt nicht zu jeder Xi-Meldung, weil das
seltene Kernwort "divorce" fehlt. Kommen in der Frage Namen vor, muss mindestens einer im Artikel stehen.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from urllib.parse import urlencode

from . import config
from .analyse import Erkenner, tokens
from .datenbank import Datenbank, seit_iso
from .netz import Client
from .quellen import kuerze

# Wörter, die in fast jeder Marktfrage stehen und nichts über das Thema verraten
MARKT_STOPPWOERTER = {"win", "wins", "won", "happen", "occur", "announce", "announces", "announced", "reach",
                      "hit", "least", "than", "above", "below", "between", "less", "say", "said", "called",
                      "price", "market", "resolve", "resolves"}
ABGANG = re.compile(r"\bout (?:as|by|before|in)\b|\bleader out\b|\bdrops? out\b", re.I)
AKTEUR_GEWICHT = 1.5     # erkannte Länder/Akteure/Signale zählen mehr als einfache Wörter
TOP_MERKMALE = 6         # Maßstab sind die 6 wichtigsten Merkmale einer Frage (lange Fragen nicht bestrafen)


def markt_url(m: dict) -> str:
    if m.get("event_slug"):
        return f"https://polymarket.com/event/{m['event_slug']}"
    return f"https://polymarket.com/market/{m.get('slug', '')}"


def _zahl(wert) -> float | None:
    try:
        return float(wert)
    except (TypeError, ValueError):
        return None


def _json_liste(wert) -> list:
    if isinstance(wert, list):
        return wert
    if isinstance(wert, str) and wert.startswith("["):
        try:
            return json.loads(wert)
        except ValueError:
            return []
    return []


def _markt(roh: dict, kategorie: str) -> dict | None:
    if roh.get("closed") or not roh.get("active", True) or not roh.get("question"):
        return None
    ergebnisse = [str(e) for e in _json_liste(roh.get("outcomes"))]
    preise = [_zahl(p) for p in _json_liste(roh.get("outcomePrices"))]
    preis_ja = None
    if ergebnisse and len(ergebnisse) == len(preise):
        preis_ja = next((p for e, p in zip(ergebnisse, preise) if e.lower() == "yes"), preise[0])
    event = (roh.get("events") or [{}])[0] or {}
    return {
        "id": str(roh["id"]),
        "frage": " ".join(roh["question"].split()),
        "slug": roh.get("slug") or "",
        "event_titel": event.get("title") or "",
        "event_slug": event.get("slug") or "",
        "ergebnisse": ergebnisse,
        "preise": preise,
        "preis_ja": preis_ja,
        "aenderung_24h": _zahl(roh.get("oneDayPriceChange")),
        "volumen": _zahl(roh.get("volumeNum") or roh.get("volume")) or 0.0,
        "volumen_24h": _zahl(roh.get("volume24hr")) or 0.0,
        "liquiditaet": _zahl(roh.get("liquidityNum") or roh.get("liquidity")) or 0.0,
        "ende": roh.get("endDate"),
        "beschreibung": kuerze(roh.get("description") or "", 600),
        "kategorien": [kategorie],
    }


def _hole_json(client: Client, pfad: str, parameter: dict | None = None):
    url = f"{config.POLYMARKET_API}{pfad}" + (f"?{urlencode(parameter)}" if parameter else "")
    a = client.get(url)
    if not a.ok:
        return None, a.grund or f"HTTP {a.status}"
    try:
        return json.loads(a.inhalt), ""
    except ValueError:
        return None, "ungültige Antwort"


def lade_maerkte(client: Client, tags=config.POLYMARKET_TAGS, max_pro_tag: int = config.POLYMARKET_MAX_PRO_TAG,
                 min_volumen: float = config.POLYMARKET_MIN_VOLUMEN) -> tuple[list[dict], list[str]]:
    """Die umsatzstärksten offenen Märkte der gewünschten Kategorien (dedupliziert)."""
    maerkte: dict[str, dict] = {}
    meldungen = []
    for slug in tags:
        tag, fehler = _hole_json(client, f"/tags/slug/{slug}")
        if not tag or "id" not in tag:
            meldungen.append(f"Kategorie '{slug}': {fehler or 'nicht gefunden'}")
            continue
        for offset in range(0, max_pro_tag, 100):
            seite = min(100, max_pro_tag - offset)       # die API liefert höchstens 100 pro Seite
            daten, fehler = _hole_json(client, "/markets", {
                "tag_id": tag["id"], "related_tags": "true", "active": "true", "closed": "false",
                "limit": seite, "offset": offset, "order": "volume24hr", "ascending": "false",
                "volume_num_min": min_volumen,
            })
            if daten is None:
                meldungen.append(f"Kategorie '{slug}': {fehler}")
                break
            for roh in daten:
                m = _markt(roh, slug)
                if not m:
                    continue
                if m["id"] in maerkte:
                    if slug not in maerkte[m["id"]]["kategorien"]:
                        maerkte[m["id"]]["kategorien"].append(slug)
                else:
                    maerkte[m["id"]] = m
            if len(daten) < seite:
                break
    return list(maerkte.values()), meldungen


def maerkte_veraltet(db: Datenbank) -> bool:
    stand = db.meta("maerkte_stand")
    if not stand:
        return True
    alter = datetime.now(timezone.utc) - datetime.fromisoformat(stand)
    return alter.total_seconds() > config.POLYMARKET_MAX_ALTER_STUNDEN * 3600


# ---------- Abgleich News <-> Märkte ----------

def _namen_in_frage(frage: str) -> set[str]:
    """Großgeschriebene Wörter mitten in der Frage sind meist Namen ("Will David Lisnard win ...")."""
    woerter = re.findall(r"(?<=\s)[A-ZÄÖÜ][\w'’-]+", frage)
    return tokens(" ".join(woerter))


def markt_merkmale(erkenner: Erkenner, m: dict) -> tuple[set[str], set[str], set[str]]:
    """-> (alle Merkmale,
           Namen: mindestens einer muss im Artikel vorkommen (WER),
           Kern:  mindestens eines muss im Artikel vorkommen (WAS – Signal oder Sachwort))"""
    frage = erkenner.merkmale(m["frage"], "en")
    merkmale = (frage | erkenner.merkmale(m["event_titel"], "en")) - MARKT_STOPPWOERTER
    if ABGANG.search(m["frage"]):               # "Netanyahu out by …?" = Rücktritt/Sturz
        merkmale.add("signal:ruecktritt")
    namen_woerter = _namen_in_frage(m["frage"]) & merkmale
    namen = {f for f in frage if f.startswith(("person:", "org:"))} | namen_woerter
    kern = {f for f in merkmale if f.startswith("signal:") or ":" not in f} - namen_woerter
    return merkmale, namen, kern


def abgleichen(db: Datenbank, erkenner: Erkenner, stunden: float = 72,
               min_punkte: float = config.ABGLEICH_MIN_PUNKTE, max_pro_markt: int = 50) -> dict:
    """Ordnet jedem offenen Markt die passenden Artikel der letzten `stunden` zu und speichert sie."""
    artikel = db.artikel(seit=seit_iso(stunden), nur_politisch=True)
    maerkte = db.maerkte()
    titel_m = [erkenner.merkmale(a["titel"], a["sprache"]) for a in artikel]
    text_m = [erkenner.merkmale(a["zusammenfassung"], a["sprache"]) - t for a, t in zip(artikel, titel_m)]

    n = len(artikel)
    haeufigkeit: Counter = Counter()
    index: dict[str, set[int]] = defaultdict(set)
    for i, (t, z) in enumerate(zip(titel_m, text_m)):
        for f in t | z:
            haeufigkeit[f] += 1
            index[f].add(i)
    anker_grenze = max(25, n * 0.15)      # zu häufige Merkmale ("land:US") taugen nicht zur Vorauswahl

    def gewicht(f: str) -> float:
        w = math.log((n + 1) / (haeufigkeit[f] + 1)) + 1          # selten = hoch (IDF)
        w = w * AKTEUR_GEWICHT if ":" in f else w
        return w * w      # quadriert: das seltene Kernwort einer Frage dominiert die häufigen Ländernamen

    treffer: dict[str, list[tuple[int, float, list[str]]]] = {}
    for m in maerkte:
        merkmale, namen, kern = markt_merkmale(erkenner, m)
        if not merkmale:
            continue
        massstab = sum(sorted((gewicht(f) for f in merkmale), reverse=True)[:TOP_MERKMALE])
        kandidaten: set[int] = set()
        for f in merkmale:
            if haeufigkeit[f] <= anker_grenze:
                kandidaten |= index[f]
        liste = []
        for i in kandidaten:
            im_titel = merkmale & titel_m[i]
            im_text = (merkmale & text_m[i]) - im_titel
            gemeinsam = im_titel | im_text
            if namen and not (gemeinsam & namen):        # WER fehlt
                continue
            if kern and not (gemeinsam & kern):          # WAS fehlt ("Xi divorce" ≠ jede Xi-Meldung)
                continue
            if len(gemeinsam) < 2 and not any(f.startswith(("person:", "org:")) for f in gemeinsam):
                continue
            punkte = (sum(gewicht(f) for f in im_titel) + 0.5 * sum(gewicht(f) for f in im_text)) / massstab
            if punkte >= min_punkte:
                liste.append((artikel[i]["id"], round(min(punkte, 1.0), 3),
                              sorted(gemeinsam, key=gewicht, reverse=True)))
        if liste:
            liste.sort(key=lambda t: -t[1])
            treffer[m["id"]] = liste[:max_pro_markt]
    db.speichere_treffer(treffer)
    return {"artikel": n, "maerkte": len(maerkte), "mit_treffern": len(treffer),
            "zuordnungen": sum(len(v) for v in treffer.values())}


def nachrichtenlage(db: Datenbank) -> list[dict]:
    """Pro Markt: wie viele passende Artikel, aus wie vielen Quellen, wie frisch? -> Liste, sortiert nach
    Nachrichtendruck (Summe der Passgenauigkeit aller Artikel der letzten 24 h). Hoher Druck = das Thema
    bewegt sich gerade."""
    seit_24h = seit_iso(24)
    zeilen = db.con.execute(
        """SELECT m.*, COUNT(a.id) AS artikel, COUNT(DISTINCT a.quelle) AS quellen,
                  COALESCE(SUM(a.datum >= ?), 0) AS letzte_24h,
                  ROUND(COALESCE(SUM(CASE WHEN a.datum >= ? THEN t.punkte END), 0), 2) AS druck,
                  MAX(a.datum) AS neueste, AVG(a.eskalation) AS eskalation, MAX(t.punkte) AS beste
           FROM maerkte m
           JOIN markt_treffer t ON t.markt_id = m.id
           JOIN artikel a ON a.id = t.artikel_id
           WHERE m.offen = 1
           GROUP BY m.id
           ORDER BY druck DESC, artikel DESC, m.volumen_24h DESC""", (seit_24h, seit_24h)).fetchall()
    ergebnis = []
    for r in zeilen:
        m = dict(r)
        m["ergebnisse"] = json.loads(m["ergebnisse"])
        m["preise"] = json.loads(m["preise"])
        m["url"] = markt_url(m)
        ergebnis.append(m)
    return ergebnis
