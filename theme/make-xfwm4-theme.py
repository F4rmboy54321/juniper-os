#!/usr/bin/python3
"""Draw Juniper's window decorations (xfwm4 theme) in a Windows 11 style.

Usage: make-xfwm4-theme.py OUTPUT_DIR light|dark

Pure Python (no image libraries needed): every image is drawn from simple
shape functions with 4x4 supersampling for smooth edges, then saved as PNG.
"""

import math
import os
import struct
import sys
import zlib

TITLE_H = 32      # title bar height (same as Windows 11)
BTN_W = 46        # caption button width (same as Windows 11)
CORNER = 8        # rounded top corners
SS = 4            # supersampling

PALETTES = {
    "light": dict(
        title=(243, 243, 243), title_inactive=(249, 249, 249),
        border=(200, 200, 200), border_inactive=(218, 218, 218),
        text="#1a1a1a", text_inactive="#9a9a9a",
        glyph=(26, 26, 26), glyph_inactive=(154, 154, 154),
        hover=(0, 0, 0, 15), press=(0, 0, 0, 28),
    ),
    "dark": dict(
        title=(32, 32, 32), title_inactive=(43, 43, 43),
        border=(64, 64, 64), border_inactive=(56, 56, 56),
        text="#ffffff", text_inactive="#8a8a8a",
        glyph=(255, 255, 255), glyph_inactive=(138, 138, 138),
        hover=(255, 255, 255, 18), press=(255, 255, 255, 12),
    ),
}
CLOSE_HOVER = (196, 43, 28)
CLOSE_PRESS = (200, 64, 51)


# ---------- tiny PNG writer -------------------------------------------------
def save_png(path, w, h, px):
    """px: list of rows, each a list of (r, g, b, a) tuples."""
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in px)

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(chunk(b"IEND", b""))


def blend(dst, src):
    """Alpha-composite src (r,g,b,a) over dst (r,g,b,a)."""
    sa = src[3] / 255
    da = dst[3] / 255
    oa = sa + da * (1 - sa)
    if oa == 0:
        return (0, 0, 0, 0)
    rgb = [round((src[i] * sa + dst[i] * da * (1 - sa)) / oa) for i in range(3)]
    return (*rgb, round(oa * 255))


def raster(w, h, layers):
    """layers: list of (coverage_fn(x, y) -> 0..1, rgba). Drawn in order."""
    img = [[(0, 0, 0, 0)] * w for _ in range(h)]
    for fn, col in layers:
        for y in range(h):
            for x in range(w):
                cov = 0
                for sy in range(SS):
                    for sx in range(SS):
                        cov += fn(x + (sx + 0.5) / SS, y + (sy + 0.5) / SS)
                cov /= SS * SS
                if cov > 0:
                    c = col if len(col) == 4 else (*col, 255)
                    img[y][x] = blend(img[y][x], (*c[:3], round(c[3] * cov)))
    return img


# ---------- shapes -----------------------------------------------------------
def full(x, y):
    return 1


def seg(x0, y0, x1, y1, width):
    """Line segment of given width (in pixels)."""
    def fn(x, y):
        dx, dy = x1 - x0, y1 - y0
        t = max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)))
        d = math.hypot(x - (x0 + t * dx), y - (y0 + t * dy))
        return 1 if d <= width / 2 else 0
    return fn


def rect_outline(x0, y0, x1, y1, width, radius=0):
    def fn(x, y):
        # signed distance to a rounded rectangle, keep a thin band
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        hx, hy = (x1 - x0) / 2 - radius, (y1 - y0) / 2 - radius
        qx, qy = abs(x - cx) - hx, abs(y - cy) - hy
        d = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - radius
        return 1 if abs(d) <= width / 2 else 0
    return fn


def union(*fns):
    return lambda x, y: 1 if any(f(x, y) for f in fns) else 0


def corner_fill(side):
    """Rounded top corner tile (CORNER wide, TITLE_H tall)."""
    r = CORNER

    def fn(x, y):
        if y >= r:
            return 1
        cx = r if side == "left" else 0
        return 1 if math.hypot(x - cx, y - r) <= r else 0
    return fn


def corner_border(side):
    r = CORNER

    def fn(x, y):
        edge_x = 0.5 if side == "left" else CORNER - 0.5
        if y >= r:
            return 1 if abs(x - edge_x) <= 0.5 else 0
        cx = r if side == "left" else 0
        return 1 if abs(math.hypot(x - cx, y - r) - (r - 0.5)) <= 0.5 else 0
    return fn


# ---------- caption button glyphs (10x10 like Windows 11) -------------------
def glyph(kind, ox, oy):
    s = 10
    if kind == "hide":          # minimize: horizontal line
        return seg(ox, oy + s / 2 + 0.5, ox + s, oy + s / 2 + 0.5, 1)
    if kind == "maximize":      # rounded square
        return rect_outline(ox + 0.5, oy + 0.5, ox + s - 0.5, oy + s - 0.5, 1, 1.5)
    if kind == "maximize-toggled":  # two overlapping squares (restore)
        back = union(seg(ox + 2.5, oy + 0.5, ox + s - 0.5, oy + 0.5, 1),
                     seg(ox + s - 0.5, oy + 0.5, ox + s - 0.5, oy + s - 2.5, 1))
        front = rect_outline(ox + 0.5, oy + 2.5, ox + s - 2.5, oy + s - 0.5, 1, 1.2)
        return union(back, front)
    if kind == "close":         # X
        return union(seg(ox, oy, ox + s, oy + s, 1.1), seg(ox + s, oy, ox, oy + s, 1.1))
    return lambda x, y: 0


def make(outdir, variant):
    p = PALETTES[variant]
    os.makedirs(outdir, exist_ok=True)

    def out(name, w, h, layers):
        save_png(os.path.join(outdir, name + ".png"), w, h, raster(w, h, layers))

    for state in ("active", "inactive"):
        bg = p["title"] if state == "active" else p["title_inactive"]
        bd = p["border"] if state == "active" else p["border_inactive"]
        gl = p["glyph"] if state == "active" else p["glyph_inactive"]

        # title bar strips: top border line + fill
        top_line = lambda x, y: 1 if y < 1 else 0
        for i in range(1, 6):
            out(f"title-{i}-{state}", 1, TITLE_H, [(full, bg), (top_line, bd)])
        # rounded top corners
        out(f"top-left-{state}", CORNER, TITLE_H,
            [(corner_fill("left"), bg), (corner_border("left"), bd)])
        out(f"top-right-{state}", CORNER, TITLE_H,
            [(corner_fill("right"), bg), (corner_border("right"), bd)])
        # 1px borders around the window
        out(f"left-{state}", 1, 8, [(full, bd)])
        out(f"right-{state}", 1, 8, [(full, bd)])
        out(f"bottom-{state}", 8, 1, [(full, bd)])
        out(f"bottom-left-{state}", 1, 1, [(full, bd)])
        out(f"bottom-right-{state}", 1, 1, [(full, bd)])

        # caption buttons
        gx, gy = (BTN_W - 10) / 2, (TITLE_H - 10) / 2
        for kind in ("hide", "maximize", "maximize-toggled", "close"):
            g = glyph(kind, gx, gy)
            tl = lambda x, y: 1 if y < 1 else 0
            base = [(full, bg), (tl, bd)]
            out(f"{kind}-{state}", BTN_W, TITLE_H, base + [(g, gl)])
            if kind == "close":
                hov = base + [(lambda x, y: 1 if y >= 1 else 0, CLOSE_HOVER), (g, (255, 255, 255))]
                prs = base + [(lambda x, y: 1 if y >= 1 else 0, CLOSE_PRESS), (g, (255, 255, 255))]
            else:
                hov = base + [(lambda x, y: 1 if y >= 1 else 0, p["hover"]), (g, p["glyph"])]
                prs = base + [(lambda x, y: 1 if y >= 1 else 0, p["press"]), (g, p["glyph"])]
            out(f"{kind}-prelight", BTN_W, TITLE_H, hov)
            out(f"{kind}-pressed", BTN_W, TITLE_H, prs)

        # window-menu button: plain background, xfwm4 draws the app icon on it
        out(f"menu-{state}", 36, TITLE_H, [(full, bg), (top_line, bd)])
    for s in ("prelight", "pressed"):
        out(f"menu-{s}", 36, TITLE_H, [(full, p["title"]), (lambda x, y: 1 if y < 1 else 0, p["border"])])

    with open(os.path.join(outdir, "themerc"), "w") as f:
        f.write(f"""# Juniper {variant} window theme (generated by make-xfwm4-theme.py)
active_text_color={p['text']}
inactive_text_color={p['text_inactive']}
title_alignment=left
title_horizontal_offset=4
title_vertical_offset_active=0
title_vertical_offset_inactive=0
title_shadow_active=false
title_shadow_inactive=false
full_width_title=true
button_offset=0
button_spacing=0
show_app_icon=true
shadow_delta_height=2
shadow_delta_width=0
shadow_delta_x=0
shadow_delta_y=-4
shadow_opacity=40
maximized_offset=0
""")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in PALETTES:
        sys.exit(__doc__)
    make(sys.argv[1], sys.argv[2])
