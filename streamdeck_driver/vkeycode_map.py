"""Windows-VKeyCode -> Linux evdev-Keycode Tabelle.

Nur die VKeyCodes, die in den vorhandenen Manifesten tatsaechlich vorkommen
(siehe grep-Auswertung aller *.json unter dokumentation/*-manifests/), wurden
hier aufgenommen. Fuer die Standard-Multimedia-Tasten (173-179) ist die Win32-
VK-Tabelle eindeutig und gut dokumentiert (VK_VOLUME_MUTE=0xAD usw.) - diese
Zuordnungen sind mit hoher Sicherheit korrekt.

Fuer die VKeyCodes im "Streaming"-Profil (33,34,37,39,40,47,61,92,96,106,110,
111,125,127,155,222) folgen die Namen der Buttons keinem erkennbaren Muster
(Fantasienamen wie "Kassengold", "Abflug") - das sind mit hoher Wahrscheinlich-
keit an AutoHotkey/OBS-Skripte gebundene, selten genutzte Tasten (Numpad,
F13-F24, Windows-Taste etc.), die als reine Hotkey-Trigger missbraucht wurden,
NICHT die tatsaechlich sichtbare Taste. Diese Zuordnungen sind Bestapproximation
nach der offiziellen Win32-VK-Konstantentabelle, aber NICHT gegen echte Hardware
verifiziert (auf diesem Rechner gibt es kein Windows/AutoHotkey zum Gegenpruefen).
Siehe SETUP.md "Bekannte Grenzen".

Linux-Keycodes (linux/input-event-codes.h) werden numerisch verwendet, weil das
robuster mit ydotool funktioniert als symbolische Namen (nicht jede ydotool-
Version kennt KEY_*-Namen).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class KeyMapping:
    name: str
    linux_keycode: int
    verified: bool


# Linux evdev keycodes (linux/input-event-codes.h) fuer Modifier
KEY_LEFTCTRL = 29
KEY_LEFTSHIFT = 42
KEY_LEFTALT = 56
KEY_LEFTMETA = 125

VK_TO_LINUX: dict[int, KeyMapping] = {
    # --- Standard Multimedia-Tasten (Win32 VK 0xAD-0xB3), sicher ---
    173: KeyMapping("Mute", 113, True),  # KEY_MUTE
    174: KeyMapping("VolumeDown", 114, True),  # KEY_VOLUMEDOWN
    175: KeyMapping("VolumeUp", 115, True),  # KEY_VOLUMEUP
    176: KeyMapping("MediaNextTrack", 163, True),  # KEY_NEXTSONG
    177: KeyMapping("MediaPrevTrack", 165, True),  # KEY_PREVIOUSSONG
    178: KeyMapping("MediaStop", 166, True),  # KEY_STOPCD
    179: KeyMapping("MediaPlayPause", 164, True),  # KEY_PLAYPAUSE
    # --- Sonstige Standard-VK-Codes, sicher ---
    44: KeyMapping("PrintScreen", 99, True),  # KEY_SYSRQ
    83: KeyMapping("S", 31, True),
    89: KeyMapping("Y", 21, True),
    90: KeyMapping("Z", 44, True),
    37: KeyMapping("Left", 105, True),
    39: KeyMapping("Right", 106, True),
    40: KeyMapping("Down", 108, True),
    33: KeyMapping("PageUp", 104, True),
    34: KeyMapping("PageDown", 109, True),
    # --- Vermutlich AutoHotkey/OBS-Trigger-Tasten, NICHT gegen Hardware
    #     verifiziert (siehe Moduldoc) ---
    92: KeyMapping("RWin", 126, False),  # KEY_RIGHTMETA
    96: KeyMapping("Numpad0", 82, False),  # KEY_KP0
    106: KeyMapping("NumpadMultiply", 55, False),  # KEY_KPASTERISK
    110: KeyMapping("NumpadDecimal", 83, False),  # KEY_KPDOT
    111: KeyMapping("NumpadDivide", 98, False),  # KEY_KPSLASH
    125: KeyMapping("F14", 184, False),
    127: KeyMapping("F16", 186, False),
    131: KeyMapping("F20", 190, False),
    132: KeyMapping("F21", 191, False),
    133: KeyMapping("F22", 192, False),
    # F13-F24 vollstaendig (VK 0x7C-0x87 = 124-135 -> KEY_F13..KEY_F24 = 183-194):
    # Web-Apps (MathLern) werden per layout_hotkey ueber F13-F24 ferngesteuert.
    124: KeyMapping("F13", 183, True),
    126: KeyMapping("F15", 185, True),
    128: KeyMapping("F17", 187, True),
    129: KeyMapping("F18", 188, True),
    130: KeyMapping("F19", 189, True),
    134: KeyMapping("F23", 193, True),
    135: KeyMapping("F24", 194, True),
    155: KeyMapping("F24_approx", 194, False),  # unsicher, evtl. andere Taste
    222: KeyMapping("Apostrophe", 40, False),  # KEY_APOSTROPHE
    61: KeyMapping("Unknown_0x3D", -1, False),  # kein Standard-VK, keine Zuordnung
}


def resolve(vkeycode: int, ctrl: bool, shift: bool, alt: bool, meta: bool = False):
    """Gibt eine Liste von Linux-Keycodes (Modifier zuerst, Hauptaste zuletzt)
    zurueck, oder None, wenn vkeycode nicht bekannt/nicht sinnvoll abbildbar ist."""
    mapping = VK_TO_LINUX.get(vkeycode)
    if mapping is None or mapping.linux_keycode < 0:
        return None
    codes = []
    if ctrl:
        codes.append(KEY_LEFTCTRL)
    if shift:
        codes.append(KEY_LEFTSHIFT)
    if alt:
        codes.append(KEY_LEFTALT)
    if meta:
        codes.append(KEY_LEFTMETA)
    codes.append(mapping.linux_keycode)
    return codes


# evdev-Keycode -> X11-Keysym-Name, fuer xdotool (X11-Sitzungen). Das auf manchen
# Systemen installierte ydotool (0.1.x, Ubuntu-Paket) kennt nur Tastennamen statt
# 'code:1'-Sequenzen und hat keine F13-F24 - dort tippte der Zahlencode-Weg
# stattdessen die Ziffer "1" (live beobachtet). xdotool kennt alles hier.
XKEYSYM_BY_LINUX_CODE: dict[int, str] = {
    KEY_LEFTCTRL: "ctrl", KEY_LEFTSHIFT: "shift", KEY_LEFTALT: "alt", KEY_LEFTMETA: "super",
    113: "XF86AudioMute", 114: "XF86AudioLowerVolume", 115: "XF86AudioRaiseVolume",
    163: "XF86AudioNext", 165: "XF86AudioPrev", 166: "XF86AudioStop", 164: "XF86AudioPlay",
    99: "Print", 31: "s", 21: "y", 44: "z", 105: "Left", 106: "Right", 108: "Down",
    104: "Prior", 109: "Next", 126: "Super_R", 82: "KP_0", 55: "KP_Multiply",
    83: "KP_Decimal", 98: "KP_Divide", 40: "apostrophe",
    **{183 + i: f"F{13 + i}" for i in range(12)},
}


# ---------------------------------------------------------------------------
# Vollstaendige Standardtastatur + lesbare Tastenkombinationen ("ctrl+shift+m")
#
# Bis v1.11 kannte VK_TO_LINUX nur die Tasten, die zufaellig in den importierten
# Elgato/Streamplify-Profilen vorkamen (von den Buchstaben z. B. nur S, Y, Z).
# Fuer selbst gebaute Tasten muss jede normale Taste gehen - hier wird die Tabelle
# um den Rest ergaenzt (bereits vorhandene, verifizierte Eintraege bleiben
# unveraendert) und ein Parser fuer Text-Kombinationen bereitgestellt.
# ---------------------------------------------------------------------------

# (Name, VK, evdev-Code, X11-Keysym)
_STANDARD_KEYS: list[tuple[str, int, int, str]] = []
_LETTER_EVDEV = dict(zip("abcdefghijklmnopqrstuvwxyz", (30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44)))
for _ch, _ev in _LETTER_EVDEV.items():
    _STANDARD_KEYS.append((_ch, ord(_ch.upper()), _ev, _ch))
for _i, _ch in enumerate("1234567890"):
    _STANDARD_KEYS.append((_ch, ord(_ch), 2 + _i, _ch))
_STANDARD_KEYS += [(f"f{n}", 111 + n, code, f"F{n}") for n, code in zip(range(1, 13), (59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 87, 88))]
_STANDARD_KEYS += [(f"f{n}", 111 + n, 183 + n - 13, f"F{n}") for n in range(13, 25)]
_STANDARD_KEYS += [
    ("enter", 13, 28, "Return"), ("esc", 27, 1, "Escape"), ("tab", 9, 15, "Tab"), ("space", 32, 57, "space"),
    ("backspace", 8, 14, "BackSpace"), ("delete", 46, 111, "Delete"), ("insert", 45, 110, "Insert"),
    ("home", 36, 102, "Home"), ("end", 35, 107, "End"), ("pageup", 33, 104, "Prior"), ("pagedown", 34, 109, "Next"),
    ("left", 37, 105, "Left"), ("up", 38, 103, "Up"), ("right", 39, 106, "Right"), ("down", 40, 108, "Down"),
    ("printscreen", 44, 99, "Print"), ("pause", 19, 119, "Pause"), ("capslock", 20, 58, "Caps_Lock"),
    ("numlock", 144, 69, "Num_Lock"), ("scrolllock", 145, 70, "Scroll_Lock"), ("menu", 93, 127, "Menu"),
    ("win", 91, 125, "Super_L"),
    ("num0", 96, 82, "KP_0"), ("num1", 97, 79, "KP_1"), ("num2", 98, 80, "KP_2"), ("num3", 99, 81, "KP_3"),
    ("num4", 100, 75, "KP_4"), ("num5", 101, 76, "KP_5"), ("num6", 102, 77, "KP_6"), ("num7", 103, 71, "KP_7"),
    ("num8", 104, 72, "KP_8"), ("num9", 105, 73, "KP_9"), ("num*", 106, 55, "KP_Multiply"), ("num+", 107, 78, "KP_Add"),
    ("num-", 109, 74, "KP_Subtract"), ("num.", 110, 83, "KP_Decimal"), ("num/", 111, 98, "KP_Divide"),
    (";", 186, 39, "semicolon"), ("=", 187, 13, "equal"), (",", 188, 51, "comma"), ("-", 189, 12, "minus"),
    (".", 190, 52, "period"), ("/", 191, 53, "slash"), ("`", 192, 41, "grave"), ("[", 219, 26, "bracketleft"),
    ("\\", 220, 43, "backslash"), ("]", 221, 27, "bracketright"), ("'", 222, 40, "apostrophe"),
    ("mute", 173, 113, "XF86AudioMute"), ("volumedown", 174, 114, "XF86AudioLowerVolume"),
    ("volumeup", 175, 115, "XF86AudioRaiseVolume"), ("nexttrack", 176, 163, "XF86AudioNext"),
    ("prevtrack", 177, 165, "XF86AudioPrev"), ("stop", 178, 166, "XF86AudioStop"), ("playpause", 179, 164, "XF86AudioPlay"),
]
# lesbare Zweitnamen fuer die Eingabe
_ALIASES = {"return": "enter", "escape": "esc", "del": "delete", "ins": "insert", "pgup": "pageup", "pgdn": "pagedown",
            "prtsc": "printscreen", "print": "printscreen", "bksp": "backspace", " ": "space", "windows": "win", "super": "win",
            "plus": "num+", "volup": "volumeup", "voldown": "volumedown", "play": "playpause", "next": "nexttrack", "prev": "prevtrack"}

NAME_TO_VK: dict[str, int] = {}
VK_TO_NAME: dict[int, str] = {}
for _name, _vk, _ev, _sym in _STANDARD_KEYS:
    NAME_TO_VK[_name] = _vk
    VK_TO_NAME.setdefault(_vk, _name)
    VK_TO_LINUX.setdefault(_vk, KeyMapping(_name, _ev, True))
    XKEYSYM_BY_LINUX_CODE.setdefault(_ev, _sym)
# 'f13'..'f24' u. a. gehoeren schon zu den Alt-Eintraegen: Tabelle bleibt konsistent
for _vk, _m in list(VK_TO_LINUX.items()):
    if _m.linux_keycode >= 0 and _m.linux_keycode not in XKEYSYM_BY_LINUX_CODE:
        XKEYSYM_BY_LINUX_CODE[_m.linux_keycode] = _m.name


def parse_combo(text: str) -> tuple[int, bool, bool, bool]:
    """'Ctrl+Shift+M' -> (vkeycode, ctrl, shift, alt). ValueError bei unbekannter Taste.
    Modifier: ctrl/strg, shift/umschalt, alt. Genau eine Haupttaste."""
    ctrl = shift = alt = False
    main: str | None = None
    s = text.strip()
    if s == "+" or s.endswith("++"):
        main, s = "num+", s[:-2] if s != "+" else ""
    for raw in [p for p in s.split("+") if p.strip()]:
        token = raw.strip().lower()
        if token in ("ctrl", "strg", "control"):
            ctrl = True
        elif token == "shift" or token == "umschalt":
            shift = True
        elif token == "alt":
            alt = True
        else:
            if main is not None:
                raise ValueError(f"mehr als eine Haupttaste in '{text}'")
            main = token
    if main is None:
        raise ValueError(f"keine Haupttaste in '{text}'")
    main = _ALIASES.get(main, main)
    if main not in NAME_TO_VK:
        raise ValueError(f"unbekannte Taste '{main}'")
    return NAME_TO_VK[main], ctrl, shift, alt


def format_combo(vkeycode: int, ctrl: bool = False, shift: bool = False, alt: bool = False) -> str:
    parts = [n for n, on in (("Ctrl", ctrl), ("Shift", shift), ("Alt", alt)) if on]
    parts.append((VK_TO_NAME.get(vkeycode) or f"VK{vkeycode}").upper() if len(VK_TO_NAME.get(vkeycode, "")) == 1 else (VK_TO_NAME.get(vkeycode) or f"VK{vkeycode}").capitalize())
    return "+".join(parts)
