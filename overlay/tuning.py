"""Feinabstimmung des Overlays: Zahlenwerte in ~/.config/jahreszeit/tuning.json (Hot-Reload) und das
Leistungsbudget (misst Rechen- und Zeichenzeit je Bild und schaltet die Qualitaetsstufe automatisch).

Qualitaetsstufen:  0 = voll, 1 = leicht (keine Kristalle/Glitzer/Tropfen, 25 % weniger Partikel),
                   2 = minimal (zusaetzlich keine Klumpen, halbe Partikelzahl)
"""
import json
import os
import time

CONF_DIR = os.path.expanduser("~/.config/jahreszeit")
TUNING_PATH = os.path.join(CONF_DIR, "tuning.json")

DEFAULTS = {
    "schnee_aufbau": 3.0,      # Schneehoehe pro Flocke (groesser = Haufen wachsen schneller)
    "sweep_masse": 2.0,        # Blaetter/Flocken pro weggewischter Haufenhoehe
    "erode_max": 0.30,         # Sturmboeen tragen Haufen hoechstens um diesen Anteil ab
    "regen_max": 380,          # Regentropfen-Obergrenze
    "partikel_faktor": 1.0,    # globaler Faktor auf die Partikelzahl
    "kristalle": True,         # sechsarmige Eiskristalle bei grossen, nahen Flocken
    "glitzer": True,           # Glitzerpunkte auf Schneehaufen
    "tropfen": True,           # Wassertropfen an Fensterunterkanten
    "klumpen": True,           # abrutschende Schneeklumpen
    "qualitaet": "auto",       # auto | 0 | 1 | 2  (feste Stufe oder automatisch nach Leistungsbudget)
    "bildrate": 0,             # Bilder pro Sekunde (0 = Kommandozeile/Standard 60); 30 halbiert die Last von X-Server und Overlay
    "neuzeichnen": "kacheln",  # kacheln | rechtecke: wie bewegte Partikel Neuzeichnen melden (Mess-Schalter)
    "profil": False,           # alle 10 s eine PROFIL-Zeile ins Log (Zeit je Zeichen-/Rechenteil)
    "budget_anteil": 0.55,     # Anteil der Bildzeit (Rechnen + Zeichnen), ab dem die Stufe sinkt
}


class Tuning:
    def __init__(self, datei=True):
        """datei=False: nur Standardwerte, nichts lesen oder schreiben (fuer Tests)."""
        self.v = dict(DEFAULTS)
        self.mtime = 0.0
        self.datei = datei
        if not datei:
            return
        os.makedirs(CONF_DIR, exist_ok=True)
        if not os.path.exists(TUNING_PATH):
            self._schreiben()
        self.load()

    def _schreiben(self):
        daten = {"_hinweis": "Aenderungen gelten sofort (Hot-Reload). Unbekannte Schluessel werden ignoriert."}
        daten.update(DEFAULTS)
        tmp = TUNING_PATH + ".neu"
        with open(tmp, "w") as f:
            json.dump(daten, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, TUNING_PATH)

    def load(self):
        """Liest die Datei; fehlerhafte oder falsch typisierte Werte fallen auf den Standard zurueck."""
        try:
            m = os.path.getmtime(TUNING_PATH)
            with open(TUNING_PATH) as f:
                roh = json.load(f)
        except (OSError, ValueError):
            return False
        neu = dict(DEFAULTS)
        for k, d in DEFAULTS.items():
            if k not in roh:
                continue
            w = roh[k]
            if isinstance(d, bool):
                if isinstance(w, bool):
                    neu[k] = w
            elif isinstance(d, (int, float)) and isinstance(w, (int, float)) and not isinstance(w, bool):
                neu[k] = type(d)(w)
            elif isinstance(d, str) and isinstance(w, (str, int)):
                neu[k] = str(w)
        self.mtime = m
        geaendert = neu != self.v
        self.v = neu
        return geaendert

    def poll(self):
        if not self.datei:
            return False
        try:
            if os.path.getmtime(TUNING_PATH) != self.mtime:
                return self.load()
        except OSError:
            pass
        return False

    def __getattr__(self, name):
        try:
            return self.__dict__["v"][name]
        except KeyError:
            raise AttributeError(name)


class Budget:
    """Misst gleitend die Zeit pro Bild (Rechnen + Zeichnen) und schlaegt eine Qualitaetsstufe vor.

    Runter: Mittelwert ueber 4 s liegt ueber dem Budget (Anteil der Bildzeit).
    Rauf:   30 s lang unter der Haelfte des Budgets. So pendelt die Stufe nicht."""

    def __init__(self, intervall_s):
        self.intervall = intervall_s
        self.mittel = 0.0
        self.stufe = 0
        self.seit_hoch = 0.0      # seit wann liegt die Last klar ueber dem Budget
        self.seit_niedrig = 0.0   # seit wann liegt sie klar darunter
        self.letzte_aenderung = 0.0

    def messen(self, rechnen_s, zeichnen_s, jetzt, anteil=0.55):
        """Gibt die (ggf. neue) Stufe zurueck. rechnen_s/zeichnen_s: Dauer des letzten Bildes."""
        last = rechnen_s + zeichnen_s
        a = 0.08
        self.mittel = last if self.mittel == 0.0 else self.mittel * (1 - a) + last * a
        grenze = self.intervall * anteil
        if self.mittel > grenze:
            self.seit_niedrig = 0.0
            self.seit_hoch = self.seit_hoch or jetzt
            if jetzt - self.seit_hoch > 4.0 and self.stufe < 2 and jetzt - self.letzte_aenderung > 4.0:
                self.stufe += 1
                self.letzte_aenderung = jetzt
                self.seit_hoch = 0.0
        elif self.mittel < grenze * 0.5:
            self.seit_hoch = 0.0
            self.seit_niedrig = self.seit_niedrig or jetzt
            if jetzt - self.seit_niedrig > 30.0 and self.stufe > 0:
                self.stufe -= 1
                self.letzte_aenderung = jetzt
                self.seit_niedrig = 0.0
        else:
            self.seit_hoch = 0.0
            self.seit_niedrig = 0.0
        return self.stufe
