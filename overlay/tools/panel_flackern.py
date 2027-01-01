#!/usr/bin/env python3
"""Misst, ob die GNOME-Leiste oben flackert: nimmt N Sekunden den linken Leistenbereich (ohne Uhr) mit ffmpeg x11grab
auf und meldet Bilder, deren mittlere Helligkeit stark vom Mittel abweicht (mit Uhrzeit, passend zum Overlay-Log).
Aufruf: python3 tools/panel_flackern.py [Sekunden=60]   (laeuft ohne VRAM, kein Eingriff in die Maus)"""
import os
import subprocess
import sys
import tempfile
import time

W, H, FPS = 2560, 34, 30
sek = int(sys.argv[1]) if len(sys.argv) > 1 else 60
roh = os.path.join(tempfile.gettempdir(), "panel_flackern_%d.raw" % os.getpid())
t0 = time.time()
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-framerate", str(FPS), "-video_size", "%dx%d" % (W, H),
                "-i", ":0.0+0,0", "-t", str(sek), "-f", "rawvideo", "-pix_fmt", "rgb24", roh], check=True)
fs = W * H * 3
werte = []
bilder = {}   # Index -> Rohbild der ersten Ausreisser (als PNG gespeichert, wenn PIL da ist)
with open(roh, "rb") as f:
    while True:
        b = f.read(fs)
        if len(b) < fs:
            break
        if len(werte) == 5:
            bilder["normal"] = b
        s = c = 0
        for row in range(2, H, 4):
            o = row * W * 3
            seg = b[o:o + 1000 * 3:9]
            s += sum(seg)
            c += len(seg)
        werte.append(s / c)
        if len(werte) > 10 and s / c > 100 + 20 and len(bilder) < 4:   # deutlich heller als ueblich
            bilder[len(werte) - 1] = b
os.remove(roh)
try:
    from PIL import Image
    ziel = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ausgabe")
    os.makedirs(ziel, exist_ok=True)
    for k, b in bilder.items():
        Image.frombytes("RGB", (W, H), b).save(os.path.join(ziel, "leiste_%s.png" % k))
except ImportError:
    pass
m = sum(werte) / len(werte)
ausr = [(i, v - m) for i, v in enumerate(werte) if abs(v - m) > 1.0]
print("Bilder %d, Mittel %.2f, min %.2f, max %.2f, Ausreisser: %d" % (len(werte), m, min(werte), max(werte), len(ausr)))
for i, d in ausr[:20]:
    print("  %s  Bild %d  Abweichung %+.1f" % (time.strftime("%H:%M:%S", time.localtime(t0 + i / FPS)), i, d))
