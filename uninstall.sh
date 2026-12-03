#!/usr/bin/env bash
# Entfernt Dienst und USB-Regeln. Konfiguration (config/), assets/ und das venv bleiben erhalten.
set -euo pipefail
echo "==> Stoppe und entferne Benutzerdienst"
systemctl --user disable --now cva-deckcontrol.service 2>/dev/null || true
rm -f "$HOME/.config/systemd/user/cva-deckcontrol.service"
systemctl --user daemon-reload || true
if [ -f /etc/udev/rules.d/99-streamdeck.rules ]; then
  echo "==> Entferne USB-Regeln (sudo)"
  sudo rm -f /etc/udev/rules.d/99-streamdeck.rules
  sudo udevadm control --reload-rules
fi
echo "Fertig. Deine Konfiguration liegt weiter in config/."
