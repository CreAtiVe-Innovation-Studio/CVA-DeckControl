"""Ermittelt die Top-Prozesse fuer CPU/RAM/GPU-Auslastung und zeigt sie in
einem kleinen Popup an (siehe platform_backend.show_message_popup) -
ausgeloest durch Druecken der jeweiligen Prozent-Taste auf der DECK-ONE
'system'-Seite."""
from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import threading
import time

import psutil

from . import platform_backend

logger = logging.getLogger("streamdeck_driver.process_monitor")

MIN_PERCENT = 5.0
TOP_N = 5
CPU_SAMPLE_DELAY_S = 0.6


def top_processes_by_cpu(n: int = TOP_N, min_percent: float = MIN_PERCENT) -> list[tuple[str, float]]:
    procs = list(psutil.process_iter(["name"]))
    for p in procs:
        try:
            p.cpu_percent(None)  # erster Aufruf primt die Messung (siehe psutil-Doku)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    time.sleep(CPU_SAMPLE_DELAY_S)
    results = []
    for p in procs:
        try:
            pct = p.cpu_percent(None)
            if pct >= min_percent:
                results.append((p.info["name"] or f"pid{p.pid}", pct))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    results.sort(key=lambda x: x[1], reverse=True)
    return results[:n]


def top_processes_by_ram(n: int = TOP_N, min_percent: float = MIN_PERCENT) -> list[tuple[str, float]]:
    results = []
    for p in psutil.process_iter(["name"]):
        try:
            pct = p.memory_percent()
            if pct >= min_percent:
                results.append((p.info["name"] or f"pid{p.pid}", pct))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    results.sort(key=lambda x: x[1], reverse=True)
    return results[:n]


def top_processes_by_gpu(n: int = TOP_N, min_percent: float = MIN_PERCENT) -> list[tuple[str, float]]:
    """Nutzt rocm-smi --showpids --json (VRAM pro Prozess) als GPU-Auslastungs-
    Proxy, da CU-Auslastung pro Prozess auf dieser Hardware/diesem ROCm-Stand
    zuverlaessig 'unknown' liefert. Reales Ausgabeformat (verifiziert 2026-08-21,
    weicht von der rocm-smi-Doku ab): {"system": {"PID<pid>": "<name>, <n_gpus>,
    <vram_bytes>, <?>, <cu_occupancy>"}} - also ein flacher String pro PID, KEIN
    verschachteltes Objekt mit benannten Feldern."""
    try:
        proc = subprocess.run(
            ["rocm-smi", "--showpids", "--json"], capture_output=True, text=True, timeout=5,
        )
        data = json.loads(proc.stdout)
    except (subprocess.SubprocessError, FileNotFoundError, json.JSONDecodeError) as exc:
        logger.warning("GPU-Prozessliste nicht lesbar: %s", exc)
        return []

    total_vram = None
    try:
        stats = subprocess.run(
            ["rocm-smi", "--showmeminfo", "vram", "--json"], capture_output=True, text=True, timeout=5,
        )
        vram_data = json.loads(stats.stdout)
        card = next(iter(vram_data.values()))
        total_vram = float(card.get("VRAM Total Memory (B)", 0)) or None
    except Exception:
        pass

    entries = data.get("system", {}) if isinstance(data, dict) else {}
    results = []
    for pid_key, raw in entries.items():
        if not pid_key.startswith("PID") or not isinstance(raw, str):
            continue
        parts = [p.strip() for p in raw.split(",")]
        if len(parts) < 3:
            continue
        name = parts[0]
        try:
            vram_bytes = float(parts[2])
        except ValueError:
            continue
        pct = (vram_bytes / total_vram * 100) if total_vram else None
        results.append((name, pct if pct is not None else vram_bytes))

    if total_vram:
        results = [(n_, p) for n_, p in results if p >= min_percent]
    results.sort(key=lambda x: x[1], reverse=True)
    return results[:n]


# -- Live-Rangliste fuer die 'top_process'-Tasten (DECK ONE 'system'-Seite) -----
#
# Anders als top_processes_by_cpu() (blockierend, Einmalmessung fuer das Popup)
# misst das hier OHNE Wartezeit: die psutil-Process-Objekte bleiben zwischen
# den Aufrufen erhalten, cpu_percent(None) liefert dann die Last seit dem
# letzten Aufruf (= seit dem letzten 3s-Refresh). Es wird nach Programmname
# zusammengefasst (Chrome/Firefox bestehen aus vielen Prozessen) und die
# CPU-Last durch die Kernzahl geteilt, damit sie wie im Task-Manager (0-100 %
# der ganzen CPU) und wie die CPU-Kachel zu lesen ist.

LIVE_CACHE_TTL_S = 2.0
_live_lock = threading.Lock()
_live_procs: dict[int, "psutil.Process"] = {}
_live_cache: dict[str, tuple[float, list[tuple[str, float]]]] = {}


def pretty_process_name(name: str) -> str:
    """'chrome.exe' -> 'chrome'."""
    return name[:-4] if name.lower().endswith(".exe") else name


def _live_cpu() -> list[tuple[str, float]]:
    ncpu = psutil.cpu_count(logical=True) or 1
    first_run = not _live_procs
    seen: set[int] = set()
    totals: dict[str, float] = {}
    for p in psutil.process_iter(["pid", "name"]):
        pid = p.info["pid"]
        if pid == 0:  # 'System Idle Process' - ist der Leerlauf, kein Programm
            continue
        seen.add(pid)
        proc = _live_procs.get(pid)
        if proc is None:
            _live_procs[pid] = p
            try:
                p.cpu_percent(None)  # primt die Messung fuer den naechsten Aufruf
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            continue
        try:
            pct = proc.cpu_percent(None) / ncpu
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        name = pretty_process_name(p.info["name"] or f"pid{pid}")
        totals[name] = totals.get(name, 0.0) + pct
    for pid in set(_live_procs) - seen:
        _live_procs.pop(pid, None)
    if first_run:
        return []
    return sorted(totals.items(), key=lambda x: x[1], reverse=True)


def _live_ram() -> list[tuple[str, float]]:
    totals: dict[str, float] = {}
    for p in psutil.process_iter(["pid", "name"]):
        if p.info["pid"] == 0:
            continue
        try:
            pct = p.memory_percent()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        name = pretty_process_name(p.info["name"] or f"pid{p.info['pid']}")
        totals[name] = totals.get(name, 0.0) + pct
    return sorted(totals.items(), key=lambda x: x[1], reverse=True)


def top_programs(metric: str = "cpu", n: int = 3) -> list[tuple[str, float]]:
    """Die n Programme mit der hoechsten Last/Nutzung (Name, Prozent), nach
    Programmname zusammengefasst. metric: 'cpu' oder 'ram'. Ergebnis wird
    LIVE_CACHE_TTL_S lang gecacht, damit drei Tasten (Rang 1-3) in einem
    Render-Durchgang nur EINE Messung ausloesen. Beim allerersten CPU-Aufruf
    gibt es noch keinen Vergleichswert: dann wird kurz gewartet und neu gemessen."""
    with _live_lock:
        now = time.monotonic()
        cached = _live_cache.get(metric)
        if cached is not None and now - cached[0] < LIVE_CACHE_TTL_S:
            return cached[1][:n]
        try:
            if metric == "ram":
                result = _live_ram()
            else:
                result = _live_cpu()
                if not result and not cached:
                    time.sleep(CPU_SAMPLE_DELAY_S)  # erster Aufruf: Messung primen, dann echten Wert holen
                    result = _live_cpu()
        except Exception:
            logger.exception("Live-Prozessliste (%s) fehlgeschlagen", metric)
            result = cached[1] if cached else []
        _live_cache[metric] = (time.monotonic(), result)
        return result[:n]


# -- GPU-Last pro Programm (fuer 'top_process' mit metric gpu / cpu_gpu) ------------------------
#
# Windows: Pro-Prozess-3D-Last aus den Performance-Countern '\\GPU Engine(*engtype_3D)' (Instanzname enthaelt die
# PID) - herstellerunabhaengig. Linux/AMD: rocm-smi liefert keine Last pro Prozess, deshalb der VRAM-Anteil
# als Naeherung; die Kachel traegt dann die Kennzeichnung "VRAM" statt "GPU", damit nichts Falsches suggeriert wird.
# Die Messung dauert (PowerShell ~3 s), deshalb laeuft sie in einem Hintergrund-Thread; die Kacheln lesen nur
# den Zwischenspeicher.

GPU_REFRESH_S = 4.0
_gpu_lock = threading.Lock()
_gpu_result: list[tuple[str, float]] = []
_gpu_thread_started = False


def gpu_tag() -> str:
    return "GPU" if sys.platform == "win32" else "VRAM"


def _gpu_by_program_windows() -> list[tuple[str, float]]:
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-Counter '\\GPU Engine(*engtype_3D)\\Utilization Percentage' -ErrorAction SilentlyContinue).CounterSamples | "
         "ForEach-Object { $_.InstanceName + '|' + $_.CookedValue }"],
        capture_output=True, text=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    per_pid: dict[int, float] = {}
    for line in proc.stdout.splitlines():
        m = re.match(r"pid_(\d+)_.*\|([\d.,]+)", line.strip())
        if m:
            per_pid[int(m.group(1))] = per_pid.get(int(m.group(1)), 0.0) + float(m.group(2).replace(",", "."))
    return _group_by_name(per_pid)


def _group_by_name(per_pid: dict[int, float]) -> list[tuple[str, float]]:
    totals: dict[str, float] = {}
    for pid, pct in per_pid.items():
        try:
            name = pretty_process_name(psutil.Process(pid).name())
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        totals[name] = totals.get(name, 0.0) + pct
    return sorted(((n, min(100.0, p)) for n, p in totals.items()), key=lambda x: x[1], reverse=True)


def _gpu_refresh_loop() -> None:
    global _gpu_result
    while True:
        try:
            if sys.platform == "win32":
                result = _gpu_by_program_windows()
            else:
                result = [(pretty_process_name(n), p) for n, p in top_processes_by_gpu(n=20, min_percent=0.0)]
            with _gpu_lock:
                _gpu_result = result
        except Exception:
            logger.debug("GPU-Last pro Programm nicht lesbar", exc_info=True)
        time.sleep(GPU_REFRESH_S)


def _live_gpu() -> list[tuple[str, float]]:
    global _gpu_thread_started
    if not _gpu_thread_started:
        _gpu_thread_started = True
        threading.Thread(target=_gpu_refresh_loop, name="gpu-per-process", daemon=True).start()
    with _gpu_lock:
        return list(_gpu_result)


def top_programs_tagged(metric: str = "cpu", n: int = 3) -> list[tuple[str, float, str]]:
    """Wie top_programs(), liefert aber zusaetzlich die Kennzeichnung der Last ("CPU", "RAM", "GPU"/"VRAM").
    metric 'cpu_gpu': Rangliste nach der groesseren der beiden Lasten; die Kennzeichnung sagt, welche es ist."""
    if metric == "gpu":
        return [(name, pct, gpu_tag()) for name, pct in _live_gpu()[:n]]
    if metric == "cpu_gpu":
        cpu = dict(top_programs("cpu", n=200))
        gpu = dict(_live_gpu())
        rows = [(name, max(cpu.get(name, 0.0), gpu.get(name, 0.0)), gpu_tag() if gpu.get(name, 0.0) > cpu.get(name, 0.0) else "CPU")
                for name in set(cpu) | set(gpu)]
        rows.sort(key=lambda r: r[1], reverse=True)
        return rows[:n]
    return [(name, pct, "RAM" if metric == "ram" else "CPU") for name, pct in top_programs(metric, n=n)]


_METRIC_FUNCS = {
    "cpu": top_processes_by_cpu,
    "ram": top_processes_by_ram,
    "gpu_load": top_processes_by_gpu,
}

_METRIC_TITLES = {
    "cpu": "Top-Prozesse nach CPU-Last",
    "ram": "Top-Prozesse nach RAM-Nutzung",
    "gpu_load": "Top-Prozesse nach GPU/VRAM-Nutzung",
}


def show_top_processes(metric: str) -> None:
    """Sammelt die Top-Prozesse fuer die Metrik (blockierend, deshalb IMMER
    in einem eigenen Thread aufrufen, siehe _run_async) und zeigt sie per
    zenity an (Popen, nicht-blockierend, damit das Fenster beliebig lange
    offen bleiben kann ohne irgendetwas einzufrieren)."""
    func = _METRIC_FUNCS.get(metric)
    if func is None:
        return
    try:
        results = func()
    except Exception:
        logger.exception("Fehler beim Ermitteln der Top-Prozesse fuer %s", metric)
        return

    title = _METRIC_TITLES.get(metric, "Top-Prozesse")
    if not results:
        text = "Kein Prozess ueber 5% Auslastung gefunden."
    else:
        lines = [f"{i+1}. {name}  —  {pct:.1f}%" for i, (name, pct) in enumerate(results)]
        text = "\n".join(lines)

    platform_backend.show_message_popup(title, text)


def show_top_processes_async(metric: str) -> None:
    """Startet show_top_processes() in einem eigenen Thread - die CPU-Messung
    braucht ~0.6s Wartezeit, das darf die DECK-ONE-Ereignisschleife nicht
    blockieren (gleiches Muster wie beim Screenshot-Fix in actions.py)."""
    threading.Thread(target=show_top_processes, args=(metric,), daemon=True).start()
