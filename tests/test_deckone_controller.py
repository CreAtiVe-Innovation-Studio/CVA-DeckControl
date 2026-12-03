"""DeckOneController gegen ein simuliertes Geraet: Rendern, Tastendruck, Seitenwechsel, langer Druck, Fehleranzeige."""
import pytest

from streamdeck_driver import actions, deckone_controller
from tests.fake_device import FakeDeckOne


def key(name, action, **extra):
    return {"name": name, "title": name, "action": action, "icon": {"type": "generated"}, **extra}


CONFIG = {"deckone": {"active_profile": "a", "profiles": {
    "a": {"pages": [
        {"name": "1", "keys": {0: key("Web", {"type": "website", "url": "https://example.com"}),
                               1: key("Next", {"type": "page_next"}),
                               2: key("Go B", {"type": "switch_profile", "profile": "b"}),
                               3: key("Long", {"type": "hotkey", "keys": "a"}, action_long={"type": "website", "url": "https://long.example"})}},
        {"name": "2", "keys": {0: key("Second", {"type": "hotkey", "keys": "b"})}}]},
    "b": {"pages": [{"name": "B", "keys": {5: key("Only", {"type": "hotkey", "keys": "c"})}}]}}}}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture()
def ctl(monkeypatch, tmp_path):
    monkeypatch.setattr(deckone_controller, "DeckOne", FakeDeckOne)
    monkeypatch.setattr(deckone_controller, "ACTIVE_PROFILE_STATE_PATH", tmp_path / "active.state")
    controller = deckone_controller.DeckOneController(CONFIG)
    controller.start_event_loop()
    clock = Clock()
    monkeypatch.setattr(deckone_controller.time, "monotonic", clock.monotonic)
    calls = []
    monkeypatch.setattr(actions, "dispatch_reporting", lambda action, label: calls.append((action, label)) or False)
    controller.render_current_page()
    return controller, controller.device, calls, clock


def test_render_fills_all_keys(ctl):
    controller, device, *_ = ctl
    assert len(device.images) == 15
    assert all(img.size == (100, 100) for img in device.images.values())


def test_short_press_runs_the_action_on_release(ctl):
    controller, device, calls, clock = ctl
    device.press(0, 0.05, clock)
    assert [c[0]["type"] for c in calls] == ["website"]


def test_long_press_runs_the_long_action(ctl):
    controller, device, calls, clock = ctl
    device.press(3, 1.0, clock)
    assert calls and calls[0][0]["url"] == "https://long.example"
    calls.clear()
    device.press(3, 0.1, clock)
    assert calls[0][0]["type"] == "hotkey"


def test_page_next_and_profile_switch(ctl):
    controller, device, calls, clock = ctl
    device.press(1, 0.05, clock)
    assert controller.current_page_index == 1 and not calls
    device.press(0, 0.05, clock)
    assert calls[0][0]["keys"] == "b"
    controller.current_page_index = 0
    device.press(2, 0.05, clock)
    assert controller.active_profile == "b" and controller.current_page_index == 0


def test_press_on_empty_slot_does_nothing(ctl):
    controller, device, calls, clock = ctl
    device.press(14, 0.05, clock)
    assert not calls


def test_failed_action_shows_error_badge(ctl, monkeypatch):
    controller, device, calls, clock = ctl
    monkeypatch.setattr(actions, "dispatch_reporting", lambda action, label: True)
    shown = []
    monkeypatch.setattr(controller, "_show_error", lambda idx, k: shown.append(idx))
    device.press(0, 0.05, clock)
    assert shown == [0]
