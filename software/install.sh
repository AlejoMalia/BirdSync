#!/usr/bin/env bash
# Installs BirdSync on Raspberry Pi OS Lite (64-bit). Run from the repository:
#   bash software/install.sh [--with-bird-model]
# --with-bird-model also downloads a bird classifier (about 4 MB, from the
# google-coral/test_data repository on GitHub) and the library that runs it.
# It changes boot settings and adds a limited sudo rule; read it first.
# Not yet tested on hardware.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
USER_NAME="$(id -un)"
BOOT=/boot/firmware/config.txt
[ -f "$BOOT" ] || BOOT=/boot/config.txt

if [ "$USER_NAME" = root ]; then
  echo "Run as your normal user, not with sudo." >&2
  exit 1
fi

sudo apt-get update
sudo apt-get install -y python3-serial python3-pil python3-gpiozero python3-picamera2 \
  ffmpeg alsa-utils network-manager

add_boot() { grep -qxF "$1" "$BOOT" || echo "$1" | sudo tee -a "$BOOT" >/dev/null; }
add_boot "enable_uart=1"
add_boot "dtoverlay=disable-bt"                      # full UART for the ESP32
add_boot "dtparam=i2s=on"
add_boot "dtoverlay=googlevoicehat-soundcard"        # common overlay for I2S MEMS microphones
add_boot "dtoverlay=gpio-poweroff,gpiopin=26,active_low=0"
add_boot "dtparam=act_led_trigger=none"
sudo raspi-config nonint do_serial_cons 1            # free the serial port from the console

sudo usermod -aG dialout,video,audio,gpio "$USER_NAME"

RULE=/etc/sudoers.d/birdsync
printf '%s ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/bin/nmcli\n' "$USER_NAME" |
  sudo tee "$RULE.new" >/dev/null
sudo visudo -cf "$RULE.new"
sudo install -m 440 "$RULE.new" "$RULE"
sudo rm "$RULE.new"

[ -f "$REPO/config.toml" ] || cp "$REPO/software/config.example.toml" "$REPO/config.toml"

sed -e "s|@USER@|$USER_NAME|g" -e "s|@REPO@|$REPO|g" "$REPO/software/systemd/birdsync.service" |
  sudo tee /etc/systemd/system/birdsync.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable birdsync.service

if [ "${1:-}" = "--with-bird-model" ]; then
  MODEL_DIR="$HOME/birdsync-model"
  SOURCE=https://raw.githubusercontent.com/google-coral/test_data/master
  mkdir -p "$MODEL_DIR"
  curl -fL "$SOURCE/mobilenet_v2_1.0_224_inat_bird_quant.tflite" -o "$MODEL_DIR/birds.tflite"
  curl -fL "$SOURCE/inat_bird_labels.txt" -o "$MODEL_DIR/labels.txt"
  sudo apt-get install -y python3-numpy python3-pip
  pip3 install --user --break-system-packages ai-edge-litert
  for line in "species_model = \"$MODEL_DIR/birds.tflite\"" "species_labels = \"$MODEL_DIR/labels.txt\""; do
    grep -qxF "$line" "$REPO/config.toml" || echo "$line" >> "$REPO/config.toml"
  done
fi

echo "Done. Reboot, then read the web password in $REPO/software/data/first-password.txt"
