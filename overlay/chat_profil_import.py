#!/usr/bin/env python3
"""Uebernimmt aus Open WebUI (Erinnerungen) NUR die Eintraege zu Denk-, Lern- und Arbeitsweise in
~/.config/pet-chat/ueber_mich.md. Der Pet-Chat gibt dem Modell diese Datei als Hintergrund mit ("wie du denkst").
Alles andere (Privates, Projekte) bleibt draussen. Die Datei ist frei editierbar; nochmal importieren: --neu.
Aufruf: chat_profil_import.py [--neu] [--db PFAD]"""
import argparse
import os
import sqlite3
import sys

DB = os.environ.get("OPENWEBUI_DB", "")   # Pfad zur webui.db von Open WebUI (oder --db PFAD)
ZIEL = os.path.join(os.environ.get("PETCHAT_CONF") or os.path.expanduser("~/.config/pet-chat"), "ueber_mich.md")
STICHWORTE = ("Kognitives Profil", "Lernprofil", "Arbeitsweise", "Reagiert auf Ineffizienz", "Arbeitsstil")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--neu", action="store_true")
    ap.add_argument("--db", default=DB)
    a = ap.parse_args()
    if not a.db:
        sys.exit("Pfad zur Open-WebUI-Datenbank angeben: --db PFAD oder Umgebungsvariable OPENWEBUI_DB")
    if os.path.exists(ZIEL) and not a.neu:
        print("Existiert schon:", ZIEL, "(mit --neu ueberschreiben)")
        return
    try:
        db = sqlite3.connect("file:%s?mode=ro" % a.db, uri=True)
        rows = [r[0] for r in db.execute("select content from memory order by updated_at desc")]
    except sqlite3.Error as e:
        sys.exit("Open-WebUI-Datenbank nicht lesbar: %s" % e)
    auswahl, gesehen = [], set()
    for c in rows:
        kopf = c.split("\n")[0]
        if any(kopf.startswith(s) for s in STICHWORTE):
            schluessel = kopf[:40].lower()
            if schluessel not in gesehen:
                gesehen.add(schluessel)
                auswahl.append(c.strip())
    os.makedirs(os.path.dirname(ZIEL), exist_ok=True)
    with open(ZIEL, "w") as f:
        f.write("# Ueber mich: so denke und arbeite ich\n"
                "<!-- Aus Open-WebUI-Erinnerungen uebernommen (nur Denk-/Lern-/Arbeitsweise). Frei editierbar; der Pet-Chat liest "
                "diese Datei als Hintergrund und zaehlt sie nicht auf. -->\n\n")
        for c in auswahl:
            f.write("- " + c.replace("\n", "\n  ") + "\n\n")
    print("%d Eintraege nach %s geschrieben." % (len(auswahl), ZIEL))
    for c in auswahl:
        print("  -", c.split("\n")[0][:70])


if __name__ == "__main__":
    main()
