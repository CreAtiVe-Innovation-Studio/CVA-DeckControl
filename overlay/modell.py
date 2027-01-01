"""Datenmodell des Overlays: Partikel, Regentropfen, Schneehaufen (Pile), Fensterdaten."""
from konstanten import BUCKET, EDGE_INSET


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "size", "rot", "vrot", "phase", "freq",
                 "color", "tvy", "sway", "nl", "skipx", "yl", "ylast", "mass", "aufw", "z")


class Drop:
    __slots__ = ("x", "y", "vx", "vy", "a")


class Pile:
    def __init__(self, width, cap):
        self.cap = cap
        self.resize(width)

    def resize(self, width):
        n = max(0, (width - 2 * EDGE_INSET) // BUCKET)
        old = getattr(self, "h", [])
        oldc = getattr(self, "c", [])
        self.h = (old + [0.0] * n)[:n]
        self.c = (oldc + [None] * n)[:n]

    def add(self, i, amt, color):
        h = self.h
        n = len(h)
        if not 0 <= i < n:
            return False
        if h[i] >= self.cap:
            for d in (-1, 1, -2, 2, -3, 3):
                j = i + d
                if 0 <= j < n and h[j] < self.cap - 1:
                    i = j
                    break
            else:
                return False
        h[i] += amt
        self.c[i] = color
        for d, f in ((-1, 0.35), (1, 0.35), (-2, 0.12), (2, 0.12)):
            j = i + d
            if 0 <= j < n:
                h[j] = min(self.cap, h[j] + amt * f)
                if self.c[j] is None:
                    self.c[j] = color
        h[i] = min(h[i], self.cap)
        lo, hi = max(0, i - 6), min(n - 1, i + 6)
        for j in range(lo, hi):
            diff = h[j] - h[j + 1]
            if abs(diff) > 2.2:
                m = (abs(diff) - 2.2) * 0.4
                if diff > 0:
                    h[j] -= m
                    h[j + 1] += m
                else:
                    h[j] += m
                    h[j + 1] -= m
        return True


class WinInfo:
    __slots__ = ("xid", "x", "y", "w", "h", "idx")
