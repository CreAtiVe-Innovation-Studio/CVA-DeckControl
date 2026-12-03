"""Einzige Quelle der Wahrheit fuer alle Aktionstypen: Anzeigename, Beschreibung, Felder.

Genutzt von der Einstellungs-GUI (Formulare, Assistent, Katalog) und von
config_check.py (Pruefung der profiles.yaml). Ein neuer Aktionstyp wird hier
eingetragen UND in actions.dispatch()/deckone_controller umgesetzt - dann taucht er
automatisch im Assistenten, im Formular und in der Pruefung auf.

Feldtypen: text, number, bool, select, combo (Tastenkombination), command, url,
steps, sound, profile, readonly.
"""
from __future__ import annotations

# Gruppen in der Reihenfolge, in der der Assistent sie zeigt
GROUPS = [
    ("start", "Starten & Öffnen", "Programme, Websites, Ordner"),
    ("keys", "Tasten & Lautstärke", "Tastenkombinationen, Medien, App-Lautstärke"),
    ("live", "Live-Anzeigen", "Systemwerte, Zeit, Smart Home"),
    ("nav", "Navigation", "Seiten und Profile wechseln"),
    ("windows", "Fenster-Layouts", "Apps anordnen, fokussieren, steuern"),
    ("system", "Treiber", "Einstellungen, Live-Ansicht"),
]

LAYOUT_FIELD = {"name": "layout", "label": "Layout", "type": "text", "hint": "Leer lassen, wenn es nur ein Layout gibt"}
DIRECTION_UD = {"name": "direction", "label": "Richtung", "type": "select",
                "options": [["up", "lauter / hoch"], ["down", "leiser / runter"]]}

ACTIONS: dict[str, dict] = {
    "hotkey": {
        "label": "Tastenkombination", "group": "keys", "glyph": "⌨",
        "desc": "Sendet eine Tastenkombination, z. B. Strg+Shift+M oder eine Medientaste.",
        "fields": [{"name": "keys", "label": "Tastenkombination", "type": "combo", "required": True,
                    "hint": "Auf „Aufnehmen“ klicken und die Tasten drücken – oder von Hand tippen, z. B. ctrl+alt+t"}],
    },
    "open": {
        "label": "Programm starten", "group": "start", "glyph": "▶",
        "desc": "Startet ein Programm oder öffnet eine Datei bzw. einen Ordner.",
        "fields": [{"name": "linux_command", "label": "Programm oder Pfad", "type": "command", "required": True,
                    "hint": "z. B. firefox, code, /home/ich/Dokumente oder C:\\Programme\\App\\app.exe"}],
    },
    "open_sequence": {
        "label": "Mehrere Programme nacheinander", "group": "start", "glyph": "⇶",
        "desc": "Startet eine Liste von Programmen der Reihe nach.",
        "fields": [{"name": "steps", "label": "Programme (eine Zeile je Schritt)", "type": "steps", "required": True}],
    },
    "website": {
        "label": "Website öffnen", "group": "start", "glyph": "🌐",
        "desc": "Öffnet eine Internetseite im Standard-Browser.",
        "fields": [
            {"name": "url", "label": "Adresse", "type": "url", "required": True, "hint": "https://…"},
            {"name": "new_window", "label": "In eigenem Fenster öffnen", "type": "bool"},
        ],
    },
    "app_volume": {
        "label": "Lautstärke einer App", "group": "keys", "glyph": "🔊",
        "desc": "Macht eine einzelne App lauter oder leiser (z. B. nur Spotify).",
        "fields": [
            {"name": "app_name", "label": "App-Name", "type": "text", "required": True, "hint": "z. B. firefox, spotify, discord"},
            {**DIRECTION_UD, "required": True},
        ],
    },
    "live_stat": {
        "label": "Systemwert anzeigen", "group": "live", "glyph": "📊", "devices": ["deckone"],
        "desc": "Zeigt live CPU, RAM, GPU, Temperaturen u. a. mit Farbampel und Verlauf. Ein Druck zeigt die größten Verbraucher.",
        "fields": [{"name": "metric", "label": "Messwert", "type": "select", "required": True, "options": [
            ["cpu", "CPU-Last"], ["cpu_temp", "CPU-Temperatur"], ["ram", "RAM (%)"], ["ram_gb", "RAM (GB)"],
            ["gpu_load", "GPU-Last"], ["gpu_vram", "GPU-Speicher"], ["gpu_temp", "GPU-Temperatur"], ["disk", "Festplatte"],
            ["cpu_power", "CPU-Leistung (LHM)"], ["cpu_clock", "CPU-Takt (LHM)"], ["cpu_fan", "CPU-Lüfter (LHM)"],
            ["mobo_temp", "Mainboard-Temperatur (LHM)"], ["gpu_hotspot", "GPU-Hotspot (LHM)"],
            ["gpu_power", "GPU-Leistung (LHM)"], ["gpu_clock", "GPU-Takt (LHM)"], ["gpu_fan", "GPU-Lüfter (LHM)"]]}],
    },
    "top_process": {
        "label": "Größter Verbraucher", "group": "live", "glyph": "🏆", "devices": ["deckone"],
        "desc": "Zeigt das Programm mit der höchsten Last (Platz 1, 2, 3 …), gekennzeichnet als CPU, GPU, VRAM oder RAM.",
        "fields": [
            {"name": "rank", "label": "Platz", "type": "number", "default": 0, "hint": "0 = höchste Last, 1 = zweite, …"},
            {"name": "metric", "label": "Welche Last", "type": "select", "options": [["cpu", "CPU"], ["gpu", "GPU (unter Linux/AMD: Grafikspeicher)"], ["cpu_gpu", "CPU und GPU (die größere zählt)"], ["ram", "RAM"]],
             "hint": "Die Kachel nennt immer, welche Last gemeint ist: CPU, GPU, VRAM oder RAM vor dem Programmnamen."},
        ],
    },
    "timer": {
        "label": "Timer", "group": "live", "glyph": "⏱", "devices": ["deckone"],
        "desc": "Zählt von einer eingestellten Zeit herunter; Druck startet/pausiert, langer Druck setzt zurück.",
        "fields": [
            {"name": "duration_min", "label": "Dauer (Minuten)", "type": "number", "default": 25},
            {"name": "sound", "label": "Ton am Ende", "type": "sound"},
            {"name": "style", "label": "Darstellung", "type": "select", "options": [["digital", "Digital"], ["analog", "Analog"]]},
        ],
    },
    "ha_sensor": {
        "label": "Smart-Home-Sensor", "group": "live", "glyph": "🏠", "devices": ["deckone"],
        "desc": "Zeigt den Wert einer Home-Assistant-Entity (Temperatur, Verbrauch, …).",
        "fields": [{"name": "entity_id", "label": "Entity-ID", "type": "text", "required": True, "hint": "z. B. sensor.wohnzimmer_temperatur"}],
    },
    "weather_forecast": {
        "label": "Wettervorhersage", "group": "live", "glyph": "⛅", "devices": ["deckone"],
        "desc": "Zeigt die Vorhersage für einen Tag oder eine Stunde (über Home Assistant).",
        "fields": [
            {"name": "entity_id", "label": "Wetter-Entity", "type": "text", "required": True, "hint": "z. B. weather.home"},
            {"name": "forecast_type", "label": "Zeitraum", "type": "select", "options": [["daily", "Tage"], ["hourly", "Stunden"], ["twice_daily", "Tag/Nacht"]]},
            {"name": "offset", "label": "Wie weit voraus", "type": "number", "default": 0, "hint": "0 = nächster Eintrag"},
        ],
    },
    "ha_toggle": {
        "label": "Smart-Home schalten", "group": "live", "glyph": "💡", "devices": ["deckone"],
        "desc": "Schaltet ein Gerät in Home Assistant an/aus (Licht, Steckdose, …).",
        "fields": [{"name": "entity_id", "label": "Entity-ID", "type": "text", "required": True, "hint": "z. B. light.schreibtisch"}],
    },
    "ha_cover": {
        "label": "Rollo / Jalousie", "group": "live", "glyph": "🪟", "devices": ["deckone"],
        "desc": "Fährt ein Rollo hoch oder runter (Home Assistant).",
        "fields": [
            {"name": "entity_id", "label": "Entity-ID", "type": "text", "required": True, "hint": "z. B. cover.wohnzimmer"},
            {**DIRECTION_UD, "required": True},
        ],
    },
    "page_next": {"label": "Nächste Seite", "group": "nav", "glyph": "›", "desc": "Blättert auf dem Gerät zur nächsten Seite.", "fields": []},
    "page_previous": {"label": "Vorherige Seite", "group": "nav", "glyph": "‹", "desc": "Blättert zur vorherigen Seite.", "fields": []},
    "switch_profile": {
        "label": "Profil wechseln", "group": "nav", "glyph": "⇄",
        "desc": "Schaltet das DECK ONE auf ein anderes Profil um (vom Elgato Mini oder vom DECK ONE aus).",
        "fields": [{"name": "profile", "label": "Profil", "type": "profile", "required": True}],
    },
    "live_view_toggle": {"label": "Live-Ansicht an/aus", "group": "system", "glyph": "👁", "devices": ["deckone"],
                         "desc": "Schaltet die Browser-Live-Ansicht des Geräts ein oder aus.", "fields": []},
    "open_gui": {
        "label": "Einstellungen öffnen", "group": "system", "glyph": "⚙",
        "desc": "Öffnet diese Einstellungsseite im Browser.",
        "fields": [{"name": "port", "label": "Port", "type": "number", "hint": "Leer = 8420"}],
    },
    "layout_start": {"label": "Layout starten", "group": "windows", "glyph": "▦",
                     "desc": "Startet fehlende Apps und ordnet alle Fenster an.", "fields": [LAYOUT_FIELD]},
    "layout_arrange": {"label": "Fenster anordnen", "group": "windows", "glyph": "▤",
                       "desc": "Ordnet die schon offenen Fenster nach dem Layout an.", "fields": [LAYOUT_FIELD]},
    "layout_focus": {"label": "App nach vorn", "group": "windows", "glyph": "◎",
                     "desc": "Holt das Fenster einer App nach vorn (startet sie, falls sie nicht läuft).",
                     "fields": [{"name": "app", "label": "App im Layout", "type": "text", "required": True}, LAYOUT_FIELD]},
    "layout_page": {"label": "Blättern im Vordergrundfenster", "group": "windows", "glyph": "⇆",
                    "desc": "Sendet Seite-vor/zurück an das Fenster im Vordergrund (z. B. Folien, PDF).",
                    "fields": [{"name": "direction", "label": "Richtung", "type": "select", "required": True,
                                "options": [["prev", "zurück"], ["next", "vor"]]}, LAYOUT_FIELD]},
    "layout_maximize": {"label": "Maximieren/Zurück", "group": "windows", "glyph": "⛶",
                        "desc": "Vordergrundfenster maximieren bzw. zurück in seinen Platz.", "fields": [LAYOUT_FIELD]},
    "layout_stop": {"label": "Layout beenden", "group": "windows", "glyph": "■",
                    "desc": "Beendet die vom Layout gestarteten Hintergrunddienste.", "fields": []},
    "layout_hotkey": {
        "label": "Taste an App senden", "group": "windows", "glyph": "⌨",
        "desc": "Holt das Fenster einer App nach vorn und sendet dann eine Tastenkombination.",
        "fields": [
            {"name": "app", "label": "App im Layout", "type": "text", "required": True},
            {"name": "keys", "label": "Tastenkombination", "type": "combo", "required": True},
            LAYOUT_FIELD,
        ],
    },
    "unmapped": {"label": "Nicht zugeordnet", "group": "system", "glyph": "?", "hidden": True,
                 "desc": "Aus einem Import übrig geblieben, tut nichts.", "fields": [{"name": "note", "label": "Hinweis", "type": "readonly"}]},
}

ICONS = {
    "generated": {"label": "Automatisch (Symbol + Name)", "fields": []},
    "asset": {"label": "Eigenes Bild", "fields": [{"name": "path", "label": "Bilddatei", "type": "image"}]},
    "app_icon": {"label": "Bild mit Titelleiste", "fields": [{"name": "path", "label": "Bilddatei", "type": "image"}]},
}

KNOWN_TYPES = frozenset(ACTIONS)
