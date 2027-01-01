#!/usr/bin/env python3
"""Pet-Leben (vom Desktop-Pet eingebunden): Stimmung nach Tageszeit, Figur-Eigenheiten, schlaeft bei Inaktivitaet und begruesst
bei der Rueckkehr, tanzt zu Musik, Streicheln (Maus verweilt), Kostueme (Weihnachten, Silvester, Halloween), Zahnrad beim Training.
Schalter 'pet_leben' in einstellungen.conf. Alles rein kosmetisch/verhaltensbezogen, nichts davon greift in Fenster oder Eingaben ein."""
import datetime
import json
import math
import os
import random
import time

import cairo

CACHE = os.path.expanduser("~/.cache/jahreszeit")
STATE = os.path.join(CACHE, "pet_state.json")
MUSIK = os.path.join(CACHE, "musik.txt")
STATUS = os.path.join(CACHE, "status.json")
MARTI = os.path.join(CACHE, "marti_zustand.json")     # schreibt der Push-to-talk-Dienst: zustand = ruhe|zuhoeren|denken|sprechen|fehler, fenster_t
STEUER = os.path.expanduser("~/.config/jahreszeit/pet-steuer")   # Befehle von Marti (siehe dienste/pet.py)
SCHLAF_NACH = 300.0        # s ohne Eingabe -> Pet schlaeft ein
GRUSS_AB = 600.0           # so lange weg -> Begruessung bei der Rueckkehr
STREICHEL_S = 1.1          # so lange verweilt die Maus am Pet
STREICHEL_R = 55.0         # Radius (Pixel, skaliert) um das Pet

# Eigenheiten: Gewichts-Faktoren fuer Aktivitaeten je Figur (macht jede Figur erkennbar anders)
SIGNATUR = {
    "b757": {"kreisen": 2.0, "streifen": 1.3, "kunststueck": 0.0, "gleiten": 1.8, "sturzflug": 0.0, "fensterlanden": 1.4},   # gemaechlich, Warteschleifen
    "b25": {"kreisen": 1.5, "rasten": 1.4, "gleiten": 1.6, "sturzflug": 0.2, "fensterlanden": 1.3},
    "corsair": {"kunststueck": 2.0, "streifen": 1.3, "neugierig": 1.2, "sturzflug": 2.0, "acht": 1.3},
    "bf109": {"streifen": 1.5, "kunststueck": 1.2, "rasten": 0.6, "sturzflug": 1.8},
    "extra330": {"kunststueck": 3.0, "kreisen": 1.5, "rasten": 0.5, "acht": 2.5, "sturzflug": 2.5, "gleiten": 0.5},   # Kunstflug-Show
    "minecraft": {"gehen": 1.2, "huepfen": 0.8, "rasten": 1.3, "umschauen": 1.6},
    "fortnite": {"huepfen": 2.5, "sprint": 2.0, "rasten": 0.6, "winken": 2.0},                    # zappelig
    "jarvis": {"scannen": 2.0, "schweben": 1.2, "spirale": 1.6, "pendeln": 1.3},
}
STREICHEL_SAY = {
    "b757": ["Sehr angenehm, danke!", "Passagiere sind begeistert."],
    "b25": ["Hihi, das kitzelt am Rumpf!", "Ruhig, ruhig..."],
    "corsair": ["Hey, nicht am Lack!", "Yeehaw, mehr davon!"],
    "bf109": ["Zu Befehl.", "Das war... angenehm."],
    "extra330": ["Wheee, nochmal!", "Kitzelig!"],
    "minecraft": ["Hm! Das fuehlt sich blockig gut an.", "Oink? Nein, ich bins!"],
    "fortnite": ["Emote unlocked!", "Victory Royale-Streicheln!"],
    "jarvis": ["Sensoren registrieren Zuneigung.", "Wohlbefinden: gestiegen."],
}
GRUSS_SAY = {
    "morgens": ["Guten Morgen!", "Moin! Frisch ans Werk?"],
    "mittags": ["Mahlzeit!", "Na, schon Mittagspause?"],
    "nachmittags": ["Hallo, schoen dass du da bist!"],
    "abends": ["Guten Abend!", "Schoen, dass du noch da bist."],
    "nachts": ["So spaet noch? Gute Nacht bald!", "Nachtschicht? Ich bleib dabei."],
}
RUECKKEHR_SAY = ["Willkommen zurueck!", "Da bist du ja wieder!", "Ich hab auf dich aufgepasst."]
MUSIK_SAY = ["Ooh, schoene Musik!", "Da muss ich tanzen!", "Dieser Beat!"]
TRAINING_SAY = ["Training laeuft - ich halt durch!", "Die GPU glueht, ich drueck die Daumen."]


def _lade(pfad, default):
    try:
        with open(pfad) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def kostuem_art(d=None):
    d = d or datetime.date.today()
    md = (d.month, d.day)
    if md >= (12, 1) or md <= (1, 6):
        if md in ((12, 31), (1, 1)):
            return "party"
        return "muetze"
    if (10, 24) <= md <= (11, 1):
        return "kuerbis"
    return None


def energie(stunde):
    """0.4 (Nacht) .. 1.3 (Vormittag): bestimmt, wie lebhaft das Pet ist."""
    if 7 <= stunde < 11:
        return 1.3
    if 11 <= stunde < 17:
        return 1.0
    if 17 <= stunde < 22:
        return 0.8
    return 0.45


class Leben:
    def __init__(self, pet, theme, conf_on):
        self.pet, self.theme, self.conf_on = pet, theme, conf_on
        self.t_idle = self.t_files = 0.0
        self.idle = 0.0
        self.schlaf = False
        self.max_idle = 0.0
        self.musik = False
        self.musik_gesagt = 0.0
        self.hover = 0.0
        self.last_ptr = None
        self.last_streichel = 0.0
        self.herzen = []          # [x, y, vx, alter]
        self.training = False
        self.t_training_say = time.time() + 600
        self.zahnrad = 0.0
        self.art = kostuem_art()
        self.bus = None
        self._gruss_gesagt = False
        st = _lade(STATE, {})
        self.gruss_tag = st.get("gruss")
        self.t_gruss = time.time() + 6.0     # kurz nach dem Start begruessen
        self.fenster_pause_bis = 0.0
        self.t_steuer = self.t_marti = 0.0
        self.marti = "ruhe"
        self.marti_fenster_t = None
        self.tanz_bis = 0.0
        self.schlaf_bis = 0.0       # per Befehl: schlafen bis (Eingaben wecken das Pet dann nicht)

    # ----- Hilfen -----
    def _sage(self, text, sek=4.5):
        p = self.pet
        if p.speech_timer <= 0:
            p.speech_text, p.speech_total, p.speech_timer = text, sek, sek

    def _idle_s(self):
        try:
            from gi.repository import Gio, GLib
            if self.bus is None:
                self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            r = self.bus.call_sync("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core",
                                   "org.gnome.Mutter.IdleMonitor", "GetIdletime", None, GLib.VariantType("(t)"),
                                   Gio.DBusCallFlags.NONE, 300, None)
            return r.unpack()[0] / 1000.0
        except Exception:  # noqa: BLE001
            return None

    def gewichte(self, namen, gewichte):
        """Aktivitaets-Gewichte nach Tageszeit-Energie und Figur-Eigenheit anpassen."""
        if not self.conf_on("pet_leben"):
            return gewichte
        e = energie(datetime.datetime.now().hour)
        sig = SIGNATUR.get(self.theme, {})
        res = []
        for n, w in zip(namen, gewichte):
            if n == "rasten":
                w *= 1.0 / (e * e)
            elif n in ("sprint", "kunststueck", "huepfen", "huschen", "kreisen"):
                w *= e ** 1.5
            res.append(max(0.0, w * sig.get(n, 1.0)))
        if not any(res):
            return gewichte
        return res

    # ----- pro Bild -----
    def tick(self, dt, now):
        p = self.pet
        if not self.conf_on("pet_leben"):
            self.herzen.clear()
            return
        # Dateien/Idle nur alle paar Sekunden abfragen
        if now - self.t_idle >= 3.0:
            self.t_idle = now
            i = self._idle_s()
            if i is not None:
                self.idle = i
            self._pruefe_schlaf(now)
        if now - self.t_files >= 4.0:
            self.t_files = now
            try:
                self.musik = time.time() - os.path.getmtime(MUSIK) < 4.0 and float(open(MUSIK).read() or 0) > 0.06
            except (OSError, ValueError):
                self.musik = False
            st = _lade(STATUS, {})
            self.training = bool(st.get("training")) and time.time() - st.get("t", 0) < 30
        # Begruessung (einmal pro Tag)
        if not self._gruss_gesagt and now >= self.t_gruss and not self.schlaf:
            self._gruss_gesagt = True
            heute = datetime.date.today().isoformat()
            if self.gruss_tag != heute:
                self.gruss_tag = heute
                try:
                    os.makedirs(CACHE, exist_ok=True)
                    with open(STATE, "w") as f:
                        json.dump({"gruss": heute}, f)
                except OSError:
                    pass
                h = datetime.datetime.now().hour
                art = "morgens" if 5 <= h < 11 else "mittags" if 11 <= h < 14 else "nachmittags" if 14 <= h < 18 else "abends" if 18 <= h < 23 else "nachts"
                self._sage(random.choice(GRUSS_SAY[art]), 5.0)
        # Musik: tanzen
        tanzen = self.musik or now < self.tanz_bis
        if tanzen and not self.schlaf and p.peek is None:
            w = math.sin(now * 7.0)
            if p.kind == "flying":
                p.trick_angle = 0.22 * w
            elif p.kind == "walking":
                p.tilt = 0.18 * w
                p.hop_now = True
                p.trick_timer = max(0.0, 0.5 - (now % 1.0))
            else:
                p.tilt = 0.2 * w
            if self.musik and now - self.musik_gesagt > 1200:
                self.musik_gesagt = now
                self._sage(random.choice(MUSIK_SAY))
        elif getattr(self, "_tanzte", False) and not tanzen:
            p.hop_now = False
            p.trick_angle = 0.0
            p.tilt = 0.0
        self._tanzte = tanzen
        # Marti: Befehle und Zustand (zuhoeren/denken/sprechen)
        if now - self.t_steuer >= 0.4:
            self.t_steuer = now
            self._steuerung(now)
        if now - self.t_marti >= 0.4:
            self.t_marti = now
            self._marti_zustand(now)
        if self.marti == "sprechen" and not self.schlaf and p.peek is None and p.kind != "flying":
            p.tilt = 0.06 * math.sin(now * 9.0)
        # Training: gelegentlich Mut zusprechen, Zahnrad dreht sich
        if self.training:
            self.zahnrad += dt * 2.0
            if now >= self.t_training_say:
                self.t_training_say = now + 900
                self._sage(random.choice(TRAINING_SAY), 5.0)
        # Streicheln
        if p._pointer() is not None and not self.schlaf:
            px, py = p._pointer()
            r = STREICHEL_R * p.scale_at(p.x)
            nah = math.hypot(px - p.x, py - p.y) < r
            schnell = False
            if self.last_ptr is not None and dt > 0:
                schnell = math.hypot(px - self.last_ptr[0], py - self.last_ptr[1]) / dt > 350
            self.last_ptr = (px, py)
            if nah and not schnell:
                self.hover += dt
                if self.hover >= STREICHEL_S and now - self.last_streichel > 25:
                    self.last_streichel = now
                    self.hover = 0.0
                    self._sage(random.choice(STREICHEL_SAY.get(self.theme, ["Hihi!"])), 3.5)
                    for _ in range(6):
                        self.herzen.append([random.uniform(-30, 30), random.uniform(-10, 10), random.uniform(-14, 14), 0.0])
            else:
                self.hover = max(0.0, self.hover - dt * 2)
        # Herzchen steigen
        if self.herzen:
            for h in self.herzen:
                h[1] -= 38 * dt
                h[0] += h[2] * dt
                h[3] += dt
            self.herzen = [h for h in self.herzen if h[3] < 1.7]

    def _aufwachen(self):
        """Aus dem Schlaf: fliegende Figuren starten mit Startlauf und Steigflug, statt aus dem Stand wegzuspringen."""
        p = self.pet
        p.sleeping = False
        if p.kind == "flying":
            p.act = {"name": "rasten", "t": 0.0, "init": 1, "dur": 0.0, "phase": "ab", "t0": 0.0}
        else:
            p.act = None

    def _pruefe_schlaf(self, now):
        p = self.pet
        if not self.schlaf and (self.idle >= SCHLAF_NACH or now < self.schlaf_bis):
            self.schlaf = True
            self.max_idle = self.idle
            # lange Rast: bleibt liegen, bis wieder jemand da ist
            p.act = {"name": "rasten", "t": 0.0, "init": 1, "dur": 1e9, "phase": "an" if p.kind == "flying" else "ruhe", "t0": 0.0}
            p.hop_now = False
            p.tilt = 0.0
        elif self.schlaf:
            self.max_idle = max(self.max_idle, self.idle)
            if self.idle < 5.0 and now >= self.schlaf_bis:
                self.schlaf = False
                self._aufwachen()
                if self.max_idle >= GRUSS_AB:
                    self._sage(random.choice(RUECKKEHR_SAY), 4.5)
                self.max_idle = 0.0

    # ----- Marti steuert das Pet / Pet reagiert auf Marti -----
    def _ziel_fn(self, name):
        """Funktion -> (x, y) fuer ein Ziel (oder None, wenn es nicht gefunden wird)."""
        p = self.pet
        name = (name or "maus").lower()

        def maus():
            pt = p._pointer()
            return None if pt is None else (pt[0] + 150, pt[1] - 110)

        def fenster_pos(w_name, aktiv=False):
            def f():
                try:
                    from gi.repository import Wnck
                    scr = Wnck.Screen.get_default()
                    scr.force_update()
                    kand = [w for w in scr.get_windows_stacked() if not w.is_minimized()]
                    if aktiv:
                        w = scr.get_active_window()
                    else:
                        w = next((w for w in reversed(kand) if w_name in (w.get_name() or "").lower()), None)
                    if w is None:
                        return None
                    x, y, ww, hh = w.get_geometry()
                    return (x + ww * 0.5, max(p.my + 80, y - 60))
                except Exception:  # noqa: BLE001
                    return None
            return f
        if name == "maus":
            return maus
        if name == "marti":
            return fenster_pos("marti")
        if name in ("fenster", "aktiv"):
            return fenster_pos("", True)
        if name == "links":
            return lambda: (p.ux + 220, p.air_y(p.ux + 220, 0.4))
        if name == "rechts":
            return lambda: (p.ux + p.uw - 220, p.air_y(p.ux + p.uw - 220, 0.4))
        return lambda: (p.mx + p.mw * 0.5, p.air_y(p.mx + p.mw * 0.5, 0.4))

    def _gehe_zu(self, name, bleib=10.0, solange=None, maximal=45.0):
        p = self.pet
        if self.schlaf or p.peek is not None:
            return
        p.act = {"name": "ziel", "t": 0.0, "ziel": self._ziel_fn(name), "bleib": float(bleib), "solange": solange, "max": float(maximal)}
        p.sleeping = False

    def _steuerung(self, now):
        try:
            namen = sorted(n for n in os.listdir(STEUER) if n.endswith(".json") and not n.startswith("."))
        except OSError:
            return
        p = self.pet
        for n in namen[:5]:
            pfad = os.path.join(STEUER, n)
            try:
                with open(pfad) as f:
                    b = json.load(f)
            except (OSError, ValueError):
                b = {}
            try:
                os.remove(pfad)
            except OSError:
                pass
            a = str(b.get("aktion", "")).lower()
            try:
                if a == "sagen" and b.get("text"):
                    p.speech_text = str(b["text"])[:160]
                    p.speech_total = p.speech_timer = 9.0 if b.get("wichtig") else 6.0
                    if b.get("wichtig"):
                        p._start_peek()
                elif a == "tanzen":
                    self.tanz_bis = now + float(b.get("sekunden") or 20)
                elif a == "schlafen":
                    self.schlaf_bis = now + float(b.get("sekunden") or 600)
                    self._pruefe_schlaf(now)
                elif a == "aufwecken":
                    self.schlaf_bis = 0.0
                    if self.schlaf:
                        self.schlaf = False
                        self._aufwachen()
                elif a in ("hinfliegen", "kommen", "zeigen"):
                    self._gehe_zu(b.get("ziel") or "maus", bleib=float(b.get("sekunden") or 10))
                elif a == "aktivitaet":
                    name = str(b.get("name", "")).lower()
                    if hasattr(p, "_act_" + name) and name != "ziel" and not self.schlaf:
                        p.act = {"name": name, "t": 0.0}
                        p.sleeping = False
                elif a == "kostuem":
                    art = str(b.get("art", "")).lower()
                    self.art = art if art in ("muetze", "party", "kuerbis") else None
            except Exception:  # noqa: BLE001 - ein kaputter Befehl darf das Pet nicht stoeren
                pass

    def _marti_zustand(self, now):
        st = _lade(MARTI, {})
        z = st.get("zustand", "ruhe")
        if time.time() - st.get("t", 0) > 120:     # veraltet (Dienst weg/haengt) -> ruhe
            z = "ruhe"
        alt, self.marti = self.marti, z
        if z in ("zuhoeren", "denken"):
            self._seit = getattr(self, "_seit", None) or now
            # erst nach einer kurzen Weile (kein Hin und Her bei kurzem Antippen), dann in Ruhe zur Maus
            if now - self._seit > 1.2 and not getattr(self, "_unterwegs", False) and alt in ("zuhoeren", "denken"):
                self._unterwegs = True
                self._gehe_zu("maus", solange=lambda: self.marti in ("zuhoeren", "denken"), maximal=90.0)
        else:
            self._seit = None
            self._unterwegs = False
        ft = st.get("fenster_t")
        if ft is not None and self.marti_fenster_t is None:
            self.marti_fenster_t = ft           # beim Start nicht auf alte Fenster reagieren
        elif ft is not None and ft != self.marti_fenster_t:
            self.marti_fenster_t = ft
            self._gehe_zu("marti", bleib=9.0)   # Marti zeigt seine Antwort: Pet fliegt neben sein Fenster

    # ----- Zeichnen -----
    def _scheitel(self):
        """Hoechster sichtbarer Punkt des Sprites (Pixel mit Deckkraft) relativ zur Spritemitte: (x, y, sichtbare_hoehe). Das PNG hat
        transparenten Rand - ohne diese Messung schwebt die Muetze weit ueber der Figur. Einmal berechnet."""
        if getattr(self, "_sch", None) is not None:
            return self._sch
        try:
            pb = self.pet.scaled
            w, h, rs, n = pb.get_width(), pb.get_height(), pb.get_rowstride(), pb.get_n_channels()
            px = pb.get_pixels()
            if not pb.get_has_alpha():
                raise ValueError("kein Alpha")
            alle = []
            oben, unten = None, 0
            for y in range(h):
                for x in range(w):
                    if px[y * rs + x * n + 3] > 70:
                        alle.append((x, y))
                        oben = y if oben is None else oben
                        unten = y
            if not alle:
                raise ValueError("leer")
            xs = [x for x, _y in alle]
            cx0, breite = sum(xs) / len(xs), max(xs) - min(xs)
            # Hut mittig auf den Koerper (Schwerpunkt), nicht auf die hoechste Spitze (Heckflosse, Antenne): oberster Punkt im Band um die Mitte
            band = [y for x, y in alle if abs(x - cx0) <= max(6, breite * 0.12)]
            top = min(band)
            self._sch = (cx0 - w / 2.0, top - h / 2.0, float(max(1, unten - oben)))
        except Exception:  # noqa: BLE001
            self._sch = (0.0, -self.pet.sprite_h * 0.35, float(self.pet.sprite_h))
        return self._sch

    def kostuem(self, cr, sprite_w, sprite_h):
        """Im Sprite-Koordinatensystem (nach dem Sprite zeichnen): Muetze/Huetchen auf der Oberkante."""
        if not self.art or not self.conf_on("pet_leben"):
            return
        sx, sy, sichtbar = self._scheitel()
        s = max(0.55, min(1.2, sichtbar / 95.0))
        cr.save()
        cr.translate(sx, sy + 5 * s)     # Basis der Muetze sitzt knapp unter dem hoechsten Punkt der Figur
        cr.rotate(-0.18)
        cr.scale(s, s)
        if self.art == "muetze":
            cr.move_to(-14, 0)
            cr.curve_to(-12, -14, -2, -26, 10, -30)
            cr.curve_to(14, -22, 16, -8, 15, 0)
            cr.close_path()
            cr.set_source_rgb(0.80, 0.10, 0.12)
            cr.fill()
            cr.rectangle(-16, -3, 33, 7)
            cr.set_source_rgb(0.97, 0.97, 0.97)
            cr.fill()
            cr.arc(12, -32, 4.5, 0, math.tau)
            cr.fill()
        elif self.art == "party":
            cr.move_to(-11, 0)
            cr.line_to(11, 0)
            cr.line_to(0, -32)
            cr.close_path()
            cr.set_source_rgb(0.25, 0.55, 0.95)
            cr.fill()
            cr.set_source_rgb(1.0, 0.85, 0.2)
            for k in (-6, 0, 6):
                cr.arc(k * 0.8, -8 - abs(k), 1.8, 0, math.tau)
                cr.fill()
            cr.arc(0, -33, 3.5, 0, math.tau)
            cr.set_source_rgb(0.95, 0.35, 0.55)
            cr.fill()
        elif self.art == "kuerbis":
            cr.save()
            cr.scale(1.0, 0.8)
            cr.arc(0, -10, 14, 0, math.tau)
            cr.set_source_rgb(0.95, 0.50, 0.08)
            cr.fill()
            cr.restore()
            cr.rectangle(-2, -25, 4, 7)
            cr.set_source_rgb(0.25, 0.45, 0.12)
            cr.fill()
        cr.restore()

    def zeichne(self, cr, mitte_x, mitte_y):
        """Fenster-Koordinaten (nach dem Sprite): Herzchen und Trainings-Zahnrad. (mitte_x, mitte_y) = Spritemitte."""
        if not self.conf_on("pet_leben"):
            return
        for x, y, _vx, alter in self.herzen:
            a = max(0.0, 1.0 - alter / 1.7)
            cr.save()
            cr.translate(mitte_x + x, mitte_y - 32 + y)
            cr.scale(0.8 + 0.2 * a, 0.8 + 0.2 * a)
            cr.move_to(0, 4)
            cr.curve_to(-9, -3, -5, -10, 0, -5)
            cr.curve_to(5, -10, 9, -3, 0, 4)
            cr.set_source_rgba(0.95, 0.25, 0.40, a)
            cr.fill()
            cr.restore()
        z = self.marti
        if z != "ruhe":
            t = time.time()
            cr.save()
            cr.translate(mitte_x, mitte_y - 62)
            if z == "zuhoeren":          # Aufnahme: pulsierender Punkt mit Wellen
                a = 0.55 + 0.45 * math.sin(t * 6)
                cr.arc(0, 0, 5, 0, math.tau)
                cr.set_source_rgba(0.95, 0.25, 0.25, a)
                cr.fill()
                for r in (10, 15):
                    cr.arc(0, 0, r, -0.9, 0.9)
                    cr.set_source_rgba(0.95, 0.35, 0.35, a * 0.6)
                    cr.set_line_width(1.6)
                    cr.stroke()
            elif z == "denken":          # drei springende Punkte
                for i in range(3):
                    cr.arc((i - 1) * 11, -4 * abs(math.sin(t * 5 - i * 0.7)), 3.2, 0, math.tau)
                    cr.set_source_rgba(0.85, 0.9, 1.0, 0.95)
                    cr.fill()
            elif z == "sprechen":        # Schallwellen
                for k in range(3):
                    ph = (t * 1.6 + k / 3) % 1.0
                    cr.arc(0, 0, 6 + ph * 16, -0.8, 0.8)
                    cr.set_source_rgba(0.6, 0.9, 1.0, (1 - ph) * 0.9)
                    cr.set_line_width(2.0)
                    cr.stroke()
            elif z == "fehler":
                cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                cr.set_font_size(18)
                cr.set_source_rgba(1.0, 0.8, 0.3, 0.95)
                cr.move_to(-5, 6)
                cr.show_text("?")
            cr.restore()
        if self.training:
            cr.save()
            cr.translate(mitte_x + 46, mitte_y - 46)
            cr.rotate(self.zahnrad)
            cr.set_source_rgba(0.75, 0.82, 0.95, 0.85)
            for k in range(8):
                cr.save()
                cr.rotate(k * math.tau / 8)
                cr.rectangle(-2.2, -9.5, 4.4, 5)
                cr.fill()
                cr.restore()
            cr.arc(0, 0, 6.5, 0, math.tau)
            cr.fill()
            cr.set_operator(cairo.OPERATOR_CLEAR)
            cr.arc(0, 0, 2.6, 0, math.tau)
            cr.fill()
            cr.restore()
