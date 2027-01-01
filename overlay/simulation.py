"""Gemeinsamer Kern des Overlays (Linux/GTK und Windows/Qt): Physik, Wetter, Himmel und Zeichnen.

Plattformabhaengig bleiben in den Unterklassen (jahreszeit.py / windows/jahreszeit_win.py): Fenster, Eingabe, Fensterliste,
Tray, Hintergrund-Threads, Zeitgeber, flush (Neuzeichnen melden) und die beiden Haken primary_geo() und clip_region()."""
import datetime
import math
import random
import sys
import time

import cairo

from astro import season_of, sun_position
from einstellungen import EFFEKTE, Settings
from feiertage import FEIERTAGE, Feiertag, aktiver_feiertag
from konstanten import *   # noqa: F401,F403
from modell import Drop, Particle, Pile, WinInfo
from tuning import Budget, Tuning

PANEL_HOEHE = 34   # GNOME-Leiste oben auf dem Hauptmonitor (px)


def moon_phase(dt_utc):
    days = (dt_utc - datetime.datetime(2000, 1, 6, 18, 14, tzinfo=datetime.timezone.utc)).total_seconds() / 86400
    return (days / 29.530588853) % 1.0


def lerp4(a, b, f):
    return tuple(a[i] + (b[i] - a[i]) * f for i in range(4))


def mood_of(el):
    warm, dusk, night = (1.0, 0.58, 0.25, 0.04), (0.35, 0.25, 0.55, 0.06), (0.03, 0.06, 0.30, 0.10)
    if el >= 12:
        return (1.0, 0.6, 0.25, 0.0)
    if el >= 0:
        return lerp4((1.0, 0.6, 0.25, 0.0), warm, (12 - el) / 12)
    if el >= -6:
        return lerp4(warm, dusk, -el / 6)
    if el >= -14:
        return lerp4(dusk, night, (-6 - el) / 8)
    return night


class Simulation:
    def sim_init(self, season, density, fps, stimmung=1.0, himmel=True, fake_time=None, feiertag="auto"):
        """Gemeinsamer Zustand von Physik und Zeichnen (Linux und Windows); Fenster/Eingabe setzt die Plattform-Klasse."""
        self.base_season = season
        self.density = density
        self.season = season
        self.cfg = SEASONS[season]
        self.target = int(self.cfg["count"] * density)
        self.weather = None
        self.wind_x = 0.0
        self.wind_now = 0.0      # wirksamer Wind inkl. zufaelliger Drehungen
        self.wind_f = 1.0        # Richtungsfaktor +1 .. -1, gleitet weich
        self.wind_ziel = 1.0
        self.wind_wechsel = time.monotonic() + 30.0
        self.rain_int = 0.0
        self.storm = False
        self.fog = False
        self.drops = []
        self.splashes = []
        self.tropfen = []          # Wassertropfen an Fensterunterkanten: [x, y, vy, zustand(0 haengt, 1 faellt), alter, groesse]
        self.walls = []
        self.flash = 0.0
        self.echo = 0.0
        self.next_flash = 8.0
        self.wprobe = None
        self.lat, self.lon = DEFAULT_LAT, DEFAULT_LON
        self.cloud = 0.0
        self.strength = stimmung
        self.sky_on = himmel
        self.fake_time = fake_time
        self.mood = (0.0, 0.0, 0.0, 0.0)
        self.body = None
        self.last_sky = -99.0
        self.last_say = -99.0
        self.vram_pause = False
        self.eco = False
        self.frame = 0
        self.tune = Tuning()
        self.qual = 0              # Qualitaetsstufe 0 voll / 1 leicht / 2 minimal (tuning.py)
        self.prof = {}
        self.sky_sig = None
        self.melt_dt = 0.0
        self.prof_t = 0.0
        self.t_zeichnen = 0.0      # Zeichenzeit seit dem letzten Bild
        self.gesperrt = False      # Bildschirmsperre aktiv
        self.neustart = False      # Monitor-Konfiguration geaendert -> mit Code 75 beenden, systemd startet neu
        self.stars = []            # Sternschnuppen: [x, y, vx, vy, alter, lebensdauer]
        self.next_star = 20.0
        self.flies = []            # Gluehwuermchen: [x, y, vx, vy, phase]
        self.last_fly = 0.0
        self.last_vram = -99.0
        self.vram_ok_since = 0.0
        self.holiday = None
        self.holiday_name = None
        self.holiday_mode = feiertag
        self.music = 0.0
        self.bass_avg = 0.0
        self.last_beat = 0.0
        self.beat_pending = False
        self.music_loud = 0.0
        self.music_quiet = 0.0
        self.music_said = False
        self.mprobe = None
        self.wet = 0.0
        self.wet_drawn = 0.0
        self.puddles = {}
        self.phase = None
        self.prev_wx = None
        self.fps_arg = fps
        self.aktiv_bis = 0.0
        self.interval = self._soll_intervall()
        self.budget = Budget(self.interval / 1000.0)
        self.set = Settings()
        self.f = {k: True for k, _ in EFFEKTE}
        self.paused = set()
        self.last_conf = 0.0
        self.rain_raw = 0.0
        self.storm_raw = False
        self.fog_raw = False
        self.wind_raw = 0.0
        self.flash_on = False
        self.particles = []
        self.piles = {}
        self.last_pos = {}
        self.wins = []
        self.dirty = set()
        self.rects = []            # genaue Neuzeichen-Rechtecke (x, y, b, h), zusaetzlich zu den Kacheln in self.dirty
        self.full = True
        self.sig = None
        self.t0 = time.monotonic()
        self.last = self.t0
        self.last_poll = 0.0
        self.ptr = (0, 0)
        self.ptr_v = (0.0, 0.0)
        self.pet_pos = None
        self.pet_last = None
        self.pet_v = (0.0, 0.0)
        self.pet_theme_cache = {}

    def say(self, event):
        if not self.f["pet_spricht"] or self.pet_pos is None:
            return
        now = time.monotonic()
        if now - self.last_say < 25:
            return
        lines = PET_SAY.get(self.pet_pos[2], PET_SAY["flying"]).get(event)
        if not lines:
            return
        self.last_say = now
        try:
            tmp = SAY_PATH + ".tmp"
            with open(tmp, "w") as fh:
                fh.write(random.choice(lines))
            os.replace(tmp, SAY_PATH)
        except OSError:
            pass

    def on_settings_changed(self):
        self.f = {k: self.set.get(k) for k, _ in EFFEKTE}
        if not self.f["partikel"]:
            self.particles = []
        if not self.f["haufen"]:
            self.piles = {}
            self.last_pos = {}
        self.refresh_weather_flags()
        self.apply_visibility()
        self.update_music_probe()
        if not self.f["feiertage"]:
            self.holiday = None
            self.holiday_name = None
        self.last_sky = -99.0
        self.full = True
        self.tray.sync()
        self.tray.update_icon(self.f["overlay"], self.vram_pause)

    def refresh_weather_flags(self):
        f = self.f
        self.rain_int = self.rain_raw if f["regen"] else 0.0
        self.storm = self.storm_raw
        self.flash_on = self.storm_raw and f["blitz"]
        self.fog = self.fog_raw and f["nebel"]
        self.wind_x = self.wind_raw if f["wetterwind"] else 0.0
        if not self.rain_int:
            self.drops = []
            self.splashes = []

    def apply_weather(self, w):
        self.weather = w
        self.cloud = float(w.get("cloud", 0))
        if "lat" in w:
            self.lat, self.lon = float(w["lat"]), float(w["lon"])
            self.last_sky = -99.0
        code = int(w["code"])
        mm = float(w.get("precip_mm", 0))
        kind = "snow" if code in SNOW_CODES else "rain" if code in RAIN_CODES else None
        inten = 0.3 if code in LIGHT_CODES else 1.0 if code in HEAVY_CODES else 0.6
        if kind is None and mm > 0.3:
            kind, inten = "rain", min(1.0, mm / 4)
        kmh = float(w.get("wind_kmh", 0))
        self.storm_raw = code in THUNDER_CODES or kmh >= 50
        self.fog_raw = code in FOG_CODES
        self.wind_raw = max(-450.0, min(450.0, -math.sin(math.radians(float(w.get("wind_deg", 0)))) * kmh * 6))
        self.rain_raw = inten if kind == "rain" else 0.0
        self.refresh_weather_flags()
        state = (kind, code in THUNDER_CODES, self.storm_raw, self.fog_raw)
        if self.prev_wx is not None and state != self.prev_wx:
            if code in THUNDER_CODES:
                self.say("gewitter")
            elif kind == "rain":
                self.say("regen")
            elif kind == "snow":
                self.say("schnee")
            elif self.storm_raw:
                self.say("sturm")
            elif self.fog_raw:
                self.say("nebel")
        self.prev_wx = state
        new_season = "winter" if kind == "snow" else self.base_season
        if new_season != self.season:
            self.season = new_season
            self.cfg = SEASONS[new_season]
            self.target = int(self.cfg["count"] * self.density)
            self.particles = []
            self.piles = {}
            self.last_pos = {}
        if kind == "snow":
            self.target = int(self.cfg["count"] * self.density * (0.6 + 0.8 * inten))
        self.full = True
        print("Wetter:", w.get("desc", code), "%s C" % w.get("temp"), "Wind %s km/h" % kmh,
              "Regen" if self.rain_int else "Schnee" if kind == "snow" else "trocken",
              "Gewitter/Sturm" if self.storm else "", flush=True)
        self.tray.set_status("%s, %s C, %s" % (w.get("desc", code), w.get("temp", "?"), w.get("area", "")))

    def update_sky(self, t):
        if t - self.last_sky < 15:
            return
        self.last_sky = t
        n = datetime.datetime.now().astimezone()
        if self.fake_time:
            n = n.replace(hour=self.fake_time[0], minute=self.fake_time[1], second=0)
        utc = n.astimezone(datetime.timezone.utc)
        name = None
        if self.f["feiertage"]:
            if self.holiday_mode == "auto":
                name = aktiver_feiertag(n)
            elif self.holiday_mode in FEIERTAGE:
                name = self.holiday_mode
        if name != self.holiday_name:
            self.holiday_name = name
            self.holiday = Feiertag(name, self.monitors, self.primary_index()) if name else None
            if name:
                self.say(name)
        el, az = sun_position(self.lat, self.lon, utc)
        r, g, b, a = mood_of(el)
        phase = "nacht" if el < -6 else "tag" if el > 6 else "daemmerung"
        if self.phase is not None and phase != self.phase:
            if phase == "nacht":
                self.say("nacht")
            elif phase == "daemmerung" and self.phase == "nacht":
                self.say("sonnenaufgang")
            elif phase == "daemmerung" and self.phase == "tag":
                self.say("sonnenuntergang")
        self.phase = phase
        a *= self.strength if self.f["stimmung"] else 0.0
        extra = 0.0
        if self.storm:
            extra = 0.04
        elif self.rain_int:
            extra = 0.025 * self.rain_int
        elif self.fog:
            extra = 0.0
        self.mood = (r, g, b, min(0.15, a + (extra * self.strength if self.f["stimmung"] else 0.0)))
        self.body = None
        if self.sky_on and self.f["himmel"]:
            geo = self.primary_geo()
            if geo is not None:
                clear = max(0.12, 1 - 0.75 * self.cloud / 100)
                if self.storm or self.rain_int or self.fog or self.season == "winter" and self.weather and self.weather.get("code") in SNOW_CODES:
                    clear = 0.12
                if el > -2:
                    frac = max(0.0, min(1.0, (az - 90) / 180))
                    warm = max(0.0, min(1.0, el / 25))
                    col = lerp4((1.0, 0.55, 0.25, 0), (1.0, 0.95, 0.7, 0), warm)
                    alpha = clear * max(0.0, min(1.0, (el + 2) / 6)) * 0.75
                    self.body = (geo.x + geo.width * (0.08 + 0.84 * frac),
                                 geo.y + 112 - 64 * math.sin(math.pi * frac), "sun", alpha, col[:3])
                elif el < 0:
                    frac = max(0.0, min(1.0, ((az - 270) % 360) / 180))
                    alpha = clear * min(1.0, -el / 6) * 0.9
                    self.body = (geo.x + geo.width * (0.08 + 0.84 * frac),
                                 geo.y + 112 - 64 * math.sin(math.pi * frac), "moon", alpha, moon_phase(utc))
        sig = (tuple(round(v, 2) for v in self.mood),
               None if self.body is None else (round(self.body[0] / 6), round(self.body[1] / 6), self.body[2], round(self.body[3], 2)))
        if sig != self.sky_sig:   # nur neu zeichnen, wenn sich Toenung oder Sonne/Mond sichtbar geaendert haben (nicht alle 15 s)
            self.sky_sig = sig
            self.full = True

    def step_rain(self, dt, t):
        if self.rain_int > 0:
            want = int(self.tune.regen_max * self.rain_int)
            if len(self.drops) < want:
                for _ in range(min(want - len(self.drops), int(want * dt * 4) + 1)):
                    m = random.choice(self.monitors)
                    d = Drop()
                    d.vx = self.wind_now * 0.55 + random.uniform(-15, 15)
                    d.vy = random.uniform(900, 1250)
                    d.x = m[0] + random.uniform(-200, m[2] + 200)
                    d.y = m[1] - random.uniform(0, 80)
                    d.a = random.uniform(0.25, 0.5)
                    self.drops.append(d)
        keep = []
        for d in self.drops:
            ox, oy = d.x, d.y
            fs = self.scale_at(d.x)
            d.x += d.vx * dt * fs
            d.y += d.vy * dt * fs
            hit = False
            for wi in self.walls:
                if wi.x <= d.x <= wi.x + wi.w and oy < wi.y <= d.y and not self.covered(wi, d.x, wi.y):
                    if wi.xid != -2 and len(self.splashes) < 90:
                        self.splashes.append([d.x, wi.y, 0.0])
                    hit = True
                    break
            m = self.monitor_at(d.x)
            if hit or m is None or d.y > m[1] + m[3]:
                continue
            keep.append(d)
        self.drops = keep
        if keep:
            self.full = True
        alive = []
        for sp in self.splashes:
            sp[2] += dt
            self.mark(sp[0], sp[1], 14)
            if sp[2] < 0.25:
                alive.append(sp)
        self.splashes = alive
        self.step_tropfen(dt)
        if self.flash_on:
            if t >= self.next_flash:
                self.flash = 1.0
                self.say("blitz")
                self.echo = t + 0.22
                self.next_flash = t + random.uniform(6, 22)
            if self.echo and t >= self.echo:
                self.flash = 0.8
                self.echo = 0.0
        if self.flash > 0:
            self.flash = max(0.0, self.flash - dt * 3.2)
            self.full = True

    def step_tropfen(self, dt):
        """Regenwasser sammelt sich an der Unterkante von Fenstern, bildet Tropfen, die anwachsen und abfallen."""
        nass = max(self.rain_int, self.wet * 0.45)
        if nass > 0.12 and self.tune.tropfen and self.qual < 1 and self.walls and len(self.tropfen) < 26 and random.random() < dt * 5.0 * nass:
            wi = random.choice(self.walls)
            m = self.monitor_at(wi.x + wi.w / 2)
            if wi.xid > 0 and wi.w > 160 and m is not None and wi.y + wi.h < m[1] + m[3] - 24:
                x = wi.x + random.uniform(0.06, 0.94) * wi.w
                y = wi.y + wi.h
                if not self.covered(wi, x, y - 1):
                    self.tropfen.append([x, y, 0.0, 0, 0.0, random.uniform(1.6, 2.6)])
        keep = []
        for d in self.tropfen:
            self.mark(d[0], d[1], 10)
            d[4] += dt
            if d[3] == 0:
                if d[4] > 0.9 + d[5] * 0.3:   # lange genug gewachsen: loest sich
                    d[3], d[2] = 1, 20.0
            else:
                fs = self.scale_at(d[0])
                d[2] += 1500.0 * dt * fs
                ny = d[1] + d[2] * dt * fs
                treffer = False
                for wi in self.walls:
                    if wi.x <= d[0] <= wi.x + wi.w and d[1] < wi.y <= ny and not self.covered(wi, d[0], wi.y):
                        if len(self.splashes) < 90:
                            self.splashes.append([d[0], wi.y, 0.0])
                        treffer = True
                        break
                d[1] = ny
                m = self.monitor_at(d[0])
                if treffer or m is None or d[1] > m[1] + m[3]:
                    continue
            self.mark(d[0], d[1], 10)
            keep.append(d)
        self.tropfen = keep
        if keep:
            self.full = True

    def draw_tropfen(self, cr, mx, my, mw, mh):
        for x, y, vy, zust, alter, gr in self.tropfen:
            if not (mx - 10 <= x <= mx + mw + 10 and my - 40 <= y <= my + mh + 10):
                continue
            if zust == 0:
                r = gr * min(1.0, 0.35 + alter / 1.1)
                # haengender Tropfen: kleine Perle mit Glanzpunkt
                cr.set_source_rgba(0.62, 0.78, 0.98, 0.55)
                cr.save()
                cr.translate(x, y + r * 0.5)
                cr.scale(0.85, 1.15)
                cr.arc(0, 0, r, 0, math.tau)
                cr.fill()
                cr.restore()
                cr.set_source_rgba(1, 1, 1, 0.8)
                cr.arc(x - r * 0.25, y + r * 0.2, max(0.5, r * 0.28), 0, math.tau)
                cr.fill()
            else:
                ln = min(24.0, vy * 0.02)
                g = cairo.LinearGradient(x, y - ln, x, y)
                g.add_color_stop_rgba(0, 0.62, 0.78, 0.98, 0.0)
                g.add_color_stop_rgba(1, 0.70, 0.84, 1.0, 0.75)
                cr.set_source(g)
                cr.set_line_width(1.5)
                cr.move_to(x, y - ln)
                cr.line_to(x, y)
                cr.stroke()

    def step_funken(self, dt, t):
        """Sternschnuppen in klaren Naechten und Gluehwuermchen an warmen Sommer-/Herbstabenden."""
        f = self.f
        klar = not (self.rain_int or self.fog or self.storm) and self.cloud < 70
        if f["sternschnuppen"] and self.phase == "nacht" and klar and self.monitors and t >= self.next_star:
            self.next_star = t + random.uniform(25, 70)
            m = random.choice(self.monitors)
            ang = math.radians(random.uniform(18, 38))
            sp = random.uniform(1100, 1700) * self.scale_at(m[0] + m[2] / 2)
            self.stars.append([m[0] + random.uniform(0.1, 0.8) * m[2], m[1] + random.uniform(0.03, 0.28) * m[3],
                               math.cos(ang) * sp, math.sin(ang) * sp, 0.0, random.uniform(0.7, 1.1)])
        keep = []
        for st in self.stars:
            self.mark(st[0] - st[2] * 0.2, st[1] - st[3] * 0.2, 70)
            st[0] += st[2] * dt
            st[1] += st[3] * dt
            st[4] += dt
            self.mark(st[0], st[1], 70)
            if st[4] < st[5]:
                keep.append(st)
        self.stars = keep
        warm = not self.weather or float(self.weather.get("temp", 15)) >= 8
        want = (6 if self.eco else 12) if (f["gluehwuermchen"] and self.phase in ("nacht", "daemmerung")
                                          and self.season in ("sommer", "herbst") and not self.rain_int and not self.storm and warm) else 0
        if len(self.flies) < want and t - self.last_fly > 0.8:
            self.last_fly = t
            m = random.choice(self.monitors)
            self.flies.append([m[0] + random.uniform(0.05, 0.95) * m[2], m[1] + random.uniform(0.35, 0.92) * m[3],
                               random.uniform(-20, 20), random.uniform(-20, 20), random.uniform(0, math.tau)])
        elif len(self.flies) > want and self.flies:
            self.mark(self.flies[0][0], self.flies[0][1], 24)
            self.flies.pop(0)
        for fl in self.flies:
            self.mark(fl[0], fl[1], 24)
            fl[2] = max(-45.0, min(45.0, fl[2] + random.uniform(-1, 1) * 70 * dt))
            fl[3] = max(-35.0, min(35.0, fl[3] + random.uniform(-1, 1) * 70 * dt))
            dx, dy = fl[0] - self.ptr[0], fl[1] - self.ptr[1]
            d = math.hypot(dx, dy)
            if self.f["maus"] and d < 140:   # scheu: weicht der Maus aus
                fl[2] += dx / (d or 1) * 380 * dt
                fl[3] += dy / (d or 1) * 380 * dt
            fs = self.scale_at(fl[0])
            fl[0] += fl[2] * dt * fs
            fl[1] += fl[3] * dt * fs
            m = self.monitor_at(fl[0])
            if m is None:
                m = self.monitors[0]
                fl[0] = m[0] + m[2] / 2
            if fl[0] < m[0] + 140:   # sanft zur Mitte lenken, damit sie nicht an den Raendern kleben
                fl[2] += 90 * dt
            elif fl[0] > m[0] + m[2] - 140:
                fl[2] -= 90 * dt
            if fl[1] < m[1] + 160:
                fl[3] += 90 * dt
            elif fl[1] > m[1] + m[3] - 100:
                fl[3] -= 90 * dt
            fl[1] = max(m[1] + 40, min(m[1] + m[3] - 40, fl[1]))
            fl[0] = max(m[0] + 10, min(m[0] + m[2] - 10, fl[0]))
            self.mark(fl[0], fl[1], 24)

    def draw_funken(self, cr, mx, my, mw, mh, t):
        for x, y, vx, vy, age, life in self.stars:
            if not (mx - 150 <= x <= mx + mw + 150 and my - 150 <= y <= my + mh + 150):
                continue
            a = math.sin(math.pi * min(1.0, age / life))
            sp = math.hypot(vx, vy)
            tx, ty = x - vx / sp * sp * 0.16, y - vy / sp * sp * 0.16
            g = cairo.LinearGradient(tx, ty, x, y)
            g.add_color_stop_rgba(0, 0.8, 0.88, 1.0, 0.0)
            g.add_color_stop_rgba(1, 0.95, 0.97, 1.0, 0.85 * a)
            cr.set_source(g)
            cr.set_line_width(2.0)
            cr.move_to(tx, ty)
            cr.line_to(x, y)
            cr.stroke()
            cr.set_source_rgba(1, 1, 1, 0.9 * a)
            cr.arc(x, y, 2.0, 0, math.tau)
            cr.fill()
        for x, y, _vx, _vy, ph in self.flies:
            if not (mx - 30 <= x <= mx + mw + 30 and my - 30 <= y <= my + mh + 30):
                continue
            k = self.scale_at(x)
            b = 0.5 + 0.5 * math.sin(t * 1.6 + ph)
            for rr, al in ((11, 0.10), (6.5, 0.26), (2.4, 0.95)):
                cr.set_source_rgba(0.86, 1.0, 0.42, al * (0.25 + 0.75 * b))
                cr.arc(x, y, rr * k, 0, math.tau)
                cr.fill()

    def mark(self, x, y, r):
        for tx in range(int((x - r) // TILE), int((x + r) // TILE) + 1):
            for ty in range(int((y - r) // TILE), int((y + r) // TILE) + 1):
                self.dirty.add((tx, ty))

    def mark_rect(self, x, y, w, h):
        for tx in range(int(x // TILE), int((x + w) // TILE) + 1):
            for ty in range(int(y // TILE), int((y + h) // TILE) + 1):
                self.dirty.add((tx, ty))

    def seam_adjust(self, p, ox):
        """Beim Ueberqueren der gemeinsamen Monitorkante springt das Partikel auf die physisch passende Hoehe des
        Nachbarmonitors (und zurueck), damit Blaetter auf gleicher Hoehe weiterfliegen - ohne schraegen Uebergang."""
        if not self.seams:
            return
        from cursor_uebergang import abbilden   # nur Linux (X11-Monitornaht); unter Windows ist seams leer
        for a, b, kante in self.seams:
            if ox < kante <= p.x:
                off = self.seam_versatz if self.seam_versatz is not None else (b.y - a.y) / a.ppmm
                p.y = abbilden(p.y, a, b, off, True)
                return
            if p.x < kante <= ox:
                off = self.seam_versatz if self.seam_versatz is not None else (b.y - a.y) / a.ppmm
                p.y = abbilden(p.y, b, a, off, False)
                return

    def scale_at(self, x):
        for i, m in enumerate(self.monitors):
            if m[0] <= x < m[0] + m[2]:
                return self.mscale[i]
        return 1.0

    def monitor_at(self, x):
        for m in self.monitors:
            if m[0] <= x < m[0] + m[2]:
                return m
        return None

    def pet_theme(self, pid):
        if pid not in self.pet_theme_cache:
            try:
                with open("/proc/%d/cmdline" % pid, "rb") as f:
                    args = [a for a in f.read().decode().split("\0") if a]
                self.pet_theme_cache[pid] = args[-1] if args else ""
            except OSError:
                self.pet_theme_cache[pid] = ""
        return self.pet_theme_cache[pid]

    def mult(self):
        """Partikel-Faktor aus Tuning-Datei und Qualitaetsstufe (1.0 / 0.75 / 0.5)."""
        return self.tune.partikel_faktor * (1.0, 0.75, 0.5)[self.qual]

    def hard_cap(self):
        """Obergrenze fuer Partikel inkl. weggepusteter Haufen: Ziel +50 % (mind. +30). Verhindert Lastspitzen,
        wenn Maus/Pet einen grossen Haufen auf einmal aufwirbeln oder ein Fenster viel abwirft."""
        return int(max(self.target * 1.5, self.target + 30) * (1 + 0.6 * self.turb()) * (0.6 if self.eco else 1.0) * self.mult())

    def push_cap(self):
        """Grosszuegigere Grenze fuer vom Nutzer ausgeloestes Wegstreichen/Abschuetteln (Maus, Pet, Fenster ziehen):
        etwa das 4,5-fache des Ziels (mind. +280), aber nie tausende."""
        return int(max(self.target * 4.5, self.target + 280) * (0.6 if self.eco else 1.0) * self.mult())

    def turb(self):
        """Windstaerke 0..1 (ab ~Windstaerke 6 = 1.0): steuert Peitschen, Zustrom von der Luvseite und mehr Blaetter."""
        return min(1.0, abs(self.wind_x) / 280.0) if self.season != "sommer" else 0.0

    def wind_drehen(self, dt):
        """Der Wind kommt gelegentlich zufaellig aus der Gegenrichtung (Drehung/Boe von der anderen Seite), dann wieder
        zurueck. Staerke bleibt die gemessene; nur die Richtung gleitet ueber einige Sekunden."""
        jetzt = time.monotonic()
        if jetzt >= self.wind_wechsel:
            if self.wind_ziel > 0 and random.random() < 0.6:
                self.wind_ziel = -1.0
                self.wind_wechsel = jetzt + random.uniform(12, 35)    # so lange aus der Gegenrichtung
            else:
                self.wind_ziel = 1.0
                self.wind_wechsel = jetzt + random.uniform(25, 80)    # so lange wie gemessen
        self.wind_f += (self.wind_ziel - self.wind_f) * min(1.0, dt * 0.35)
        self.wind_now = self.wind_x * self.wind_f

    def shed(self, wi, pile, dx, dy):
        cap = self.push_cap()
        for i, hv in enumerate(pile.h):
            if len(self.particles) >= cap:
                break
            if hv > 0.5 and random.random() < 0.25:
                pile.h[i] = hv * 0.8
                p = self.new_particle(wi.x + EDGE_INSET + i * BUCKET, wi.y - hv)
                p.vx = dx * 12 + random.uniform(-40, 40)
                p.vy = random.uniform(-60, 20)
                p.nl = 1.2
                p.skipx = wi.xid
                if self.season == "winter":
                    p.aufw = True
                    p.mass = (hv * 0.2) / PILE_SPREAD
                self.particles.append(p)

    def new_particle(self, x, y):
        p = Particle()
        p.x, p.y = x, y
        p.vx = p.vy = 0.0
        p.rot = random.uniform(0, math.tau)
        p.vrot = random.uniform(-2, 2)
        p.nl = 0.0
        p.skipx = 0
        p.mass = None    # gesetzt bei aufgewirbelten Haufen-Partikeln: genau diese Hoehe legen sie wieder ab (Masse bleibt erhalten)
        p.aufw = False   # aufgewirbelt/abgetragen: zaehlt nicht gegen das normale Nachschub-Ziel
        p.z = 1.0        # Tiefe 0.45 (weit hinten) .. 1.0 (vorn); nur bei Schnee <1
        p.yl = None
        p.phase = random.uniform(0, math.tau)
        p.freq = random.uniform(0.8, 1.8)
        s = self.season
        if s == "winter":
            base = random.choice((1.6, 2.0, 2.4, 3.0, 3.6, 4.5))
            p.z = random.choice((0.45, 0.55, 0.7, 0.8, 0.9, 1.0, 1.0, 1.0))   # Tiefenstaffelung: ferne Flocken klein, blass, langsam
            p.size = base * (0.55 + 0.45 * p.z)
            p.tvy = (30 + base * 14) * (0.62 + 0.38 * p.z)
            p.sway = 22 * (0.7 + 0.3 * p.z)
            p.color = (1, 1, 1)
        elif s == "herbst":
            p.size = random.uniform(6, 10)
            p.tvy = random.uniform(55, 95)
            p.sway = 70
            p.color = random.choice(LEAF_COLORS)
            p.vrot = random.uniform(-1.5, 1.5)
        elif s == "fruehling":
            p.size = random.uniform(3.2, 5.0)
            p.tvy = random.uniform(40, 65)
            p.sway = 45
            p.color = random.choice(PETAL_COLORS)
        else:
            p.size = random.uniform(1.4, 2.6)
            p.tvy = random.uniform(-6, 10)
            p.sway = 16
            p.color = (1.0, 0.92, 0.55)
        return p

    def spawn(self, n):
        """n Blaetter von oben (wie immer) - bei Wind ZUSAETZLICH welche von der Luvseite (sonst bliebe die Leeseite leer)."""
        wst = abs(self.wind_now) if self.season != "sommer" else 0.0
        inflow = min(0.7, wst / (wst + 180.0))   # erwartete Zusatz-Blaetter von der Seite pro Blatt von oben
        for _ in range(n):
            m = random.choice(self.monitors)
            p = self.new_particle(m[0] + random.uniform(0, m[2]), m[1] - 12)
            if self.season == "sommer":
                p.y = m[1] + random.uniform(0, m[3])
            p.vy = p.tvy
            self.particles.append(p)
            if inflow > 0 and random.random() < inflow:
                # Luvseite: bei Wind nach rechts der linke Rand des linken Monitors, sonst der rechte Rand des rechten
                m = min(self.monitors, key=lambda q: q[0]) if self.wind_now > 0 else max(self.monitors, key=lambda q: q[0] + q[2])
                # knapp INNERHALB des Bildschirms (ausserhalb haette die Aufraeumlogik das Blatt sofort entfernt)
                x = m[0] + random.uniform(1, 30) if self.wind_now > 0 else m[0] + m[2] - random.uniform(1, 30)
                q = self.new_particle(x, m[1] + random.uniform(-0.05, 1.0) * m[3])
                q.vx = self.wind_now * random.uniform(0.7, 1.1)
                q.vy = q.tvy
                self.particles.append(q)

    @property
    def full(self):
        return self._full

    @full.setter
    def full(self, wert):
        """Komplett-Neuzeichnen anfordern; mit tuning.json "profil": true steht jeder Ausloeser (Zeile) im Log."""
        if wert and getattr(getattr(self, "tune", None), "profil", False):
            print("FULL %s Zeile %d" % (time.strftime("%H:%M:%S"), sys._getframe(1).f_lineno), flush=True)
        self._full = wert

    def _soll_intervall(self):
        """Zeit zwischen zwei Bildern in ms. tuning.json 'bildrate': Zahl = fest; 0 = automatisch: ruhig 30 Bilder/s
        (halbiert die Last von X-Server und Overlay, gemessen), bei schneller Maus/Pet oder Sturm 60 (--fps), nach
        2 s Ruhe wieder 30."""
        rate = self.tune.bildrate
        if rate <= 0:
            jetzt = time.monotonic()
            vx, vy = getattr(self, "ptr_v", (0.0, 0.0))
            px, py = getattr(self, "pet_v", (0.0, 0.0))
            if vx * vx + vy * vy > 62500 or px * px + py * py > 62500 or getattr(self, "storm", False):
                self.aktiv_bis = jetzt + 2.0
            rate = self.fps_arg if jetzt < self.aktiv_bis else min(30, self.fps_arg)
        return max(8, int(1000 / max(1, rate)))

    def leistung_pruefen(self, jetzt, rechnen):
        """Leistungsbudget: Rechen- plus Zeichenzeit je Bild messen und die Qualitaetsstufe automatisch anpassen."""
        zeichnen, self.t_zeichnen = self.t_zeichnen, 0.0
        self.budget.intervall = self.interval / 1000.0 * (2 if self.eco else 1)
        stufe = self.budget.messen(rechnen, zeichnen, jetzt, self.tune.budget_anteil)
        fest = self.tune.qualitaet
        if fest in ("0", "1", "2"):
            stufe = int(fest)
        if stufe != self.qual:
            print("Qualitaet %d -> %d (Bildzeit im Mittel %.1f ms, Budget %.1f ms)" % (
                self.qual, stufe, self.budget.mittel * 1000, self.budget.intervall * 1000 * self.tune.budget_anteil), flush=True)
            self.qual = stufe
            self.full = True

    def step(self, dt, t):
        self.wind_drehen(dt)
        tb = self.turb()
        eff_target = int(self.target * (1 + 0.6 * tb) * (0.5 if self.eco else 1.0) * self.mult())   # bei starkem Wind mehr Blaetter in der Luft
        ambient = sum(1 for q in self.particles if not q.aufw)   # aufgewirbelter Schnee/Laub blockiert den normalen Nachschub nicht
        if self.f["partikel"] and ambient < eff_target:
            deficit = eff_target - ambient
            self.spawn(min(deficit, 1 + int(eff_target * dt * (0.08 + 0.5 * tb))))
        gust = 1 + (0.7 * math.sin(t * 0.9) * math.sin(t * 0.31) if self.storm else (0.25 + 0.45 * tb) * math.sin(t * 0.5)
                    + 0.35 * tb * math.sin(t * 1.9) * math.sin(t * 0.7))
        wind = 22 * math.sin(t * 0.13) + 12 * math.sin(t * 0.37) + self.wind_now * gust
        g = abs(gust - 1)
        if (self.storm or tb > 0.6) and g > 0.45 and self.piles and self.f["haufen"]:
            self.erode_piles(dt, min(1.0, (g - 0.45) * 2.5))   # nur in den Boenspitzen
        self.step_rain(dt, t)
        self.step_funken(dt, t)
        self.slide_clumps(dt)
        if self.holiday is not None:
            self.holiday.step(dt, t, self.wind_now, self.mark, self.mark_rect)   # meldet selbst, was neu gezeichnet werden muss
        if self.music > 0.04:
            wind += 170 * self.music * math.sin(t * 2.7)
            self.music_loud += dt
            self.music_quiet = 0.0
            if self.music_loud > 4 and not self.music_said:
                self.music_said = True
                self.say("musik")
        else:
            self.music_quiet += dt
            if self.music_quiet > 20:
                self.music_loud = 0.0
                self.music_said = False
        beat = self.beat_pending and self.music > 0.05
        self.beat_pending = False
        if beat:
            kick = 30 + 70 * self.music
            for p in self.particles:
                p.vy = max(-60.0, p.vy + random.uniform(-0.5, 0.5) * kick)
                p.vx += random.uniform(-1, 1) * kick * 0.8
        if self.rain_int > 0:
            self.wet = min(1.0, self.wet + dt / 60 * (0.5 + self.rain_int))
        else:
            self.wet = max(0.0, self.wet - dt / 480)
        if abs(self.wet - self.wet_drawn) > 0.03:
            self.wet_drawn = self.wet
            self.full = True
        if self.f["pfuetzen"] and self.season == "winter" and self.weather and float(self.weather.get("temp", 0)) >= 1.0:
            self.melt_dt += dt
            if self.melt_dt >= 0.5:   # Schmelzen ist langsam: alle 0,5 s anwenden und nur die betroffenen Haufen neu zeichnen
                melt = 1 - self.melt_dt * 0.0004 * float(self.weather["temp"])   # ~6 min Halbwertszeit bei 5 Grad
                self.melt_dt = 0.0
                for wi in self.wins:
                    pile = self.piles.get(wi.xid)
                    if pile is not None and pile.h and max(pile.h) > 0.05:
                        for i in range(len(pile.h)):
                            pile.h[i] *= melt
                        self.mark_rect(wi.x - 4, wi.y - 70, wi.w + 8, 80)
        pointers = []
        if self.f["maus"]:
            pointers.append((self.ptr[0], self.ptr[1], self.ptr_v[0], self.ptr_v[1], 150.0 * self.scale_at(self.ptr[0]), 1400.0, 4.2, 60.0))   # Maus: groesserer Radius, kraeftiger, spricht schon bei langsamerem Durchgehen an
        if self.pet_pos is not None and self.f["pet"]:
            r, push, gain, smin = PET_PARAMS[self.pet_pos[2]]
            pointers.append((self.pet_pos[0], self.pet_pos[1], self.pet_v[0], self.pet_v[1],
                             float(r), float(push), float(gain), float(smin)))
        k_drag = min(1.0, dt * 1.6)
        wins = self.wins
        settles = self.cfg["settles"] and self.f["haufen"]
        keep = []
        rechtecke = self.tune.neuzeichnen in ("rechtecke", "baender", "voll")
        for p in self.particles:
            ox, oy = p.x, p.y
            rad = p.size * 1.6 + 3 + (math.hypot(p.vx, p.vy) * 0.085 + 6 if p.vx * p.vx + p.vy * p.vy > 19600 else 0)   # Spur mit neu zeichnen
            if rechtecke:
                self.rects.append((ox - rad, oy - rad, rad * 2, rad * 2))
            else:
                self.mark(ox, oy, rad)
            sway = math.sin(t * p.freq + p.phase) * p.sway
            if tb > 0.15:   # peitschender Wind: stoessige Boeen, Blaetter werden hochgerissen und gewirbelt
                fl = math.sin(t * 2.3 * p.freq + p.phase * 2.0) * math.sin(t * 0.8 + p.phase)
                p.vx += (wind * (1 + 0.5 * tb) + sway * (1 + tb) - p.vx) * min(1.0, dt * 3.2)
                p.vy += (p.tvy * (1 - 0.5 * tb) + fl * 230 * tb - p.vy) * min(1.0, dt * 3.0)
                p.rot += p.vrot * dt * 3.0 * tb
            else:
                p.vx += (wind + sway - p.vx) * k_drag
                p.vy += (p.tvy - p.vy) * k_drag
            for px, py, pvx, pvy, R, push, gain, _smin in pointers:
                dx, dy = p.x - px, p.y - py
                if abs(dx) < R and abs(dy) < R:
                    d = math.hypot(dx, dy) or 1.0
                    if d < R:
                        k = (1 - d / R) ** 2
                        p.vx += (dx / d * push + pvx * gain) * k * dt * 4
                        p.vy += (dy / d * push + pvy * gain) * k * dt * 4
            fs = self.scale_at(p.x)
            p.x += p.vx * dt * fs
            p.y += p.vy * dt * fs
            if self.seams:
                self.seam_adjust(p, ox)
            p.rot += p.vrot * dt
            if p.nl > 0:
                p.nl -= dt
            if settles and p.vy > 0:
                landed = False
                for wi in wins:
                    if p.nl > 0 and wi.xid == p.skipx:
                        continue
                    if p.z < 0.6 and wi.xid > 0:   # ferne Flocken fallen hinter den Fenstern vorbei
                        continue
                    if not (wi.x + EDGE_INSET <= p.x < wi.x + wi.w - EDGE_INSET):
                        continue
                    pile = self.piles.get(wi.xid)
                    if pile is None or not pile.h:
                        continue
                    i = int((p.x - wi.x - EDGE_INSET) // BUCKET)
                    if not 0 <= i < len(pile.h):
                        continue
                    surface = wi.y - pile.h[i]
                    if not (oy <= surface + 1 and p.y >= surface):
                        continue
                    if self.covered(wi, p.x, wi.y):
                        continue
                    if p.mass is not None:
                        amt = p.mass * fs
                    else:
                        amt = (p.size * 0.30 * self.tune.schnee_aufbau * 1.2 if self.season == "winter" else UNIT[self.season]) * fs   # *1.2: gleicht die nicht landenden fernen Flocken aus
                    pile.add(i, amt, p.color)
                    self.mark(p.x, wi.y - pile.h[i], 22)
                    landed = True
                    break
                if landed:
                    continue
            if rechtecke:
                self.rects.append((p.x - rad, p.y - rad, rad * 2, rad * 2))
            else:
                self.mark(p.x, p.y, rad)
            m = self.monitor_at(p.x)
            if m is None or p.y > m[1] + m[3] + 20 or p.y < m[1] - 400:
                if self.season == "sommer" and m is not None:
                    p.y = m[1] - 5
                    keep.append(p)
                continue
            keep.append(p)
        self.particles = keep
        if settles:
            for px, py, pvx, pvy, R, _push, _gain, smin in pointers:
                speed = math.hypot(pvx, pvy)
                if speed > smin:
                    self.sweep(px, py, pvx, pvy, speed, int(R / BUCKET * 1.0))

    def covered(self, wi, x, y):
        for o in self.walls:   # inkl. maximierte/Vollbild-Fenster: dahinter liegende Fenster sammeln nichts
            if o.idx > wi.idx and o.x <= x <= o.x + o.w and o.y <= y <= o.y + o.h:
                return True
        return False

    def slide_clumps(self, dt):
        """Schwere Haufen an den Fensterenden rutschen ab: kleine Schneeklumpen fallen auf das, was darunter liegt (Masse bleibt erhalten)."""
        if self.season != "winter" or not self.f["haufen"] or not self.tune.klumpen or self.qual >= 2 or random.random() > dt * 2.0:
            return
        luft = self.push_cap() - len(self.particles)
        if luft < 6:
            return
        wi = random.choice(self.wins) if self.wins else None
        pile = self.piles.get(wi.xid) if wi is not None else None
        if pile is None or len(pile.h) < 12 or wi.xid <= 0:
            return
        rechts = random.random() < 0.5
        idx = [len(pile.h) - 1 - k for k in range(4)] if rechts else list(range(4))
        schwer = max(pile.h[i] for i in idx)
        if schwer < pile.cap * 0.55:
            return
        take = 0.0
        for i in idx:
            t = min(pile.h[i], schwer * 0.35)
            pile.h[i] -= t
            take += t
        if take < 1.0:
            return
        n = 2 if take < 5 else 3
        x0 = wi.x + EDGE_INSET + (len(pile.h) * BUCKET if rechts else 0)
        for _ in range(n):
            q = self.new_particle(x0 + random.uniform(-2, 2) + (4 if rechts else -4), wi.y - schwer)
            q.size = 4.0
            q.z = 1.0
            q.tvy = 170.0
            q.vx = (random.uniform(15, 55) if rechts else -random.uniform(15, 55)) + self.wind_now * 0.2
            q.vy = 20.0
            q.nl = 0.8
            q.skipx = wi.xid
            q.aufw = True
            q.mass = take / n / PILE_SPREAD
            self.particles.append(q)
        self.mark(x0, wi.y - schwer, 60)
        self.full = True

    def erode_piles(self, dt, k):
        """Sturmboeen tragen Haufen auf Fenstern ab - hoechstens 30 % der bisher erreichten Hoehe (ERODE_MAX); die
        weggetragene Menge fliegt als Blaetter/Flocken mit dem Wind davon. k = Boenstaerke 0..1."""
        unit = UNIT[self.season]
        if unit <= 0:
            return
        frei = max(0, self.hard_cap() - len(self.particles))
        for wi in self.wins:
            pile = self.piles.get(wi.xid)
            if pile is None or not pile.h:
                continue
            ref = getattr(pile, "ref", None)
            if ref is None or len(ref) != len(pile.h):
                ref = pile.ref = list(pile.h)
            for i, hv in enumerate(pile.h):
                if hv > ref[i]:
                    ref[i] = hv
                if hv < 0.6 or frei <= 0:
                    continue
                take = min(hv - (1 - self.tune.erode_max) * ref[i], hv * 0.5 * k * dt)
                if take <= 0:
                    continue
                pile.h[i] = hv - take
                self.mark(wi.x + EDGE_INSET + i * BUCKET, wi.y - hv, 24)
                n = min(frei, int(take / unit * (self.tune.schnee_aufbau if self.season == "winter" else 1.0) + random.random()), 5)
                for _ in range(n):
                    q = self.new_particle(wi.x + EDGE_INSET + i * BUCKET, wi.y - hv - 2)
                    if self.season == "winter":
                        q.size = unit / 0.30
                    q.color = pile.c[i] or q.color
                    q.vx = self.wind_now * random.uniform(0.6, 1.0)
                    q.vy = -random.uniform(30, 190)
                    q.nl = 1.4
                    q.skipx = wi.xid
                    if self.season == "winter":
                        q.aufw = True
                        q.mass = take / max(1, n) / PILE_SPREAD
                    self.particles.append(q)
                    frei -= 1

    def sweep(self, px, py, pvx, pvy, speed, reach):
        for wi in self.wins:
            pile = self.piles.get(wi.xid)
            if pile is None or not (wi.x <= px <= wi.x + wi.w):
                continue
            if not (wi.y - pile.cap - 70 <= py <= wi.y + 45):
                continue
            c = int((px - wi.x - EDGE_INSET) // BUCKET)
            self.mark(px, wi.y, 130)
            unit = UNIT[self.season]
            winter = self.season == "winter"
            power = 2.5 + min(speed, 2000) / 130   # Laub/Fruehling: je schneller du durchgehst, desto mehr fliegt weg
            traeger = unit * (self.tune.schnee_aufbau if self.season == "winter" else 1.0) * PILE_SPREAD   # Hoehe, die ein normales Blatt/Flocke beim Landen bildet
            for j in range(c - reach, c + reach + 1):
                if 0 <= j < len(pile.h) and pile.h[j] > 0.15:
                    if winter:
                        take = pile.h[j]   # Schnee: alles mitnehmen, was in Reichweite liegt
                        pile.h[j] = 0.0
                        n = int(take / traeger * self.tune.sweep_masse * 0.75 + random.random())   # weniger Partikel je Haufen; jedes traegt entsprechend mehr Masse
                        n = max(1, n)
                        n = min(n, max(0, self.push_cap() - len(self.particles)), 40)   # Obergrenze: kein Aufwirbeln ueber das Limit
                        if n <= 0:
                            pile.h[j] += take   # nichts darf verschwinden/entstehen: ohne Platz bleibt der Haufen
                            continue
                    else:   # Laub/Fruehling: unveraendert wie vorher
                        take = min(pile.h[j], power)
                        pile.h[j] -= take
                        n = int(take / unit * self.tune.sweep_masse + random.random())
                        n = min(n, max(0, self.push_cap() - len(self.particles)))
                    for _ in range(n):
                        p = self.new_particle(wi.x + EDGE_INSET + j * BUCKET, wi.y - pile.h[j] - 2)
                        if self.season == "winter":
                            p.size = unit / 0.30
                        p.color = pile.c[j] or p.color
                        p.vx = pvx * 0.7 + random.uniform(-150, 150)
                        p.vy = -random.uniform(120, 420)
                        p.nl = 1.6
                        p.skipx = wi.xid
                        if winter:
                            p.aufw = True
                            p.mass = take / n / PILE_SPREAD   # Schnee: Masse bleibt erhalten, jedes Teilchen legt seinen Anteil wieder ab
                        self.particles.append(p)

    def prof_add(self, name, wert):
        """Profil-Zaehler (nur mit tuning.json "profil": true): alle 10 s eine Zeile ins Log."""
        self.prof[name] = self.prof.get(name, 0.0) + wert

    def prof_ausgeben(self, jetzt):
        if jetzt - self.prof_t < 10.0:
            return
        dauer = jetzt - self.prof_t if self.prof_t else 10.0
        self.prof_t = jetzt
        pr, self.prof = self.prof, {}
        if not pr:
            return
        teile = ["%s=%.2f ms/s" % (k, v * 1000 / dauer) for k, v in sorted(pr.items()) if k.startswith(("z_", "r_"))]
        teile.append("Aufrufe=%.0f/s" % (pr.get("draw_aufrufe", 0) / dauer))
        teile.append("Flaeche=%.2f Mpx/s" % (pr.get("flaeche_px", 0) / dauer / 1e6))
        teile.append("Partikel=%d Haufen-Fenster=%d Stufe=%d" % (len(self.particles), len(self.piles), self.qual))
        print("PROFIL " + "  ".join(teile), flush=True)

    def draw_sky_body(self, cr, mx, my, mw, mh):
        x, y, kind, alpha, extra = self.body
        if not (mx - 80 <= x <= mx + mw + 80 and my - 80 <= y <= my + mh + 80) or alpha < 0.02:
            return
        if kind == "sun":
            r, g, b = extra
            grad = cairo.RadialGradient(x, y, 2, x, y, 46)
            grad.add_color_stop_rgba(0, r, g, b, alpha * 0.55)
            grad.add_color_stop_rgba(1, r, g, b, 0)
            cr.set_source(grad)
            cr.arc(x, y, 46, 0, math.tau)
            cr.fill()
            cr.set_source_rgba(r, g, b, alpha)
            cr.arc(x, y, 13, 0, math.tau)
            cr.fill()
            return
        grad = cairo.RadialGradient(x, y, 4, x, y, 44)
        grad.add_color_stop_rgba(0, 0.75, 0.82, 1.0, alpha * 0.30)
        grad.add_color_stop_rgba(1, 0.75, 0.82, 1.0, 0)
        cr.set_source(grad)
        cr.arc(x, y, 44, 0, math.tau)
        cr.fill()
        rad = 17
        cr.set_source_rgba(0.80, 0.85, 1.0, alpha * 0.22)
        cr.arc(x, y, rad, 0, math.tau)
        cr.fill()
        ph = extra
        side = 1 if ph < 0.5 else -1
        k = math.cos(math.tau * ph)
        cr.new_path()
        for i in range(0, 31):
            th = -math.pi / 2 + math.pi * i / 30
            cr.line_to(x + side * rad * math.cos(th), y + rad * math.sin(th))
        for i in range(0, 31):
            th = math.pi / 2 - math.pi * i / 30
            cr.line_to(x + side * k * rad * math.cos(th), y + rad * math.sin(th))
        cr.close_path()
        cr.set_source_rgba(0.96, 0.96, 0.88, alpha)
        cr.fill()

    def draw_weather(self, cr, mx, my, mw, mh):
        if self.body is not None:
            self.draw_sky_body(cr, mx, my, mw, mh)
        if self.stars or self.flies:
            self.draw_funken(cr, mx, my, mw, mh, time.monotonic() - self.t0)
        if self.fog:
            grad = cairo.LinearGradient(0, my + mh * 0.45, 0, my + mh)  # Bodennebel, oben bleibt klar
            grad.add_color_stop_rgba(0, 0.85, 0.88, 0.92, 0.0)
            grad.add_color_stop_rgba(1, 0.85, 0.88, 0.92, 0.07)
            cr.set_source(grad)
            cr.rectangle(mx, my, mw, mh)
            cr.fill()
        if self.tropfen:
            self.draw_tropfen(cr, mx, my, mw, mh)
        if self.drops:
            cr.set_line_width(1.4)
            cr.set_source_rgba(0.55, 0.68, 0.88, 0.6)
            for d in self.drops:
                if mx - 20 <= d.x <= mx + mw + 20 and my - 40 <= d.y <= my + mh + 20:
                    cr.move_to(d.x, d.y)
                    fd = self.scale_at(d.x)
                    cr.line_to(d.x - d.vx * 0.03 * fd, d.y - d.vy * 0.03 * fd)
            cr.stroke()
        for x, y, age in self.splashes:
            if mx <= x <= mx + mw and my <= y <= my + mh:
                cr.save()
                cr.translate(x, y)
                cr.scale(1, 0.4)
                cr.arc(0, 0, 2 + age * 40, 0, math.tau)
                cr.set_source_rgba(0.85, 0.92, 1.0, 0.55 * (1 - age / 0.25))
                cr.set_line_width(1.0)
                cr.stroke()
                cr.restore()
        if self.flash > 0:
            cr.set_source_rgba(1, 1, 1, self.flash * 0.32)
            if (mx, my) == tuple(self.monitors[self.primary_index()][:2]):
                cr.rectangle(mx, my + PANEL_HOEHE, mw, mh - PANEL_HOEHE)   # Blitz hellt die GNOME-Leiste nicht auf (wirkte wie Flackern)
                cr.fill()
            else:
                cr.paint()
        if self.holiday is not None:
            self.holiday.draw(cr, mx, my, mw, mh, time.monotonic() - self.t0)

    def draw_wet(self, cr, mx, my, mw, mh):
        if self.wet < 0.04 or not self.f["pfuetzen"]:
            return
        for wi in self.wins:
            if wi.x > mx + mw or wi.x + wi.w < mx or wi.y < my - 10 or wi.y > my + mh:
                continue
            pl = self.puddles.get(wi.xid)
            if pl is None:
                pl = [(random.uniform(0.08, 0.92), random.uniform(12, 40)) for _ in range(random.randint(3, 6))]
                self.puddles[wi.xid] = pl
            cr.save()
            self.clip_visible(cr, wi, mx, my, mw, mh)
            w = self.wet
            grad = cairo.LinearGradient(wi.x, 0, wi.x + wi.w, 0)
            grad.add_color_stop_rgba(0, 0.75, 0.88, 1.0, 0)
            grad.add_color_stop_rgba(0.5, 0.80, 0.92, 1.0, 0.45 * w)
            grad.add_color_stop_rgba(1, 0.75, 0.88, 1.0, 0)
            cr.set_source(grad)
            cr.rectangle(wi.x + 8, wi.y - 1.5, wi.w - 16, 2)
            cr.fill()
            for u, pw in pl:
                cx = wi.x + u * wi.w
                cr.save()
                cr.translate(cx, wi.y - 1)
                cr.scale(1, 0.18)
                cr.arc(0, 0, pw * min(1.0, w * 1.3) / 2, 0, math.tau)
                cr.set_source_rgba(0.72, 0.86, 1.0, 0.5 * w)
                cr.fill()
                cr.restore()
            cr.restore()

    def _hinter_fenster(self, x, y):
        for o in self.walls:
            if o.x <= x <= o.x + o.w and o.y <= y <= o.y + o.h:
                return True
        return False

    @staticmethod
    def _ecke(i, n):
        """Abgerundete Fensterecken: der Haufen laeuft an beiden Enden sanft aus (Faktor 0..1)."""
        r = 16.0
        e = min(i, n - 1 - i) * BUCKET
        if e >= r:
            return 1.0
        u = max(0.0, e / r)
        return u * u * (3 - 2 * u)

    def _haufen_winter(self, cr, wi, pile):
        h = pile.h
        n = len(h)
        base_x, base_y = wi.x + EDGE_INSET, wi.y
        hh = [h[i] * self._ecke(i, n) for i in range(n)]
        pts = [(base_x + i * BUCKET + BUCKET / 2, base_y - hh[i]) for i in range(n)]
        if n < 3:
            return
        # Oberflaeche als weiche Kurve (Catmull-Rom)
        def kurve():
            cr.move_to(base_x, base_y + 1)
            cr.line_to(pts[0][0], pts[0][1])
            for i in range(n - 1):
                p0, p1, p2 = pts[max(0, i - 1)], pts[i], pts[i + 1]
                p3 = pts[min(n - 1, i + 2)]
                cr.curve_to(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
                            p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1])
        kurve()
        cr.line_to(base_x + n * BUCKET, base_y + 1)
        cr.close_path()
        top = base_y - max(max(hh), 2.0)
        grad = cairo.LinearGradient(0, top, 0, base_y + 1)
        grad.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.98)
        grad.add_color_stop_rgba(0.45, 0.94, 0.97, 1.0, 0.97)
        grad.add_color_stop_rgba(1.0, 0.72, 0.81, 0.95, 0.96)   # Tiefe: bläulich (Streuung im Schnee)
        cr.set_source(grad)
        cr.fill()
        # Licht von links oben: nach links geneigte Flaechen hell, nach rechts geneigte im Schatten
        lit, shade = [], []
        for i in range(1, n - 1):
            d = hh[i + 1] - hh[i - 1]
            if d > 0.9:
                lit.append(i)
            elif d < -0.9:
                shade.append(i)
        for liste, farbe, breite in ((shade, (0.62, 0.73, 0.91, 0.55), 2.2), (lit, (1.0, 1.0, 1.0, 0.95), 1.8)):
            if not liste:
                continue
            cr.set_source_rgba(*farbe)
            cr.set_line_width(breite)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            for i in liste:
                cr.move_to(pts[i - 1][0], pts[i - 1][1] - 0.2)
                cr.line_to(pts[i + 1][0], pts[i + 1][1] - 0.2)
            cr.stroke()
        # weicher, pudriger Rand: duenne helle Linie obendrauf
        cr.set_source_rgba(1, 1, 1, 0.38)
        cr.set_line_width(3.0)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        kurve_pfad_start = pts[0]
        cr.move_to(*kurve_pfad_start)
        for i in range(n - 1):
            p0, p1, p2 = pts[max(0, i - 1)], pts[i], pts[i + 1]
            p3 = pts[min(n - 1, i + 2)]
            cr.curve_to(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
                        p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1])
        cr.stroke()
        # Glitzern: feste Punkte, die mit dem Haufen wandern (kein Dauerneuzeichnen noetig)
        cr.set_line_width(0.8)
        for i in (range(2, n - 2, 4) if (self.tune.glitzer and self.qual < 1) else ()):
            if hh[i] < 2.0:
                continue
            hs = ((i * 2654435761) ^ (wi.xid * 40503)) & 0xFFFF
            if hs % 6:
                continue
            x, y = pts[i][0], pts[i][1] - 0.6
            g = 1.2 + (hs >> 4) % 3 * 0.5
            cr.set_source_rgba(1, 1, 1, 0.95)
            cr.move_to(x - g * 1.6, y)
            cr.line_to(x + g * 1.6, y)
            cr.move_to(x, y - g * 1.6)
            cr.line_to(x, y + g * 1.6)
            cr.stroke()

    def draw_piles(self, cr, mx, my, mw, mh):
        for wi in self.wins:
            pile = self.piles.get(wi.xid)
            if pile is None or not pile.h or max(pile.h) < 0.3:
                continue
            if wi.x > mx + mw or wi.x + wi.w < mx or wi.y < my - 40 or wi.y > my + mh:
                continue
            cr.save()
            region = cairo.Region(cairo.RectangleInt(mx, my, mw, mh))
            for o in self.walls:
                if o.idx > wi.idx:
                    region.subtract(cairo.RectangleInt(o.x, o.y, o.w, o.h))
            self.clip_region(cr, region)
            cr.clip()
            base_x = wi.x + EDGE_INSET
            base_y = wi.y
            if self.season == "winter":
                self._haufen_winter(cr, wi, pile)
            else:
                for i, hv in enumerate(pile.h):
                    if hv < 0.3:
                        continue
                    r, g, b = pile.c[i] or (0.7, 0.4, 0.1)
                    x = base_x + i * BUCKET
                    cr.set_source_rgba(r * 0.85, g * 0.85, b * 0.85, 0.95)
                    cr.rectangle(x, base_y - hv, BUCKET, hv + 1)
                    cr.fill()
                    cr.set_source_rgba(r, g, b, 0.95)
                    cr.arc(x + BUCKET / 2, base_y - hv, BUCKET * 0.9, 0, math.tau)
                    cr.fill()
            cr.restore()

    def _kristall(self, cr, p, psz, al):
        """Grosse nahe Flocke als sechsarmiger Eiskristall, langsam drehend."""
        cr.save()
        cr.translate(p.x, p.y)
        cr.rotate(p.rot)
        arm = psz * 1.55
        cr.set_source_rgba(0.93, 0.97, 1.0, 0.16 * al)
        cr.arc(0, 0, psz * 1.9, 0, math.tau)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.9 * al)
        cr.set_line_width(max(0.7, psz * 0.2))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for k in range(3):
            a = k * math.pi / 3
            ca, sa = math.cos(a), math.sin(a)
            cr.move_to(-ca * arm, -sa * arm)
            cr.line_to(ca * arm, sa * arm)
            # kleine Seitenaeste nahe den Spitzen
            for sg in (-1, 1):
                bx, by = ca * arm * 0.62 * sg, sa * arm * 0.62 * sg
                for sd in (-1, 1):
                    aa = a + sd * 0.9
                    cr.move_to(bx, by)
                    cr.line_to(bx - math.cos(aa) * arm * 0.3 * sg, by - math.sin(aa) * arm * 0.3 * sg)
        cr.stroke()
        cr.restore()

    def _draw_flocken(self, cr, mx, my, mw, mh):
        """Winter: Flocken einzeln zeichnen (jede mit kleinem Zeichenbereich - Buendeln ueber den ganzen Schirm ist
        langsamer, weil cairo dann eine riesige Maske anlegt; gemessen). Schneller Pfad: Monitor-Skalierung einmal je
        Aufruf, keine Wurzel/Funktionsaufrufe fuer langsame Flocken."""
        sc = self.scale_at(mx + 1)
        x_lo, x_hi, y_lo, y_hi = mx - 12, mx + mw + 12, my - 12, my + mh + 12
        kristalle = self.tune.kristalle and self.qual < 1
        tau = math.tau
        arc, fill, rgba = cr.arc, cr.fill, cr.set_source_rgba
        for p in self.particles:
            x, y = p.x, p.y
            if not (x_lo <= x <= x_hi and y_lo <= y <= y_hi):
                continue
            z = p.z
            if z < 0.6 and self._hinter_fenster(x, y):
                continue   # ferne Flocken verschwinden hinter Fenstern
            psz = p.size * sc   # physisch gleich gross auf allen Monitoren
            vx, vy = p.vx, p.vy
            if vx * vx + vy * vy > 19600:   # Bewegungsspur: Laenge und Deckkraft wachsen/schwinden stufenlos mit dem Tempo
                r, g, b = p.color
                e = min(1.0, (math.hypot(vx, vy) - 140) / 260.0)
                e = e * e * (3 - 2 * e)
                k = 0.075 * e
                ex, ey = x - vx * k, y - vy * k
                a0 = 0.38 * e
                grad = cairo.LinearGradient(x, y, ex, ey)   # am Blatt kraeftig, zum Ende hin gleichmaessig verblassend
                grad.add_color_stop_rgba(0.0, r, g, b, a0)
                grad.add_color_stop_rgba(0.5, r, g, b, a0 * 0.45)
                grad.add_color_stop_rgba(1.0, r, g, b, 0.0)
                cr.set_source(grad)
                cr.set_line_width(max(0.8, psz * 0.4 * (0.5 + 0.5 * e)))
                cr.set_line_cap(cairo.LINE_CAP_BUTT)
                cr.move_to(x, y)
                cr.line_to(ex, ey)
                cr.stroke()
            al = 0.30 + 0.66 * z   # fern = blass, nah = deutlich
            if kristalle and p.size > 3.0 and z > 0.85:
                self._kristall(cr, p, psz, al)
                continue
            if p.size > 2.2:
                rgba(0.95, 0.98, 1.0, 0.18 * al)
                arc(x, y, psz * 1.5, 0, tau)   # weicher Hof
                fill()
            rgba(1, 1, 1, 0.92 * al)
            arc(x, y, psz * 0.5, 0, tau)
            fill()

    def draw_particles(self, cr, mx, my, mw, mh):
        s = self.season
        if s == "winter":
            return self._draw_flocken(cr, mx, my, mw, mh)
        t = time.monotonic() - self.t0
        for p in self.particles:
            if not (mx - 12 <= p.x <= mx + mw + 12 and my - 12 <= p.y <= my + mh + 12):
                continue
            r, g, b = p.color
            psz = p.size * self.scale_at(p.x)  # physisch gleich gross auf allen Monitoren
            sp = math.hypot(p.vx, p.vy)
            if sp > 140 and s != "sommer":   # Bewegungsspur: Laenge und Deckkraft wachsen/schwinden stufenlos mit dem Tempo
                e = min(1.0, (sp - 140) / 260.0)
                e = e * e * (3 - 2 * e)
                k = 0.075 * e
                ex, ey = p.x - p.vx * k, p.y - p.vy * k
                a0 = (0.34 if s != "winter" else 0.38) * e
                grad = cairo.LinearGradient(p.x, p.y, ex, ey)   # am Blatt kraeftig, zum Ende hin gleichmaessig verblassend
                grad.add_color_stop_rgba(0.0, r, g, b, a0)
                grad.add_color_stop_rgba(0.5, r, g, b, a0 * 0.45)
                grad.add_color_stop_rgba(1.0, r, g, b, 0.0)
                cr.set_source(grad)
                cr.set_line_width(max(0.8, psz * (0.55 if s == "herbst" else 0.4) * (0.5 + 0.5 * e)))
                cr.set_line_cap(cairo.LINE_CAP_BUTT)
                cr.move_to(p.x, p.y)
                cr.line_to(ex, ey)
                cr.stroke()
            if s == "sommer":
                a = 0.25 + 0.35 * (0.5 + 0.5 * math.sin(t * 1.3 + p.phase))
                cr.set_source_rgba(r, g, b, a * 0.5)
                cr.arc(p.x, p.y, psz * 2.6, 0, math.tau)
                cr.fill()
                cr.set_source_rgba(r, g, b, a + 0.2)
                cr.arc(p.x, p.y, psz * 0.7, 0, math.tau)
                cr.fill()
            else:
                cr.save()
                cr.translate(p.x, p.y)
                cr.rotate(p.rot)
                flip = math.cos(t * p.freq * 1.7 + p.phase)
                sz = psz
                if s == "herbst":
                    cr.scale(1, 0.25 + 0.75 * abs(flip))
                    cr.move_to(-sz, 0)
                    cr.curve_to(-sz * 0.4, -sz * 0.62, sz * 0.4, -sz * 0.62, sz, 0)
                    cr.curve_to(sz * 0.4, sz * 0.62, -sz * 0.4, sz * 0.62, -sz, 0)
                    cr.set_source_rgba(r, g, b, 0.95)
                    cr.fill_preserve()
                    cr.set_source_rgba(r * 0.6, g * 0.6, b * 0.6, 0.9)
                    cr.set_line_width(0.7)
                    cr.stroke()
                else:
                    cr.scale(1, 0.4 + 0.6 * abs(flip))
                    cr.arc(0, 0, sz, 0, math.tau)
                    cr.set_source_rgba(r, g, b, 0.92)
                    cr.fill()
                cr.restore()


    def primary_geo(self):
        """Haken: Geometrie (Objekt mit x, y, width, height) des Hauptmonitors oder None - setzt die Plattform-Klasse."""
        raise NotImplementedError

    def clip_region(self, cr, region):
        """Haken: cairo-Region als Clip setzen - setzt die Plattform-Klasse."""
        raise NotImplementedError

    def _draw_szene(self, cr, mx, my, mw, mh):
        """Alle Ebenen eines Monitors zeichnen (cr ist bereits auf die Monitor-Ecke verschoben, Hintergrund geloescht)."""
        if self.mood[3] > 0.002:
            cr.set_source_rgba(*self.mood)
            cr.paint()
        if not self.tune.profil:
            self.draw_piles(cr, mx, my, mw, mh)
            self.draw_wet(cr, mx, my, mw, mh)
            self.draw_particles(cr, mx, my, mw, mh)
            self.draw_weather(cr, mx, my, mw, mh)
            return
        x1, y1, x2, y2 = cr.clip_extents()
        self.prof_add("flaeche_px", (x2 - x1) * (y2 - y1))
        self.prof_add("draw_aufrufe", 1)
        for name, fn in (("z_haufen", self.draw_piles), ("z_nass", self.draw_wet),
                         ("z_partikel", self.draw_particles), ("z_wetter", self.draw_weather)):
            t0 = time.perf_counter()
            fn(cr, mx, my, mw, mh)
            self.prof_add(name, time.perf_counter() - t0)
