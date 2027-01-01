"""GPU-Speicher-Wachter: freier VRAM der groessten Karte (sysfs) und die Schwellen fuer Sparmodus/Pause."""
import os

VRAM_PAUSE_MIB = 1600
VRAM_RESUME_MIB = 2400
ECO_MIB = 4000          # unter so viel freiem VRAM: Sparmodus (halbe Bildrate, halb so viele Partikel)
ECO_RESUME_MIB = 5000


def vram_free_mib():
    best = None
    try:
        for d in os.listdir("/sys/class/drm"):
            base = "/sys/class/drm/%s/device/" % d
            if d.startswith("card") and "-" not in d and os.path.exists(base + "mem_info_vram_total"):
                total = int(open(base + "mem_info_vram_total").read()) / 1048576
                used = int(open(base + "mem_info_vram_used").read()) / 1048576
                if best is None or total > best[0]:
                    best = (total, total - used)
    except (OSError, ValueError):
        return None
    return best[1] if best else None
