#!/usr/bin/env python3
"""Befehle im Pet-Chat, die OHNE Sprachmodell sofort klappen (und Marti, den KI-Assistenten, erreichen):
  "erinnere mich in 20 Minuten an die Waesche"      "erinnere mich um 15:30 an den Anruf"   "erinnere mich morgen um 9 an ..."
  "timer 10 min"     "stell einen timer auf 5 minuten"
  "pomodoro" / "pomodoro stop"                      "pausen an" / "pausen aus"   (Pausen-Coach: nach 50 Min Dauerarbeit)
  "erinnerungen" (anzeigen)     "erinnerungen loeschen"
  "marti, <frage>"  /  "@marti <frage>"             -> geht an Marti (Push-to-talk-Dienst :8787, gleiche eingeschraenkten Rechte wie am Telefon)
Gespeichert wird in ~/.config/jahreszeit/erinnerungen.json; faellige Erinnerungen meldet der Pet-Statuswaechter (pet_status.py)."""
import datetime
import json
import os
import re
import time
import urllib.request

CONF_DIR = os.path.expanduser("~/.config/jahreszeit")
DATEI = os.path.join(CONF_DIR, "erinnerungen.json")
MARTI_URL = os.environ.get("MARTI_URL", "http://127.0.0.1:8787/nachricht")
POMO_ARBEIT, POMO_PAUSE, POMO_LANG = 25 * 60, 5 * 60, 15 * 60

EINHEIT = (("sek", 1), ("s", 1), ("min", 60), ("m", 60), ("std", 3600), ("stunde", 3600), ("h", 3600))


def laden():
    try:
        with open(DATEI) as f:
            d = json.load(f)
        d.setdefault("erinnerungen", [])
        return d
    except (OSError, ValueError):
        return {"erinnerungen": []}


def speichern(d):
    os.makedirs(CONF_DIR, exist_ok=True)
    tmp = DATEI + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATEI)


def hinzu(zeit, text):
    d = laden()
    d["erinnerungen"].append({"zeit": float(zeit), "text": text})
    d["erinnerungen"].sort(key=lambda e: e["zeit"])
    speichern(d)


def faellige(jetzt=None):
    """Faellige Erinnerungen entnehmen (und aus der Datei loeschen): [text]."""
    jetzt = jetzt or time.time()
    d = laden()
    faellig = [e for e in d["erinnerungen"] if e["zeit"] <= jetzt]
    if faellig:
        d["erinnerungen"] = [e for e in d["erinnerungen"] if e["zeit"] > jetzt]
        speichern(d)
    return [e["text"] for e in faellig]


def pomodoro_tick(jetzt=None):
    """Weiterschalten, wenn die aktuelle Phase um ist: Liste (text, wichtig). Ablauf: 25 Min Arbeit, 5 Min Pause, nach 4 Runden 15."""
    jetzt = jetzt or time.time()
    d = laden()
    p = d.get("pomodoro")
    if not p or p.get("bis", 0) > jetzt:
        return []
    if p["phase"] == "arbeit":
        lang = p["runde"] % 4 == 0
        p.update(phase="pause", bis=jetzt + (POMO_LANG if lang else POMO_PAUSE))
        msg = "Pomodoro %d geschafft! %s Minuten Pause." % (p["runde"], 15 if lang else 5)
    else:
        p.update(phase="arbeit", runde=p["runde"] + 1, bis=jetzt + POMO_ARBEIT)
        msg = "Pause vorbei - Runde %d, 25 Minuten fokussiert!" % p["runde"]
    d["pomodoro"] = p
    speichern(d)
    return [(msg, True)]


def _dauer(zahl, einheit):
    z = zahl.lower().replace(",", ".")
    wert = {"einer": 1.0, "einem": 1.0, "ein": 1.0, "eine": 1.0, "einer halben": 0.5, "halbe": 0.5}.get(z)
    if wert is None:
        wert = float(z)
    e = einheit.lower()
    if e in ("s", "m", "h"):
        return wert * {"s": 1, "m": 60, "h": 3600}[e]
    for k, v in EINHEIT:
        if len(k) > 1 and e.startswith(k):
            return wert * v
    return None


def _wie_lange(sek):
    sek = int(round(sek))
    if sek < 90:
        return "%d Sekunden" % sek
    if sek < 5400:
        return "%d Minuten" % round(sek / 60)
    return "%s Stunden" % ("%.1f" % (sek / 3600)).replace(".0", "").replace(".", ",")


def frage_marti(text, timeout=300):
    r = urllib.request.Request(MARTI_URL, data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return (json.loads(f.read()).get("antwort", "") or "").strip() or "Dazu habe ich nichts."


def verarbeite(text, jetzt=None):
    """(antwort, quelle) wenn der Text ein direkter Befehl ist, sonst None. quelle: 'lokal' oder 'marti'."""
    jetzt = jetzt or time.time()
    t = text.strip()
    f = t.lower()
    # --- Marti ---
    m = re.match(r"^\s*@?(marti|martin)\b[\s,:!\-]*(.*)$", t, re.I | re.S)
    if m:
        rest = m.group(2).strip()
        if not rest:
            return "Ja? Schreib mir: \"Marti, <Frage>\" - dann frage ich ihn für dich.", "lokal"
        try:
            return frage_marti(rest), "marti"
        except Exception as e:  # noqa: BLE001
            return "Marti ist gerade nicht erreichbar (%s)." % type(e).__name__, "lokal"
    # --- Erinnerungen anzeigen / loeschen ---
    if re.match(r"^(meine )?(erinnerungen|timer|was steht an)\??$", f):
        d = laden()
        zeilen = []
        for e in d["erinnerungen"]:
            zeilen.append("%s - %s" % (time.strftime("%H:%M" if e["zeit"] - jetzt < 86400 else "%d.%m. %H:%M", time.localtime(e["zeit"])), e["text"]))
        if d.get("pomodoro"):
            p = d["pomodoro"]
            zeilen.append("Pomodoro Runde %d (%s) bis %s" % (p["runde"], p["phase"], time.strftime("%H:%M", time.localtime(p["bis"]))))
        return ("\n".join(zeilen) if zeilen else "Nichts offen."), "lokal"
    if re.search(r"\berinnerungen?\b.*\b(l[oö]sch|leer|weg)|\b(l[oö]sch|alle)\w*\b.*\berinnerungen?\b", f):
        d = laden()
        n = len(d["erinnerungen"])
        d["erinnerungen"] = []
        speichern(d)
        return "%d Erinnerung(en) gelöscht." % n, "lokal"
    # --- Insider / Gedaechtnis des Pets ---
    if re.search(r"\b(was wei(ss|ß)t du (alles )?(ueber|über) (mich|uns)|unsere insider|insider anzeigen)\b", f):
        try:
            with open(os.path.join(os.environ.get("PETCHAT_CONF", os.path.expanduser("~/.config/pet-chat")), "gedaechtnis.json")) as fh:
                ins = json.load(fh).get("insider", [])
        except (OSError, ValueError):
            ins = []
        return ("Das habe ich mir gemerkt:\n- " + "\n- ".join(ins)) if ins else "Noch nichts - wir müssen mehr quatschen!", "lokal"
    if re.search(r"\b(vergiss|l[oö]sch\w*)\b.*\binsider\b", f):
        pfad = os.path.join(os.environ.get("PETCHAT_CONF", os.path.expanduser("~/.config/pet-chat")), "gedaechtnis.json")
        try:
            with open(pfad) as fh:
                d = json.load(fh)
            d["insider"] = []
            with open(pfad, "w") as fh:
                json.dump(d, fh, ensure_ascii=False, indent=1)
        except (OSError, ValueError):
            pass
        return "Insider vergessen - Neustart im Kopf.", "lokal"
    # --- Pomodoro ---
    if re.match(r"^pomodoro\b", f):
        d = laden()
        if re.search(r"\b(stop|stopp|aus|ende|beenden)\b", f):
            d.pop("pomodoro", None)
            speichern(d)
            return "Pomodoro beendet.", "lokal"
        d["pomodoro"] = {"phase": "arbeit", "runde": 1, "bis": jetzt + POMO_ARBEIT}
        speichern(d)
        return "Pomodoro läuft: 25 Minuten fokussiert arbeiten, dann sag ich Bescheid.", "lokal"
    # --- Pausen-Coach ---
    if re.match(r"^(pausen|pausen-coach|pausencoach)\s*(an|aus)\b", f):
        an = "an" in f.split()[-1] or f.rstrip().endswith(" an")
        try:
            from einstellungen import Settings
            Settings().set("pet_pause", an)
        except Exception:  # noqa: BLE001
            return "Konnte den Schalter nicht setzen.", "lokal"
        return ("Pausen-Coach an: nach 50 Minuten Dauerarbeit stupse ich dich." if an else "Pausen-Coach aus."), "lokal"
    # --- Timer ---
    m = re.search(r"\btimer\b(?:\s+(?:auf|f[uü]r|von))?\s+(\d+(?:[.,]\d+)?)\s*(sek\w*|min\w*|std\w*|stunde\w*|s|m|h)\b", f)
    if m:
        sek = _dauer(m.group(1), m.group(2))
        if sek:
            hinzu(jetzt + sek, "Timer (%s) ist abgelaufen!" % _wie_lange(sek))
            return "Timer läuft: %s." % _wie_lange(sek), "lokal"
    # --- Erinnerung in X ---
    m = re.search(r"\berinner\w*\s+mich\s+in\s+(\d+(?:[.,]\d+)?|einer halben|einer|einem|eine halbe)\s*(sek\w*|min\w*|std\w*|stunde\w*|s|m|h)\b\s*(?:an|daran,?|dass|:|-)?\s*(.*)$", t, re.I | re.S)
    if m:
        sek = _dauer(m.group(1), m.group(2))
        if sek:
            was = m.group(3).strip(" .!") or "Erinnerung!"
            hinzu(jetzt + sek, was)
            return "Mach ich - in %s: %s" % (_wie_lange(sek), was), "lokal"
    # --- Erinnerung um HH:MM ---
    m = re.search(r"\berinner\w*\s+mich\s+(heute\s+|morgen\s+)?(?:um|gegen)\s+(\d{1,2})(?:[:.](\d{2}))?\s*(?:uhr)?\s*(?:an|daran,?|dass|:|-)?\s*(.*)$", t, re.I | re.S)
    if m:
        h, mi = int(m.group(2)), int(m.group(3) or 0)
        if h < 24 and mi < 60:
            ziel = datetime.datetime.fromtimestamp(jetzt).replace(hour=h, minute=mi, second=0, microsecond=0)
            if (m.group(1) or "").strip().lower() == "morgen":
                ziel += datetime.timedelta(days=1)
            elif ziel.timestamp() <= jetzt:
                ziel += datetime.timedelta(days=1)
            was = m.group(4).strip(" .!") or "Erinnerung!"
            hinzu(ziel.timestamp(), was)
            return "Alles klar, %s um %02d:%02d: %s" % ("morgen" if ziel.date() > datetime.date.fromtimestamp(jetzt) else "heute", h, mi, was), "lokal"
    return None


if __name__ == "__main__":
    import sys
    r = verarbeite(" ".join(sys.argv[1:]))
    print(r if r else "(kein Befehl)")
