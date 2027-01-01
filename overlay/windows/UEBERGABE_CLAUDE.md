# Uebergabe fuer Claude auf dem Windows-Rechner: Jahreszeit-Overlay (Stand 2026-11-14)

Du laeufst auf einem Windows-10/11-PC des Nutzers (deutschsprachig). Dieser Ordner (`Jahreszeit-Windows`) ist ein
**Ableger eines Linux-Projekts**, das auf dem Linux-PC des Nutzers entstand. Deine Aufgabe: auf diesem Rechner
installieren, ausprobieren, Fehler beheben. Der Code wurde **nie auf echtem Windows ausgefuehrt**.

## Fuer welchen Rechner gilt das? (zuerst lesen)
Es gibt zwei Windows-Ziele. Frage den Nutzer nicht, sondern pruefe selbst, auf welchem du laeufst:
- **PC A (Dual-Boot-Seite): der Haupt-PC des Nutzers, auf dem normalerweise Linux laeuft.** Merkmale: AMD-GPU (16 GB),
  zwei Monitore (2560x1440 primaer + 1920x1080 rechts, der rechte um 49 px nach unten versetzt), Windows auf einer NVMe-Partition,
  Daten auf NTFS-Platten. Hier will der Nutzer **Overlay + Taskleiste/Dock + Wallpaper-Waechter** wie unter Linux. Siehe Abschnitt
  "Dual-Boot-Besonderheiten" unten.
- **PC B: reiner Windows-PC.** Dort laeuft das Overlay laut Nutzer inzwischen "hervorragend". Falls dort eine lokale Claude-Session
  Fixes gemacht hat, wurden sie eventuell NICHT in dieses Paket uebernommen. Wenn auf PC B Dateien aus `windows\` oder
  `hintergrund_waechter.py` von deinem Stand abweichen, bitte den Nutzer, sie mitzubringen, und deren Aenderungen uebernehmen statt
  zu ueberschreiben (Fixes dort haben Vorrang, sie wurden auf echter Hardware getestet).

## Was seit der ersten Version neu ist
- **Grauschleier weg:** Nacht-/Daemmerungs-Toenung deutlich schwaecher (Nacht 0.19 -> 0.10 Deckkraft, max. 0.15), Nebel nur noch als
  Bodennebel-Verlauf statt grauer Vollbild-Schleier. Wer es komplett aus will: `#stimmung` und `#nebel` in `einstellungen.conf`.
- **Wetter-Wallpaper:** zusaetzlich zu Jahreszeit x Tageszeit gibt es Bilder fuer Regen, Nebel und Gewitter
  (`ausgabe\<theme>\<tageszeit>_<regen|nebel|gewitter>_spanned.*`). Der Waechter nimmt sie, wenn das aktuelle Wetter (wttr.in) passt
  und der Schalter `hintergrund_wetter` an ist; sonst das Jahreszeit-Bild. Schnee bleibt das Winter-Bild.
- **Weicher Wechsel:** der Waechter blendet in ca. 6 s mit Zwischenbildern (Pillow) von altem auf neues Bild
  (Schalter `hintergrund_blenden`). Fehlt Pillow, wechselt er hart.
- Neue Schalter in `einstellungen.conf`: `hintergrund_wetter`, `hintergrund_blenden` (und `pet_status`, nur Linux, siehe unten).
- `override.json` (`%USERPROFILE%\.config\jahreszeit\override.json`) kann Jahreszeit/Tageszeit/Wetter fest vorgeben, z.B.
  `{"wetter": "regen", "tageszeit": "nacht"}` (Werte: wetter regen|nebel|gewitter|klar; fehlender Schluessel = automatisch).

## Was das Projekt ist
Ein durchklickbares Vollbild-Overlay mit Jahreszeit-Effekten (Laub, Schnee, Bluetenblaetter, Pollen) plus echtem Wetter
(wttr.in per IP-Ortung: Regen, Gewitter, Sturm, Nebel), Tag/Nacht-Toenung, Sonne/Mond, Feiertags-Effekten
(Halloween, Weihnachten, Silvester), Musik-Reaktion und Pfuetzen. Partikel bleiben auf Fensterkanten und auf der
Taskleiste liegen, die Maus pustet sie weg, verschobene Fenster schuetteln sie ab. Dazu ein "Hintergrund-Waechter":
alle 15 Min setzt er ein passendes Wallpaper (Theme x Jahreszeit x Tageszeit) aus `ausgabe/`.

## Lieferung in mehreren ZIPs (Upload-Limit)
Das Paket kam in drei Teilen an: `Jahreszeit-Windows-Code.zip` (Code + Installer + diese Datei) sowie
`Jahreszeit-Windows-Bilder-1.zip` und `-Bilder-2.zip` (Wallpaper als **JPG** statt PNG, damit sie klein genug sind).
Alle drei in denselben Zielordner entpacken, sodass `Jahreszeit-Windows\ausgabe\<theme>\...jpg` entsteht
(Ordner zusammenfuehren). Der Waechter findet PNG und JPG. Fehlen die Bilder, bleibt nur der Waechter wirkungslos.

## Aufbau
```
astro.py, feiertage.py, einstellungen.py   gemeinsam mit Linux (Sonnenstand, Feiertage, Ein/Aus-Datei)
wetter_probe.py                            fetch() holt Wetter (wttr.in)
hintergrund_waechter.py                    waehlt/setzt Wallpaper (Windows-Zweig: winapi.hintergrund_setzen)
ausgabe/<theme>/<tageszeit>_<jahreszeit>_spanned.png   fertige Wallpaper (tageszeit: tag|goldene-stunde|nacht)
windows/jahreszeit_win.py   Overlay (Qt/PySide6-Fenster, Zeichnen per pycairo in geteilten Puffer, QTimer)
windows/winapi.py           Win32 per ctypes: EnumWindows/DWM, Taskleisten, Cursor, Vollbild, Wallpaper, Mutex
windows/probes_win.py       Threads: Wetter, Musik (soundcard/WASAPI-Loopback), GPU-Speicher (typeperf)
windows/tray_qt.py          Tray-Symbol + Menue, Mittelklick = Overlay an/aus
windows/installieren.bat/.ps1, deinstallieren.bat   Pakete + Aufgabenplanung (Overlay bei Anmeldung, Waechter alle 15 Min)
```
Einstellungen: `%USERPROFILE%\.config\jahreszeit\einstellungen.conf` (Zeile mit `#name` = Effekt aus, live neu geladen),
Theme: `%USERPROFILE%\.config\jahreszeit\theme.txt`, Waechter-Log: `%USERPROFILE%\.cache\jahreszeit\waechter.log`.

## Erste Schritte
1. Python 3.10+ pruefen (`py -3 --version`). Dann `windows\installieren.bat` (oder die Pip-Pakete von Hand:
   `PySide6-Essentials pycairo numpy soundcard`). Haeufigster Stolperstein: `pycairo` ohne Wheel -> Build scheitert.
2. Zum Debuggen NICHT ueber die Aufgabe starten, sondern in einer Konsole, damit Tracebacks sichtbar sind:
   `python windows\jahreszeit_win.py --wetter regen --fps 30` (Testwetter: klar|regen|starkregen|gewitter|sturm|schnee|nebel).
   Weitere Optionen: `--jahreszeit`, `--zeit 23:30`, `--feiertag halloween|weihnachten|silvester`, `--dock-titel TEXT`.
3. Waechter trocken: `python hintergrund_waechter.py --trocken --zeit 23:30 --jahreszeit winter` (zeigt nur die Wahl).

## Dual-Boot-Besonderheiten (PC A)
- **Uhrzeit:** Windows erwartet die Hardware-Uhr in Ortszeit, Linux in UTC. Geht die Windows-Uhr nach dem Booten 1-2 h falsch, stimmen
  Tag/Nacht-Toenung, Sonne/Mond und Wallpaper-Wahl nicht. Loesung (eine Variante, dem Nutzer vorschlagen, nicht still aendern):
  Windows-Registry `HKLM\SYSTEM\CurrentControlSet\Control\TimeZoneInformation` -> DWORD `RealTimeIsUniversal` = 1.
- **Schnellstart abschalten:** Windows "Schnellstart"/Ruhezustand laesst NTFS-Platten als "unsauber" zurueck; Linux mountet sie dann nur
  lesend oder gar nicht. Vorschlag an den Nutzer: `powercfg /h off` (administrativ). Nicht ohne Zustimmung ausfuehren.
- **Monitor-Anordnung = Wallpaper-Geometrie:** die Spanned-Bilder (4480x1440) sind fuer Haupt 2560x1440 bei (0,0) und rechts 1920x1080
  bei (2560,49) gebaut. In Windows-Anzeigeeinstellungen den rechten Monitor genau so anordnen (rechts angedockt, oberer Rand 49 px
  tiefer), sonst sitzt das Bild versetzt. Windows rechnet die Anordnung relativ zum primaeren Monitor.
- **GPU-Schutz:** AMD-Karte, daher kein `nvidia-smi`; Gesamtspeicher kommt aus der Registry (`HardwareInformation.qwMemorySize`, bei
  16 GB evtl. als 64-Bit-Wert), belegter Speicher per `typeperf`. Falls der Gesamtwert fehlt, schaltet sich der Schutz ab (Meldung).
  Unter Windows laeuft VRAM-Mangel meist ueber den Systemspeicher aus, das Einfrieren wie unter Linux ist dort unwahrscheinlich.
- **Taskleiste / Dock:** Windows 11 hat unten eine volle Taskleiste (wird automatisch als Ablageflaeche erkannt). Ein macOS-artiges Dock
  ist ein Wunsch des Nutzers, aber noch nicht ausgesucht: Kandidaten sind z.B. TranslucentTB oder Windhawk (Taskleiste transparent/schlank)
  oder ein eigenes Dock-Programm; welches davon taugt, ist **ungeprueft**. Erst Overlay stabil bekommen, dann gemeinsam ein Dock auswaehlen
  und per `--dock-titel` anbinden. Auf PC B ist die Taskleistenfrage offen.
- **Wetter-Wallpaper-Bilder** sind teils JPG (Chat-Lieferung) oder PNG (grosses Paket); der Waechter findet beides.

## Zu pruefen (alles ungetestet auf echtem Windows)
- [ ] Overlay erscheint transparent ueber allen Monitoren und ist **wirklich klick-durchlaessig** (`Qt.WindowTransparentForInput`).
- [ ] Koordinaten stimmen bei Windows-Skalierung >100 %: Qt wird mit `QT_ENABLE_HIGHDPI_SCALING=0` in echten Pixeln betrieben,
      `winapi` liefert DWM-Rechtecke (`DWMWA_EXTENDED_FRAME_BOUNDS`). Wenn Haufen neben den Fensterkanten liegen: hier suchen
      (ggf. `SetProcessDpiAwareness`/PerMonitorV2 pruefen).
- [ ] Schnee/Laub bleibt auf Fenstertitelleisten und auf der **Taskleiste** liegen (`taskleisten()`: Shell_TrayWnd / Shell_SecondaryTrayWnd).
      Unter Win11 spannt die Taskleiste die volle Breite - gewollt.
- [ ] Fensterliste (`fenster_liste`) filtert richtig: keine Geister-UWP-Fenster, keine Tool-Fenster; Z-Reihenfolge unten->oben.
- [ ] Tray-Symbol sichtbar (evtl. hinter `^`), Menue-Haken schalten live, Mittelklick schaltet Overlay.
- [ ] Vollbild-Pause bei Spiel/Video (Fenster deckt ganzen Monitor ab -> Overlay dort aus).
- [ ] Musik-Reaktion (`soundcard` Loopback; falls `get_microphone(..., include_loopback=True)` mit dem Standard-Lautsprecher
      scheitert, in `probes_win.MusikThread` anpassen).
- [ ] GPU-Schutz: `typeperf "\GPU Adapter Memory(*)\Dedicated Usage" -sc 1` muss Werte liefern; Gesamtspeicher per `nvidia-smi`
      oder Registry `HardwareInformation.qwMemorySize`. Bei Fehlern wird der Schutz einfach abgeschaltet (Meldung auf der Konsole).
      Unter Windows ist er weniger noetig als unter Linux (dort fror der Desktop bei vollem VRAM ein).
- [ ] Wallpaper setzen (`SystemParametersInfoW` + Registry `WallpaperStyle=22` = Spanned) und Aufgabenplanung-Aufgaben
      "Jahreszeit Overlay" / "Jahreszeit Hintergrund" laufen (`schtasks /Query /TN "Jahreszeit Overlay"`).
- [ ] Leistung: 30 fps Standard; wenn die CPU stark belastet wird, `--fps` senken. Windows setzt bei durchsichtigen Fenstern
      das ganze Bild neu zusammen (Qt `WA_TranslucentBackground`). Mit mehreren Monitoren pruefen.

## Bekannte Luecken / Wuensche des Nutzers
- **Pet-Status/Hervorgucken fehlt**: unter Linux meldet das Pet Training, Modelle, GPU/RAM und guckt bei Wichtigem hinter Fenstern hervor (`pet_status.py`, GTK-Pet). Windows hat weder Pet noch diesen Waechter.
- **Desktop-Pet fehlt**: unter Linux gibt es ein Pet (GTK, `desktop-pet.py`), das wie ein zweiter Mauszeiger Partikel wegpustet
  und Wetter-Sprueche sagt. Im Windows-Overlay ist `pet_pos` immer `None`. Ein Qt-Neubau waere ein eigenes Vorhaben.
- **Dock/Taskleiste**: Der Nutzer will unter Windows ein macOS-artiges Dock bzw. eine saubere Taskleiste. Auf dem Dual-Boot-PC ist das
  gewuenscht, auf diesem Rechner noch offen. Das Overlay erkennt die Windows-Taskleiste automatisch; fuer ein Drittanbieter-Dock
  `--dock-titel "<Text aus Fenstertitel/Klasse>"` an die Aufgabe haengen. Ob ein bestimmtes Dock-Programm passt, ist ungeprueft.
- Unter Linux gebraucht, hier unnoetig: zram, swappiness, systemd, GNOME-Erweiterungen (Dash to Dock, Blur my Shell).

## Wie du vorgehst
- Erst reproduzieren (Konsolenstart), dann gezielt in `windows/` fixen. Die gemeinsamen Dateien im Wurzelordner
  (`astro.py`, `feiertage.py`, `einstellungen.py`, `wetter_probe.py`) nur anfassen, wenn es sein muss: der Linux-PC nutzt dieselben.
- Physik/Zeichnen sind identisch zum Linux-Overlay (`jahreszeit_win.py` ist eine Kopie mit ausgetauschter Fenster-/Eingabeschicht).
  Fehler in Zeichnen oder Physik also eher dort suchen, wo Qt/Win32 ins Spiel kommt: `OverlayFenster`, `poll_windows`, `update_docks`,
  `flush`, `on_draw`.
- Keine Systemeinstellungen, Autostart-Eintraege oder Aufgaben ohne Rueckfrage aendern ausser den beiden "Jahreszeit ..."-Aufgaben.
- Alles Gelernte (was ging, was nicht, Fixes) am Ende kurz fuer den Nutzer zusammenfassen, damit es zum Linux-PC zurueckfliessen kann.
