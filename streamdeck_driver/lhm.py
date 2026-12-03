"""Optionale Sensor-Quelle: LibreHardwareMonitor (LHM), nur fuer Windows gedacht.

Unter Windows gibt es keinen herstellerneutralen Weg an Temperaturen, Leistungs-
aufnahme, Luefterdrehzahl und Takt (siehe hw_monitor.py). LibreHardwareMonitor
bringt dafuer einen Kernel-Treiber mit und kann seine Werte als JSON ueber einen
kleinen Webserver bereitstellen. Dieses Modul liest diesen JSON-Baum, ist
komplett OPTIONAL (ohne laufendes LHM bleiben alle Werte None, die Kacheln zeigen
"--") und braucht keine Konfiguration, wenn LHM auf dem Standardport laeuft.

Einrichtung (einmalig): LibreHardwareMonitor starten, im Menue
"Options -> Remote Web Server -> Run" aktivieren (Standardport 8085). Fuer den
Autostart "Run On Windows Startup" und "Start Minimized" einschalten.

Optionale Konfiguration: config/hardware.yaml (Vorlage: hardware.example.yaml).
"""
from __future__ import annotations

import json
import logging
import re
import sys
import threading
import time
from urllib.request import urlopen

logger = logging.getLogger("streamdeck_driver.lhm")

DEFAULT_URL = "http://localhost:8085/data.json"
CACHE_TTL_S = 2.0
RETRY_AFTER_FAIL_S = 10.0  # ohne LHM nicht alle 3 s einen Verbindungsversuch machen

# Metrik -> (Sensorgruppe in LHM, Hardware-Art, Namens-Muster in Reihenfolge der Bevorzugung)
METRICS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "cpu_temp": ("Temperatures", "cpu", ("CPU Package", "Core (Tctl/Tdie)", "CPU (Tctl/Tdie)", "Tdie", "Tctl", "Core Max", "CPU")),
    "cpu_power": ("Powers", "cpu", ("CPU Package", "Package", "CPU")),
    "cpu_clock": ("Clocks", "cpu", ("CPU Core #1", "Core #1", "Cores (Average)", "Core")),
    "gpu_temp": ("Temperatures", "gpu", ("GPU Core", "GPU Temperature", "GPU")),
    "gpu_hotspot": ("Temperatures", "gpu", ("GPU Hot Spot", "Hot Spot", "GPU Memory Junction")),
    "gpu_power": ("Powers", "gpu", ("GPU Package", "GPU Power", "GPU Core", "Package")),
    "gpu_clock": ("Clocks", "gpu", ("GPU Core",)),
    "gpu_fan": ("Fans", "gpu", ("GPU Fan", "Fan")),
    "cpu_fan": ("Fans", "board", ("CPU Fan", "Fan #1")),
    "mobo_temp": ("Temperatures", "board", ("Motherboard", "System", "CPU")),
}
UNITS = {"cpu_temp": "°C", "gpu_temp": "°C", "gpu_hotspot": "°C", "mobo_temp": "°C",
         "cpu_power": "W", "gpu_power": "W", "cpu_clock": "MHz", "gpu_clock": "MHz",
         "gpu_fan": "rpm", "cpu_fan": "rpm"}

_CPU_NAME = re.compile(r"intel|ryzen|core\s*i\d|xeon|threadripper|epyc|athlon|pentium|celeron", re.I)
_GPU_NAME = re.compile(r"radeon|geforce|\brtx\b|\bgtx\b|quadro|\barc\b|nvidia|gpu", re.I)
_GROUPS = {"Temperatures", "Powers", "Clocks", "Fans", "Loads", "Voltages", "Data", "Throughput", "Controls", "Levels", "Factors"}

_lock = threading.Lock()
_cache: dict = {"t": 0.0, "values": {}, "failed_at": None}
_settings: dict | None = None


def _load_settings() -> dict:
    global _settings
    if _settings is None:
        _settings = {"enabled": "auto", "url": DEFAULT_URL, "overrides": {}}
        try:
            import yaml
            from .paths import app_root
            path = app_root() / "config" / "hardware.yaml"
            if path.exists():
                data = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("librehardwaremonitor", {}) or {}
                _settings["enabled"] = data.get("enabled", "auto")
                _settings["url"] = data.get("url", DEFAULT_URL)
                _settings["overrides"] = data.get("sensors", {}) or {}
        except Exception as exc:  # kaputte Config darf den Treiber nie stoppen
            logger.warning("config/hardware.yaml nicht lesbar (%s) - Standardwerte", exc)
    return _settings


def is_enabled() -> bool:
    """'auto' = nur unter Windows, true/false erzwingt es (z. B. LHM per Netzwerk von einem anderen PC)."""
    flag = _load_settings()["enabled"]
    if isinstance(flag, bool):
        return flag
    return sys.platform == "win32"


def _hardware_kind(node: dict) -> str | None:
    """Art eines Hardware-Knotens (cpu/gpu/board) aus Icon-Name, sonst aus dem Namen."""
    icon = str(node.get("ImageURL", "")).lower()
    name = str(node.get("Text", ""))
    if "cpu" in icon or _CPU_NAME.search(name) and "radeon" not in name.lower():
        return "cpu"
    if any(k in icon for k in ("nvidia", "ati", "amd", "gpu", "intel_arc")) or _GPU_NAME.search(name):
        return "gpu"
    if "mainboard" in icon or "mainboard" in name.lower() or "motherboard" in name.lower():
        return "board"
    return None


def _parse_value(raw) -> float | None:
    try:
        return float(str(raw).split()[0].replace(",", "."))
    except (ValueError, IndexError):
        return None


def collect(tree: dict) -> list[dict]:
    """Alle Sensoren als flache Liste: {kind, group, name, path, value}."""
    out: list[dict] = []

    def walk(node, kind, group, path):
        if not isinstance(node, dict):
            return
        text = node.get("Text", "")
        here = f"{path}/{text}" if text else path
        children = node.get("Children") or []
        if kind is None and children:
            kind = _hardware_kind(node)
        if text in _GROUPS and children:
            group = text
        if not children and group and node.get("Value") not in (None, "", "-"):
            value = _parse_value(node.get("Value"))
            if value is not None:
                out.append({"kind": kind, "group": group, "name": text, "path": here, "value": value})
        for child in children:
            walk(child, kind, group, here)

    walk(tree, None, None, "")
    return out


def pick(sensors: list[dict], metric: str, override: str | None = None) -> float | None:
    """Beste Uebereinstimmung fuer eine Metrik. override = Regex auf den Sensor-Pfad (hardware.yaml)."""
    group, kind, names = METRICS[metric]
    if override:
        rx = re.compile(override, re.I)
        hits = [s for s in sensors if rx.search(s["path"])]
        return hits[0]["value"] if hits else None
    pool = [s for s in sensors if s["group"] == group and s["kind"] == kind]
    for wanted in names:
        for s in pool:
            if s["name"].lower() == wanted.lower():
                return s["value"]
    for wanted in names:
        for s in pool:
            if wanted.lower() in s["name"].lower():
                return s["value"]
    return None


def read() -> dict[str, float | None]:
    """Alle LHM-Metriken (gecacht). Leeres Dict, wenn LHM aus/nicht erreichbar ist."""
    if not is_enabled():
        return {}
    now = time.monotonic()
    with _lock:
        failed = _cache["failed_at"]
        if failed is not None and now - failed < RETRY_AFTER_FAIL_S:
            return _cache["values"]
        if now - _cache["t"] < CACHE_TTL_S and _cache["values"]:
            return _cache["values"]
    cfg = _load_settings()
    try:
        with urlopen(cfg["url"], timeout=2) as resp:
            tree = json.loads(resp.read().decode("utf-8"))
        sensors = collect(tree)
        values = {m: pick(sensors, m, cfg["overrides"].get(m)) for m in METRICS}
        with _lock:
            _cache.update(t=now, values=values, failed_at=None)
        return values
    except (OSError, ValueError) as exc:
        logger.debug("LibreHardwareMonitor nicht erreichbar: %s", exc)
        with _lock:
            _cache.update(values={}, failed_at=now)
        return {}


def value(metric: str) -> float | None:
    return read().get(metric)


def reset_for_tests() -> None:
    global _settings
    _settings = None
    _cache.update(t=0.0, values={}, failed_at=None)


if __name__ == "__main__":  # Diagnose: python -m streamdeck_driver.lhm
    logging.basicConfig(level=logging.DEBUG)
    cfg = _load_settings()
    print(f"LHM aktiv: {is_enabled()}  URL: {cfg['url']}")
    try:
        with urlopen(cfg["url"], timeout=3) as resp:
            tree = json.loads(resp.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        sys.exit(f"LibreHardwareMonitor nicht erreichbar: {exc}\nStarten und unter Options -> Remote Web Server -> Run aktivieren.")
    sensors = collect(tree)
    print(f"{len(sensors)} Sensoren gefunden. Erkannte Metriken:")
    for metric in METRICS:
        print(f"  {metric:12s} {pick(sensors, metric, cfg['overrides'].get(metric))}")
    print("\nAlle Sensoren (fuer 'sensors:'-Overrides):")
    for s in sensors:
        print(f"  [{s['kind']}/{s['group']}] {s['path']} = {s['value']}")
