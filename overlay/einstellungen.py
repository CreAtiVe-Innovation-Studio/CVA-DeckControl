"""Einstellungsdatei mit Ein/Aus pro Effekt plus Tray-Menue (ein Klick zum Umschalten)."""
import os
import subprocess
import sys

CONF_DIR = os.path.expanduser("~/.config/jahreszeit")
CONF_PATH = os.path.join(CONF_DIR, "einstellungen.conf")

# (Schluessel, Beschreibung) - Reihenfolge = Reihenfolge in Datei und Menue
EFFEKTE = [
    ("overlay", "Overlay AN/AUS  (Mittelklick auf das Symbol schaltet direkt)"),
    ("partikel", "Laub / Schnee / Blueten / Pollen passend zur Jahreszeit"),
    ("haufen", "Partikel bleiben auf Fenstern und Dock liegen"),
    ("maus", "Maus pustet Partikel weg"),
    ("pet", "Pet pustet Partikel weg"),
    ("regen", "Regen (echtes Wetter)"),
    ("blitz", "Blitze bei Gewitter und Sturm"),
    ("nebel", "Nebel-Schleier"),
    ("wetterwind", "Wetter-Wind weht die Partikel"),
    ("stimmung", "Tag/Nacht-Toenung"),
    ("himmel", "Sonne und Mond am oberen Rand"),
    ("feiertage", "Feiertags-Effekte (Halloween, Weihnachten, Silvester)"),
    ("musik", "Partikel reagieren auf laufende Musik"),
    ("sternschnuppen", "Sternschnuppen in klaren Naechten"),
    ("gluehwuermchen", "Gluehwuermchen an warmen Sommer- und Herbstabenden"),
    ("pfuetzen", "Pfuetzen und nasse Kanten, Schneeschmelze"),
    ("pet_spricht", "Pet kommentiert Wetter und Tageszeit"),
    ("pet_uhr", "Pet sagt jede Viertelstunde die Uhrzeit an (guckt dafuer hervor)"),
    ("pet_pause", "Pausen-Coach: Pet stupst nach 50 Minuten Dauerarbeit (Aufstehen, Wasser trinken)"),
    ("pet_leben", "Pet-Leben: Stimmung nach Tageszeit, schlaeft bei Inaktivitaet, tanzt zu Musik, Kostueme, Streicheln"),
    ("pet_status", "Pet meldet Training, Modelle, GPU/RAM-Warnungen und guckt dafuer hinter Fenstern hervor"),
    ("vollbild_pause", "Bei Vollbild-Fenstern auf dem Monitor automatisch ausblenden"),
    ("hintergrund", "Hintergrund wechselt nach Jahreszeit und Tageszeit (alle 15 Min)"),
    ("hintergrund_schnee", "Winter-Hintergrund mit weissem Schneeboden (aus = normales Himmelsbild, Schneefall bleibt sichtbar)"),
    ("hintergrund_wetter", "Hintergrund passt sich dem Wetter an (Nebel, Gewitter)"),
    ("hintergrund_blenden", "Hintergrund wechselt weich (Ueberblendung statt hartem Wechsel)"),
    ("vram_schutz", "Bei knappem GPU-Speicher automatisch pausieren (schuetzt vor Einfrieren)"),
]
LABELS = {k: v for k, v in EFFEKTE}

HEADER = """# Jahreszeit-Overlay - Einstellungen
# Eine Zeile pro Effekt. Steht die Zeile ohne '#' davor, ist der Effekt AN.
# Mit '#' direkt vor dem Namen (z.B. '#regen') ist er AUS. Aenderungen gelten sofort.
# Das Tray-Menue (Schneeflocke oben rechts) schaltet genau diese Zeilen um.
"""


def default_text():
    lines = [HEADER]
    for key, desc in EFFEKTE:
        lines.append("%-15s # %s\n" % (key, desc))
    return "".join(lines)


class Settings:
    def __init__(self):
        os.makedirs(CONF_DIR, exist_ok=True)
        if not os.path.exists(CONF_PATH):
            with open(CONF_PATH, "w") as f:
                f.write(default_text())
        self.mtime = 0.0
        self.on = {}
        self.load()

    def load(self):
        on = {k: False for k, _ in EFFEKTE}
        try:
            with open(CONF_PATH) as f:
                lines = f.read().splitlines()
            self.mtime = os.path.getmtime(CONF_PATH)
        except OSError:
            return False
        seen = set()
        for line in lines:
            tok = line.split("#")[0].split()
            if tok and tok[0] in on:
                on[tok[0]] = True
                seen.add(tok[0])
            for k in on:
                if line.startswith("#" + k) and line[1 + len(k):2 + len(k)] in ("", " ", "\t"):
                    seen.add(k)
        missing = [(k, d) for k, d in EFFEKTE if k not in seen]
        if missing:
            try:
                with open(CONF_PATH, "a") as f:
                    for k, d in missing:
                        f.write("%-15s # %s\n" % (k, d))
                self.mtime = os.path.getmtime(CONF_PATH)
            except OSError:
                pass
            for k, _ in missing:
                on[k] = True
        changed = on != self.on
        self.on = on
        return changed

    def poll(self):
        try:
            m = os.path.getmtime(CONF_PATH)
        except OSError:
            return False
        if m != self.mtime:
            return self.load()
        return False

    def get(self, key):
        return self.on.get(key, True)

    def set(self, key, value):
        try:
            with open(CONF_PATH) as f:
                lines = f.read().splitlines()
        except OSError:
            lines = default_text().splitlines()
        out, seen = [], False
        for line in lines:
            tok = line.split("#")[0].split()
            dead = line.startswith("#" + key) and line[1 + len(key):2 + len(key)] in ("", " ", "\t")
            if (tok and tok[0] == key) or dead:
                rest = line.lstrip("#")
                out.append(rest if value else "#" + rest)
                seen = True
            else:
                out.append(line)
        if not seen:
            out.append(key if value else "#" + key)
        with open(CONF_PATH, "w") as f:
            f.write("\n".join(out) + "\n")
        self.load()

    def toggle(self, key):
        self.set(key, not self.get(key))


class Tray:
    def __init__(self, settings, on_change, on_quit):
        self.settings = settings
        self.on_change = on_change
        self.items = {}
        self.ok = False
        try:
            import gi
            gi.require_version("AyatanaAppIndicator3", "0.1")
            from gi.repository import AyatanaAppIndicator3 as AI
            from gi.repository import Gtk
        except (ValueError, ImportError):
            return
        self.Gtk = Gtk
        self.ind = AI.Indicator.new("jahreszeit-overlay", "weather-snow-symbolic",
                                    AI.IndicatorCategory.APPLICATION_STATUS)
        self.ind.set_status(AI.IndicatorStatus.ACTIVE)
        self.ind.set_title("Jahreszeit-Overlay")
        menu = Gtk.Menu()
        self.status = Gtk.MenuItem(label="Jahreszeit-Overlay")
        self.status.set_sensitive(False)
        menu.append(self.status)
        menu.append(Gtk.SeparatorMenuItem())
        for key, desc in EFFEKTE:
            it = Gtk.CheckMenuItem(label=desc)
            it.set_active(settings.get(key))
            it.connect("toggled", self.on_toggled, key)
            menu.append(it)
            self.items[key] = it
            if key == "overlay":
                menu.append(Gtk.SeparatorMenuItem())
        menu.append(Gtk.SeparatorMenuItem())
        chat = Gtk.MenuItem(label="Pet-Chat oeffnen (Super+C)")
        chat.connect("activate", lambda *_a: subprocess.Popen(
            [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "pet_chat.py"), "--toggle"]))
        menu.append(chat)
        opn = Gtk.MenuItem(label="Einstellungsdatei oeffnen")
        opn.connect("activate", lambda *_: subprocess.Popen(["xdg-open", CONF_PATH]))
        menu.append(opn)
        quit_item = Gtk.MenuItem(label="Beenden")
        quit_item.connect("activate", lambda *_: on_quit())
        menu.append(quit_item)
        menu.show_all()
        self.ind.set_menu(menu)
        self.ind.set_secondary_activate_target(self.items["overlay"])
        self.AI = AI
        self.menu = menu
        self.ok = True

    def on_toggled(self, item, key):
        if item.get_active() != self.settings.get(key):
            self.settings.set(key, item.get_active())
            self.on_change()

    def sync(self):
        if not self.ok:
            return
        for key, it in self.items.items():
            if it.get_active() != self.settings.get(key):
                it.handler_block_by_func(self.on_toggled)
                it.set_active(self.settings.get(key))
                it.handler_unblock_by_func(self.on_toggled)

    def update_icon(self, on, paused):
        if not self.ok:
            return
        if not on:
            name, desc = "weather-clear-symbolic", "Overlay aus"
        elif paused:
            name, desc = "media-playback-pause-symbolic", "Overlay pausiert"
        else:
            name, desc = "weather-snow-symbolic", "Overlay an"
        self.ind.set_icon_full(name, desc)
        self.ind.set_title("Jahreszeit-Overlay: " + desc)

    def set_status(self, text):
        if self.ok:
            self.status.set_label(text)
