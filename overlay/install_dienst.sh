#!/bin/bash
# Richtet das Overlay als systemd-Benutzerdienst mit automatischem Neustart ein (Autostart-Eintrag startet den Dienst).
set -e
HIER="$(cd "$(dirname "$0")" && pwd)"
mkdir -p ~/.config/systemd/user ~/.config/autostart
cp "$HIER/systemd/jahreszeit-overlay.service" ~/.config/systemd/user/
systemctl --user daemon-reload
if [ -f ~/.config/autostart/jahreszeit.desktop ] && ! grep -q systemctl ~/.config/autostart/jahreszeit.desktop; then
    cp ~/.config/autostart/jahreszeit.desktop "$HIER/systemd/jahreszeit.desktop.vorher"
fi
cat > ~/.config/autostart/jahreszeit.desktop <<DESK
[Desktop Entry]
Type=Application
Name=Jahreszeit-Overlay
Exec=systemctl --user start jahreszeit-overlay.service
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=5
NoDisplay=true
DESK
echo "Dienst installiert. Starten: systemctl --user start jahreszeit-overlay   Log: journalctl --user -u jahreszeit-overlay -f"
