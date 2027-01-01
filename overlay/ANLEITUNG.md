# Anleitung: Desktop-Setup (Stand 2026-11-14)

## Pet-Chat (mit dem Pet reden)
- **Oeffnen/Schliessen:** `Super+C`, oder Tray-Symbol (Schneeflocke oben rechts) -> "Pet-Chat oeffnen", oder
  `python3 jahreszeit/pet_chat.py --toggle`. `Esc` schliesst; im Verlauf geht `Esc` zurueck zum Gespraech.
- **Fenster:** dunkle Sprechblase mit Zipfel zum Pet. Am Kopf mit der Maus verschieben, rechts unten am Griff vergroessern.
  Position und Groesse werden gemerkt. Im Normalzustand ist es unsichtbar.
- **Verlauf:** Uhr-Symbol oben = alle Gespraeche (anklicken = oeffnen, Muelleimer = loeschen, "Antwort steht aus" = noch offen).
  `+` = neues Gespraech. Gespraeche liegen in `~/.local/share/pet-chat/chats/` (eine JSON-Datei je Gespraech).
- **Persoenlichkeit:** je nach aktuellem Theme eine andere Figur (JARVIS, Captain 757, Corsair, Falke, Mitchell, Looping, Block,
  Victory). Ein Gespraech behaelt seine Figur. Der Chat kennt Datum, Uhrzeit, das Wetter (Standort per IP, wttr.in) und, optional,
  `~/.config/pet-chat/ueber_mich.md` (wie du denkst und arbeitest; aus Open WebUI uebernommen, frei editierbar,
  neu holen mit `python3 jahreszeit/chat_profil_import.py --neu`).
- **Modell/Vorrang:** Gemma 4 12B ueber llama-swap (Denken ist dort aus). Der Chat hat niedrigste Prioritaet: er wartet, wenn
  ein Training laeuft, ComfyUI arbeitet, ein anderes Modell geladen ist oder weniger als ~11 GB VRAM frei sind, holt die Antwort
  spaeter nach und bricht ab, sobald etwas anderes anrueckt. Waehrenddessen steht in der Blase "wartet: Grund". Ist das Fenster
  zu, meldet das Pet fertige Antworten (guckt hervor). Einstellungen: `~/.config/pet-chat/config.json` (z.B. `modell`).
- **Dienst:** `systemctl --user status|restart|stop pet-chat`.

## Pet
- Wechselt abwechslungsreich die Tätigkeit (Streckenflug, Kreisen, zur Maus, auf Fensterkante sitzen, Rasten/Schlafen,
  Kunststueck; Laeufer: gehen, hüpfen, sprinten, neugierig; Jarvis: driften, huschen, scannen). Laeuft ueber beide Monitore,
  physisch gleich gross.
- **Uhr:** sagt zu jeder vollen Viertelstunde die Zeit an ("10:15 - Viertel nach zehn") und guckt dafuer hervor
  (Schalter `pet_uhr`).
- **Status-Meldungen** (Schalter `pet_status`, Dienst `pet-status`): Training gestartet/fertig/abgebrochen, Modell geladen,
  ComfyUI fertig (nach 2 Min Ruhe), GPU-Speicher knapp, RAM kritisch, ausgefallene Dienste, Festplatte fast voll,
  GPU zu heiss, Internet weg/wieder da, fertige Downloads. Wichtiges: Pet guckt hinter einem Fenster hervor.
  Eigene Meldung: `printf '!Text' > ~/.config/jahreszeit/pet-say.txt` (`!` = wichtig).
- Protokoll der Taetigkeiten: `~/.cache/jahreszeit/pet.log`.

## Overlay (Laub, Schnee, Regen ...)
- Tray-Menue: Haken je Effekt (Mittelklick auf das Symbol schaltet alles). Datei: `~/.config/jahreszeit/einstellungen.conf`
  (`#name` = aus, live). Neu: `sternschnuppen` (klare Naechte), `gluehwuermchen` (warme Sommer-/Herbstabende), `pet_uhr`,
  `pet_status`, `hintergrund_wetter`, `hintergrund_blenden`.
- Laub, Schnee, Regen, Pet und Cursor passen sich den beiden unterschiedlichen Monitoren an (Groesse, Tempo, Hoehe an der Kante).
- **Sparmodus:** bei weniger als 4 GB freiem VRAM halbe Bildrate und halb so viele Partikel; unter 1,6 GB pausiert das Overlay.
- Neustart: `kill $(pgrep -f jahreszeit/jahreszeit.py | head -1)`, dann `python3 jahreszeit/jahreszeit.py &` (Autostart macht es beim Login).

## Cursor-Uebergang
- Dienst `cursor-uebergang`: gleitet die Zeigerhoehe an der Monitorkante auf die physisch passende Hoehe (10-Pixel-Band).
  Aus: `systemctl --user stop cursor-uebergang`. Feintuning: `~/.config/jahreszeit/cursor.conf` (`versatz_mm`, `aktiv`).

## Wallpaper
- Der Waechter (alle 15 Min) waehlt nach Theme, Jahreszeit, Tageszeit und Wetter (Nebel/Gewitter; Regen nur als fallender Regen im Overlay, kein Regen-Bild) und blendet weich ueber.
  Steuerung: `desktop-themes/bin/hintergrund-ctl` (auch fuer das Stream Deck), `~/.config/jahreszeit/override.json`
  (`{"wetter":"nebel","tageszeit":"nacht"}`).
- **Zweitmonitor-Bilder (neu, fertig fuer alle 8 Themes x 21 Varianten):** je Hauptbild: Flugzeug/Figur per ComfyUI entfernt + leichte
  Wolken-/Baum-Variation, dann gespiegelt, auf physisch gleiche Groesse skaliert (0,75, Versatz 49 Zeilen) und an der Naht lueckenlos.
  Einstellungen je Theme: `wallpaper-edit/horizont.json` (extra330: Neigung -0.08, Variation 35 %, Zusatz-Maske fuer Strommast; minecraft:
  Variation 70 %). Die alten rechten Bilder liegen in `ausgabe/<theme>/rechts_alt/`.
  Fortsetzen/Neu bauen nach einem Neustart: `systemctl --user start wallpaper-weiter` (wiederholbar, ueberspringt Fertiges;
  Protokoll `wallpaper-edit/weiter.log`; braucht laufendes ComfyUI und freie GPU). Nur Montage neu (CPU): `wallpaper-edit/neu_spiegeln.sh`.
  Bekannt: bei extra330 (Nacht) ist neben der Naht stellenweise eine Gras-/Himmelsstelle etwas dunkler.

## Windows
- Siehe `jahreszeit/windows/README.md` und `uebergabe/`. Die neuen Funktionen (Chat, Pet-Status, Sparmodus, Monitor-Anpassung)
  gibt es dort noch nicht.

## Noch nicht im Alltag getestet
Pet-Chat mit echtem Gemma, Hervorgucken ueber einer Fensterkante, Sternschnuppen/Gluehwuermchen live, gleitender Cursor-Uebergang,
Zweitmonitor-Bilder fuer alle Varianten.

## Wetter-Check (Regen nur wenn er wirklich da ist)
- Das Overlay und der Hintergrund-Waechter nutzen nicht mehr wttr.in (das meldete "Regen in der Naehe" bei trockenem Wetter),
  sondern **Open-Meteo + Deutscher Wetterdienst (Messstation)**. Regen/Schnee/Gewitter/Nebel gibt es nur, wenn sie bestaetigt sind
  (gemessener Niederschlag > 0, oder starkes Modellsignal mit passendem Wettercode; reines Modell-Nieseln zaehlt nicht).
- Geprueft wird alle 5 Minuten. Jeder Lauf steht in `~/.cache/jahreszeit/wetter-check.log` (Rohwerte beider Quellen + Entscheidung).
- Sofort-Check von Hand: `python3 jahreszeit/wetter_probe.py --pruefen` (zeigt beide Quellen und ob es im Overlay regnet).
- Ort: `~/.config/jahreszeit/ort.json` ({"lat":..,"lon":..}); wird beim ersten Start per IP ermittelt.

## Pet + Marti, Erinnerungen, Pet-Leben
- **Marti im Pet-Chat:** Schreib im Chat `Marti, <Frage>` (oder `@marti ...`) - die Frage geht an Marti (Push-to-talk-Dienst, :8787 /nachricht, dieselben
  eingeschraenkten Rechte wie am Telefon), seine Antwort steht in der Sprechblase. Alles andere beantwortet weiter Gemma.
- **Marti meldet ueber das Pet:** Alle Meldungen des Jarvis-Melders (Kette fertig, GPU heiss, Platte voll ...) erscheinen auch als Sprechblase des Pets
  ("Marti: ..."); wichtige/kritische lassen es hinter dem Fenster hervorgucken.
- **Briefkasten fuer alles:** `pet-say "Text"` (oder `pet-say -w "Text"` = wichtig) aus jedem Skript. Landet in `~/.config/jahreszeit/pet-spool/`.
- **Befehle im Chat (ohne Modell, sofort):** `erinnere mich in 20 Minuten an die Waesche`, `erinnere mich um 15:30 an ...`, `erinnere mich morgen um 9 an ...`,
  `timer 10 min`, `pomodoro` / `pomodoro stop`, `erinnerungen`, `erinnerungen loeschen`, `pausen an|aus` (Pausen-Coach: nach 50 Min Dauerarbeit ein Stups).
  Faellige Erinnerungen: Sprechblase + Benachrichtigung. Gespeichert in `~/.config/jahreszeit/erinnerungen.json`.
- **Pet-Leben** (Schalter `pet_leben`): tageszeitabhaengige Energie (nachts mehr Schlaf, vormittags lebhaft), jede Figur mit Eigenheiten (extra330 = Kunstflug,
  b757 = Warteschleifen, fortnite = zappelig ...), schlaeft nach 5 Min ohne Eingabe ein und begruesst dich bei der Rueckkehr, tanzt zu Musik, Maus laenger
  am Pet = Streicheln (Herzchen), Zahnrad beim Training, Kostuem: Muetze (1.12.-6.1.), Partyhut (Silvester), Kuerbis (24.10.-1.11.), taegliche Begruessung.

## Marti steuert das Pet / das Pet reagiert auf Marti
- **Reaktion (automatisch):** Halte ich die Sprechtaste, kommt das Pet zur Maus (rote Aufnahme-Punkte). Marti denkt: drei springende Punkte. Zeigt Marti sein Antwortfenster,
  fliegt das Pet neben das Fenster, waehrend Marti spricht, laufen Schallwellen am Pet (Zustand aus `~/.cache/jahreszeit/marti_zustand.json`, geschrieben vom Push-to-talk-Dienst).
- **Steuerung per Stimme/Text** (ohne Sprachmodell, sofort): "Lass das Pet tanzen", "Pet, komm her", "Sag dem Pet guten Morgen", "Pet soll schlafen" / "Pet aufwecken",
  "Pet mach ein Kunststueck", "Pet mit Muetze". Marti kennt das Werkzeug `pet_steuern` ausserdem selbst (sagen, tanzen, schlafen, aufwecken, hinfliegen zu maus|marti|fenster|links|rechts|mitte,
  Aktivitaet, Kostuem). Von Hand: `curl -X POST "http://127.0.0.1:8785/pet/steuern?aktion=tanzen&sekunden=20"`.

## Paket 3: Chat-Persoenlichkeit und Spiele
- **Stimmung:** Die Antworten des Pets sind je nach Tageszeit, laufendem Training und Wetter etwas muede, lebhaft, gespannt oder nachdenklich - dezent im Ton, nicht erklaert.
- **Insider:** Nach etwa 6 neuen Nachrichten merkt sich das Pet (mit demselben Modell, nur wenn die GPU frei ist) 1-3 kurze Insider/Vorlieben und greift sie spaeter gelegentlich auf.
  Nichts Sensibles (Zahlen, Passwoerter, Links werden aussortiert). Anzeigen: `was weisst du ueber uns`, loeschen: `vergiss die insider`. Datei: `~/.config/pet-chat/gedaechtnis.json`.
- **Spiele (sofort, ohne Modell):** `quiz` (5 Fragen, je Figur eigene Themen), `galgenmaennchen`, `zahlenraten`, `wuerfel`, `muenze`, `highscore`, `stop`. Jede Figur kommentiert in ihrem Ton.
- **Ruhigere Bewegung:** Das Pet fliegt zu Zielen und beim Hervorgucken mit weichem Anfahren/Abbremsen und leichtem Bogen (kein Rasen), kommt erst nach ~1 s Zuhoeren zur Maus und
  sinkt beim Hervorgucken sichtbar hinter die Fensterkante, statt dort aufzutauchen.

## Landen, Abheben und mehr Abwechslung
- **Schlafen mit Landeanflug (fliegende Figuren):** Vor dem Rasten fliegt das Pet einen echten Anflug: Einflugpunkt, flacher Endanflug mit Abfangbogen, langes Ausrollen. Drei Varianten
  (gerader Gleitanflug, Platzrunde mit Gegenanflug, S-Kurven), gelandet wird am Boden oder manchmal auf einer Fensterkante. Danach Startlauf und Steigflug statt Hochspringen
  (auch beim Aufwecken nach Inaktivitaet).
- **Neue Aktivitaeten:** fliegend `acht` (liegende Acht), `gleiten` (langer Gleitflug), `sturzflug`, `fensterlanden` (Zwischenlandung wach); laufend `umschauen`, `winken`;
  schwebend `spirale`, `pendeln`. Jede Figur gewichtet sie anders (extra330 mehr Acht und Sturzflug, b757 mehr Gleiten und Fensterlanden, fortnite winkt gern ...).

## Realismus-Ausbau (24.12.2026, nach Vergleich mit Mac-Projekten wie Snowfall/SnowPals/DeskPals)
- **Flocken mit Tiefe:** jede Schneeflocke hat eine Tiefe (z 0,45 bis 1,0): ferne sind klein, blass und langsamer und fallen HINTER Fenstern vorbei (setzen sich dort nicht ab); nahe grosse Flocken sind sechsarmige Eiskristalle, die sich drehen.
- **Schneehaufen mit Licht:** weiche Oberflaeche (Catmull-Rom), Licht von links oben (helle/schattige Flanken), blaeuliche Tiefe, pudriger Rand, feste Glitzerpunkte; an den Fensterecken laufen die Haufen abgerundet aus.
- **Klumpen:** schwere Haufen an den Fensterenden rutschen als 2-3 Schneeklumpen ab und fallen auf das, was darunter liegt (Masse bleibt erhalten).
- **Regentropfen:** bei Regen/Naesse bilden sich an den Unterkanten der Fenster Tropfen (wachsen, fallen, spritzen auf dem Fenster darunter).
- **Pet-Physik (desktop-pet.py):** Fliegende Pets, die auf einem Fenster sitzen oder schlafen, fahren beim Verschieben mit; wird das Fenster zu schnell bewegt (> 1500 px/s) oder verschwindet es, starten sie mit einem Ausruf. Laufende Pets (minecraft, fortnite) huepfen neu auf Fenster (Aktivitaet "fensterhuepfen"): Anlauf, Sprung im Bogen, oben spazieren (faehrt mit), im Bogen wieder hinunter; vom Fenster geschleudert fallen sie zu Boden.
- Testhilfe ohne Overlay: `python3 test_zeichnen.py ausgabe.png` rendert Haufen/Flocken/Tropfen in eine PNG-Datei.
- Bereits vorher vorhanden (nicht neu): Feiertage (Halloween, Weihnachten mit Lichterkette, Silvester), Gluehwuermchen, Sternschnuppen, Pfuetzen.
- **Weitere Laeufer-Aktivitaeten (desktop-pet.py, nur minecraft/fortnite):** "dockhuepfen" (huepft auf das Dock und von Symbol zu Symbol; Symbole per AT-SPI aus `pet_ziele.py dock`), "klettern" (geht an den Bildschirmrand, dreht sich zur Wand, klettert hoch, haelt sich kurz, klettert hinunter oder faellt), Variante "haengen" bei "fensterhuepfen" (greift die Fensterkante, zappelt, zieht sich hoch), "oberflaeche" (steht auf Buttons/Eingabefeldern/Leisten des aktiven Fensters per AT-SPI `pet_ziele.py ui`; klappt nur bei Programmen, die Barrierefreiheit anbieten - Firefox/Electron registrieren sich standardmaessig nicht, dann bricht die Aktivitaet still ab).
- Fliegende Pets (z.B. b757) nutzen davon nur das Mitfahren auf Fenstern.

## Professionalisierung (24.12.2026, Teil 3)

### Aufbau der Dateien
| Datei | Inhalt |
|---|---|
| `jahreszeit.py` | Overlay-Fenster, Physik (`step`), Zeichnen (`draw_*`), Haupt-Schleife |
| `konstanten.py` | Wetter-Codes, Pet-Sprueche/-Parameter, Farben, `SEASONS` |
| `modell.py` | `Particle`, `Drop`, `Pile` (Schneehaufen), `WinInfo` |
| `gpu.py` | freier VRAM (sysfs) und Schwellen fuer Sparmodus/Pause |
| `simulation.py` | Gemeinsamer Kern (Physik, Wetter, Himmel, Zeichnen) - `Overlay` in `jahreszeit.py` (GTK) und `windows/jahreszeit_win.py` (Qt) erben davon; Plattform-Haken `primary_geo()`, `clip_region()` |
| `tuning.py` | Tuning-Datei mit Hot-Reload und das Leistungsbudget (`Budget`) |
| `test_zeichnen.py` / `test_regression.py` | deterministischer Offline-Renderer und der Regressionstest |

### Tuning-Datei `~/.config/jahreszeit/tuning.json`
Wird beim ersten Start angelegt, Aenderungen gelten sofort (Log: "tuning.json neu geladen"). Falsche Werte oder
kaputtes JSON fallen auf den Standard bzw. die letzten guten Werte zurueck. Schluessel: `schnee_aufbau`, `sweep_masse`,
`erode_max`, `regen_max`, `partikel_faktor`, `kristalle`, `glitzer`, `tropfen`, `klumpen`, `qualitaet`, `budget_anteil`.

### Leistungsbudget und Qualitaetsstufen
Das Overlay misst je Bild Rechen- plus Zeichenzeit. Liegt der Mittelwert 4 s lang ueber `budget_anteil` (55 %) der Bildzeit,
sinkt die Stufe; erst nach 30 s deutlich darunter steigt sie wieder (kein Flattern). Stufen: 0 voll, 1 leicht (keine Kristalle,
kein Glitzer, keine neuen Tropfen, 25 % weniger Partikel), 2 minimal (zusaetzlich keine Klumpen, halbe Partikelzahl).
Fest einstellen mit `"qualitaet": 0|1|2`, automatisch mit `"auto"`. Jeder Wechsel steht im Log.

### Pausen und Robustheit
- Bildschirmsperre (GNOME ScreenSaver, DBus `ActiveChanged`): Overlay rechnet und zeichnet nicht.
- Vollbild-Fenster pausieren den betroffenen Monitor (Schalter `vollbild_pause`), VRAM-Schutz wie bisher.
- Monitor-Anordnung geaendert (an-/abstecken, Aufloesung): nach 3 s Beenden mit Exit-Code 75, der Dienst startet neu.
- systemd-Benutzerdienst `jahreszeit-overlay.service` (`install_dienst.sh`): `Restart=on-failure`, `MemoryMax=600M`, niedrige
  CPU-/IO-Prioritaet. Log: `journalctl --user -u jahreszeit-overlay -f`. Stoppen: `systemctl --user stop jahreszeit-overlay`
  (bleibt dann aus; Tray "Beenden" ebenfalls).

### Tests
`python3 test_regression.py` prueft Bilder (3 Szenen gegen `referenz/*.png`), Tuning, Budget und Haufen-Masse.
Nach einer *gewollten* optischen Aenderung: `python3 test_regression.py --neu`, Bilder ansehen, dann committen.
Pet-Abkuehlzeiten: `python3 desktop-themes/tests/test_pet_cooldown.py`.
Git-Hook `pre-commit` fuehrt den Regressionstest aus (umgehen nur mit `git commit --no-verify`).

### Pet
- `COOLDOWN` in `desktop-pet.py`: auffaellige Aktivitaeten (Fensterhuepfen 50 s, Dockhuepfen 90 s, Klettern 120 s,
  Oberflaeche 150 s ...) kommen nach dem Start so lange nicht wieder.
- `oberflaeche` ohne AT-SPI (Firefox, ZapZap, Nautilus): Fallback auf Kopf- und Fussleiste aus der Fenstergeometrie.

### Leistungsmessung (24.12.2026, Teil 4)
`"profil": true` in tuning.json schreibt alle 10 s eine `PROFIL`-Zeile (ms/s je Rechen-/Zeichenteil). Befund:
- Der teure Teil ist der **X-Server**, nicht Python: bei 60 Bildern/s und ca. 300 Flocken belegte Xorg 60-100 % eines Kerns
  (ohne Overlay ca. 3 %). Die Last waechst mit Bildrate und Flockenzahl; Bildflaeche/Zahl der Rechtecke aendern daran wenig.
  Gemessen: 60 fps 74 %, 30 fps 37 %, 20 fps 30 %.
- Deshalb `"bildrate": 0` = automatisch: 30 Bilder/s im Ruhezustand, 60 bei schneller Maus/Pet (>250 px/s) oder Sturm, nach
  2 s Ruhe zurueck auf 30. Feste Zahl in `bildrate` schaltet das ab.
- Gebuendeltes Zeichnen aller Flocken in einem Pfad war langsamer (cairo legt eine riesige Maske an) und wurde zurueckgebaut.
- `"neuzeichnen"`: `kacheln` (Standard) | `rechtecke` | `baender` | `voll` - nur zum Messen; `kacheln` war am besten.
- Gefunden und behoben: Weihnachts-Effekte und Schneeschmelze (ab +1 Grad) erzwangen in jedem Bild ein Komplett-Neuzeichnen;
  jetzt melden sie nur die betroffenen Bereiche (`Feiertag.step(..., mark, mark_rect)`).
- Lichterkette (Weihnachten) liegt auf dem Hauptmonitor jetzt unter der GNOME-Leiste (`LICHT_Y_PRIMAER`): ihr Glanz blinkte
  vorher in die Uhr-Leiste hinein.

### Flackern der GNOME-Leiste (24.12.2026)
- Messung: `python3 tools/panel_flackern.py 120` nimmt den Leistenbereich auf und meldet Helligkeitsspruenge mit Uhrzeit.
  Ergebnis: ohne Overlay 0 Ausreisser in 120 s, mit Overlay vereinzelt 1 Bild mit +55..60 Helligkeit (alle ca. 1-2 Minuten,
  auch bei ruhender Maus); in einem weiteren 150-s-Lauf keiner. Ursache nicht eindeutig bewiesen.
- Behoben, weil naheliegend: Blitz spart die Leiste aus (`PANEL_HOEHE`), Lichterkette liegt darunter, und der Himmel
  (`update_sky`) loest nur noch bei sichtbarer Aenderung ein Komplett-Neuzeichnen aus (vorher alle 15 s).
- Mit `"profil": true` steht jeder Komplett-Neuzeichen-Ausloeser (`FULL <Uhrzeit> Zeile N`) im Log.

### Ursache des Leisten-Flackerns gefunden (25.12.2026)
`tools/panel_flackern.py` speichert jetzt Bilder der hellen Ausreisser (`ausgabe/leiste_*.png`). Sie zeigten: die durchscheinende
GNOME-Leiste (Blur-my-Shell, `panel blur=true`) wechselte fuer ca. 1-2 s im 10-Hz-Takt zwischen dunkel und hell. Ohne Overlay
trat das nie auf, mit Overlay in Schueben (bis 14 Ausreisser/min). Blur-my-Shell rechnet die Leiste neu, wenn das Overlay-Fenster
ueber ihr Schaden meldet (Flocken, Tint, Lichterkette).
Behebung: Der Streifen der Leiste (`PANEL_HOEHE`, 34 px) wird auf dem Hauptmonitor nie bemalt und nie als Schaden gemeldet
(`Overlay._schaden`, Clip in `_on_draw`). Messung danach: 0 Ausreisser in 270 s. Die Flocken verschwinden dafuer hinter der Leiste.
