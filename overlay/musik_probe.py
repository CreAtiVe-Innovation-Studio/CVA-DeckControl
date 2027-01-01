#!/usr/bin/env python3
"""Misst die Lautstaerke des Systemtons (nur Pegelwerte, es wird nichts gespeichert) und gibt 'gesamt bass' 20x pro Sekunde aus."""
import os
import struct
import subprocess
import sys

parent = os.getppid()
RATE = 8000
CHUNK = RATE // 20

proc = subprocess.Popen(
    ["pw-record", "-P", "stream.capture.sink=true", "--rate", str(RATE), "--channels", "1",
     "--format", "s16", "-"],
    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
head = proc.stdout.read(44)
low = 0.0
while os.getppid() == parent:
    data = proc.stdout.read(CHUNK * 2)
    if len(data) < CHUNK * 2:
        break
    v = struct.unpack("<%dh" % CHUNK, data)
    total = bass = 0.0
    for s in v:
        x = s / 32768.0
        low += 0.12 * (x - low)
        total += x * x
        bass += low * low
    sys.stdout.write("%.4f %.4f\n" % ((total / CHUNK) ** 0.5, (bass / CHUNK) ** 0.5))
    sys.stdout.flush()
proc.terminate()
