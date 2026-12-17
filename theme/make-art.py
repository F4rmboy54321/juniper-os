#!/usr/bin/python3
"""Draw Juniper's logos and wallpapers (SVG) for both editions.

Usage: make-art.py OUTPUT_ROOT
Writes:
  OUTPUT_ROOT/usr/share/icons/hicolor/scalable/apps/juniper-logo[-orange].svg
  OUTPUT_ROOT/usr/share/backgrounds/juniper/{juniper,orange}-{light,dark}.svg
"""
import os
import sys

EDITIONS = {
    # berry gradient (highlight, middle, edge)
    "juniper": dict(berry=("#8fd3ff", "#2b7fe0", "#3a3fb8"),
                    light=("#e8eef7", "#b9cde8", "#ffffff",
                           [("#9fd2ff", "#2e6fd8"), ("#b8b4ff", "#4a52d6"), ("#8de0d0", "#2a8fc4")]),
                    dark=("#0a1424", "#0f2a4d", "#2d6fd0",
                          [("#4cc2ff", "#1c3f9a"), ("#7b74ff", "#262a8a"), ("#3fd0c0", "#155a8a")])),
    "orange": dict(berry=("#ffd69a", "#f47b20", "#c2410c"),
                   light=("#fbf0e6", "#f2c8a6", "#ffffff",
                          [("#ffc98a", "#e8601c"), ("#ffb0a0", "#d9443a"), ("#ffe08a", "#e89a1c")]),
                   dark=("#1a0d06", "#3a1a0a", "#d0601c",
                         [("#ff9b50", "#8a2e0c"), ("#ff7a6a", "#7a1c24"), ("#ffc04a", "#8a4a0c")])),
}


def logo(berry):
    hi, mid, edge = berry
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
  <defs>
    <radialGradient id="b" cx="0.35" cy="0.3" r="0.8">
      <stop offset="0" stop-color="{hi}"/><stop offset="0.55" stop-color="{mid}"/><stop offset="1" stop-color="{edge}"/>
    </radialGradient>
    <linearGradient id="l" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#5fd39a"/><stop offset="1" stop-color="#1f9a6a"/>
    </linearGradient>
  </defs>
  <path d="M34 4 C40 8 44 14 44 20 C38 18 34 12 34 4 Z" fill="url(#l)"/>
  <path d="M30 6 C25 9 22 14 22 19 C27 17 30 12 30 6 Z" fill="url(#l)" opacity="0.85"/>
  <circle cx="21" cy="42" r="15" fill="url(#b)"/>
  <circle cx="43" cy="42" r="15" fill="url(#b)"/>
  <circle cx="32" cy="25" r="13" fill="url(#b)"/>
  <circle cx="16" cy="36" r="3.5" fill="#fff" opacity="0.45"/>
  <circle cx="38" cy="36" r="3.5" fill="#fff" opacity="0.45"/>
  <circle cx="28" cy="20" r="3" fill="#fff" opacity="0.45"/>
</svg>
'''


def wallpaper(bg1, bg2, glow, cols):
    petals = "".join(
        f'<ellipse cx="0" cy="-150" rx="120" ry="230" transform="rotate({i * 40})" '
        f'fill="url(#p{i % 3})" opacity="0.55"/>' for i in range(9))
    grads = "".join(
        f'<linearGradient id="p{i}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{a}"/>'
        f'<stop offset="1" stop-color="{b}"/></linearGradient>' for i, (a, b) in enumerate(cols))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1080" width="1920" height="1080">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{bg1}"/><stop offset="1" stop-color="{bg2}"/></linearGradient>
<radialGradient id="glow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="{glow}" stop-opacity="0.9"/><stop offset="1" stop-color="{glow}" stop-opacity="0"/></radialGradient>
{grads}
<filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="6"/></filter>
</defs>
<rect width="1920" height="1080" fill="url(#bg)"/>
<circle cx="960" cy="560" r="520" fill="url(#glow)"/>
<g transform="translate(960 580) scale(1.15)" filter="url(#soft)">{petals}</g>
</svg>
'''


def main(root):
    icons = os.path.join(root, "usr/share/icons/hicolor/scalable/apps")
    walls = os.path.join(root, "usr/share/backgrounds/juniper")
    os.makedirs(icons, exist_ok=True)
    os.makedirs(walls, exist_ok=True)
    for ed, d in EDITIONS.items():
        suffix = "" if ed == "juniper" else f"-{ed}"
        with open(os.path.join(icons, f"juniper-logo{suffix}.svg"), "w") as f:
            f.write(logo(d["berry"]))
        for mode in ("light", "dark"):
            bg1, bg2, glow, cols = d[mode]
            with open(os.path.join(walls, f"{ed}-{mode}.svg"), "w") as f:
                f.write(wallpaper(bg1, bg2, glow, cols))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
