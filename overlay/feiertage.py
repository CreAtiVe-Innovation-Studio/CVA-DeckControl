"""Feiertags-Effekte: Halloween (Fledermaeuse), Weihnachten (Lichterkette + Sternschnuppen), Silvester (Feuerwerk + Konfetti)."""
import datetime
import math
import random

import cairo

LICHT_Y_PRIMAER = 44   # Lichterkette auf dem Hauptmonitor unterhalb der GNOME-Leiste (32 px); darueber flackerte der Glanz in die Uhr-Leiste
FEIERTAGE = ("halloween", "weihnachten", "silvester")


def aktiver_feiertag(now):
    m, d, h = now.month, now.day, now.hour
    if (m == 10 and d >= 28) or (m == 11 and d == 1):
        return "halloween"
    if m == 12 and 20 <= d <= 26:
        return "weihnachten"
    if (m == 12 and d == 31 and h >= 18) or (m == 1 and d == 1 and h < 4):
        return "silvester"
    return None


class Feiertag:
    def __init__(self, name, monitors, primary_index):
        self.name = name
        self.monitors = monitors
        self.primary = primary_index
        self.bats = []
        self.sparks = []
        self.confetti = []
        self.stars = []
        self.next_burst = 0.5
        if name == "halloween":
            for _ in range(6):
                self.bats.append(self.new_bat(first=True))
        elif name == "weihnachten":
            for _ in range(26):
                self.stars.append(self.new_star(first=True))
        elif name == "silvester":
            for _ in range(70):
                self.confetti.append(self.new_confetti(first=True))

    # ---------- Halloween
    def new_bat(self, first=False):
        m = random.choice(self.monitors)
        left = random.random() < 0.5
        x = m[0] + (random.uniform(0, m[2]) if first else (-40 if left else m[2] + 40))
        return {"x": x, "y0": m[1] + random.uniform(0.12, 0.7) * m[3], "vx": (1 if left else -1) * random.uniform(110, 210),
                "phase": random.uniform(0, 6.28), "amp": random.uniform(20, 70), "s": random.uniform(0.7, 1.3),
                "m": m, "w": random.uniform(0.6, 1.4)}

    # ---------- Weihnachten
    def new_star(self, first=False):
        m = random.choice(self.monitors)
        return {"x": m[0] + random.uniform(0, m[2]), "y": m[1] + (random.uniform(0, m[3]) if first else -10),
                "vy": random.uniform(25, 55), "ph": random.uniform(0, 6.28), "s": random.uniform(3.5, 7)}

    # ---------- Silvester
    def new_confetti(self, first=False):
        m = random.choice(self.monitors)
        return {"x": m[0] + random.uniform(0, m[2]), "y": m[1] + (random.uniform(0, m[3]) if first else -10),
                "vy": random.uniform(50, 110), "sw": random.uniform(0.8, 2.2), "ph": random.uniform(0, 6.28),
                "rot": random.uniform(0, 6.28), "vr": random.uniform(-5, 5),
                "c": random.choice([(1, 0.3, 0.4), (1, 0.85, 0.2), (0.3, 0.8, 1), (0.6, 0.4, 1), (0.4, 1, 0.5)]), "m": m}

    def burst(self):
        m = random.choice(self.monitors)
        cx = m[0] + random.uniform(0.15, 0.85) * m[2]
        cy = m[1] + random.uniform(0.1, 0.5) * m[3]
        col = random.choice([(1, 0.3, 0.3), (1, 0.85, 0.3), (0.4, 0.8, 1), (0.8, 0.5, 1), (0.5, 1, 0.6), (1, 1, 1)])
        n = random.randint(55, 90)
        sp = random.uniform(120, 250)
        for i in range(n):
            a = math.tau * i / n + random.uniform(-0.05, 0.05)
            v = sp * random.uniform(0.75, 1.0)
            self.sparks.append([cx, cy, math.cos(a) * v, math.sin(a) * v, 0.0, random.uniform(1.1, 1.8), col])

    def positionen(self):
        """Alle bewegten Dinge als (x, y, Radius): Grundlage fuer die Neuzeichen-Bereiche."""
        if self.name == "halloween":
            return [(b["x"], b["y"], 75) for b in self.bats]
        if self.name == "weihnachten":
            return [(s["x"], s["y"], 18) for s in self.stars]
        return [(c["x"], c["y"], 14) for c in self.confetti] + [(sp[0], sp[1], 9) for sp in self.sparks]

    def lichter_rechtecke(self):
        """Streifen der Lichterkette je Monitor (x, y, Breite, Hoehe)."""
        return [(x0, y0 + (LICHT_Y_PRIMAER if idx == self.primary else 6) - 6, w0, 34) for idx, (x0, y0, w0, h0) in enumerate(self.monitors)]

    def step(self, dt, t, wind, mark=None, mark_rect=None):
        """mark/mark_rect: Rueckrufe des Overlays; ohne sie wird nichts gemeldet (der Aufrufer zeichnet dann alles neu)."""
        if mark is not None:
            for p in self.positionen():
                mark(*p)
            if self.name == "weihnachten" and mark_rect is not None and int(t * 20) != getattr(self, "_licht_tick", None):
                self._licht_tick = int(t * 20)   # Lichterkette flimmert: 20 Mal pro Sekunde neu zeichnen reicht
                for r in self.lichter_rechtecke():
                    mark_rect(*r)
        self._bewegen(dt, t, wind)
        if mark is not None:
            for p in self.positionen():
                mark(*p)

    def _bewegen(self, dt, t, wind):
        if self.name == "halloween":
            for i, b in enumerate(self.bats):
                b["x"] += b["vx"] * dt
                b["phase"] += dt * 11 * b["w"]
                m = b["m"]
                b["y"] = b["y0"] + math.sin(t * 1.3 + b["phase"] * 0.1) * b["amp"]
                if b["x"] < m[0] - 80 or b["x"] > m[0] + m[2] + 80:
                    self.bats[i] = self.new_bat()
        elif self.name == "weihnachten":
            for i, s in enumerate(self.stars):
                s["y"] += s["vy"] * dt
                s["x"] += (wind * 0.3 + math.sin(t + s["ph"]) * 12) * dt
                m = self.monitor_at(s["x"])
                if m is None or s["y"] > m[1] + m[3] + 10:
                    self.stars[i] = self.new_star()
        elif self.name == "silvester":
            if t >= self.next_burst:
                self.burst()
                self.next_burst = t + random.uniform(1.2, 3.8)
            keep = []
            for sp in self.sparks:
                sp[4] += dt
                if sp[4] < sp[5]:
                    sp[0] += sp[2] * dt
                    sp[1] += sp[3] * dt
                    sp[2] *= 1 - 0.9 * dt
                    sp[3] = sp[3] * (1 - 0.9 * dt) + 150 * dt
                    keep.append(sp)
            self.sparks = keep
            for i, c in enumerate(self.confetti):
                c["y"] += c["vy"] * dt
                c["x"] += (wind * 0.4 + math.sin(t * c["sw"] + c["ph"]) * 30) * dt
                c["rot"] += c["vr"] * dt
                m = self.monitor_at(c["x"])
                if m is None or c["y"] > m[1] + m[3] + 10:
                    self.confetti[i] = self.new_confetti()

    def monitor_at(self, x):
        for m in self.monitors:
            if m[0] <= x < m[0] + m[2]:
                return m
        return None

    def draw(self, cr, mx, my, mw, mh, t):
        if self.name == "halloween":
            for b in self.bats:
                if mx - 60 <= b["x"] <= mx + mw + 60 and my - 60 <= b["y"] <= my + mh + 60:
                    self.draw_bat(cr, b)
        elif self.name == "weihnachten":
            self.draw_lights(cr, mx, my, mw, mh, t)
            for s in self.stars:
                if mx - 10 <= s["x"] <= mx + mw + 10 and my - 10 <= s["y"] <= my + mh + 10:
                    a = 0.45 + 0.45 * math.sin(t * 4 + s["ph"])
                    self.draw_star(cr, s["x"], s["y"], s["s"], a)
        elif self.name == "silvester":
            for c in self.confetti:
                if mx - 10 <= c["x"] <= mx + mw + 10 and my - 10 <= c["y"] <= my + mh + 10:
                    cr.save()
                    cr.translate(c["x"], c["y"])
                    cr.rotate(c["rot"])
                    cr.scale(1, abs(math.cos(t * 3 + c["ph"])) + 0.15)
                    cr.set_source_rgba(c["c"][0], c["c"][1], c["c"][2], 0.9)
                    cr.rectangle(-3, -2, 6, 4)
                    cr.fill()
                    cr.restore()
            for x, y, _vx, _vy, age, life, col in self.sparks:
                if mx - 10 <= x <= mx + mw + 10 and my - 10 <= y <= my + mh + 10:
                    a = max(0.0, 1 - age / life)
                    cr.set_source_rgba(col[0], col[1], col[2], 0.25 * a)
                    cr.arc(x, y, 5, 0, math.tau)
                    cr.fill()
                    cr.set_source_rgba(min(1, col[0] + 0.3), min(1, col[1] + 0.3), min(1, col[2] + 0.3), a)
                    cr.arc(x, y, 1.9, 0, math.tau)
                    cr.fill()

    def draw_bat(self, cr, b):
        s = b["s"]
        flap = math.sin(b["phase"])
        tip = -13 * s * flap
        cr.save()
        cr.translate(b["x"], b["y"])
        if b["vx"] < 0:
            cr.scale(-1, 1)
        cr.set_source_rgba(0.07, 0.03, 0.12, 0.92)
        for side in (-1, 1):
            cr.move_to(0, -2 * s)
            cr.line_to(side * 14 * s, -9 * s + tip * 0.5)
            cr.line_to(side * 30 * s, tip)
            cr.line_to(side * 24 * s, tip + 7 * s)
            cr.line_to(side * 17 * s, 2 * s + tip * 0.3)
            cr.line_to(side * 9 * s, 5 * s)
            cr.line_to(0, 4 * s)
            cr.close_path()
            cr.fill()
        cr.save()
        cr.scale(1, 1.4)
        cr.arc(0, 0, 4.6 * s, 0, math.tau)
        cr.fill()
        cr.restore()
        cr.move_to(-3.5 * s, -5 * s)
        cr.line_to(-2.5 * s, -10 * s)
        cr.line_to(-0.5 * s, -6 * s)
        cr.close_path()
        cr.move_to(3.5 * s, -5 * s)
        cr.line_to(2.5 * s, -10 * s)
        cr.line_to(0.5 * s, -6 * s)
        cr.close_path()
        cr.fill()
        cr.set_source_rgba(1.0, 0.55, 0.1, 0.9)
        cr.arc(-1.8 * s, -3 * s, 0.9 * s, 0, math.tau)
        cr.arc(1.8 * s, -3 * s, 0.9 * s, 0, math.tau)
        cr.fill()
        cr.restore()

    def draw_star(self, cr, x, y, s, a):
        cr.set_source_rgba(1.0, 0.88, 0.45, a * 0.3)
        cr.arc(x, y, s * 1.6, 0, math.tau)
        cr.fill()
        cr.set_source_rgba(1.0, 0.95, 0.7, a)
        cr.move_to(x, y - s)
        cr.line_to(x + s * 0.28, y - s * 0.28)
        cr.line_to(x + s, y)
        cr.line_to(x + s * 0.28, y + s * 0.28)
        cr.line_to(x, y + s)
        cr.line_to(x - s * 0.28, y + s * 0.28)
        cr.line_to(x - s, y)
        cr.line_to(x - s * 0.28, y - s * 0.28)
        cr.close_path()
        cr.fill()

    def draw_lights(self, cr, mx, my, mw, mh, t):
        cols = [(1.0, 0.25, 0.25), (0.3, 1.0, 0.4), (1.0, 0.85, 0.3), (0.35, 0.6, 1.0)]
        for idx, (x0, y0, w0, h0) in enumerate(self.monitors):
            if (x0, y0) != (mx, my):
                continue
            base = y0 + (LICHT_Y_PRIMAER if idx == self.primary else 6)
            swags = max(4, int(w0 / 380))
            seg = w0 / swags
            cr.set_source_rgba(0.1, 0.25, 0.12, 0.7)
            cr.set_line_width(1.2)
            for k in range(swags):
                cr.move_to(x0 + k * seg, base)
                for u in range(1, 21):
                    xx = x0 + k * seg + seg * u / 20
                    cr.line_to(xx, base + 16 * math.sin(math.pi * u / 20))
            cr.stroke()
            n = 0
            for k in range(swags):
                for u in range(1, int(seg / 26)):
                    f = u * 26 / seg
                    xx, yy = x0 + k * seg + seg * f, base + 16 * math.sin(math.pi * f) + 3
                    c = cols[(n + int(t * 1.5)) % 4]
                    br = 0.65 + 0.35 * math.sin(t * 3 + n * 0.9)
                    cr.set_source_rgba(c[0], c[1], c[2], 0.22 * br)
                    cr.arc(xx, yy, 7, 0, math.tau)
                    cr.fill()
                    cr.set_source_rgba(c[0], c[1], c[2], 0.95 * br)
                    cr.arc(xx, yy, 3, 0, math.tau)
                    cr.fill()
                    n += 1
