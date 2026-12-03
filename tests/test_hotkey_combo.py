import pytest

from streamdeck_driver import vkeycode_map as vk


@pytest.mark.parametrize("text,expected", [
    ("Ctrl+Shift+M", (77, True, True, False)),
    ("alt+f4", (115, False, False, True)),
    ("strg+z", (90, True, False, False)),
    ("ctrl++", (107, True, False, False)),
    ("f13", (124, False, False, False)),
    ("PlayPause", (179, False, False, False)),
])
def test_parse_combo(text, expected):
    assert vk.parse_combo(text) == expected


@pytest.mark.parametrize("bad", ["", "ctrl+", "ctrl+a+b", "ctrl+bogus"])
def test_parse_combo_rejects(bad):
    with pytest.raises(ValueError):
        vk.parse_combo(bad)


def test_every_letter_and_digit_resolves_on_linux():
    for ch in "abcdefghijklmnopqrstuvwxyz0123456789":
        code, *_ = vk.parse_combo(ch)
        assert vk.resolve(code, False, False, False) is not None, ch
        assert vk.XKEYSYM_BY_LINUX_CODE[vk.resolve(code, False, False, False)[-1]] == ch


def test_format_roundtrip():
    for combo in ("Ctrl+Shift+M", "Alt+F4", "Ctrl+Left"):
        assert vk.format_combo(*vk.parse_combo(combo)).lower() == combo.lower()


def test_existing_verified_entries_unchanged():
    assert vk.VK_TO_LINUX[179].linux_keycode == 164 and vk.VK_TO_LINUX[124].linux_keycode == 183


def test_failed_action_is_reported(caplog):
    from streamdeck_driver import actions
    assert actions.dispatch_reporting({"type": "hotkey", "keys": "ctrl+bogus"}, "x") is True
    assert actions.dispatch_reporting({"type": "page_next"}, "x") is True  # dispatch kennt Seitenwechsel nicht -> Warnung
