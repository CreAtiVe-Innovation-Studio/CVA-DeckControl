#!/usr/bin/env python3
"""Zeichentest ohne Overlay-Fenster: rendert Haufen/Flocken/Tropfen deterministisch (feste Zufallszahlen, feste Uhr).
Aufruf: test_zeichnen.py ausgabe.png [winter|herbst]   -   rendern(jahreszeit) liefert die cairo-Flaeche (fuer test_regression.py)."""
import math
import random
import sys

import cairo

import jahreszeit as J
import simulation as S
from tuning import Tuning


class _FesteUhr:
    """Ersetzt das time-Modul in jahreszeit.py: Zeichnen haengt von der Uhr ab (drehende Kristalle, Funkeln)."""
    monotonic = staticmethod(lambda: 100.0)
    perf_counter = staticmethod(lambda: 0.0)
    time = staticmethod(lambda: 1.7e9)


def rendern(season="winter", seed=7, qual=0):
    J.time = _FesteUhr
    S.time = _FesteUhr   # der gemeinsame Kern (simulation.py) hat sein eigenes time
    random.seed(seed)
    W, H = 1100, 520
    ov = J.Overlay.__new__(J.Overlay)
    ov.tune = Tuning(datei=False)
    ov.qual = qual
    ov.eco = False
    ov.t_zeichnen = 0.0
    ov.season = season
    ov.monitors = [(0, 0, W, H)]
    ov.mscale = [1.0]
    ov.particles, ov.drops, ov.splashes = [], [], []
    ov.tropfen = []
    ov.wet = 0.8
    ov.f = {k: True for k, _ in J.EFFEKTE}
    ov.puddles = {}
    ov.holiday = None
    ov.t0 = 95.0

    def fenster(xid, x, y, w, h, idx):
        wi = J.WinInfo()
        wi.xid, wi.x, wi.y, wi.w, wi.h, wi.idx = xid, x, y, w, h, idx
        return wi

    a = fenster(11, 60, 170, 620, 300, 1)
    b = fenster(12, 520, 250, 520, 240, 0)   # liegt vor a, verdeckt dessen Ecke
    ov.wins = [a, b]
    ov.walls = [a, b]
    ov.piles = {}
    for wi in ov.wins:
        p = J.Pile(wi.w, 22)
        n = len(p.h)
        for i in range(n):
            base = 9 + 6 * math.sin(i / 7.0) + 4 * math.sin(i / 2.3) + random.uniform(-1, 1)
            p.h[i] = max(0.0, base)
            p.c[i] = (0.8, 0.35, 0.1)
        ov.piles[wi.xid] = p
    for _ in range(260):
        q = ov.new_particle(random.uniform(0, W), random.uniform(0, H))
        q.vx, q.vy = random.uniform(-20, 20), q.tvy
        ov.particles.append(q)
    # Tropfen testweise: [x, y, vy, zustand, alter]
    ov.tropfen = [[200, 470, 0.0, 0, 0.9, 2.2], [320, 470, 0.0, 0, 0.3, 2.0], [400, 430, 700.0, 1, 0.0, 2.0]]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf)
    cr.set_source_rgb(0.20, 0.30, 0.44)
    cr.paint()
    for wi in (a, b):   # Fenster als graue Flaechen
        cr.set_source_rgb(0.16, 0.17, 0.19) if wi is a else cr.set_source_rgb(0.24, 0.25, 0.28)
        cr.rectangle(wi.x, wi.y, wi.w, wi.h)
        cr.fill()
    ov.draw_piles(cr, 0, 0, W, H)
    ov.draw_particles(cr, 0, 0, W, H)
    if hasattr(ov, "draw_tropfen"):
        ov.draw_tropfen(cr, 0, 0, W, H)
    return surf


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/test_zeichnen.png"
    jz = sys.argv[2] if len(sys.argv) > 2 else "winter"
    rendern(jz).write_to_png(out)
    print("geschrieben:", out)
