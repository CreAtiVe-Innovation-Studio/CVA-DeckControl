#!/usr/bin/env python3
"""Lokale Settings-GUI fuer den Stream-Deck-Treiber: ein einziger stdlib-
HTTP-Server (kein Flask/FastAPI noetig - haelt die Abhaengigkeiten minimal,
was auch dem geplanten Cross-Platform-Umbau entgegenkommt) der profiles.yaml
als JSON serviert/annimmt und eine Single-Page-Oberflaeche ausliefert.

Ausfuehren: python3 gui/server.py [--port 8420]
Oeffnet den Browser automatisch auf http://127.0.0.1:8420/

Kann auch eingebettet im Daemon-Prozess laufen (siehe start_in_thread() unten,
genutzt vom 'open_gui'-Aktionstyp in streamdeck_driver/actions.py) - deshalb
bewusst KEIN Import von streamdeck_driver hier oben (haette bei
`python3 gui/server.py` als eigenstaendigem Skript keinen Projekt-Root auf
sys.path), stattdessen ein eigener kleiner sys.frozen-Check lokal.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import secrets
import shutil
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import psutil
import requests
import yaml


def _app_root() -> Path:
    """Wie streamdeck_driver.paths.app_root(), aber lokal dupliziert (siehe
    Modul-Docstring oben) - in einer per PyInstaller gebauten .exe zeigt
    __file__ auf einen temporaeren Extraktionsordner, nicht auf den echten
    Installationsort, dort muss vom Ordner der .exe selbst ausgegangen werden."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent  # .../linux-driver/


PROJECT_ROOT = _app_root().parent  # .../streamdeck/ (assets/ liegt hier als Geschwister)
DRIVER_ROOT = _app_root()  # .../streamdeck/linux-driver/
CONFIG_PATH = DRIVER_ROOT / "config" / "profiles.yaml"
BACKUP_DIR = DRIVER_ROOT / "config" / "backups"
SOUND_DIR = PROJECT_ROOT / "assets" / "sounds"
DEFAULT_SOUND_FILE = (SOUND_DIR / "timer_default.wav").resolve()
CUSTOM_SOUND_DIR = SOUND_DIR / "custom"
# gui/static/index.html ist gebuendelte App-Ressource (kein Nutzer-Datenordner)
# - in der .exe liegt sie im PyInstaller-Bundle (sys._MEIPASS), nicht neben der
# .exe. Siehe 'datas' in tools/build_windows_exe.spec fuer das Mapping.
STATIC_DIR = (
    Path(getattr(sys, "_MEIPASS", "")) / "gui" / "static"
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent / "static"
)

SERVICE_NAME = "streamdeck-driver.service"
UPDATE_CHECK_REPO = "CreAtiVe-Innovation-Studio/CVA-DeckControl"


def _read_current_version() -> str:
    """Liest __version__ aus streamdeck_driver/__init__.py per Text-Regex,
    OHNE das Paket zu importieren - gui/server.py muss auch als
    eigenstaendiges Skript per `python3 gui/server.py` laufen (siehe
    Moduldocstring oben), ein direkter Import wuerde das brechen."""
    try:
        text = (DRIVER_ROOT / "streamdeck_driver" / "__init__.py").read_text(encoding="utf-8")
        match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
        return match.group(1) if match else "0.0.0"
    except OSError:
        return "0.0.0"


def _update_check() -> dict:
    """Wie streamdeck_driver/update_check.py, aber unabhaengig aufrufbar -
    wenn die GUI EINGEBETTET im Daemon laeuft (siehe gui/server.py's
    start_in_thread(), genutzt vom 'open_gui'-Aktionstyp), ist
    streamdeck_driver bereits importiert und wir nutzen dessen bereits
    berechnetes (gecachtes) Ergebnis statt eines redundanten API-Calls -
    beim eigenstaendigen `python3 gui/server.py` (kein Paket-Kontext, siehe
    _read_current_version()) faellt das auf einen eigenen, unabhaengigen
    Check zurueck."""
    try:
        from streamdeck_driver import update_check as _uc
        result = _uc.get_last_result()
        return result if result.get("checked") else _uc.check_now()
    except ImportError:
        pass

    current = _read_current_version()
    result = {"checked": True, "current": current, "latest": None, "update_available": False, "url": None}
    try:
        resp = requests.get(
            f"https://api.github.com/repos/{UPDATE_CHECK_REPO}/releases/latest",
            headers={"Accept": "application/vnd.github+json"}, timeout=5,
        )
        if resp.status_code != 404:
            resp.raise_for_status()
            data = resp.json()
            latest = data.get("tag_name", "")
            result["latest"], result["url"] = latest, data.get("html_url")
            cur_nums = tuple(int(x) for x in re.findall(r"\d+", current)) or (0,)
            latest_nums = tuple(int(x) for x in re.findall(r"\d+", latest)) or (0,)
            result["update_available"] = latest_nums > cur_nums
    except requests.RequestException:
        pass
    return result


def _restart_daemon_windows() -> None:
    """Windows-Aequivalent zu 'systemctl --user restart' (NEU 2026-09-03,
    Windows-Testsession): kein systemd unter Windows, stattdessen laufende
    Daemon-Prozesse per psutil finden+beenden und neu starten (siehe
    Z:/STREAMDECK_WINDOWS_TESTING.md).

    AKTUALISIERT 2026-09-03 (gleicher Tag, spaeter): Autostart laeuft jetzt
    ueber die per PyInstaller gebaute CVA-DeckControl.exe statt ueber
    start-daemon-windows.bat + venv (siehe README "Fertige Windows-.exe") -
    Prozess-Erkennung und Neustart-Pfad decken jetzt BEIDE Faelle ab, damit
    der Button unabhaengig davon funktioniert, welche Variante gerade laeuft."""
    exe_path = DRIVER_ROOT / "dist" / "CVA-DeckControl" / "CVA-DeckControl.exe"
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            name = (proc.info["name"] or "").lower()
            cmdline = proc.info["cmdline"] or []
            if name == "cva-deckcontrol.exe" or any("streamdeck_driver.daemon" in part for part in cmdline):
                proc.terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if exe_path.exists():
        subprocess.Popen([str(exe_path)], cwd=str(exe_path.parent), creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        bat_path = DRIVER_ROOT / "start-daemon-windows.bat"
        subprocess.Popen(
            ["cmd", "/c", str(bat_path)],
            cwd=str(DRIVER_ROOT),
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

# -- Aktionstyp-Schema: eine Quelle fuer GUI, Pruefung und Doku (streamdeck_driver/action_schema.py) --
if str(DRIVER_ROOT) not in sys.path:  # `python3 gui/server.py` ohne Paket-Kontext
    sys.path.insert(0, str(DRIVER_ROOT))
from streamdeck_driver import action_schema, config_check, vkeycode_map  # noqa: E402

ASSET_DIR = PROJECT_ROOT / "assets"
CUSTOM_ICON_DIR = ASSET_DIR / "custom-icons"
RECIPES_PATH = STATIC_DIR.parent / "recipes.json"
MAX_BODY = 25 * 1024 * 1024
SESSION_TOKEN = secrets.token_urlsafe(24)  # steckt nur in der ausgelieferten Seite (siehe Handler._check_request)


def _load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8-sig") as f:
        return yaml.safe_load(f)


def _int_keys(obj):
    """YAML/JSON-Hin-und-Her: 'keys'-Dicts haben in profiles.yaml echte
    Ganzzahl-Schluessel (0,1,2,...), JSON kennt aber nur String-Schluessel -
    beim Zurueckschreiben muessen betroffene Dicts wieder auf int-Keys."""
    if isinstance(obj, dict):
        new = {}
        for k, v in obj.items():
            nv = _int_keys(v)
            nk = int(k) if isinstance(k, str) and k.lstrip("-").isdigit() and k != "" else k
            new[nk] = nv
        return new
    if isinstance(obj, list):
        return [_int_keys(v) for v in obj]
    return obj


def _dump_yaml(data: dict) -> str:
    return yaml.safe_dump(_int_keys(data), allow_unicode=True, sort_keys=False, default_flow_style=False)


def _save_config(data: dict) -> str:
    """Schreibt die Konfiguration atomar (Temp-Datei + Ersetzen) und legt vorher ein Backup an.
    Gibt den Backup-Namen zurueck (oder '')."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup = ""
    if CONFIG_PATH.exists():
        backup = f"profiles.{datetime.now().strftime('%Y%m%d-%H%M%S')}.yaml"
        shutil.copy2(CONFIG_PATH, BACKUP_DIR / backup)
    tmp = CONFIG_PATH.with_suffix(".yaml.tmp")
    tmp.write_text(_dump_yaml(data), encoding="utf-8")
    tmp.replace(CONFIG_PATH)
    _prune_backups()
    return backup


def _prune_backups(keep: int = 60) -> None:
    files = sorted(BACKUP_DIR.glob("profiles.*.yaml"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[keep:]:
        try:
            old.unlink()
        except OSError:
            pass


def _profile_names(config: dict) -> list[str]:
    return list(config.get("deckone", {}).get("profiles", {}).keys())


def _list_icons() -> list[dict]:
    if not ASSET_DIR.exists():
        return []
    out = []
    for p in sorted(ASSET_DIR.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and "sounds" not in p.parts:
            rel = p.relative_to(PROJECT_ROOT).as_posix()
            out.append({"path": rel, "name": p.stem, "folder": p.parent.relative_to(ASSET_DIR).as_posix() or "."})
    return out


def _state() -> dict:
    config = _load_config()
    return {
        "config": config,
        "profiles": _profile_names(config),
        "actions": action_schema.ACTIONS,
        "groups": action_schema.GROUPS,
        "icon_types": action_schema.ICONS,
        "version": _read_current_version(),
        "platform": sys.platform,
        "config_path": str(CONFIG_PATH),
        "key_names": sorted(vkeycode_map.NAME_TO_VK),
        "vk_names": {str(vk): name for vk, name in vkeycode_map.VK_TO_NAME.items()},
    }


def _test_action(action: dict, label: str) -> str:
    """Fuehrt eine Aktion testweise aus (Button 'Jetzt testen' in der GUI)."""
    atype = action.get("type")
    if atype in ("page_next", "page_previous", "switch_profile", "live_stat", "top_process", "timer", "live_view_toggle",
                 "ha_sensor", "weather_forecast"):
        return "Diese Taste wirkt nur auf dem Gerät selbst (Anzeige/Navigation)."
    from streamdeck_driver import actions, windowing
    try:
        config = _load_config()
        windowing.configure(config)
    except Exception:
        pass
    threading.Thread(target=actions.dispatch, args=(action, label or ""), daemon=True).start()
    return "Aktion wurde ausgeführt."


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # weniger Konsolen-Rauschen
        pass

    def _send_json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", status)

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; media-src 'self' blob:")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str):
        if not path.exists():
            self._send_json({"error": "not found"}, 404)
            return
        self._send_bytes(path.read_bytes(), content_type)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_BODY:
            raise ValueError("Anfrage zu groß")
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw or b"{}")

    def _check_request(self, post: bool) -> bool:
        """Schutz vor fremden Webseiten: Die GUI darf Programme starten lassen, deshalb
        (1) nur Host localhost/127.0.0.1 (gegen DNS-Rebinding), (2) bei Schreibzugriffen
        zusaetzlich das Sitzungs-Token, das nur die ausgelieferte Seite kennt."""
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        if host not in ("127.0.0.1", "localhost", "[::1]"):
            self._send_json({"error": "forbidden host"}, 403)
            return False
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).hostname not in ("127.0.0.1", "localhost", "::1"):
            self._send_json({"error": "forbidden origin"}, 403)
            return False
        if post and not secrets.compare_digest(self.headers.get("X-CVA-Token", ""), SESSION_TOKEN):
            self._send_json({"error": "missing or wrong token - Seite neu laden"}, 403)
            return False
        return True

    # -- Routing ------------------------------------------------------------

    def do_GET(self):
        if not self._check_request(post=False):
            return
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            html = (STATIC_DIR / "index.html").read_text(encoding="utf-8").replace("__CVA_TOKEN__", SESSION_TOKEN)
            self._send_bytes(html.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/api/state" or path == "/api/config":
            try:
                self._send_json(_state())
            except Exception as exc:
                self._send_json({"error": str(exc)}, 500)
        elif path == "/api/icons":
            self._send_json({"icons": _list_icons()})
        elif path == "/api/recipes":
            try:
                self._send_json(json.loads(RECIPES_PATH.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                self._send_json({"recipes": []})
        elif path == "/api/backups":
            files = sorted(BACKUP_DIR.glob("profiles.*.yaml"), key=lambda p: p.stat().st_mtime, reverse=True) if BACKUP_DIR.exists() else []
            self._send_json({"backups": [{"name": p.name, "time": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"),
                                          "size": p.stat().st_size} for p in files[:60]]})
        elif path == "/api/backup":
            name = (qs.get("name") or [""])[0]
            target = (BACKUP_DIR / name).resolve()
            if target.parent != BACKUP_DIR.resolve() or not target.exists():
                self._send_json({"error": "not found"}, 404)
                return
            self._send_bytes(target.read_bytes(), "text/plain; charset=utf-8")
        elif path == "/api/sounds":
            SOUND_DIR.mkdir(parents=True, exist_ok=True)
            # Der Standard-Sound wird im Frontend separat als eigene "Standard-
            # Ton"-Option gefuehrt (Wert "default") - hier ausschliessen, sonst
            # taucht dieselbe Datei doppelt in der Auswahl auf.
            sounds = sorted(
                str(p.relative_to(PROJECT_ROOT)) for p in SOUND_DIR.rglob("*")
                if p.is_file() and p.suffix.lower() in (".wav", ".mp3", ".ogg") and p.resolve() != DEFAULT_SOUND_FILE
            )
            self._send_json({"sounds": sounds})
        elif path == "/api/asset":
            rel = (qs.get("path") or [""])[0]
            asset_path = (PROJECT_ROOT / rel).resolve()
            if not asset_path.is_relative_to(PROJECT_ROOT.resolve()) or not asset_path.is_file():
                self._send_json({"error": "not found"}, 404)
                return
            ext = asset_path.suffix.lower()
            ctype = {
                ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
                ".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg",
            }.get(ext)
            if ctype is None:  # nur Bilder/Toene ausliefern, nie beliebige Dateien
                self._send_json({"error": "not found"}, 404)
                return
            self._send_file(asset_path, ctype)
        elif path == "/api/update-check":
            self._send_json(_update_check())
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        if not self._check_request(post=True):
            return
        path = urlparse(self.path).path
        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json({"error": str(exc)}, 400)
            return
        try:
            self._route_post(path, body)
        except Exception as exc:
            self._send_json({"error": str(exc)}, 500)

    def _route_post(self, path: str, body: dict):
        if path == "/api/config":
            issues = config_check.validate(_int_keys(body["config"]))
            backup = _save_config(body["config"])
            self._send_json({"ok": True, "backup": backup, "issues": issues})
        elif path == "/api/validate":
            self._send_json({"issues": config_check.validate(_int_keys(body["config"]))})
        elif path == "/api/preview":
            from gui import preview
            png = preview.render_preview(body.get("key") or {}, int(body.get("size", 200)))
            self._send_bytes(png, "image/png")
        elif path == "/api/yaml":
            self._send_json({"yaml": _dump_yaml(body["config"])})
        elif path == "/api/parse-yaml":
            try:
                data = yaml.safe_load(body["yaml"])
            except yaml.YAMLError as exc:
                mark = getattr(exc, "problem_mark", None)
                self._send_json({"error": str(getattr(exc, "problem", exc)), "line": mark.line + 1 if mark else None,
                                 "column": mark.column + 1 if mark else None})
                return
            self._send_json({"data": data})
        elif path == "/api/restore":
            name = body.get("name", "")
            source = (BACKUP_DIR / name).resolve()
            if source.parent != BACKUP_DIR.resolve() or not source.exists():
                self._send_json({"error": "Backup nicht gefunden"}, 404)
                return
            _save_config(yaml.safe_load(source.read_text(encoding="utf-8-sig")))  # sichert den aktuellen Stand zuerst
            self._send_json({"ok": True})
        elif path == "/api/test-action":
            self._send_json({"message": _test_action(body.get("action") or {}, body.get("label", ""))})
        elif path == "/api/restart":
            if sys.platform == "win32":
                _restart_daemon_windows()
            else:
                subprocess.run(["systemctl", "--user", "restart", SERVICE_NAME], check=True, timeout=15)
            self._send_json({"ok": True})
        elif path == "/api/upload-icon":
            from gui import preview
            png = preview.normalize_icon(base64.b64decode(body["data_base64"]))
            stem = "".join(c for c in Path(body.get("filename", "icon")).stem if c.isalnum() or c in "_-") or "icon"
            CUSTOM_ICON_DIR.mkdir(parents=True, exist_ok=True)
            dest, n = CUSTOM_ICON_DIR / f"{stem}.png", 1
            while dest.exists():
                n += 1
                dest = CUSTOM_ICON_DIR / f"{stem}-{n}.png"
            dest.write_bytes(png)
            self._send_json({"ok": True, "path": dest.relative_to(PROJECT_ROOT).as_posix()})
        elif path == "/api/upload-sound":
            filename = "".join(c for c in body["filename"] if c.isalnum() or c in "._-") or "sound"
            if Path(filename).suffix.lower() not in (".wav", ".mp3", ".ogg"):
                self._send_json({"error": "Nur .wav, .mp3 oder .ogg"}, 400)
                return
            CUSTOM_SOUND_DIR.mkdir(parents=True, exist_ok=True)
            dest = CUSTOM_SOUND_DIR / filename
            dest.write_bytes(base64.b64decode(body["data_base64"]))
            self._send_json({"ok": True, "path": dest.relative_to(PROJECT_ROOT).as_posix()})
        else:
            self._send_json({"error": "not found"}, 404)


_embedded_server: ThreadingHTTPServer | None = None
_embedded_lock = threading.Lock()


def start_in_thread(port: int = 8420) -> bool:
    """Startet die GUI eingebettet im aufrufenden Prozess (eigener Daemon-
    Thread) statt als externes Subprocess - genutzt vom 'open_gui'-Aktionstyp
    (streamdeck_driver/actions.py). Funktioniert identisch im normalen
    Python-Lauf UND in der per PyInstaller gebauten .exe (dort gibt es keinen
    aufrufbaren eigenstaendigen 'python'-Interpreter mehr fuer ein separates
    Skript - `sys.executable` ist dort die .exe selbst).

    Gibt True zurueck wenn hier neu gestartet, False wenn schon eine eigene
    Instanz lief ODER der Port von einer separat gestarteten
    `python3 gui/server.py`-Instanz belegt ist (in beiden Faellen ist unter
    der URL bereits eine GUI erreichbar, der Aufrufer muss nichts weiter tun)."""
    global _embedded_server
    with _embedded_lock:
        if _embedded_server is not None:
            return False
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        except OSError:
            return False
        _embedded_server = server
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8420)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Settings-GUI laeuft auf {url} (Strg+C zum Beenden)")
    if not args.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    sys.exit(main())
