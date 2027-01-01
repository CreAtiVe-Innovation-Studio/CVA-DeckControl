#!/bin/bash
# Startet das Overlay erst, wenn GNOME Shell mit Erweiterungen (Dock, Blur ...) fertig geladen ist und die
# Uebersicht (Overview) beim Anmelden durch ist. Ein zu frueh erscheinendes Vollbild-Overlay liess das Bild flackern.
HIER="$(cd "$(dirname "$0")" && pwd)"
MIN_ALTER=45     # Sekunden, die gnome-shell mindestens laufen muss
for i in $(seq 1 120); do
    pid=$(pgrep -u "$USER" -x gnome-shell | head -1)
    if [ -n "$pid" ]; then
        alter=$(ps -o etimes= -p "$pid" | tr -d ' ')
        last=$(awk '{print $1}' /proc/loadavg)
        # Shell lange genug oben und der Rechner nicht mehr im Anmelde-Ansturm (Load < 6 Kerne-Faktor)
        if [ "${alter:-0}" -ge "$MIN_ALTER" ] && awk -v l="$last" 'BEGIN{exit !(l<4)}'; then break; fi
    fi
    sleep 1
done
sleep 2
exec /usr/bin/python3 "$HIER/jahreszeit.py" "$@"
