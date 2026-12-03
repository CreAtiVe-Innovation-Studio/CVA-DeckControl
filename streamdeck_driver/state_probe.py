"""Zustandsanzeige fuer Tasten: ein Pruefbefehl sagt, ob etwas gerade AN ist.

In der Taste:

    indicator:
      check: "grep -q '^overlay' ~/.config/jahreszeit/einstellungen.conf"   # Exit-Code 0 = AN
      interval_s: 5          # optional, wie oft neu geprueft wird (Standard 5)

Die Taste bekommt dann einen gruenen Punkt (an) bzw. einen grauen Ring (aus). Geprueft wird im Hintergrund
mit Zeitlimit und Zwischenspeicher - das Zeichnen der Tasten wartet nie auf den Befehl.
"""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time

logger = logging.getLogger("streamdeck_driver.state_probe")

TIMEOUT_S = 3.0
DEFAULT_INTERVAL_S = 5.0

_lock = threading.Lock()
_results: dict[str, tuple[float, bool | None]] = {}
_running: set[str] = set()


def _run(command: str) -> bool | None:
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        return subprocess.run(command, shell=True, timeout=TIMEOUT_S, capture_output=True, **kwargs).returncode == 0
    except (subprocess.SubprocessError, OSError) as exc:
        logger.debug("Zustandspruefung '%s' fehlgeschlagen: %s", command, exc)
        return None


def _refresh(command: str) -> None:
    result = _run(command)
    with _lock:
        _results[command] = (time.monotonic(), result)
        _running.discard(command)


def state(indicator: dict | None) -> bool | None:
    """True = an, False = aus, None = (noch) unbekannt. Blockiert nie."""
    if not isinstance(indicator, dict) or not indicator.get("check"):
        return None
    command = str(indicator["check"])
    interval = float(indicator.get("interval_s", DEFAULT_INTERVAL_S))
    with _lock:
        cached = _results.get(command)
        stale = cached is None or time.monotonic() - cached[0] >= interval
        start = stale and command not in _running
        if start:
            _running.add(command)
    if start:
        threading.Thread(target=_refresh, args=(command,), daemon=True, name="state-probe").start()
    return cached[1] if cached else None


def has_indicator(key: dict | None) -> bool:
    return bool(key and isinstance(key.get("indicator"), dict) and key["indicator"].get("check"))


def reset_for_tests() -> None:
    with _lock:
        _results.clear()
        _running.clear()
