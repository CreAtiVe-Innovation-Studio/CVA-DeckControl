"""Tests fuer die Live-Prozess-Rangliste (process_monitor.top_programs) der
'top_process'-Tasten auf der DECK-ONE-'system'-Seite."""
from __future__ import annotations

import pytest

from streamdeck_driver import process_monitor as pm


class FakeProc:
    def __init__(self, pid, name, cpu=0.0, mem=0.0):
        self.info = {"pid": pid, "name": name}
        self.pid = pid
        self._cpu, self._mem = cpu, mem

    def cpu_percent(self, interval=None):
        return self._cpu

    def memory_percent(self):
        return self._mem


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    pm._live_procs.clear()
    pm._live_cache.clear()
    monkeypatch.setattr(pm.psutil, "cpu_count", lambda logical=True: 4)
    monkeypatch.setattr(pm.time, "sleep", lambda s: None)


def _install(monkeypatch, procs):
    monkeypatch.setattr(pm.psutil, "process_iter", lambda attrs=None: iter(procs))


def test_pretty_process_name():
    assert pm.pretty_process_name("chrome.exe") == "chrome"
    assert pm.pretty_process_name("Python") == "Python"


def test_cpu_groups_by_name_divides_by_cores_and_skips_idle(monkeypatch):
    procs = [
        FakeProc(0, "System Idle Process", cpu=380.0),
        FakeProc(10, "chrome.exe", cpu=40.0),
        FakeProc(11, "chrome.exe", cpu=20.0),
        FakeProc(12, "game.exe", cpu=80.0),
        FakeProc(13, "idle.exe", cpu=4.0),
    ]
    _install(monkeypatch, procs)
    result = pm.top_programs("cpu", n=3)
    assert result == [("game", 20.0), ("chrome", 15.0), ("idle", 1.0)]


def test_cpu_first_call_is_primed_then_measured(monkeypatch):
    # erster Aufruf hat keinen Vergleichswert -> intern zweimal messen, trotzdem Ergebnis
    _install(monkeypatch, [FakeProc(1, "a.exe", cpu=8.0)])
    assert pm.top_programs("cpu", n=1) == [("a", 2.0)]


def test_result_is_cached_for_ranks(monkeypatch):
    calls = []
    procs = [FakeProc(1, "a.exe", cpu=8.0), FakeProc(2, "b.exe", cpu=4.0)]

    def fake_iter(attrs=None):
        calls.append(1)
        return iter(procs)

    monkeypatch.setattr(pm.psutil, "process_iter", fake_iter)
    first = pm.top_programs("cpu", n=2)
    n_calls = len(calls)
    assert pm.top_programs("cpu", n=1) == first[:1]
    assert pm.top_programs("cpu", n=2) == first
    assert len(calls) == n_calls  # weitere Raenge nutzen den Cache


def test_ram_groups_by_name(monkeypatch):
    _install(monkeypatch, [FakeProc(1, "x.exe", mem=5.0), FakeProc(2, "x.exe", mem=7.0), FakeProc(3, "y.exe", mem=9.0)])
    assert pm.top_programs("ram", n=2) == [("x", 12.0), ("y", 9.0)]


def test_vanished_process_does_not_crash(monkeypatch):
    class Gone(FakeProc):
        def cpu_percent(self, interval=None):
            raise pm.psutil.NoSuchProcess(self.pid)

    _install(monkeypatch, [Gone(1, "gone.exe"), FakeProc(2, "ok.exe", cpu=4.0)])
    assert pm.top_programs("cpu", n=3) == [("ok", 1.0)]

