#!/bin/bash
# Desinstala TUF Fans y deja los ventiladores en manos de la BIOS. Uso: sudo ./uninstall.sh
set -uo pipefail
[ "$EUID" -eq 0 ] || { echo "Uso: sudo ./uninstall.sh"; exit 1; }
systemctl disable --now tuf-fansd.service     # al detenerse devuelve el control a la BIOS
rm -f /usr/local/lib/tuf-fans/{tuf-fansd,tuf-fans-ventana,tuf_fans_comun.py} \
      /usr/local/lib/tuf-fans/__pycache__/tuf_fans_comun.*.pyc /usr/local/bin/tuf-fans /etc/systemd/system/tuf-fansd.service \
      /usr/lib/systemd/system-sleep/tuf-fans /usr/local/share/applications/local.tuf.Fans.desktop \
      /usr/local/share/icons/hicolor/scalable/apps/local.tuf.Fans.svg \
      /usr/local/share/icons/hicolor/scalable/apps/local.tuf.Fans-tray.svg
if [ -n "${SUDO_USER:-}" ]; then       # el inicio automático del usuario que desinstala; sus perfiles se conservan
    home=$(getent passwd "$SUDO_USER" | cut -d: -f6)
    [ -n "$home" ] && rm -f "$home/.config/autostart/local.tuf.Fans.desktop"
fi
rmdir /usr/local/lib/tuf-fans/__pycache__ /usr/local/lib/tuf-fans 2>/dev/null
systemctl daemon-reload
echo "Desinstalado."
