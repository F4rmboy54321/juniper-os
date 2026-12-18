#!/bin/bash
# Juniper OS setup: turns a Debian system into Juniper OS.
#
#   sudo ./juniper-setup.sh            on a device (Orange Pi, PC, laptop)
#   sudo ./juniper-setup.sh --phone    inside Debian on Android (Termux), used
#                                      by phone/juniper-phone.sh
#   sudo ./juniper-setup.sh --image    while building an .iso/.img (no user
#                                      yet: first boot asks for one)
#   sudo ./juniper-setup.sh --update   update an installed Juniper to this
#                                      version (used by Settings > Updates;
#                                      keeps everyone's settings)
# Options:
#   --edition juniper|orange   Juniper (blue, PCs) or Orange Juniper (orange,
#                              Orange Pi). Default: orange on an Orange Pi.
#   --user NAME   the person who will use the desktop (default: auto-detect)
#   --yes         don't ask questions
#   --no-apt      skip installing packages (for testing)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
MODE=device; ASSUME_YES=no; DO_APT=yes; TARGET_USER=""; EDITION=""
while [ $# -gt 0 ]; do
    case "$1" in
        --phone) MODE=phone ;;
        --image) MODE=image; ASSUME_YES=yes ;;
        --update) MODE=update; ASSUME_YES=yes ;;
        --edition) EDITION="$2"; shift ;;
        --yes|-y) ASSUME_YES=yes ;;
        --no-apt) DO_APT=no ;;
        --user) TARGET_USER="$2"; shift ;;
        -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
    shift
done

say()  { printf '\n\033[1;34m==>\033[0m \033[1m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*"; }

[ "$(id -u)" -eq 0 ] || { echo "Please run with sudo:  sudo $0 $*"; exit 1; }

# ------------------------------------------------------------- edition ----
if [ -z "$EDITION" ] && [ -f /etc/juniper/edition.conf ] && [ "$MODE" = update ]; then
    EDITION="$(sed -n 's/^id *= *//p' /etc/juniper/edition.conf)"
fi
if [ -z "$EDITION" ]; then
    EDITION=juniper
    grep -qi "orange pi" /proc/device-tree/model 2>/dev/null && EDITION=orange
fi
case "$EDITION" in
    juniper) ED_NAME="Juniper OS"; ACCENT=blue; WALL=juniper; LOGO=juniper-logo
             THEME_L=Juniper-Light; THEME_D=Juniper-Dark ;;
    orange)  ED_NAME="Orange Juniper"; ACCENT=orange; WALL=orange; LOGO=juniper-logo-orange
             THEME_L=Juniper-Light-Orange; THEME_D=Juniper-Dark-Orange ;;
    *) echo "Unknown edition '$EDITION' (use juniper or orange)"; exit 1 ;;
esac
echo "Edition: $ED_NAME"

# ---------------------------------------------------------------- user ----
if [ "$MODE" != image ] && [ "$MODE" != update ]; then
    if [ -z "$TARGET_USER" ]; then
        TARGET_USER="${SUDO_USER:-}"
        [ "$TARGET_USER" = root ] && TARGET_USER=""
        [ -n "$TARGET_USER" ] || [ "$MODE" = phone ] || TARGET_USER="$(getent passwd 1000 | cut -d: -f1 || true)"
    fi
    if [ -z "$TARGET_USER" ]; then
        if [ "$MODE" = phone ]; then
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
    echo "Setting up $ED_NAME for user: $TARGET_USER ($TARGET_HOME)"
fi

# ------------------------------------------------------------ packages ----
pkgs_core=(
    xfce4-session xfwm4 xfce4-panel xfdesktop4 xfce4-settings xfconf
    thunar thunar-volman gvfs tumbler xfce4-terminal xfce4-appfinder
    xfce4-docklike-plugin xfce4-genmon-plugin xfce4-notifyd
    xfce4-screenshooter xfce4-taskmanager mousepad ristretto xarchiver
    dbus-x11 x11-xserver-utils x11-utils xinput xdotool libnotify-bin pulseaudio-utils
    pciutils usbutils
    libglib2.0-bin xdg-user-dirs
    papirus-icon-theme fonts-inter fonts-noto-color-emoji fonts-dejavu-core
    python3 python3-gi gir1.2-gtk-3.0 librsvg2-common librsvg2-bin pavucontrol
    gtk2-engines-pixbuf dialog
)
pkgs_device=(
    xserver-xorg-core xserver-xorg-input-libinput xinit polkitd pkexec
    lightdm slick-greeter lightdm-gtk-greeter light-locker mate-polkit
    network-manager network-manager-gnome bluez blueman rfkill
    wpasupplicant wireless-regdb iw
    pipewire-pulse wireplumber pipewire-alsa libspa-0.2-bluetooth
    systemd-timesyncd brightnessctl locales zram-tools
    xfce4-power-manager power-profiles-daemon
)
pkgs_orange=(python3-libgpiod gpiod)
# Windows program support (Wine) is not installed here: it's offered in
# first-boot setup, in Settings > Apps, and when you open an .exe file.

# NOTE: packages are installed without their "recommended" extras to keep
# Juniper small, so anything a feature really needs must be listed above
# (for example wpasupplicant, without which Wi-Fi can't work).

# A package counts only if apt can actually install it (not just knows the name)
available() {
    local info
    info="$(apt-cache policy "$1" 2>/dev/null || true)"
    [[ "$info" == *"Candidate: "* && "$info" != *"Candidate: (none)"* ]]
}

if [ "$DO_APT" = yes ] && [ "$MODE" = update ] && ! apt-get update; then
    # updating from an .iso or USB stick without internet: update Juniper's own
    # files now; new Debian packages come with the next online update
    warn "No internet connection: skipping new packages this time."
    DO_APT=no
fi
if [ "$DO_APT" = yes ]; then
    say "Installing the desktop (this can take a while)"
    export DEBIAN_FRONTEND=noninteractive
    # Finish any install that was interrupted earlier (e.g. power loss)
    dpkg --configure -a || true
    apt-get update
    want=("${pkgs_core[@]}")
    [ "$MODE" = phone ] || want+=("${pkgs_device[@]}")
    [ "$MODE" != phone ] && [ "$EDITION" = orange ] && want+=("${pkgs_orange[@]}")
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
if [ "$MODE" != phone ] && [ "$EDITION" = orange ] \
        && ! python3 -c "import gpiod; gpiod.request_lines" 2>/dev/null; then
    say "Installing the newer GPIO library for the front button"
    apt-get install -y --no-install-recommends python3-pip python3-dev gcc
    pip3 install --break-system-packages "gpiod>=2" || pip3 install "gpiod>=2" \
        || warn "Couldn't install the GPIO library; the front button won't work yet."
fi

# --------------------------------------------------------------- files ----
say "Installing Juniper files"
cp -r --no-preserve=ownership "$HERE/rootfs/." /
chmod 755 /usr/local/bin/juniper-*
# prepare Juniper's Python code once, so apps don't redo it at every start
python3 -m compileall -q /usr/local/lib/juniper >/dev/null 2>&1 || true

# Settings apps that now live inside Juniper Settings are hidden from Start
# (they still work). Keep their real entry so icons and "Open with" still work.
mkdir -p /usr/local/share/applications
grep -v '^#' /usr/share/juniper/hidden-apps | while read -r id; do
    [ -n "$id" ] && [ -f "/usr/share/applications/$id.desktop" ] || continue
    grep -v '^NoDisplay=' "/usr/share/applications/$id.desktop" \
        | sed '0,/^\[Desktop Entry\]/s//[Desktop Entry]\nNoDisplay=true/' \
        > "/usr/local/share/applications/$id.desktop"
done
grep -v '^#' /usr/share/juniper/renamed-apps | while IFS='|' read -r id name; do
    src="/usr/share/applications/$id.desktop"
    [ -n "$id" ] && [ -f "$src" ] || continue
    sed "0,/^Name=.*/s//Name=$name/" "$src" > "/usr/local/share/applications/$id.desktop"
done
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/local/share/applications || true
# The taskbar popups replace these tray icons
mkdir -p /etc/xdg/juniper/autostart
for a in nm-applet blueman; do
    printf '[Desktop Entry]\nType=Application\nName=%s\nHidden=true\n' "$a" > "/etc/xdg/juniper/autostart/$a.desktop"
done
# Windows programs (.exe) open with Wine on 64-bit PCs; if Wine isn't added
# yet, opening one offers to add it.
if [ "$MODE" != phone ] && [ "$(dpkg --print-architecture)" = amd64 ]; then
    mkdir -p /etc/xdg
    touch /etc/xdg/mimeapps.list
    grep -q '^\[Default Applications\]' /etc/xdg/mimeapps.list || echo '[Default Applications]' >> /etc/xdg/mimeapps.list
    for m in application/x-ms-dos-executable application/x-msdownload application/vnd.microsoft.portable-executable \
             application/x-msi application/x-ms-shortcut application/x-ms-installer application/x-wine-extension-msi; do
        grep -q "^$m=" /etc/xdg/mimeapps.list || sed -i "/^\[Default Applications\]/a $m=juniper-wine.desktop" /etc/xdg/mimeapps.list
    done
else
    rm -f /usr/share/applications/juniper-wine.desktop
fi

cat > /etc/juniper/edition.conf <<EOF
[edition]
id = $EDITION
name = $ED_NAME
accent = $ACCENT
wallpaper = $WALL
logo = $LOGO
firstboot_theme = $THEME_L
EOF

# Start button = this edition's logo
cp "/usr/share/icons/hicolor/scalable/apps/$LOGO.svg" /usr/share/icons/hicolor/scalable/apps/juniper-start.svg
# Default theme for new desktops
sed -i "s|name=\"ThemeName\" type=\"string\" value=\"[^\"]*\"|name=\"ThemeName\" type=\"string\" value=\"$THEME_L\"|" \
    /etc/xdg/juniper/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml

say "Building the Juniper themes"
bash "$HERE/theme/build-themes.sh" /usr/share/themes
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -f /usr/share/icons/hicolor || true

# Pin whichever browser is installed (taskbar and Start)
for b in firefox-esr chromium firefox; do
    if [ -f "/usr/share/applications/$b.desktop" ]; then
        sed -i "s/firefox-esr/$b/" /etc/xdg/juniper/xfce4/panel/docklike.rc /etc/juniper/start-pins
        command -v x-www-browser >/dev/null || sed -i "s|^Exec=.*|Exec=$b|" /usr/share/applications/juniper-browser.desktop
        break
    fi
done

# Taskbar pins for every new account
mkdir -p /etc/skel/.config/xfce4/panel
cp -r /etc/xdg/juniper/xfce4/panel/launcher-* /etc/skel/.config/xfce4/panel/

# ---------------------------------------- login screen, lock, first boot ----
if [ "$MODE" != phone ]; then
    say "Setting up the login screen and screen lock"
    if [ "$EDITION" = orange ]; then
        # the front button (Orange Juniper only)
        groupadd -f -r gpio          # system group, so it never takes the first user's GID 1000
        [ -n "$TARGET_USER" ] && usermod -aG gpio "$TARGET_USER"
        if [ "$MODE" = device ] || [ "$MODE" = update ]; then
            udevadm control --reload 2>/dev/null || true
            udevadm trigger --subsystem-match=gpio 2>/dev/null || true
        fi
    else
        rm -f /etc/udev/rules.d/60-juniper-gpio.rules /usr/local/bin/juniper-button /usr/local/bin/juniper-button-finder \
              /etc/juniper/button.conf
    fi
    # Wi-Fi, Bluetooth and the clock can be changed from Settings
    for g in netdev bluetooth; do getent group "$g" >/dev/null && [ -n "$TARGET_USER" ] && usermod -aG "$g" "$TARGET_USER"; done
    systemctl enable systemd-timesyncd 2>/dev/null || true
    # speed: compressed swap in memory, and no second background update check
    # at start-up (Settings > Updates & drivers does this)
    systemctl enable zramswap 2>/dev/null || true
    systemctl disable apt-daily.timer apt-daily-upgrade.timer 2>/dev/null || true

    # Pictures for the login screen
    BG=/usr/share/backgrounds/juniper
    if command -v rsvg-convert >/dev/null; then
        rsvg-convert -w 1920 -h 1080 "$BG/$WALL-dark.svg" -o "$BG/login.png"
        rsvg-convert -w 96 -h 96 "/usr/share/icons/hicolor/scalable/apps/$LOGO.svg" -o "$BG/login-logo.png"
    fi

    if [ -d /etc/lightdm ]; then
        mkdir -p /etc/lightdm/lightdm.conf.d /etc/lightdm/lightdm-gtk-greeter.conf.d
        greeter=lightdm-gtk-greeter
        [ -e /usr/share/xgreeters/slick-greeter.desktop ] && greeter=slick-greeter
        # Show your name and a password box (no automatic login)
        for f in /etc/lightdm/lightdm.conf.d/*autologin*.conf; do
            [ -e "$f" ] && mv "$f" "$f.disabled-by-juniper"
        done
        cat > /etc/lightdm/lightdm.conf.d/50-juniper.conf <<EOF
[Seat:*]
user-session = xfce
greeter-session = $greeter
greeter-hide-users = false
EOF
        cat > /etc/lightdm/slick-greeter.conf <<EOF
[Greeter]
background = $BG/login.png
background-color = #101010
draw-user-backgrounds = false
draw-grid = false
theme-name = $THEME_D
icon-theme-name = Papirus-Dark
font-name = Inter 11
logo = $BG/login-logo.png
show-hostname = false
show-power = true
show-a11y = true
show-keyboard = false
show-clock = true
clock-format = %-I:%M %p
EOF
        cat > /etc/lightdm/lightdm-gtk-greeter.conf.d/50-juniper.conf <<EOF
[greeter]
theme-name = $THEME_D
icon-theme-name = Papirus-Dark
font-name = Inter 11
background = $BG/login.png
user-background = false
indicators = ~spacer;~clock;~spacer;~session;~a11y;~power
clock-format = %-I:%M %p   %A, %B %-d
EOF
    fi

    # First boot: ask for name, username and password (images only)
    if [ "$MODE" = image ]; then
        touch /etc/juniper/firstboot
        systemctl enable juniper-firstboot.service 2>/dev/null \
            || ln -sf /etc/systemd/system/juniper-firstboot.service \
                      /etc/systemd/system/graphical.target.wants/juniper-firstboot.service
    fi
fi

# ------------------------------------------- the user's existing desktop ----
if [ -n "$TARGET_USER" ]; then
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
    rm -f "$TARGET_HOME/.config/juniper/.first-login-done" "$TARGET_HOME/.config/juniper/appearance.conf"
    mkdir -p "$TARGET_HOME/.config/xfce4/panel"
    cp -r /etc/xdg/juniper/xfce4/panel/launcher-* "$TARGET_HOME/.config/xfce4/panel/"
    chown -R "$TARGET_USER:" "$TARGET_HOME/.config"
fi

say "$ED_NAME is installed!"
case "$MODE" in
    phone)  echo "Start it from Termux with:  juniper" ;;
    image)  echo "Image is ready; first boot will ask for a name and password." ;;
    update) echo "Juniper is up to date. Restart to finish." ;;
    device) echo "Restart to start using it:  sudo reboot"
            echo "You'll sign in with your account's password on the new login screen."
            [ "$EDITION" = orange ] && echo "Then set up the front button:  sudo juniper-button-finder"
            ;;
esac
