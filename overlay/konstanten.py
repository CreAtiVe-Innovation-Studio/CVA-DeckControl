"""Konstanten des Overlays: Wetter-Codes, Pet-Sprueche und -Parameter, Farben, Jahreszeiten-Tabelle.
Zahlenwerte zum Feinabstimmen stehen in tuning.py / ~/.config/jahreszeit/tuning.json."""
import os

BUCKET = 4
EDGE_INSET = 12
TILE = 64
RAIN_CODES = {176, 185, 263, 266, 281, 284, 293, 296, 299, 302, 305, 308, 311, 314, 353, 356, 359, 386, 389,
              182, 317, 320, 362, 365}
SNOW_CODES = {179, 227, 230, 323, 326, 329, 332, 335, 338, 350, 368, 371, 374, 377, 392, 395}
THUNDER_CODES = {200, 386, 389, 392, 395}
FOG_CODES = {143, 248, 260}
LIGHT_CODES = {176, 179, 263, 266, 293, 296, 323, 326, 353, 368, 182, 185}
HEAVY_CODES = {305, 308, 335, 338, 356, 359, 371, 230, 227, 389, 395}
# Die folgenden fuenf Werte sind nur noch Standardwerte: wirksam sind die Werte aus tuning.json (siehe tuning.py)
RAIN_MAX = 380
SCHNEE_AUFBAU = 3.0   # Schneehoehe pro Flocke: baut sichtbare Haufen in Minuten statt Stunden auf
PILE_SPREAD = 1.94   # Pile.add verteilt amt auf Nachbarspalten: 1 + 2*0.35 + 2*0.12
SWEEP_MASSE = 2.0   # Blaetter pro weggewischter Haufenhoehe (Haufen verschmiert jedes Blatt auf ~2x Hoehe)
ERODE_MAX = 0.30   # Sturmboeen tragen Haufen auf Fenstern um hoechstens 30 % ab
TEST_WEATHER = {
    "klar": dict(code=113, wind_kmh=5, wind_deg=250, precip_mm=0, temp=18),
    "regen": dict(code=302, wind_kmh=18, wind_deg=250, precip_mm=2, temp=9),
    "starkregen": dict(code=308, wind_kmh=30, wind_deg=250, precip_mm=6, temp=9),
    "gewitter": dict(code=389, wind_kmh=48, wind_deg=250, precip_mm=8, temp=14),
    "sturm": dict(code=119, wind_kmh=75, wind_deg=250, precip_mm=0, temp=8),
    "schnee": dict(code=332, wind_kmh=10, wind_deg=300, precip_mm=2, temp=-2),
    "nebel": dict(code=248, wind_kmh=3, wind_deg=90, precip_mm=0, temp=5),
}
DEFAULT_LAT, DEFAULT_LON = 52.52, 13.40   # Ersatzwert (Berlin), bis der Wetterabruf den Standort per IP liefert

SAY_PATH = os.path.expanduser("~/.config/jahreszeit/pet-say.txt")
PET_SAY = {
    "flying": {
        "regen": ["Regen! Scheibenwischer an.", "Nasse Fluegel, volle Kraft!"],
        "gewitter": ["Blitz voraus - ausweichen!", "Das war knapp!"],
        "blitz": ["Wow, das hat gekracht!", "Autsch, zu hell!"],
        "sturm": ["Turbulenzen! Gut festhalten.", "Gegenwind, juhu!"],
        "schnee": ["Schnee! Vorsichtig landen.", "Enteisung laeuft."],
        "nebel": ["Sicht null - Instrumentenflug."],
        "sonnenaufgang": ["Guten Morgen, Startfreigabe!"],
        "sonnenuntergang": ["Goldene Stunde - perfekt!"],
        "nacht": ["Nachtflug, Lichter an."],
        "musik": ["Mit Musik fliegt's sich besser!"],
        "halloween": ["Buh! Fledermaeuse im Anflug!"],
        "weihnachten": ["Frohe Weihnachten!"],
        "silvester": ["Feuerwerk! Abstand halten!"],
    },
    "walking": {
        "regen": ["Regen! Schnell unterstellen.", "Pfuetzen-Sprung!"],
        "gewitter": ["Das Donnern ist laut!"],
        "blitz": ["Puh, das war hell!"],
        "sturm": ["Der Wind pustet mich um!"],
        "schnee": ["Schnee! Zeit fuer Spuren."],
        "nebel": ["Ich seh die Hand vor Augen nicht."],
        "sonnenaufgang": ["Guten Morgen!"],
        "sonnenuntergang": ["Was fuer ein Abendrot."],
        "nacht": ["Nacht. Fackeln raus!"],
        "musik": ["Tanzen wir?"],
        "halloween": ["Gruselig hier!"],
        "weihnachten": ["Frohe Weihnachten!"],
        "silvester": ["Raketen! Cool!"],
    },
    "floating": {
        "regen": ["Niederschlag erkannt."],
        "gewitter": ["Gewitterwarnung aktiv."],
        "blitz": ["Elektrische Entladung registriert."],
        "sturm": ["Windgeschwindigkeit erhoeht."],
        "schnee": ["Schneefall. Die Temperatur sinkt."],
        "nebel": ["Sichtweite eingeschraenkt."],
        "sonnenaufgang": ["Guten Morgen, Sir."],
        "sonnenuntergang": ["Sonnenuntergang beginnt."],
        "nacht": ["Nachtmodus aktiviert."],
        "musik": ["Audioquelle erkannt."],
        "halloween": ["Frohes Halloween, Sir."],
        "weihnachten": ["Frohe Weihnachten, Sir."],
        "silvester": ["Frohes neues Jahr, Sir."],
    },
}
PET_CLASSES = {"Desktop-pet.py", "desktop-pet.py"}
PET_KIND = {"jarvis": "floating", "minecraft": "walking", "fortnite": "walking"}
# Radius, Abstossung, Mitnahme durch Eigengeschwindigkeit, Mindesttempo zum Wegfegen von Haufen
PET_PARAMS = {"flying": (75, 800, 6, 25), "walking": (55, 600, 3, 8), "floating": (60, 350, 0, 1e9)}
PET_CENTER_DY = 125
UNIT = {"winter": 1.0, "herbst": 1.3, "fruehling": 0.6, "sommer": 0.0}
IGNORE = {"desktop-pet.py", "Desktop-pet.py", "taskbar.py", "Taskbar.py", "Conky", "conky"}


LEAF_COLORS = [(0.80, 0.33, 0.10), (0.90, 0.55, 0.12), (0.72, 0.18, 0.12),
               (0.85, 0.70, 0.20), (0.55, 0.35, 0.15)]
PETAL_COLORS = [(0.98, 0.76, 0.83), (1.0, 0.86, 0.90), (0.95, 0.68, 0.78)]

SEASONS = {
    "winter": dict(count=230, cap=22, settles=True),
    "herbst": dict(count=70, cap=11, settles=True),
    "fruehling": dict(count=90, cap=6, settles=True),
    "sommer": dict(count=45, cap=0, settles=False),
}
