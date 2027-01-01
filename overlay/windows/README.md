# Jahreszeit-Overlay fuer Windows 10/11

Ableger des Linux-Overlays (`../jahreszeit.py`). Gleiche Effekte, gleiche Einstellungsdatei-Logik,
gleiche Wallpaper-Bilder. **Noch nie auf echtem Windows gelaufen** - auf Linux getestet wurden nur
Physik, Zeichnen und Qt-Teil mit simulierter Win32-Schicht. Fehlerberichte willkommen.

## Was funktioniert / was fehlt
| Teil | Stand |
|---|---|
| Laub/Schnee/Regen/Gewitter/Nebel, Wetter, Tag/Nacht, Sonne/Mond, Feiertage, Pfuetzen | uebernommen |
| Liegenbleiben auf Fenstern und **der Windows-Taskleiste** (auch Zweitmonitor) | Win32 `EnumWindows` + `Shell_TrayWnd` |
| Drittanbieter-Dock (z.B. macOS-artiges Dock) | `--dock-titel NAME` (Text aus Titel/Klasse des Dock-Fensters) |
| Tray-Menue, Mittelklick = Overlay an/aus | Qt `QSystemTrayIcon` |
| Pause bei Vollbild (Spiele, Video) | Fenster deckt ganzen Monitor ab |
| **Gemeinsamer Kern mit Linux** (Stand 25.12.2026): `simulation.py` enthaelt Physik, Wetter, Himmel und Zeichnen fuer beide Systeme - alle neuen Linux-Effekte (Flockentiefe, Kristalle, Glitzer, Lichter-Haufen, Klumpen, Tropfen, Wind-Drehungen, Leistungsbudget) gelten damit auch hier | uebernommen, **ungetestet auf echtem Windows** |
| Tuning-Datei `%USERPROFILE%\.config\jahreszeit\tuning.json` (Hot-Reload, Bildrate auto 30/60, Qualitaetsstufen, `"profil": true`) | uebernommen |
| Bildschirmsperre: Overlay ruht (`OpenInputDesktop`) | neu, ungeprueft |
| Musik-Reaktion | WASAPI-Loopback (Pakete `soundcard`, `numpy`) |
| GPU-Speicher-Schutz | Windows-Leistungsindikator (`typeperf`), Gesamtspeicher per `nvidia-smi`/Registry |
| Hintergrund-Waechter (15 Min) | gleiche Logik, setzt Bild per `SystemParametersInfo`, Aufgabenplanung; Wetter-Bilder (Nebel/Gewitter, keine Regen-Bilder) und weiche Ueberblendung (Pillow) |
| **Desktop-Pet (Maus-Interaktion, Sprechblasen, Status-Meldungen mit Hervorgucken)** | **fehlt** - `desktop-pet.py` ist GTK, braeuchte Qt-Neubau |
| zram/swappiness/Speicherschutz | nicht noetig, Windows hat eigene Speicherkompression |

## Installieren
1. Ordner (`Jahreszeit-Windows`) auf ein von Windows lesbares Laufwerk kopieren (Linux-Platte ist fuer Windows unsichtbar).
   Erzeugt mit `paket_bauen.sh ZIEL`.
2. Python 3.10+ von python.org (Haken "Add python.exe to PATH").
3. `windows\installieren.bat` doppelklicken. Es installiert die Pakete (PySide6-Essentials, pycairo, numpy, soundcard),
   fragt das Theme (Bilder-Ordner), legt zwei Aufgaben an (Overlay bei Anmeldung, Waechter alle 15 Min) und startet sie.

## Bedienung
- Tray-Symbol (Schneeflocke, evtl. hinter `^`): Haken pro Effekt; Mittelklick schaltet alles an/aus.
- Einstellungen: `%USERPROFILE%\.config\jahreszeit\einstellungen.conf` (`#name` = aus, live).
- Theme wechseln: Name in `%USERPROFILE%\.config\jahreszeit\theme.txt`.
- Testen ohne Aufgabe: `pythonw windows\jahreszeit_win.py --wetter regen --fps 30`; Waechter trocken:
  `python hintergrund_waechter.py --trocken`.
- Dock-Fenster: Aufgabe "Jahreszeit Overlay" -> Argumente um `--dock-titel "Nexus"` ergaenzen.
- Entfernen: `windows\deinstallieren.bat`.

## Bekannte Unsicherheiten
- Standard 30 fps (statt 60 unter Linux): Windows muss bei durchsichtigen Fenstern das ganze Bild neu zusammensetzen.
  Bei Ruckeln `--fps 20`, bei fluessiger Grafik `--fps 45`.
- Gedrehte Monitore und automatisch ausgeblendete Taskleiste: Taskleiste wird dann ignoriert.
- Bei Windows-Skalierung >100 % laeuft Qt hier bewusst in echten Pixeln (`QT_ENABLE_HIGHDPI_SCALING=0`).


## Aufbau nach dem Umbau (25.12.2026)
`jahreszeit_win.py` ist nur noch die Windows-Schicht (Qt-Fenster, Win32-Fensterliste, Tray, Threads, Zeitgeber, `flush`).
Der Rest liegt im **Projektordner eine Ebene darueber** (`simulation.py`, `konstanten.py`, `modell.py`, `tuning.py`,
`feiertage.py`, `astro.py`, `einstellungen.py`) und wird von Linux und Windows gemeinsam benutzt - eine Aenderung dort
wirkt auf beiden. `paket_bauen.sh` kopiert diese Dateien mit ins Paket.

Rauchtest auf Linux (ersetzt Qt und Win32 durch Attrappen, der Kern laeuft echt):
`python3 windows/tests/test_win_stub.py` -> schreibt `ausgabe/win_stub.png`.
