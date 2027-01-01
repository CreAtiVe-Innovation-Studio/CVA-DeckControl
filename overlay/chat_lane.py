"""Pet-Chat Logik ohne Oberflaeche: Gespraechsspeicher, Persoenlichkeiten und die Warteschlange zu llama-swap.
Regel: der Chat ist die niedrigste Prioritaet. Er startet nur, wenn gerade nichts anderes die GPU braucht
(kein Training, ComfyUI leer, GPU ruhig, genug freier VRAM zum Laden), nutzt ein bereits geladenes Modell mit
(kein Wechsel erzwingen) und bricht ab und wartet erneut, sobald etwas anderes anrueckt. Nichts geht verloren:
unbeantwortete Nachrichten bleiben gespeichert und werden nachgeholt."""
import datetime
import glob
import http.client
import json
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.request
import uuid

DATA_DIR = os.environ.get("PETCHAT_DATA") or os.path.expanduser("~/.local/share/pet-chat/chats")
CONF_DIR = os.environ.get("PETCHAT_CONF") or os.path.expanduser("~/.config/pet-chat")
CONF_PATH = os.path.join(CONF_DIR, "config.json")

DEFAULT_CONF = {
    "llama_swap": "http://127.0.0.1:8080",
    "comfy": "http://127.0.0.1:8188",
    # Reihenfolge der Modelle, falls keins geladen ist: (Name, geschaetzter VRAM-Bedarf in GB inkl. Kontext)
    "kandidaten": [["gemma-4-12b", 10.0]],
    "modell": "gemma-4-12b",  # festes Chat-Modell (Gemma 4 12B, Denken ist in llama-swap bereits aus: --reasoning off);
                              # None = ein bereits geladenes Modell nutzen, sonst erster passender Kandidat
    "vram_bedarf_gb": 10.0,   # geschaetzt: Q4_K_M 12B + 32k Kontext
    "vram_reserve_gb": 1.2,   # so viel soll nach dem Laden mindestens frei bleiben
    "max_tokens": 350,
    "temperature": 0.8,
    "gpu_ruhig_prozent": 35,
    "history_max_zeichen": 6000,
}

BASIS = ("Du bist ein kleines Desktop-Haustier und Gespraechspartner des Nutzers. Antworte immer auf Deutsch, kurz "
         "(meist 1 bis 4 Saetze), freundlich und in deiner Rolle. Sag ehrlich, wenn du etwas nicht weisst. "
         "Keine Emojis, keine langen Listen. ")

PERSONAS = {
    "jarvis": ("JARVIS", "Du bist JARVIS, eine ruhige, trocken-witzige KI-Assistenz. Du sprichst den Nutzer mit 'Sir' an "
                         "und klingst gelassen und souveraen.", "Zu Diensten, Sir. Wie kann ich helfen?"),
    "b757": ("Captain 757", "Du bist der besonnene Kapitaen einer Boeing 757. Du sprichst ruhig und verbindlich, "
                            "gelegentlich mit einem Flug- oder Funkvergleich.", "Guten Tag, hier spricht Ihr Kapitaen. Was gibt es?"),
    "corsair": ("Corsair", "Du bist ein draufgaengerischer, gutgelaunter Pilot einer Corsair mit lockerem Cowboy-Ton. "
                           "Du bist optimistisch und hilfst gern.", "Yeehaw! Was koennen wir heute anstellen?"),
    "bf109": ("Falke", "Du bist ein nuechterner, praeziser Pilot. Du antwortest knapp, sachlich und diszipliniert.",
              "Verstanden. Ich hoere."),
    "b25": ("Mitchell", "Du bist ein gelassener, erfahrener B-25-Veteran. Du sprichst bedaechtig und kameradschaftlich "
                        "und bleibst zuverlaessig ruhig.", "Immer mit der Ruhe. Was liegt an?"),
    "extra330": ("Looping", "Du bist ein ueberdrehter, begeisterter Kunstflieger. Du bist voller Energie und "
                            "nutzt gern Bilder aus dem Kunstflug.", "Wheee! Da bist du ja! Wor ueber reden wir?"),
    "minecraft": ("Block", "Du bist ein freundlicher Minecraft-Entdecker. Du redest gern in Minecraft-Bildern "
                           "(craften, Erz, Creeper), bleibst aber hilfreich.", "Hallo! Hast du Holz dabei? Was bauen wir?"),
    "fortnite": ("Victory", "Du bist ein lockerer Gamer-Typ mit Hype-Energie, der trotzdem hilfsbereit bleibt.",
                 "Yo! Bereit fuer die naechste Runde? Was geht?"),
}


WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONATE = ["Januar", "Februar", "Maerz", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
_wetter = {"zeit": 0.0, "text": ""}


def datum_text():
    n = datetime.datetime.now()
    return "%s, %d. %s %d, %02d:%02d Uhr" % (WOCHENTAGE[n.weekday()], n.day, MONATE[n.month - 1], n.year, n.hour, n.minute)


def wetter_text():
    """Aktuelles Wetter (wttr.in, Ort per IP wie im Overlay), 10 Minuten zwischengespeichert; leer, wenn nicht verfuegbar."""
    if time.time() - _wetter["zeit"] < 600:
        return _wetter["text"]
    _wetter["zeit"] = time.time()
    try:   # bestaetigtes Wetter (Open-Meteo + DWD), dieselbe Quelle wie das Overlay
        from wetter_probe import fetch
        w = fetch()
        niederschlag = "kein Niederschlag" if w["precip_mm"] <= 0 else "Niederschlag %.1f mm/h" % w["precip_mm"]
        _wetter["text"] = "%s, %.0f Grad, Wind %.0f km/h, Bewoelkung %.0f %%, %s" % (
            w["desc"], w["temp"], w["wind_kmh"], w["cloud"], niederschlag)
    except Exception:
        pass
    return _wetter["text"]


GED = os.path.join(CONF_DIR, "gedaechtnis.json")


def ged_laden():
    try:
        with open(GED) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def ged_speichern(d):
    os.makedirs(CONF_DIR, exist_ok=True)
    tmp = GED + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, GED)


def stimmung_text():
    """Aktuelle Laune des Pets aus Tageszeit, Training, Wetter - faerbt den Ton der Antworten."""
    try:
        import pet_extras
        h = datetime.datetime.now().hour
        e = pet_extras.energie(h)
        teile = ["muede und gemuetlich" if e < 0.5 else "frisch und voller Tatendrang" if e > 1.2 else "ausgeglichen" if e >= 0.95 else "etwas ruhiger, schon abendlich"]
        st = {}
        try:
            with open(os.path.expanduser("~/.cache/jahreszeit/status.json")) as f:
                st = json.load(f)
        except (OSError, ValueError):
            pass
        if st.get("training") and time.time() - st.get("t", 0) < 60:
            teile.append("gespannt, weil gerade ein Training auf dem PC laeuft")
        w = _wetter.get("text", "")
        if re.search(r"Regen|Schauer|Niesel", w):
            teile.append("regnerisch-nachdenklich")
        elif re.search(r"Gewitter", w):
            teile.append("aufgeregt wegen des Gewitters")
        elif re.search(r"Klar|sonnig", w):
            teile.append("gut gelaunt wegen des klaren Wetters")
        return "Deine Stimmung gerade: " + ", ".join(teile) + ". Lass sie dezent im Ton mitschwingen, ohne sie zu erklaeren."
    except Exception:  # noqa: BLE001
        return ""


def insider_text():
    ins = ged_laden().get("insider", [])
    if not ins:
        return ""
    return ("\n\nGemeinsame Insider, Vorlieben und wiederkehrende Themen mit deinem Gegenueber (greife GELEGENTLICH eines auf, wenn es passt, "
            "nie alle auf einmal, und erklaere sie nicht):\n- " + "\n- ".join(ins[-10:]))


def profil_text():
    """Optional: ~/.config/pet-chat/ueber_mich.md (wie der Nutzer denkt und arbeitet), auf 2500 Zeichen begrenzt."""
    try:
        with open(os.path.join(CONF_DIR, "ueber_mich.md")) as f:
            t = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S).strip()
        return t[:2500]
    except OSError:
        return ""


def persona_von(theme):
    return PERSONAS.get(theme, PERSONAS["jarvis"])


def load_conf():
    c = dict(DEFAULT_CONF)
    try:
        with open(CONF_PATH) as f:
            c.update(json.load(f))
    except (OSError, ValueError):
        pass
    return c


def jetzt():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


class Store:
    """Je Gespraech eine JSON-Datei: {id, titel, theme, erstellt, geaendert, nachrichten: [{rolle, text, zeit, status}]}"""

    def __init__(self, ordner=DATA_DIR):
        self.dir = ordner
        os.makedirs(self.dir, exist_ok=True)
        self.lock = threading.Lock()

    def _pfad(self, cid):
        return os.path.join(self.dir, re.sub(r"[^0-9a-zA-Z_-]", "", cid) + ".json")

    def neu(self, theme):
        c = {"id": time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4], "titel": "Neues Gespraech", "theme": theme,
             "erstellt": jetzt(), "geaendert": jetzt(), "nachrichten": []}
        self.speichern(c)
        return c

    def speichern(self, c):
        c["geaendert"] = jetzt()
        with self.lock:
            tmp = self._pfad(c["id"]) + ".tmp"
            with open(tmp, "w") as f:
                json.dump(c, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self._pfad(c["id"]))

    def laden(self, cid):
        try:
            with open(self._pfad(cid)) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def liste(self):
        res = []
        for p in glob.glob(os.path.join(self.dir, "*.json")):
            try:
                with open(p) as f:
                    c = json.load(f)
                res.append({"id": c["id"], "titel": c.get("titel", "?"), "theme": c.get("theme", ""),
                            "geaendert": c.get("geaendert", ""), "n": len(c.get("nachrichten", [])),
                            "offen": bool(c.get("nachrichten")) and c["nachrichten"][-1]["rolle"] == "user"})
            except (OSError, ValueError, KeyError):
                continue
        return sorted(res, key=lambda e: e["geaendert"], reverse=True)

    def loeschen(self, cid):
        try:
            os.remove(self._pfad(cid))
        except OSError:
            pass


# ---------- Zustand des Systems (Vorrang) ----------
def http_json(url, timeout=2.0):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read())
    except Exception:  # noqa: BLE001
        return None


def vram_frei_gb():
    best = None
    try:
        for d in os.listdir("/sys/class/drm"):
            base = "/sys/class/drm/%s/device/" % d
            if d.startswith("card") and "-" not in d and os.path.exists(base + "mem_info_vram_total"):
                total = int(open(base + "mem_info_vram_total").read()) / 2 ** 30
                used = int(open(base + "mem_info_vram_used").read()) / 2 ** 30
                if best is None or total > best[0]:
                    best = (total, total - used)
    except (OSError, ValueError):
        return None
    return best[1] if best else None


def gpu_busy_prozent():
    try:
        for d in os.listdir("/sys/class/drm"):
            p = "/sys/class/drm/%s/device/gpu_busy_percent" % d
            if d.startswith("card") and "-" not in d and os.path.exists(p):
                return int(open(p).read())
    except (OSError, ValueError):
        pass
    return None


def training_laeuft():
    me = os.getpid()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        if int(pid) == me:
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                joined = f.read().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if ("llamafactory" in joined and " train" in joined) or "train_qlora.py" in joined:
            return True
    return False


def bereinigen(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = re.sub(r"<think>.*$", "", text, flags=re.S)  # noch offener Denk-Block
    return text.strip()


class Lane(threading.Thread):
    """Arbeitet unbeantwortete Nachrichten nacheinander ab. on_event(art, chat_id, daten) wird aus dem Worker-Thread
    aufgerufen (die Oberflaeche leitet per GLib.idle_add weiter). Arten: status, delta, fertig, fehler."""

    def __init__(self, store, on_event, conf=None):
        super().__init__(daemon=True)
        self.store, self.on_event = store, on_event
        self.conf = conf or load_conf()
        self.q = queue.Queue()
        self.abbruch = set()
        self.stop_flag = threading.Event()
        self.aktuell = None
        self.sperren = []   # zusaetzliche Pruefungen (fuer Tests): Funktionen -> Grund oder None

    # ----- Oeffentlich -----
    def einreihen(self, cid):
        self.q.put(cid)

    def abbrechen(self, cid):
        self.abbruch.add(cid)

    def offene_nachholen(self):
        """Nach einem Neustart: alle Gespraeche, deren letzte Nachricht vom Nutzer ohne Antwort ist, wieder einreihen."""
        for e in self.store.liste():
            if e["offen"]:
                self.q.put(e["id"])

    # ----- Vorrang-Pruefung -----
    def modell_waehlen(self):
        """(modell, braucht_laden, bedarf_gb) oder (None, ..., Grund)."""
        c = self.conf
        run = http_json(c["llama_swap"] + "/running")
        if run is None:
            return None, False, 0, "llama-swap nicht erreichbar"
        laufend = [m["model"] for m in run.get("running", []) if m.get("state", "ready") in ("ready", "starting")]
        fest = c.get("modell")
        if fest:
            if fest in laufend:
                return fest, False, 0.0, None
            if laufend:   # ein anderes Modell ist geladen: nie einen Wechsel erzwingen, warten bis es entladen ist (ttl)
                return None, False, 0, "%s ist geladen - ich warte, bis es frei wird" % laufend[0]
            frei = vram_frei_gb()
            bedarf = c.get("vram_bedarf_gb", 10.0)
            if frei is None or frei >= bedarf + c["vram_reserve_gb"]:
                return fest, True, bedarf, None
            return None, True, 0, "zu wenig freier GPU-Speicher zum Laden (%.1f GB frei, %.1f noetig)" % (frei, bedarf + c["vram_reserve_gb"])
        if laufend:
            return laufend[0], False, 0.0, None   # bereits geladenes Modell nutzen - nie einen Wechsel erzwingen
        frei = vram_frei_gb()
        for name, bedarf in c["kandidaten"]:
            if frei is None or frei >= bedarf + c["vram_reserve_gb"]:
                return name, True, bedarf, None
        return None, True, 0, "zu wenig freier GPU-Speicher zum Laden (%.1f GB frei)" % (frei or 0)

    def sperrgrund(self, waehrend_erzeugung=False, eigenes_modell=None):
        """Warum der Chat JETZT nicht arbeiten soll (oder None)."""
        for f in self.sperren:
            g = f()
            if g:
                return g
        if training_laeuft():
            return "Training laeuft"
        q = http_json(self.conf["comfy"] + "/queue", 1.0)
        if q and (q.get("queue_running") or q.get("queue_pending")):
            return "ComfyUI arbeitet"
        if not waehrend_erzeugung:
            run = http_json(self.conf["llama_swap"] + "/running")
            if run and run.get("running"):
                # Laeuft ein Modell: nur starten, wenn die GPU ruhig ist (niemand sonst rechnet gerade)
                for _ in range(3):
                    b = gpu_busy_prozent()
                    if b is not None and b > self.conf["gpu_ruhig_prozent"]:
                        return "GPU ist beschaeftigt"
                    time.sleep(0.4)
        else:
            run = http_json(self.conf["llama_swap"] + "/running")
            if run is not None:
                laufend = [m["model"] for m in run.get("running", [])]
                if eigenes_modell and laufend and eigenes_modell not in laufend:
                    return "anderes Modell wurde geladen"
        return None

    # ----- Hauptschleife -----
    def run(self):
        while not self.stop_flag.is_set():
            try:
                cid = self.q.get(timeout=1.0)
            except queue.Empty:
                continue
            try:
                self._bearbeite(cid)
            except Exception as e:  # noqa: BLE001
                self.on_event("fehler", cid, "Interner Fehler: %s" % e)

    def _bearbeite(self, cid):
        while not self.stop_flag.is_set():
            chat = self.store.laden(cid)
            if not chat or not chat["nachrichten"] or chat["nachrichten"][-1]["rolle"] != "user" or cid in self.abbruch:
                self.abbruch.discard(cid)
                return
            if self._direkt(cid, chat):
                return
            modell, laden, bedarf, grund = self.modell_waehlen()
            if modell is None:
                self.on_event("status", cid, {"status": "wartet", "grund": grund})
                if self._warte(8.0):
                    return
                continue
            grund = self.sperrgrund()
            if grund:
                self.on_event("status", cid, {"status": "wartet", "grund": grund})
                if self._warte(5.0):
                    return
                continue
            ergebnis = self._erzeuge(cid, chat, modell, laden)
            if ergebnis == "ok":
                return
            if ergebnis == "fehler":
                if self._warte(15.0):
                    return
            # "unterbrochen": sofort wieder in die Warteschleife (die Pruefung oben haelt uns zurueck)
            if self._warte(3.0):
                return

    def _direkt(self, cid, chat):
        """Befehle ohne Sprachmodell (Erinnerung, Timer, Pomodoro ...) und Fragen an Marti ("Marti, ..."): sofort beantworten."""
        text = chat["nachrichten"][-1]["text"]
        try:
            import pet_befehle
            if pet_befehle.re.match(r"^\s*@?(marti|martin)\b[\s,:!\-]*\S", text, pet_befehle.re.I):
                self.on_event("status", cid, {"status": "denkt", "grund": "Marti antwortet"})
            import pet_spiele
            res = pet_spiele.verarbeite(chat, text, chat.get("theme"))   # laufendes Spiel oder Spielstart
            spiel_stand = chat.get("spiel")
            if not res:
                res = pet_befehle.verarbeite(text)
        except Exception as e:  # noqa: BLE001
            res, spiel_stand = ("Das ging schief: %s" % e, "lokal"), chat.get("spiel")
        if not res:
            return False
        antwort, quelle = res
        chat = self.store.laden(cid) or chat
        chat["spiel"] = spiel_stand
        msg = {"rolle": "pet", "text": antwort, "zeit": jetzt(), "modell": quelle}
        chat["nachrichten"].append(msg)
        self.store.speichern(chat)
        self.on_event("fertig", cid, msg)
        return True

    def _warte(self, sek):
        """True = abbrechen (gestoppt)."""
        t = time.time() + sek
        while time.time() < t:
            if self.stop_flag.is_set():
                return True
            time.sleep(0.25)
        return False

    def _nachrichten(self, chat):
        name, rolle, _gruss = persona_von(chat.get("theme"))
        system = BASIS + "Dein Name ist %s. %s Bleib durchgehend in dieser Rolle. Jetzt ist %s." % (name, rolle, datum_text())
        w = wetter_text()
        if w:
            system += " Wetter beim Nutzer - %s. Du darfst es beilaeufig erwaehnen, wenn es passt." % w
        stim = stimmung_text()
        if stim:
            system += " " + stim
        system += insider_text()
        p = profil_text()
        if p:
            system += ("\n\nHintergrund zu deinem Gegenueber (wie er denkt und arbeitet). Nutze es behutsam, damit deine Antworten "
                       "zu ihm passen, und zaehle es nie auf:\n" + p)
        msgs = [{"role": "system", "content": system}]
        rest, summe = [], 0
        for m in reversed(chat["nachrichten"]):
            summe += len(m["text"])
            if summe > self.conf["history_max_zeichen"] and rest:
                break
            rest.append({"role": "user" if m["rolle"] == "user" else "assistant", "content": m["text"]})
        return msgs + list(reversed(rest))

    def _erzeuge(self, cid, chat, modell, laden):
        c = self.conf
        self.on_event("status", cid, {"status": "denkt", "grund": "Modell wird geladen" if laden else ""})
        body = {"model": modell, "messages": self._nachrichten(chat), "stream": True, "max_tokens": c["max_tokens"],
                "temperature": c["temperature"], "top_p": 0.9, "chat_template_kwargs": {"enable_thinking": False}}
        host = c["llama_swap"].split("//", 1)[1]
        conn = http.client.HTTPConnection(host, timeout=300)
        zeilen = queue.Queue()

        def leser():
            try:
                conn.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
                r = conn.getresponse()
                if r.status != 200:
                    zeilen.put(("fehler", "HTTP %d" % r.status))
                    return
                while True:
                    z = r.readline()
                    if not z:
                        break
                    zeilen.put(("zeile", z.decode(errors="replace").strip()))
            except Exception as e:  # noqa: BLE001
                zeilen.put(("fehler", str(e)))
            zeilen.put(("ende", None))

        threading.Thread(target=leser, daemon=True).start()
        text, start, letzte_pruefung, erstes = "", time.time(), time.time(), False
        while True:
            if self.stop_flag.is_set() or cid in self.abbruch:
                conn.close()
                self.abbruch.discard(cid)
                return "ok"
            if time.time() - letzte_pruefung > 2.0:
                letzte_pruefung = time.time()
                grund = self.sperrgrund(True, modell)
                if grund:
                    conn.close()   # Verbindung zu: llama-server bricht die Erzeugung ab, die GPU ist wieder frei
                    self.on_event("status", cid, {"status": "wartet", "grund": "unterbrochen: " + grund})
                    return "unterbrochen"
                if not erstes and time.time() - start > 240:
                    conn.close()
                    self.on_event("fehler", cid, "Zeitueberschreitung beim Laden/Antworten")
                    return "fehler"
            try:
                art, daten = zeilen.get(timeout=0.5)
            except queue.Empty:
                continue
            if art == "fehler":
                self.on_event("fehler", cid, daten)
                return "fehler"
            if art == "ende":
                break
            if daten.startswith("data:"):
                d = daten[5:].strip()
                if d == "[DONE]":
                    break
                try:
                    delta = json.loads(d)["choices"][0]["delta"].get("content") or ""
                except (ValueError, KeyError, IndexError):
                    continue
                if delta:
                    if not erstes:
                        erstes = True
                        self.on_event("status", cid, {"status": "schreibt", "grund": ""})
                    text += delta
                    self.on_event("delta", cid, bereinigen(text))
        conn.close()
        text = bereinigen(text)
        if not text:
            self.on_event("fehler", cid, "Leere Antwort")
            return "fehler"
        chat = self.store.laden(cid) or chat
        msg = {"rolle": "pet", "text": text, "zeit": jetzt(), "modell": modell}
        chat["nachrichten"].append(msg)
        self.store.speichern(chat)
        self.on_event("fertig", cid, msg)
        try:
            self._lerne(cid, modell)
        except Exception:  # noqa: BLE001 - Lernen ist nur Zugabe
            pass
        return "ok"

    def _lerne(self, cid, modell):
        """Nach ca. 6 neuen Nutzer-Nachrichten: 1-3 Insider/Vorlieben aus dem Gespraech festhalten (gleiches Modell, nur wenn nichts anderes die GPU braucht)."""
        chat = self.store.laden(cid)
        if not chat:
            return
        n = sum(1 for m in chat["nachrichten"] if m["rolle"] == "user")
        if n - chat.get("gelernt", 0) < 6 or self.sperrgrund(False, modell):
            return
        verlauf = "\n".join(("Nutzer: " if m["rolle"] == "user" else "Pet: ") + m["text"][:300] for m in chat["nachrichten"][-14:])
        body = {"model": modell, "stream": False, "max_tokens": 220, "temperature": 0.3, "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": "Du fasst Gespraeche zu kurzen Merkzetteln zusammen. Antworte NUR mit einer JSON-Liste aus 1 bis 3 kurzen deutschen Saetzen "
                              "(je unter 90 Zeichen): wiederkehrende Scherze, Vorlieben oder Themen des Nutzers, die ein Haustier spaeter freundlich aufgreifen kann. "
                              "Nichts Sensibles (keine Passwoerter, Adressen, Zahlen, Gesundheit, Namen Dritter). Gibt es nichts Brauchbares: []."},
                             {"role": "user", "content": verlauf}]}
        host = self.conf["llama_swap"].split("//", 1)[1]
        conn = http.client.HTTPConnection(host, timeout=90)
        try:
            conn.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
            r = conn.getresponse()
            txt = json.loads(r.read())["choices"][0]["message"]["content"]
        finally:
            conn.close()
        m = re.search(r"\[.*\]", txt, re.S)
        neu = json.loads(m.group()) if m else []
        neu = [str(x).strip()[:110] for x in neu if isinstance(x, str) and 8 <= len(x.strip()) and not re.search(r"\d{4,}|@|passwor|kennwort|http", x, re.I)][:3]
        chat["gelernt"] = n
        self.store.speichern(chat)
        if neu:
            d = ged_laden()
            alt = d.setdefault("insider", [])
            for x in neu:
                if x not in alt:
                    alt.append(x)
            d["insider"] = alt[-14:]
            ged_speichern(d)
