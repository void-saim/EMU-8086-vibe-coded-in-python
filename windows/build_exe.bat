@echo off
rem Build a standalone dist\emu8086.exe (no Python needed on the target PC).
rem Requires Python 3.11+ on the build machine.
cd /d "%~dp0"
py -3 -m pip install --upgrade pyinstaller || goto :fail
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --name emu8086 ^
  --icon emu8086_icon.ico ^
  --add-data "emu8086_icon.ico;." --add-data "emu8086_icon.png;." --add-data "emu8086_logo.png;." ^
  --add-data "fim_monitor.asm;." --add-data "sample.txt;." --add-data "examples;examples" ^
  emu8086_gui.py || goto :fail
echo.
echo Built dist\emu8086.exe
pause
exit /b 0
:fail
echo.
echo Build failed.
pause
exit /b 1
