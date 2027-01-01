#!/usr/bin/env python3
"""Pet-Statuswaechter: beobachtet Training, llama-swap, ComfyUI, GPU-Speicher und RAM und laesst das Desktop-Pet
Wichtiges melden. Ausgabe ueber ~/.config/jahreszeit/pet-say.txt: normaler Text = Sprechblase,
'!' vorne = wichtig (das Pet guckt dann hinter einem Fenster hervor).
Schalter 'pet_status' in einstellungen.conf. Laeuft als systemd-User-Dienst pet-status.service."""
import glob
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request

from einstellungen import Settings
import pet_befehle
import pet_spool

SAY_PATH = os.path.expanduser("~/.config/jahreszeit/pet-say.txt")
LLAMA_SWAP = "http://127.0.0.1:8080/running"
COMFY = "http://127.0.0.1:8188/queue"
VRAM_LOW, VRAM_OK = 1600, 2400        # MiB frei
RAM_LOW, RAM_OK = 1.5, 3.0            # GiB verfuegbar
TRAIN_GAP = 90                        # so lange darf das Training pausieren (Auto-Resume), ohne als beendet zu gelten
COMFY_RUHE = 120                      # so lange muss ComfyUI leer sein, bevor 'fertig' gemeldet wird
MIN_GAP = 7.0                         # Mindestabstand zwischen zwei Meldungen

STATUS_JSON = os.path.expanduser("~/.cache/jahreszeit/status.json")   # fuer das Pet (Zahnrad beim Training usw.)
PAUSE_NACH = 50 * 60                  # Dauerarbeit bis zum Pausen-Stups
PAUSE_ERNEUT = 10 * 60                # Wiederholung, falls weitergearbeitet wird
queue = []                            # (wichtig, text)
last_out = 0.0


def say(text, wichtig=False):
    if wichtig:
        queue[:] = [q for q in queue if q[1] != text]
        queue.insert(0, (True, text))
    elif not any(q[1] == text for q in queue):
        queue.append((False, text))
    print(("! " if wichtig else "  ") + text, flush=True)


def flush_queue(settings):
    global last_out
    if not queue or time.monotonic() - last_out < MIN_GAP or not settings.get("pet_status"):
        if queue and not settings.get("pet_status"):
            queue.clear()
        return
    wichtig, text = queue.pop(0)
    try:
        tmp = SAY_PATH + ".tmp"
        with open(tmp, "w") as f:
            f.write(("!" if wichtig else "") + text)
        os.replace(tmp, SAY_PATH)
        last_out = time.monotonic()
    except OSError:
        pass


def get_json(url):
    try:
        return json.loads(urllib.request.urlopen(url, timeout=2).read())
    except Exception:
        return None


def vram_free_mib():
    best = None
    try:
        for d in os.listdir("/sys/class/drm"):
            base = "/sys/class/drm/%s/device/" % d
            if d.startswith("card") and "-" not in d and os.path.exists(base + "mem_info_vram_total"):
                total = int(open(base + "mem_info_vram_total").read()) / 1048576
                used = int(open(base + "mem_info_vram_used").read()) / 1048576
                if best is None or total > best[0]:
                    best = (total, total - used)
    except (OSError, ValueError):
        return None
    return best[1] if best else None


def ram_avail_gib():
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1048576
    except OSError:
        pass
    return None


def gpu_temp_c():
    for f in glob.glob("/sys/class/drm/card*/device/hwmon/hwmon*/temp1_input"):
        try:
            return int(open(f).read()) / 1000
        except (OSError, ValueError):
            continue
    return None


def internet_ok():
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=2).close()
        return True
    except OSError:
        return False


def failed_units():
    try:
        out = subprocess.run(["systemctl", "--user", "list-units", "--state=failed", "--no-legend", "--plain"],
                             capture_output=True, text=True, timeout=10).stdout
        return {l.split()[0] for l in out.splitlines() if l.strip()}
    except (OSError, subprocess.SubprocessError):
        return set()


def neue_downloads(pfad, seit, gesehen):
    """Fertig geladene Dateien im Download-Ordner (Groesse zweimal gleich, keine .part/.crdownload)."""
    res = []
    try:
        for e in os.scandir(pfad):
            if not e.is_file() or e.name.startswith(".") or e.name.endswith((".part", ".crdownload", ".download", ".tmp")):
                continue
            st = e.stat()
            if st.st_mtime < seit:
                continue
            if gesehen.get(e.path) == st.st_size:
                res.append(e.name)
                gesehen[e.path] = -1
            elif gesehen.get(e.path) != -1:
                gesehen[e.path] = st.st_size
    except OSError:
        pass
    return res


def idle_s():
    """Sekunden ohne Eingabe (GNOME-Idle-Monitor) oder None."""
    try:
        out = subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor", "--object-path",
                              "/org/gnome/Mutter/IdleMonitor/Core", "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime"],
                             capture_output=True, text=True, timeout=3).stdout
        return int(out.split("(uint64")[1].split(",")[0]) / 1000.0
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        return None


def status_schreiben(**werte):
    try:
        os.makedirs(os.path.dirname(STATUS_JSON), exist_ok=True)
        werte["t"] = time.time()
        tmp = STATUS_JSON + ".tmp"
        with open(tmp, "w") as f:
            json.dump(werte, f)
        os.replace(tmp, STATUS_JSON)
    except OSError:
        pass


def benachrichtigen(titel, text):
    try:
        subprocess.Popen(["notify-send", "-a", "Pet", "-i", "appointment-soon", titel, text],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def training_proc():
    """(pid, cwd) eines laufenden LLaMA-Factory-Trainings oder None."""
    me = os.getpid()
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == me:
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                args = f.read().decode(errors="replace").split("\0")
        except OSError:
            continue
        joined = " ".join(args)
        if ("llamafactory" in joined or "src/train" in joined) and " train" in joined and "pet_status" not in joined:
            try:
                return int(pid), os.readlink("/proc/%s/cwd" % pid)
            except OSError:
                return int(pid), None
    return None


def training_finished_ok(cwd, since):
    """Fertig, wenn seit Trainingsbeginn eine train_results.json/all_results.json geschrieben wurde."""
    if not cwd:
        return None
    best = 0.0
    for root, dirs, files in os.walk(cwd):
        if root.count(os.sep) - cwd.count(os.sep) > 4:
            dirs[:] = []
            continue
        for n in ("train_results.json", "all_results.json"):
            if n in files:
                best = max(best, os.path.getmtime(os.path.join(root, n)))
    return best >= since


def main():
    settings = Settings()
    tr_state = None            # dict(cwd, start, gone_since)
    models = None
    comfy_busy_since = None
    comfy_idle_since = None
    gpu_low = False
    ram_low = False
    t_slow = 0.0
    t_min = 0.0
    kaputt = failed_units()
    disk_low = hot = False
    net_ok, net_fehler = True, 0
    dl_pfad, dl_seit, dl_gesehen = os.path.expanduser("~/Downloads"), time.time(), {}
    t_idle = t_status = 0.0
    aktiv_s, naechster_stups = 0.0, PAUSE_NACH
    last_loop = time.monotonic()
    print("Pet-Status laeuft", flush=True)
    while True:
        now = time.monotonic()
        settings.poll()
        if settings.get("pet_status"):
            # Training
            p = training_proc()
            if p is not None:
                if tr_state is None:
                    tr_state = {"cwd": p[1], "start": time.time(), "gone": None}
                    say("Training gestartet. Daumen druecken!")
                else:
                    tr_state["gone"] = None
                    tr_state["cwd"] = p[1] or tr_state["cwd"]
            elif tr_state is not None:
                if tr_state["gone"] is None:
                    tr_state["gone"] = now
                elif now - tr_state["gone"] > TRAIN_GAP:
                    ok = training_finished_ok(tr_state["cwd"], tr_state["start"])
                    if ok:
                        say("Training fertig! Ergebnis liegt bereit.", True)
                    elif ok is False:
                        say("Training abgebrochen - bitte nachsehen!", True)
                    else:
                        say("Training beendet.", True)
                    tr_state = None
            # alle 3 s: Modelle, ComfyUI, GPU, RAM
            if now - t_slow >= 3.0:
                t_slow = now
                r = get_json(LLAMA_SWAP)
                if r is not None:
                    names = sorted(m.get("model", "?") for m in r.get("running", []))
                    if models is not None and names != models and names:
                        neu = [n for n in names if n not in models]
                        if neu:
                            say("Modell geladen: %s" % neu[0])
                    models = names
                q = get_json(COMFY)
                if q is not None:
                    busy = bool(q.get("queue_running") or q.get("queue_pending"))
                    if busy:
                        comfy_idle_since = None
                        if comfy_busy_since is None:
                            comfy_busy_since = now
                    elif comfy_busy_since is not None:
                        # Zwischen zwei Bildern eines Batches ist die Warteschlange kurz leer: erst nach COMFY_RUHE s
                        # Stille gilt die Arbeit als beendet.
                        if comfy_idle_since is None:
                            comfy_idle_since = now
                        elif now - comfy_idle_since > COMFY_RUHE:
                            if comfy_idle_since - comfy_busy_since > 20:
                                say("ComfyUI ist fertig mit der Warteschlange.")
                            comfy_busy_since = comfy_idle_since = None
                v = vram_free_mib()
                if v is not None:
                    if not gpu_low and v < VRAM_LOW:
                        gpu_low = True
                        say("GPU-Speicher knapp: nur %d MiB frei!" % v, True)
                    elif gpu_low and v > VRAM_OK:
                        gpu_low = False
                        say("GPU-Speicher wieder ok.")
                m = ram_avail_gib()
                if m is not None:
                    if not ram_low and m < RAM_LOW:
                        ram_low = True
                        say("Arbeitsspeicher kritisch: %.1f GB frei!" % m, True)
                    elif ram_low and m > RAM_OK:
                        ram_low = False
                        say("Arbeitsspeicher hat sich erholt.")
        if settings.get("pet_status") and now - t_min >= 30.0:
            t_min = now
            neu = failed_units()
            for u in sorted(neu - kaputt):
                say("Dienst ausgefallen: %s" % u.replace(".service", ""), True)
            kaputt = neu
            frei_gb = shutil.disk_usage("/").free / 2 ** 30
            if not disk_low and frei_gb < 4.0:
                disk_low = True
                say("Festplatte fast voll: nur %.1f GB frei!" % frei_gb, True)
            elif disk_low and frei_gb > 6.0:
                disk_low = False
            t = gpu_temp_c()
            if t is not None:
                if not hot and t > 88:
                    hot = True
                    say("Grafikkarte sehr heiss: %d Grad!" % t, True)
                elif hot and t < 80:
                    hot = False
            ok = internet_ok()
            net_fehler = 0 if ok else net_fehler + 1
            if net_ok and net_fehler >= 2:
                net_ok = False
                say("Internetverbindung weg.", True)
            elif not net_ok and ok:
                net_ok = True
                say("Internet ist wieder da.")
            for name in neue_downloads(dl_pfad, dl_seit, dl_gesehen)[:2]:
                say("Download fertig: %s" % (name if len(name) < 34 else name[:31] + "..."))
        # --- Briefkasten (pet-say, Marti-Melder), Erinnerungen, Pomodoro ---
        if settings.get("pet_status"):
            for wichtig, text in pet_spool.abholen():
                say(text, wichtig)
            for text in pet_befehle.faellige():
                say("Erinnerung: " + text, True)
                benachrichtigen("Erinnerung", text)
            for text, wichtig in pet_befehle.pomodoro_tick():
                say(text, wichtig)
                benachrichtigen("Pomodoro", text)
        # --- Pausen-Coach (nur mit Schalter pet_pause): Dauerarbeit = Eingabe in den letzten 2 Minuten ---
        if now - t_idle >= 10.0:
            t_idle = now
            ruhe = idle_s()
            dt = now - last_loop if last_loop else 10.0
            if settings.get("pet_pause") and ruhe is not None:
                if ruhe >= 300:
                    aktiv_s, naechster_stups = 0.0, PAUSE_NACH      # echte Pause gemacht
                elif ruhe < 120:
                    aktiv_s += 10.0
                    if aktiv_s >= naechster_stups:
                        say("Du arbeitest seit %d Minuten - kurz aufstehen, Wasser trinken!" % (aktiv_s // 60), True)
                        naechster_stups = aktiv_s + PAUSE_ERNEUT
        last_loop = now
        if now - t_status >= 5.0:
            t_status = now
            status_schreiben(training=tr_state is not None, modelle=models or [])
        flush_queue(settings)
        time.sleep(1.0)


if __name__ == "__main__":
    main()
