#!/usr/bin/env bash
# Einrichtung fuer Linux. Bestehende Konfigurationsdateien werden NIE ueberschrieben.
#
#   ./install.sh               venv + Abhaengigkeiten + Konfig-Vorlagen
#   ./install.sh --udev        zusaetzlich USB-Regeln (braucht sudo, einmalig)
#   ./install.sh --service     zusaetzlich Autostart als Benutzerdienst (systemd --user)
#   ./install.sh --all         alles
set -euo pipefail
cd "$(dirname "$0")"
APP_DIR="$(pwd)"
VENV_DIR=".venv"
PYTHON_BIN="${PYTHON_BIN:-python3}"
DO_UDEV=0; DO_SERVICE=0
for arg in "$@"; do
  case "$arg" in
    --udev) DO_UDEV=1 ;; --service) DO_SERVICE=1 ;; --all) DO_UDEV=1; DO_SERVICE=1 ;;
    -h|--help) sed -n 2,9p "$0"; exit 0 ;;
    *) echo "Unbekannte Option: $arg"; exit 2 ;;
  esac
done

echo "==> Pruefe Python (>= 3.10)"
"$PYTHON_BIN" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || { echo "Python 3.10 oder neuer wird gebraucht."; exit 1; }

echo "==> Lege venv an: $VENV_DIR"
"$PYTHON_BIN" -m venv "$VENV_DIR"
echo "==> Installiere Abhaengigkeiten"
"$VENV_DIR/bin/pip" install --upgrade pip >/dev/null
"$VENV_DIR/bin/pip" install -r requirements.txt

echo "==> Kopiere Konfig-Vorlagen (nur falls noch nicht vorhanden)"
for name in profiles location ha_secrets; do
  if [ ! -f "config/${name}.yaml" ]; then
    cp "config/${name}.example.yaml" "config/${name}.yaml"
    echo "    config/${name}.yaml angelegt"
  else
    echo "    config/${name}.yaml existiert schon - unveraendert"
  fi
done
mkdir -p ../assets

if [ "$DO_UDEV" = 1 ]; then
  echo "==> Installiere USB-Regeln (sudo)"
  sudo install -m 644 packaging/linux/99-streamdeck.rules /etc/udev/rules.d/99-streamdeck.rules
  sudo udevadm control --reload-rules && sudo udevadm trigger
  echo "    Geraete einmal aus- und wieder einstecken."
fi

if [ "$DO_SERVICE" = 1 ]; then
  echo "==> Installiere Benutzerdienst"
  mkdir -p "$HOME/.config/systemd/user"
  sed -e "s|@APP_DIR@|$APP_DIR|g" -e "s|@PYTHON@|$APP_DIR/$VENV_DIR/bin/python3|g" \
      packaging/linux/cva-deckcontrol.service.in > "$HOME/.config/systemd/user/cva-deckcontrol.service"
  systemctl --user daemon-reload
  systemctl --user enable --now cva-deckcontrol.service
  echo "    Status: systemctl --user status cva-deckcontrol"
fi

echo
echo "Fertig. Naechste Schritte:"
[ "$DO_UDEV" = 1 ] || echo "  - USB-Rechte:   ./install.sh --udev        (ohne die Regeln findet der Treiber die Geraete evtl. nicht)"
[ "$DO_SERVICE" = 1 ] || echo "  - Autostart:    ./install.sh --service"
echo "  - Pruefen:      $VENV_DIR/bin/python -m streamdeck_driver diagnose"
echo "  - Einstellen:   $VENV_DIR/bin/python -m streamdeck_driver gui   (Tasten per Maus bauen)"
echo "  - Starten:      $VENV_DIR/bin/python -m streamdeck_driver run"
