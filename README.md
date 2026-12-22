<div align="center">

<img src="dji-neo-transfer.svg" width="96" alt="DJI Neo Transfer icon" />

# DJI Neo Transfer (Linux)

**Native GTK4 + libadwaita desktop app to offload DJI Neo footage on Linux in one click — with automatic lossless `.m4a` audio muxing.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/iapetus12/dji-neo-transfer)](https://github.com/iapetus12/dji-neo-transfer/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Linux%20(GTK4%20%2F%20libadwaita)-3584e4)](#requisitos--requirements)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab)](#requisitos--requirements)

</div>

---

## ¿Por qué existe esta app? / Why this exists

**DJI only provides official desktop software for Windows and macOS/Apple — there is no native Linux client.**

When you plug a **DJI Neo** into Linux via USB and copy files manually:
- Videos recorded with phone audio end up **silent** because DJI stores the audio in separate `.m4a` files instead of inside the `.MP4`.
- Telemetry (`.SRT`), videos (`.MP4`), audio (`.m4a`), and photos (`.JPG`) are mixed together in raw folders.
- Re-copying footage risks duplicates or forgetting to safely unmount the drone.

**DJI Neo Transfer** solves all of this natively on Linux in a single click.

> **En español:** DJI solo ofrece soporte oficial de escritorio para **Windows y Apple (macOS/iOS)**. Esta aplicación nativa para **Linux** detecta tu DJI Neo por USB, agrupa vídeos, fotos y telemetría `.SRT`, fusiona automáticamente el audio `.m4a` dentro del `.MP4` sin recodificar y organiza todo por fecha en un solo clic.

---

## Características / Features

- **Detección automática por USB / USB Auto-detection**: detecta el almacenamiento interno del DJI Neo (`InternalSto`), muestra el espacio libre/usado y permite **expulsar de forma segura**.
- **Fusión de audio sin pérdida / Lossless `.m4a` audio muxing**: une automáticamente el audio `.m4a` dentro del `.MP4` usando `ffmpeg` (`-c:v copy -c:a copy`, cero pérdida de calidad y súper rápido).
- **Organización inteligente / Smart organization**: agrupa `.MP4` + `.SRT` + `.m4a`, crea subcarpetas por fecha (`YYYY-MM-DD`) y omite archivos ya volcados para evitar duplicados.
- **Miniaturas y filtros / Thumbnails & filters**: vista visual con miniaturas en caché, duración, etiquetas (`Vídeo`, `Foto`, `+Audio`, `+SRT`, `Ya volcado`) y filtros rápidos.
- **Limpieza segura / Safe cleanup**: opción para borrar archivos del dron tras verificar el volcado o mediante selección manual con confirmación.

---

## Requisitos / Requirements

- Linux con **Python 3.10+**
- **GTK 4** y **libadwaita** (`python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`)
- **ffmpeg** / **ffprobe** (para miniaturas, duración y fusión de audio `.m4a`)

### Instalar dependencias / Install dependencies

**Ubuntu / Pop!_OS / Debian:**
```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 ffmpeg
```

**Fedora:**
```bash
sudo dnf install python3-gobject gtk4 libadwaita ffmpeg
```

**Arch Linux / Manjaro:**
```bash
sudo pacman -S python-gobject gtk4 libadwaita ffmpeg
```

---

## Instalación / Installation

```bash
git clone https://github.com/iapetus12/dji-neo-transfer.git
cd dji-neo-transfer
bash install.sh
```

Esto instalará:
- El ejecutable en `~/.local/bin/dji-neo-transfer`
- El icono en `~/.local/share/icons/hicolor/scalable/apps/dji-neo-transfer.svg`
- El acceso directo en el menú de aplicaciones (`~/.local/share/applications/dji-neo-transfer.desktop`)

También puedes ejecutarla directamente sin instalar:
```bash
python3 main.py
```

---

## Uso rápido / Quick Start

1. Conecta tu **DJI Neo** al PC mediante cable USB-C (se montará como `InternalSto`).
2. Abre **DJI Neo Transfer** desde el menú de aplicaciones o ejecutando `dji-neo-transfer`.
3. Elige tu carpeta de destino (por defecto `~/Vídeos/DJI Neo` o `~/Videos/DJI Neo`).
4. Pulsa **Volcar seleccionados al PC** y espera la confirmación.
5. Usa el botón de **Expulsar** en la barra superior antes de desconectar el cable.

---

## Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## Aviso / Disclaimer

Este proyecto es software libre independiente bajo licencia [MIT](LICENSE) y **no está afiliado ni respaldado oficialmente por DJI**.
