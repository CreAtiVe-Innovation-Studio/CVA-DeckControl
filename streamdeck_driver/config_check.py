"""Prueft eine profiles.yaml auf Fehler, BEVOR der Treiber darueber stolpert.

Wird von der Einstellungs-GUI (Fehlerliste mit Sprung zur Taste) und auf der
Kommandozeile genutzt:

    python -m streamdeck_driver.config_check [pfad/zur/profiles.yaml]

Exit-Code 1, wenn Fehler (nicht nur Hinweise) gefunden wurden.
"""
from __future__ import annotations

import re
import shlex
import shutil
import sys
from pathlib import Path

from . import action_schema, vkeycode_map
from .paths import app_root, project_root

ELGATO_KEYS = 6
DECKONE_KEYS = 15
NEEDS_NAV_PAGES = ("page_next", "page_previous")


def _issue(level: str, path: list, code: str, message: str, hint: str = "") -> dict:
    return {"level": level, "path": path, "code": code, "message": message, "hint": hint}


def _first_token(command: str) -> str:
    try:
        parts = shlex.split(command, posix=sys.platform != "win32")
    except ValueError:
        parts = command.split()
    return parts[0].strip('"') if parts else ""


def _command_exists(command: str) -> bool:
    token = _first_token(command)
    if not token:
        return False
    if token in ("xdg-open", "steam", "start", "cmd", "explorer"):
        return True
    if shutil.which(token):
        return True
    return Path(token).expanduser().exists()


def _asset_exists(path: str) -> bool:
    p = Path(path).expanduser()
    if p.is_absolute():
        return p.exists()
    return (project_root() / p).exists() or (app_root() / p).exists()


def _check_action(action: dict, path: list, device: str, ctx: dict, out: list) -> None:
    atype = action.get("type")
    if not atype:
        out.append(_issue("error", path, "action-no-type", "Die Taste hat keine Aktion.", "Wähle eine Aktion aus."))
        return
    spec = action_schema.ACTIONS.get(atype)
    if spec is None:
        out.append(_issue("error", path, "action-unknown", f"Unbekannter Aktionstyp „{atype}“.",
                          "Tippfehler? Bekannte Typen: " + ", ".join(sorted(action_schema.KNOWN_TYPES))))
        return
    devices = spec.get("devices")
    if devices and device not in devices:
        out.append(_issue("warning", path, "action-wrong-device",
                          f"„{spec['label']}“ funktioniert nur auf dem DECK ONE, nicht auf dem Elgato Mini."))
    for field in spec["fields"]:
        name = field["name"]
        value = action.get(name)
        empty = value in (None, "", [])
        if field.get("required") and empty:
            if name == "keys" and action.get("vkeycode"):
                continue  # aelteres/importiertes Profil mit Zahlencode
            if atype == "open" and (action.get("original_path") or action.get("note")):
                continue
            out.append(_issue("error", path, "field-missing", f"„{field['label']}“ ist nicht ausgefüllt.", f"Feld {name}"))
        if empty:
            continue
        if field["type"] == "select":
            allowed = [o[0] if isinstance(o, list) else o for o in field["options"]]
            if value not in allowed:
                out.append(_issue("error", path, "field-invalid", f"„{value}“ ist für „{field['label']}“ nicht erlaubt.",
                                  "Erlaubt: " + ", ".join(map(str, allowed))))
        elif field["type"] == "number":
            try:
                float(value)
            except (TypeError, ValueError):
                out.append(_issue("error", path, "field-invalid", f"„{field['label']}“ muss eine Zahl sein.", f"Gefunden: {value!r}"))
    if atype in ("hotkey", "layout_hotkey") and action.get("keys"):
        try:
            vkeycode_map.parse_combo(str(action["keys"]))
        except ValueError as exc:
            out.append(_issue("error", path, "hotkey-invalid", f"Tastenkombination „{action['keys']}“ nicht verständlich: {exc}."))
    if atype == "switch_profile" and action.get("profile") and action["profile"] not in ctx["profiles"]:
        out.append(_issue("error", path, "profile-missing", f"Das Profil „{action['profile']}“ gibt es nicht.",
                          "Vorhanden: " + ", ".join(ctx["profiles"])))
    if atype == "website" and action.get("url") and not re.match(r"^[a-z][a-z0-9+.-]*://", str(action["url"]), re.I):
        out.append(_issue("warning", path, "url-scheme", "Die Adresse beginnt nicht mit https://", "Ohne Protokoll öffnet der Browser sie evtl. nicht."))
    if atype == "open":
        cmd = action.get("linux_command") or action.get("original_path")
        if cmd and not _command_exists(str(cmd)):
            out.append(_issue("warning", path, "command-not-found", f"„{_first_token(str(cmd))}“ wurde auf diesem Rechner nicht gefunden.",
                              "Auf einem anderen PC kann es trotzdem funktionieren."))
    if atype == "timer" and action.get("sound") not in (None, "", "default") and not _asset_exists(str(action["sound"])):
        out.append(_issue("warning", path, "sound-missing", f"Die Tondatei „{action['sound']}“ fehlt."))
    if atype.startswith("layout_"):
        layouts = ctx["layouts"]
        if not layouts:
            out.append(_issue("error", path, "layout-none", "Es gibt keinen Block „window_layouts“ in der Konfiguration."))
        else:
            lname = action.get("layout") or (next(iter(layouts)) if len(layouts) == 1 else None)
            if lname is None:
                out.append(_issue("error", path, "layout-ambiguous", "Welches Layout? Es gibt mehrere.", "Vorhanden: " + ", ".join(layouts)))
            elif lname not in layouts:
                out.append(_issue("error", path, "layout-missing", f"Layout „{lname}“ gibt es nicht.", "Vorhanden: " + ", ".join(layouts)))
            elif action.get("app") and action["app"] not in (layouts[lname].get("apps") or {}):
                out.append(_issue("error", path, "layout-app-missing", f"App „{action['app']}“ kommt im Layout „{lname}“ nicht vor.",
                                  "Vorhanden: " + ", ".join((layouts[lname].get("apps") or {}))))


def _check_icon(icon: dict, path: list, out: list) -> None:
    itype = (icon or {}).get("type")
    if not itype:
        return
    if itype not in action_schema.ICONS:
        out.append(_issue("error", path, "icon-unknown", f"Unbekannter Icon-Typ „{itype}“."))
    elif itype in ("asset", "app_icon"):
        p = icon.get("path")
        if not p:
            out.append(_issue("error", path, "icon-no-path", "Für das Bild ist keine Datei angegeben."))
        elif not _asset_exists(str(p)):
            out.append(_issue("warning", path, "icon-missing", f"Die Bilddatei „{p}“ fehlt.", "Die Taste zeigt dann ein automatisches Symbol."))


def _check_keys(keys: dict, base: list, device: str, count: int, ctx: dict, out: list) -> set:
    types = set()
    if not isinstance(keys, dict):
        out.append(_issue("error", base, "keys-not-dict", "„keys“ muss eine Zuordnung Nummer → Taste sein."))
        return types
    for idx, key in keys.items():
        kp = base + [idx]
        if not isinstance(idx, int) or not 0 <= idx < count:
            out.append(_issue("error", kp, "key-index", f"Tastennummer {idx} gibt es auf diesem Gerät nicht (0–{count - 1})."))
            continue
        if not isinstance(key, dict):
            out.append(_issue("error", kp, "key-not-dict", "Die Taste ist kein gültiger Eintrag."))
            continue
        if not (key.get("title") or key.get("name")):
            out.append(_issue("info", kp, "key-no-label", "Die Taste hat keinen Namen.", "Der Name erscheint auf dem automatischen Icon."))
        action = key.get("action") or {}
        types.add(action.get("type"))
        _check_action(action, kp + ["action"], device, ctx, out)
        ind = key.get("indicator")
        if ind is not None and not (isinstance(ind, dict) and str(ind.get("check", "")).strip()):
            out.append(_issue("error", kp + ["indicator"], "indicator-invalid", "Die Zustandsanzeige braucht einen Prüfbefehl („check“)."))
        _check_icon(key.get("icon") or {}, kp + ["icon"], out)
    return types


def validate(config: dict) -> list[dict]:
    """Alle gefundenen Probleme, Fehler zuerst. Jeder Eintrag: level, path, code, message, hint."""
    out: list[dict] = []
    if not isinstance(config, dict):
        return [_issue("error", [], "config-not-dict", "Die Datei enthält keine gültige Konfiguration.")]
    deck = (config.get("deckone") or {})
    profiles = deck.get("profiles") or {}
    layouts = config.get("window_layouts") or {}
    ctx = {"profiles": list(profiles), "layouts": layouts}
    if not profiles:
        out.append(_issue("error", ["deckone", "profiles"], "no-profiles", "Es gibt kein DECK-ONE-Profil."))
    active = deck.get("active_profile")
    if active and active not in profiles:
        out.append(_issue("error", ["deckone", "active_profile"], "active-missing", f"Das Startprofil „{active}“ gibt es nicht."))

    referenced: set[str] = set()
    for pname, pdata in ((config.get("elgato") or {}).get("pages") or {}).items():
        base = ["elgato", "pages", pname, "keys"]
        _check_keys((pdata or {}).get("keys") or {}, base, "elgato", ELGATO_KEYS, ctx, out)
        for key in ((pdata or {}).get("keys") or {}).values():
            a = (key or {}).get("action") or {}
            if a.get("type") == "switch_profile":
                referenced.add(a.get("profile"))
    for pname, prof in profiles.items():
        pages = (prof or {}).get("pages") or []
        if not pages:
            out.append(_issue("warning", ["deckone", "profiles", pname, "pages"], "profile-empty", f"Das Profil „{pname}“ hat keine Seite."))
        for i, page in enumerate(pages):
            base = ["deckone", "profiles", pname, "pages", i, "keys"]
            types = _check_keys((page or {}).get("keys") or {}, base, "deckone", DECKONE_KEYS, ctx, out)
            for key in ((page or {}).get("keys") or {}).values():
                a = (key or {}).get("action") or {}
                if a.get("type") == "switch_profile":
                    referenced.add(a.get("profile"))
            if len(pages) > 1 and not types.intersection(NEEDS_NAV_PAGES):
                out.append(_issue("warning", base[:-1], "page-no-nav", f"Seite „{(page or {}).get('name', i + 1)}“ in „{pname}“ hat keine Taste zum Weiterblättern.",
                                  "Ohne „Nächste Seite“ kommt man von dort nicht weiter."))
    for pname in profiles:
        if pname != active and pname not in referenced and pname not in (deck.get("hidden_profiles") or []):
            out.append(_issue("info", ["deckone", "profiles", pname], "profile-unreachable", f"Das Profil „{pname}“ ist nicht erreichbar.",
                              "Lege auf dem Elgato Mini oder einer anderen Seite eine Taste „Profil wechseln“ dafür an."))
    aps = config.get("auto_profile_switch") or {}
    for app, target in (aps.get("apps") or {}).items():
        if target not in profiles:
            out.append(_issue("error" if aps.get("enabled") else "warning", ["auto_profile_switch", "apps", app], "auto-profile-missing", f"Automatischer Wechsel für „{app}“ zeigt auf das fehlende Profil „{target}“."))
    if layouts:
        try:
            from .windowing import engine
            for name, body in layouts.items():
                engine.parse_layout(name, body or {})
        except Exception as exc:
            out.append(_issue("error", ["window_layouts"], "layout-invalid", f"Fenster-Layout fehlerhaft: {exc}"))
    order = {"error": 0, "warning": 1, "info": 2}
    out.sort(key=lambda i: order[i["level"]])
    return out


def format_path(path: list) -> str:
    return " › ".join(str(p) for p in path)


def main(argv: list[str] | None = None) -> int:
    import yaml
    argv = sys.argv[1:] if argv is None else argv
    path = Path(argv[0]) if argv else app_root() / "config" / "profiles.yaml"
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, yaml.YAMLError) as exc:
        print(f"Konfiguration nicht lesbar: {exc}")
        return 2
    issues = validate(config)
    marks = {"error": "FEHLER ", "warning": "Warnung", "info": "Hinweis"}
    for i in issues:
        print(f"{marks[i['level']]}  {format_path(i['path'])}\n         {i['message']}" + (f"  ({i['hint']})" if i["hint"] else ""))
    errors = sum(i["level"] == "error" for i in issues)
    print(f"\n{errors} Fehler, {len(issues) - errors} Warnungen/Hinweise in {path}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
