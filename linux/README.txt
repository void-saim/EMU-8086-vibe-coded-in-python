====================================================================
  emu8086 Linux - 8086 Assembler, Emulator & Debugger
  Developed by M. Saim
  GitHub:   https://github.com/void-saim
  LinkedIn: https://www.linkedin.com/in/saim-bhatti-a250b4376
====================================================================

Works on most Linux distributions: Arch / CachyOS / Manjaro,
Ubuntu / Debian / Mint, Fedora, openSUSE, Alpine and Void.


--------------------------------------------------------------------
1. RUN THE APP (no install needed)
--------------------------------------------------------------------

  Open a terminal in this folder and type:

      ./run.sh

  The first time, if Python 3 or the GTK 3 libraries are missing,
  run.sh installs them for you with your distro's package manager.
  It asks for your password once.

  If you see "Permission denied", run this once first:

      chmod +x run.sh install.sh


--------------------------------------------------------------------
2. INSTALL A MENU / DESKTOP ICON (optional, one time)
--------------------------------------------------------------------

      ./install.sh

  After that, open "emu8086 Linux" from your application menu or
  double-click the icon on your Desktop.

  Some desktops ask you to "Allow Launching" or "Trust" the Desktop
  icon the first time: right-click it and choose that option.

  Keep this folder where it is after installing. The icon points to it.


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
  - Open fim_monitor.asm (File Integrity Monitor project) with Open.

  Command-line mode (optional):

      python3 emu8086_linux.py fim_monitor.asm
      python3 emu8086_linux.py fim_monitor.asm --debug


--------------------------------------------------------------------
4. UNINSTALL
--------------------------------------------------------------------

  Delete the menu entry and Desktop icon:

      rm ~/.local/share/applications/emu8086-linux.desktop
      rm ~/Desktop/emu8086-linux.desktop

  Then delete this folder if you no longer need it.


--------------------------------------------------------------------
5. TROUBLESHOOTING
--------------------------------------------------------------------

  "needs Python 3 and GTK 3 bindings" message:
      Install the packages yourself, then run ./run.sh again.
        Arch / CachyOS:   sudo pacman -S python python-gobject gtk3
        Ubuntu / Debian:  sudo apt install python3 python3-gi gir1.2-gtk-3.0
        Fedora:           sudo dnf install python3 python3-gobject gtk3
        openSUSE:         sudo zypper install python3-gobject-Gdk typelib-1_0-Gtk-3_0

  Nothing happens when clicking the Desktop icon:
      Run ./run.sh in a terminal to see the error message.
