#!/bin/bash
# Build the Juniper OS live/install .iso for PCs and laptops (64-bit, x86).
#
#   sudo iso/build-iso.sh [OUTPUT_DIR]
#
# Needs (Debian/Ubuntu host): mmdebstrap debian-archive-keyring squashfs-tools
#   xorriso grub-pc-bin grub-efi-amd64-bin grub-common mtools dosfstools librsvg2-bin
# Result: OUTPUT_DIR/juniper-os-<version>-amd64.iso (boots on BIOS and UEFI PCs,
#         with Secure Boot on or off, from a USB stick or a DVD).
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
for t in mmdebstrap mksquashfs grub-mkimage xorriso rsvg-convert mkfs.vfat mcopy; do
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
# zstd unpacks several times faster than xz, so the live USB feels much quicker
mksquashfs "$ROOT" "$ISO/live/filesystem.squashfs" -noappend -comp zstd -Xcompression-level 19 -b 1M \
    -wildcards -e 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' 'var/tmp/*' 
du -sh "$ISO/live/filesystem.squashfs"

# ------------------------------------------------------------------ 3 ------
say "Adding the start-up menu"
cp "$REPO/iso/grub.cfg" "$ISO/boot/grub/grub.cfg"
rsvg-convert -w 1024 -h 768 --keep-aspect-ratio "$REPO/rootfs/usr/share/backgrounds/juniper/juniper-dark.svg" \
    -o "$ISO/boot/grub/juniper-bg.png"
mkdir -p "$ISO/boot/grub/fonts"
cp /usr/share/grub/unicode.pf2 "$ISO/boot/grub/fonts/" 2>/dev/null || true
# Juniper's own files, so an installed Juniper can update itself from this
# .iso or USB stick (Settings > Updates & drivers) without wiping anything
rm -rf "$ISO/juniper" && mkdir -p "$ISO/juniper"
cp -r "$REPO/juniper-setup.sh" "$REPO/rootfs" "$REPO/theme" "$ISO/juniper/"
(cd "$ISO" && find live -type f -print0 | xargs -0 md5sum > md5sum.txt)

# ------------------------------------------------------------------ 4 ------
say "Making the .iso (BIOS and UEFI, Secure Boot works)"
G=/usr/lib/grub
# Old (BIOS) PCs: GRUB from this build machine
mkdir -p "$ISO/boot/grub/i386-pc"
cp "$G"/i386-pc/*.mod "$G"/i386-pc/*.lst "$ISO/boot/grub/i386-pc/"
grub-mkimage -O i386-pc-eltorito -d "$G/i386-pc" -p /boot/grub \
    -o "$ISO/boot/grub/i386-pc/eltorito.img" biosdisk iso9660
# UEFI PCs: Debian's signed shim and GRUB, so Secure Boot can stay on.
# The signed GRUB reads EFI/debian/grub.cfg, which finds this USB stick by a
# file only it has, then shows the normal menu (boot/grub/grub.cfg).
DISK_ID="juniper-$(date +%Y%m%d%H%M%S)"
mkdir -p "$ISO/.disk"
echo "Juniper OS $VERSION" > "$ISO/.disk/info"
touch "$ISO/.disk/$DISK_ID"
EFI="$WORK/efi"
rm -rf "$EFI" && mkdir -p "$EFI/EFI/boot" "$EFI/EFI/debian"
cp "$ROOT/usr/lib/shim/shimx64.efi.signed" "$EFI/EFI/boot/bootx64.efi"
cp "$ROOT/usr/lib/shim/mmx64.efi.signed" "$EFI/EFI/boot/mmx64.efi"
cp "$ROOT/usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed" "$EFI/EFI/boot/grubx64.efi"
printf 'search --no-floppy --set=root --file /.disk/%s\nset prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n' \
    "$DISK_ID" > "$EFI/EFI/debian/grub.cfg"
rm -rf "$ISO/EFI" && cp -r "$EFI/EFI" "$ISO/"
rm -f "$ISO/boot/grub/efi.img"
mkfs.vfat -C -n JUNIPER_EFI "$ISO/boot/grub/efi.img" $(( $(du -sk "$EFI" | cut -f1) + 1024 )) >/dev/null
mcopy -s -i "$ISO/boot/grub/efi.img" "$EFI/EFI" ::/
efi_sectors=$(( ($(stat -c %s "$ISO/boot/grub/efi.img") + 511) / 512 ))
xorriso -as mkisofs -iso-level 3 -full-iso9660-filenames -joliet -joliet-long -rational-rock \
    -volid JUNIPER_OS \
    --grub2-mbr "$G/i386-pc/boot_hybrid.img" --protective-msdos-label \
    -partition_cyl_align off -partition_offset 0 \
    -efi-boot-part --efi-boot-image \
    -c /boot/boot.catalog \
    -b /boot/grub/i386-pc/eltorito.img -no-emul-boot -boot-load-size 4 -boot-info-table --grub2-boot-info \
    -eltorito-alt-boot -e /boot/grub/efi.img -no-emul-boot -boot-load-size "$efi_sectors" \
    -o "$OUT/$NAME.iso" "$ISO"
(cd "$OUT" && sha256sum "$NAME.iso" > "$NAME.iso.sha256")
ls -lh "$OUT/$NAME.iso"
[ -n "${KEEP_WORK:-}" ] || rm -rf "$WORK"
rm -f /etc/juniper-build-ca.crt
say "Done: $OUT/$NAME.iso"
