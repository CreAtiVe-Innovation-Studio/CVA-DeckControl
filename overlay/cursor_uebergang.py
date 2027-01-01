#!/usr/bin/env python3
"""Cursor-Uebergang: laesst den Mauszeiger zwischen Monitoren unterschiedlicher Pixeldichte "flutschen".
X11/Mutter ordnen Monitore nur in Pixeln an. Hier wird die Hoehe ueber die echten Millimeter (EDID,
xrandr --listmonitors) umgerechnet, an der OBERKANTE verankert: gleiche physische Hoehe -> gleiche Stelle am anderen
Monitor. Die Anpassung geschieht nicht als Sprung an der Kante, sondern stufenlos auf den letzten BAND Pixeln links
von der gemeinsamen Kante (die Hoehe gleitet von der Pixelzeile zur physisch passenden Zeile); rechts der Kante
laeuft der Zeiger ganz normal. Hin- und Herwackeln an der Kante erzeugt dadurch keine Spruenge, und in beiden
Richtungen kommt man auf derselben Spur zurueck. Gedrueckte Maustaste (Fenster ziehen) -> kein Eingriff.
Konfig: ~/.config/jahreszeit/cursor.conf (JSON):
  {"aktiv": true, "versatz_mm": null}   versatz_mm: so viele mm beginnt der rechte Monitor unterhalb der Oberkante des
  linken; null = aus dem Layout (Pixelversatz) berechnen.
Laeuft als systemd-User-Dienst cursor-uebergang.service. Nur Standardbibliothek (ctypes + libX11)."""
import ctypes
import ctypes.util
import json
import os
import re
import subprocess
import sys
import time

CONF = os.path.expanduser("~/.config/jahreszeit/cursor.conf")
POLL = 0.005          # s zwischen Zeigerabfragen (200 Hz)
BAND = 10             # px links der Kante, auf denen die Hoehe stufenlos angeglichen wird (kurz = kaum sichtbarer Knick)
BUTTONS = 0x1F00      # Button1..5 in der X-Statusmaske
STUCK = 120           # so viele Korrekturen hintereinander ohne waagerechte Bewegung -> Dienst pausiert (Selbstschutz)


class Mon:
    def __init__(self, name, x, y, w, h, wmm, hmm):
        self.name, self.x, self.y, self.w, self.h, self.wmm, self.hmm = name, x, y, w, h, wmm, hmm
        self.ppmm = h / hmm if hmm else 4.0   # Pixel pro mm (vertikal)


def lese_monitore():
    test = os.environ.get("CURSOR_MONITORS")  # Testhilfe: "name,x,y,w,h,wmm,hmm;..." statt xrandr
    if test:
        return [Mon(t[0], *(int(v) for v in t[1:])) for t in (e.split(",") for e in test.split(";"))]
    out = subprocess.run(["xrandr", "--current", "--listmonitors"], capture_output=True, text=True).stdout   # --current: ohne das liest xrandr die Monitore jedes Mal neu aus (EDID/DDC-Abfrage alle 10 s = Ruckler, Xorg-Log "EDID vendor ..." im 10-s-Takt)
    res = []
    for line in out.splitlines():
        m = re.search(r"(\d+)/(\d+)x(\d+)/(\d+)\+(-?\d+)\+(-?\d+)\s+(\S+)$", line)
        if m:
            w, wmm, h, hmm, x, y = (int(m.group(i)) for i in range(1, 7))
            res.append(Mon(m.group(7), x, y, w, h, wmm, hmm))
    return res


def paare(mons):
    """Horizontal aneinanderstossende Monitore: [(links, rechts, kante_x)]"""
    res = []
    for a in mons:
        for b in mons:
            if a is not b and a.x + a.w == b.x and a.y < b.y + b.h and b.y < a.y + a.h:
                res.append((a, b, b.x))
    return res


def abbilden(y, von, nach, off_mm, nach_ist_rechts):
    """Globale y-Koordinate auf `von` -> globale y-Koordinate auf `nach`, an der OBERKANTE verankert: die Oberkanten
    liegen physisch off_mm auseinander (der rechte Monitor beginnt off_mm unterhalb der Oberkante des linken), darueber
    hinaus zaehlen echte Millimeter. So passt die Oberkante, und es driftet nach unten nicht mehr auseinander."""
    mm = (y - von.y) / von.ppmm
    mm = mm - off_mm if nach_ist_rechts else mm + off_mm
    return nach.y + int(max(0, min(nach.h - 1, round(mm * nach.ppmm))))


class Uebergang:
    def __init__(self, mons, versatz_mm=None):
        self.paare = paare(mons)
        self.versatz = versatz_mm
        self.prev = None
        self.band = None   # aktiver Gleitbereich: {"kante", "yl", "ylast"}; yl = Hoehe im Pixelraster des linken Monitors

    def _off(self, a, b):
        """Physischer Abstand der Oberkanten in mm: aus dem Layout (Pixelversatz), sofern nicht in der Konfig vorgegeben."""
        return self.versatz if self.versatz is not None else (b.y - a.y) / a.ppmm

    def schritt(self, x, y, maske, jetzt=0.0):
        """Liefert die senkrechte Korrektur in Pixeln (relativ, +unten) oder None."""
        prev, self.prev = self.prev, (x, y)
        if maske & BUTTONS:
            self.band = None
            return None
        if prev is None:
            return None
        px = prev[0]
        for a, b, kante in self.paare:
            lo = kante - BAND
            if lo <= x < kante:
                off = self._off(a, b)
                if self.band is None or self.band["kante"] != kante:
                    yl = abbilden(y, b, a, off, False) if px >= kante else y   # von rechts: zurueckrechnen
                    self.band = {"kante": kante, "yl": float(yl), "ylast": y}
                bd = self.band
                bd["yl"] = max(a.y, min(a.y + a.h - 1, bd["yl"] + (y - bd["ylast"])))   # eigene Bewegung dazu
                t = min(1.0, (x - lo) / (BAND - 1))
                ziel = int(round(bd["yl"] + t * (abbilden(bd["yl"], a, b, off, True) - bd["yl"])))
                bd["ylast"] = ziel
                self.prev = (x, ziel)
                return ziel - y if ziel != y else None
            # Sehr schneller Wisch: das schmale Band wurde in einem Schritt uebersprungen -> Rest der Anpassung sofort
            if px < kante <= x < b.x + b.w:
                bd, self.band = self.band, None
                off = self._off(a, b)
                ziel = abbilden(bd["yl"] if bd and bd["kante"] == kante else y, a, b, off, True)
                self.prev = (x, ziel)
                return ziel - y if ziel != y else None
            if x < lo <= px and a.x <= x:
                off = self._off(a, b)
                ziel = abbilden(y, b, a, off, False) if self.band is None else int(self.band["yl"])
                self.band = None
                self.prev = (x, ziel)
                return ziel - y if ziel != y else None
            if self.band is not None and self.band["kante"] == kante:
                self.band = None
        return None


class X11:
    def __init__(self):
        lib = ctypes.util.find_library("X11")
        self.x = ctypes.CDLL(lib)
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.x.XDefaultRootWindow.restype = ctypes.c_ulong
        self.x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        self.d = self.x.XOpenDisplay(None)
        if not self.d:
            raise RuntimeError("kein X-Display")
        self.root = self.x.XDefaultRootWindow(self.d)
        self.x.XQueryPointer.argtypes = [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_void_p] * 7
        self.x.XWarpPointer.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_uint, ctypes.c_uint, ctypes.c_int, ctypes.c_int]

    def groesse(self):
        """Gesamtgroesse des X-Bildschirms (aendert sich bei jeder Monitor-Umstellung). Reine Abfrage, loest KEINE Neuerkennung aus."""
        return self.x.XDisplayWidth(ctypes.c_void_p(self.d), 0), self.x.XDisplayHeight(ctypes.c_void_p(self.d), 0)

    def zeiger(self):
        r, c = ctypes.c_ulong(), ctypes.c_ulong()
        rx, ry, wx, wy = (ctypes.c_int() for _ in range(4))
        m = ctypes.c_uint()
        self.x.XQueryPointer(self.d, self.root, ctypes.byref(r), ctypes.byref(c), ctypes.byref(rx), ctypes.byref(ry),
                             ctypes.byref(wx), ctypes.byref(wy), ctypes.byref(m))
        return rx.value, ry.value, m.value

    def warp_rel(self, dy):
        """Zeiger relativ zur AKTUELLEN Position senkrecht verschieben (kein waagerechter Ruckler durch Race mit der Maus)."""
        self.x.XWarpPointer(self.d, 0, 0, 0, 0, 0, 0, 0, dy)
        self.x.XFlush(ctypes.c_void_p(self.d))


def lese_conf():
    try:
        with open(CONF) as f:
            c = json.load(f)
        v = c.get("versatz_mm")
        return bool(c.get("aktiv", True)), (float(v) if v is not None else None)
    except (OSError, ValueError, TypeError):
        return True, None


def main():
    xs = X11()
    mons = lese_monitore()
    aktiv, versatz = lese_conf()
    ue = Uebergang(mons, versatz)
    print("Monitore:", [(m.name, m.x, m.y, m.w, m.h, "%dx%d mm" % (m.wmm, m.hmm)) for m in mons], flush=True)
    t_conf = t_mon = t_voll = time.monotonic()
    gr = xs.groesse()
    stuck, last_x, pause_bis = 0, None, 0.0
    while True:
        jetzt = time.monotonic()
        if jetzt - t_conf > 2.0:
            t_conf = jetzt
            aktiv, versatz = lese_conf()
            ue.versatz = versatz
        # xrandr loest bei jedem Aufruf eine Neuerkennung der Monitore aus (EDID/DDC ueber DisplayPort = Ruckler; vorher alle 10 s).
        # Darum nur noch, wenn sich die Gesamtgroesse aendert, sonst hoechstens alle 10 Minuten zur Sicherheit.
        if jetzt - t_mon > 10.0:
            t_mon = jetzt
            gr_neu = xs.groesse()
            if gr_neu == gr and jetzt - t_voll < 600.0:
                neu_lesen = False
            else:
                neu_lesen = True
                gr, t_voll = gr_neu, jetzt
        else:
            neu_lesen = False
        if neu_lesen:
            neu = lese_monitore()
            if [(m.x, m.y, m.w, m.h) for m in neu] != [(m.x, m.y, m.w, m.h) for m in mons] and neu:
                mons = neu
                ue = Uebergang(mons, versatz)
                print("Monitore geaendert:", [(m.name, m.x, m.y, m.w, m.h) for m in mons], flush=True)
        x, y, maske = xs.zeiger()
        r = ue.schritt(x, y, maske, jetzt) if aktiv and jetzt >= pause_bis else None
        if r:
            stuck = stuck + 1 if last_x == x else 0
            if stuck > STUCK:   # Korrektur ohne Bewegung immer wieder: etwas anderes greift mit ein -> kurz aussetzen
                print("Selbstschutz: Pause 30 s", file=sys.stderr, flush=True)
                pause_bis, stuck, ue.band = jetzt + 30.0, 0, None
            else:
                if os.environ.get("CURSOR_DEBUG"):
                    print("korrektur", (x, y), r, flush=True)
                xs.warp_rel(r)
        else:
            stuck = 0
        last_x = x
        time.sleep(POLL)


if __name__ == "__main__":
    sys.exit(main())
