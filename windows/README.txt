====================================================================
  emu8086 for Windows - 8086 Assembler, Emulator & Debugger
  Developed by M. Saim
  GitHub:   https://github.com/void-saim
  LinkedIn: https://www.linkedin.com/in/saim-bhatti-a250b4376
====================================================================

Works on Windows 10 and Windows 11. No administrator rights needed.


--------------------------------------------------------------------
1. INSTALL (one click)
--------------------------------------------------------------------

  1. If you downloaded a ZIP file, right-click it and choose
     "Extract All..." first. Do not run it from inside the ZIP.
  2. Open the extracted folder and double-click:

         install.bat

  The installer:
    - installs Python 3.12 automatically if you don't have it
      (this needs an internet connection and takes a few minutes),
    - installs the app for your Windows user,
    - adds an "emu8086 for Windows" icon to your Desktop and Start Menu,
    - opens the app.

  If Windows shows "Windows protected your PC", click
  "More info" and then "Run anyway".


--------------------------------------------------------------------
2. RUN THE APP
--------------------------------------------------------------------

  After installing, double-click "emu8086 for Windows" on the
  Desktop, or find it in the Start Menu.

  Run without installing (Python 3.11+ must already be installed):
      double-click run.bat


--------------------------------------------------------------------
3. USING THE APP
--------------------------------------------------------------------

  When the app opens, a short sample program is already in the
  editor. Press F5 to run it and see "Hello 8086!" in the terminal.

      F7            Assemble
      F5            Run
      F8            Step one instruction
      F9            Step over a CALL
      Ctrl+N        New file
      Ctrl+O        Open a .asm file
      Ctrl+S        Save

  - To answer program input, click inside the Virtual DOS Terminal
    and type, or use the input bar under it.
  - Registers, flags, memory and stack update while you step.
  - "Syntax Guide" has an 8086 cheat sheet. "Notebook" keeps notes.
  - "About" shows version and author information.
  - Your files are kept in:  Documents\emu8086
    The File Integrity Monitor project (fim_monitor.asm) and the
    examples are copied there. Open them with the Open button.

  Command-line mode (optional, in Command Prompt):

      py emu8086_linux.py fim_monitor.asm
      py emu8086_linux.py fim_monitor.asm --debug


--------------------------------------------------------------------
UPDATE TO A NEW VERSION
--------------------------------------------------------------------

  Download the new ZIP, extract it and double-click install.bat
  again. It replaces the old version. Your files in
  Documents\emu8086 are kept. Check the version under "About".

  Version 0.2.1 fixes: no output in the terminal and the Run /
  Step buttons doing nothing when started from the shortcut.


--------------------------------------------------------------------
4. UNINSTALL
--------------------------------------------------------------------

  Settings > Apps > Installed apps > "emu8086 for Windows" > Uninstall
  (or double-click uninstall.bat)

  Your own files in Documents\emu8086 are kept.


--------------------------------------------------------------------
5. SHARE AS A SINGLE .EXE (optional)
--------------------------------------------------------------------

  On a Windows PC with Python installed, double-click build_exe.bat.
  It creates dist\emu8086.exe, which runs on any Windows PC
  without installing Python.


--------------------------------------------------------------------
6. TROUBLESHOOTING
--------------------------------------------------------------------

  "Installation failed" / Python could not be installed:
      Install Python from https://www.python.org/downloads/
      During setup tick "Add python.exe to PATH" (and keep
      "tcl/tk and IDLE" ticked), then run install.bat again.

  The installer window closes immediately:
      Right-click install.bat > "Run as administrator" is NOT needed.
      Instead, open Command Prompt in this folder and type
      install.bat to read the error message.
