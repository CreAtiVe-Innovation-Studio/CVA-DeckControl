# Installiert das Jahreszeit-Overlay und den Hintergrund-Waechter fuer den aktuellen Windows-Benutzer.
# Start ueber installieren.bat (Doppelklick). Es werden keine Administratorrechte benoetigt.
$ErrorActionPreference = "Stop"
$hier = Split-Path -Parent $MyInvocation.MyCommand.Path
$paket = Split-Path -Parent $hier

Write-Host "== Python suchen =="
$py = $null
try { $py = (& py -3 -c "import sys;print(sys.executable)").Trim() } catch {}
if (-not $py) { try { $py = (Get-Command python -ErrorAction Stop).Source } catch {} }
if (-not $py) { Write-Host "Python 3.10 oder neuer fehlt. Bitte von python.org installieren (Haken 'Add to PATH')." -ForegroundColor Red; exit 1 }
$pyw = Join-Path (Split-Path -Parent $py) "pythonw.exe"
if (-not (Test-Path $pyw)) { $pyw = $py }
Write-Host $py

Write-Host "== Pakete installieren =="
& $py -m pip install --upgrade pip
& $py -m pip install PySide6-Essentials pycairo numpy soundcard pillow
if ($LASTEXITCODE -ne 0) { Write-Host "Paketinstallation fehlgeschlagen (siehe oben)." -ForegroundColor Red; exit 1 }

Write-Host "== Theme waehlen =="
$bilder = Join-Path $paket "ausgabe"
$conf = Join-Path $env:USERPROFILE ".config\jahreszeit"
New-Item -ItemType Directory -Force -Path $conf | Out-Null
if (Test-Path $bilder) {
    $themes = Get-ChildItem $bilder -Directory | ForEach-Object { $_.Name }
    Write-Host ("Verfuegbar: " + ($themes -join ", "))
    $t = Read-Host "Theme (Enter = $($themes[0]))"
    if (-not $t) { $t = $themes[0] }
    Set-Content -Path (Join-Path $conf "theme.txt") -Value $t -Encoding ascii
} else {
    Write-Host "Ordner 'ausgabe' (Wallpaper-Bilder) fehlt - Hintergrund-Waechter bleibt ohne Wirkung." -ForegroundColor Yellow
}

Write-Host "== Aufgaben anlegen =="
$overlay = Join-Path $hier "jahreszeit_win.py"
$waechter = Join-Path $paket "hintergrund_waechter.py"
$a1 = New-ScheduledTaskAction -Execute $pyw -Argument "`"$overlay`""
$t1 = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$s1 = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "Jahreszeit Overlay" -Action $a1 -Trigger $t1 -Settings $s1 -Force | Out-Null

$a2 = New-ScheduledTaskAction -Execute $pyw -Argument "`"$waechter`""
$t2 = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)
$s2 = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName "Jahreszeit Hintergrund" -Action $a2 -Trigger $t2 -Settings $s2 -Force | Out-Null

Start-ScheduledTask -TaskName "Jahreszeit Overlay"
Start-ScheduledTask -TaskName "Jahreszeit Hintergrund"
Write-Host "Fertig. Das Schneeflocken-Symbol erscheint im Infobereich (ggf. hinter dem Pfeil '^')." -ForegroundColor Green
