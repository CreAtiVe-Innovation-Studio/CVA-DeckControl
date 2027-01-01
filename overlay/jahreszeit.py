#!/usr/bin/env python3
"""Jahreszeiten-Overlay fuer GNOME/X11: Schnee, Laub, Bluetenblaetter, Pollen.
Partikel bleiben auf Fensterkanten liegen, die Maus pustet sie weg, Fenster
verschieben schuettelt sie ab. Das Overlay ist klick-durchlaessig."""
import argparse
import datetime
import fcntl
import json
import os
import math
import random
import signal
import subprocess
import sys
import time
import traceback

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gdk, GLib, Gio, Gtk, Wnck

from astro import season_of, sun_position
from cursor_uebergang import Mon, abbilden, lese_conf, paare

from einstellungen import EFFEKTE, Settings, Tray
from feiertage import FEIERTAGE, Feiertag, aktiver_feiertag
from gpu import ECO_MIB, ECO_RESUME_MIB, VRAM_PAUSE_MIB, VRAM_RESUME_MIB, vram_free_mib
from konstanten import *   # noqa: F401,F403  (Wetter-Codes, Pet-Tabellen, Farben, SEASONS ...)
from modell import Drop, Particle, Pile, WinInfo
from simulation import PANEL_HOEHE, Simulation, lerp4, mood_of, moon_phase
from tuning import Budget, Tuning

BAND = 96   # Bandhoehe in px fuer neuzeichnen = baender












class Overlay(Simulation):
    def __init__(self, season, density, fps, wetter="auto", stimmung=1.0, himmel=True, fake_time=None, feiertag="auto"):
        self.sim_init(season, density, fps, stimmung, himmel, fake_time, feiertag)
        self.wnck = Wnck.Screen.get_default()
        self.wnck.force_update()
        self.display = Gdk.Display.get_default()
        self.pointer = self.display.get_default_seat().get_pointer()
        self.monitors = []
        self.windows = []
        for i in range(self.display.get_n_monitors()):
            g = self.display.get_monitor(i).get_geometry()
            self.monitors.append((g.x, g.y, g.width, g.height))
            self.windows.append(self._make_window(g))
        # Physische Groesse: Partikel/Haufen/Regen sollen auf Monitoren mit unterschiedlicher Pixeldichte gleich gross
        # und gleich schnell wirken. Faktor 1.0 = dichtester Monitor, weniger dichte Monitore bekommen Faktor < 1.
        ppmm = []
        for i, mon in enumerate(self.monitors):
            hmm = self.display.get_monitor(i).get_height_mm()
            ppmm.append(mon[3] / hmm if hmm > 0 else 0.0)
        top = max(ppmm) if ppmm else 0.0
        self.mscale = [(v / top if top > 0 and v > 0 else 1.0) for v in ppmm]
        # Hoehenanpassung an der gemeinsamen Monitorkante wie beim Cursor (cursor_uebergang.py): gleiche physische Hoehe
        mons = []
        for i, mon in enumerate(self.monitors):
            gm = self.display.get_monitor(i)
            mons.append(Mon("m%d" % i, mon[0], mon[1], mon[2], mon[3], gm.get_width_mm(), gm.get_height_mm()))
        self.seams = paare(mons)
        self.seam_versatz = lese_conf()[1]
        self.dock = None
        self.tray = Tray(self.set, self.on_settings_changed, Gtk.main_quit)
        self.on_settings_changed()
        self.start_probe()
        if wetter == "auto":
            self.start_weather_probe()
        elif wetter in TEST_WEATHER:
            self.apply_weather(dict(TEST_WEATHER[wetter]))
        self.panel_fenster = self.windows[self.primary_index()] if self.windows else None
        self.start_wachen()
        GLib.timeout_add(4000, self._zweitfenster_neu_zeigen)
        GLib.timeout_add(self.interval, self.tick)

    def start_wachen(self):
        """Bildschirmsperre (GNOME ScreenSaver) und Monitor-Aenderungen beobachten."""
        try:
            self.sperr_proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None,
                "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", None)
            self.sperr_proxy.connect("g-signal", self.on_sperre)
            r = self.sperr_proxy.call_sync("GetActive", None, Gio.DBusCallFlags.NONE, 500, None)
            self.gesperrt = bool(r.unpack()[0])
        except Exception as e:
            print("Sperrbildschirm-Erkennung nicht verfuegbar:", e, flush=True)
        try:
            Gdk.Screen.get_default().connect("monitors-changed", self.on_monitore)
        except Exception as e:
            print("Monitor-Beobachtung nicht verfuegbar:", e, flush=True)

    def on_sperre(self, proxy, sender, signal, params):
        if signal == "ActiveChanged":
            self.gesperrt = bool(params.unpack()[0])
            print("Bildschirmsperre", "an: Overlay ruht" if self.gesperrt else "aus: Overlay laeuft", flush=True)
            self.last = time.monotonic()

    def on_monitore(self, screen):
        GLib.timeout_add_seconds(3, self._monitore_pruefen)   # entprellen: Monitore melden sich oft mehrfach

    def _monitore_pruefen(self):
        neu = []
        for i in range(self.display.get_n_monitors()):
            g = self.display.get_monitor(i).get_geometry()
            neu.append((g.x, g.y, g.width, g.height))
        if neu != self.monitors:
            print("Monitore geaendert:", self.monitors, "->", neu, "- Neustart", flush=True)
            self.neustart = True
            Gtk.main_quit()
        return False

    def update_music_probe(self):
        want = self.f["musik"] and self.f["overlay"]
        if want and self.mprobe is None:
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "musik_probe.py")
            self.mprobe = subprocess.Popen([sys.executable, script], stdout=subprocess.PIPE)
            fd = self.mprobe.stdout.fileno()
            os.set_blocking(fd, False)
            self.mbuf = b""
            self.mwatch = GLib.io_add_watch(fd, GLib.IO_IN | GLib.IO_HUP, self.on_music_probe)
        elif not want and self.mprobe is not None:
            GLib.source_remove(self.mwatch)
            self.mprobe.terminate()
            self.mprobe = None
            self.music = 0.0

    def on_music_probe(self, fd, cond):
        try:
            data = os.read(fd, 4096)
        except OSError:
            return True
        if not data:
            self.mprobe = None
            return False
        self.mbuf += data
        while b"\n" in self.mbuf:
            line, self.mbuf = self.mbuf.split(b"\n", 1)
            try:
                total, bass = (float(v) for v in line.split())
            except ValueError:
                continue
            self.music = self.music * 0.7 + min(1.0, total * 5) * 0.3
            jetzt_m = time.monotonic()
            if jetzt_m - getattr(self, "_musik_datei", 0.0) > 1.0:   # Pegel fuer das Pet (tanzt bei Musik)
                self._musik_datei = jetzt_m
                try:
                    with open(os.path.expanduser("~/.cache/jahreszeit/musik.txt"), "w") as mf:
                        mf.write("%.3f" % self.music)
                except OSError:
                    pass
            self.bass_avg = self.bass_avg * 0.97 + bass * 0.03
            now = time.monotonic()
            if bass > max(0.015, 1.5 * self.bass_avg) and now - self.last_beat > 0.25:
                self.last_beat = now
                self.beat_pending = True
        return True

    def primary_geo(self):
        m = self.display.get_primary_monitor()
        return m.get_geometry() if m is not None else None

    def clip_region(self, cr, region):
        Gdk.cairo_region(cr, region)

    def primary_index(self):
        m = self.display.get_primary_monitor()
        if m is not None:
            g = m.get_geometry()
            for i, mon in enumerate(self.monitors):
                if mon[:2] == (g.x, g.y):
                    return i
        return 0

    def clip_visible(self, cr, wi, mx, my, mw, mh):
        region = cairo.Region(cairo.RectangleInt(mx, my, mw, mh))
        for o in self.walls:
            if o.idx > wi.idx:
                region.subtract(cairo.RectangleInt(o.x, o.y, o.w, o.h))
        Gdk.cairo_region(cr, region)
        cr.clip()

    def apply_visibility(self):
        for i, win in enumerate(self.windows):
            want = self.f["overlay"] and not self.vram_pause and not (self.f["vollbild_pause"] and i in self.paused)
            if want and not win.get_visible():
                win.show()
                win.input_shape_combine_region(cairo.Region())
                gw = win.get_window()
                if gw is not None:
                    gw.set_pass_through(True)
                self.full = True
            elif not want and win.get_visible():
                win.hide()

    def _make_window(self, g):
        win = Gtk.Window(type=Gtk.WindowType.POPUP)
        win.set_app_paintable(True)
        win.set_decorated(False)
        win.set_accept_focus(False)
        win.set_skip_taskbar_hint(True)
        win.set_keep_above(True)
        visual = win.get_screen().get_rgba_visual()
        if visual:
            win.set_visual(visual)
        win.set_default_size(g.width, g.height)
        win.move(g.x, g.y)
        win.connect("draw", self.on_draw, g.x, g.y, g.width, g.height)
        win.set_opacity(0.0)   # weich einblenden statt hartem Aufploppen (Flackern beim Anmelden)
        win.show_all()
        win.input_shape_combine_region(cairo.Region())
        gw = win.get_window()
        if gw is not None:
            gw.set_pass_through(True)
        stufe = [0]

        def einblenden():
            stufe[0] += 1
            win.set_opacity(min(1.0, stufe[0] / 25.0))
            return stufe[0] < 25
        GLib.timeout_add(100, einblenden)   # 2,5 s
        return win

    def _zweitfenster_neu_zeigen(self):
        """Die Fenster der Nebenmonitore einmal aus- und einblenden. Sonst zeigt mutter sie nach dem Start ohne Transparenz
        (nur die Farbwerte, also schwarz - das Hintergrundbild des zweiten Monitors fehlte, im Test 40 s bis viele Minuten).
        Das Hauptfenster bleibt unberuehrt: Aus-/Einblenden dort laesst die durchscheinende GNOME-Leiste flackern."""
        for win, g in zip(self.windows, self.monitors):
            if win is self.panel_fenster:
                continue
            win.hide()
            win.show()
            win.move(g[0], g[1])
            win.input_shape_combine_region(cairo.Region())
            gw = win.get_window()
            if gw is not None:
                gw.set_pass_through(True)
        self.full = True
        return False

    def start_probe(self):
        bottoms = ",".join(str(m[1] + m[3]) for m in self.monitors)
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dock_probe.py")
        self.probe = subprocess.Popen([sys.executable, script, bottoms], stdout=subprocess.PIPE)
        fd = self.probe.stdout.fileno()
        os.set_blocking(fd, False)
        GLib.io_add_watch(fd, GLib.IO_IN | GLib.IO_HUP, self.on_probe)

    def on_probe(self, fd, cond):
        try:
            data = os.read(fd, 4096)
        except OSError:
            return True
        if not data:
            return False
        lines = data.decode().strip().splitlines()
        if lines:
            parts = lines[-1].split()
            self.dock = tuple(int(v) for v in parts) if len(parts) == 4 else None
        return True

    def start_weather_probe(self):
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wetter_probe.py")
        self.wprobe = subprocess.Popen([sys.executable, script], stdout=subprocess.PIPE)
        fd = self.wprobe.stdout.fileno()
        os.set_blocking(fd, False)
        self.wbuf = b""
        GLib.io_add_watch(fd, GLib.IO_IN | GLib.IO_HUP, self.on_weather_probe)

    def on_weather_probe(self, fd, cond):
        try:
            data = os.read(fd, 8192)
        except OSError:
            return True
        if not data:
            return False
        self.wbuf += data
        while b"\n" in self.wbuf:
            line, self.wbuf = self.wbuf.split(b"\n", 1)
            try:
                self.apply_weather(json.loads(line))
            except (ValueError, KeyError):
                pass
        return True

    def _schaden(self, win, x, y, w, h):
        """Neuzeichnen anmelden. Auf dem Hauptmonitor bleibt der Streifen der GNOME-Leiste (oben, PANEL_HOEHE px) ausgespart:
        Blur-my-Shell berechnet die durchscheinende Leiste neu, wenn das Overlay darueber Schaden meldet - das Flackern.
        w=None: ganzes Fenster."""
        if win is self.panel_fenster:
            if w is None:
                x, y, w, h = 0, 0, win.get_allocated_width(), win.get_allocated_height()
            if y < PANEL_HOEHE:
                h -= PANEL_HOEHE - y
                y = PANEL_HOEHE
            if h <= 0 or w <= 0:
                return
            win.queue_draw_area(x, y, w, h)
        elif w is None:
            win.queue_draw()
        else:
            win.queue_draw_area(x, y, w, h)

    def flush(self):
        modus = self.tune.neuzeichnen
        if self.full:
            for w in self.windows:
                self._schaden(w, 0, 0, None, None)
            self.full = False
            self.dirty.clear()
            self.rects.clear()
            return
        if modus in ("baender", "voll"):
            self._flush_gebuendelt(modus)
            return
        for rx, ry, rw, rh in self.rects:   # genaue Rechtecke (Partikel): viel kleiner als ganze Kacheln
            for (mx, my, mw, mh), win in zip(self.monitors, self.windows):
                x0, y0 = max(rx, mx), max(ry, my)
                x1, y1 = min(rx + rw, mx + mw), min(ry + rh, my + mh)
                if x1 > x0 and y1 > y0:
                    self._schaden(win, int(x0 - mx), int(y0 - my), int(x1 - x0) + 2, int(y1 - y0) + 2)
        self.rects.clear()
        for tx, ty in self.dirty:
            gx, gy = tx * TILE, ty * TILE
            for (mx, my, mw, mh), win in zip(self.monitors, self.windows):
                x0, y0 = max(gx, mx), max(gy, my)
                x1, y1 = min(gx + TILE, mx + mw), min(gy + TILE, my + mh)
                if x1 > x0 and y1 > y0:
                    self._schaden(win, x0 - mx, y0 - my, x1 - x0, y1 - y0)
        self.dirty.clear()

    def _flush_gebuendelt(self, modus):
        """Wenige grosse Anfragen statt hunderter kleiner (der X-Server verbraucht Zeit pro Anfrage, kaum pro Pixel):
        'baender' = je Monitor und Band (BAND px hoch) ein Rechteck ueber den betroffenen x-Bereich; 'voll' = ganzes Fenster."""
        alle = list(self.rects) + [(tx * TILE, ty * TILE, TILE, TILE) for tx, ty in self.dirty]
        self.rects.clear()
        self.dirty.clear()
        for (mx, my, mw, mh), win in zip(self.monitors, self.windows):
            baender = {}
            for rx, ry, rw, rh in alle:
                x0, y0 = max(rx, mx), max(ry, my)
                x1, y1 = min(rx + rw, mx + mw), min(ry + rh, my + mh)
                if x1 <= x0 or y1 <= y0:
                    continue
                if modus == "voll":
                    self._schaden(win, 0, 0, None, None)
                    break
                for band in range(int((y0 - my) // BAND), int((y1 - my - 1) // BAND) + 1):
                    lo, hi = baender.get(band, (1 << 30, -1))
                    baender[band] = (min(lo, x0), max(hi, x1))
            for band, (lo, hi) in baender.items():
                self._schaden(win, int(lo - mx), band * BAND, int(hi - lo), BAND)

    def poll_windows(self):
        self.wnck.force_update()
        ws = self.wnck.get_active_workspace()
        wins = []
        stacked = self.wnck.get_windows_stacked()
        self.pet_pos = None
        walls = []
        paused = set()
        for idx, w in enumerate(stacked):
            if w.get_class_group_name() in PET_CLASSES:
                gx, gy, gw, gh = w.get_geometry()
                kind = PET_KIND.get(self.pet_theme(w.get_pid()), "flying")
                self.pet_pos = (gx + gw / 2, gy + PET_CENTER_DY, kind)
            if w.is_minimized():
                continue
            if (w.is_fullscreen() or w.is_maximized_vertically()) and ws is not None and not w.is_on_workspace(ws):
                continue   # maximiertes Fenster auf einem anderen Arbeitsbereich verdeckt hier nichts
            if w.is_fullscreen() or w.is_maximized_vertically():
                if w.is_fullscreen() and not w.is_skip_tasklist():
                    fx, fy, fw, fh = w.get_geometry()
                    for mi, (mx0, my0, mw0, mh0) in enumerate(self.monitors):
                        if mx0 <= fx + fw / 2 < mx0 + mw0 and my0 <= fy + fh / 2 < my0 + mh0:
                            paused.add(mi)
                if not (w.is_skip_tasklist() or w.get_class_group_name() in IGNORE):
                    gx, gy, gw, gh = w.get_geometry()
                    wall = WinInfo()
                    wall.xid, wall.x, wall.y, wall.w, wall.h, wall.idx = -2, gx, gy, gw, gh, idx
                    walls.append(wall)
                continue
            if w.is_skip_tasklist() or w.get_class_group_name() in IGNORE \
                    or w.get_class_instance_name() in IGNORE:
                continue
            if w.get_window_type() not in (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG):
                continue
            if ws is not None and not w.is_on_workspace(ws):
                continue
            x, y, ww, hh = w.get_geometry()
            wi = WinInfo()
            wi.xid = w.get_xid()
            wi.x, wi.y, wi.w, wi.h = x, y, ww, hh
            wi.idx = idx
            wins.append(wi)
        if paused != self.paused:
            self.paused = paused
            self.apply_visibility()
        if self.dock is not None and self.cfg["settles"]:
            d = WinInfo()
            d.xid = -1
            d.x, d.y, d.w, d.h = self.dock
            d.idx = 10 ** 6
            wins.append(d)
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
                self.piles[wi.xid] = Pile(wi.w, self.cfg["cap"] * self.scale_at(wi.x + wi.w / 2))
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

    def tick(self):
        try:
            self._tick()
        except Exception:
            traceback.print_exc()
        neu = self._soll_intervall()
        if neu != self.interval:   # Bildrate in tuning.json geaendert: Zeitgeber neu setzen
            print("Bildrate: %d ms -> %d ms" % (self.interval, neu), flush=True)
            self.interval = neu
            GLib.timeout_add(neu, self.tick)
            return False
        return True

    def _tick(self):
        t_rechnen0 = time.perf_counter()
        if self.eco:   # Sparmodus: nur jedes zweite Bild
            self.frame += 1
            if self.frame % 2:
                return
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
        if self.f["vram_schutz"] and now - self.last_vram > 3.0:
            self.last_vram = now
            free = vram_free_mib()
            if free is not None:
                if not self.eco and free < ECO_MIB:
                    self.eco = True
                    print("Sparmodus an: nur", int(free), "MiB VRAM frei", flush=True)
                elif self.eco and free > ECO_RESUME_MIB:
                    self.eco = False
                    print("Sparmodus aus:", int(free), "MiB VRAM frei", flush=True)
                if not self.vram_pause and free < VRAM_PAUSE_MIB:
                    self.vram_pause = True
                    self.vram_ok_since = 0.0
                    self.apply_visibility()
                    self.tray.update_icon(self.f["overlay"], True)
                    self.tray.set_status("Pausiert: GPU-Speicher knapp (%d MiB frei)" % free)
                    print("VRAM-Schutz: pausiert,", int(free), "MiB frei", flush=True)
                elif self.vram_pause and free > VRAM_RESUME_MIB:
                    if self.vram_ok_since == 0.0:
                        self.vram_ok_since = now
                    elif now - self.vram_ok_since > 10:
                        self.vram_pause = False
                        self.apply_visibility()
                        self.tray.update_icon(self.f["overlay"], False)
                        self.tray.set_status("Overlay aktiv")
                        print("VRAM-Schutz: wieder aktiv,", int(free), "MiB frei", flush=True)
                else:
                    self.vram_ok_since = 0.0
        elif not self.f["vram_schutz"] and self.vram_pause:
            self.vram_pause = False
            self.apply_visibility()
        if not self.f["overlay"] or self.vram_pause or self.gesperrt:
            return
        if self.paused and len(self.paused) >= len(self.windows) and self.f["vollbild_pause"]:
            if now - self.last_poll > 0.25:
                self.last_poll = now
                self.poll_windows()
            return
        if now - self.last_poll > 0.033:
            self.last_poll = now
            t0 = time.perf_counter()
            self.poll_windows()
            if self.tune.profil:
                self.prof_add("r_fenster", time.perf_counter() - t0)
        _, px, py = self.pointer.get_position()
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

    def on_draw(self, widget, cr, mx, my, mw, mh):
        t_start = time.perf_counter()
        try:
            return self._on_draw(widget, cr, mx, my, mw, mh)
        finally:
            self.t_zeichnen += time.perf_counter() - t_start

    def _on_draw(self, widget, cr, mx, my, mw, mh):
        if self.panel_fenster is not None and widget is self.panel_fenster:
            cr.rectangle(0, PANEL_HOEHE, mw, mh - PANEL_HOEHE)   # Leistenstreifen nie bemalen (siehe _schaden)
            cr.clip()
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.translate(-mx, -my)
        self._draw_szene(cr, mx, my, mw, mh)
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jahreszeit", default="auto",
                    choices=["auto", "winter", "herbst", "fruehling", "sommer"])
    ap.add_argument("--dichte", type=float, default=1.0)
    ap.add_argument("--fps", type=int, default=60)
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
    if os.environ.get("XDG_SESSION_TYPE", "x11") != "x11":
        return
    lock = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "jahreszeit.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    season = season_of(datetime.date.today().month) if a.jahreszeit == "auto" else a.jahreszeit
    ft = tuple(int(v) for v in a.zeit.split(":")) if a.zeit else None
    ov = Overlay(season, a.dichte, a.fps, a.wetter, a.stimmung, not a.ohne_himmel, ft, a.feiertag)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, Gtk.main_quit)
    Gtk.main()
    for pr in (getattr(ov, "probe", None), getattr(ov, "wprobe", None), getattr(ov, "mprobe", None)):
        if pr:
            pr.terminate()
    if getattr(ov, "neustart", False):
        sys.exit(75)   # systemd (Restart=on-failure) startet mit der neuen Monitor-Anordnung neu


if __name__ == "__main__":
    main()
