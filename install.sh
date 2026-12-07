#!/bin/bash
# Instala TUF Fans. Uso: sudo ./install.sh
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

# Lo que debe estar instalado antes. Los nombres de paquete son los de Arch y CachyOS.
missing=()
check() { /usr/bin/python3 -c "$2" >/dev/null 2>&1 || missing+=("$1"); }
[ -x /usr/bin/python3 ] || { echo "Falta Python. Instálalo con: sudo pacman -S python"; exit 1; }
check python-gobject "import gi"
check python-cairo "import cairo; cairo.Context"
check gtk4 "import gi; gi.require_version('Gtk', '4.0')"
check libadwaita "import gi; gi.require_version('Adw', '1'); from gi.repository import Adw; Adw.ToggleGroup"
if [ "${#missing[@]}" -gt 0 ]; then
    echo "Faltan paquetes (libadwaita debe ser 1.7 o posterior). Instálalos y vuelve a ejecutar esto:"
    echo "  sudo pacman -S --needed ${missing[*]}"
    exit 1
fi
command -v asusctl >/dev/null || echo "Aviso: sin asusctl no se podrá cambiar el modo de rendimiento; lo demás funciona."
command -v nvidia-smi >/dev/null || echo "Aviso: sin nvidia-smi no se lee la GPU; su ventilador seguirá a la CPU."

[ "$EUID" -eq 0 ] || { echo "Uso: sudo ./install.sh"; exit 1; }
[ "$(cat /sys/class/dmi/id/board_name)" = FX506HC ] || { echo "Solo está probado en el FX506HC."; exit 1; }

systemctl stop tuf-fansd.service 2>/dev/null || true
install -Dm755 tuf-fansd /usr/local/lib/tuf-fans/tuf-fansd
install -Dm755 tuf-fans /usr/local/bin/tuf-fans
install -Dm755 tuf-fans-ventana /usr/local/lib/tuf-fans/tuf-fans-ventana
install -Dm644 tuf_fans_comun.py /usr/local/lib/tuf-fans/tuf_fans_comun.py
python3 -m compileall -q /usr/local/lib/tuf-fans/tuf_fans_comun.py
install -Dm644 tuf-fansd.service /etc/systemd/system/tuf-fansd.service
install -Dm755 tuf-fans-sleep /usr/lib/systemd/system-sleep/tuf-fans
install -Dm644 local.tuf.Fans.desktop /usr/local/share/applications/local.tuf.Fans.desktop
for icon in local.tuf.Fans local.tuf.Fans-tray; do
    install -Dm644 "icons/hicolor/scalable/apps/$icon.svg" "/usr/local/share/icons/hicolor/scalable/apps/$icon.svg"
done
systemctl daemon-reload
systemctl reset-failed tuf-fansd.service 2>/dev/null || true
systemctl enable --now tuf-fansd.service
if [ -n "${SUDO_USER:-}" ] && ! id -nG "$SUDO_USER" | grep -qw wheel; then
    echo "Aviso: $SUDO_USER no está en el grupo wheel y no podrá usar el servicio. Añádelo con:"
    echo "  sudo usermod -aG wheel $SUDO_USER    (y vuelve a iniciar sesión)"
fi
echo "Listo: abre «TUF Fans» desde el menú de aplicaciones."
