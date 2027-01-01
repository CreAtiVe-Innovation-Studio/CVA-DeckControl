#!/usr/bin/env python3
"""Hintergrund-Waechter: waehlt alle 15 Minuten (systemd-Timer) das passende Wallpaper nach
Theme, Jahreszeit (Monat, bei echtem Schnee Winter) und Tageszeit (Sonnenhoehe) und stellt es ein.
Laeuft unter Linux (gsettings) und Windows (SystemParametersInfo, Aufgabenplanung statt systemd).
Aufruf: hintergrund_waechter.py [--zeit HH:MM] [--jahreszeit herbst|winter|fruehling|sommer] [--theme NAME] [--trocken]"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from astro import season_of, sun_position, tageszeit_of  # noqa: E402
from einstellungen import Settings  # noqa: E402

PROJEKTE = os.path.dirname(HIER)
WINDOWS = sys.platform == "win32"
PAKET_BILDER = os.path.join(HIER, "ausgabe")  # Windows-Paket: Bilder liegen neben dem Skript
AUSGABE = PAKET_BILDER if os.path.isdir(PAKET_BILDER) else os.path.join(PROJEKTE, "wallpaper-edit", "ausgabe")
THEME_STATE = os.path.join(PROJEKTE, "desktop-themes", "state", "current")
THEME_DATEI = os.path.expanduser("~/.config/jahreszeit/theme.txt")  # Windows: Name des Bilder-Ordners
CACHE_DIR = os.path.expanduser("~/.cache/jahreszeit")
CACHE = os.path.join(CACHE_DIR, "wetter.json")
LOG = os.path.join(CACHE_DIR, "waechter.log")
# Manuelle Festlegung (Stream Deck / hintergrund-ctl): {"jahreszeit": "winter", "tageszeit": "nacht"}, fehlender Schluessel = automatisch
OVERRIDE = os.path.expanduser("~/.config/jahreszeit/override.json")
JAHRESZEITEN = ("herbst", "winter", "fruehling", "sommer")
TAGESZEITEN = ("tag", "goldene-stunde", "nacht")
WETTER_AUSWAHL = ("nebel", "gewitter", "klar")   # Regen-Bilder bewusst nicht mehr: der fallende Regen im Overlay sieht besser aus
RAIN_CODES = {176, 185, 263, 266, 281, 284, 293, 296, 299, 302, 305, 308, 311, 314, 353, 356, 359, 182, 317, 320, 362, 365}
THUNDER_CODES = {200, 386, 389, 392, 395}
FOG_CODES = {143, 248, 260}
SNOW_CODES = {179, 227, 230, 323, 326, 329, 332, 335, 338, 350, 368, 371, 374, 377, 392, 395}
DEFAULT_LAT, DEFAULT_LON = 51.18, 7.19


def wetter():
    """Bestaetigtes Wetter (Open-Meteo + DWD, siehe wetter_probe.py); bei Ausfall letzter Stand aus dem Cache."""
    try:
        from wetter_probe import fetch
        w = fetch()
        w = {"code": int(w["code"]), "lat": float(w["lat"]), "lon": float(w["lon"])}
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(CACHE, "w") as f:
            json.dump(w, f)
        return w
    except Exception:
        try:
            with open(CACHE) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"code": 113, "lat": DEFAULT_LAT, "lon": DEFAULT_LON}


def override():
    try:
        with open(OVERRIDE) as f:
            o = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in o.items() if (k == "jahreszeit" and v in JAHRESZEITEN) or (k == "tageszeit" and v in TAGESZEITEN)
            or (k == "wetter" and v in WETTER_AUSWAHL)}


def wetter_art(code):
    """Wetter-Wallpaper-Art zum wttr.in-Code: gewitter | nebel | None (Regen/Schnee/klar -> normales Jahreszeit-Bild)."""
    if code in THUNDER_CODES:
        return "gewitter"
    # Regen: bewusst KEIN Wetter-Bild mehr (Jahreszeit-Bild + fallender Regen im Overlay)
    if code in FOG_CODES:
        return "nebel"
    return None


def gs(*args):
    return subprocess.run(["gsettings", *args], capture_output=True, text=True).stdout.strip()


def ease(f):
    return f * f * (3 - 2 * f)


def ueberblenden(alt, neu, setze, schritte=8, pause=0.7):
    """Blendet in `schritte` Zwischenbildern von alt nach neu (setzt die Zwischenbilder selbst, das Endbild
    setzt der Aufrufer). False, wenn Pillow fehlt oder ein Bild nicht lesbar ist -> harter Wechsel."""
    try:
        from PIL import Image
        a = Image.open(alt).convert("RGB")
        b = Image.open(neu).convert("RGB")
    except (ImportError, OSError):
        return False
    if b.size != a.size:
        b = b.resize(a.size)
    os.makedirs(CACHE_DIR, exist_ok=True)
    for i in range(1, schritte):
        frame = os.path.join(CACHE_DIR, "blend_%d.jpg" % (i % 2))  # abwechselnd, damit der Desktop neu laedt
        Image.blend(a, b, ease(i / schritte)).save(frame, quality=90)
        setze(frame)
        time.sleep(pause)
    return True


def log(text):
    os.makedirs(CACHE_DIR, exist_ok=True)
    line = "%s  %s\n" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), text)
    with open(LOG, "a") as f:
        f.write(line)
    print(line, end="")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zeit", help="Uhrzeit simulieren, z.B. 23:30")
    ap.add_argument("--jahreszeit", choices=["herbst", "winter", "fruehling", "sommer"])
    ap.add_argument("--theme", help="Bilder-Ordner (Theme) fest vorgeben, sonst theme.txt bzw. Desktop-Theme")
    ap.add_argument("--trocken", action="store_true", help="nur anzeigen, nichts einstellen")
    a = ap.parse_args()

    if not Settings().get("hintergrund") and not a.trocken:
        return 3
    theme = a.theme or ""
    for quelle in (THEME_STATE, THEME_DATEI):
        if theme:
            break
        try:
            theme = open(quelle).read().strip()
        except OSError:
            theme = ""
    if not theme or not os.path.isdir(os.path.join(AUSGABE, theme)):
        log("kein passendes Theme (%r), nichts geaendert" % theme)
        return 3
    w = wetter()
    now = datetime.datetime.now().astimezone()
    if a.zeit:
        h, m = (int(v) for v in a.zeit.split(":"))
        now = now.replace(hour=h, minute=m, second=0)
    el, _ = sun_position(w["lat"], w["lon"], now.astimezone(datetime.timezone.utc))
    ov = override()
    jz = a.jahreszeit or ov.get("jahreszeit") or ("winter" if w["code"] in SNOW_CODES else season_of(now.month))
    tz = ov.get("tageszeit") or tageszeit_of(el)
    st = Settings()
    if jz == "winter" and not st.get("hintergrund_schnee") and not ov.get("jahreszeit"):
        jz = "herbst"   # Winter-Bilder haben weissen Boden/Wolken, darin geht der fallende Schnee unter -> normales Himmelsbild nehmen
    art = ov.get("wetter") or wetter_art(w["code"])
    if art == "klar" or not st.get("hintergrund_wetter"):
        art = None

    def finde(name):  # PNG bevorzugt, JPG fuer das kleine Uebergabe-Paket
        for ext in (".png", ".jpg"):
            pf = os.path.join(AUSGABE, theme, name + ext)
            if os.path.exists(pf):
                return pf
        return os.path.join(AUSGABE, theme, name + ".png")

    pfad = finde("%s_%s_spanned" % (tz, art)) if art else ""
    if not (pfad and os.path.exists(pfad)):
        art = None
        pfad = finde("%s_%s_spanned" % (tz, jz))
    if not os.path.exists(pfad):
        pfad = finde("tag_%s_spanned" % jz)
    if not os.path.exists(pfad):
        log("Datei fehlt: %s" % pfad)
        return 3
    uri = "file://" + pfad
    if a.trocken:
        print("Waere: %s (Sonnenhoehe %.1f Grad, Wetter %s%s)" % (os.path.basename(pfad), el, w["code"],
                                                                 ", Wetter-Bild " + art if art else ""))
        return 0
    blenden = st.get("hintergrund_blenden")
    if WINDOWS:
        sys.path.insert(0, os.path.join(HIER, "windows"))
        import bildanordnung
        if not bildanordnung.setze(pfad):  # pro Monitor ein eigenes Vollbild
            log("Hintergrund setzen fehlgeschlagen: %s" % pfad)
            return 3
        log("%s: %s (Sonne %.1f Grad)" % (theme, os.path.basename(pfad), el))
        return 0

    def setze(datei):
        u = "file://" + datei
        gs("set", "org.gnome.desktop.background", "picture-uri", u)
        gs("set", "org.gnome.desktop.background", "picture-uri-dark", u)
        gs("set", "org.gnome.desktop.background", "picture-options", "spanned")

    alt_uri = gs("get", "org.gnome.desktop.background", "picture-uri").strip("'")
    if alt_uri != uri:
        alt = urllib.parse.unquote(alt_uri[7:]) if alt_uri.startswith("file://") else ""
        if blenden and alt and os.path.exists(alt):
            ueberblenden(alt, pfad, setze)
        setze(pfad)
        log("%s: %s (Sonne %.1f Grad%s)" % (theme, os.path.basename(pfad), el, ", Wetter " + art if art else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
