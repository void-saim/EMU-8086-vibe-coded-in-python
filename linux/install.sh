#!/bin/sh
# Install an application-menu launcher (and desktop icon) for this folder.
DIR="$(dirname "$(readlink -f "$0")")"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS"
FILE="$APPS/emu8086-linux.desktop"
cat > "$FILE" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=emu8086 Linux
Comment=8086 Assembly IDE, Emulator & Debugger
Exec="$DIR/run.sh"
Icon=$DIR/emu8086_icon.svg
Path=$DIR
Terminal=false
Categories=Development;IDE;Education;
StartupNotify=true
EOF
chmod +x "$FILE" "$DIR/run.sh"
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$DESK" ]; then
  cp "$FILE" "$DESK/" && chmod +x "$DESK/emu8086-linux.desktop"
  gio set "$DESK/emu8086-linux.desktop" metadata::trusted true 2>/dev/null
fi
echo "Installed. Find emu8086 Linux in your app menu or on the Desktop."
