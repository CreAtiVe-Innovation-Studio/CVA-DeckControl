"""Win32-Hilfen fuer das Jahreszeit-Overlay (nur ctypes, keine Zusatzpakete):
Fensterliste in Z-Reihenfolge, Taskleisten-Rechtecke, Mauszeiger, Vollbild-Erkennung,
Hintergrundbild setzen, Einzelinstanz-Sperre."""
import ctypes
import ctypes.wintypes as wt
import os

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x80
WS_EX_APPWINDOW = 0x40000
WS_EX_NOACTIVATE = 0x08000000
GW_OWNER = 4
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
SPI_SETDESKWALLPAPER = 0x14
SPIF_UPDATEINIFILE_SENDCHANGE = 3

ENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

user32.EnumWindows.argtypes = [ENUMPROC, wt.LPARAM]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
user32.IsZoomed.argtypes = [wt.HWND]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetWindow.restype = wt.HWND
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE

SKIP_KLASSEN = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow", "NotifyIconOverflowWindow",
                "TopLevelWindowForOverflowXamlIsland"}
DESKTOP_KLASSEN = {"Progman", "WorkerW"}


def _klasse(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _titel(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return buf.value


def _sichtbares_rechteck(hwnd):
    r = wt.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(r), ctypes.sizeof(r)) != 0:
        if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
            return None
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def _verdeckt(hwnd):
    c = wt.DWORD(0)
    dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(c), ctypes.sizeof(c))
    return c.value != 0


def fenster_liste(eigene_pid=None):
    """Alle echten Programmfenster von UNTEN nach OBEN (wie Wnck): Dicts mit hwnd, x, y, w, h,
    klasse, titel, maximiert. Eigene Prozess-Fenster werden uebersprungen."""
    eigene_pid = eigene_pid or os.getpid()
    out = []

    def cb(hwnd, _):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or _verdeckt(hwnd):
                return True
            pid = wt.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == eigene_pid:
                return True
            klasse = _klasse(hwnd)
            if klasse in SKIP_KLASSEN:
                return True
            ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
            if ex & WS_EX_TOOLWINDOW:
                return True
            if ex & WS_EX_NOACTIVATE and not ex & WS_EX_APPWINDOW:
                return True
            if user32.GetWindow(hwnd, GW_OWNER) and not ex & WS_EX_APPWINDOW:
                return True
            if user32.GetWindowTextLengthW(hwnd) == 0:
                return True
            rect = _sichtbares_rechteck(hwnd)
            if rect is None or rect[2] < 80 or rect[3] < 40:
                return True
            out.append({"hwnd": int(hwnd or 0), "x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3],
                        "klasse": klasse, "titel": _titel(hwnd), "maximiert": bool(user32.IsZoomed(hwnd))})
        except OSError:
            pass
        return True

    user32.EnumWindows(ENUMPROC(cb), 0)
    out.reverse()  # EnumWindows liefert oben -> unten
    return out


def taskleisten():
    """Rechtecke aller sichtbaren Windows-Taskleisten (Haupt- und Zweitmonitore) als (x, y, w, h)."""
    res = []
    haupt = user32.FindWindowW("Shell_TrayWnd", None)
    kandidaten = [haupt] if haupt else []

    def cb(hwnd, _):
        if _klasse(hwnd) == "Shell_SecondaryTrayWnd":
            kandidaten.append(hwnd)
        return True

    user32.EnumWindows(ENUMPROC(cb), 0)
    for hwnd in kandidaten:
        if not user32.IsWindowVisible(hwnd):
            continue
        r = wt.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(r)):
            res.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
    return res


def fenster_nach_text(text):
    """Rechteck des obersten Fensters, dessen Titel oder Klasse `text` enthaelt (fuer Drittanbieter-Docks)."""
    text = text.lower()
    for w in reversed(fenster_liste_roh()):
        if text in w["titel"].lower() or text in w["klasse"].lower():
            return w["x"], w["y"], w["w"], w["h"]
    return None


def fenster_liste_roh():
    """Alle sichtbaren Fenster ohne Filter (nur fuer die Dock-Suche)."""
    out = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not _verdeckt(hwnd):
            rect = _sichtbares_rechteck(hwnd)
            if rect and rect[2] > 20 and rect[3] > 20:
                out.append({"x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3],
                            "klasse": _klasse(hwnd), "titel": _titel(hwnd)})
        return True

    user32.EnumWindows(ENUMPROC(cb), 0)
    out.reverse()
    return out


def zeiger():
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


user32.OpenInputDesktop.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
user32.OpenInputDesktop.restype = wt.HANDLE
user32.CloseDesktop.argtypes = [wt.HANDLE]
DESKTOP_SWITCHDESKTOP = 0x0100


def bildschirm_gesperrt():
    """True, solange der Sperrbildschirm (oder UAC-/Strg-Alt-Entf-Bildschirm) den Eingabe-Desktop belegt: dann liefert
    OpenInputDesktop fuer normale Programme kein Handle. Ungeprueft auf echtem Windows."""
    try:
        h = user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
    except OSError:
        return False
    if not h:
        return True
    user32.CloseDesktop(h)
    return False


def vollbild_monitore(monitore, fenster):
    """Indizes der Monitore, auf denen ein Fenster den ganzen Monitor abdeckt (Spiel, Video, Praesentation)."""
    res = set()
    for w in fenster:
        if w["klasse"] in DESKTOP_KLASSEN:
            continue
        cx, cy = w["x"] + w["w"] / 2, w["y"] + w["h"] / 2
        for i, (mx, my, mw, mh) in enumerate(monitore):
            if mx <= cx < mx + mw and my <= cy < my + mh:
                if w["x"] <= mx + 1 and w["y"] <= my + 1 and w["w"] >= mw - 2 and w["h"] >= mh - 2:
                    res.add(i)
    return res


def hintergrund_setzen(pfad, spanned=True):
    """Setzt das Hintergrundbild; spanned = ueber alle Monitore ('Span')."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop", 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "WallpaperStyle", 0, winreg.REG_SZ, "22" if spanned else "10")
        winreg.SetValueEx(k, "TileWallpaper", 0, winreg.REG_SZ, "0")
    return bool(user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, ctypes.c_wchar_p(pfad),
                                             SPIF_UPDATEINIFILE_SENDCHANGE))


def aktueller_hintergrund():
    buf = ctypes.create_unicode_buffer(520)
    user32.SystemParametersInfoW(0x73, 520, buf, 0)  # SPI_GETDESKWALLPAPER
    return buf.value


_mutexe = []


def einzelinstanz(name):
    """True, wenn dies die einzige laufende Instanz ist (benannter Mutex)."""
    h = kernel32.CreateMutexW(None, False, "Local\\" + name)
    _mutexe.append(h)
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
