#!/usr/bin/env python3
"""Beispielbild: rendert eine nachgestellte Szene mit allen neuen Overlay-/Pet-Effekten in eine PNG-Datei - OHNE Overlay-Fenster und
ohne GPU (reine CPU-Zeichnung mit cairo), damit der knappe VRAM nicht angefasst wird.   Aufruf: beispielbild.py ausgabe.png"""
import math
import os
import random
import sys
import time

import cairo
from PIL import Image

import jahreszeit as J

HIER = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HIER)
out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/beispielbild.png"
W, H = 2560, 1440
random.seed(11)


def lade_png(pfad):
    im = Image.open(pfad).convert("RGBA")
    data = bytearray(im.tobytes("raw", "BGRa"))
    s = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height)
    return s, data   # data am Leben halten


def rrect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def fenster(cr, x, y, w, h, titel, hell):
    cr.save()
    rrect(cr, x + 4, y + 10, w, h, 12)           # Schatten
    cr.set_source_rgba(0, 0, 0, 0.30)
    cr.fill()
    rrect(cr, x, y, w, h, 12)
    cr.clip()
    cr.set_source_rgb(*((0.95, 0.95, 0.96) if hell else (0.12, 0.13, 0.15)))
    cr.paint()
    cr.set_source_rgb(*((0.88, 0.89, 0.90) if hell else (0.18, 0.19, 0.22)))
    cr.rectangle(x, y, w, 40)
    cr.fill()
    for i, c in enumerate(((0.95, 0.4, 0.38), (0.96, 0.75, 0.25), (0.35, 0.78, 0.4))):
        cr.set_source_rgb(*c)
        cr.arc(x + 24 + i * 22, y + 20, 6, 0, math.tau)
        cr.fill()
    cr.set_source_rgba(0.5, 0.5, 0.55, 1)
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(15)
    cr.move_to(x + w / 2 - 40, y + 26)
    cr.show_text(titel)
    random.seed(int(x * 7 + y))
    for k in range(14):                          # Platzhalter-Textzeilen
        lw = random.uniform(0.25, 0.8) * (w - 80)
        cr.set_source_rgba(*((0.7, 0.72, 0.76, 0.8) if hell else (0.4, 0.46, 0.55, 0.7)))
        cr.rectangle(x + 40, y + 80 + k * 38, lw, 9)
        cr.fill()
    cr.restore()


def sprite(cr, pfad, x, y, links_nativ, nach_rechts, neigung=0.0, groesse=130, spiegeln_zusatz=False):
    s, _d = lade_png(pfad)
    sk = groesse / max(s.get_width(), s.get_height())
    cr.save()
    cr.translate(x, y)
    cr.rotate(neigung)
    zeigt_rechts_nativ = not links_nativ
    if nach_rechts != zeigt_rechts_nativ:
        cr.scale(-1, 1)
    cr.scale(sk, sk)
    cr.set_source_surface(s, -s.get_width() / 2, -s.get_height() / 2)
    cr.paint()
    cr.restore()


def etikett(cr, nr, text, x, y, tx, ty):
    """Nummern-Marke bei (x, y) mit Textfeld bei (tx, ty)."""
    cr.save()
    cr.set_source_rgba(1, 0.85, 0.2, 0.95)
    cr.set_line_width(2)
    cr.move_to(x, y)
    cr.line_to(tx, ty + 18)
    cr.stroke()
    cr.arc(x, y, 14, 0, math.tau)
    cr.set_source_rgba(1, 0.85, 0.2, 1)
    cr.fill()
    cr.set_source_rgb(0.1, 0.1, 0.1)
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(17)
    ext = cr.text_extents(str(nr))
    cr.move_to(x - ext.width / 2 - ext.x_bearing, y + 6)
    cr.show_text(str(nr))
    cr.set_font_size(20)
    ext = cr.text_extents(text)
    bw = ext.width + 30
    rrect(cr, tx, ty, bw, 36, 10)
    cr.set_source_rgba(0.06, 0.07, 0.1, 0.86)
    cr.fill()
    cr.set_source_rgb(1, 1, 1)
    cr.move_to(tx + 15, ty + 25)
    cr.show_text(text)
    cr.restore()


surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
cr = cairo.Context(surf)
bg, _bgd = lade_png(os.path.join(ROOT, "wallpaper-edit/ausgabe/b757/tag_winter_haupt.png"))
cr.set_source_surface(bg, 0, 0)
cr.paint()

# --- Overlay-Zustand nachstellen (ohne Fenster/Anzeige)
ov = J.Overlay.__new__(J.Overlay)
ov.season = "winter"
ov.monitors = [(0, 0, W, H)]
ov.mscale = [1.0]
ov.particles, ov.drops, ov.splashes = [], [], []
ov.tropfen = []
ov.wet = 0.8
ov.f = {k: True for k, _ in J.EFFEKTE}
ov.puddles = {}
ov.holiday = None
from tuning import Tuning
ov.tune = Tuning(datei=False)
ov.qual = 0
ov.eco = False
ov.t_zeichnen = 0.0
ov.t0 = time.monotonic()


def wi_(xid, x, y, w, h, idx):
    wi = J.WinInfo()
    wi.xid, wi.x, wi.y, wi.w, wi.h, wi.idx = xid, x, y, w, h, idx
    return wi


A = wi_(11, 180, 300, 1300, 760, 0)
C = wi_(13, 1780, 200, 560, 400, 1)
B = wi_(12, 900, 460, 1100, 640, 2)
DOCK = wi_(-2, 1041, 1365, 478, 75, 3)
ov.wins = [A, C, B, DOCK]
ov.walls = [A, C, B, DOCK]
ov.piles = {}
for wi in ov.wins:
    p = J.Pile(wi.w, 22)
    n = len(p.h)
    random.seed(wi.xid + 50)
    for i in range(n):
        if wi.xid == -2:
            p.h[i] = max(0.0, 5 + 2.5 * math.sin(i / 4.0) + random.uniform(-0.6, 0.6))
        else:
            kopf = 1.0 if wi.xid == 11 else 0.8
            p.h[i] = max(0.0, kopf * (11.5 + 7 * math.sin(i / 8.0 + wi.xid) + 3.5 * math.sin(i / 2.7) + random.uniform(-1.2, 1.2)))
        p.c[i] = (0.8, 0.35, 0.1)
    ov.piles[wi.xid] = p

# --- Fenster zeichnen
fenster(cr, A.x, A.y, A.w, A.h, "Browser", True)
fenster(cr, C.x, C.y, C.w, C.h, "Notizen", True)
fenster(cr, B.x, B.y, B.w, B.h, "Terminal", False)
# Dock
rrect(cr, 1041, 1365, 478, 75, 18)
cr.set_source_rgba(0.12, 0.13, 0.16, 0.78)
cr.fill()
farben = [(0.9, 0.45, 0.2), (0.3, 0.6, 0.95), (0.35, 0.8, 0.5), (0.95, 0.8, 0.25), (0.7, 0.4, 0.9), (0.9, 0.35, 0.45), (0.85, 0.85, 0.9)]
for cx, f in zip((1076, 1144, 1212, 1280, 1348, 1416, 1484), farben):
    rrect(cr, cx - 24, 1380, 48, 48, 12)
    cr.set_source_rgb(*f)
    cr.fill()

# --- Schneehaufen (neue Optik)
ov.draw_piles(cr, 0, 0, W, H)

# --- Flocken: viele ferne/nahe, dazu ein paar bewusst grosse Kristalle als Blickfang
for _ in range(520):
    q = ov.new_particle(random.uniform(0, W), random.uniform(0, H))
    q.vx, q.vy = random.uniform(-15, 15), q.tvy
    ov.particles.append(q)
kristalle = [(1120, 560), (1650, 700), (1330, 860), (1980, 110), (1500, 640), (1780, 820)]
for x, y in kristalle:
    q = ov.new_particle(x, y)
    q.size, q.z, q.rot = 4.5, 1.0, random.uniform(0, math.pi)
    ov.particles.append(q)
ov.draw_particles(cr, 0, 0, W, H)

# --- Schneeklumpen, die gerade von der Fensterecke rutschen (links an Fenster A und rechts an Fenster C)
for (kx, ky, vx) in ((A.x + 6, A.y + 70, -1), (A.x + 18, A.y + 150, -1), (C.x + C.w + 8, C.y + 55, 1)):
    for dx, dy, r in ((0, 0, 9), (10 * vx, 5, 7), (-6 * vx, 9, 6)):
        g = cairo.RadialGradient(kx + dx - 2, ky + dy - 2, 1, kx + dx, ky + dy, r)
        g.add_color_stop_rgba(0, 1, 1, 1, 1)
        g.add_color_stop_rgba(1, 0.80, 0.88, 1.0, 0.95)
        cr.set_source(g)
        cr.arc(kx + dx, ky + dy, r, 0, math.tau)
        cr.fill()
    cr.set_source_rgba(1, 1, 1, 0.35)   # Fallspur
    cr.set_line_width(3)
    cr.move_to(kx, ky - 30)
    cr.line_to(kx, ky - 4)
    cr.stroke()

# --- Regentropfen an der Unterkante von Fenster C
ov.tropfen = [[C.x + 330, C.y + C.h, 0, 0, 1.2, 2.6], [C.x + 392, C.y + C.h, 0, 0, 0.5, 2.2], [C.x + 468, C.y + C.h, 0, 0, 0.9, 2.5],
              [C.x + 520, C.y + C.h + 70, 900.0, 1, 0.0, 2.0], [C.x + 430, C.y + C.h + 35, 700.0, 1, 0.0, 2.0]]
ov.draw_tropfen(cr, 0, 0, W, H)

# --- Pets
TH = os.path.join(ROOT, "desktop-themes/themes")
sprite(cr, os.path.join(TH, "minecraft/pet.png"), 1246, 1218, True, True, 0.0)                       # huepft von Symbol zu Symbol
sprite(cr, os.path.join(TH, "fortnite/pet.png"), 82, 760, True, False, math.pi / 2)                  # klettert an der linken Wand
sprite(cr, os.path.join(TH, "minecraft/pet.png"), 1500, B.y + 26, True, True, 0.14)                  # haengt an der Fensterkante
sprite(cr, os.path.join(TH, "b757/pet.png"), 560, A.y - 52, False, True, 0.0, 150)                   # sitzt auf Fenster A

# --- Ausschnitte in 4-facher Vergroesserung (Details, die im Gesamtbild klein wirken)
surf.flush()
snap = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
c2 = cairo.Context(snap)
c2.set_source_surface(surf, 0, 0)
c2.paint()


def ausschnitt(rx, ry, bx, by, titel, k=4):
    w_, h_ = 110 * k, 58 * k
    cr.save()
    rrect(cr, bx - 4, by - 4, w_ + 8, h_ + 8 + 34, 12)
    cr.set_source_rgba(0.06, 0.07, 0.1, 0.92)
    cr.fill()
    rrect(cr, bx, by, w_, h_, 8)
    cr.clip()
    cr.translate(bx, by)
    cr.scale(k, k)
    cr.set_source_surface(snap, -rx, -ry)
    cr.get_source().set_filter(cairo.FILTER_BEST)
    cr.paint()
    cr.restore()
    cr.set_source_rgb(1, 1, 1)
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(19)
    cr.move_to(bx + 6, by + h_ + 25)
    cr.show_text(titel)


ausschnitt(620, 262, 1560, 1130, "Detail 4x: Haufen mit Licht, Schatten, Glitzer")
ausschnitt(C.x + 330, C.y + C.h - 18, 2030, 1130, "Detail 4x: Tropfen an der Fensterkante")
ausschnitt(1075, 528, 2030, 860, "Detail 4x: Eiskristall und ferne Flocken")

# --- Beschriftungen
etikett(cr, 1, "Schneehaufen: Licht, Schatten, Glitzer", 860, A.y - 12, 760, 90)
etikett(cr, 2, "abgerundete Fensterecke", A.x + 30, A.y - 3, 70, 200)
etikett(cr, 3, "Eiskristall (nahe Flocke)", 1120, 560, 1150, 505)
etikett(cr, 4, "ferne Flocken fehlen hinter dem Fenster", 1300, 780, 1010, 880)
etikett(cr, 5, "Schneeklumpen rutschen ab", A.x + 6, A.y + 110, 20, 470)
etikett(cr, 6, "Tropfen an der Fensterkante", C.x + 468, C.y + C.h + 6, 1830, 690)
etikett(cr, 7, "Pet huepft von Dock-Symbol zu Symbol", 1290, 1230, 1560, 1030)
etikett(cr, 8, "Pet klettert an der Wand", 82, 700, 130, 940)
etikett(cr, 9, "Pet haengt an der Kante", 1530, B.y + 30, 1570, 400)
etikett(cr, 10, "Pet sitzt/schlaeft auf dem Fenster und faehrt mit", 560, A.y - 70, 620, 190)

surf.write_to_png(out)
print("geschrieben:", out)
