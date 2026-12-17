#!/bin/bash
# Build the Juniper OS live/install .iso for PCs and laptops (64-bit, x86).
#
#   sudo iso/build-iso.sh [OUTPUT_DIR]
#
# Needs (Debian/Ubuntu host): mmdebstrap debian-archive-keyring squashfs-tools
#   xorriso grub-pc-bin grub-efi-amd64-bin grub-common mtools dosfstools librsvg2-bin
# Result: OUTPUT_DIR/juniper-os-<version>-amd64.iso (boots on BIOS and UEFI PCs;
#         Secure Boot must be turned off for now).
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$REPO/out}"
VERSION="$(cat "$REPO/rootfs/etc/juniper/version" | tr ' ' '-')"
MIRROR="${MIRROR:-https://deb.debian.org/debian}"
# Optional: a CA certificate for networks that inspect HTTPS (e.g. a company
# proxy). It is used only while building and removed from the finished system.
EXTRA_CA="${EXTRA_CA:-}"
SUITE=trixie
WORK="${WORK:-$(mktemp -d /var/tmp/juniper-iso.XXXXXX)}"
ROOT="$WORK/rootfs"
ISO="$WORK/iso"
NAME="juniper-os-$VERSION-amd64"

say() { printf '\n\033[1;34m==>\033[0m \033[1m%s\033[0m\n' "$*"; }
[ "$(id -u)" -eq 0 ] || { echo "Run as root (sudo)."; exit 1; }
for t in mmdebstrap mksquashfs grub-mkrescue xorriso rsvg-convert; do
    command -v "$t" >/dev/null || { echo "Missing tool: $t (see the top of this script)"; exit 1; }
done
KEYRING=/usr/share/keyrings/debian-archive-keyring.gpg
[ -f "$KEYRING" ] || { echo "Missing $KEYRING (install debian-archive-keyring)"; exit 1; }
mkdir -p "$OUT" "$ISO/live" "$ISO/boot/grub"

# ------------------------------------------------------------------ 1 ------
say "Building the Juniper system (Debian $SUITE) in $ROOT"
ca_opts=()
if [ -n "$EXTRA_CA" ]; then
    # same path outside and inside the new system, so apt finds it in both
    cp "$EXTRA_CA" /etc/juniper-build-ca.crt
    ca_opts=(--aptopt='Acquire::https::CaInfo "/etc/juniper-build-ca.crt"'
             --setup-hook='mkdir -p "$1/etc" && cp /etc/juniper-build-ca.crt "$1/etc/"')
fi
mmdebstrap --mode=root --variant=important --keyring="$KEYRING" "${ca_opts[@]}" \
    --components="main contrib non-free-firmware" \
    --include="linux-image-amd64,live-boot,live-config,live-config-systemd,user-setup,systemd-sysv,sudo,locales,console-setup,keyboard-configuration,network-manager,ca-certificates,rsync" \
    --customize-hook='mkdir -p "$1/tmp/juniper-os"' \
    --customize-hook="copy-in $REPO/juniper-setup.sh $REPO/rootfs $REPO/theme $REPO/iso /tmp/juniper-os/" \
    --customize-hook='chroot "$1" bash /tmp/juniper-os/iso/chroot-pc.sh' \
    --customize-hook='rm -rf "$1/tmp/juniper-os" "$1/etc/juniper-build-ca.crt" "$1/etc/apt/apt.conf.d/99mmdebstrap"' \
    "$SUITE" "$ROOT" "$MIRROR"

# ------------------------------------------------------------------ 2 ------
say "Packing the system (this takes a while)"
cp "$(ls -1 "$ROOT"/boot/vmlinuz-* | sort -V | tail -1)" "$ISO/live/vmlinuz"
cp "$(ls -1 "$ROOT"/boot/initrd.img-* | sort -V | tail -1)" "$ISO/live/initrd.img"
# keep the empty proc/sys/dev/run/tmp folders: Linux needs them to start
mksquashfs "$ROOT" "$ISO/live/filesystem.squashfs" -noappend -comp xz -b 1M \
    -wildcards -e 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' 'var/tmp/*' 
du -sh "$ISO/live/filesystem.squashfs"

# ------------------------------------------------------------------ 3 ------
say "Adding the start-up menu"
cp "$REPO/iso/grub.cfg" "$ISO/boot/grub/grub.cfg"
rsvg-convert -w 1024 -h 768 --keep-aspect-ratio "$REPO/rootfs/usr/share/backgrounds/juniper/juniper-dark.svg" \
    -o "$ISO/boot/grub/juniper-bg.png"
mkdir -p "$ISO/boot/grub/fonts"
cp /usr/share/grub/unicode.pf2 "$ISO/boot/grub/fonts/" 2>/dev/null || true
echo "Juniper OS $VERSION" > "$ISO/.disk-info" 2>/dev/null || true
(cd "$ISO" && find live -type f -print0 | xargs -0 md5sum > md5sum.txt)

# ------------------------------------------------------------------ 4 ------
say "Making the .iso"
grub-mkrescue -o "$OUT/$NAME.iso" "$ISO" -- -volid "JUNIPER_OS"
(cd "$OUT" && sha256sum "$NAME.iso" > "$NAME.iso.sha256")
ls -lh "$OUT/$NAME.iso"
[ -n "${KEEP_WORK:-}" ] || rm -rf "$WORK"
rm -f /etc/juniper-build-ca.crt
say "Done: $OUT/$NAME.iso"
