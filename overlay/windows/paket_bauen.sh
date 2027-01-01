#!/bin/bash
# Baut den kopierfertigen Ordner fuer Windows. Aufruf: paket_bauen.sh ZIELORDNER [--ohne-bilder]
# Ziel muss auf einem von Windows lesbaren Laufwerk liegen (NTFS), nicht auf der Linux-Platte.
set -e
ziel="${1:?Zielordner angeben, z.B. /media/NAME/DATA/Jahreszeit-Windows}"
hier="$(cd "$(dirname "$0")" && pwd)"
j="$hier/.."
mkdir -p "$ziel/windows"
cp "$j"/{astro,feiertage,einstellungen,wetter_probe,hintergrund_waechter,simulation,konstanten,modell,tuning}.py "$ziel/"
cp "$hier"/{jahreszeit_win,winapi,probes_win,tray_qt}.py "$hier"/{UEBERGABE_CLAUDE.md,installieren.ps1,installieren.bat,deinstallieren.bat,README.md} "$ziel/windows/"
if [ "$2" != "--ohne-bilder" ]; then
  mkdir -p "$ziel/ausgabe"
  for t in "$j"/../wallpaper-edit/ausgabe/*/; do
    n="$(basename "$t")"; mkdir -p "$ziel/ausgabe/$n"
    cp "$t"/*_spanned.png "$ziel/ausgabe/$n/"   # nur die fertig zusammengesetzten Spanned-Bilder
  done
fi
sed -i 's/\r$//; s/$/\r/' "$ziel"/windows/*.ps1 "$ziel"/windows/*.bat
du -sh "$ziel"
