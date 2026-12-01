"""Der Ablauf: Quellen abfragen -> neue Artikel speichern -> Volltexte laden -> analysieren."""

from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from . import config
from .analyse import Erkenner
from .datenbank import Datenbank, seit_iso
from .netz import Client, domain_von
from .quellen import Kandidat, QuellenErgebnis, hole_gdelt, hole_quelle
from .volltext import lade_domain


class _OhneFortschritt:
    def add_task(self, *args, **kwargs):
        return 0

    def advance(self, *args, **kwargs):
        pass


@dataclass
class Lauf:
    quellen: list[tuple[str, str, int, int]] = field(default_factory=list)   # name, status, gefunden, neu
    neue_ids: list[int] = field(default_factory=list)
    volltext: Counter = field(default_factory=Counter)
    anfragen: Counter = field(default_factory=Counter)


def _zusammenfuehren(kandidaten: list[Kandidat]) -> dict[str, Kandidat]:
    """Derselbe Link aus mehreren Feeds -> ein Kandidat mit allen Infos."""
    gesamt: dict[str, Kandidat] = {}
    for k in kandidaten:
        alt = gesamt.get(k.link)
        if alt is None:
            gesamt[k.link] = k
            continue
        alt.titel = alt.titel or k.titel
        alt.datum = alt.datum or k.datum
        alt.autor = alt.autor or k.autor
        alt.zusammenfassung = alt.zusammenfassung or k.zusammenfassung
        if len(k.feed_text) > len(alt.feed_text):
            alt.feed_text = k.feed_text
        alt.tags = list(dict.fromkeys(alt.tags + k.tags))
    return gesamt


def _speichern(db: Datenbank, ergebnisse: list[QuellenErgebnis]) -> tuple[list[int], list[tuple]]:
    grenze = seit_iso(config.MAX_ALTER_TAGE * 24)     # uralte Feed-Einträge (manche Feeds reichen Jahre zurück)
    gesamt = _zusammenfuehren([k for e in ergebnisse for k in e.kandidaten
                               if k.titel and (not k.datum or k.datum >= grenze)])
    bekannt = db.bekannte_links()
    neue = [k for link, k in gesamt.items() if link not in bekannt]
    ids = db.neue_einfuegen(neue)

    herkunft = {k.link: e.name for e in ergebnisse for k in e.kandidaten}
    gefunden = Counter(herkunft[link] for link in gesamt)
    neu = Counter(herkunft[k.link] for k in neue)
    uebersicht = [(e.name, e.status, gefunden[e.name], neu[e.name])
                  for e in sorted(ergebnisse, key=lambda e: -neu[e.name])]
    return ids, uebersicht


def lade_volltexte(db: Datenbank, client: Client, limit: int, ids: list[int] | None = None,
                   fortschritt=None) -> Counter:
    fortschritt = fortschritt or _OhneFortschritt()
    offen = db.ausstehende(limit, ids)
    if not offen:
        return Counter()
    nach_domain: dict[str, list] = defaultdict(list)
    for row in offen:      # neueste zuerst; je Website begrenzt, damit ein Lauf nicht ewig dauert
        liste = nach_domain[domain_von(row["link"])]
        if len(liste) < config.MAX_VOLLTEXT_PRO_WEBSITE:
            liste.append((row["id"], row["link"]))

    anzahl = sum(len(liste) for liste in nach_domain.values())
    aufgabe = fortschritt.add_task(f"Volltexte von {len(nach_domain)} Websites", total=anzahl)
    ergebnisse = []
    with ThreadPoolExecutor(max_workers=min(12, len(nach_domain))) as pool:
        auftraege = [pool.submit(lade_domain, client, liste, lambda: fortschritt.advance(aufgabe))
                     for liste in nach_domain.values()]
        for f in as_completed(auftraege):
            ergebnisse.extend(f.result())

    statistik = Counter()
    for artikel_id, grund, daten in ergebnisse:
        statistik[db.volltext_ergebnis(artikel_id, grund, daten)] += 1
    db.commit()
    return statistik


def analysiere(db: Datenbank, erkenner: Erkenner) -> int:
    zeilen = db.zu_analysieren()
    with db.con:
        for r in zeilen:
            text = r["volltext"] if r["volltext"].startswith(r["zusammenfassung"][:80]) \
                else f"{r['zusammenfassung']}\n{r['volltext']}"
            db.speichere_analyse(r["id"], erkenner.analysiere(r["titel"], text, r["sprache"]), erkenner)
    return len(zeilen)


def sammle(db: Datenbank, client: Client, erkenner: Erkenner, *, quellen: list[config.Quelle] | None = None,
           volltext: bool = True, max_volltext: int = 250, fortschritt=None) -> Lauf:
    fortschritt = fortschritt or _OhneFortschritt()
    quellen = quellen or config.QUELLEN

    aufgabe = fortschritt.add_task(f"Feeds von {len(quellen)} Quellen", total=len(quellen))
    ergebnisse = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        for f in as_completed([pool.submit(hole_quelle, client, q) for q in quellen]):
            ergebnisse.append(f.result())
            fortschritt.advance(aufgabe)

    lauf = Lauf()
    lauf.neue_ids, lauf.quellen = _speichern(db, ergebnisse)
    db.speichere_quellen_status(lauf.quellen)
    if volltext:
        lauf.volltext = lade_volltexte(db, client, max_volltext, fortschritt=fortschritt)
    analysiere(db, erkenner)
    db.speichere_client_zustand(client)
    lauf.anfragen = Counter(client.statistik)
    return lauf


def tiefensuche(db: Datenbank, client: Client, erkenner: Erkenner, begriff: str, *, stunden: float = 72,
                max_treffer: int = 100, sprachen: list[str] | None = ("en", "de"), volltext: bool = True,
                fortschritt=None) -> Lauf:
    """Sucht über GDELT weltweit nach einem Begriff und nimmt passende Artikel ins Archiv auf."""
    fortschritt = fortschritt or _OhneFortschritt()
    aufgabe = fortschritt.add_task("GDELT-Suche", total=1)
    ergebnis = hole_gdelt(client, begriff, stunden, max_treffer, sprachen)
    fortschritt.advance(aufgabe)

    lauf = Lauf()
    lauf.neue_ids, lauf.quellen = _speichern(db, [ergebnis])
    if volltext and lauf.neue_ids:
        lauf.volltext = lade_volltexte(db, client, len(lauf.neue_ids), ids=lauf.neue_ids, fortschritt=fortschritt)
    analysiere(db, erkenner)
    db.speichere_client_zustand(client)
    lauf.anfragen = Counter(client.statistik)
    return lauf
