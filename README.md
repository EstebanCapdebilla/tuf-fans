# TUF Fans (versión EAC)

> [!NOTE]
> **Esta es la versión EAC**, para quien alterna el kernel normal con `linux-cachyos-eac` (Fortnite). En el kernel normal
> hace lo mismo que la [versión original](https://github.com/EstebanCapdebilla/tuf-fans/tree/main). En el kernel EAC
> **no controla la velocidad de los ventiladores**: muestra las RPM y la temperatura y cambia el modo de rendimiento.
> [Más detalles](#con-el-kernel-eac-fortnite).

Control de los ventiladores del **ASUS TUF Gaming F15 FX506HC** en Linux: velocidad fija o curva por
temperatura, por separado para la CPU y la GPU, desde un icono en la bandeja.

El firmware de este portátil no admite curvas personalizadas (`asusctl` no las ofrece). TUF Fans usa el mismo
canal que [G-Helper experimental](https://github.com/seerge/g-helper-experimental-release) en Windows.

> [!WARNING]
> **Solo está probado en el FX506HC.** El instalador y el servicio se niegan a funcionar en otra placa.
> Se escribe directamente en el controlador integrado (EC) del portátil: no quites ese bloqueo sin verificar antes
> tu modelo. Úsalo bajo tu responsabilidad, sin garantía de ningún tipo.

## Qué hace

- **BIOS, Fijo o Curva**, con las velocidades en RPM.
- **Perfiles con nombre**, cada uno con su curva para la CPU y para la GPU.
- **Icono en la bandeja** para cambiar de perfil. Al cerrar la ventana se libera su memoria.
- **Inicio con el equipo**, opcional.
- **Modo de rendimiento** (Silencioso, Equilibrado, Turbo) mediante `asusctl`.

## Con el kernel EAC (Fortnite)

El kernel `linux-cachyos-eac` arranca con `lockdown=integrity`, que exige Easy Anti-Cheat y prohíbe `/dev/port` incluso
al administrador. Ahí no se puede elegir la velocidad de los ventiladores: los controla la BIOS y el servicio ni arranca.

TUF Fans sigue mostrando las RPM y la temperatura, y permite cambiar el modo de rendimiento desde la ventana o la
bandeja. Las curvas vuelven al arrancar el kernel normal, también con Secure Boot activado.

El driver `asus-nb-wmi` ofrece `pwm1_enable` y `pwm2_enable`, pero en este modelo no sirven: acepta el valor 0 (máximo)
y los ventiladores no cambian de velocidad. Comprobado con el kernel 7.3.7.

## Seguridad

El EC no tiene mecanismo propio de protección: si nadie lo corrige, deja los ventiladores fijos. Por eso todo pasa por
un servicio pequeño (`tuf-fansd`) que:

- pone los dos ventiladores al máximo si la CPU promedia 85 °C durante 5 s, si toca 97 °C o si la GPU llega a 82 °C;
- vuelve a la BIOS si no puede leer la temperatura de la CPU;
- vuelve a la BIOS al detenerse, aunque muera de golpe o se cuelgue (lo vigila systemd);
- vuelve a la BIOS antes de suspender y recupera los valores al despertar;
- nunca baja del 20 % (unas 1.500 RPM).

La bandeja y la ventana corren con tu usuario, sin permisos de administrador.

## Instalar

En Arch o CachyOS:

```bash
git clone -b eac https://github.com/EstebanCapdebilla/tuf-fans.git tuf-fans-eac && cd tuf-fans-eac
```

```bash
sudo pacman -S --needed python-gobject python-cairo gtk4 libadwaita
```

```bash
sudo ./install.sh
```

Opcionales: `asusctl` (modo de rendimiento) y `nvidia-utils` (temperatura de la GPU). Tu usuario debe estar en el
grupo `wheel`. Después, abre **TUF Fans** desde el menú de aplicaciones.

Si ya tienes la versión original, esta la reemplaza y conserva tus perfiles.

Tus perfiles y ajustes están en `~/.config/tuf-fans/`. Copia esa carpeta si quieres conservarlos.

## Desinstalar

```bash
sudo ./uninstall.sh
```

## Si algo va mal

Esto detiene el servicio y devuelve el control a la BIOS:

```bash
sudo systemctl stop tuf-fansd
```

El registro se ve con `journalctl -u tuf-fansd`.

## Cómo funciona

| Archivo | Qué es |
|---|---|
| `tuf-fansd` | Servicio de administrador. Es lo único que habla con el EC |
| `tuf-fans` | Icono de la bandeja. No carga GTK, usa unos 20 MB |
| `tuf-fans-ventana` | La ventana (GTK 4 y libadwaita). Solo existe mientras está abierta |
| `tuf_fans_comun.py` | Lo que comparten la bandeja y la ventana |
| `tuf-fans-sleep` | Aviso al servicio al suspender y despertar |
| `herramientas/` | Programas usados para investigar y medir. No hacen falta para usar TUF Fans |

El EC ofrece un buzón en los puertos `0x25C` (datos) y `0x25D` (órdenes y estado). Cada orden es `0xFF`, `0xDD` y tres bytes:

| Orden | Bytes |
|---|---|
| Leer la temperatura de la CPU | `02 00 00` |
| Elegir ventilador | `82 32 <0 o 1>` |
| Leer sus RPM (byte alto y bajo) | `02 34 00` y `02 33 00` |
| Modo manual sí o no | `82 31 <1 o 0>` |
| Velocidad, de 0 a 255 | `82 35 <valor>` |

En este modelo los ventiladores están nombrados al revés: el canal 0, que el kernel llama `cpu_fan`, es el derecho,
el de la GPU. TUF Fans ya lo corrige.

## Pruebas

No tocan el hardware:

```bash
python3 test_tuf_fansd.py
```

```bash
python3 test_tuf_fans.py
```

```bash
dbus-run-session python3 test_bandeja.py
```

`sudo ./test_real.py` sí usa los ventiladores: mata y congela el servicio para comprobar que vuelven a la BIOS.

## Créditos y licencia

El protocolo del EC sale de [G-Helper](https://github.com/seerge/g-helper), de seerge, en su versión experimental.
TUF Fans no tiene relación con ASUS ni con G-Helper. Desarrollado con ayuda de Claude.

Licencia [GPL 3.0 o posterior](LICENSE), compatible con la de G-Helper.
