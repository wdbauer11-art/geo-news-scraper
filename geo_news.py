"""
Politik- & Geopolitik-News-Scraper – Startpunkt.

    py geo_news.py --help        alle Befehle anzeigen
    py geo_news.py               News sammeln

Der eigentliche Code liegt im Ordner geonews/.
"""

from geonews.cli import main

if __name__ == "__main__":
    main()
