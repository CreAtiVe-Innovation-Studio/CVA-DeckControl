#!/usr/bin/env python3
"""Regressionstest fuer das Overlay (laeuft ohne Display-Zugriff, nur CPU, kein VRAM).

  python3 test_regression.py          prueft alles, Exit-Code 1 bei Abweichung
  python3 test_regression.py --neu    schreibt die Referenzbilder neu (nur nach bewusster optischer Aenderung!)

Geprueft wird:
  1. Bilder: Winter- und Herbstszene gegen referenz/*.png (feste Zufallszahlen, feste Uhr)
  2. Tuning: fehlerhafte Werte fallen auf den Standard zurueck, Hot-Reload erkennt Aenderungen
  3. Leistungsbudget: Stufe sinkt bei Dauerlast, steigt erst nach langer Ruhe, kein Flattern
  4. Haufen: Pile.add erhaelt die Masse (Summe der Hoehen = Menge * PILE_SPREAD)
"""
import json
import os
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
REF = os.path.join(HIER, "referenz")
SZENEN = (("winter", "winter", 0), ("herbst", "herbst", 0), ("winter_leicht", "winter", 1))   # (Name, Jahreszeit, Qualitaetsstufe)
MAX_MITTEL = 0.004     # mittlere Abweichung je Farbkanal (0..255); das Rendern ist deterministisch, schon
MAX_ANTEIL = 0.00005   # ein fehlendes Glitzerpunkt-Dutzend wird bemerkt

fehler = []


def pruefe(name, ok, info=""):
    print(("  ok    " if ok else "  FEHLER ") + name + ((" - " + info) if info and not ok else ""))
    if not ok:
        fehler.append(name)


def bild_pruefen(neu):
    from PIL import Image, ImageChops
    import test_zeichnen
    os.makedirs(REF, exist_ok=True)
    for s, jz, q in SZENEN:
        pfad = os.path.join(REF, "%s.png" % s)
        surf = test_zeichnen.rendern(jz, qual=q)
        tmp = os.path.join(tempfile.gettempdir(), "regression_%s_%d.png" % (s, os.getpid()))
        surf.write_to_png(tmp)
        try:
            if neu or not os.path.exists(pfad):
                os.replace(tmp, pfad)
                print("  Referenz geschrieben:", pfad)
                continue
            a, b = Image.open(pfad).convert("RGBA"), Image.open(tmp).convert("RGBA")
            if a.size != b.size:
                pruefe("Bild %s: Groesse" % s, False, "%s != %s" % (a.size, b.size))
                continue
            d = ImageChops.difference(a, b)
            hist = d.histogram()
            summe = sum(v * (i % 256) for i, v in enumerate(hist))
            mittel = summe / (a.size[0] * a.size[1] * 4)
            grob = sum(1 for p in d.convert("L").getdata() if p > 24) / (a.size[0] * a.size[1])
            pruefe("Bild %s (mittel %.3f, grob %.4f)" % (s, mittel, grob),
                   mittel <= MAX_MITTEL and grob <= MAX_ANTEIL,
                   "weicht ab: Referenz referenz/%s.png, Ist %s" % (s, tmp))
            if mittel <= MAX_MITTEL and grob <= MAX_ANTEIL:
                os.remove(tmp)
        finally:
            if os.path.exists(tmp) and (neu or False):
                os.remove(tmp)


def tuning_pruefen():
    import tuning
    with tempfile.TemporaryDirectory() as d:
        tuning.TUNING_PATH = os.path.join(d, "tuning.json")
        tuning.CONF_DIR = d
        t = tuning.Tuning()
        pruefe("Tuning: Standarddatei angelegt", os.path.exists(tuning.TUNING_PATH))
        pruefe("Tuning: Standardwert", t.schnee_aufbau == 3.0 and t.kristalle is True)
        with open(tuning.TUNING_PATH, "w") as f:
            json.dump({"schnee_aufbau": "kaputt", "kristalle": False, "regen_max": 100, "qualitaet": 1}, f)
        os.utime(tuning.TUNING_PATH, (1, os.path.getmtime(tuning.TUNING_PATH) + 5))
        pruefe("Tuning: Hot-Reload erkennt Aenderung", t.poll() is True)
        pruefe("Tuning: falscher Typ -> Standard", t.schnee_aufbau == 3.0)
        pruefe("Tuning: gueltige Werte uebernommen", t.kristalle is False and t.regen_max == 100 and t.qualitaet == "1")
        with open(tuning.TUNING_PATH, "w") as f:
            f.write("{ kaputtes json")
        os.utime(tuning.TUNING_PATH, (1, os.path.getmtime(tuning.TUNING_PATH) + 5))
        pruefe("Tuning: kaputte Datei -> alte Werte bleiben", t.poll() is False and t.regen_max == 100)


def budget_pruefen():
    from tuning import Budget
    b = Budget(1 / 60.0)
    jetzt = 1000.0
    for _ in range(600):   # 10 s Dauerlast: 14 ms bei 16,7 ms Bildzeit -> weit ueber 55 % Budget
        jetzt += 1 / 60.0
        b.messen(0.010, 0.004, jetzt)
    pruefe("Budget: Dauerlast senkt die Stufe", b.stufe >= 1, "Stufe %d" % b.stufe)
    stufe = b.stufe
    for _ in range(300):   # 5 s Ruhe: darf noch nicht steigen (30 s Wartezeit)
        jetzt += 1 / 60.0
        b.messen(0.001, 0.001, jetzt)
    pruefe("Budget: kurze Ruhe aendert nichts", b.stufe == stufe)
    for _ in range(60 * 40):   # 40 s Ruhe: darf wieder hoch (Stufe sinkt)
        jetzt += 1 / 60.0
        b.messen(0.001, 0.001, jetzt)
    pruefe("Budget: lange Ruhe stellt Qualitaet wieder her", b.stufe < stufe)
    c = Budget(1 / 60.0)
    j = 0.0
    for i in range(60 * 120):   # abwechselnd Last/Ruhe im Sekundentakt: darf nicht pendeln
        j += 1 / 60.0
        c.messen(0.012 if (i // 60) % 2 else 0.001, 0.0, j)
    pruefe("Budget: Wechsellast flattert nicht ueber Stufe 2", c.stufe <= 2)


def haufen_pruefen():
    import jahreszeit as J
    p = J.Pile(400, 22)
    mitte = len(p.h) // 2
    p.add(mitte, 1.0, (1, 1, 1))
    pruefe("Haufen: Masse bleibt erhalten (%.3f)" % sum(p.h), abs(sum(p.h) - J.PILE_SPREAD) < 1e-6)


def main():
    neu = "--neu" in sys.argv
    print("Bilder")
    bild_pruefen(neu)
    if not neu:
        print("Tuning")
        tuning_pruefen()
        print("Leistungsbudget")
        budget_pruefen()
        print("Haufen")
        haufen_pruefen()
    if fehler:
        print("\n%d Fehler: %s" % (len(fehler), ", ".join(fehler)))
        return 1
    print("\nalles in Ordnung")
    return 0


if __name__ == "__main__":
    sys.exit(main())
