@echo off
powershell -NoProfile -Command "Stop-ScheduledTask -TaskName 'Jahreszeit Overlay' -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskName 'Jahreszeit Overlay' -Confirm:$false -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskName 'Jahreszeit Hintergrund' -Confirm:$false -ErrorAction SilentlyContinue"
echo Aufgaben entfernt. Das Overlay endet beim naechsten Abmelden oder ueber das Tray-Menue (Beenden).
pause
