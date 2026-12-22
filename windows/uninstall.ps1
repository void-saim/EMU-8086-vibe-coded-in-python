# emu8086 for Windows - uninstaller
# Removes the app, its shortcuts and its "Apps & features" entry.
# Your own programs and notes in Documents\emu8086 are NOT deleted.

$ErrorActionPreference = 'SilentlyContinue'
$AppName = 'emu8086 for Windows'
$Dest = Join-Path $env:LOCALAPPDATA 'Programs\emu8086'

Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) "$AppName.lnk") -Force
Remove-Item (Join-Path ([Environment]::GetFolderPath('Programs')) "$AppName.lnk") -Force
Remove-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\emu8086' -Recurse -Force
Set-Location $env:TEMP
Remove-Item $Dest -Recurse -Force

Write-Host "$AppName has been uninstalled." -ForegroundColor Green
Write-Host 'Your files in Documents\emu8086 were kept.' -ForegroundColor DarkGray
Start-Sleep -Seconds 3
