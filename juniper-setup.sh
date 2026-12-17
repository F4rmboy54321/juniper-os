#!/bin/bash
# Juniper OS setup: turns a Debian system into Juniper OS.
#
#   sudo ./juniper-setup.sh            Orange Pi (or any Debian computer)
#   sudo ./juniper-setup.sh --phone    inside Debian on Android (Termux), used
#                                      by phone/juniper-phone.sh
# Options:
#   --user NAME   the person who will use the desktop (default: auto-detect)
#   --yes         don't ask questions
#   --no-apt      skip installing packages (for testing)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PHONE=no; ASSUME_YES=no; DO_APT=yes; TARGET_USER=""
while [ $# -gt 0 ]; do
    case "$1" in
        --phone) PHONE=yes ;;
        --yes|-y) ASSUME_YES=yes ;;
        --no-apt) DO_APT=no ;;
        --user) TARGET_USER="$2"; shift ;;
        -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
    shift
done

say()  { printf '\n\033[1;34m==>\033[0m \033[1m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*"; }

[ "$(id -u)" -eq 0 ] || { echo "Please run with sudo:  sudo $0 $*"; exit 1; }

# ---------------------------------------------------------------- user ----
if [ -z "$TARGET_USER" ]; then
    TARGET_USER="${SUDO_USER:-}"
    [ "$TARGET_USER" = root ] && TARGET_USER=""
    [ -n "$TARGET_USER" ] || [ "$PHONE" = yes ] || TARGET_USER="$(getent passwd 1000 | cut -d: -f1 || true)"
fi
if [ -z "$TARGET_USER" ]; then
    if [ "$PHONE" = yes ]; then
        TARGET_USER=juniper
        if ! id "$TARGET_USER" >/dev/null 2>&1; then
            say "Creating user '$TARGET_USER'"
            useradd -m -s /bin/bash -G sudo "$TARGET_USER" 2>/dev/null || useradd -m -s /bin/bash "$TARGET_USER"
            passwd -d "$TARGET_USER" >/dev/null
        fi
    else
        echo "Couldn't find your user account. Run again with: --user YOURNAME"; exit 1
    fi
fi
getent passwd "$TARGET_USER" >/dev/null || { echo "There is no user called '$TARGET_USER'."; exit 1; }
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
echo "Setting up Juniper OS for user: $TARGET_USER ($TARGET_HOME)"

# ------------------------------------------------------------ packages ----
pkgs_core=(
    xfce4-session xfwm4 xfce4-panel xfdesktop4 xfce4-settings xfconf
    thunar thunar-volman gvfs tumbler xfce4-terminal xfce4-appfinder
    xfce4-whiskermenu-plugin xfce4-pulseaudio-plugin xfce4-notifyd
    xfce4-screenshooter xfce4-taskmanager mousepad ristretto xarchiver
    dbus-x11 x11-xserver-utils xdotool libnotify-bin
    papirus-icon-theme fonts-inter fonts-noto-color-emoji fonts-dejavu-core
    python3 python3-gi gir1.2-gtk-3.0 librsvg2-common pavucontrol
    gtk2-engines-pixbuf dialog
)
pkgs_device=(
    xserver-xorg-core xserver-xorg-input-libinput xinit polkitd policykit-1
    lightdm lightdm-gtk-greeter xfce4-screensaver network-manager-gnome
    blueman pipewire-pulse wireplumber python3-libgpiod gpiod
)

available() { apt-cache show "$1" >/dev/null 2>&1; }

if [ "$DO_APT" = yes ]; then
    say "Installing the desktop (this can take a while)"
    export DEBIAN_FRONTEND=noninteractive
    # Finish any install that was interrupted earlier (e.g. power loss)
    dpkg --configure -a || true
    apt-get update
    want=("${pkgs_core[@]}")
    [ "$PHONE" = no ] && want+=("${pkgs_device[@]}")
    for b in firefox-esr chromium firefox; do
        if available "$b"; then want+=("$b"); break; fi
    done
    install=()
    for p in "${want[@]}"; do
        if available "$p"; then install+=("$p"); else warn "package $p not found, skipping"; fi
    done
    apt-get install -y --no-install-recommends "${install[@]}"
fi

# The button needs the newer (v2) GPIO library. Debian 13 has it; on older
# Debian, build it from PyPI instead.
if [ "$PHONE" = no ] && ! python3 -c "import gpiod; gpiod.request_lines" 2>/dev/null; then
    say "Installing the newer GPIO library for the front button"
    apt-get install -y --no-install-recommends python3-pip python3-dev gcc
    pip3 install --break-system-packages "gpiod>=2" || pip3 install "gpiod>=2" \
        || warn "Couldn't install the GPIO library; the front button won't work yet."
fi

# --------------------------------------------------------------- files ----
say "Installing Juniper files"
cp -r --no-preserve=ownership "$HERE/rootfs/." /
chmod 755 /usr/local/bin/juniper-*

say "Building the Juniper-Light and Juniper-Dark themes"
for mode in light dark; do
    name="Juniper-${mode^}"
    dir="/usr/share/themes/$name"
    rm -rf "$dir"
    mkdir -p "$dir/gtk-3.0"
    cat "$HERE/theme/gtk-3.0/$mode.css" "$HERE/theme/gtk-3.0/common.css" > "$dir/gtk-3.0/gtk.css"
    python3 "$HERE/theme/make-xfwm4-theme.py" "$dir/xfwm4" "$mode"
    cat > "$dir/index.theme" <<EOF
[Desktop Entry]
Type=X-GNOME-Metatheme
Name=$name
Comment=Juniper OS $mode theme

[X-GNOME-Metatheme]
GtkTheme=$name
MetacityTheme=$name
IconTheme=Papirus
EOF
done
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -f /usr/share/icons/hicolor || true

# The browser pin opens whatever browser is installed
if ! command -v x-www-browser >/dev/null; then
    for b in firefox-esr chromium firefox; do
        if command -v "$b" >/dev/null; then
            sed -i "s|^Exec=.*|Exec=$b|" /usr/share/applications/juniper-browser.desktop \
                /etc/xdg/juniper/xfce4/panel/launcher-4/browser.desktop
            break
        fi
    done
fi

# ------------------------------------------------------- device-only bits ----
if [ "$PHONE" = no ]; then
    say "Setting up the front button and login screen"
    groupadd -f gpio
    usermod -aG gpio "$TARGET_USER"
    udevadm control --reload 2>/dev/null || true
    udevadm trigger --subsystem-match=gpio 2>/dev/null || true

    if [ -d /etc/lightdm ]; then
        mkdir -p /etc/lightdm/lightdm-gtk-greeter.conf.d /etc/lightdm/lightdm.conf.d
        cat > /etc/lightdm/lightdm-gtk-greeter.conf.d/50-juniper.conf <<'EOF'
[greeter]
theme-name = Juniper-Dark
icon-theme-name = Papirus-Dark
font-name = Inter 11
background = /usr/share/backgrounds/juniper/juniper-dark.svg
user-background = false
position = 50%,center 50%,center
indicators = ~spacer;~clock;~spacer;~session;~a11y;~power
clock-format = %-I:%M %p   %A, %B %-d
EOF
        cat > /etc/lightdm/lightdm.conf.d/50-juniper.conf <<'EOF'
[Seat:*]
user-session = xfce
greeter-session = lightdm-gtk-greeter
EOF
    fi
fi

# ------------------------------------------- the user's existing desktop ----
# Old XFCE settings would hide Juniper's defaults, so move them aside.
XML="$TARGET_HOME/.config/xfce4/xfconf/xfce-perchannel-xml"
old=()
for f in xfce4-panel xsettings xfwm4 xfce4-desktop xfce4-keyboard-shortcuts xfce4-notifyd; do
    [ -f "$XML/$f.xml" ] && old+=("$XML/$f.xml")
done
[ -d "$TARGET_HOME/.config/xfce4/panel" ] && old+=("$TARGET_HOME/.config/xfce4/panel")
if [ ${#old[@]} -gt 0 ]; then
    backup="$TARGET_HOME/.config/juniper-backup-$(date +%Y%m%d-%H%M%S)"
    if [ "$ASSUME_YES" = no ]; then
        echo
        echo "Your current desktop settings (taskbar, theme, wallpaper, shortcuts)"
        echo "will be replaced by Juniper's. A backup goes to: $backup"
        read -r -p "Continue? [Y/n] " ans
        case "$ans" in [nN]*) echo "Stopped. Nothing else was changed."; exit 1 ;; esac
    fi
    mkdir -p "$backup"
    mv "${old[@]}" "$backup/"
    chown -R "$TARGET_USER:" "$backup"
fi
rm -f "$TARGET_HOME/.config/juniper/.first-login-done"

# Taskbar pins: the panel only reads these from the user's own folder.
for home in /etc/skel "$TARGET_HOME"; do
    mkdir -p "$home/.config/xfce4/panel"
    cp -r /etc/xdg/juniper/xfce4/panel/launcher-* "$home/.config/xfce4/panel/"
done
chown -R "$TARGET_USER:" "$TARGET_HOME/.config"

say "Juniper OS is installed!"
if [ "$PHONE" = yes ]; then
    echo "Start it from Termux with:  juniper"
else
    echo "Restart to start using it:  sudo reboot"
    echo "Then set up the front button:  sudo juniper-button-finder"
fi
