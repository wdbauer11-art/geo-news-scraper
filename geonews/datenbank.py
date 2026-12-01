"""SQLite-Archiv: Artikel (mit Volltextsuche), Analyse-Ergebnisse, Polymarket-Märkte und Treffer."""

from __future__ import annotations

import json
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config
from .quellen import Kandidat, kuerze

SCHEMA = """
CREATE TABLE IF NOT EXISTS artikel (
    id                INTEGER PRIMARY KEY,
    link              TEXT NOT NULL UNIQUE,
    quelle            TEXT NOT NULL,
    sprache           TEXT NOT NULL DEFAULT 'en',
    region            TEXT NOT NULL DEFAULT '',
    titel             TEXT NOT NULL DEFAULT '',
    datum             TEXT NOT NULL,
    autor             TEXT NOT NULL DEFAULT '',
    zusammenfassung   TEXT NOT NULL DEFAULT '',
    volltext          TEXT NOT NULL DEFAULT '',
    volltext_status   TEXT NOT NULL DEFAULT 'ausstehend',  -- seite | feed | ausstehend | ohne
    volltext_versuche INTEGER NOT NULL DEFAULT 0,
    tags              TEXT NOT NULL DEFAULT '',
    herkunft          TEXT NOT NULL DEFAULT 'feed',        -- feed | gdelt
    gefunden_am       TEXT NOT NULL,
    analysiert        INTEGER NOT NULL DEFAULT 0,
    politisch         INTEGER NOT NULL DEFAULT 1,          -- 0 = Sport, Kultur, ... aus allgemeinen Feeds
    laender           TEXT NOT NULL DEFAULT '',            -- "US, IR"
    akteure           TEXT NOT NULL DEFAULT '',            -- "Donald Trump, NATO"
    themen            TEXT NOT NULL DEFAULT '',            -- "konflikt, diplomatie"
    signale           TEXT NOT NULL DEFAULT '',            -- "waffenruhe, angriff"
    eskalation        REAL NOT NULL DEFAULT 0              -- -1 (Entspannung) … +1 (Zuspitzung)
);
CREATE INDEX IF NOT EXISTS idx_artikel_datum   ON artikel(datum);
CREATE INDEX IF NOT EXISTS idx_artikel_quelle  ON artikel(quelle, datum);
CREATE INDEX IF NOT EXISTS idx_artikel_status  ON artikel(volltext_status);
CREATE INDEX IF NOT EXISTS idx_artikel_analyse ON artikel(analysiert);

CREATE TABLE IF NOT EXISTS artikel_entitaeten (
    artikel_id INTEGER NOT NULL REFERENCES artikel(id) ON DELETE CASCADE,
    schluessel TEXT NOT NULL,              -- land:US | org:NATO | person:trump
    im_titel   INTEGER NOT NULL,
    anzahl     INTEGER NOT NULL,
    relevant   INTEGER NOT NULL,           -- im Titel oder mehrfach erwähnt
    PRIMARY KEY (artikel_id, schluessel)
);
CREATE INDEX IF NOT EXISTS idx_entitaeten ON artikel_entitaeten(schluessel, relevant);

CREATE TABLE IF NOT EXISTS artikel_themen (
    artikel_id INTEGER NOT NULL REFERENCES artikel(id) ON DELETE CASCADE,
    thema      TEXT NOT NULL,
    punkte     INTEGER NOT NULL,
    PRIMARY KEY (artikel_id, thema)
);
CREATE INDEX IF NOT EXISTS idx_themen ON artikel_themen(thema);

CREATE TABLE IF NOT EXISTS artikel_signale (
    artikel_id INTEGER NOT NULL REFERENCES artikel(id) ON DELETE CASCADE,
    signal     TEXT NOT NULL,
    im_titel   INTEGER NOT NULL,
    anzahl     INTEGER NOT NULL,
    relevant   INTEGER NOT NULL,
    PRIMARY KEY (artikel_id, signal)
);
CREATE INDEX IF NOT EXISTS idx_signale ON artikel_signale(signal, relevant);

CREATE TABLE IF NOT EXISTS maerkte (
    id            TEXT PRIMARY KEY,         -- Polymarket-Markt-ID
    frage         TEXT NOT NULL,
    slug          TEXT NOT NULL DEFAULT '',
    event_titel   TEXT NOT NULL DEFAULT '',
    event_slug    TEXT NOT NULL DEFAULT '',
    ergebnisse    TEXT NOT NULL DEFAULT '[]',   -- JSON: ["Yes", "No"]
    preise        TEXT NOT NULL DEFAULT '[]',   -- JSON: [0.42, 0.58]  (= Wahrscheinlichkeiten)
    preis_ja      REAL,
    aenderung_24h REAL,
    volumen       REAL NOT NULL DEFAULT 0,
    volumen_24h   REAL NOT NULL DEFAULT 0,
    liquiditaet   REAL NOT NULL DEFAULT 0,
    ende          TEXT,
    beschreibung  TEXT NOT NULL DEFAULT '',
    kategorien    TEXT NOT NULL DEFAULT '',
    offen         INTEGER NOT NULL DEFAULT 1,
    aktualisiert  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS markt_treffer (
    markt_id   TEXT NOT NULL REFERENCES maerkte(id) ON DELETE CASCADE,
    artikel_id INTEGER NOT NULL REFERENCES artikel(id) ON DELETE CASCADE,
    punkte     REAL NOT NULL,
    gemeinsam  TEXT NOT NULL,                 -- gemeinsame Merkmale, z. B. "land:IR, signal:blockade"
    PRIMARY KEY (markt_id, artikel_id)
);
CREATE INDEX IF NOT EXISTS idx_treffer_artikel ON markt_treffer(artikel_id);

CREATE TABLE IF NOT EXISTS meta (schluessel TEXT PRIMARY KEY, wert TEXT);
CREATE TABLE IF NOT EXISTS http_cache (url TEXT PRIMARY KEY, etag TEXT, last_modified TEXT);
CREATE TABLE IF NOT EXISTS domain_pausen (domain TEXT PRIMARY KEY, bis REAL NOT NULL);
CREATE TABLE IF NOT EXISTS quellen_status (
    name TEXT PRIMARY KEY, letzter_abruf TEXT, status TEXT, gefunden INTEGER, neu INTEGER
);

CREATE VIRTUAL TABLE IF NOT EXISTS artikel_fts USING fts5(
    titel, zusammenfassung, volltext,
    content='artikel', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS artikel_ai AFTER INSERT ON artikel BEGIN
    INSERT INTO artikel_fts(rowid, titel, zusammenfassung, volltext)
    VALUES (new.id, new.titel, new.zusammenfassung, new.volltext);
END;
CREATE TRIGGER IF NOT EXISTS artikel_ad AFTER DELETE ON artikel BEGIN
    INSERT INTO artikel_fts(artikel_fts, rowid, titel, zusammenfassung, volltext)
    VALUES ('delete', old.id, old.titel, old.zusammenfassung, old.volltext);
END;
CREATE TRIGGER IF NOT EXISTS artikel_au AFTER UPDATE OF titel, zusammenfassung, volltext ON artikel BEGIN
    INSERT INTO artikel_fts(artikel_fts, rowid, titel, zusammenfassung, volltext)
    VALUES ('delete', old.id, old.titel, old.zusammenfassung, old.volltext);
    INSERT INTO artikel_fts(rowid, titel, zusammenfassung, volltext)
    VALUES (new.id, new.titel, new.zusammenfassung, new.volltext);
END;
"""

SPALTEN = ("a.id, a.link, a.quelle, a.sprache, a.region, a.titel, a.datum, a.autor, a.zusammenfassung, "
           "a.volltext_status, a.herkunft, a.politisch, a.laender, a.akteure, a.themen, a.signale, a.eskalation")


def jetzt_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def seit_iso(stunden: float | None) -> str | None:
    if not stunden:
        return None
    zeit = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=stunden)
    return zeit.isoformat()


def fts_ausdruck(woerter: list[str]) -> str:
    """Normale Suchwörter -> sichere FTS5-Abfrage. Profi-Syntax (AND/OR/NOT/"..."/*) wird durchgereicht."""
    roh = " ".join(woerter).strip()
    if re.search(r'["*()]|\b(AND|OR|NOT|NEAR)\b', roh):
        return roh
    return " ".join('"' + w.replace('"', '""') + '"' for w in re.findall(r"[\w\-.]+", roh))


def _relevant_sortiert(werte: dict[str, dict]) -> list[str]:
    """Relevante Treffer, die im Titel zuerst, dann nach Häufigkeit."""
    return [s for s, w in sorted(werte.items(), key=lambda kv: (not kv[1]["titel"], -kv[1]["anzahl"]))
            if w["relevant"]]


class Datenbank:
    def __init__(self, pfad: Path = config.DB_DATEI):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(pfad)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript(SCHEMA)
        self.pfad = pfad

    def schliessen(self) -> None:
        self.con.close()

    def commit(self) -> None:
        self.con.commit()

    # ---------- Einfügen ----------

    def bekannte_links(self) -> set[str]:
        return {r[0] for r in self.con.execute("SELECT link FROM artikel")}

    def neue_einfuegen(self, kandidaten: list[Kandidat]) -> list[int]:
        jetzt = jetzt_iso()
        volltext_grenze = seit_iso(config.VOLLTEXT_MAX_ALTER_TAGE * 24)
        ids = []
        with self.con:
            for k in kandidaten:
                if len(k.feed_text) >= config.MIN_FEED_VOLLTEXT:
                    status = "feed"
                elif k.seiten_laden and (k.datum or jetzt) >= volltext_grenze:
                    status = "ausstehend"
                else:
                    status = "ohne" if not k.feed_text else "feed"
                zeilen = self.con.execute(
                    """INSERT INTO artikel (link, quelle, sprache, region, titel, datum, autor, zusammenfassung,
                                            volltext, volltext_status, tags, herkunft, gefunden_am)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(link) DO NOTHING RETURNING id""",
                    (k.link, k.quelle, k.sprache, k.region, k.titel, k.datum or jetzt, k.autor,
                     k.zusammenfassung, k.feed_text, status, ", ".join(k.tags[:12]), k.herkunft, jetzt),
                ).fetchall()
                if zeilen:
                    ids.append(zeilen[0][0])
        return ids

    # ---------- Volltext ----------

    def ausstehende(self, limit: int, ids: list[int] | None = None) -> list[sqlite3.Row]:
        grenze = seit_iso(config.VOLLTEXT_MAX_ALTER_TAGE * 24)
        with self.con:   # für ältere Artikel lohnt sich das Laden nicht mehr -> beim Feed-Text bleiben
            self.con.execute("""UPDATE artikel SET volltext_status = CASE WHEN volltext != '' THEN 'feed'
                                ELSE 'ohne' END WHERE volltext_status = 'ausstehend' AND datum < ?""", (grenze,))
        sql = "SELECT id, link FROM artikel WHERE volltext_status = 'ausstehend'"
        par: list = []
        if ids is not None:
            if not ids:
                return []
            sql += f" AND id IN ({','.join('?' * len(ids))})"
            par += ids
        sql += " ORDER BY datum DESC LIMIT ?"
        return self.con.execute(sql, [*par, limit]).fetchall()

    def volltext_ergebnis(self, artikel_id: int, grund: str, daten: dict | None) -> str:
        """Speichert das Ergebnis eines Volltext-Abrufs. Gibt den neuen Status zurück."""
        row = self.con.execute(
            "SELECT titel, autor, zusammenfassung, volltext, volltext_versuche, tags FROM artikel WHERE id=?",
            (artikel_id,)).fetchone()
        if row is None:
            return "fehler"

        if grund == "ok" and daten and len(daten["text"]) >= 200:
            if len(daten["text"]) > len(row["volltext"]):
                text, status = daten["text"], "seite"
            else:
                text, status = row["volltext"], "feed"
            tags = row["tags"] or ", ".join(daten["tags"][:12])
            self.con.execute(
                """UPDATE artikel SET volltext=?, volltext_status=?, titel=?, autor=?, tags=?,
                          zusammenfassung=?, analysiert=0 WHERE id=?""",
                (text, status, row["titel"] or daten["titel"], row["autor"] or daten["autor"], tags,
                 row["zusammenfassung"] or kuerze(text), artikel_id))
            return status

        if grund in ("pausiert", "http_429", "http_503"):   # später noch einmal versuchen
            return "ausstehend"
        endgueltig = grund in ("ok", "leer", "robots", "gesperrt", "http_401", "http_403",
                               "http_404", "http_410", "http_451")
        versuche = row["volltext_versuche"] + 1
        if endgueltig or versuche >= config.MAX_VOLLTEXT_VERSUCHE:
            status = "feed" if row["volltext"] else "ohne"
            self.con.execute("UPDATE artikel SET volltext_status=?, volltext_versuche=? WHERE id=?",
                             (status, versuche, artikel_id))
            return status
        self.con.execute("UPDATE artikel SET volltext_versuche=? WHERE id=?", (versuche, artikel_id))
        return "fehler"

    # ---------- Analyse ----------

    def zu_analysieren(self) -> list[sqlite3.Row]:
        return self.con.execute(
            "SELECT id, titel, sprache, zusammenfassung, volltext FROM artikel WHERE analysiert = 0").fetchall()

    def alle_neu_analysieren(self) -> None:
        with self.con:
            self.con.execute("UPDATE artikel SET analysiert = 0")

    def speichere_analyse(self, artikel_id: int, analyse, erkenner) -> None:
        """Speichert das Ergebnis von analyse.Erkenner.analysiere (Aufruf innerhalb einer Transaktion)."""
        ent, sig = analyse.entitaeten, analyse.signale
        for tabelle in ("artikel_entitaeten", "artikel_themen", "artikel_signale"):
            self.con.execute(f"DELETE FROM {tabelle} WHERE artikel_id=?", (artikel_id,))
        self.con.executemany("INSERT INTO artikel_entitaeten VALUES (?, ?, ?, ?, ?)",
                             [(artikel_id, s, int(w["titel"]), w["anzahl"], int(w["relevant"]))
                              for s, w in ent.items()])
        self.con.executemany("INSERT INTO artikel_themen VALUES (?, ?, ?)",
                             [(artikel_id, t, p) for t, p in analyse.themen.items()])
        self.con.executemany("INSERT INTO artikel_signale VALUES (?, ?, ?, ?, ?)",
                             [(artikel_id, s, int(w["titel"]), w["anzahl"], int(w["relevant"]))
                              for s, w in sig.items()])
        relevant = _relevant_sortiert(ent)
        laender = [s.split(":", 1)[1] for s in relevant if s.startswith("land:")]
        akteure = [erkenner.name(s) for s in relevant if not s.startswith("land:")]
        self.con.execute(
            """UPDATE artikel SET laender=?, akteure=?, themen=?, signale=?, eskalation=?, politisch=?,
                      analysiert=1 WHERE id=?""",
            (", ".join(laender[:6]), ", ".join(akteure[:6]), ", ".join(list(analyse.themen)[:3]),
             ", ".join(_relevant_sortiert(sig)[:4]), analyse.eskalation, int(analyse.politisch), artikel_id))

    # ---------- Abfragen ----------

    @staticmethod
    def _filter(seit=None, bis=None, entitaet=None, thema=None, signal=None, quelle=None, ids=None,
                nur_politisch=False, eskalation=None):
        bed, par = (["a.politisch = 1"] if nur_politisch else []), []
        if seit:
            bed.append("a.datum >= ?")
            par.append(seit)
        if bis:
            bed.append("a.datum < ?")
            par.append(bis)
        for s in entitaet or []:
            bed.append("a.id IN (SELECT artikel_id FROM artikel_entitaeten WHERE schluessel = ? AND relevant = 1)")
            par.append(s)
        if thema:
            bed.append("a.id IN (SELECT artikel_id FROM artikel_themen WHERE thema = ?)")
            par.append(thema)
        if signal:
            bed.append("a.id IN (SELECT artikel_id FROM artikel_signale WHERE signal = ? AND relevant = 1)")
            par.append(signal)
        if quelle:
            bed.append(f"LOWER(a.quelle) IN ({','.join('?' * len(quelle))})")
            par += [q.lower() for q in quelle]
        if eskalation == "eskalierend":
            bed.append("a.eskalation >= ?")
            par.append(config.ESKALATION_SCHWELLE)
        elif eskalation == "entspannend":
            bed.append("a.eskalation <= ?")
            par.append(-config.ESKALATION_SCHWELLE)
        if ids is not None:
            bed.append(f"a.id IN ({','.join('?' * len(ids)) or 'NULL'})")
            par += list(ids)
        return bed, par

    def artikel(self, *, seit=None, bis=None, entitaet=None, thema=None, signal=None, quelle=None, ids=None,
                nur_politisch=False, eskalation=None, limit=None, mit_volltext=False) -> list[dict]:
        bed, par = self._filter(seit, bis, entitaet, thema, signal, quelle, ids, nur_politisch, eskalation)
        sql = f"SELECT {SPALTEN}{', a.volltext' if mit_volltext else ''} FROM artikel a"
        if bed:
            sql += " WHERE " + " AND ".join(bed)
        sql += " ORDER BY a.datum DESC"
        if limit:
            sql += " LIMIT ?"
            par.append(limit)
        return [dict(r) for r in self.con.execute(sql, par)]

    def suche(self, woerter: list[str], *, seit=None, entitaet=None, thema=None, signal=None, quelle=None,
              limit=20, neueste_zuerst=False) -> list[dict]:
        bed, par = self._filter(seit, None, entitaet, thema, signal, quelle)
        sql = (f"SELECT {SPALTEN}, "
               "COALESCE(NULLIF(snippet(artikel_fts, 2, '[[', ']]', ' … ', 16), ''), "
               "snippet(artikel_fts, 1, '[[', ']]', ' … ', 16)) AS ausschnitt, "
               "bm25(artikel_fts, 10.0, 4.0, 1.0) AS rang "
               "FROM artikel_fts JOIN artikel a ON a.id = artikel_fts.rowid WHERE artikel_fts MATCH ?")
        if bed:
            sql += " AND " + " AND ".join(bed)
        sql += " ORDER BY " + ("a.datum DESC" if neueste_zuerst else "rang") + " LIMIT ?"
        ausdruck = fts_ausdruck(woerter)
        try:
            zeilen = self.con.execute(sql, [ausdruck, *par, limit]).fetchall()
        except sqlite3.OperationalError:   # ungültige Profi-Syntax -> als normale Wörter suchen
            ausdruck = " ".join('"' + w.replace('"', "") + '"' for w in " ".join(woerter).split())
            zeilen = self.con.execute(sql, [ausdruck, *par, limit]).fetchall()
        return [dict(r) for r in zeilen]

    def hole(self, artikel_id: int) -> dict | None:
        row = self.con.execute("SELECT * FROM artikel WHERE id=?", (artikel_id,)).fetchone()
        return dict(row) if row else None

    def details(self, artikel_id: int) -> dict:
        """Alle Analyse-Details eines Artikels (für 'lesen' und den Export)."""
        return {
            "entitaeten": [dict(r) for r in self.con.execute(
                "SELECT schluessel, im_titel, anzahl, relevant FROM artikel_entitaeten WHERE artikel_id=? "
                "ORDER BY relevant DESC, im_titel DESC, anzahl DESC", (artikel_id,))],
            "themen": [dict(r) for r in self.con.execute(
                "SELECT thema, punkte FROM artikel_themen WHERE artikel_id=? ORDER BY punkte DESC", (artikel_id,))],
            "signale": [dict(r) for r in self.con.execute(
                "SELECT signal, im_titel, anzahl, relevant FROM artikel_signale WHERE artikel_id=? "
                "ORDER BY relevant DESC, im_titel DESC, anzahl DESC", (artikel_id,))],
            "maerkte": [dict(r) for r in self.con.execute(
                """SELECT m.id, m.frage, m.preis_ja, m.event_slug, t.punkte FROM markt_treffer t
                   JOIN maerkte m ON m.id = t.markt_id WHERE t.artikel_id=? AND m.offen = 1
                   ORDER BY t.punkte DESC LIMIT 5""", (artikel_id,))],
        }

    def zaehle(self, von: str, bis: str) -> dict[str, dict]:
        """Wie oft kamen Länder/Akteure, Themen und Signale im Zeitraum vor? (nur politische Artikel)"""
        par = (von, bis)
        zeitraum = "a.datum >= ? AND a.datum < ? AND a.politisch = 1"
        entitaeten = {r["schluessel"]: dict(r) for r in self.con.execute(
            f"""SELECT e.schluessel, COUNT(*) AS artikel, SUM(e.im_titel) AS im_titel,
                       ROUND(AVG(a.eskalation), 3) AS eskalation
                FROM artikel_entitaeten e JOIN artikel a ON a.id = e.artikel_id
                WHERE {zeitraum} AND e.relevant = 1 GROUP BY e.schluessel""", par)}
        themen = {r["thema"]: {"artikel": r["artikel"]} for r in self.con.execute(
            f"""SELECT t.thema, COUNT(*) AS artikel FROM artikel_themen t JOIN artikel a ON a.id = t.artikel_id
                WHERE {zeitraum} GROUP BY t.thema""", par)}
        signale = {r["signal"]: dict(r) for r in self.con.execute(
            f"""SELECT s.signal, COUNT(*) AS artikel, SUM(s.im_titel) AS im_titel
                FROM artikel_signale s JOIN artikel a ON a.id = s.artikel_id
                WHERE {zeitraum} AND s.relevant = 1 GROUP BY s.signal""", par)}
        for werte in (*entitaeten.values(), *signale.values()):
            werte.pop("schluessel", None)
            werte.pop("signal", None)
        return {"entitaeten": entitaeten, "themen": themen, "signale": signale}

    def archiv_start(self) -> str | None:
        """Seit wann sammelt der Scraper? (für faire Vergleiche mit früheren Zeiträumen)"""
        return self.con.execute("SELECT MIN(gefunden_am) FROM artikel WHERE herkunft = 'feed'").fetchone()[0]

    def statistik(self) -> dict:
        gesamt = self.con.execute(
            """SELECT COUNT(*) AS artikel, COUNT(DISTINCT quelle) AS quellen, SUM(politisch) AS politisch,
                      MIN(datum) AS aelteste, MAX(datum) AS neueste,
                      SUM(volltext_status = 'seite') AS seite, SUM(volltext_status = 'feed') AS feed,
                      SUM(volltext_status = 'ausstehend') AS ausstehend, SUM(volltext_status = 'ohne') AS ohne
               FROM artikel""").fetchone()
        pro_quelle = self.con.execute(
            """SELECT quelle, COUNT(*) AS artikel, SUM(datum >= ?) AS letzte_24h, SUM(politisch) AS politisch,
                      SUM(volltext_status IN ('seite', 'feed')) AS mit_volltext, MAX(datum) AS neueste
               FROM artikel WHERE herkunft = 'feed' GROUP BY quelle ORDER BY artikel DESC""",
            (seit_iso(24),)).fetchall()
        gdelt = self.con.execute("SELECT COUNT(*) FROM artikel WHERE herkunft = 'gdelt'").fetchone()[0]
        maerkte = self.con.execute("SELECT COUNT(*) FROM maerkte WHERE offen = 1").fetchone()[0]
        return {"gesamt": dict(gesamt), "pro_quelle": [dict(r) for r in pro_quelle], "gdelt": gdelt,
                "maerkte": maerkte, "maerkte_stand": self.meta("maerkte_stand")}

    # ---------- Polymarket ----------

    def speichere_maerkte(self, maerkte: list[dict]) -> None:
        jetzt = jetzt_iso()
        with self.con:
            self.con.execute("UPDATE maerkte SET offen = 0")
            self.con.executemany(
                """INSERT INTO maerkte (id, frage, slug, event_titel, event_slug, ergebnisse, preise, preis_ja,
                                        aenderung_24h, volumen, volumen_24h, liquiditaet, ende, beschreibung,
                                        kategorien, offen, aktualisiert)
                   VALUES (:id, :frage, :slug, :event_titel, :event_slug, :ergebnisse, :preise, :preis_ja,
                           :aenderung_24h, :volumen, :volumen_24h, :liquiditaet, :ende, :beschreibung,
                           :kategorien, 1, :aktualisiert)
                   ON CONFLICT(id) DO UPDATE SET
                       frage=excluded.frage, slug=excluded.slug, event_titel=excluded.event_titel,
                       event_slug=excluded.event_slug, ergebnisse=excluded.ergebnisse, preise=excluded.preise,
                       preis_ja=excluded.preis_ja, aenderung_24h=excluded.aenderung_24h,
                       volumen=excluded.volumen, volumen_24h=excluded.volumen_24h,
                       liquiditaet=excluded.liquiditaet, ende=excluded.ende, beschreibung=excluded.beschreibung,
                       kategorien=excluded.kategorien, offen=1, aktualisiert=excluded.aktualisiert""",
                [{**m, "ergebnisse": json.dumps(m["ergebnisse"], ensure_ascii=False),
                  "preise": json.dumps(m["preise"]), "kategorien": ", ".join(m["kategorien"]),
                  "aktualisiert": jetzt} for m in maerkte])
            self.setze_meta("maerkte_stand", jetzt)

    def maerkte(self, *, nur_offen: bool = True) -> list[dict]:
        sql = "SELECT * FROM maerkte" + (" WHERE offen = 1" if nur_offen else "") + " ORDER BY volumen_24h DESC"
        ergebnis = []
        for r in self.con.execute(sql):
            m = dict(r)
            m["ergebnisse"] = json.loads(m["ergebnisse"])
            m["preise"] = json.loads(m["preise"])
            ergebnis.append(m)
        return ergebnis

    def speichere_treffer(self, treffer: dict[str, list[tuple[int, float, list[str]]]]) -> None:
        with self.con:
            self.con.execute("DELETE FROM markt_treffer")
            self.con.executemany("INSERT INTO markt_treffer VALUES (?, ?, ?, ?)",
                                 [(markt_id, artikel_id, punkte, ", ".join(gemeinsam))
                                  for markt_id, liste in treffer.items()
                                  for artikel_id, punkte, gemeinsam in liste])
            self.setze_meta("abgleich_stand", jetzt_iso())

    def treffer(self, markt_id: str, limit: int | None = None, beste_seit: str | None = None) -> list[dict]:
        """Passende Artikel eines Marktes: neueste zuerst – oder mit beste_seit die am besten passenden
        (Artikel ab diesem Zeitpunkt bevorzugt)."""
        sortierung = "(a.datum >= ?) DESC, t.punkte DESC, a.datum DESC" if beste_seit else "a.datum DESC"
        sql = (f"SELECT {SPALTEN}, t.punkte, t.gemeinsam FROM markt_treffer t JOIN artikel a ON a.id = t.artikel_id "
               f"WHERE t.markt_id = ? ORDER BY {sortierung}")
        par: list = [markt_id] + ([beste_seit] if beste_seit else [])
        if limit:
            sql += " LIMIT ?"
            par.append(limit)
        return [dict(r) for r in self.con.execute(sql, par)]

    # ---------- Meta, Client & Quellen ----------

    def meta(self, schluessel: str) -> str | None:
        r = self.con.execute("SELECT wert FROM meta WHERE schluessel=?", (schluessel,)).fetchone()
        return r[0] if r else None

    def setze_meta(self, schluessel: str, wert: str) -> None:
        self.con.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (schluessel, wert))

    def lade_client_zustand(self) -> tuple[dict[str, float], dict[str, tuple]]:
        pausen = {r["domain"]: r["bis"] for r in self.con.execute("SELECT domain, bis FROM domain_pausen")}
        cache = {r["url"]: (r["etag"], r["last_modified"])
                 for r in self.con.execute("SELECT url, etag, last_modified FROM http_cache")}
        return pausen, cache

    def speichere_client_zustand(self, client) -> None:
        with self.con:
            self.con.execute("DELETE FROM domain_pausen")
            self.con.executemany("INSERT INTO domain_pausen VALUES (?, ?)",
                                 [(d, bis) for d, bis in client.pausen.items() if bis > time.time()])
            self.con.executemany("INSERT OR REPLACE INTO http_cache VALUES (?, ?, ?)",
                                 [(url, e, lm) for url, (e, lm) in client.http_cache.items()])

    def speichere_quellen_status(self, eintraege: list[tuple[str, str, int, int]]) -> None:
        jetzt = jetzt_iso()
        with self.con:
            self.con.executemany("INSERT OR REPLACE INTO quellen_status VALUES (?, ?, ?, ?, ?)",
                                 [(name, jetzt, status, gef, neu) for name, status, gef, neu in eintraege])

    def quellen_status(self) -> dict[str, dict]:
        return {r["name"]: dict(r) for r in self.con.execute("SELECT * FROM quellen_status")}

    def pausen(self) -> list[dict]:
        return [dict(r) for r in self.con.execute(
            "SELECT domain, bis FROM domain_pausen WHERE bis > ? ORDER BY bis", (time.time(),))]
