#!/usr/bin/env python3
"""Mini-Spiele im Pet-Chat (ohne Sprachmodell, sofort): Quiz (5 Fragen, je Figur eigene Themen), Galgenmaennchen, Zahlenraten, Wuerfel/Muenze.
Start: "quiz", "galgenmaennchen", "zahlenraten", "spiel" (Auswahl), "wuerfel", "muenze", "highscore". Beenden: "stop".
Der Spielstand steckt im Gespraech (chat["spiel"]); Bestwerte in ~/.config/pet-chat/gedaechtnis.json. Jede Figur kommentiert in ihrem Ton."""
import json
import os
import random
import re
import unicodedata

CONF_DIR = os.environ.get("PETCHAT_CONF", os.path.expanduser("~/.config/pet-chat"))
GED = os.path.join(CONF_DIR, "gedaechtnis.json")

FLAIR = {   # start, richtig, falsch, ende
    "b757": ("Willkommen an Bord! Anschnallen, die Quizrunde startet.", ["Korrekt, Kapitän!", "Sauber gelandet!", "Richtig - Rückenwind!"], ["Leichte Turbulenzen...", "Knapp daneben, wir kreisen noch mal."], "Landung eingeleitet"),
    "b25": ("Ruhig und stetig, los geht's.", ["Stimmt, zuverlässig wie immer!", "Genau richtig."], ["Nicht ganz, aber kein Grund zur Eile.", "Hm, daneben."], "Zurück zur Basis"),
    "corsair": ("Yeehaw, Spielzeit!", ["Yeehaw, richtig!", "Volltreffer!"], ["Autsch, daneben!", "Mal sehen, ob die nächste klappt!"], "Das war ein Ritt"),
    "bf109": ("Aufgabe verstanden. Beginnen wir.", ["Richtig. Präzise.", "Korrekt."], ["Falsch. Konzentration.", "Nicht korrekt."], "Einsatz beendet"),
    "extra330": ("Looping gefällig? Erst ein Quiz!", ["Wheee, richtig!", "Genau, nochmal!"], ["Huch, daneben - Rolle rückwärts!", "Knapp vorbei!"], "Das war knapp"),
    "minecraft": ("Zeit für eine Runde Wissens-Mining!", ["Diamant! Richtig!", "Block gefunden - stimmt!"], ["Nur Kies... leider falsch.", "Creeper! Falsch."], "Höhle verlassen"),
    "fortnite": ("Loot Time! Quiz-Runde incoming.", ["Victory! Richtig!", "Eliminiert - die Frage!"], ["Storm erwischt dich - falsch!", "Daneben geschossen!"], "Game over"),
    "jarvis": ("Quiz-Protokoll initialisiert.", ["Korrekt. Wohlbefinden gestiegen.", "Antwort verifiziert."], ["Antwort inkorrekt.", "Abweichung festgestellt."], "Protokoll beendet"),
}
ALLG = [
    ("Wie heisst die Hauptstadt von Australien?", ["canberra"]), ("Wie viele Planeten hat unser Sonnensystem?", ["8", "acht"]),
    ("Welches Element hat das chemische Symbol Au?", ["gold"]), ("Wer malte die Mona Lisa?", ["leonardo", "da vinci", "vinci"]),
    ("Wie viele Minuten hat ein Tag?", ["1440"]), ("Welcher ist der groesste Ozean der Erde?", ["pazifik", "pazifische", "stiller ozean"]),
    ("Wie heisst der hoechste Berg der Erde?", ["everest"]), ("In welchem Land steht der Eiffelturm?", ["frankreich"]),
    ("Wie viele Beine hat eine Spinne?", ["8", "acht"]), ("Welches Gas atmen Pflanzen aus?", ["sauerstoff"]),
    ("Wie heisst die Hauptstadt von Kanada?", ["ottawa"]), ("Welches Tier ist das schnellste an Land?", ["gepard"]),
    ("Wie viele Bundeslaender hat Deutschland?", ["16", "sechzehn"]), ("Wie heisst der laengste Fluss Deutschlands?", ["rhein"]),
    ("Was ist 12 mal 12?", ["144"]), ("Welcher Planet ist der Sonne am naechsten?", ["merkur"]),
    ("Wie nennt man ein Dreieck mit drei gleich langen Seiten?", ["gleichseitig"]), ("Wie viele Saiten hat eine normale Gitarre?", ["6", "sechs"]),
]
THEMA = {
    "flug": [("Wie nennt man die Strecke, auf der ein Flugzeug startet und landet?", ["piste", "startbahn", "landebahn", "rollbahn"]),
             ("Wie heisst das Fluggeraet, das senkrecht starten kann und Rotoren hat?", ["hubschrauber", "helikopter"]),
             ("Welche Firma baut die Boeing 757?", ["boeing"]), ("Wie viele Triebwerke hat eine B-25 Mitchell?", ["2", "zwei"]),
             ("Wie heisst das Seitenruder am Flugzeug-Heck? Es sitzt an der ...", ["seitenleitwerk", "flosse"]),
             ("Wie nennt man die Querruder-Drehung um die Laengsachse?", ["rolle", "rollen", "roll"]),
             ("Wer flog 1927 als erster allein non-stop ueber den Atlantik? (Nachname)", ["lindbergh"]),
             ("Wie heisst der groesste Flughafen Deutschlands?", ["frankfurt"])],
    "minecraft": [("Wie heisst das gruene Monster, das explodiert?", ["creeper"]), ("Aus welchem Erz stellt man die besten klassischen Werkzeuge ausser Netherit her?", ["diamant"]),
                  ("In welcher Dimension findet man Ghasts?", ["nether"]), ("Wie viele Bloecke hoch ist ein Enderman ungefaehr? (Zahl)", ["3", "drei"]),
                  ("Was baut man aus 4 Holzbrettern?", ["werkbank", "crafting table", "arbeitstisch"]), ("Wie heisst der Boss im End?", ["enderdrache", "ender drache", "enderdragon", "drache"])],
    "fortnite": [("Wie nennt man den Spielmodus, bei dem nur einer gewinnt?", ["battle royale", "royale", "br"]), ("Wie heisst das Gleitgeraet nach dem Absprung vom Battle Bus?", ["gleiter", "fallschirm", "glider"]),
                 ("Wie nennt man die schrumpfende Zone?", ["sturm", "storm"]), ("Wie viele Spieler sind klassisch in einer Runde? (ungefaehr, 100)", ["100", "hundert"])],
    "jarvis": [("Wie heisst Tony Starks KI in den Iron-Man-Filmen?", ["jarvis"]), ("Wofuer steht KI?", ["kuenstliche intelligenz", "künstliche intelligenz"]),
               ("Wie nennt man die kleinste Einheit digitaler Information?", ["bit"]), ("Wie viele Bit hat ein Byte?", ["8", "acht"])],
}
GALGEN = ["flugzeug", "landebahn", "wolkenkratzer", "schmetterling", "gewitter", "regenschirm", "bibliothek", "schokolade", "computer",
          "tastatur", "bildschirm", "kaffeetasse", "sternschnuppe", "laubhaufen", "schneemann", "kopfhoerer", "fahrrad", "leuchtturm", "pinguin"]


def _norm(t):
    t = t.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", t).strip()


def _flair(theme):
    return FLAIR.get(theme) or FLAIR["jarvis"]


def _thema_fragen(theme):
    if theme in ("b757", "b25", "corsair", "bf109", "extra330"):
        return THEMA["flug"]
    return THEMA.get(theme, [])


def _best_lesen():
    try:
        with open(GED) as f:
            return json.load(f).get("spiele", {})
    except (OSError, ValueError):
        return {}


def _best_setzen(schluessel, wert):
    try:
        os.makedirs(CONF_DIR, exist_ok=True)
        try:
            with open(GED) as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        sp = d.setdefault("spiele", {})
        alt = sp.get(schluessel)
        if alt is None or wert > alt:
            sp[schluessel] = wert
            tmp = GED + ".tmp"
            with open(tmp, "w") as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
            os.replace(tmp, GED)
            return True
    except OSError:
        pass
    return False


def _galgen_text(sp):
    zeige = " ".join(c.upper() if c in sp["geraten"] else "_" for c in sp["wort"])
    return "%s   (Fehler %d/%d%s)" % (zeige, sp["fehler"], sp["max"], ", falsch: " + " ".join(sorted(c.upper() for c in sp["geraten"] if c not in sp["wort"])) if sp["fehler"] else "")


def _naechste_frage(sp, theme):
    sp["nr"] += 1
    f, a = sp["fragen"][sp["nr"] - 1]
    sp["richtig_antworten"] = a
    return "Frage %d/%d: %s" % (sp["nr"], len(sp["fragen"]), f)


def verarbeite(chat, text, theme):
    """(antwort, 'lokal') wenn der Text zu einem Spiel gehoert, sonst None. Aendert chat["spiel"] direkt."""
    t = text.strip()
    f = _norm(t)
    sp = chat.get("spiel")
    flair = _flair(theme)
    # --- Beenden ---
    if sp and re.match(r"^(stop|stopp|ende|aufhoeren|abbrechen|beenden|schluss)\b", f):
        chat["spiel"] = None
        return "%s. Bis zur nächsten Runde!" % flair[3], "lokal"
    # --- laufendes Spiel ---
    if sp and sp["art"] == "quiz":
        if re.match(r"^(weiss nicht|keine ahnung|passen|skip|weiter)\b", f):
            ok = False
            text_ans = "Weiter. Die Antwort wäre gewesen: %s." % sp["richtig_antworten"][0]
        else:
            ok = any(re.search(r"(^| )" + re.escape(_norm(a)) + r"( |$)", f) for a in sp["richtig_antworten"])
            text_ans = random.choice(flair[1]) if ok else "%s Gesucht war: %s." % (random.choice(flair[2]), sp["richtig_antworten"][0])
        if ok:
            sp["punkte"] += 1
        if sp["nr"] >= len(sp["fragen"]):
            punkte, gesamt = sp["punkte"], len(sp["fragen"])
            neu = _best_setzen("quiz_best", punkte)
            chat["spiel"] = None
            return "%s\nErgebnis: %d von %d%s. Nochmal? Sag \"quiz\"." % (text_ans, punkte, gesamt, " - neuer Bestwert!" if neu and punkte >= 3 else ""), "lokal"
        return text_ans + "\n" + _naechste_frage(sp, theme), "lokal"
    if sp and sp["art"] == "galgen":
        g = re.sub(r"[^a-z]", "", f)
        if not g:
            return "Ein Buchstabe oder das ganze Wort, bitte.", "lokal"
        if len(g) > 1:
            if g == sp["wort"]:
                chat["spiel"] = None
                return "%s Das Wort war: %s" % (random.choice(flair[1]), sp["wort"].upper()), "lokal"
            sp["fehler"] += 1
        elif g in sp["geraten"]:
            return "Den hattest du schon. " + _galgen_text(sp), "lokal"
        else:
            sp["geraten"].append(g)
            if g not in sp["wort"]:
                sp["fehler"] += 1
        if all(c in sp["geraten"] for c in sp["wort"]):
            chat["spiel"] = None
            return "%s Gelöst: %s (mit %d Fehlern)" % (random.choice(flair[1]), sp["wort"].upper(), sp["fehler"]), "lokal"
        if sp["fehler"] >= sp["max"]:
            chat["spiel"] = None
            return "%s Verloren - das Wort war: %s" % (random.choice(flair[2]), sp["wort"].upper()), "lokal"
        return _galgen_text(sp), "lokal"
    if sp and sp["art"] == "raten":
        m = re.search(r"\d+", f)
        if not m:
            return "Eine Zahl zwischen 1 und 100, bitte.", "lokal"
        n = int(m.group())
        sp["versuche"] += 1
        if n == sp["zahl"]:
            chat["spiel"] = None
            neu = _best_setzen("raten_best", 100 - sp["versuche"])
            return "%s Die Zahl war %d - geschafft in %d Versuchen%s." % (random.choice(flair[1]), n, sp["versuche"], " (Bestwert!)" if neu else ""), "lokal"
        if sp["versuche"] >= 7:
            chat["spiel"] = None
            return "%s Die Zahl war %d." % (random.choice(flair[2]), sp["zahl"]), "lokal"
        return "%s (Versuch %d/7)" % ("Höher!" if n < sp["zahl"] else "Tiefer!", sp["versuche"]), "lokal"
    # --- neues Spiel ---
    if re.match(r"^(quiz|quizrunde|stell mir (eine )?(quiz)?frage)\b", f):
        fragen = random.sample(ALLG, 3) + random.sample(_thema_fragen(theme), min(2, len(_thema_fragen(theme))))
        if len(fragen) < 5:
            fragen += random.sample([q for q in ALLG if q not in fragen], 5 - len(fragen))
        random.shuffle(fragen)
        chat["spiel"] = {"art": "quiz", "nr": 0, "punkte": 0, "fragen": fragen, "richtig_antworten": []}
        return flair[0] + "\n" + _naechste_frage(chat["spiel"], theme) + "\n(\"weiter\" = überspringen, \"stop\" = beenden)", "lokal"
    if re.match(r"^(galgen\w*|hangman)\b", f):
        chat["spiel"] = {"art": "galgen", "wort": random.choice(GALGEN), "geraten": [], "fehler": 0, "max": 7}
        return "Galgenmännchen! Rate Buchstaben oder das ganze Wort.\n" + _galgen_text(chat["spiel"]), "lokal"
    if re.match(r"^(zahlenraten|zahl raten|raten)\b", f):
        chat["spiel"] = {"art": "raten", "zahl": random.randint(1, 100), "versuche": 0}
        return "Ich denke an eine Zahl von 1 bis 100. Du hast 7 Versuche!", "lokal"
    if re.match(r"^(wuerfel\w*|wuerfle|wurf)\b", f):
        return "Gewürfelt: %d" % random.randint(1, 6), "lokal"
    if re.match(r"^(muenze|kopf oder zahl)\b", f):
        return random.choice(["Kopf!", "Zahl!"]), "lokal"
    if re.match(r"^(highscore|bestwerte?|spielstand)\b", f):
        b = _best_lesen()
        if not b:
            return "Noch keine Bestwerte - spiel eine Runde!", "lokal"
        zeilen = []
        if "quiz_best" in b:
            zeilen.append("Quiz: %d/5" % b["quiz_best"])
        if "raten_best" in b:
            zeilen.append("Zahlenraten: in %d Versuchen" % (100 - b["raten_best"]))
        return "Deine Bestwerte - " + ", ".join(zeilen), "lokal"
    if re.match(r"^(spiel\w*|lass uns (was )?spielen|langweilig)\b", f):
        return "Worauf hast du Lust? Sag: quiz, galgenmännchen, zahlenraten, würfel, münze oder highscore.", "lokal"
    return None
