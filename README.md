# emu8086 — 8086 Assembler, Emulator & Debugger (Linux & Windows)

An educational 8086 assembly IDE for **Computer Organization & Assembly Language (COAL)** students.
Write, assemble, run and single-step `.MODEL SMALL` / `ORG 100h` programs with a live view of registers, flags, memory and the stack, plus a Virtual DOS Terminal.

**Developed by M. Saim** · [GitHub](https://github.com/void-saim) · [LinkedIn](https://www.linkedin.com/in/saim-bhatti-a250b4376)

| Folder | For | Interface |
| :-- | :-- | :-- |
| [`linux/`](linux/) | Linux (Arch/CachyOS, Ubuntu/Debian, Fedora, openSUSE, Alpine, Void) | GTK 3 |
| [`windows/`](windows/) | Windows 10 / 11 | Tkinter (built into Python) |

---

## Download

Click the green **Code** button on this page → **Download ZIP**, then extract it.
The extracted folder is called `EMU-8086-vibe-coded-in-python-main`.

Or clone it with git:

```bash
git clone https://github.com/void-saim/EMU-8086-vibe-coded-in-python.git
```

---

## 🐧 Install & run on Linux

```bash
cd EMU-8086-vibe-coded-in-python/linux   # or EMU-8086-vibe-coded-in-python-main/linux from the ZIP
chmod +x run.sh install.sh   # only needed once, if you downloaded the ZIP
./run.sh                     # start the app
```

- The first time, `run.sh` installs **Python 3** and **GTK 3** for you if they're missing. It uses your distro's package manager and asks for your password once.
- **Optional menu and Desktop icon:** run `./install.sh` once. After that, open **emu8086 Linux** from your app menu or Desktop. If your desktop asks, right-click the icon and choose **Allow Launching**. Keep the folder where it is, because the icon points to it.
- **Uninstall:** `rm ~/.local/share/applications/emu8086-linux.desktop ~/Desktop/emu8086-linux.desktop`, then delete the folder.

If the automatic install doesn't work for your distro, install the packages yourself:

| Distro | Command |
| :-- | :-- |
| Arch / CachyOS / Manjaro | `sudo pacman -S python python-gobject gtk3` |
| Ubuntu / Debian / Mint | `sudo apt install python3 python3-gi gir1.2-gtk-3.0` |
| Fedora | `sudo dnf install python3 python3-gobject gtk3` |
| openSUSE | `sudo zypper install python3-gobject-Gdk typelib-1_0-Gtk-3_0` |

Full guide: [`linux/README.txt`](linux/README.txt)

---

## 🪟 Install & run on Windows

1. Download the ZIP and **extract it** (right-click → *Extract All…*). Don't run files from inside the ZIP.
2. Open the extracted `EMU-8086-vibe-coded-in-python-main` folder, then the **`windows`** folder, and double-click **`install.bat`**.

The installer:
- installs **Python 3.12** automatically if you don't have it (needs internet),
- installs the app for your user only, with **no admin rights needed**,
- adds **emu8086 for Windows** to the Desktop and Start Menu,
- opens the app.

If Windows shows *"Windows protected your PC"*, click **More info → Run anyway**.

- **Run without installing:** double-click `run.bat`. This needs Python 3.11+ already installed.
- **Your files:** `Documents\emu8086`. The sample programs are copied there on first launch.
- **Update to a new version:** download the ZIP again, extract it and double-click `install.bat`. The new version replaces the old one, and your files in `Documents\emu8086` are kept.
- **Uninstall:** *Settings → Apps → Installed apps → emu8086 for Windows → Uninstall*, or double-click `uninstall.bat`. Your files in `Documents\emu8086` are kept.
- **Single `.exe`:** run `build_exe.bat` on a Windows PC with Python. You can also open this repo's **Actions** tab → **Build Windows EXE** → **Run workflow**, then download `emu8086.exe` from the run's artifacts.

Full guide: [`windows/README.txt`](windows/README.txt)

---

## Using the app

When the app opens, a short sample program is already in the editor. Press **F5** to run it and see `Hello 8086!` in the terminal.

| Key | Action |
| :-- | :-- |
| F7 | Assemble |
| F5 | Run |
| F8 | Step one instruction |
| F9 | Step over `CALL` |
| Ctrl+N / Ctrl+O / Ctrl+S | New / Open / Save |

- Click inside the **Virtual DOS Terminal** and type to answer program input, or use the input bar under it.
- **Syntax Guide** has an 8086 cheat sheet, **Notebook** keeps your notes, and **About** shows credits.
- Use **Open** to load the File Integrity Monitor project, `fim_monitor.asm`. See [`linux/README.md`](linux/README.md) for the project walkthrough.
- Command-line mode: `python3 emu8086_linux.py fim_monitor.asm --debug` on Linux, or `py emu8086_linux.py fim_monitor.asm --debug` on Windows.

---

## License

MIT, see [LICENSE](LICENSE). © M. Saim
