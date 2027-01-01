#!/usr/bin/env python3
"""Meldet alle 2 Sekunden das Rechteck des Docks (x y w h) per AT-SPI, sonst 'none'."""
import os
import sys
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi

bottoms = [int(v) for v in sys.argv[1].split(",")]
parent = os.getppid()


def find_dock():
    desktop = Atspi.get_desktop(0)
    best = None
    for i in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(i)
        if app.get_name() != "gnome-shell":
            continue
        stack = [(app, 0)]
        while stack:
            obj, depth = stack.pop()
            comp = obj.get_component_iface()
            if comp is not None and obj.get_role_name() == "panel":
                e = comp.get_extents(Atspi.CoordType.SCREEN)
                if (any(abs(e.y + e.height - b) <= 2 for b in bottoms)
                        and 40 <= e.height <= 140 and e.width > 150):
                    if best is None or e.width < best[2]:
                        best = (e.x, e.y, e.width, e.height)
            if depth < 7:
                for j in range(min(obj.get_child_count(), 60)):
                    stack.append((obj.get_child_at_index(j), depth + 1))
    return best


while os.getppid() == parent:
    try:
        r = find_dock()
    except Exception:
        r = None
    print("none" if r is None else "%d %d %d %d" % r, flush=True)
    time.sleep(2.0)
