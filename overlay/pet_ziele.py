#!/usr/bin/env python3
"""Zielsuche fuer das Desktop-Pet per AT-SPI (laeuft als eigener kurzer Prozess, damit das Pet nie haengt).
  pet_ziele.py dock <unterkante,unterkante,...>   -> {"dock": [x, y, b, h], "icons": [mitte_x, ...]}   (Dock-Symbole zum Daraufhuepfen)
  pet_ziele.py ui                                  -> {"fenster": [x, y, b, h], "elemente": [[x, y, b, h, rolle], ...]}
                                                      (Buttons, Eingabefelder, Werkzeugleisten des gerade aktiven Fensters)
Es werden nur Lage und Rolle gelesen, nie Texte oder Inhalte."""
import json
import sys
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi  # noqa: E402

EIGENE = {"gnome-shell", "desktop-pet.py", "jahreszeit.py", "conky", "taskbar.py", "Desktop-pet.py", "Jahreszeit.py"}
ROLLEN = {"push button", "toggle button", "text", "entry", "password text", "tool bar", "page tab list", "combo box",
          "menu bar", "slider", "check box", "spin button", "search box"}


def _extents(obj):
    comp = obj.get_component_iface()
    if comp is None:
        return None
    e = comp.get_extents(Atspi.CoordType.SCREEN)
    return e.x, e.y, e.width, e.height


def dock(unterkanten):
    desktop = Atspi.get_desktop(0)
    for i in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(i)
        if app.get_name() != "gnome-shell":
            continue
        stack = [(app, 0)]
        best = None
        while stack:
            obj, tiefe = stack.pop()
            if obj.get_role_name() == "panel":
                e = _extents(obj)
                if e and any(abs(e[1] + e[3] - b) <= 2 for b in unterkanten) and 40 <= e[3] <= 140 and e[2] > 150:
                    if best is None or e[2] < best[1][2]:
                        best = (obj, e)
            if tiefe < 7:
                for j in range(min(obj.get_child_count(), 60)):
                    stack.append((obj.get_child_at_index(j), tiefe + 1))
        if best is None:
            return {}
        obj, d = best
        icons = set()
        st = [(obj, 0)]
        while st:
            o, tiefe = st.pop()
            e = _extents(o)
            if tiefe > 0 and e and 52 <= e[2] <= 80 and 60 <= e[3] <= 90 and abs(e[1] - d[1]) <= 4 and d[0] - 4 <= e[0] <= d[0] + d[2]:
                icons.add(e[0] + e[2] // 2)
            if tiefe < 5:
                for j in range(min(o.get_child_count(), 40)):
                    st.append((o.get_child_at_index(j), tiefe + 1))
        return {"dock": list(d), "icons": sorted(icons)}
    return {}


def _aktiv(frame):
    try:
        return frame.get_state_set().contains(Atspi.StateType.ACTIVE)
    except Exception:  # noqa: BLE001
        return False


def ui(nur_app=None):
    """nur_app: Testhilfe - dann zaehlt das erste Fenster dieser Anwendung statt des aktiven."""
    t0 = time.time()
    desktop = Atspi.get_desktop(0)
    for i in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(i)
        if app.get_name() in EIGENE or (nur_app and app.get_name() != nur_app):
            continue
        for j in range(min(app.get_child_count(), 30)):
            frame = app.get_child_at_index(j)
            if not nur_app and not _aktiv(frame):
                continue
            fe = _extents(frame)
            if not fe or fe[2] < 200:
                continue
            res = []
            queue = [(frame, 0)]
            n = 0
            while queue and n < 1800 and time.time() - t0 < 2.2 and len(res) < 80:
                obj, tiefe = queue.pop(0)
                n += 1
                try:
                    rolle = obj.get_role_name()
                    if rolle in ROLLEN and obj.get_state_set().contains(Atspi.StateType.SHOWING):
                        e = _extents(obj)
                        if e and 40 <= e[2] <= 900 and 16 <= e[3] <= 110 and e[0] >= 0 and e[1] >= 0:
                            res.append([e[0], e[1], e[2], e[3], rolle])
                    if tiefe < 11:
                        for k in range(min(obj.get_child_count(), 80)):
                            queue.append((obj.get_child_at_index(k), tiefe + 1))
                except Exception:  # noqa: BLE001
                    continue
            return {"fenster": list(fe), "elemente": res, "app": app.get_name()}
    return {}


if __name__ == "__main__":
    art = sys.argv[1] if len(sys.argv) > 1 else "ui"
    try:
        if art == "dock":
            r = dock([int(v) for v in (sys.argv[2] if len(sys.argv) > 2 else "").split(",") if v])
        else:
            r = ui(sys.argv[2] if len(sys.argv) > 2 else None)
    except Exception as e:  # noqa: BLE001
        r = {"fehler": type(e).__name__}
    print(json.dumps(r))
