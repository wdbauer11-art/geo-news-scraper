"""Analyse: Länder & Akteure erkennen, Themen, Ereignis-Signale, Eskalation, gleiche Storys gruppieren, Trends."""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from statistics import mean

from . import config, lexikon

TEXT_LIMIT = 6000          # nur der Anfang eines Artikels zählt (Vorspann + erste Absätze)
KURZER_TEXT = 800          # bei so wenig Text reicht schon eine Erwähnung, um "relevant" zu sein
LANGER_TEXT = 3000         # ab hier braucht es drei Erwähnungen


def jetzt_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(frozen=True)
class Entitaet:
    schluessel: str            # "land:US", "org:NATO", "person:trump"
    name: str                  # Anzeigename
    bezug: str | None = None   # Land/Organisation, zu der eine Person oder Partei gehört ("land:US")

    @property
    def typ(self) -> str:
        return self.schluessel.split(":", 1)[0]


@dataclass
class Analyse:
    entitaeten: dict[str, dict] = field(default_factory=dict)   # schlüssel -> {titel, anzahl, relevant}
    themen: dict[str, int] = field(default_factory=dict)        # thema -> Punkte
    signale: dict[str, dict] = field(default_factory=dict)      # signal -> {titel, anzahl, relevant}
    eskalation: float = 0.0
    politisch: bool = True


# ---------- Hilfen ----------

def _zeilen(tabelle: str):
    for zeile in tabelle.strip().splitlines():
        zeile = zeile.strip()
        if zeile and not zeile.startswith("#"):
            yield [teil.strip() for teil in zeile.split("|")]


def _liste(text: str) -> list[str]:
    return [t.strip() for t in text.replace("\n", " ").split(",") if t.strip()]


def _ohne_gross_klein(fragment: str) -> str:
    return f"(?i:{fragment})"


_TOKEN = re.compile(r"[a-zäöüß0-9]+")


def tokens(text: str) -> set[str]:
    """Bedeutungstragende Wörter (klein, ohne Stoppwörter/Zahlen, einfache Plural-Kürzung)."""
    ergebnis = set()
    for w in _TOKEN.findall(text.lower()):
        if len(w) < 3 or w.isdigit() or w in lexikon.STOPPWOERTER:
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        ergebnis.add(w)
    return ergebnis


class Muster:
    """Viele Begriffe -> ein einziger regulärer Ausdruck. Liefert pro Fund (start, ende, schlüssel)."""

    def __init__(self, eintraege: list[tuple[str, str]]):
        # längere Begriffe zuerst, damit "South Sudan" vor "Sudan" und "Latin America" vor "America" greift
        eintraege = sorted(eintraege, key=lambda e: -len(e[1]))
        self._schluessel: list[str] = []
        teile = []
        for i, (schluessel, fragment) in enumerate(eintraege):
            if re.compile(fragment).groups:
                raise ValueError(f"lexikon.py: bitte (?:...) statt (...) verwenden: {fragment}")
            teile.append(f"(?P<g{i}>{fragment})")
            self._schluessel.append(schluessel)
        self.regex = re.compile(r"(?<!\w)(?:" + "|".join(teile) + r")(?!\w)") if teile else None

    def finde(self, text: str) -> list[tuple[int, int, str]]:
        if not self.regex or not text:
            return []
        return [(m.start(), m.end(), self._schluessel[int(m.lastgroup[1:])]) for m in self.regex.finditer(text)]


_WORT = re.compile(r"\w+")


def _wortgrenze(text: str, i: int) -> bool:
    return i >= len(text) or not (text[i].isalnum() or text[i] == "_")


class NamenSucher:
    """Schnelle Suche nach festen Namen (Groß-/Kleinschreibung zählt) und Wortstämmen (egal).
    Statt hunderte Varianten an jeder Textstelle durchzuprobieren, wird pro Wort einmal nachgeschlagen."""

    def __init__(self):
        self._namen: dict[str, list[tuple[str, str, bool]]] = defaultdict(list)   # erstes Wort -> Namen
        self._staemme: dict[str, list[tuple[str, str]]] = defaultdict(list)       # 3 Buchstaben -> Stämme

    def name(self, name: str, schluessel: str) -> None:
        erstes = _WORT.match(name)
        if not erstes:
            raise ValueError(f"lexikon.py: Name muss mit einem Buchstaben beginnen: {name!r}")
        liste = self._namen[erstes.group(0)]
        liste.append((name, schluessel, name[-1].isalpha()))
        liste.sort(key=lambda e: -len(e[0]))

    def stamm(self, stamm: str, schluessel: str) -> None:
        stamm = stamm.lower()
        liste = self._staemme[stamm[:3]]
        liste.append((stamm, schluessel))
        liste.sort(key=lambda e: -len(e[0]))

    def _name_bei(self, text: str, pos: int, wort: str) -> tuple[int, str] | None:
        kandidaten = self._namen.get(wort, [])
        if len(wort) > 2 and wort.endswith("s") and wort[:-1] in self._namen:   # "Russlands", "Israelis"
            kandidaten = sorted(kandidaten + self._namen[wort[:-1]], key=lambda e: -len(e[0]))
        for name, schluessel, plural in kandidaten:
            if not text.startswith(name, pos):
                continue
            ende = pos + len(name)
            if plural and text.startswith("s", ende) and _wortgrenze(text, ende + 1):
                return ende + 1, schluessel
            if _wortgrenze(text, ende):
                return ende, schluessel
        return None

    def _stamm_bei(self, text: str, pos: int) -> tuple[int, str] | None:
        for stamm, schluessel in self._staemme.get(text[pos:pos + 3].lower(), []):
            if text[pos:pos + len(stamm)].lower() == stamm:
                ende = pos + len(stamm)
                while not _wortgrenze(text, ende):
                    ende += 1
                return ende, schluessel
        return None

    def finde(self, text: str) -> list[tuple[int, int, str]]:
        ergebnis, ende_letzter = [], 0
        for m in _WORT.finditer(text or ""):
            pos = m.start()
            if pos < ende_letzter:
                continue
            treffer = self._name_bei(text, pos, m.group(0)) or self._stamm_bei(text, pos)
            if treffer:
                ende_letzter = treffer[0]
                ergebnis.append((pos, treffer[0], treffer[1]))
        return ergebnis


def _sprachmuster(tabelle: dict[str, tuple]) -> dict[str, Muster]:
    """{"thema": (name, [en], [de])} -> {"en": Muster, "de": Muster}"""
    en = [(k, _ohne_gross_klein(f)) for k, (_, muster_en, _) in tabelle.items() for f in muster_en]
    de = [(k, _ohne_gross_klein(f)) for k, (_, _, muster_de) in tabelle.items() for f in muster_de]
    return {"en": Muster(en), "de": Muster(de)}


def _sprache(sprache: str | None) -> str:
    return "de" if sprache == "de" else "en"


# ---------- Erkenner ----------

class Erkenner:
    """Erkennt Länder, Organisationen und Personen (sprachunabhängig) sowie Themen, Signale und
    Eskalation (englisch/deutsch) – alles auf Basis der Wortlisten in lexikon.py."""

    def __init__(self):
        self.entitaeten: dict[str, Entitaet] = {}
        self._namen = NamenSucher()
        bezuege: dict[str, str] = {}

        for code, name, namen, staemme in _zeilen(lexikon.LAENDER):
            schluessel = f"land:{code}"
            self.entitaeten[schluessel] = Entitaet(schluessel, name)
            for n in _liste(namen):
                self._namen.name(n, schluessel)
            for s in _liste(staemme):
                self._namen.stamm(s, schluessel)
        for typ, tabelle in (("org", lexikon.ORGANISATIONEN), ("person", lexikon.PERSONEN)):
            for kurz, name, bezug, namen in _zeilen(tabelle):
                schluessel = f"{typ}:{kurz}"
                self.entitaeten[schluessel] = Entitaet(schluessel, name)
                for n in _liste(namen):
                    self._namen.name(n, schluessel)
                if bezug:
                    bezuege[schluessel] = bezug
        for n in _liste(lexikon.IGNORIEREN):
            self._namen.name(n, "_")

        for schluessel, bezug in bezuege.items():   # "US" -> "land:US", "EU" -> "org:EU"
            ziel = f"land:{bezug}" if f"land:{bezug}" in self.entitaeten else f"org:{bezug}"
            if ziel not in self.entitaeten:
                raise ValueError(f"lexikon.py: unbekannter Bezug '{bezug}' bei {schluessel}")
            alt = self.entitaeten[schluessel]
            self.entitaeten[schluessel] = Entitaet(alt.schluessel, alt.name, ziel)

        self._themen = _sprachmuster(lexikon.THEMEN)
        self._signale = _sprachmuster(lexikon.SIGNALE)
        self._eskalation = {s: Muster([("+", _ohne_gross_klein(f)) for f in lexikon.ESKALATION[s]] +
                                      [("-", _ohne_gross_klein(f)) for f in lexikon.DEESKALATION[s]])
                            for s in ("en", "de")}

    # ---------- Bausteine ----------

    def name(self, schluessel: str) -> str:
        if schluessel in self.entitaeten:
            return self.entitaeten[schluessel].name
        typ, _, kurz = schluessel.partition(":")
        if typ == "thema" and kurz in lexikon.THEMEN:
            return lexikon.THEMEN[kurz][0]
        if typ == "signal" and kurz in lexikon.SIGNALE:
            return lexikon.SIGNALE[kurz][0]
        return kurz or schluessel

    def _entitaeten_in(self, text: str) -> list[tuple[int, int, str]]:
        return [t for t in self._namen.finde(text) if t[2] != "_"]

    def schluessel_fuer(self, eingabe: str) -> str | None:
        """Benutzereingabe -> Schlüssel: "IR", "Iran", "iran", "land:IR", "Putin", "nato" ..."""
        t = eingabe.strip()
        for kandidat in (t, f"land:{t.upper()}", f"org:{t.upper()}", f"person:{t.lower()}"):
            if kandidat in self.entitaeten:
                return kandidat
        for schluessel, e in self.entitaeten.items():
            if e.name.lower() == t.lower():
                return schluessel
        for variante in (t, t.title(), t.upper()):
            funde = self._entitaeten_in(variante)
            if funde:
                return funde[0][2]
        return None

    def _mit_bezug(self, schluessel: list[str]) -> list[str]:
        """Personen/Parteien bringen ihr Land mit: "Trump" zählt auch für die USA."""
        ergebnis = []
        for s in schluessel:
            ergebnis.append(s)
            bezug = self.entitaeten[s].bezug
            if bezug:
                ergebnis.append(bezug)
        return ergebnis

    @staticmethod
    def _zaehle(titel_treffer: list[str], text_treffer: list[str], textlaenge: int) -> dict[str, dict]:
        """Relevant = im Titel oder oft genug im Text (kurzer Text: 1×, mittlerer: 2×, langer: 3×)."""
        noetig = 1 if textlaenge < KURZER_TEXT else (2 if textlaenge < LANGER_TEXT else 3)
        ergebnis: dict[str, dict] = {}
        for im_titel, treffer in ((True, titel_treffer), (False, text_treffer)):
            for schluessel in treffer:
                e = ergebnis.setdefault(schluessel, {"titel": False, "anzahl": 0})
                e["anzahl"] += 1
                e["titel"] = e["titel"] or im_titel
        for e in ergebnis.values():
            e["relevant"] = e["titel"] or e["anzahl"] - e["titel"] >= noetig
        return ergebnis

    # ---------- Analyse eines Artikels ----------

    def analysiere(self, titel: str, text: str, sprache: str | None = "en") -> Analyse:
        sprache = _sprache(sprache)
        text = (text or "")[:TEXT_LIMIT]

        entitaeten = self._zaehle(self._mit_bezug([s for *_, s in self._entitaeten_in(titel)]),
                                  self._mit_bezug([s for *_, s in self._entitaeten_in(text)]), len(text))

        themen: Counter = Counter()
        for *_, thema in self._themen[sprache].finde(titel):
            themen[thema] += 3
        for *_, thema in self._themen[sprache].finde(text):
            themen[thema] += 1
        sport = themen.pop("_sport", 0)
        politische_punkte = sum(themen.values())
        themen = Counter({t: p for t, p in themen.items() if p >= config.THEMA_MIN_PUNKTE})

        signale = self._zaehle([s for *_, s in self._signale[sprache].finde(titel)],
                               [s for *_, s in self._signale[sprache].finde(text)], len(text))

        akteur_im_titel = any(e["titel"] for s, e in entitaeten.items() if not s.startswith("land:"))
        politisch = ((politische_punkte >= config.THEMA_MIN_PUNKTE or akteur_im_titel)
                     and not (sport >= 4 and sport > politische_punkte))

        return Analyse(entitaeten, dict(themen.most_common()), signale,
                       self.eskalation(titel, text, sprache), politisch)

    def eskalation(self, titel: str, text: str, sprache: str | None = "en") -> float:
        """-1 (deutliche Entspannung) … +1 (deutliche Zuspitzung). Der Titel zählt doppelt."""
        muster = self._eskalation[_sprache(sprache)]
        werte = Counter()
        for *_, richtung in muster.finde(titel):
            werte[richtung] += 2
        for *_, richtung in muster.finde((text or "")[:TEXT_LIMIT]):
            werte[richtung] += 1
        plus, minus = werte["+"], werte["-"]
        if plus + minus == 0:
            return 0.0
        return round((plus - minus) / (plus + minus + 1), 2)

    def merkmale(self, text: str, sprache: str | None = "en") -> set[str]:
        """Text -> Merkmale für Vergleiche: erkannte Akteure ("land:IR"), Signale ("signal:waffenruhe")
        und die übrigen Wörter. Akteure und Signale sind sprachunabhängig – so passen auch
        "Waffenruhe zwischen Israel und Iran" und "Israel-Iran ceasefire" zusammen."""
        text = (text or "")[:TEXT_LIMIT]
        namen = self._namen.finde(text)
        merkmale = set(self._mit_bezug([s for *_, s in namen if s != "_"]))
        merkmale.update(f"signal:{s}" for *_, s in self._signale[_sprache(sprache)].finde(text))
        # Namen werden aus dem Text entfernt ("Kim Jong Un" ist ein Merkmal, nicht drei Wörter);
        # die Wörter hinter Signalen bleiben, damit "visits" auch zu "state visit" passt
        rest, pos = [], 0
        for anfang, ende, _ in namen:
            rest.append(text[pos:anfang])
            pos = ende
        rest.append(text[pos:])
        return merkmale | tokens(" ".join(rest))


def ist_akteur(schluessel: str) -> bool:
    return ":" in schluessel and not schluessel.startswith("signal:")


# ---------- Eskalation ----------

def eskalation_label(wert: float) -> str:
    if wert >= config.ESKALATION_SCHWELLE:
        return "eskalierend"
    if wert <= -config.ESKALATION_SCHWELLE:
        return "entspannend"
    return "neutral"


# ---------- Gleiche Storys gruppieren ----------

def story_id(link: str) -> str:
    return hashlib.sha1(link.encode("utf-8")).hexdigest()[:12]


def gruppiere_storys(artikel: list[dict], erkenner: Erkenner, schwelle: float = 0.4) -> list[dict]:
    """Fasst Artikel verschiedener Quellen über dasselbe Ereignis zusammen (Ähnlichkeit der Titel).
    Länder, Akteure und Signale zählen sprachunabhängig, deshalb finden auch deutsche und englische
    Meldungen zusammen."""
    n = len(artikel)
    merkmale = [erkenner.merkmale(a["titel"], a["sprache"]) for a in artikel]
    zeiten = [datetime.fromisoformat(a["datum"]).timestamp() for a in artikel]
    index = defaultdict(list)
    for i, m in enumerate(merkmale):
        for w in m:
            index[w].append(i)

    eltern = list(range(n))

    def wurzel(i: int) -> int:
        while eltern[i] != i:
            eltern[i] = eltern[eltern[i]]
            i = eltern[i]
        return i

    for i in range(n):
        if len(merkmale[i]) < 3:
            continue
        kandidaten = set()
        for w in merkmale[i]:
            if len(index[w]) <= 60:         # sehr häufige Merkmale ("land:US") taugen nicht als Anker
                kandidaten.update(j for j in index[w] if j > i)
        for j in kandidaten:
            if len(merkmale[j]) < 3 or abs(zeiten[i] - zeiten[j]) > 48 * 3600:
                continue
            gemeinsam = merkmale[i] & merkmale[j]
            woerter = sum(1 for g in gemeinsam if ":" not in g)
            aehnlich = len(gemeinsam) / len(merkmale[i] | merkmale[j])
            if (aehnlich >= schwelle and (woerter >= 1 or len(gemeinsam) >= 4)) or \
                    (len(gemeinsam) >= 4 and aehnlich >= 0.3 and woerter >= 1):
                eltern[wurzel(i)] = wurzel(j)

    gruppen = defaultdict(list)
    for i in range(n):
        gruppen[wurzel(i)].append(i)

    storys = []
    for indizes in gruppen.values():
        indizes.sort(key=lambda i: artikel[i]["datum"])
        mitglieder = [artikel[i] for i in indizes]
        # Über GDELT gefundene Seiten (oft dieselbe Agenturmeldung auf vielen Lokalseiten) zählen als EINE Quelle
        quellen = sorted({a["quelle"] for a in mitglieder if a.get("herkunft", "feed") == "feed"})
        gdelt = sum(1 for a in mitglieder if a.get("herkunft") == "gdelt")
        if gdelt:
            quellen.append(f"GDELT ({gdelt})")
        # Wer & was steht in den Schlagzeilen? (genauer als die Erwähnungen im Fließtext)
        im_titel = [f for f, _ in Counter(f for i in indizes for f in merkmale[i] if ":" in f).most_common()]
        themen = Counter(w for a in mitglieder for w in a["themen"].split(", ") if w)
        storys.append({
            "id": story_id(mitglieder[0]["link"]),
            "titel": mitglieder[0]["titel"],
            "link": mitglieder[0]["link"],
            "artikel": mitglieder,
            "quellen": quellen,
            "anzahl_quellen": len(quellen),
            "erste": mitglieder[0]["datum"],
            "letzte": mitglieder[-1]["datum"],
            "laender": [f.split(":", 1)[1] for f in im_titel if f.startswith("land:")][:4],
            "akteure": [erkenner.name(f) for f in im_titel if f.startswith(("org:", "person:"))][:4],
            "themen": [t for t, _ in themen.most_common(3)],
            "signale": [f.split(":", 1)[1] for f in im_titel if f.startswith("signal:")][:3],
            "eskalation": round(mean(a["eskalation"] for a in mitglieder), 2),
        })
    storys.sort(key=lambda s: (s["anzahl_quellen"], len(s["artikel"]), s["letzte"]), reverse=True)
    return storys


# ---------- Trends ----------

def _vergleich(aktuell: dict[str, dict], frueher: dict[str, dict] | None) -> list[dict]:
    zeilen = []
    for schluessel, werte in aktuell.items():
        alt = (frueher or {}).get(schluessel, {}).get("artikel", 0)
        zeilen.append({
            "schluessel": schluessel, **werte,
            "vorher": alt if frueher is not None else None,
            "veraenderung": round((werte["artikel"] - alt) / alt * 100) if frueher is not None and alt else None,
        })
    zeilen.sort(key=lambda z: (z["artikel"], z.get("im_titel", 0)), reverse=True)
    return zeilen


def trends(db, erkenner: Erkenner, stunden: float) -> dict:
    jetzt = datetime.now(timezone.utc).replace(microsecond=0)
    von = jetzt - timedelta(hours=stunden)
    vorher = von - timedelta(hours=stunden)
    # Vergleich mit dem Zeitraum davor nur, wenn das Archiv ihn schon komplett beobachtet hat
    start = db.archiv_start()
    vergleich = bool(start) and start <= vorher.isoformat()
    aktuell = db.zaehle(von.isoformat(), jetzt.isoformat())
    frueher = db.zaehle(vorher.isoformat(), von.isoformat()) if vergleich else None

    artikel = db.artikel(seit=von.isoformat(), nur_politisch=True)
    labels = Counter(eskalation_label(a["eskalation"]) for a in artikel)
    entitaeten = _vergleich(aktuell["entitaeten"], frueher and frueher["entitaeten"])
    for z in entitaeten:
        z["name"] = erkenner.name(z["schluessel"])
    return {
        "stunden": stunden,
        "von": von.isoformat(),
        "bis": jetzt.isoformat(),
        "vergleich_ab": None if vergleich or not start else
        (datetime.fromisoformat(start) + 2 * timedelta(hours=stunden)).isoformat(),
        "lage": {
            "anzahl": len(artikel),
            "eskalation": round(mean(a["eskalation"] for a in artikel), 3) if artikel else 0.0,
            "eskalierend": labels["eskalierend"], "entspannend": labels["entspannend"],
            "neutral": labels["neutral"],
            "quellen": Counter(a["quelle"] for a in artikel),
        },
        "laender": [z for z in entitaeten if z["schluessel"].startswith("land:")],
        "akteure": [z for z in entitaeten if not z["schluessel"].startswith("land:")],
        "themen": _vergleich(aktuell["themen"], frueher and frueher["themen"]),
        "signale": _vergleich(aktuell["signale"], frueher and frueher["signale"]),
        "storys": gruppiere_storys(artikel, erkenner) if artikel else [],
        "artikel": artikel,
    }
