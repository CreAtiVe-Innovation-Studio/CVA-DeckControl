#!/usr/bin/env python3
"""Rauchtest der Windows-Fassung auf Linux: Qt und Win32 werden durch Attrappen ersetzt, der gemeinsame Kern (simulation.py)
laeuft echt. Prueft, dass Overlay.__init__, tick, poll_windows, flush und on_draw ohne Fehler laufen, dass Schnee liegen bleibt
und dass ein Bild entsteht.   Aufruf: python3 windows/tests/test_win_stub.py [ausgabe.png]"""
import os
import sys
import types

HIER = os.path.dirname(os.path.abspath(__file__))
WIN = os.path.dirname(HIER)
ROOT = os.path.dirname(WIN)
sys.path[:0] = [WIN, ROOT]


class FesteUhr:
    t = 1000.0
    @classmethod
    def monotonic(cls): return cls.t
    @classmethod
    def perf_counter(cls): return cls.t
    @classmethod
    def time(cls): return 1.7e9 + cls.t
    @staticmethod
    def sleep(x): pass
    @staticmethod
    def strftime(*a): return "00:00:00"
    @staticmethod
    def localtime(*a): import time as _t; return _t.localtime(*a)


def modul(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


class QRect:
    def __init__(self, x=0, y=0, w=0, h=0): self._v = (x, y, w, h)
    def x(self): return self._v[0]
    def y(self): return self._v[1]
    def width(self): return self._v[2]
    def height(self): return self._v[3]
    def intersected(self, o): return self
    def isEmpty(self): return False


class Sig:
    def connect(self, f): self.f = f


class QTimer:
    def __init__(self): self.timeout = Sig(); self.iv = None
    def setTimerType(self, t): pass
    def start(self, iv): self.iv = iv
    def setInterval(self, iv): self.iv = iv


class QWidget:
    def __init__(self, *a): self._vis = False; self.updates = []
    def setAttribute(self, *a): pass
    def setGeometry(self, *a): pass
    def show(self): self._vis = True
    def hide(self): self._vis = False
    def isVisible(self): return self._vis
    def update(self, *a): self.updates.append(a)


class Geo:
    def __init__(self, x, y, w, h): self._v = (x, y, w, h)
    def x(self): return self._v[0]
    def y(self): return self._v[1]
    def width(self): return self._v[2]
    def height(self): return self._v[3]


class QScreen:
    def __init__(self, *g): self.g = Geo(*g)
    def geometry(self): return self.g


SCREENS = [QScreen(0, 0, 1280, 720), QScreen(1280, 40, 1024, 600)]


class QApplication:
    _inst = None
    def __init__(self, *a): QApplication._inst = self
    @staticmethod
    def instance(): return QApplication._inst or QApplication([])
    def screens(self): return SCREENS
    def primaryScreen(self): return SCREENS[0]
    def quit(self): pass


class _Alles:
    """Beliebige Qt-Konstante liefert eine Zahl."""
    def __getattr__(self, n): return 1


modul("PySide6")
modul("PySide6.QtCore", QRect=QRect, Qt=_Alles(), QTimer=QTimer)
modul("PySide6.QtGui", QImage=type("QImage", (), {"Format_ARGB32_Premultiplied": 1, "__init__": lambda s, *a: None}),
      QPainter=type("QPainter", (), {"CompositionMode_Source": 1}))
modul("PySide6.QtWidgets", QApplication=QApplication, QWidget=QWidget)

FENSTER = [
    dict(hwnd=101, x=100, y=200, w=600, h=350, klasse="Chrome_WidgetWin_1", titel="a", maximiert=False),
    dict(hwnd=102, x=500, y=300, w=500, h=300, klasse="Notepad", titel="b", maximiert=False),
]
modul("winapi", fenster_liste=lambda *a: [dict(w) for w in FENSTER], vollbild_monitore=lambda *a: set(),
      taskleisten=lambda: [(0, 680, 1280, 40)], fenster_nach_text=lambda t: None, zeiger=lambda: (640, 100),
      bildschirm_gesperrt=lambda: False, einzelinstanz=lambda n: True, hintergrund_setzen=lambda p: True)


class _Thread:
    def __init__(self, q): self.stop = type("E", (), {"set": lambda s: None})()
    def start(self): pass


modul("probes_win", MusikThread=_Thread, VramThread=_Thread, WetterThread=_Thread)
modul("tray_qt", TrayQt=type("TrayQt", (), {
    "__init__": lambda s, *a: None, "sync": lambda s: None, "update_icon": lambda s, *a: None, "set_status": lambda s, t: None}))

import jahreszeit_win as W  # noqa: E402
import simulation as S  # noqa: E402

W.time = FesteUhr
S.time = FesteUhr

ov = W.Overlay("winter", 1.0, 30, wetter="schnee", fake_time=(12, 0))
fehler = []
for i in range(900):   # 30 s Spielzeit bei 30 Bildern/s
    FesteUhr.t += 1 / 30
    try:
        ov._tick()
    except Exception as e:  # noqa: BLE001
        import traceback; traceback.print_exc(); fehler.append(repr(e)); break
anz = len(ov.particles)
haufen = sum(sum(p.h) for p in ov.piles.values())
print("Partikel:", anz, " Haufen-Gesamthoehe: %.1f" % haufen, " Qualitaet:", ov.qual, " Fenster mit Haufen:", len(ov.piles))
assert anz > 20, "keine Partikel"
assert haufen > 0, "kein Schnee auf Fenstern/Taskleiste gelandet"
assert any(w.updates for w in ov.windows), "flush hat nie Neuzeichnen angemeldet"
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "ausgabe", "win_stub.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
import cairo  # noqa: E402
for w in ov.windows:
    ov.on_draw(w.cr, w.mx, w.my, w.mw, w.mh, (0, 0, w.mw, w.mh))
ov.windows[0].surface.write_to_png(out)
print("Bild:", out)
if fehler:
    sys.exit(1)
print("Windows-Rauchtest OK")
