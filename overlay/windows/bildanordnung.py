"""Setzt pro Monitor ein eigenes Vollbild-Wallpaper.

Die Quellbilder in ausgabe\\ sind 4480x1440 und bestehen aus zwei Teilen:
  links  (0..2560)    -> Hauptmonitor 2560x1440
  rechts (2560..4480) -> rechter Monitor 1920x1080 (Ursprungs-Versatz y=49)
Statt ein gespanntes Bild ueber alle Monitore zu legen (das zeigt bei abweichender
Anordnung Versaetze und Doppelkanten), bekommt jeder Monitor seinen eigenen
Ausschnitt in genau seiner Groesse und wird ueber IDesktopWallpaper gesetzt
(Position "Fuellen"). Die Monitor-Anordnung in Windows ist dann egal.
"""
import os
import subprocess

from PIL import Image

HIER = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "jahreszeit")
SKRIPT = os.path.join(HIER, "wallpaper_je_monitor.ps1")


def setze(pfad):
    """Setzt das Theme-Bild pro Monitor. Gibt True bei Erfolg zurueck."""
    try:
        quelle = Image.open(pfad).convert("RGB")
    except OSError:
        return False
    if quelle.size != (4480, 1440):
        return False
    os.makedirs(CACHE_DIR, exist_ok=True)
    name = os.path.splitext(os.path.basename(pfad))[0]
    breit = os.path.join(CACHE_DIR, name + "_2560.png")
    klein = os.path.join(CACHE_DIR, name + "_1920.png")
    quelle.crop((0, 0, 2560, 1440)).save(breit, "PNG")
    quelle.crop((2560, 49, 4480, 49 + 1080)).save(klein, "PNG")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    rc = subprocess.call(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SKRIPT,
         "-Breit", breit, "-Klein", klein],
        creationflags=flags)
    return rc == 0
