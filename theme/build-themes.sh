#!/bin/bash
# Build every Juniper theme into DEST (default /usr/share/themes):
#   Juniper-Light, Juniper-Dark                     (blue accent)
#   Juniper-Light-Orange, Juniper-Dark-Orange, ...  (other accents)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="${1:-/usr/share/themes}"

for mode in light dark; do
    M="${mode^}"
    # window decorations (same for every accent)
    rm -rf "$DEST/Juniper-$M"
    mkdir -p "$DEST/Juniper-$M"
    python3 "$HERE/make-xfwm4-theme.py" "$DEST/Juniper-$M/xfwm4" "$mode"

    grep -v '^#' "$HERE/accents.txt" | while read -r accent lc lh lt dc dh dt; do
        [ -n "$accent" ] || continue
        if [ "$mode" = light ]; then c=$lc h=$lh t=$lt; else c=$dc h=$dh t=$dt; fi
        name="Juniper-$M"
        [ "$accent" = blue ] || name="Juniper-$M-${accent^}"
        dir="$DEST/$name"
        mkdir -p "$dir/gtk-3.0"
        [ "$accent" = blue ] || ln -sfn "../Juniper-$M/xfwm4" "$dir/xfwm4"
        {
            cat "$HERE/gtk-3.0/$mode.css"
            printf '@define-color j_accent %s;\n@define-color j_accent_hover %s;\n@define-color j_accent_fg %s;\n' "$c" "$h" "$t"
            cat "$HERE/gtk-3.0/common.css"
        } > "$dir/gtk-3.0/gtk.css"
        cat > "$dir/index.theme" <<EOT
[Desktop Entry]
Type=X-GNOME-Metatheme
Name=$name
Comment=Juniper OS $mode theme, $accent accent

[X-GNOME-Metatheme]
GtkTheme=$name
MetacityTheme=Juniper-$M
IconTheme=Papirus
EOT
    done
done
