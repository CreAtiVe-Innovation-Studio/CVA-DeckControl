"""Hintergrund-Threads fuer das Windows-Overlay: Wetter, Musikpegel, freier GPU-Speicher.
Alle Threads legen Ergebnisse als (art, daten) in eine Queue, die der Hauptthread im Tick leert."""
import csv
import io
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


class Probe(threading.Thread):
    def __init__(self, q):
        super().__init__(daemon=True)
        self.q = q
        self.stop = threading.Event()


class WetterThread(Probe):
    def run(self):
        from wetter_probe import fetch
        wait = 0.0
        while not self.stop.is_set():
            if wait <= 0:
                try:
                    self.q.put(("wetter", fetch()))
                    wait = 600
                except Exception:
                    wait = 60
            time.sleep(2)
            wait -= 2


class MusikThread(Probe):
    """Pegel des Systemtons per WASAPI-Loopback (Paket 'soundcard'); es wird nichts gespeichert."""

    def run(self):
        try:
            import numpy as np
            import soundcard as sc
        except ImportError:
            print("Musik-Reaktion aus: Pakete 'soundcard' und 'numpy' fehlen", flush=True)
            return
        rate = 48000
        n = rate // 20
        low = 0.0
        while not self.stop.is_set():
            try:
                mic = sc.get_microphone(str(sc.default_speaker().name), include_loopback=True)
                with mic.recorder(samplerate=rate, channels=1, blocksize=n) as rec:
                    while not self.stop.is_set():
                        data = rec.record(numframes=n)[:, 0]
                        v = data[: n // 6 * 6].reshape(-1, 6).mean(axis=1)  # ~8 kHz wie unter Linux
                        total = bass = 0.0
                        for x in v.tolist():
                            low += 0.12 * (x - low)
                            total += x * x
                            bass += low * low
                        m = max(1, len(v))
                        self.q.put(("musik", ((total / m) ** 0.5, (bass / m) ** 0.5)))
            except Exception:
                time.sleep(5)


def _vram_total_mib():
    """Gesamter Grafikspeicher in MiB: nvidia-smi, sonst Registry (qwMemorySize)."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW).stdout
        vals = [float(v) for v in out.split() if v.strip().replace(".", "").isdigit()]
        if vals:
            return max(vals)
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    try:
        import winreg
        best = 0
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
            for i in range(32):
                try:
                    with winreg.OpenKey(k, "%04d" % i) as sub:
                        v, _ = winreg.QueryValueEx(sub, "HardwareInformation.qwMemorySize")
                        if isinstance(v, bytes):
                            v = int.from_bytes(v, "little")
                        best = max(best, int(v))
                except OSError:
                    continue
        return best / 1048576 if best else None
    except OSError:
        return None


def _vram_used_mib():
    """Belegter dedizierter Grafikspeicher ueber den Windows-Leistungsindikator (alle Hersteller)."""
    # typeperf schreibt in der OEM-Codepage (cp850), nicht in cp1252; errors=replace verhindert Abbrueche.
    out = subprocess.run(["typeperf", r"\GPU Adapter Memory(*)\Dedicated Usage", "-sc", "1"],
                         capture_output=True, text=True, encoding="cp850", errors="replace",
                         timeout=15, creationflags=NO_WINDOW).stdout
    # Ausgabe beginnt evtl. mit Leerzeile; Kopf- und Hinweiszeilen ueberspringen, Datenzeile suchen.
    for row in csv.reader(io.StringIO(out)):
        used = []
        for v in row[1:]:
            try:
                used.append(float(v))
            except ValueError:
                pass
        if used:
            return max(used) / 1048576
    return None


class VramThread(Probe):
    def run(self):
        total = _vram_total_mib()
        if not total:
            print("VRAM-Schutz aus: Gesamtspeicher nicht ermittelbar", flush=True)
            return
        while not self.stop.is_set():
            try:
                used = _vram_used_mib()
                if used is not None:
                    self.q.put(("vram", (max(0.0, total - used), total)))
            except (OSError, subprocess.SubprocessError):
                pass
            time.sleep(8)
