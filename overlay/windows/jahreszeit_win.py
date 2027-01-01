#!/usr/bin/env python3
"""Jahreszeiten-Overlay fuer Windows 10/11 (Qt + Win32): Schnee, Laub, Bluetenblaetter, Pollen.
Partikel bleiben auf Fensterkanten und der Taskleiste liegen, die Maus pustet sie weg, Fenster
verschieben schuettelt sie ab. Das Overlay ist klick-durchlaessig.

Physik, Wetter, Himmel und Zeichnen kommen aus dem gemeinsamen Kern ../simulation.py (derselbe wie unter Linux/GTK).
Hier liegt nur die Windows-Schicht: Qt-Fenster, Win32-Fensterliste, Tray, Hintergrund-Threads und der Zeitgeber."""
import argparse
import datetime
import json
import os
import math
import queue
import random
import sys
import time
import traceback

os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")  # Qt rechnet in echten Pixeln wie Win32
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "0")

import cairo
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.dirname(HIER))  # gemeinsame Module (simulation.py, konstanten.py, ...) aus dem Projektordner

import winapi  # noqa: E402
from astro import season_of  # noqa: E402
from einstellungen import EFFEKTE, Settings  # noqa: E402
from feiertage import FEIERTAGE  # noqa: E402
from konstanten import *  # noqa: E402,F401,F403
from modell import WinInfo, Pile  # noqa: E402
from probes_win import MusikThread, VramThread, WetterThread  # noqa: E402
from simulation import Simulation  # noqa: E402
from tray_qt import TrayQt  # noqa: E402

VRAM_PAUSE_PCT = 80.0   # Overlay aus, sobald mehr als 80 % des GPU-Speichers belegt sind
VRAM_RESUME_PCT = 75.0  # wieder an, sobald unter 75 % belegt (Abstand verhindert Flackern)


class Screen:
    """Wie Gdk-Monitor: Geometrie in echten Pixeln."""

    def __init__(self, qscreen):
        g = qscreen.geometry()
        self.x, self.y, self.width, self.height = g.x(), g.y(), g.width(), g.height()

class OverlayFenster(QWidget):
    """Durchklickbares, transparentes Vollmonitor-Fenster; zeichnet per cairo in einen geteilten Puffer."""

    def __init__(self, overlay, g):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.overlay = overlay
        self.mx, self.my, self.mw, self.mh = g.x, g.y, g.width, g.height
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setGeometry(self.mx, self.my, self.mw, self.mh)
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.mw, self.mh)
        self.cr = cairo.Context(self.surface)
        self.image = QImage(self.surface.get_data(), self.mw, self.mh, self.surface.get_stride(),
                            QImage.Format_ARGB32_Premultiplied)

    def paintEvent(self, ev):
        r = ev.rect().intersected(QRect(0, 0, self.mw, self.mh))
        if r.isEmpty():
            return
        self.surface.flush()
        self.overlay.on_draw(self.cr, self.mx, self.my, self.mw, self.mh, (r.x(), r.y(), r.width(), r.height()))
        self.surface.flush()
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.drawImage(r, self.image, r)
        p.end()

def clip_region(cr, region):
    for i in range(region.num_rectangles()):
        r = region.get_rectangle(i)
        cr.rectangle(r.x, r.y, r.width, r.height)
    cr.clip()


class Overlay(Simulation):
    def __init__(self, season, density, fps, wetter="auto", stimmung=1.0, himmel=True, fake_time=None, feiertag="auto", dock_titel=None):
        self.sim_init(season, density, fps, stimmung, himmel, fake_time, feiertag)
        self.app = QApplication.instance()
        self.q = queue.Queue()
        self.vram_free = None
        self.vram_total = None
        self.screens = [Screen(sc) for sc in self.app.screens()]
        self.primary = 0
        for i, sc in enumerate(self.app.screens()):
            if sc == self.app.primaryScreen():
                self.primary = i
        self.monitors = [(m.x, m.y, m.width, m.height) for m in self.screens]
        self.mscale = [1.0] * len(self.monitors)   # keine Pixeldichte-Angleichung unter Windows
        self.seams = []                            # keine Monitornaht-Anpassung (nur Linux/X11)
        self.seam_versatz = None
        self.windows = [self._make_window(m) for m in self.screens]
        self.dock = None
        self.docks = []
        self.dock_titel = dock_titel
        self.mbuf = b""
        self.tray = TrayQt(self.set, self.on_settings_changed, self.app.quit)
        self.threads = []
        self.on_settings_changed()
        self.start_probe()
        if wetter == "auto":
            self.start_weather_probe()
        elif wetter in TEST_WEATHER:
            self.apply_weather(dict(TEST_WEATHER[wetter]))
        self.timer = QTimer()
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(self.interval)

    def primary_geo(self):
        return self.screens[self.primary] if self.screens else None

    def clip_region(self, cr, region):
        """Haken des gemeinsamen Kerns: Region nur als Pfad anlegen (wie Gdk.cairo_region); den Clip setzt der Aufrufer."""
        for i in range(region.num_rectangles()):
            r = region.get_rectangle(i)
            cr.rectangle(r.x, r.y, r.width, r.height)

    def update_music_probe(self):
        want = self.f["musik"] and self.f["overlay"]
        if want and self.mprobe is None:
            self.mprobe = MusikThread(self.q)
            self.mprobe.start()
        elif not want and self.mprobe is not None:
            self.mprobe.stop.set()
            self.mprobe = None
            self.music = 0.0

    def on_music_probe(self, total, bass):
        self.music = self.music * 0.7 + min(1.0, total * 5) * 0.3
        self.bass_avg = self.bass_avg * 0.97 + bass * 0.03
        now = time.monotonic()
        if bass > max(0.015, 1.5 * self.bass_avg) and now - self.last_beat > 0.25:
            self.last_beat = now
            self.beat_pending = True

    def primary_index(self):
        return self.primary

    def clip_visible(self, cr, wi, mx, my, mw, mh):
        region = cairo.Region(cairo.RectangleInt(mx, my, mw, mh))
        for o in self.wins:
            if o.idx > wi.idx:
                region.subtract(cairo.RectangleInt(o.x, o.y, o.w, o.h))
        clip_region(cr, region)

    def apply_visibility(self):
        for i, win in enumerate(self.windows):
            want = self.f["overlay"] and not self.vram_pause and not (self.f["vollbild_pause"] and i in self.paused)
            if want and not win.isVisible():
                win.show()
                self.full = True
            elif not want and win.isVisible():
                win.hide()

    def _make_window(self, g):
        win = OverlayFenster(self, g)
        win.show()
        return win

    def start_probe(self):
        pass  # Taskleiste wird direkt in poll_windows per Win32 gelesen

    def start_weather_probe(self):
        self.wprobe = WetterThread(self.q)
        self.wprobe.start()
        self.threads.append(self.wprobe)
        self.vprobe = VramThread(self.q)
        self.vprobe.start()
        self.threads.append(self.vprobe)

    def drain(self):
        while True:
            try:
                art, daten = self.q.get_nowait()
            except queue.Empty:
                return
            try:
                if art == "wetter":
                    self.apply_weather(daten)
                elif art == "musik":
                    self.on_music_probe(*daten)
                elif art == "vram":
                    self.vram_free, self.vram_total = daten
            except (ValueError, KeyError):
                pass

    def flush(self):
        """Neuzeichnen beim Qt-Fenster anmelden (Kacheln, plus genaue Rechtecke, wenn tuning.json das so verlangt)."""
        if self.full:
            for w in self.windows:
                w.update()
            self.full = False
            self.dirty.clear()
            self.rects.clear()
            return
        for rx, ry, rw, rh in self.rects:
            for (mx, my, mw, mh), win in zip(self.monitors, self.windows):
                x0, y0 = max(rx, mx), max(ry, my)
                x1, y1 = min(rx + rw, mx + mw), min(ry + rh, my + mh)
                if x1 > x0 and y1 > y0:
                    win.update(int(x0 - mx), int(y0 - my), int(x1 - x0) + 2, int(y1 - y0) + 2)
        self.rects.clear()
        for tx, ty in self.dirty:
            gx, gy = tx * TILE, ty * TILE
            for (mx, my, mw, mh), win in zip(self.monitors, self.windows):
                x0, y0 = max(gx, mx), max(gy, my)
                x1, y1 = min(gx + TILE, mx + mw), min(gy + TILE, my + mh)
                if x1 > x0 and y1 > y0:
                    win.update(x0 - mx, y0 - my, x1 - x0, y1 - y0)
        self.dirty.clear()

    def poll_windows(self):
        liste = winapi.fenster_liste()
        wins = []
        walls = []
        self.pet_pos = None  # das Desktop-Pet gibt es unter Windows noch nicht
        paused = winapi.vollbild_monitore(self.monitors, liste)
        for idx, w in enumerate(liste):
            if w["klasse"] in IGNORE:
                continue
            if w["maximiert"] or (w["x"] <= -8 and w["y"] <= -8):
                wall = WinInfo()
                wall.xid, wall.x, wall.y, wall.w, wall.h, wall.idx = -2, w["x"], w["y"], w["w"], w["h"], idx
                walls.append(wall)
                continue
            if any(i in paused and m[0] <= w["x"] + w["w"] / 2 < m[0] + m[2]
                   for i, m in enumerate(self.monitors)):
                continue
            wi = WinInfo()
            wi.xid = w["hwnd"]
            wi.x, wi.y, wi.w, wi.h = w["x"], w["y"], w["w"], w["h"]
            wi.idx = idx
            wins.append(wi)
        if paused != self.paused:
            self.paused = paused
            self.apply_visibility()
        self.update_docks()
        if self.cfg["settles"]:
            for k, d in enumerate(self.docks):
                dw = WinInfo()
                dw.xid = -1 - 10 * k
                dw.x, dw.y, dw.w, dw.h = d
                dw.idx = 10 ** 6 + k
                wins.append(dw)
        self.walls = wins + walls
        self.wins = wins
        sig = tuple((w.xid, w.x, w.y, w.w, w.h, w.idx) for w in wins)
        if sig != self.sig:
            self.sig = sig
            self.full = True
        alive = {w.xid for w in wins}
        for xid in list(self.piles):
            if xid not in alive:
                del self.piles[xid]
        for wi in wins:
            if self.cfg["settles"] and self.f["haufen"] and wi.xid not in self.piles:
                self.piles[wi.xid] = Pile(wi.w, self.cfg["cap"])
            pile = self.piles.get(wi.xid)
            if pile is not None:
                if len(pile.h) != max(0, (wi.w - 2 * EDGE_INSET) // BUCKET):
                    pile.resize(wi.w)
                prev = self.last_pos.get(wi.xid)
                if prev is not None:
                    dx, dy = wi.x - prev[0], wi.y - prev[1]
                    if abs(dx) + abs(dy) > 2 and sum(pile.h) > 0:
                        self.shed(wi, pile, dx, dy)
            self.last_pos[wi.xid] = (wi.x, wi.y)

    def update_docks(self):
        """Taskleiste(n) bzw. ein per --dock-titel benanntes Drittanbieter-Dock als Ablageflaeche."""
        now = time.monotonic()
        if now - getattr(self, "last_dock", -99.0) < 1.0:
            return
        self.last_dock = now
        docks = []
        if self.dock_titel:
            d = winapi.fenster_nach_text(self.dock_titel)
            if d:
                docks.append(d)
        for (x, y, w, h) in winapi.taskleisten():
            ok = w > h and 24 <= h <= 160 and w > 150
            versteckt = any(abs((y + h) - (my + mh)) <= 2 and y >= my + mh - 4 for (mx, my, mw, mh) in self.monitors)
            if ok and not versteckt:
                docks.append((x, y, w, h))
        self.docks = docks

    def tick(self):
        try:
            self._tick()
        except Exception:
            traceback.print_exc()
        neu = self._soll_intervall()
        if neu != self.interval:   # Bildrate in tuning.json geaendert (oder automatisch): Zeitgeber anpassen
            self.interval = neu
            self.timer.setInterval(neu)

    def _tick(self):
        t_rechnen0 = time.perf_counter()
        now = time.monotonic()
        dt = min(0.05, now - self.last)
        self.last = now
        t = now - self.t0
        if now - self.last_conf > 1.0:
            self.last_conf = now
            if self.set.poll():
                self.on_settings_changed()
            if self.tune.poll():
                print("tuning.json neu geladen", flush=True)
                self.full = True
            gesperrt = winapi.bildschirm_gesperrt()
            if gesperrt != self.gesperrt:
                self.gesperrt = gesperrt
                print("Bildschirmsperre", "an: Overlay ruht" if gesperrt else "aus: Overlay laeuft", flush=True)
                self.last = now
        if self.f["vram_schutz"] and now - self.last_vram > 3.0:
            self.last_vram = now
            free = self.vram_free
            total = self.vram_total
            if free is not None and total:
                belegt = 100.0 * (1.0 - free / total)
                if not self.vram_pause and belegt > VRAM_PAUSE_PCT:
                    self.vram_pause = True
                    self.vram_ok_since = 0.0
                    self.apply_visibility()
                    self.tray.update_icon(self.f["overlay"], True)
                    self.tray.set_status("Pausiert: GPU-Speicher zu %d %% belegt" % belegt)
                    print("VRAM-Schutz: pausiert, %.0f %% belegt" % belegt, flush=True)
                elif self.vram_pause and belegt < VRAM_RESUME_PCT:
                    if self.vram_ok_since == 0.0:
                        self.vram_ok_since = now
                    elif now - self.vram_ok_since > 10:
                        self.vram_pause = False
                        self.apply_visibility()
                        self.tray.update_icon(self.f["overlay"], False)
                        self.tray.set_status("Overlay aktiv")
                        print("VRAM-Schutz: wieder aktiv, %.0f %% belegt" % belegt, flush=True)
                else:
                    self.vram_ok_since = 0.0
        elif not self.f["vram_schutz"] and self.vram_pause:
            self.vram_pause = False
            self.apply_visibility()
        self.drain()
        if not self.f["overlay"] or self.vram_pause or self.gesperrt:
            return
        if self.paused and len(self.paused) >= len(self.windows) and self.f["vollbild_pause"]:
            if now - self.last_poll > 0.25:
                self.last_poll = now
                self.poll_windows()
            return
        if now - self.last_poll > 0.033:
            self.last_poll = now
            self.poll_windows()
        px, py = winapi.zeiger()
        if dt > 0:
            self.ptr_v = ((px - self.ptr[0]) / dt, (py - self.ptr[1]) / dt)
        self.ptr = (px, py)
        if self.pet_pos is not None:
            cx, cy, _ = self.pet_pos
            if self.pet_last is not None and dt > 0:
                a = 0.25
                self.pet_v = (self.pet_v[0] * (1 - a) + (cx - self.pet_last[0]) / dt * a,
                              self.pet_v[1] * (1 - a) + (cy - self.pet_last[1]) / dt * a)
            self.pet_last = (cx, cy)
        else:
            self.pet_last = None
            self.pet_v = (0.0, 0.0)
        if self.tune.profil:
            for name, fn, args in (("r_himmel", self.update_sky, (now,)), ("r_physik", self.step, (dt, t)),
                                   ("r_flush", self.flush, ())):
                t0 = time.perf_counter()
                fn(*args)
                self.prof_add(name, time.perf_counter() - t0)
            self.prof_ausgeben(now)
        else:
            self.update_sky(now)
            self.step(dt, t)
            self.flush()
        self.leistung_pruefen(now, time.perf_counter() - t_rechnen0)

    def on_draw(self, cr, mx, my, mw, mh, rect):
        t_start = time.perf_counter()
        cr.save()
        cr.reset_clip()
        cr.rectangle(*rect)
        cr.clip()
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.translate(-mx, -my)
        self._draw_szene(cr, mx, my, mw, mh)
        cr.restore()
        self.t_zeichnen += time.perf_counter() - t_start



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jahreszeit", default="auto",
                    choices=["auto", "winter", "herbst", "fruehling", "sommer"])
    ap.add_argument("--dichte", type=float, default=1.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--dock-titel", default=None, help="Text im Titel/Klassennamen eines Drittanbieter-Docks, auf dem Laub/Schnee liegen soll")
    ap.add_argument("--stimmung", type=float, default=1.0, help="Staerke der Tag/Nacht-Toenung, 0 = aus")
    ap.add_argument("--ohne-himmel", action="store_true", help="keine Sonne/kein Mond")
    ap.add_argument("--umschalten", action="store_true", help="Gesamtschalter in der Einstellungsdatei umschalten und beenden")
    ap.add_argument("--feiertag", default="auto", choices=["auto", "aus"] + list(FEIERTAGE))
    ap.add_argument("--zeit", default=None, help="Uhrzeit simulieren, z.B. 23:30")
    ap.add_argument("--wetter", default="auto", choices=["auto", "aus"] + sorted(TEST_WEATHER))
    a = ap.parse_args()
    if a.umschalten:
        st = Settings()
        st.toggle("overlay")
        print("Overlay:", "an" if st.get("overlay") else "aus")
        return
    if not winapi.einzelinstanz("jahreszeit-overlay"):
        return
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    season = season_of(datetime.date.today().month) if a.jahreszeit == "auto" else a.jahreszeit
    ft = tuple(int(v) for v in a.zeit.split(":")) if a.zeit else None
    ov = Overlay(season, a.dichte, a.fps, a.wetter, a.stimmung, not a.ohne_himmel, ft, a.feiertag, a.dock_titel)
    app.exec()
    for th in ov.threads + ([ov.mprobe] if ov.mprobe else []):
        th.stop.set()


if __name__ == "__main__":
    main()
