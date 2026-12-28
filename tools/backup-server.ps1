# The family server's own backup, on this PC: everything but the library (the
# games are on the consoles, and can be added again). One file a day, the 30
# newest are kept. Needs the server's SSH name (~/.ssh/config).
#
#   tools/backup-server.ps1 -Server <ssh name>             now
#   tools/backup-server.ps1 -Server <ssh name> -EveryDay   and every day from now on
#                                       (as soon as the PC is on, if it was off)
#
# To put one back, on a new server: install maos-server, stop it, unpack the
# file in /var/lib (tar xzf), start it.
param(
    [Parameter(Mandatory = $true)][ValidatePattern('^[A-Za-z0-9._@-]+$')][string]$Server,
    [string]$Folder = "$env:USERPROFILE\maOS\server-backups",
    [switch]$EveryDay
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $Folder | Out-Null
$file = Join-Path $Folder ("maos-server-{0:yyyyMMdd-HHmmss}.tar.gz" -f (Get-Date))
$part = "$file.part"
# cmd's redirection: PowerShell 5's own would change the bytes.
cmd /c "ssh -n -o BatchMode=yes $Server ""sudo tar czf - --exclude=*.mgame --exclude=*.mapp -C /var/lib maos-server"" > ""$part"""
$code = $LASTEXITCODE
# Read whole before it counts: tar goes through every file.
$names = & "$env:SystemRoot\System32\tar.exe" -tzf $part
if ($code -gt 1 -or $LASTEXITCODE -ne 0 -or -not ($names -contains 'maos-server/consoles.json')) {
    Remove-Item $part -Force
    throw "maOS server backup failed (ssh: $code)"
}
Move-Item $part $file
Get-ChildItem $Folder -Filter 'maos-server-*.tar.gz' | Sort-Object Name -Descending | Select-Object -Skip 30 | Remove-Item
Write-Output ("{0}: {1} files, {2:N1} MB" -f $file, $names.Count, ((Get-Item $file).Length / 1MB))

if ($EveryDay) {
    $run = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File ""$PSCommandPath"" -Server $Server -Folder ""$Folder"""
    Register-ScheduledTask -TaskName 'maOS server backup' -Force `
        -Action (New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $run) `
        -Trigger (New-ScheduledTaskTrigger -Daily -At 4am) `
        -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RunOnlyIfNetworkAvailable) | Out-Null
    Write-Output 'Every day at 4:00, or when the PC is next on.'
}
