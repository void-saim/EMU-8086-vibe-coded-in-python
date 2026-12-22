# emu8086 for Windows

8086 assembler, emulator and step-by-step debugger for Windows 10/11.
Developed by **M. Saim** · [GitHub](https://github.com/void-saim) · [LinkedIn](https://www.linkedin.com/in/saim-bhatti-a250b4376)

## Install (one click)

1. Download and extract this folder (for example from the GitHub ZIP).
2. Double-click **`install.bat`**.

The installer:
- uses Python 3.11+ if it is already installed, otherwise installs Python 3.12 for you (via `winget`, or from python.org),
- installs the app for your user only (no administrator rights) into `%LOCALAPPDATA%\Programs\emu8086`,
- adds **emu8086 for Windows** shortcuts to the Desktop and Start Menu,
- opens the app.

Your programs and notes live in **`Documents\emu8086`**. Sample programs (`fim_monitor.asm`, `sample.txt`, `examples\`) are copied there on first launch.

If Windows SmartScreen shows "Windows protected your PC", click **More info → Run anyway**. The scripts are plain text, so you can read them first.

## Run without installing

Double-click **`run.bat`**. This needs Python 3.11+ (from python.org, with "tcl/tk" ticked) already installed.

## Uninstall

Use **Settings → Apps → Installed apps → emu8086 for Windows → Uninstall**, or double-click `uninstall.bat`.
Your files in `Documents\emu8086` are kept.

## Standalone .exe (optional)

To share a single `emu8086.exe` that needs no Python on the target PC:
- on a Windows PC with Python, double-click **`build_exe.bat`**. The output is `dist\emu8086.exe`.
- or push this folder to GitHub and run the **Build Windows EXE** workflow (Actions tab). Download `emu8086.exe` from the run's artifacts.

## Using the app

| Key | Action |
| :-- | :-- |
| F7 | Assemble |
| F5 | Run |
| F8 | Single step |
| F9 | Step over `CALL` |
| Ctrl+N / Ctrl+O / Ctrl+S | New / Open / Save |

Click inside the **Virtual DOS Terminal** and type to answer program input, or use the input bar under it. The PC speaker alarm plays through `winsound`.

Command-line mode also works: `py emu8086_linux.py fim_monitor.asm` (add `--debug` for the CLI debugger).
