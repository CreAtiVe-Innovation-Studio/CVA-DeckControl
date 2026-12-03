"""`python -m streamdeck_driver diagnose`: sammelt alles, was bei Problemen gebraucht wird.

Gedacht fuer Fehlerberichte (Ausgabe einfach in ein GitHub-Issue kopieren) und fuer
die erste Einrichtung: zeigt, ob Geraete gefunden werden, ob die Rechte stimmen,
ob die Konfiguration in Ordnung ist und welche optionalen Helfer fehlen.
Enthaelt keine Passwoerter oder Tokens."""
from __future__ import annotations

import platform
import shutil
import sys
from pathlib import Path

from . import __version__, config_check
from .paths import app_root

DEVICES = {(0x0FD9, 0x0063): "Elgato Stream Deck Mini", (0x0100, 0x1000): "Streamplify DECK ONE"}
OK, WARN, BAD = "[ OK ]", "[ ?? ]", "[FAIL]"


def _line(mark: str, text: str, hint: str = "") -> None:
    print(f"{mark} {text}" + (f"\n       → {hint}" if hint else ""))


def _usb_devices() -> list[tuple[int, int]]:
    try:
        import usb.core
    except ImportError:
        return []
    try:
        return [(d.idVendor, d.idProduct) for d in usb.core.find(find_all=True)]
    except Exception:
        return []


def run() -> int:
    problems = 0
    print(f"CVA-DeckControl {__version__}  ·  Python {platform.python_version()}  ·  {platform.platform()}\n")

    print("Geräte")
    found = _usb_devices()
    for (vid, pid), name in DEVICES.items():
        if (vid, pid) in found:
            _line(OK, f"{name} gefunden ({vid:04X}:{pid:04X})")
        else:
            problems += 1
            _line(BAD, f"{name} nicht gefunden ({vid:04X}:{pid:04X})", "Kabel/Hub prüfen; unter Linux fehlen sonst die udev-Regeln (install.sh)")
    if not found:
        _line(WARN, "USB-Liste leer", "pyusb/libusb fehlt oder keine Rechte")

    print("\nBibliotheken")
    for mod, why in (("usb.core", "USB (DECK ONE)"), ("hid", "HID (Elgato Mini)"), ("PIL", "Bilder"), ("psutil", "Systemwerte"), ("yaml", "Konfiguration")):
        try:
            __import__(mod)
            _line(OK, f"{mod} ({why})")
        except ImportError:
            problems += 1
            _line(BAD, f"{mod} fehlt ({why})", "pip install -r requirements.txt")

    print("\nKonfiguration")
    cfg_path = app_root() / "config" / "profiles.yaml"
    if not cfg_path.exists():
        problems += 1
        _line(BAD, f"{cfg_path} fehlt", "cp config/profiles.example.yaml config/profiles.yaml")
    else:
        import yaml
        try:
            issues = config_check.validate(yaml.safe_load(cfg_path.read_text(encoding="utf-8-sig")))
            errors = [i for i in issues if i["level"] == "error"]
            problems += bool(errors)
            _line(BAD if errors else OK, f"{cfg_path.name}: {len(errors)} Fehler, {len(issues) - len(errors)} Hinweise",
                  "python -m streamdeck_driver check" if issues else "")
        except Exception as exc:
            problems += 1
            _line(BAD, f"{cfg_path.name} nicht lesbar: {exc}")
    for name in ("location.yaml", "ha_secrets.yaml", "hardware.yaml"):
        _line(OK if (app_root() / "config" / name).exists() else WARN, f"config/{name}" + ("" if (app_root() / 'config' / name).exists() else " (optional, nicht vorhanden)"))

    print("\nSystem")
    if sys.platform.startswith("linux"):
        rules = sorted({p for pat in ("*stream*", "*deck*") for p in Path("/etc/udev/rules.d").glob(pat)})
        _line(OK if rules else WARN, "udev-Regeln" + (": " + ", ".join(p.name for p in rules) if rules else " nicht gefunden"), "" if rules else "install.sh ausführen (USB-Rechte ohne root)")
        for tool, why in (("xdotool", "Tastenkombinationen unter X11"), ("ydotool", "Tastenkombinationen unter Wayland"), ("wpctl", "App-Lautstärke"), ("systemctl", "Dienst")):
            _line(OK if shutil.which(tool) else WARN, f"{tool} ({why})" + ("" if shutil.which(tool) else " fehlt"))
    elif sys.platform == "win32":
        from . import lhm
        _line(OK if lhm.read() else WARN, "LibreHardwareMonitor (Temperaturen)", "" if lhm.read() else "optional: LHM starten, Options → Remote Web Server → Run")
    log = app_root() / "logs" / "daemon.log"
    print(f"\nLog: {log} {'(vorhanden)' if log.exists() else '(noch nicht angelegt)'}")
    print("\n" + ("Alles in Ordnung." if not problems else f"{problems} Problem(e) gefunden – siehe [FAIL] oben."))
    return 1 if problems else 0
