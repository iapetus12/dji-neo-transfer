#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="$HOME/.local/bin"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
DESKTOP_DIR="$HOME/.local/share/applications"

mkdir -p "$BIN_DIR" "$ICON_DIR" "$DESKTOP_DIR"

cat > "$BIN_DIR/dji-neo-transfer" <<EOF
#!/usr/bin/env bash
exec python3 "$APP_DIR/main.py" "\$@"
EOF
chmod +x "$BIN_DIR/dji-neo-transfer"

cp "$APP_DIR/dji-neo-transfer.svg" "$ICON_DIR/dji-neo-transfer.svg"

cat > "$DESKTOP_DIR/dji-neo-transfer.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=DJI Neo Transfer
Comment=Vuelca vídeos, audio y telemetría de tu DJI Neo al PC
Exec=$BIN_DIR/dji-neo-transfer
Icon=$ICON_DIR/dji-neo-transfer.svg
Terminal=false
Categories=AudioVideo;Video;Utility;
Keywords=DJI;Neo;Drone;Video;Transfer;
StartupWMClass=io.github.djineo.Transfer
EOF

update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
echo "Instalado correctamente en $BIN_DIR/dji-neo-transfer y $DESKTOP_DIR/dji-neo-transfer.desktop"
