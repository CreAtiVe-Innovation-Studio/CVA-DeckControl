# Legt die Aufgabe "LibreHardwareMonitor" an: Start bei Anmeldung mit hoechsten Rechten (keine UAC-Abfrage mehr).
# Einmal als Administrator ausfuehren (wird von diesem Skript selbst nicht erzwungen).
$exe = "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\LibreHardwareMonitor.LibreHardwareMonitor_Microsoft.Winget.Source_8wekyb3d8bbwe\LibreHardwareMonitor.exe"
$u = "$env:USERDOMAIN\$env:USERNAME"
$a = New-ScheduledTaskAction -Execute $exe
$t = New-ScheduledTaskTrigger -AtLogOn -User $u
$p = New-ScheduledTaskPrincipal -UserId $u -LogonType Interactive -RunLevel Highest
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName "LibreHardwareMonitor" -Action $a -Trigger $t -Principal $p -Settings $s -Force | Out-Null
Start-ScheduledTask -TaskName "LibreHardwareMonitor"
Write-Output "Aufgabe angelegt und gestartet."
Start-Sleep -Seconds 5
