import sys
import time

from PIL import Image

from streamdeck_driver import icon_render, state_probe


def wait(indicator, expected, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if state_probe.state(indicator) == expected:
            return True
        time.sleep(0.05)
    return False


def test_exit_code_decides_state_and_never_blocks():
    state_probe.reset_for_tests()
    on = {"check": f'"{sys.executable}" -c "import sys; sys.exit(0)"', "interval_s": 0.1}
    off = {"check": f'"{sys.executable}" -c "import sys; sys.exit(1)"', "interval_s": 0.1}
    t0 = time.monotonic()
    assert state_probe.state(on) is None          # erster Aufruf: unbekannt, startet nur die Pruefung
    assert time.monotonic() - t0 < 0.5
    assert wait(on, True) and wait(off, False)


def test_missing_or_empty_indicator_is_unknown():
    assert state_probe.state(None) is None and state_probe.state({}) is None
    assert not state_probe.has_indicator({"indicator": {}})


def test_badge_changes_pixels_only_when_state_known():
    base = Image.new("RGB", (100, 100), (30, 30, 30))
    none = icon_render.add_state_badge(base, None).tobytes()
    on = icon_render.add_state_badge(base, True).tobytes()
    off = icon_render.add_state_badge(base, False).tobytes()
    assert none == base.tobytes()
    assert on != base.tobytes() and off != on
