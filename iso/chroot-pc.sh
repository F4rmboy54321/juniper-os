#!/bin/bash
# Runs INSIDE the new system while build-iso.sh builds it.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
J=/tmp/juniper-os

echo "juniper" > /etc/hostname
printf '127.0.0.1\tlocalhost\n127.0.1.1\tjuniper\n' > /etc/hosts

# English (US) by default; the installer lets people change it.
sed -i 's/^# *en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen
locale-gen
echo 'LANG=en_US.UTF-8' > /etc/default/locale

cat > /etc/apt/sources.list <<'EOF'
deb https://deb.debian.org/debian trixie main contrib non-free-firmware
deb https://deb.debian.org/debian trixie-updates main contrib non-free-firmware
deb https://deb.debian.org/debian-security trixie-security main contrib non-free-firmware
EOF
apt-get update

# PC hardware support + installer. Names that don't exist are skipped.
pc_pkgs=(
    xserver-xorg xserver-xorg-video-all xserver-xorg-input-all
    firmware-linux-free firmware-misc-nonfree firmware-realtek firmware-iwlwifi
    firmware-atheros firmware-brcm80211 firmware-amd-graphics firmware-intel-graphics
    firmware-intel-misc firmware-sof-signed intel-microcode amd64-microcode
    grub-pc-bin grub-efi-amd64-bin grub-common grub2-common efibootmgr os-prober
    shim-signed grub-efi-amd64-signed mokutil
    firmware-mediatek firmware-libertas firmware-ti-connectivity firmware-cirrus bluez-firmware
    firmware-zd1211 firmware-bnx2 firmware-bnx2x xfce4-power-manager
    dosfstools e2fsprogs btrfs-progs xfsprogs cryptsetup ntfs-3g
    calamares qml-module-qtquick2 qml-module-qtquick-window2 qml-module-qtquick-controls2
    squashfs-tools libpwquality-tools
    bash-completion nano curl wget less zstd
)
want=()
for p in "${pc_pkgs[@]}"; do
    info="$(apt-cache policy "$p" 2>/dev/null || true)"
    if [[ "$info" == *"Candidate: "* && "$info" != *"Candidate: (none)"* ]]; then
        want+=("$p")
    else
        echo "skipping missing package: $p"
    fi
done
apt-get install -y --no-install-recommends "${want[@]}"

# The Juniper desktop (blue edition), with first-boot setup turned on
bash "$J/juniper-setup.sh" --image --edition juniper

# ---- installer: Juniper's settings and branding
mkdir -p /etc/calamares
cp -r "$J/iso/calamares/." /etc/calamares/
# the installer shows the real version (from rootfs/etc/juniper/version)
ver="$(cat /etc/juniper/version)"
sed -i "s/@VERSION@/$ver/g; s/@SHORT@/${ver%% *}/g" /etc/calamares/branding/juniper/branding.desc

# ---- live-session extras (the installer removes these from installed systems)
cat > /usr/local/bin/juniper-install <<'EOF'
#!/bin/sh
# Start the Juniper installer (live USB only)
exec sudo -E /usr/bin/calamares "$@"
EOF
chmod 755 /usr/local/bin/juniper-install
cat > /usr/share/applications/install-juniper.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Install Juniper
Comment=Install Juniper OS on this computer
Exec=juniper-install
Icon=juniper-logo
Categories=System;
EOF
cat > /usr/local/bin/juniper-live-welcome <<'EOF'
#!/bin/sh
# Live USB: open the installer if "Install Juniper" was picked in the boot menu,
# otherwise tell people where to find it.
sleep 4
if grep -qw juniper.install /proc/cmdline; then
    exec juniper-install
else
    notify-send -a Juniper -i juniper-logo "You're trying Juniper" \
        "Nothing on this computer has changed. To install Juniper, open Start and pick \"Install Juniper\"."
fi
EOF
chmod 755 /usr/local/bin/juniper-live-welcome
cat > /etc/xdg/autostart/juniper-live-install.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Juniper live welcome
Exec=/usr/local/bin/juniper-live-welcome
NoDisplay=true
OnlyShowIn=XFCE;
EOF
# Pin "Install Juniper" first in the Start menu for the live session
sed -i '1i install-juniper' /etc/juniper/start-pins
# The live user may change settings (Wi-Fi, time zone, language) without a password
mkdir -p /etc/polkit-1/rules.d
cat > /etc/polkit-1/rules.d/49-juniper-live.rules <<'EOF2'
// Juniper live USB only (the installer removes this file)
polkit.addRule(function(action, subject) {
    if (subject.user == "juniper" && subject.local && subject.active) {
        return polkit.Result.YES;
    }
});
EOF2

# ---- tidy up
# don't keep the build machine's network settings (NetworkManager fills this in)
printf '# Filled in by NetworkManager when you connect to a network\n' > /etc/resolv.conf
update-initramfs -u -k all
apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/*.bin
: > /etc/machine-id
rm -f /var/lib/dbus/machine-id
