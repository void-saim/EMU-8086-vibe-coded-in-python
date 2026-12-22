# emu8086 for Windows - one-click installer
# Developed by M. Saim - https://github.com/void-saim
#
# Per-user install (no administrator rights needed):
#   1. Finds Python 3.11+ with tkinter, or installs it (winget, else python.org).
#   2. Copies the app to %LOCALAPPDATA%\Programs\emu8086.
#   3. Creates Desktop + Start Menu shortcuts and an "Apps & features" entry.
#   4. Launches the app.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$AppName    = 'emu8086 for Windows'
$AppVersion = '0.2.1'
$Src        = Split-Path -Parent $MyInvocation.MyCommand.Path
$Dest       = Join-Path $env:LOCALAPPDATA 'Programs\emu8086'
$PyVersion  = '3.12.8'

function Write-Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }

function Test-Python([string]$exe, [string[]]$pyArgs) {
    try {
        $out = & $exe @pyArgs -c "import sys, tkinter; assert sys.version_info >= (3, 11); print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) { return ($out | Select-Object -Last 1).Trim() }
    } catch {}
    return $null
}

function Find-Python {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $p = Test-Python 'py' @('-3')
        if ($p) { return $p }
    }
    if (Get-Command python -ErrorAction SilentlyContinue) {
        $p = Test-Python 'python' @()
        if ($p) { return $p }
    }
    # A fresh install is not on PATH in this session yet, so look in the usual folders.
    $candidates = @(
        Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue
        Get-ChildItem "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue
    ) | Sort-Object FullName -Descending
    foreach ($c in $candidates) {
        $p = Test-Python $c.FullName @()
        if ($p) { return $p }
    }
    return $null
}

function Install-Python {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Step 'Installing Python 3.12 with winget (this can take a few minutes)...'
        & winget install -e --id Python.Python.3.12 --scope user --silent `
            --accept-package-agreements --accept-source-agreements | Out-Host
        if (Find-Python) { return }
    }
    Write-Step "Downloading Python $PyVersion from python.org..."
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'amd64' }
    $url = "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-$arch.exe"
    $installer = Join-Path $env:TEMP "python-$PyVersion-$arch.exe"
    Invoke-WebRequest -Uri $url -OutFile $installer -UseBasicParsing
    Write-Step 'Installing Python (per-user, silent)...'
    $proc = Start-Process -FilePath $installer -Wait -PassThru -ArgumentList @(
        '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_tcltk=1', 'Include_launcher=1', 'Include_test=0'
    )
    Remove-Item $installer -ErrorAction SilentlyContinue
    if ($proc.ExitCode -ne 0) { throw "Python installer failed (exit code $($proc.ExitCode))." }
}

function New-Shortcut([string]$path, [string]$target, [string]$arguments, [string]$workDir, [string]$icon) {
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($path)
    $lnk.TargetPath = $target
    $lnk.Arguments = $arguments
    $lnk.WorkingDirectory = $workDir
    $lnk.IconLocation = "$icon,0"
    $lnk.Description = '8086 Assembler, Emulator & Debugger - by M. Saim'
    $lnk.Save()
}

try {
    Write-Host ''
    Write-Host "  $AppName $AppVersion - Installer" -ForegroundColor Yellow
    Write-Host '  Developed by M. Saim  |  github.com/void-saim' -ForegroundColor DarkGray
    Write-Host ''

    Write-Step 'Checking for Python 3.11+ with tkinter...'
    $python = Find-Python
    if (-not $python) {
        Install-Python
        $python = Find-Python
        if (-not $python) { throw 'Python could not be installed automatically. Install it from https://www.python.org/downloads/ (tick "tcl/tk"), then run install.bat again.' }
    }
    Write-Host "    Using $python"
    $pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
    if (-not (Test-Path $pythonw)) { $pythonw = $python }

    Write-Step "Copying app to $Dest ..."
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $files = @(
        'emu8086_gui.py', 'emu8086_linux.py', 'emu8086_icon.ico', 'emu8086_icon.png', 'emu8086_logo.png',
        'emu8086_icon.svg', 'fim_monitor.asm', 'sample.txt', 'SYNTAX_GUIDE.md', 'README.md',
        'README_WINDOWS.md', 'LICENSE', 'uninstall.ps1', 'uninstall.bat'
    )
    foreach ($f in $files) {
        $p = Join-Path $Src $f
        if (Test-Path $p) { Copy-Item $p -Destination $Dest -Force }
    }
    if (Test-Path (Join-Path $Src 'examples')) {
        Copy-Item (Join-Path $Src 'examples') -Destination $Dest -Recurse -Force
    }
    Get-ChildItem $Dest -Recurse -File | Unblock-File -ErrorAction SilentlyContinue

    $script = Join-Path $Dest 'emu8086_gui.py'
    $icon = Join-Path $Dest 'emu8086_icon.ico'
    $arguments = "`"$script`""

    Write-Step 'Creating Desktop and Start Menu shortcuts...'
    $desktop = [Environment]::GetFolderPath('Desktop')
    $startMenu = [Environment]::GetFolderPath('Programs')
    New-Shortcut (Join-Path $desktop "$AppName.lnk") $pythonw $arguments $Dest $icon
    New-Shortcut (Join-Path $startMenu "$AppName.lnk") $pythonw $arguments $Dest $icon

    Write-Step 'Registering in Apps & features...'
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\emu8086'
    New-Item -Path $key -Force | Out-Null
    $uninstall = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Dest\uninstall.ps1`""
    Set-ItemProperty $key -Name DisplayName -Value $AppName
    Set-ItemProperty $key -Name DisplayVersion -Value $AppVersion
    Set-ItemProperty $key -Name Publisher -Value 'M. Saim'
    Set-ItemProperty $key -Name URLInfoAbout -Value 'https://github.com/void-saim'
    Set-ItemProperty $key -Name DisplayIcon -Value $icon
    Set-ItemProperty $key -Name InstallLocation -Value $Dest
    Set-ItemProperty $key -Name UninstallString -Value $uninstall
    Set-ItemProperty $key -Name NoModify -Value 1 -Type DWord
    Set-ItemProperty $key -Name NoRepair -Value 1 -Type DWord

    Write-Host ''
    Write-Host "  Installed! Open '$AppName' from the Desktop or Start Menu." -ForegroundColor Green
    Write-Host "  Your programs and notes are kept in Documents\emu8086." -ForegroundColor DarkGray
    Write-Host ''
    Start-Process -FilePath $pythonw -ArgumentList $arguments -WorkingDirectory $Dest
    Start-Sleep -Seconds 2
    exit 0
}
catch {
    Write-Host ''
    Write-Host "  Installation failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ''
    exit 1
}
