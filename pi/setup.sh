#!/usr/bin/env bash
# ============================================================
# Tokyo Train Ticker — Raspberry Pi setup script
# Target: Raspberry Pi OS (Trixie/Bookworm), Pi Zero 2 W
# Screen: Adafruit PiTFT 2.8" capacitive (ILI9341 on SPI, FT6236/EP0110 touch on I2C)
#
# After this script: reboot, then calibrate touch with  sudo bash pi/setup_touch.sh
# Later code updates: run pi/deploy.sh from your dev machine.
# ============================================================
set -euo pipefail

echo "===== Tokyo Train Ticker Pi Setup ====="

# ── 1. System packages ─────────────────────────────────────
sudo apt-get update -q
sudo apt-get install -y --no-install-recommends \
  python3 python3-pip python3-venv \
  python3-pygame \
  git curl wget rsync \
  libopenblas-dev libopenjp2-7 libtiff6 \
  python3-pil python3-numpy \
  python3-rpi-lgpio \
  libts-bin i2c-tools \
  fonts-noto-cjk \
  fbset

# ── 2. App install + Python venv ───────────────────────────
INSTALL_DIR="/opt/tokyo-train-ticker"
sudo mkdir -p "$INSTALL_DIR"
sudo chown "$USER:$USER" "$INSTALL_DIR"

rsync -a --exclude=.git --exclude=venv --exclude=android --exclude=.env \
  "$(dirname "$0")/../" "$INSTALL_DIR/"
cd "$INSTALL_DIR"

# System site packages give the venv python3-rpi-lgpio (RPi.GPIO API for the
# physical buttons); lgpio has no PyPI wheel and would need compiling.
python3 -m venv --clear --system-site-packages venv
source venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt
pip install pygame httpx websockets Pillow numpy

# ── 3. Display + touch overlay ─────────────────────────────
# The pitft28-capacitive overlay ships with Raspberry Pi OS: fbtft drives the
# screen as /dev/fb0 and the touch controller sits on I2C bus 1 at 0x38, which
# needs i2c_arm enabled. (pitft28-resistive looks for an STMPE610 that this
# board doesn't have — touch silently disappears.)
CONFIG=/boot/firmware/config.txt
if [ ! -f "$CONFIG" ]; then CONFIG=/boot/config.txt; fi

sudo sed -i 's/^dtoverlay=pitft28-resistive/#&/' "$CONFIG"
for LINE in "dtparam=spi=on" "dtparam=i2c_arm=on" \
            "dtoverlay=pitft28-capacitive,rotate=90,speed=64000000,fps=25"; do
  if ! grep -q "^${LINE%%,*}" "$CONFIG"; then
    grep -q "^# Tokyo Train Ticker" "$CONFIG" || printf '\n# Tokyo Train Ticker — PiTFT 2.8" capacitive\n[all]\n' | sudo tee -a "$CONFIG" > /dev/null
    echo "$LINE" | sudo tee -a "$CONFIG" > /dev/null
    echo "Added $LINE to $CONFIG"
  fi
done

# ── 4. Environment file ─────────────────────────────────────
if [ ! -f "$INSTALL_DIR/.env" ]; then
  cp "$INSTALL_DIR/.env.example" "$INSTALL_DIR/.env"
  echo "Created .env — edit $INSTALL_DIR/.env to add your ODPT keys"
fi

# ── 5. Systemd services ─────────────────────────────────────
sudo tee /etc/systemd/system/tokyo-train-backend.service > /dev/null << EOF
[Unit]
Description=Tokyo Train Ticker Backend
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$USER
WorkingDirectory=${INSTALL_DIR}/backend
EnvironmentFile=${INSTALL_DIR}/.env
ExecStart=${INSTALL_DIR}/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

# Display runs as root: framebuffer, touch input, GPIO buttons and backlight.
sudo tee /etc/systemd/system/tokyo-train-display.service > /dev/null << EOF
[Unit]
Description=Tokyo Train Ticker Pygame Display
After=tokyo-train-backend.service
Requires=tokyo-train-backend.service

[Service]
Type=simple
User=root
WorkingDirectory=${INSTALL_DIR}/pi
Environment=FB_DEV=/dev/fb0
Environment=API_BASE=http://localhost:8000
Environment=PYTHONUNBUFFERED=1
ExecStartPre=/bin/sleep 3
ExecStart=${INSTALL_DIR}/venv/bin/python3 pygame_display.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable tokyo-train-backend
sudo systemctl enable tokyo-train-display

echo ""
echo "===== Setup complete! ====="
echo ""
echo "Next steps:"
echo "  1. Edit $INSTALL_DIR/.env — add ODPT_API_KEY and ODPT_CHALLENGE_KEY (optional; demo data without)"
echo "  2. sudo reboot   (loads the display/touch overlay; services start automatically)"
echo "  3. sudo bash $INSTALL_DIR/pi/setup_touch.sh   (tap the crosshairs to calibrate)"
echo ""
echo "Web UI (local network): http://$(hostname -I | awk '{print $1}'):8000"
