# Jahreszeit-Overlay

Desktop-Overlay mit Jahreszeiten-Effekten (Schnee, Laub, Blüten, Pollen, Regen, Gewitter, Nebel, Tag/Nacht mit Sonne und
Mond, Feiertage) samt Desktop-Pet. Läuft unter **Linux (GNOME/X11, GTK3 + cairo)** und **Windows 10/11 (Qt + Win32)**.
Teilt sich keinen Code mit dem Stream-Deck-Treiber, liegt nur im selben Repo.

- Gemeinsamer Kern für beide Systeme: `simulation.py` (Physik, Wetter, Himmel, Zeichnen)
- Linux: `jahreszeit.py`, Dienst: `install_dienst.sh` (systemd `--user`)
- Windows: `windows/` (siehe `windows/README.md`, noch wenig auf echtem Windows getestet)
- Einstellungen, Tuning-Datei, Leistungsmessung, Tests: siehe `ANLEITUNG.md`
- Tests: `python3 test_regression.py` (Bildvergleich, Tuning, Schneemasse); `python3 windows/tests/test_win_stub.py`
