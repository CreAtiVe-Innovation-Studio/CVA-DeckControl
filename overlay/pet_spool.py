"""Briefkasten fuer das Pet: JEDES Programm kann dem Pet etwas sagen lassen, ohne die Sprechdatei zu ueberschreiben.
Nachrichten landen als Dateien in ~/.config/jahreszeit/pet-spool/ und werden vom Pet-Statuswaechter (pet_status.py) der
Reihe nach ausgegeben (Mindestabstand, '!' = wichtig -> Pet guckt hinter dem Fenster hervor).
Aufruf:  pet_say.py [-w] "Text"      (-w = wichtig).   Python:  from pet_spool import sag; sag("Text", wichtig=True)"""
import json
import os
import time

SPOOL = os.path.expanduser("~/.config/jahreszeit/pet-spool")


def sag(text, wichtig=False, quelle=""):
    text = " ".join(str(text).split())[:200]
    if not text:
        return False
    try:
        os.makedirs(SPOOL, exist_ok=True)
        name = "%.3f_%d.json" % (time.time(), os.getpid())
        tmp = os.path.join(SPOOL, "." + name)
        with open(tmp, "w") as f:
            json.dump({"text": text, "wichtig": bool(wichtig), "quelle": quelle}, f)
        os.replace(tmp, os.path.join(SPOOL, name))
        return True
    except OSError:
        return False


def abholen(maximal=20):
    """Liest und loescht die wartenden Nachrichten (aelteste zuerst): [(wichtig, text)]."""
    res = []
    try:
        namen = sorted(n for n in os.listdir(SPOOL) if n.endswith(".json") and not n.startswith("."))
    except OSError:
        return res
    for n in namen[:maximal]:
        pfad = os.path.join(SPOOL, n)
        try:
            with open(pfad) as f:
                d = json.load(f)
            res.append((bool(d.get("wichtig")), str(d.get("text", ""))))
        except (OSError, ValueError):
            pass
        try:
            os.remove(pfad)
        except OSError:
            pass
    return res
