"""Tray-Symbol mit Menue (Qt) - gleiche Schnittstelle wie einstellungen.Tray unter Linux.
Mittelklick schaltet das Overlay direkt um."""
import os
import subprocess
import sys

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from einstellungen import CONF_PATH, EFFEKTE


def _icon(zustand):
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    farbe = {"an": QColor(150, 210, 255), "aus": QColor(150, 150, 150), "pause": QColor(255, 170, 60)}[zustand]
    p.setPen(QPen(farbe, 5, Qt.SolidLine, Qt.RoundCap))
    import math
    c = QPointF(32, 32)
    for k in range(6):
        a = k * math.pi / 3
        e = QPointF(32 + 26 * math.cos(a), 32 + 26 * math.sin(a))
        p.drawLine(c, e)
        for s in (-0.5, 0.5):
            m = QPointF(32 + 17 * math.cos(a), 32 + 17 * math.sin(a))
            p.drawLine(m, QPointF(m.x() + 8 * math.cos(a + s * 2), m.y() + 8 * math.sin(a + s * 2)))
    if zustand == "aus":
        p.setPen(QPen(QColor(220, 60, 60), 6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(8, 56, 56, 8)
    p.end()
    return QIcon(pm)


class TrayQt:
    def __init__(self, settings, on_change, on_quit):
        self.settings = settings
        self.on_change = on_change
        self.items = {}
        self.ok = QSystemTrayIcon.isSystemTrayAvailable()
        if not self.ok:
            return
        self.icons = {z: _icon(z) for z in ("an", "aus", "pause")}
        self.tray = QSystemTrayIcon(self.icons["an"])
        self.tray.setToolTip("Jahreszeit-Overlay")
        self.menu = QMenu()
        self.status = self.menu.addAction("Jahreszeit-Overlay")
        self.status.setEnabled(False)
        self.menu.addSeparator()
        for key, desc in EFFEKTE:
            act = QAction(desc.replace("Mittelklick auf das Symbol schaltet direkt", "Mittelklick auf das Symbol"),
                          self.menu, checkable=True)
            act.setChecked(settings.get(key))
            act.toggled.connect(lambda checked, k=key: self.on_toggled(k, checked))
            self.menu.addAction(act)
            self.items[key] = act
            if key == "overlay":
                self.menu.addSeparator()
        self.menu.addSeparator()
        opn = self.menu.addAction("Einstellungsdatei oeffnen")
        opn.triggered.connect(lambda: os.startfile(CONF_PATH) if sys.platform == "win32"
                              else subprocess.Popen(["xdg-open", CONF_PATH]))
        quit_act = self.menu.addAction("Beenden")
        quit_act.triggered.connect(on_quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.on_activated)
        self.tray.show()

    def on_activated(self, grund):
        if grund == QSystemTrayIcon.MiddleClick:
            self.items["overlay"].toggle()

    def on_toggled(self, key, checked):
        if checked != self.settings.get(key):
            self.settings.set(key, checked)
            self.on_change()

    def sync(self):
        if not self.ok:
            return
        for key, act in self.items.items():
            if act.isChecked() != self.settings.get(key):
                act.blockSignals(True)
                act.setChecked(self.settings.get(key))
                act.blockSignals(False)

    def update_icon(self, on, paused):
        if not self.ok:
            return
        z = "aus" if not on else "pause" if paused else "an"
        self.tray.setIcon(self.icons[z])
        self.tray.setToolTip("Jahreszeit-Overlay: " + {"an": "an", "aus": "aus", "pause": "pausiert"}[z])

    def set_status(self, text):
        if self.ok:
            self.status.setText(text)
