"""
Export – die Schnittstelle für andere Programme (z. B. später ein Polymarket-Bot).

- Artikel:  JSON, JSONL (eine Zeile pro Artikel – gut zum Streamen) oder CSV (für Excel)
- Signale:  ein JSON-Dokument mit Lage, Top-Storys und den Polymarket-Märkten samt passenden News.
            Das Format ist versioniert ("schema"), damit ein späteres Programm sich darauf verlassen kann.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from . import analyse, polymarket
from .datenbank import Datenbank

SCHEMA_SIGNALE = "geonews.signale/1"
CSV_FELDER = ["id", "datum", "quelle", "sprache", "region", "titel", "link", "laender", "akteure", "themen",
              "signale", "eskalation", "politisch", "herkunft", "zusammenfassung"]


def _liste(text: str) -> list[str]:
    return [t for t in (text or "").split(", ") if t]


def artikel_datensatz(a: dict, mit_volltext: bool = False) -> dict:
    d = {
        "id": a["id"], "datum": a["datum"], "quelle": a["quelle"], "sprache": a["sprache"],
        "region": a["region"], "titel": a["titel"], "link": a["link"],
        "laender": _liste(a["laender"]), "akteure": _liste(a["akteure"]), "themen": _liste(a["themen"]),
        "signale": _liste(a["signale"]), "eskalation": a["eskalation"], "politisch": bool(a["politisch"]),
        "herkunft": a["herkunft"], "zusammenfassung": a["zusammenfassung"],
    }
    if mit_volltext:
        d["volltext"] = a.get("volltext", "")
    return d


def exportiere_artikel(zeilen: list[dict], datei: Path, format: str, mit_volltext: bool = False) -> int:
    datei.parent.mkdir(parents=True, exist_ok=True)
    daten = [artikel_datensatz(a, mit_volltext) for a in zeilen]
    if format == "json":
        datei.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")
    elif format == "jsonl":
        with datei.open("w", encoding="utf-8") as f:
            for d in daten:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
    else:
        felder = CSV_FELDER + (["volltext"] if mit_volltext else [])
        with datei.open("w", encoding="utf-8-sig", newline="") as f:   # -sig: Excel erkennt UTF-8
            w = csv.DictWriter(f, fieldnames=felder, delimiter=";")
            w.writeheader()
            for d in daten:
                w.writerow({k: ", ".join(v) if isinstance(v, list) else v for k, v in d.items()})
    return len(daten)


def signale(db: Datenbank, erkenner: analyse.Erkenner, stunden: float = 24, max_storys: int = 40,
            max_maerkte: int = 100) -> dict:
    """Verdichtete Lage für ein nachgelagertes Programm: Was passiert gerade, und welche Märkte betrifft es?"""
    t = analyse.trends(db, erkenner, stunden)
    storys = [{
        "id": s["id"], "titel": s["titel"], "link": s["link"], "erste": s["erste"], "letzte": s["letzte"],
        "anzahl_quellen": s["anzahl_quellen"], "quellen": s["quellen"], "laender": s["laender"],
        "akteure": s["akteure"], "themen": s["themen"], "signale": s["signale"], "eskalation": s["eskalation"],
        "artikel": [{"id": a["id"], "titel": a["titel"], "quelle": a["quelle"], "datum": a["datum"],
                     "link": a["link"]} for a in s["artikel"]],
    } for s in t["storys"][:max_storys]]

    maerkte = []
    for m in polymarket.nachrichtenlage(db)[:max_maerkte]:
        maerkte.append({
            "id": m["id"], "frage": m["frage"], "event": m["event_titel"], "url": m["url"],
            "ergebnisse": m["ergebnisse"], "preise": m["preise"], "preis_ja": m["preis_ja"],
            "aenderung_24h": m["aenderung_24h"], "volumen_24h": m["volumen_24h"], "ende": m["ende"],
            "nachrichten": {"artikel": m["artikel"], "quellen": m["quellen"], "letzte_24h": m["letzte_24h"],
                            "neueste": m["neueste"], "eskalation": round(m["eskalation"] or 0, 2)},
            "artikel": [{"id": a["id"], "titel": a["titel"], "quelle": a["quelle"], "datum": a["datum"],
                         "link": a["link"], "punkte": a["punkte"], "gemeinsam": _liste(a["gemeinsam"])}
                        for a in db.treffer(m["id"], limit=10)],
        })

    def kompakt(zeilen: list[dict], anzahl: int = 25) -> list[dict]:
        return [{k: v for k, v in z.items() if k in ("schluessel", "name", "artikel", "im_titel", "vorher",
                                                     "veraenderung", "eskalation")} for z in zeilen[:anzahl]]

    return {
        "schema": SCHEMA_SIGNALE,
        "erstellt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "zeitraum": {"von": t["von"], "bis": t["bis"], "stunden": stunden},
        "lage": {k: v for k, v in t["lage"].items() if k != "quellen"},
        "laender": kompakt(t["laender"]),
        "akteure": kompakt(t["akteure"]),
        "themen": kompakt(t["themen"]),
        "signale": kompakt(t["signale"]),
        "storys": storys,
        "maerkte": maerkte,
        "maerkte_stand": db.meta("maerkte_stand"),
        "abgleich_stand": db.meta("abgleich_stand"),
    }


def exportiere_signale(daten: dict, datei: Path) -> None:
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")
