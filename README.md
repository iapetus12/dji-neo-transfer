# DJI Neo Transfer (Linux)

Una aplicación gráfica nativa para Linux (GTK4 + libadwaita) para volcar vídeos, fotos, audio y telemetría desde tu **DJI Neo** al PC de forma cómoda y rápida.

A native Linux desktop app (GTK4 + libadwaita) to transfer videos, photos, audio, and telemetry from your **DJI Neo** to your PC.

---

## Características / Features

- **Detección automática por USB / Auto-detection**: detecta el almacenamiento interno del DJI Neo (`InternalSto`), muestra el espacio libre/usado y permite **expulsar de forma segura**.
- **Fusión de audio sin pérdida / Lossless `.m4a` audio muxing**: el DJI Neo guarda el audio grabado desde el móvil en archivos `.m4a` aparte (dejando el `.MP4` sin audio). Esta app fusiona ambos automáticamente con `ffmpeg` (`-c:v copy -c:a copy`, sin recodificar).
- **Organización inteligente / Smart organization**: agrupa `.MP4` + `.SRT` + `.m4a`, organiza opcionalmente por subcarpetas de fecha (`YYYY-MM-DD`) y detecta archivos ya volcados para no duplicar copias.
- **Miniaturas y filtros / Thumbnails & filters**: vista visual con miniaturas en caché, duración, etiquetas (`Vídeo`, `Foto`, `+Audio`, `+SRT`, `Ya volcado`) y filtros rápidos.
- **Limpieza segura / Safe cleanup**: opción para borrar archivos del dron tras verificar el volcado o mediante selección manual con confirmación.

---

## Requisitos / Requirements

- Linux con **Python 3.10+**
- **GTK 4** y **libadwaita** (`python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`)
- **ffmpeg** / **ffprobe** (para miniaturas, duración y fusión de audio `.m4a`)

En Ubuntu / Pop!_OS / Debian:
```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 ffmpeg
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

## Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## Aviso / Disclaimer

Este proyecto es software libre independiente bajo licencia MIT y **no está afiliado ni respaldado oficialmente por DJI**.
