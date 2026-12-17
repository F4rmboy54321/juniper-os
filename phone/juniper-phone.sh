#!/data/data/com.termux/files/usr/bin/bash
# Try Juniper OS on an Android phone, using Termux + Termux:X11.
#
# Before running this, install two apps (NOT from the Play Store):
#   - Termux        from F-Droid or github.com/termux/termux-app/releases
#   - Termux:X11    from github.com/termux/termux-x11/releases
#
# Then, in Termux:
#   pkg upgrade -y
#   pkg install -y git
#   git clone https://github.com/F4rmboy54321/juniper-os
#   bash juniper-os/phone/juniper-phone.sh
#
# After it finishes, type  juniper  to start the desktop.
set -e

REPO="$(cd "$(dirname "$0")/.." && pwd)"
[ -n "$PREFIX" ] && [ -d "$PREFIX" ] || { echo "Run this inside the Termux app."; exit 1; }

# Keep Android from pausing Termux during the long install
command -v termux-wake-lock >/dev/null && termux-wake-lock

echo "==> Updating Termux (everything must be up to date, or apps break)"
yes | pkg upgrade -y -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold"

echo "==> Installing Termux packages"
pkg install -y x11-repo
pkg install -y termux-x11-nightly proot-distro pulseaudio

echo "==> Installing Debian (about 200 MB download)"
if ! proot-distro login debian -- true 2>/dev/null; then
    proot-distro install debian
fi

echo "==> Installing Juniper inside Debian (this takes 10-20 minutes)"
proot-distro login debian --bind "$REPO:/opt/juniper-os" -- bash -c \
    "dpkg --configure -a; apt-get -f install -y; apt-get update && apt-get install -y sudo && bash /opt/juniper-os/juniper-setup.sh --phone --yes"

echo "==> Adding the 'juniper' command"
cat > "$PREFIX/bin/juniper" <<'EOF'
#!/data/data/com.termux/files/usr/bin/bash
# Start the Juniper desktop in the Termux:X11 app.
pkill -f "termux-x11 :0" 2>/dev/null
pulseaudio --start --exit-idle-time=-1 \
    --load="module-native-protocol-tcp auth-ip-acl=127.0.0.1 auth-anonymous=1" 2>/dev/null
# Full screen, and no extra key bar covering the taskbar at the bottom
command -v termux-x11-preference >/dev/null && termux-x11-preference \
    "fullscreen"="true" "showAdditionalKbd"="false" "hideCutout"="true" >/dev/null 2>&1
termux-x11 :0 >/dev/null 2>&1 &
sleep 3
am start --user 0 -n com.termux.x11/com.termux.x11.MainActivity >/dev/null 2>&1
proot-distro login debian --shared-tmp --user juniper -- env \
    DISPLAY=:0 PULSE_SERVER=tcp:127.0.0.1 \
    XDG_CONFIG_DIRS=/etc/xdg/juniper:/etc/xdg \
    dbus-launch --exit-with-session startxfce4
EOF
chmod +x "$PREFIX/bin/juniper"
command -v termux-wake-unlock >/dev/null && termux-wake-unlock

echo
echo "All done! Type  juniper  to start Juniper OS."
echo "Tips: plug in a keyboard and mouse (or use Samsung DeX) for the best experience."
echo "      Super+F12 pretends to press the front button."
