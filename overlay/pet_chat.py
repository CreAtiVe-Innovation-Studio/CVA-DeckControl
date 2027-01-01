#!/usr/bin/env python3
"""Pet-Chat: Gespraech mit dem Desktop-Pet (Persoenlichkeit je Figur) ueber ein llama-swap-Modell.
Unsichtbar, solange er nicht gebraucht wird; per Tastenkuerzel/Tray/`pet_chat.py --toggle` ein freies, dunkles,
verschiebbares Fenster wie eine grosse Sprechblase. Gespraeche bleiben gespeichert und sind ueber den Verlauf erreichbar.
Der Chat hat niedrigste Prioritaet (siehe chat_lane.py): er wartet, bis die GPU frei ist, und holt Antworten nach.
Aufruf: pet_chat.py [--daemon | --toggle | --show | --hide]"""
import datetime
import json
import math
import os
import re
import sys

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, Wnck  # noqa: E402

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from chat_lane import CONF_DIR, Lane, Store, load_conf, persona_von  # noqa: E402

PROJ = os.path.dirname(HIER)
M = 38   # transparenter Rand um die Blase: hier ragt der Zipfel zum Pet hinaus
THEME_STATE = os.path.join(PROJ, "desktop-themes", "state", "current")
THEMES_DIR = os.path.join(PROJ, "desktop-themes", "themes")
GEOM = os.path.join(CONF_DIR, "fenster.json")
SAY_PATH = os.path.expanduser("~/.config/jahreszeit/pet-say.txt")

CSS = b"""
window.petchat { background: transparent; color: #d9dbea; }
.petchat * { font-family: "Noto Sans", "Ubuntu", sans-serif; }
.hdr-name { font-weight: 700; font-size: 15px; color: #eef0ff; }
.hdr-status { font-size: 11px; color: rgba(190,196,232,0.66); }
button.ikon { background: transparent; background-image: none; border: none; box-shadow: none; color: rgba(214,218,244,0.78);
              border-radius: 13px; padding: 5px 9px; min-width: 0; min-height: 0; }
button.ikon:hover { background-color: rgba(255,255,255,0.09); color: #ffffff; }
.msg-pet { background-image: linear-gradient(135deg, rgba(84,90,158,0.66), rgba(46,50,94,0.66)); border-radius: 22px 22px 22px 6px;
           padding: 12px 17px; border: 1px solid rgba(165,175,255,0.16); }
.msg-pet label { color: #f0f1ff; font-size: 14px; }
.msg-user { background-color: rgba(255,255,255,0.08); border-radius: 22px 22px 6px 22px; padding: 10px 16px;
            border: 1px solid rgba(255,255,255,0.09); }
.msg-user label { color: #e8eaf6; font-size: 14px; }
.msg-wait { background-color: rgba(120,128,200,0.10); border-radius: 18px; padding: 8px 14px; border: 1px dashed rgba(165,175,255,0.22); }
.msg-wait label { color: rgba(196,202,238,0.72); font-style: italic; font-size: 12px; }
.zeit { font-size: 10px; color: rgba(190,196,232,0.42); margin: 0 8px; }
entry.eingabe { background-color: rgba(255,255,255,0.065); border: 1px solid rgba(255,255,255,0.11); border-radius: 23px;
                padding: 10px 18px; color: #eef0ff; caret-color: #aab4ff; box-shadow: none; font-size: 14px; }
entry.eingabe:focus { border-color: rgba(150,165,255,0.60); background-color: rgba(255,255,255,0.085); }
button.senden { background-image: linear-gradient(135deg, #6f7cff, #9a6bff); color: #ffffff; border-radius: 23px; border: none;
                box-shadow: none; padding: 9px 17px; font-weight: 700; min-height: 0; text-shadow: none; }
button.senden:hover { background-image: linear-gradient(135deg, #8590ff, #ad84ff); }
.verlauf-zeile { padding: 11px 14px; border-radius: 16px; background-color: transparent; }
.verlauf-zeile:hover { background-color: rgba(255,255,255,0.075); }
.vz-titel { font-size: 14px; color: #eceefc; font-weight: 600; }
.vz-info { font-size: 11px; color: rgba(190,196,232,0.58); }
.vz-offen { font-size: 11px; color: #b9a4ff; }
.leer { color: rgba(190,196,232,0.5); font-size: 13px; }
scrolledwindow, scrolledwindow viewport, scrolledwindow > * { background: transparent; }
scrollbar { background: transparent; border: none; }
scrollbar slider { background-color: rgba(255,255,255,0.20); border-radius: 4px; min-width: 5px; min-height: 30px; border: none; }
scrollbar slider:hover { background-color: rgba(255,255,255,0.34); }
"""


# Farbwelt je Figur (Akzentfarbe): faerbt Blasen, Sendeknopf, Rahmen und den Lichtschein des Fensters
PALETTEN = {"jarvis": (0.25, 0.74, 1.0), "b757": (0.46, 0.62, 1.0), "corsair": (1.0, 0.56, 0.26), "bf109": (0.56, 0.78, 0.58),
            "b25": (0.88, 0.76, 0.40), "extra330": (1.0, 0.33, 0.42), "minecraft": (0.42, 0.86, 0.42), "fortnite": (0.72, 0.46, 1.0)}
BASIS_BLAU = (0.20, 0.22, 0.42)


def mix(a, b, t):
    return tuple(a[i] * (1 - t) + b[i] * t for i in range(3))


def rgba(c, a):
    return "rgba(%d,%d,%d,%.2f)" % (int(c[0] * 255), int(c[1] * 255), int(c[2] * 255), a)


def palette_css(acc):
    oben, unten = mix(BASIS_BLAU, acc, 0.42), mix((0.09, 0.10, 0.20), acc, 0.20)
    return ("""
.msg-pet { background-image: linear-gradient(135deg, %s, %s); border: 1px solid %s; }
.msg-wait { background-color: %s; border: 1px dashed %s; }
entry.eingabe:focus { border-color: %s; }
button.senden { background-image: linear-gradient(135deg, %s, %s); }
button.senden:hover { background-image: linear-gradient(135deg, %s, %s); }
.vz-offen { color: %s; }
""" % (rgba(oben, 0.72), rgba(unten, 0.72), rgba(acc, 0.26), rgba(acc, 0.09), rgba(acc, 0.30), rgba(acc, 0.65),
       rgba(acc, 0.95), rgba(mix(acc, (0.55, 0.40, 1.0), 0.5), 0.95), rgba(mix(acc, (1, 1, 1), 0.2), 1.0),
       rgba(mix(acc, (0.7, 0.55, 1.0), 0.5), 1.0), rgba(mix(acc, (1, 1, 1), 0.3), 1.0))).encode()


def fmt(text):
    """Minimales Markdown -> Pango-Markup (fett, kursiv, Code, Aufzaehlungspunkte)."""
    t = GLib.markup_escape_text(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t, flags=re.S)
    t = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])", r"<i>\1</i>", t)
    t = re.sub(r"`([^`\n]+)`", r"<tt>\1</tt>", t)
    t = re.sub(r"(?m)^\s*[-*]\s+", "• ", t)
    return t


def zeit_text(iso):
    try:
        d = datetime.datetime.fromisoformat(iso)
    except ValueError:
        return ""
    heute = datetime.datetime.now().astimezone().date()
    return d.strftime("%H:%M") if d.date() == heute else d.strftime("%d.%m. %H:%M")


def aktuelles_theme():
    try:
        with open(THEME_STATE) as f:
            return f.read().strip() or "jarvis"
    except OSError:
        return "jarvis"


def pet_say(text, wichtig=False):
    try:
        tmp = SAY_PATH + ".tmp"
        with open(tmp, "w") as f:
            f.write(("!" if wichtig else "") + text)
        os.replace(tmp, SAY_PATH)
    except OSError:
        pass


def sprite(theme, groesse):
    p = os.path.join(THEMES_DIR, theme, "pet.png")
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file(p)
        k = groesse / max(pb.get_width(), pb.get_height())
        return pb.scale_simple(max(1, int(pb.get_width() * k)), max(1, int(pb.get_height() * k)), GdkPixbuf.InterpType.BILINEAR)
    except GLib.Error:
        return None


class ChatWindow(Gtk.Window):
    def __init__(self, app):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app = app
        self.store = Store()
        self.chat = None
        self.live = None            # {"cid", "box", "label", "tick"} - Blase der gerade entstehenden Antwort
        self.wartet_seit = {}       # cid -> Zeit, ab der die Antwort wartet (fuer die Pet-Meldung)
        self.gemeldet = set()
        self.geom_timer = 0
        self.pet_ziel = None        # Position des Pets in Fensterkoordinaten (fuer den Zipfel der Sprechblase)
        self.accent = PALETTEN["jarvis"]
        self.pal_prov = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.pal_prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.set_title("Pet-Chat")
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_skip_taskbar_hint(True)
        self.set_keep_above(True)
        self.set_icon_name("user-available-symbolic")
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.get_style_context().add_class("petchat")
        g = self._geometrie()
        self.set_default_size(g["w"], g["h"])
        self.connect("draw", self.on_draw)
        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", lambda *_a: (self.verstecken(), True)[1])
        self.connect("configure-event", self.on_configure)
        self._bauen()
        self.lane = Lane(self.store, lambda art, cid, daten: GLib.idle_add(self.on_lane, art, cid, daten), load_conf())
        self.lane.start()
        self.lane.offene_nachholen()
        GLib.timeout_add(250, self._zipfel_tick)

    # ---------- Aufbau ----------
    def _bauen(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_margin_top(M + 18)
        root.set_margin_bottom(M + 14)
        root.set_margin_start(M + 20)
        root.set_margin_end(M + 20)
        self.add(root)

        kopf = Gtk.EventBox()
        kopf.set_above_child(False)
        kopf.connect("button-press-event", self.on_kopf_klick)
        hb = Gtk.Box(spacing=11)
        kopf.add(hb)
        self.avatar = Gtk.Image()
        hb.pack_start(self.avatar, False, False, 0)
        nb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.lbl_name = Gtk.Label(xalign=0)
        self.lbl_name.get_style_context().add_class("hdr-name")
        self.lbl_status = Gtk.Label(xalign=0)
        self.lbl_status.get_style_context().add_class("hdr-status")
        nb.pack_start(self.lbl_name, False, False, 0)
        nb.pack_start(self.lbl_status, False, False, 0)
        hb.pack_start(nb, True, True, 0)
        for icon, tip, cb in (("window-close-symbolic", "Schliessen (Esc)", self.verstecken),
                              ("list-add-symbolic", "Neues Gespraech", self.neues_gespraech),
                              ("document-open-recent-symbolic", "Verlauf", self.zeige_verlauf)):
            b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_tooltip_text(tip)
            b.get_style_context().add_class("ikon")
            b.connect("clicked", lambda _b, f=cb: f())
            hb.pack_end(b, False, False, 0)
        root.pack_start(kopf, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(160)
        root.pack_start(self.stack, True, True, 0)

        self.sw = Gtk.ScrolledWindow()
        self.sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.sw.set_overlay_scrolling(True)
        self.msgs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        self.msgs.set_margin_end(8)
        self.sw.add(self.msgs)
        self.msgs.connect("size-allocate", self.auto_scroll)
        self.stack.add_named(self.sw, "chat")

        self.sw_v = Gtk.ScrolledWindow()
        self.sw_v.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.verlauf = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.sw_v.add(self.verlauf)
        self.stack.add_named(self.sw_v, "verlauf")

        fuss = Gtk.Box(spacing=9)
        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text("Schreib mir etwas ...")
        self.entry.get_style_context().add_class("eingabe")
        self.entry.connect("activate", lambda *_a: self.senden())
        fuss.pack_start(self.entry, True, True, 0)
        sb = Gtk.Button(label="Senden")
        sb.get_style_context().add_class("senden")
        sb.connect("clicked", lambda *_a: self.senden())
        fuss.pack_start(sb, False, False, 0)
        root.pack_start(fuss, False, False, 0)

        grip = Gtk.EventBox()
        grip.set_halign(Gtk.Align.END)
        grip.set_size_request(18, 12)
        grip.connect("button-press-event", self.on_grip)
        grip.get_style_context().add_class("grip")
        root.pack_start(grip, False, False, 0)
        self.grip_widget = grip

    # ---------- Zeichnen / Fenster ----------
    def pet_position(self):
        try:
            scr = Wnck.Screen.get_default()
            scr.force_update()
            for w in scr.get_windows():
                if w.get_class_group_name() in ("desktop-pet.py", "Desktop-pet.py"):
                    x, y, ww, _hh = w.get_geometry()
                    return x + ww / 2, y + 125   # Mitte des Sprites (siehe desktop-pet.py)
        except Exception:  # noqa: BLE001
            pass
        return None

    def _zipfel_tick(self):
        if self.get_visible():
            p = self.pet_position()
            wx, wy = self.get_position()
            ziel = None if p is None else (p[0] - wx, p[1] - wy)
            alt = self.pet_ziel
            if (ziel is None) != (alt is None) or (ziel and alt and (abs(ziel[0] - alt[0]) > 4 or abs(ziel[1] - alt[1]) > 4)):
                self.pet_ziel = ziel
                self.queue_draw()
        return True

    def _blasenpfad(self, cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
        cr.close_path()

    def _zipfel(self, bx, by, bw, bh, r):
        """(basis_a, basis_b, spitze, normale) des Sprechblasen-Zipfels zum Pet oder None (Pet liegt innerhalb)."""
        t = self.pet_ziel or (bx + 80, by + bh + 90)
        tx, ty = t
        if bx <= tx <= bx + bw and by <= ty <= by + bh:
            return None
        cx, cy = bx + bw / 2, by + bh / 2
        dx, dy = tx - cx, ty - cy
        sx = (bw / 2) / abs(dx) if dx else 1e9
        sy = (bh / 2) / abs(dy) if dy else 1e9
        if sy <= sx:   # oben/unten
            py = by if dy < 0 else by + bh
            px = min(max(cx + dx * sy, bx + r + 22), bx + bw - r - 22)
            n = (0.0, -1.0 if dy < 0 else 1.0)
            tang = (1.0, 0.0)
        else:          # links/rechts
            px = bx if dx < 0 else bx + bw
            py = min(max(cy + dy * sx, by + r + 22), by + bh - r - 22)
            n = (-1.0 if dx < 0 else 1.0, 0.0)
            tang = (0.0, 1.0)
        laenge = min(math.hypot(tx - px, ty - py), M - 5)
        ux, uy = (tx - px), (ty - py)
        d = math.hypot(ux, uy) or 1.0
        spitze = (px + ux / d * laenge, py + uy / d * laenge)
        a = (px - tang[0] * 17, py - tang[1] * 17)
        b = (px + tang[0] * 17, py + tang[1] * 17)
        return a, b, spitze, n

    def on_draw(self, widget, cr):
        W, H = self.get_allocated_width(), self.get_allocated_height()
        bx, by, bw, bh = M, M, W - 2 * M, H - 2 * M
        r = 30
        grad = cairo.LinearGradient(0, by, bw * 0.35, by + bh)
        grad.add_color_stop_rgba(0, 0.105, 0.115, 0.185, 0.985)
        grad.add_color_stop_rgba(1, 0.060, 0.062, 0.115, 0.99)
        ar, ag, ab = mix(self.accent, (1, 1, 1), 0.25)
        zip_ = self._zipfel(bx, by, bw, bh, r)
        # weicher Schatten
        for i in range(5):
            self._blasenpfad(cr, bx - i * 2, by - i * 2 + 5, bw + i * 4, bh + i * 4, r + i * 2)
            cr.set_source_rgba(0, 0, 0, 0.045)
            cr.fill()
        self._blasenpfad(cr, bx, by, bw, bh, r)
        cr.set_source(grad)
        cr.fill_preserve()
        cr.set_source_rgba(ar, ag, ab, 0.26)
        cr.set_line_width(1.2)
        cr.stroke()
        # Lichtschein in Figurenfarbe + Gegenlicht (auf die Blase begrenzt)
        cr.save()
        self._blasenpfad(cr, bx, by, bw, bh, r)
        cr.clip()
        glow = cairo.RadialGradient(bx + bw * 0.18, by, 0, bx + bw * 0.18, by, bw * 0.95)
        glow.add_color_stop_rgba(0, self.accent[0], self.accent[1], self.accent[2], 0.20)
        glow.add_color_stop_rgba(1, self.accent[0], self.accent[1], self.accent[2], 0.0)
        cr.set_source(glow)
        cr.paint()
        glow2 = cairo.RadialGradient(bx + bw, by + bh, 0, bx + bw, by + bh, bw * 0.7)
        glow2.add_color_stop_rgba(0, 0.55, 0.40, 1.0, 0.10)
        glow2.add_color_stop_rgba(1, 0.55, 0.40, 1.0, 0.0)
        cr.set_source(glow2)
        cr.paint()
        cr.restore()
        if zip_:   # Zipfel der Sprechblase zeigt zum Pet
            a, b, sp, n = zip_
            L = math.hypot(sp[0] - (a[0] + b[0]) / 2, sp[1] - (a[1] + b[1]) / 2)
            ai = (a[0] - n[0] * 2.5, a[1] - n[1] * 2.5)   # Basis leicht nach innen: deckt den Blasenrand unter dem Zipfel ab
            bi = (b[0] - n[0] * 2.5, b[1] - n[1] * 2.5)
            cr.move_to(*ai)
            cr.line_to(*a)
            cr.curve_to(a[0] + n[0] * L * 0.55, a[1] + n[1] * L * 0.55, sp[0] + (a[0] - sp[0]) * 0.25, sp[1] + (a[1] - sp[1]) * 0.25, *sp)
            cr.curve_to(sp[0] + (b[0] - sp[0]) * 0.25, sp[1] + (b[1] - sp[1]) * 0.25, b[0] + n[0] * L * 0.55, b[1] + n[1] * L * 0.55, *b)
            cr.line_to(*bi)
            cr.close_path()
            cr.set_source(grad)
            cr.fill()
            cr.move_to(*a)
            cr.curve_to(a[0] + n[0] * L * 0.55, a[1] + n[1] * L * 0.55, sp[0] + (a[0] - sp[0]) * 0.25, sp[1] + (a[1] - sp[1]) * 0.25, *sp)
            cr.curve_to(sp[0] + (b[0] - sp[0]) * 0.25, sp[1] + (b[1] - sp[1]) * 0.25, b[0] + n[0] * L * 0.55, b[1] + n[1] * L * 0.55, *b)
            cr.set_source_rgba(ar, ag, ab, 0.26)
            cr.set_line_width(1.2)
            cr.stroke()
        # Griff unten rechts
        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.set_line_width(1.4)
        for i in range(3):
            d = 7 + i * 5
            cr.move_to(bx + bw - 12, by + bh - 12 - d)
            cr.line_to(bx + bw - 12 - d, by + bh - 12)
        cr.stroke()
        return False

    def on_kopf_klick(self, _w, ev):
        if ev.button == 1:
            self.begin_move_drag(1, int(ev.x_root), int(ev.y_root), ev.time)
        return True

    def on_grip(self, _w, ev):
        if ev.button == 1:
            self.begin_resize_drag(Gdk.WindowEdge.SOUTH_EAST, 1, int(ev.x_root), int(ev.y_root), ev.time)
        return True

    def on_key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            if self.stack.get_visible_child_name() == "verlauf":
                self.zeige_chat()
            else:
                self.verstecken()
            return True
        return False

    def on_configure(self, *_a):
        if self.geom_timer:
            GLib.source_remove(self.geom_timer)
        self.geom_timer = GLib.timeout_add(700, self._geometrie_speichern)
        return False

    def _geometrie(self):
        try:
            with open(GEOM) as f:
                g = json.load(f)
            return {"x": int(g["x"]), "y": int(g["y"]), "w": max(420, int(g["w"])), "h": max(520, int(g["h"]))}
        except (OSError, ValueError, KeyError):
            d = Gdk.Display.get_default()
            m = d.get_primary_monitor() or d.get_monitor(0)
            r = m.get_geometry()
            return {"x": r.x + r.width - 600, "y": r.y + r.height - 850, "w": 540, "h": 740}

    def _geometrie_speichern(self):
        self.geom_timer = 0
        if self.get_visible():
            x, y = self.get_position()
            w, h = self.get_size()
            try:
                os.makedirs(CONF_DIR, exist_ok=True)
                with open(GEOM, "w") as f:
                    json.dump({"x": x, "y": y, "w": w, "h": h}, f)
            except OSError:
                pass
        return False

    def zeigen(self):
        g = self._geometrie()
        self.resize(g["w"], g["h"])
        self.move(g["x"], g["y"])
        self.show_all()
        if self.chat is None:
            self._starte_gespraech()
        self.present()
        self.entry.grab_focus()

    def verstecken(self):
        self._geometrie_speichern()
        self.hide()

    def umschalten(self):
        if self.get_visible():
            self.verstecken()
        else:
            self.zeigen()

    # ---------- Gespraeche ----------
    def _starte_gespraech(self):
        lst = self.store.liste()
        if lst:
            self.oeffne(lst[0]["id"])
        else:
            self.neues_gespraech()

    def neues_gespraech(self):
        c = self.store.neu(aktuelles_theme())
        _n, _r, gruss = persona_von(c["theme"])
        c["nachrichten"].append({"rolle": "pet", "text": gruss, "zeit": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "modell": ""})
        self.store.speichern(c)
        self.oeffne(c["id"])
        self.entry.grab_focus()

    def oeffne(self, cid):
        c = self.store.laden(cid)
        if not c:
            return
        self.chat = c
        self.accent = PALETTEN.get(c.get("theme"), PALETTEN["jarvis"])
        self.pal_prov.load_from_data(palette_css(self.accent))
        self.queue_draw()
        name, _r, _g = persona_von(c.get("theme"))
        self.lbl_name.set_text(name)
        self.lbl_status.set_text("bereit")
        pb = sprite(c.get("theme", ""), 40)
        if pb:
            self.avatar.set_from_pixbuf(pb)
        self.live = None
        self.baue_nachrichten()
        self.zeige_chat()

    def baue_nachrichten(self):
        for ch in self.msgs.get_children():
            self.msgs.remove(ch)
        for m in self.chat["nachrichten"]:
            self.msgs.pack_start(self._blase(m["rolle"], m["text"], m.get("zeit", "")), False, False, 0)
        if self.chat["nachrichten"] and self.chat["nachrichten"][-1]["rolle"] == "user":
            self._live_blase("wartet auf freie Kapazitaet ...")
        self.msgs.show_all()

    def _blase(self, rolle, text, zeit=""):
        aussen = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        aussen.set_halign(Gtk.Align.START if rolle == "pet" else Gtk.Align.END)
        box = Gtk.Box()
        box.get_style_context().add_class("msg-pet" if rolle == "pet" else "msg-user")
        lbl = Gtk.Label(xalign=0)
        lbl.set_use_markup(True)
        lbl.set_markup(fmt(text))
        lbl.set_line_wrap(True)
        lbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lbl.set_max_width_chars(38 if rolle == "pet" else 32)
        lbl.set_selectable(True)
        box.pack_start(lbl, False, False, 0)
        aussen.pack_start(box, False, False, 0)
        if zeit:
            z = Gtk.Label(label=zeit_text(zeit), xalign=0 if rolle == "pet" else 1)
            z.get_style_context().add_class("zeit")
            aussen.pack_start(z, False, False, 0)
        return aussen

    def _live_blase(self, text, stil="msg-wait"):
        """Platzhalterblase (gestrichelt) fuer wartende Antwort; mit stil='msg-pet' die entstehende Antwort."""
        if self.live and self.live["box"].get_parent() is not None:
            self.live["label"].set_markup(fmt(text))
            ctx = self.live["stil"].get_style_context()
            if stil == "msg-pet" and ctx.has_class("msg-wait"):
                ctx.remove_class("msg-wait")
                ctx.add_class("msg-pet")
                self.live["aussen"].set_halign(Gtk.Align.START)
                self.live["label"].set_selectable(True)
            return
        aussen = Gtk.Box()
        aussen.set_halign(Gtk.Align.START)
        box = Gtk.Box()
        box.get_style_context().add_class(stil)
        lbl = Gtk.Label(xalign=0)
        lbl.set_use_markup(True)
        lbl.set_markup(fmt(text))
        lbl.set_line_wrap(True)
        lbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lbl.set_max_width_chars(38)
        box.pack_start(lbl, False, False, 0)
        aussen.pack_start(box, False, False, 0)
        self.msgs.pack_start(aussen, False, False, 0)
        aussen.show_all()
        self.live = {"cid": self.chat["id"], "aussen": aussen, "box": aussen, "label": lbl, "stil": box}

    def _live_weg(self):
        if self.live:
            p = self.live["aussen"].get_parent()
            if p is not None:
                p.remove(self.live["aussen"])
        self.live = None

    def auto_scroll(self, *_a):
        adj = self.sw.get_vadjustment()
        GLib.idle_add(lambda: adj.set_value(adj.get_upper() - adj.get_page_size()) and False)

    def senden(self):
        txt = self.entry.get_text().strip()
        if not txt or self.chat is None:
            return
        self.entry.set_text("")
        zeit = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        self.chat["nachrichten"].append({"rolle": "user", "text": txt, "zeit": zeit})
        if self.chat.get("titel", "").startswith("Neues") or not self.chat.get("titel"):
            self.chat["titel"] = txt[:44] + ("..." if len(txt) > 44 else "")
        self.store.speichern(self.chat)
        self._live_weg()
        self.msgs.pack_start(self._blase("user", txt, zeit), False, False, 0)
        self.msgs.show_all()
        self._live_blase("wartet auf freie Kapazitaet ...")
        self.wartet_seit[self.chat["id"]] = GLib.get_monotonic_time() / 1e6
        self.gemeldet.discard(self.chat["id"])
        self.lane.einreihen(self.chat["id"])

    # ---------- Verlauf ----------
    def zeige_chat(self):
        self.stack.set_visible_child_name("chat")
        self.entry.set_sensitive(True)

    def zeige_verlauf(self):
        if self.stack.get_visible_child_name() == "verlauf":
            self.zeige_chat()
            return
        for ch in self.verlauf.get_children():
            self.verlauf.remove(ch)
        lst = self.store.liste()
        if not lst:
            l = Gtk.Label(label="Noch keine Gespraeche.")
            l.get_style_context().add_class("leer")
            self.verlauf.pack_start(l, False, False, 20)
        for e in lst:
            zeile = Gtk.EventBox()
            zeile.get_style_context().add_class("verlauf-zeile")
            zeile.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
            h = Gtk.Box(spacing=8)
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            t = Gtk.Label(label=e["titel"], xalign=0)
            t.set_ellipsize(Pango.EllipsizeMode.END)
            t.get_style_context().add_class("vz-titel")
            name = persona_von(e["theme"])[0]
            info = Gtk.Label(label="%s  -  %s  -  %d Nachrichten" % (name, zeit_text(e["geaendert"]), e["n"]), xalign=0)
            info.get_style_context().add_class("vz-info")
            v.pack_start(t, False, False, 0)
            v.pack_start(info, False, False, 0)
            h.pack_start(v, True, True, 0)
            if e["offen"]:
                o = Gtk.Label(label="Antwort steht aus")
                o.get_style_context().add_class("vz-offen")
                h.pack_start(o, False, False, 0)
            weg = Gtk.Button.new_from_icon_name("user-trash-symbolic", Gtk.IconSize.BUTTON)
            weg.set_relief(Gtk.ReliefStyle.NONE)
            weg.get_style_context().add_class("ikon")
            weg.set_tooltip_text("Gespraech loeschen")
            weg.connect("clicked", lambda _b, cid=e["id"]: self.loesche(cid))
            h.pack_end(weg, False, False, 0)
            zeile.add(h)
            zeile.connect("button-press-event", lambda _w, ev, cid=e["id"]: self.oeffne(cid) if ev.button == 1 else None)
            self.verlauf.pack_start(zeile, False, False, 0)
        self.verlauf.show_all()
        self.stack.set_visible_child_name("verlauf")
        self.lbl_status.set_text("Verlauf")

    def loesche(self, cid):
        self.lane.abbrechen(cid)
        self.store.loeschen(cid)
        if self.chat and self.chat["id"] == cid:
            self.chat = None
        self.stack.set_visible_child_name("chat")
        self.zeige_verlauf()
        if self.chat is None:
            self.live = None

    # ---------- Antworten vom Hintergrund ----------
    def on_lane(self, art, cid, daten):
        aktiv = self.chat is not None and self.chat["id"] == cid
        sichtbar = self.get_visible()
        if art == "status":
            grund = daten.get("grund") or ""
            if daten["status"] == "wartet":
                self.wartet_seit.setdefault(cid, GLib.get_monotonic_time() / 1e6)
                text = "wartet: %s" % grund if grund else "wartet auf freie Kapazitaet ..."
                if aktiv:
                    self.lbl_status.set_text("wartet")
                    self._live_blase(text + "\nIch hole die Antwort nach.")
                if not sichtbar and cid not in self.gemeldet and GLib.get_monotonic_time() / 1e6 - self.wartet_seit[cid] > 25:
                    self.gemeldet.add(cid)
                    pet_say("Ich komm gleich zu deiner Frage - noch beschaeftigt.")
            elif aktiv:
                self.lbl_status.set_text("denkt nach ..." if daten["status"] == "denkt" else "schreibt ...")
                if daten["status"] == "denkt":
                    self._live_blase("denke nach ..." + ("  (%s)" % grund if grund else ""))
        elif art == "delta":
            if aktiv:
                self._live_blase(daten + " \u258c", "msg-pet")
        elif art == "fertig":
            self.wartet_seit.pop(cid, None)
            if aktiv:
                self.chat = self.store.laden(cid) or self.chat
                self._live_weg()
                self.msgs.pack_start(self._blase("pet", daten["text"], daten["zeit"]), False, False, 0)
                self.msgs.show_all()
                self.lbl_status.set_text("bereit")
            if not sichtbar or not aktiv:
                kurz = daten["text"].replace("\n", " ")
                pet_say("Antwort: " + (kurz[:42] + "..." if len(kurz) > 42 else kurz), True)
        elif art == "fehler":
            if aktiv:
                self.lbl_status.set_text("Fehler, neuer Versuch")
                self._live_blase("Das hat nicht geklappt (%s).\nIch versuche es gleich noch einmal." % daten)
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="de.alien.PetChat" + os.environ.get("PETCHAT_ID", ""),
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.hold()   # bleibt als Hintergrunddienst bestehen, auch wenn das Fenster zu ist
        self.win = ChatWindow(self)

    def do_command_line(self, cl):
        args = cl.get_arguments()[1:]
        if "--show" in args:
            self.win.zeigen()
        elif "--hide" in args:
            self.win.verstecken()
        elif "--toggle" in args:
            self.win.umschalten()
        return 0


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
