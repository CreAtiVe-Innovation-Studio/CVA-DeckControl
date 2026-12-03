"""Einstiegspunkt: `python -m streamdeck_driver [run|check|diagnose|gui|version]` (Standard: run)."""
from __future__ import annotations

import sys

USAGE = """CVA-DeckControl
  run        Treiber starten (Standard)
  check      profiles.yaml prüfen
  diagnose   Geräte, Rechte, Konfiguration und Helfer prüfen (für Fehlerberichte)
  gui        Einstellungsseite im Browser öffnen
  version    Versionsnummer"""


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    cmd = args[0] if args else "run"
    if cmd == "run":
        from .daemon import main as run
        return run() or 0
    if cmd == "check":
        from .config_check import main as check
        return check(args[1:])
    if cmd == "diagnose":
        from .diagnose import run as diagnose
        return diagnose()
    if cmd == "gui":
        from gui import server
        sys.argv = ["gui-server", *args[1:]]
        return server.main() or 0
    if cmd == "version":
        from . import __version__
        print(__version__)
        return 0
    print(USAGE)
    return 0 if cmd in ("-h", "--help", "help") else 2


if __name__ == "__main__":
    sys.exit(main())
