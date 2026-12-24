# pair-console.ps1: gives the console its Dock (docs/KUBB.md, step 3).
#
# Takes ~/dock/console-dock.cfg from the Dock (made by install-dock.sh: the
# network's name and password, the link's key) over SSH, and puts it in the
# console's /data/adb/maos/dock.cfg (root only, 600) over USB. Then restarts
# maOS, which reads it at start. The file never stays on the PC.
#
#   powershell -ExecutionPolicy Bypass -File tools/dock/pair-console.ps1 -Dock user@kubb.local
#
# The console must be plugged in over USB (adb), rooted (Magisk: allow the
# shell once), with maOS's shell 0.4.83 or later.

param(
  [Parameter(Mandatory = $true)][string]$Dock,   # the Dock over SSH: user@host
  [switch]$RemoveOld                             # remove the old maos-dock.sh (scrcpy only, before maOS 0.4.74)
)
$ErrorActionPreference = 'Stop'

& adb get-state 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'No console over USB (adb devices)' }
$root = (& adb shell "su -c id" 2>$null) -join ''
if ($root -notmatch 'uid=0') { throw 'No root on the console: allow the shell in Magisk, then run this again' }

$version = ((& adb shell "dumpsys package com.maos.launcher") -match 'versionName=') -replace '.*versionName=', ''
$v = [version]($version | Select-Object -First 1).Trim()
if ($v -lt [version]'0.4.83') { throw "maOS's shell is $v on the console: 0.4.83 or later is needed (update it first)" }

$old = (& adb shell "su -c 'ls /data/adb/service.d/maos-dock.sh 2>/dev/null'") -join ''
if ($old) {
  if (-not $RemoveOld) { throw 'The old maos-dock.sh is still in /data/adb/service.d: maOS leaves the Dock to it. Run again with -RemoveOld' }
  & adb shell "su -c 'rm /data/adb/service.d/maos-dock.sh'" | Out-Null
}

$tmp = [System.IO.Path]::GetTempFileName()
try {
  & ssh $Dock 'cat ~/dock/console-dock.cfg' > $tmp
  if ($LASTEXITCODE -ne 0) { throw "Could not read ~/dock/console-dock.cfg on $Dock (install-dock.sh first)" }
  # LF line ends, as Android reads them.
  $text = ((Get-Content $tmp) -join "`n") + "`n"
  if ($text -notmatch '(?m)^KEY=[0-9a-f]{64}$' -or $text -notmatch '(?m)^SSID=' -or $text -notmatch '(?m)^PASS=') { throw 'The Dock gave an incomplete file' }
  [System.IO.File]::WriteAllText($tmp, $text)
  & adb push $tmp /data/local/tmp/maos-dock.cfg | Out-Null
  & adb shell "su -c 'mkdir -p /data/adb/maos && cat /data/local/tmp/maos-dock.cfg > /data/adb/maos/dock.cfg && chown 0:0 /data/adb/maos/dock.cfg && chmod 600 /data/adb/maos/dock.cfg; rm -f /data/local/tmp/maos-dock.cfg'" | Out-Null
} finally {
  Remove-Item $tmp -ErrorAction SilentlyContinue
  & adb shell "rm -f /data/local/tmp/maos-dock.cfg" 2>$null | Out-Null
}
$check = (& adb shell "su -c 'stat -c %a:%u /data/adb/maos/dock.cfg; grep -c ^KEY= /data/adb/maos/dock.cfg'") -join ' '
if ($check -notmatch '^600:0 1') { throw "dock.cfg is not as it should be on the console ($check)" }

# maOS reads dock.cfg at start. Killed as root: Android refuses "am force-stop"
# for it (a protected package). The console's network first: made with the old
# password, it would outlive maOS and the Dock could never join it.
$before = (& adb shell "su -c 'pidof com.maos.launcher'") -join ''
& adb shell "su -c 'cmd wifi stop-softap >/dev/null 2>&1; kill `$(pidof com.maos.launcher) 2>/dev/null; true'" | Out-Null
Start-Sleep -Seconds 2
& cmd /c "adb shell am start -n com.maos.launcher/.MainActivity >nul 2>nul"
Start-Sleep -Seconds 2
$after = (& adb shell "su -c 'pidof com.maos.launcher'") -join ''
if (-not $after -or $after -eq $before) { throw 'maOS did not restart on the console: restart the console, it then reads its Dock' }
Write-Host "Paired: the console knows its Dock ($Dock). Turn the console's screen on near the Dock, a TV plugged in."
