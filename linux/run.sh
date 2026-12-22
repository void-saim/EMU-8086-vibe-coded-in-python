#!/bin/sh
# One-click launcher for emu8086 Linux. Works from any location.
# If Python 3 or GTK 3 bindings are missing, offers to install them
# using the distro's package manager, then starts the GUI.
cd "$(dirname "$(readlink -f "$0")")" || exit 1

have_gtk() {
  command -v python3 >/dev/null 2>&1 &&
    python3 -c 'import gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk' >/dev/null 2>&1
}

notify() {
  echo "$1" >&2
  if command -v zenity >/dev/null 2>&1 && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then
    zenity --error --no-markup --text="$1" 2>/dev/null
  elif command -v notify-send >/dev/null 2>&1; then
    notify-send "emu8086 Linux" "$1" 2>/dev/null
  fi
}

install_deps() {
  [ -r /etc/os-release ] && . /etc/os-release
  ids="$ID $ID_LIKE"
  case " $ids " in
    *" arch "*)                   pkgs="python python-gobject gtk3"; cmd="pacman -S --needed --noconfirm" ;;
    *" debian "*|*" ubuntu "*)    pkgs="python3 python3-gi gir1.2-gtk-3.0"; cmd="apt-get install -y" ;;
    *" fedora "*|*" rhel "*)      pkgs="python3 python3-gobject gtk3"; cmd="dnf install -y" ;;
    *" suse "*|*" opensuse "*)    pkgs="python3 python3-gobject-Gdk typelib-1_0-Gtk-3_0"; cmd="zypper --non-interactive install" ;;
    *" alpine "*)                 pkgs="python3 py3-gobject3 gtk+3.0"; cmd="apk add" ;;
    *" void "*)                   pkgs="python3 python3-gobject gtk+3"; cmd="xbps-install -y" ;;
    *) return 1 ;;
  esac
  if [ "$(id -u)" -eq 0 ]; then
    sudo=""
  elif command -v pkexec >/dev/null 2>&1 && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then
    sudo="pkexec"
  elif command -v sudo >/dev/null 2>&1; then
    sudo="sudo"
  else
    return 1
  fi
  echo "Installing required packages: $pkgs" >&2
  # shellcheck disable=SC2086
  $sudo $cmd $pkgs
}

if ! have_gtk; then
  install_deps
  if ! have_gtk; then
    notify "emu8086 Linux needs Python 3 and GTK 3 bindings (PyGObject). Install them with your package manager (e.g. python3-gi gir1.2-gtk-3.0) and run again."
    exit 1
  fi
fi

exec python3 emu8086_gui.py "$@"
