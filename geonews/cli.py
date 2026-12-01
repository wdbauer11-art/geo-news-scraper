"""Kommandozeile des Politik-/Geopolitik-News-Scrapers."""

from __future__ import annotations

import argparse
import re
import sys
import time
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich.text import Text

from . import analyse, config, export, lexikon, polymarket
from .datenbank import Datenbank, seit_iso
from .netz import Client
from .sammler import Lauf, analysiere, sammle, tiefensuche

console = Console(highlight=False)

BEISPIELE = """
Beispiele:
  py geo_news.py                                  News sammeln (wie 'sammeln')
  py geo_news.py liste --land iran                neueste Artikel zum Iran
  py geo_news.py liste --signal waffenruhe        Meldungen über Waffenruhen
  py geo_news.py liste --akteur putin --stunden 72
  py geo_news.py suchen hormus blockade           Volltextsuche im Archiv
  py geo_news.py tiefensuche "Strait of Hormuz"   weltweit über GDELT suchen (auch Reuters, AP, ...)
  py geo_news.py lesen 123                        Artikel 123 komplett lesen
  py geo_news.py trends                           Lage: Länder, Akteure, Signale, Top-Storys
  py geo_news.py maerkte                          Polymarket-Märkte mit passenden News (nur lesen)
  py geo_news.py markt 12345                      ein Markt im Detail
  py geo_news.py export --inhalt signale          Lage + Märkte als JSON für andere Programme
  py geo_news.py beobachten --alarm putsch iran   alle 15 Min. sammeln, Alarm bei Treffern
  py geo_news.py status                           Archiv- und Quellenstatus
"""

_ERKENNER: analyse.Erkenner | None = None


def erkenner() -> analyse.Erkenner:
    global _ERKENNER
    if _ERKENNER is None:
        _ERKENNER = analyse.Erkenner()
    return _ERKENNER


# ---------- Darstellung ----------

def zeit(iso: str | None) -> str:
    try:
        dt = datetime.fromisoformat(iso).astimezone()
    except (TypeError, ValueError):
        return "--"
    return dt.strftime("%d.%m. %H:%M" if dt.year == datetime.now().year else "%d.%m.%y %H:%M")


def eskalation_text(wert: float | None) -> Text:
    wert = wert or 0.0
    label = analyse.eskalation_label(wert)
    if label == "eskalierend":
        return Text(f"▲ {wert:+.2f}", style="red")
    if label == "entspannend":
        return Text(f"▼ {wert:+.2f}", style="green")
    return Text(f"● {wert:+.2f}", style="dim")


def veraenderung(z: dict) -> Text:
    if z.get("vorher") is None:
        return Text("–", style="dim")
    if not z["vorher"]:
        return Text("neu", style="bold")
    v = z["veraenderung"]
    return Text(f"{v:+d} %", style="green" if v > 0 else "red" if v < 0 else "dim")


def prozent(wert: float | None) -> str:
    return "–" if wert is None else f"{wert * 100:.1f} %".replace(".", ",")


def prozentpunkte(wert: float | None) -> Text:
    if not wert:
        return Text("±0", style="dim")
    return Text(f"{wert * 100:+.1f} Pp".replace(".", ","), style="green" if wert > 0 else "red")


def dollar(wert: float | None) -> str:
    wert = wert or 0
    if wert >= 1e6:
        return f"${wert / 1e6:.1f} Mio".replace(".", ",")
    if wert >= 1e3:
        return f"${wert / 1e3:.0f} Tsd"
    return f"${wert:.0f}"


def markiere(ausschnitt: str) -> Text:
    text = Text(style="dim")
    for i, teil in enumerate(re.split(r"\[\[|\]\]", ausschnitt)):
        text.append(teil, style="bold yellow" if i % 2 else None)
    return text


def wer(a: dict) -> Text:
    t = Text(a["laender"], style="yellow")
    akteure = [x for x in a["akteure"].split(", ") if x][:2]
    if akteure:
        t.append((" · " if a["laender"] else "") + ", ".join(akteure), style="cyan")
    return t


def artikel_tabelle(zeilen: list[dict], titel: str | None = None, ausschnitte: bool = False,
                    punkte: bool = False) -> Table:
    t = Table(title=titel, title_justify="left", expand=True, show_lines=ausschnitte, title_style="bold")
    t.add_column("ID", justify="right", style="dim", no_wrap=True)
    t.add_column("Zeit", no_wrap=True)
    t.add_column("Quelle", style="cyan", no_wrap=True, max_width=16)
    t.add_column("Titel", ratio=1)
    t.add_column("Länder · Akteure", max_width=24)
    t.add_column("Signale", style="magenta", max_width=18)
    t.add_column("Passt" if punkte else "Eskal.", no_wrap=True, justify="right" if punkte else "left")
    for z in zeilen:
        titel_text = Text(z["titel"] or "(ohne Titel)")
        if ausschnitte and z.get("ausschnitt"):
            titel_text.append("\n")
            titel_text.append_text(markiere(z["ausschnitt"]))
        letzte = Text(f"{z['punkte'] * 100:.0f} %") if punkte else eskalation_text(z["eskalation"])
        t.add_row(str(z["id"]), zeit(z["datum"]), Text(z["quelle"]), titel_text, wer(z), Text(z["signale"]),
                  letzte)
    return t


def fortschritt() -> Progress:
    return Progress(SpinnerColumn(), TextColumn("{task.description}"), BarColumn(), MofNCompleteColumn(),
                    TimeElapsedColumn(), console=console, transient=True)


def zeige_lauf(lauf: Lauf, dauer: float, titel: str = "Quellen") -> None:
    t = Table(title=titel, title_justify="left", title_style="bold")
    t.add_column("Quelle", style="cyan")
    t.add_column("Status")
    t.add_column("gefunden", justify="right")
    t.add_column("neu", justify="right", style="green")
    for name, status, gefunden, neu in lauf.quellen:
        stil = "" if status.startswith(("ok", "unverändert")) else "yellow"
        t.add_row(name, Text(status, style=stil), str(gefunden), str(neu) if neu else "")
    console.print(t)

    v = lauf.volltext
    if v:
        teile = [f"[green]{v['seite']}[/] Artikelseiten geladen"]
        if v["feed"]:
            teile.append(f"{v['feed']}× reichte der Feed-Text")
        if v["ohne"]:
            teile.append(f"{v['ohne']} ohne Volltext (Paywall/blockiert)")
        if v["ausstehend"] + v["fehler"]:
            teile.append(f"{v['ausstehend'] + v['fehler']} beim nächsten Lauf")
        console.print("Volltexte: " + ", ".join(teile))
    a = lauf.anfragen
    extras = ", ".join(f"{k}: {n}" for k, n in sorted(a.items()) if k != "anfragen")
    console.print(f"[dim]{a['anfragen']} Anfragen in {dauer:.0f} s{(' · ' + extras) if extras else ''}[/]")
    console.print(f"[bold]{len(lauf.neue_ids)} neue Artikel[/] im Archiv gespeichert.\n")


# ---------- Hilfen ----------

def neuer_client(db: Datenbank, args) -> Client:
    pausen, cache = db.lade_client_zustand()
    return Client(pause=args.pause, pausen=pausen, http_cache=cache)


def waehle_quellen(namen: list[str] | None) -> list[config.Quelle]:
    if not namen:
        return config.QUELLEN
    gewuenscht = {n.lower() for n in namen}
    auswahl = [q for q in config.QUELLEN if q.name.lower() in gewuenscht]
    if not auswahl:
        console.print(f"[red]Unbekannte Quelle.[/] Verfügbar: {', '.join(q.name for q in config.QUELLEN)}")
        sys.exit(1)
    return auswahl


def _aus_tabelle(eingabe: str | None, tabelle: dict, art: str) -> str | None:
    """Thema/Signal per Schlüssel oder Anfang des Anzeigenamens finden ("krieg" -> "konflikt")."""
    if not eingabe:
        return None
    e = eingabe.lower().strip()
    sichtbar = {k: v for k, v in tabelle.items() if not k.startswith("_")}
    if e in sichtbar:
        return e
    for schluessel, (name, *_) in sichtbar.items():
        if name.lower().startswith(e) or schluessel.startswith(e):
            return schluessel
    console.print(f"[red]Unbekanntes {art} „{eingabe}“.[/] Möglich: {', '.join(sichtbar)}")
    sys.exit(1)


def filter_aus_args(args) -> dict:
    """--land/--akteur/--thema/--signal -> Filter für die Datenbank."""
    entitaeten = []
    for eingabe, art in ((getattr(args, "land", None), "Land"), (getattr(args, "akteur", None), "Akteur")):
        if not eingabe:
            continue
        schluessel = erkenner().schluessel_fuer(eingabe)
        if not schluessel:
            console.print(f"[red]{art} „{eingabe}“ unbekannt.[/] Länder/Akteure stehen in geonews/lexikon.py.")
            sys.exit(1)
        entitaeten.append(schluessel)
    return {
        "entitaet": entitaeten or None,
        "thema": _aus_tabelle(getattr(args, "thema", None), lexikon.THEMEN, "Thema"),
        "signal": _aus_tabelle(getattr(args, "signal", None), lexikon.SIGNALE, "Signal"),
        "quelle": getattr(args, "quelle", None),
    }


def filter_beschreibung(f: dict) -> str:
    teile = [erkenner().name(s) for s in f["entitaet"] or []]
    if f["thema"]:
        teile.append(lexikon.THEMEN[f["thema"]][0])
    if f["signal"]:
        teile.append(lexikon.SIGNALE[f["signal"]][0])
    return f" · {', '.join(teile)}" if teile else ""


def maerkte_aktualisieren(db: Datenbank, client: Client, erzwingen: bool = False, still: bool = False) -> None:
    if not (erzwingen or polymarket.maerkte_veraltet(db)):
        return
    if still:
        maerkte, meldungen = polymarket.lade_maerkte(client)
    else:
        with console.status("Lade offene Polymarket-Märkte (nur lesen) …"):
            maerkte, meldungen = polymarket.lade_maerkte(client)
    for m in meldungen:
        console.print(f"[yellow]Polymarket: {m}[/]")
    if maerkte:
        db.speichere_maerkte(maerkte)
        if not still:
            console.print(f"[dim]{len(maerkte)} offene Märkte geladen.[/]")


# ---------- Befehle ----------

def cmd_sammeln(args, db: Datenbank) -> None:
    client = neuer_client(db, args)
    start = time.monotonic()
    with fortschritt() as p:
        lauf = sammle(db, client, erkenner(), quellen=waehle_quellen(args.quelle),
                      volltext=not args.ohne_volltext, max_volltext=args.max_volltext, fortschritt=p)
    zeige_lauf(lauf, time.monotonic() - start)
    if db.meta("maerkte_stand"):              # Märkte wurden schon einmal geladen -> Abgleich aktuell halten
        polymarket.abgleichen(db, erkenner())
    if lauf.neue_ids and args.anzeigen:
        zeilen = db.artikel(ids=lauf.neue_ids, limit=args.anzeigen, nur_politisch=True)
        console.print(artikel_tabelle(zeilen, f"Neueste von {len(lauf.neue_ids)} neuen Artikeln"))


def cmd_analysieren(args, db: Datenbank) -> None:
    db.alle_neu_analysieren()
    with console.status("Analysiere alle Artikel neu …"):
        anzahl = analysiere(db, erkenner())
        if db.meta("maerkte_stand"):
            polymarket.abgleichen(db, erkenner())
    console.print(f"{anzahl} Artikel neu analysiert (Länder, Akteure, Themen, Signale, Eskalation).")


def cmd_liste(args, db: Datenbank) -> None:
    f = filter_aus_args(args)
    zeilen = db.artikel(seit=seit_iso(args.stunden), eskalation=args.eskalation, limit=args.anzahl,
                        nur_politisch=not args.alle, **f)
    if not zeilen:
        console.print("Keine Artikel gefunden. Tipp: erst [bold]sammeln[/] ausführen oder --stunden erhöhen.")
        return
    console.print(artikel_tabelle(zeilen, f"Neueste Artikel (letzte {args.stunden:g} h){filter_beschreibung(f)}"))


def cmd_suchen(args, db: Datenbank) -> None:
    f = filter_aus_args(args)
    zeilen = db.suche(args.begriffe, seit=seit_iso(args.stunden), limit=args.anzahl,
                      neueste_zuerst=args.neueste, **f)
    if not zeilen:
        console.print(f"Keine Treffer für [bold]{' '.join(args.begriffe)}[/] im Archiv. "
                      "Tipp: [bold]tiefensuche[/] sucht weltweit über GDELT.")
        return
    console.print(artikel_tabelle(zeilen, f"Treffer für „{' '.join(args.begriffe)}“{filter_beschreibung(f)}",
                                  ausschnitte=True))
    console.print("[dim]Artikel lesen: py geo_news.py lesen <ID>[/]")


def cmd_tiefensuche(args, db: Datenbank) -> None:
    begriff = " ".join(args.begriff)
    client = neuer_client(db, args)
    sprachen = None if "alle" in args.sprache else args.sprache
    start = time.monotonic()
    with fortschritt() as p:
        lauf = tiefensuche(db, client, erkenner(), begriff, stunden=args.stunden, max_treffer=args.max,
                           sprachen=sprachen, volltext=not args.ohne_volltext, fortschritt=p)
    zeige_lauf(lauf, time.monotonic() - start, f"Tiefensuche „{begriff}“ (GDELT, letzte {args.stunden:g} h)")
    if db.meta("maerkte_stand") and lauf.neue_ids:
        polymarket.abgleichen(db, erkenner())
    zeilen = db.artikel(ids=lauf.neue_ids, limit=args.anzahl) if lauf.neue_ids else []
    if zeilen:
        console.print(artikel_tabelle(zeilen, f"Neu im Archiv durch die Suche nach „{begriff}“"))
        console.print("[dim]Artikel lesen: py geo_news.py lesen <ID> · im Archiv suchen: "
                      f"py geo_news.py suchen {begriff}[/]")
    else:
        console.print("Keine neuen Artikel – entweder schon alle im Archiv oder keine Treffer.")


def cmd_lesen(args, db: Datenbank) -> None:
    a = db.hole(args.id)
    if not a:
        console.print(f"[red]Artikel {args.id} nicht gefunden.[/]")
        return
    d = db.details(args.id)
    e = erkenner()
    meta = Text()
    meta.append(f"{zeit(a['datum'])} · {a['quelle']}", style="cyan")
    if a["autor"]:
        meta.append(f" · {a['autor']}")
    meta.append(" · Eskalation ")
    meta.append_text(eskalation_text(a["eskalation"]))
    relevant = [x for x in d["entitaeten"] if x["relevant"]]
    if relevant:
        meta.append("\nWer: ", style="bold")
        meta.append(", ".join(f"{e.name(x['schluessel'])} ({x['anzahl']}×)" for x in relevant[:10]))
    if d["themen"]:
        meta.append("\nThemen: ", style="bold")
        meta.append(", ".join(e.name(f"thema:{x['thema']}") for x in d["themen"]))
    signale = [x for x in d["signale"] if x["relevant"]]
    if signale:
        meta.append("\nSignale: ", style="bold")
        meta.append(", ".join(e.name(f"signal:{x['signal']}") for x in signale), style="magenta")
    meta.append(f"\n{a['link']}", style="dim underline")
    text = a["volltext"] or a["zusammenfassung"] or "(kein Text vorhanden)"
    hinweis = {"seite": "Volltext (Artikelseite)", "feed": "Volltext (aus dem Feed)",
               "ohne": "nur Zusammenfassung", "ausstehend": "Volltext wird beim nächsten Sammeln geladen"}
    console.print(Panel(meta, title=Text(a["titel"] or "(ohne Titel)", style="bold"), title_align="left"))
    console.print(Text(text))
    console.print(f"\n[dim]{hinweis.get(a['volltext_status'], '')} · {len(text):,} Zeichen[/]".replace(",", "."))
    if d["maerkte"]:
        console.print("\n[bold]Passende Polymarket-Märkte:[/]")
        for m in d["maerkte"]:
            console.print(f"  {prozent(m['preis_ja']):>7} Ja · {m['frage']} [dim](#{m['id']})[/]")
    if args.browser:
        webbrowser.open(a["link"])


def _rangliste(titel: str, zeilen: list[dict], namen, anzahl: int, eskalation: bool = False,
               im_titel: bool = True) -> Table:
    t = Table(title=titel, title_justify="left", title_style="bold")
    t.add_column(titel.split()[0] if " " in titel else titel)
    t.add_column("Artikel", justify="right")
    if im_titel:
        t.add_column("im Titel", justify="right")
    t.add_column("vs. davor", justify="right")
    if eskalation:
        t.add_column("Ø Eskal.")
    for z in zeilen[:anzahl]:
        zeile = [namen(z), str(z["artikel"])] + ([str(z.get("im_titel") or 0)] if im_titel else []) + \
                [veraenderung(z)]
        if eskalation:
            zeile.append(eskalation_text(z.get("eskalation")))
        t.add_row(*zeile)
    return t


def cmd_trends(args, db: Datenbank) -> None:
    e = erkenner()
    d = analyse.trends(db, e, args.stunden)
    lage = d["lage"]
    if not lage["anzahl"]:
        console.print("Keine Artikel im Zeitraum. Tipp: erst [bold]sammeln[/] ausführen.")
        return

    kopf = Text()
    kopf.append(f"{lage['anzahl']} politische Artikel aus {len(lage['quellen'])} Quellen · Ø Eskalation ")
    kopf.append_text(eskalation_text(lage["eskalation"]))
    kopf.append("\n")
    kopf.append(f"▲ {lage['eskalierend']} eskalierend", style="red")
    kopf.append(f"   ● {lage['neutral']} neutral   ", style="dim")
    kopf.append(f"▼ {lage['entspannend']} entspannend", style="green")
    console.print(Panel(kopf, title=f"Weltlage – letzte {args.stunden:g} Stunden", title_align="left"))

    console.print(_rangliste("Länder im Fokus", d["laender"], lambda z: z["name"], args.anzahl, eskalation=True))
    console.print(_rangliste("Akteure", d["akteure"], lambda z: z["name"], args.anzahl, eskalation=True))
    console.print(_rangliste("Ereignis-Signale", d["signale"], lambda z: e.name(f"signal:{z['schluessel']}"),
                             10))
    console.print(_rangliste("Themen", d["themen"], lambda z: e.name(f"thema:{z['schluessel']}"), 12,
                             im_titel=False))

    storys = [s for s in d["storys"] if s["anzahl_quellen"] >= 2][:args.storys]
    if storys:
        s_tab = Table(title="Top-Storys (mehrere Quellen berichten)", title_justify="left",
                      title_style="bold", expand=True)
        s_tab.add_column("Quellen", justify="right", no_wrap=True)
        s_tab.add_column("Story", ratio=1)
        s_tab.add_column("Seit", no_wrap=True)
        s_tab.add_column("Eskal.", no_wrap=True)
        for s in storys:
            story = Text(s["titel"])
            info = ", ".join(s["laender"] + s["akteure"][:2])
            if s["signale"]:
                info += (" · " if info else "") + ", ".join(s["signale"])
            story.append(f"\n{', '.join(s['quellen'])}", style="dim cyan")
            if info:
                story.append(f"  [{info}]", style="dim yellow")
            s_tab.add_row(str(s["anzahl_quellen"]), story, zeit(s["erste"]), eskalation_text(s["eskalation"]))
        console.print(s_tab)

    lage_maerkte = polymarket.nachrichtenlage(db)[:5]
    if lage_maerkte:
        m_tab = Table(title="Polymarket-Märkte mit der meisten Nachrichtenlage", title_justify="left",
                      title_style="bold", expand=True)
        m_tab.add_column("Ja", justify="right", no_wrap=True)
        m_tab.add_column("Markt", ratio=1)
        m_tab.add_column("News 24 h", justify="right")
        for m in lage_maerkte:
            m_tab.add_row(prozent(m["preis_ja"]), Text(m["frage"]).append(f"  #{m['id']}", style="dim"),
                          str(m["letzte_24h"]))
        console.print(m_tab)
    if d["vergleich_ab"]:
        console.print(f"[dim]„vs. davor“ (Vergleich mit den {args.stunden:g} h davor) ist ab "
                      f"{zeit(d['vergleich_ab'])} verfügbar – so lange braucht das Archiv Verlauf.[/]")
    console.print("[dim]Eskalation = einfache Wortlisten-Analyse (Zuspitzung vs. Entspannung), keine Prognose.[/]")


def cmd_maerkte(args, db: Datenbank) -> None:
    client = neuer_client(db, args)
    maerkte_aktualisieren(db, client, erzwingen=args.aktualisieren)
    db.speichere_client_zustand(client)
    if not db.meta("maerkte_stand"):
        console.print("[red]Konnte keine Polymarket-Märkte laden.[/] Internetverbindung prüfen.")
        return
    with console.status("Gleiche Märkte mit den News ab …"):
        info = polymarket.abgleichen(db, erkenner(), stunden=args.stunden)
    if not info["artikel"]:
        console.print("Noch keine Artikel im Archiv. Tipp: erst [bold]sammeln[/] ausführen.")
        return

    zeilen = polymarket.nachrichtenlage(db)
    if args.suche:
        woerter = [w.lower() for w in args.suche]
        zeilen = [m for m in zeilen if all(w in f"{m['frage']} {m['event_titel']}".lower() for w in woerter)]
    t = Table(title=f"Polymarket: Märkte mit passenden News (letzte {args.stunden:g} h)", title_justify="left",
              title_style="bold", expand=True)
    for spalte, rechts in [("ID", True), ("Ja", True), ("Δ 24 h", True), ("Markt", False),
                           ("Umsatz 24 h", True), ("News / Quellen", True), ("News 24 h", True),
                           ("am besten passende Schlagzeile", False)]:
        t.add_column(spalte, justify="right" if rechts else "left",
                     no_wrap=spalte not in ("Markt", "am besten passende Schlagzeile"),
                     ratio=2 if spalte in ("Markt", "am besten passende Schlagzeile") else None,
                     style="dim" if spalte == "ID" else None)
    for m in zeilen[:args.anzahl]:
        beste = db.treffer(m["id"], limit=1, beste_seit=seit_iso(24))
        schlagzeile = Text(beste[0]["titel"]) if beste else Text("")
        if beste:
            schlagzeile.append(f"  {beste[0]['quelle']} · {beste[0]['punkte'] * 100:.0f} %", style="dim cyan")
        t.add_row(m["id"], prozent(m["preis_ja"]), prozentpunkte(m["aenderung_24h"]), m["frage"],
                  dollar(m["volumen_24h"]), f"{m['artikel']} / {m['quellen']}", str(m["letzte_24h"]),
                  schlagzeile)
    console.print(t)
    console.print(f"[dim]{info['maerkte']} offene Märkte, {info['mit_treffern']} davon mit passenden News · "
                  f"Marktdaten von {zeit(db.meta('maerkte_stand'))} · Ja = Marktpreis = geschätzte "
                  "Wahrscheinlichkeit · nur lesend, kein Handel.[/]")
    console.print("[dim]Details: py geo_news.py markt <ID>[/]")


def cmd_markt(args, db: Datenbank) -> None:
    m = next((x for x in db.maerkte(nur_offen=False) if x["id"] == args.id), None)
    if not m:
        console.print(f"[red]Markt {args.id} nicht gefunden.[/] Liste: py geo_news.py maerkte")
        return
    kopf = Text()
    if m["event_titel"] and m["event_titel"] != m["frage"]:
        kopf.append(f"{m['event_titel']}\n", style="dim")
    for ergebnis, preis in zip(m["ergebnisse"], m["preise"]):
        kopf.append(f"{ergebnis}: ", style="bold")
        kopf.append(f"{prozent(preis)}   ")
    kopf.append("24 h: ")
    kopf.append_text(prozentpunkte(m["aenderung_24h"]))
    kopf.append(f"\nUmsatz 24 h {dollar(m['volumen_24h'])} · gesamt {dollar(m['volumen'])} · "
                f"Liquidität {dollar(m['liquiditaet'])} · Ende {zeit(m['ende'])}"
                f"{'' if m['offen'] else ' · [geschlossen]'}\n")
    kopf.append(polymarket.markt_url(m), style="dim underline")
    if m["beschreibung"]:
        kopf.append(f"\n\n{m['beschreibung']}", style="dim")
    console.print(Panel(kopf, title=Text(m["frage"], style="bold"), title_align="left"))
    merkmale, namen, kern = polymarket.markt_merkmale(erkenner(), m)

    def anzeige(menge: set[str]) -> str:
        return ", ".join(sorted(erkenner().name(f) if ":" in f else f for f in menge))

    zeile = f"Gesucht wird nach: {anzeige(merkmale)}"
    if namen:
        zeile += f"\nPflicht – wer (eines davon): {anzeige(namen)}"
    if kern:
        zeile += f"\nPflicht – was (eines davon): {anzeige(kern)}"
    console.print(Text(zeile, style="dim"))
    treffer = db.treffer(m["id"])
    if treffer:
        console.print(artikel_tabelle(treffer, f"{len(treffer)} passende Artikel", punkte=True))
    else:
        console.print("Keine passenden Artikel im Zeitraum. Tipp: [bold]tiefensuche[/] mit Begriffen aus der Frage.")


def _alarm_regeln(alarme: list[str]) -> list[tuple[str, str | None, re.Pattern]]:
    """Alarmbegriff -> (Anzeige, erkannter Schlüssel oder None, Wortmuster). "IR" wird zu Iran,
    "putsch" zum Signal Putsch, alles andere wird als ganzes Wort im Text gesucht."""
    regeln = []
    for begriff in alarme:
        schluessel = None
        if begriff.lower() in lexikon.SIGNALE:
            schluessel = f"signal:{begriff.lower()}"
        else:
            schluessel = erkenner().schluessel_fuer(begriff)
        regeln.append((begriff, schluessel, re.compile(rf"(?<!\w){re.escape(begriff)}(?!\w)", re.I)))
    return regeln


def _alarm_treffer(a: dict, regeln, db: Datenbank) -> list[str]:
    text = f"{a['titel']}\n{a['zusammenfassung']}\n{a.get('volltext', '')}"
    d = db.details(a["id"])
    merkmale = {x["schluessel"] for x in d["entitaeten"] if x["relevant"]}
    merkmale |= {f"signal:{x['signal']}" for x in d["signale"] if x["relevant"]}
    return [begriff for begriff, schluessel, muster in regeln
            if (schluessel and schluessel in merkmale) or (not schluessel and muster.search(text))]


def cmd_beobachten(args, db: Datenbank) -> None:
    intervall = max(5.0, args.intervall)
    alarme = args.alarm or []
    regeln = _alarm_regeln(alarme)
    client = neuer_client(db, args)
    quellen = waehle_quellen(args.quelle)
    console.print(Panel(
        f"Prüfe alle {intervall:g} Minuten {len(quellen)} Quellen auf neue Artikel.\n"
        + (f"Alarm bei: [bold red]{', '.join(b + (f' ({erkenner().name(s)})' if s else '') for b, s, _ in regeln)}"
           f"[/]\n(wird auch in {config.ALARM_LOG.name} gespeichert)\n" if alarme else "")
        + ("Polymarket-Märkte werden mit abgeglichen (nur lesen).\n" if not args.ohne_maerkte else "")
        + "Beenden mit [bold]Strg+C[/].", title="Beobachten", title_align="left"))

    runde = 0
    while True:
        runde += 1
        client.gesperrt.clear()
        client.statistik.clear()
        with fortschritt() as p:
            lauf = sammle(db, client, erkenner(), quellen=quellen, max_volltext=args.max_volltext, fortschritt=p)
        markt_von: dict[int, dict] = {}
        if not args.ohne_maerkte:
            maerkte_aktualisieren(db, client, still=True)
            polymarket.abgleichen(db, erkenner())
            for aid in lauf.neue_ids:
                d = db.details(aid)["maerkte"]
                if d and d[0]["punkte"] >= 0.6:          # nur deutliche Treffer live anzeigen
                    markt_von[aid] = d[0]
        uhr = datetime.now().strftime("%H:%M")
        neue = sorted(db.artikel(ids=lauf.neue_ids, mit_volltext=True, nur_politisch=True), key=lambda a: a["datum"])
        if runde == 1:
            console.print(f"[dim]{uhr}[/] Start: {len(neue)} neue Artikel ins Archiv übernommen.")
            neue = [a for a in neue if _alarm_treffer(a, regeln, db)] if alarme else []
        elif not neue:
            console.print(f"[dim]{uhr} keine neuen Artikel[/]")

        for a in neue:
            treffer = _alarm_treffer(a, regeln, db) if alarme else []
            zeile = Text()
            if treffer:
                zeile.append(f" ALARM: {', '.join(treffer)} ", style="bold white on red")
                zeile.append(" ")
                console.bell()
                with config.ALARM_LOG.open("a", encoding="utf-8") as log:
                    log.write(f"{datetime.now():%Y-%m-%d %H:%M}\t{', '.join(treffer)}\t{a['quelle']}\t"
                              f"{a['titel']}\t{a['link']}\n")
            zeile.append(f"{zeit(a['datum'])}  ", style="dim")
            zeile.append(f"{a['quelle']:<16} ", style="cyan")
            zeile.append(a["titel"] or "(ohne Titel)", style="bold" if treffer else None)
            if a["laender"] or a["signale"]:
                zeile.append(f"  [{', '.join(x for x in (a['laender'], a['signale']) if x)}]", style="yellow")
            zeile.append("  ")
            zeile.append_text(eskalation_text(a["eskalation"]))
            zeile.append(f"  #{a['id']}", style="dim")
            m = markt_von.get(a["id"])
            if m:
                zeile.append(f"\n      → Polymarket: {m['frage']} (Ja {prozent(m['preis_ja'])})", style="magenta")
            console.print(zeile)

        naechste = datetime.now() + timedelta(minutes=intervall)
        console.print(f"[dim]Nächster Durchlauf um {naechste:%H:%M} – Strg+C zum Beenden[/]")
        time.sleep(intervall * 60)


def cmd_export(args, db: Datenbank) -> None:
    if args.inhalt == "signale":
        with console.status("Verdichte Lage und Märkte …"):
            if db.meta("maerkte_stand"):
                polymarket.abgleichen(db, erkenner())
            daten = export.signale(db, erkenner(), stunden=args.stunden or 24)
        datei = Path(args.datei) if args.datei else config.DATEN / "signale.json"
        export.exportiere_signale(daten, datei)
        console.print(f"Signale exportiert nach [bold]{datei}[/]: {len(daten['storys'])} Storys, "
                      f"{len(daten['maerkte'])} Märkte mit News (Schema {daten['schema']})")
        return
    f = filter_aus_args(args)
    zeilen = db.artikel(seit=seit_iso(args.stunden), nur_politisch=not args.alle, mit_volltext=args.mit_volltext,
                        **f)
    datei = Path(args.datei) if args.datei else config.DATEN / f"export.{args.format}"
    anzahl = export.exportiere_artikel(zeilen, datei, args.format, args.mit_volltext)
    console.print(f"{anzahl} Artikel exportiert nach [bold]{datei}[/]")


def cmd_status(args, db: Datenbank) -> None:
    st = db.statistik()
    g = st["gesamt"]
    if not g["artikel"]:
        console.print("Das Archiv ist noch leer. Starte mit: [bold]py geo_news.py sammeln[/]")
        return
    voll = (g["seite"] or 0) + (g["feed"] or 0)
    groesse = db.pfad.stat().st_size / 1024 / 1024
    maerkte = (f"{st['maerkte']} offene Polymarket-Märkte (Stand {zeit(st['maerkte_stand'])})"
               if st["maerkte_stand"] else "Polymarket-Märkte noch nicht geladen ('maerkte')")
    console.print(Panel(
        f"[bold]{g['artikel']}[/] Artikel ({g['politisch'] or 0} politisch) aus {g['quellen']} Quellen · "
        f"{zeit(g['aelteste'])} bis {zeit(g['neueste'])}\n"
        f"Volltext: {voll} ({voll / g['artikel'] * 100:.0f} %) · ausstehend: {g['ausstehend'] or 0} · "
        f"nur Zusammenfassung: {g['ohne'] or 0} · über GDELT gefunden: {st['gdelt']}\n"
        f"{maerkte}\nDatenbank: {db.pfad} ({groesse:.1f} MB)",
        title="Archiv", title_align="left"))

    status = db.quellen_status()
    t = Table(title="Quellen", title_justify="left", title_style="bold")
    for spalte in ["Quelle", "Region", "Artikel", "24 h", "politisch", "Volltext", "neuester", "letzter Abruf",
                   "Status"]:
        t.add_column(spalte, justify="right" if spalte in ("Artikel", "24 h", "politisch", "Volltext") else "left")
    bekannt = {q["quelle"]: q for q in st["pro_quelle"]}
    for q in config.QUELLEN:
        z = bekannt.get(q.name, {"artikel": 0, "letzte_24h": 0, "mit_volltext": 0, "politisch": 0, "neueste": None})
        s = status.get(q.name, {})

        def anteil(wert):
            return f"{(wert or 0) / z['artikel'] * 100:.0f} %" if z["artikel"] else "–"

        t.add_row(q.name, q.region, str(z["artikel"]), str(z["letzte_24h"] or 0), anteil(z["politisch"]),
                  anteil(z["mit_volltext"]), zeit(z["neueste"]), zeit(s.get("letzter_abruf")),
                  Text(s.get("status", "–"), style="" if s.get("status", "").startswith(("ok", "unv")) else "yellow"))
    console.print(t)

    pausen = db.pausen()
    if pausen:
        console.print("[yellow]Pausierte Websites (haben 'zu viele Anfragen' gemeldet):[/]")
        for p in pausen:
            console.print(f"  {p['domain']} bis {datetime.fromtimestamp(p['bis']):%H:%M}")


# ---------- Argumente ----------

def _filter_argumente(p: argparse.ArgumentParser, stunden: float | None) -> None:
    p.add_argument("--stunden", type=float, default=stunden,
                   help=f"nur Artikel der letzten X Stunden (Standard: {stunden or 'alle'})")
    p.add_argument("--land", help="z. B. iran, IR, Ukraine, USA")
    p.add_argument("--akteur", help="Person oder Organisation, z. B. putin, nato, hamas, fed")
    p.add_argument("--thema", help=f"eines von: {', '.join(k for k in lexikon.THEMEN if not k.startswith('_'))}")
    p.add_argument("--signal", help=f"eines von: {', '.join(lexikon.SIGNALE)}")
    p.add_argument("--quelle", nargs="+", help="nur bestimmte Quellen")


def baue_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="geo_news.py",
        description="Politik- & Geopolitik-News-Scraper: sammelt, analysiert und gleicht mit Polymarket ab.",
        epilog=BEISPIELE, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pause", type=float, default=config.PAUSE_PRO_DOMAIN,
                   help=f"Sekunden zwischen Anfragen an dieselbe Website (Standard: {config.PAUSE_PRO_DOMAIN})")
    sub = p.add_subparsers(dest="befehl", metavar="BEFEHL")

    s = sub.add_parser("sammeln", help="News aller Quellen holen, Volltexte laden, analysieren")
    s.add_argument("--ohne-volltext", action="store_true", help="keine Artikelseiten laden (schneller)")
    s.add_argument("--max-volltext", type=int, default=250, help="max. Artikelseiten pro Lauf (Standard: 250)")
    s.add_argument("--quelle", nargs="+", help="nur bestimmte Quellen")
    s.add_argument("--anzeigen", type=int, default=20, help="so viele neue Artikel anzeigen")

    s = sub.add_parser("liste", help="neueste Artikel aus dem Archiv anzeigen (mit Filtern)")
    _filter_argumente(s, 24)
    s.add_argument("--eskalation", choices=["eskalierend", "entspannend"])
    s.add_argument("--anzahl", type=int, default=30)
    s.add_argument("--alle", action="store_true", help="auch unpolitische Artikel (Sport, Kultur, ...)")

    s = sub.add_parser("suchen", help="Volltextsuche im Archiv")
    s.add_argument("begriffe", nargs="+", help='Suchwörter; Profi: "strait of hormuz" OR blockade NOT oil')
    _filter_argumente(s, None)
    s.add_argument("--anzahl", type=int, default=20)
    s.add_argument("--neueste", action="store_true", help="nach Datum statt Relevanz sortieren")

    s = sub.add_parser("tiefensuche", help="weltweit über GDELT nach einem Thema suchen und ins Archiv holen")
    s.add_argument("begriff", nargs="+", help='z. B. "Strait of Hormuz" oder (Maduro OR Venezuela) election')
    s.add_argument("--stunden", type=float, default=72, help="Zeitraum (Standard: 72)")
    s.add_argument("--max", type=int, default=100, help="max. Treffer (höchstens 250)")
    s.add_argument("--sprache", nargs="+", default=["en", "de"], help="en, de, fr, es oder 'alle'")
    s.add_argument("--ohne-volltext", action="store_true")
    s.add_argument("--anzahl", type=int, default=25)

    s = sub.add_parser("lesen", help="einen Artikel komplett anzeigen")
    s.add_argument("id", type=int)
    s.add_argument("--browser", action="store_true", help="zusätzlich im Browser öffnen")

    s = sub.add_parser("trends", help="Lage: Länder, Akteure, Signale, Themen, Top-Storys")
    s.add_argument("--stunden", type=float, default=24)
    s.add_argument("--anzahl", type=int, default=12, help="so viele Länder/Akteure anzeigen")
    s.add_argument("--storys", type=int, default=12, help="so viele Top-Storys anzeigen")

    s = sub.add_parser("maerkte", help="Polymarket-Märkte laden (nur lesen) und mit den News abgleichen")
    s.add_argument("--aktualisieren", action="store_true",
                   help=f"Marktdaten neu laden (sonst automatisch nach {config.POLYMARKET_MAX_ALTER_STUNDEN} h)")
    s.add_argument("--stunden", type=float, default=72, help="News der letzten X Stunden berücksichtigen")
    s.add_argument("--anzahl", type=int, default=25)
    s.add_argument("--suche", nargs="+", help="nur Märkte, deren Frage diese Wörter enthält")

    s = sub.add_parser("markt", help="einen Polymarket-Markt mit allen passenden Artikeln anzeigen")
    s.add_argument("id", help="Markt-ID aus 'maerkte'")

    s = sub.add_parser("beobachten", help="regelmäßig sammeln und neue Artikel live anzeigen")
    s.add_argument("--intervall", type=float, default=15, help="Minuten zwischen den Durchläufen (min. 5)")
    s.add_argument("--alarm", nargs="+", help="Alarm bei Wort, Land (IR), Akteur (Putin) oder Signal (putsch)")
    s.add_argument("--quelle", nargs="+")
    s.add_argument("--max-volltext", type=int, default=100)
    s.add_argument("--ohne-maerkte", action="store_true", help="Polymarket-Abgleich auslassen")

    s = sub.add_parser("export", help="Artikel oder verdichtete Signale exportieren (JSON/JSONL/CSV)")
    s.add_argument("--inhalt", choices=["artikel", "signale"], default="artikel",
                   help="signale = Lage, Storys und Märkte als JSON für andere Programme")
    _filter_argumente(s, None)
    s.add_argument("--alle", action="store_true", help="auch unpolitische Artikel")
    s.add_argument("--format", choices=["json", "jsonl", "csv"], default="json")
    s.add_argument("--mit-volltext", action="store_true")
    s.add_argument("--datei")

    sub.add_parser("status", help="Archiv- und Quellenstatus anzeigen")
    sub.add_parser("analysieren", help="alle Artikel neu analysieren (nach Änderungen an lexikon.py)")
    return p


BEFEHLE = {
    "sammeln": cmd_sammeln, "liste": cmd_liste, "suchen": cmd_suchen, "tiefensuche": cmd_tiefensuche,
    "lesen": cmd_lesen, "trends": cmd_trends, "maerkte": cmd_maerkte, "markt": cmd_markt,
    "beobachten": cmd_beobachten, "export": cmd_export, "status": cmd_status, "analysieren": cmd_analysieren,
}


def main(argv: list[str] | None = None) -> None:
    for strom in (sys.stdout, sys.stderr):
        try:
            strom.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    argv = sys.argv[1:] if argv is None else argv
    parser = baue_parser()
    args = parser.parse_args(argv)
    if not args.befehl:                       # ohne Befehl -> sammeln
        args = parser.parse_args([*argv, "sammeln"])

    db = Datenbank()
    try:
        BEFEHLE[args.befehl](args, db)
    except KeyboardInterrupt:
        console.print("\n[dim]Abgebrochen.[/]")
    finally:
        db.schliessen()
