#!/bin/bash
# Baut die Chat-tauglichen Uebergabe-Pakete (je unter 30 MiB) nach ../../uebergabe/ und aktualisiert das PNG-Paket
# auf der DATA-Platte. Aufruf ohne Argumente. Bilder: nur *_spanned (Jahreszeit- und Wetter-Varianten), als JPG.
set -e
hier="$(cd "$(dirname "$0")" && pwd)"
proj="$(cd "$hier/../.." && pwd)"
ziel="$proj/uebergabe"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$ziel"
rm -f "$ziel"/Jahreszeit-Windows-Code.zip "$ziel"/Jahreszeit-Windows-Bilder-*.zip
"$hier/paket_bauen.sh" "$tmp/code/Jahreszeit-Windows" --ohne-bilder >/dev/null
cp "$hier/UEBERGABE_CLAUDE.md" "$ziel/"
(cd "$tmp/code" && zip -qr "$ziel/Jahreszeit-Windows-Code.zip" Jahreszeit-Windows)
python3 - "$proj" "$tmp" <<'PY'
import glob, os, sys
from PIL import Image
proj, tmp = sys.argv[1:3]
themes = sorted({f.split("/")[-2] for f in glob.glob(proj + "/wallpaper-edit/ausgabe/*/*_spanned.png")})
for t in themes:
    os.makedirs(f"{tmp}/bilder/{t}/Jahreszeit-Windows/ausgabe/{t}", exist_ok=True)
    for f in sorted(glob.glob(f"{proj}/wallpaper-edit/ausgabe/{t}/*_spanned.png")):
        Image.open(f).convert("RGB").save(f"{tmp}/bilder/{t}/Jahreszeit-Windows/ausgabe/{t}/{os.path.basename(f)[:-4]}.jpg", quality=88)
open(tmp + "/themes", "w").write(" ".join(themes))
PY
n=0; set -- $(cat "$tmp/themes")
while [ $# -gt 0 ]; do
  n=$((n+1)); paar=("$1"); shift; [ $# -gt 0 ] && { paar+=("$1"); shift; }
  mkdir -p "$tmp/z$n/Jahreszeit-Windows/ausgabe"
  for t in "${paar[@]}"; do cp -r "$tmp/bilder/$t/Jahreszeit-Windows/ausgabe/$t" "$tmp/z$n/Jahreszeit-Windows/ausgabe/"; done
  (cd "$tmp/z$n" && zip -qr -0 "$ziel/Jahreszeit-Windows-Bilder-$n.zip" Jahreszeit-Windows)
done
ls -lh "$ziel"/Jahreszeit-Windows-Code.zip "$ziel"/Jahreszeit-Windows-Bilder-*.zip
# Optional: zusaetzlich einen kopierfertigen Ordner auf einem Windows-lesbaren Laufwerk pflegen (JAHRESZEIT_WIN_ZIEL=Pfad)
if [ -n "$JAHRESZEIT_WIN_ZIEL" ] && [ -d "$JAHRESZEIT_WIN_ZIEL" ] && [ -w "$JAHRESZEIT_WIN_ZIEL" ]; then "$hier/paket_bauen.sh" "$JAHRESZEIT_WIN_ZIEL/Jahreszeit-Windows"; fi
