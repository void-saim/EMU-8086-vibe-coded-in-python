@echo off
rem emu8086 for Windows - run straight from this folder without installing.
cd /d "%~dp0"
where pyw >nul 2>&1
if not errorlevel 1 (
  start "" pyw -3 emu8086_gui.py %*
  exit /b 0
)
for %%P in (pythonw.exe) do if not "%%~$PATH:P"=="" (
  start "" pythonw emu8086_gui.py %*
  exit /b 0
)
echo Python 3 was not found.
echo Double-click install.bat instead: it installs Python automatically.
echo.
pause
