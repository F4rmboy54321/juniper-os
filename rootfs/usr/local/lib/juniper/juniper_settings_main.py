#!/usr/bin/python3
"""Juniper Settings: a Windows 11-style settings app for Juniper OS.

GUI:   juniper-settings [--page home|connections|display|personalization|cursor|
                                 power|apps|language|updates|button|about]
CLI:   juniper-settings --apply-mode light|dark [blue|orange|green|purple]
       juniper-settings --set-wallpaper FILE
       juniper-settings --login           (run by the session at every login)
       juniper-settings --apply-display   (re-apply saved display settings)
       juniper-settings --apply-input     (re-apply mouse/touchpad settings)
"""

import configparser
import os
import platform
import re
import shutil
import subprocess
import sys

sys.path.insert(0, "/usr/local/lib/juniper")

HOME = os.path.expanduser("~")
CONF_DIR = os.path.join(HOME, ".config", "juniper")
BUTTON_USER = os.path.join(CONF_DIR, "button.conf")
BUTTON_SYSTEM = "/etc/juniper/button.conf"
APPEARANCE = os.path.join(CONF_DIR, "appearance.conf")
DISPLAY_CONF = os.path.join(CONF_DIR, "display.conf")
INPUT_CONF = os.path.join(CONF_DIR, "input.conf")
WALL_DIR = "/usr/share/backgrounds/juniper"
VERSION_FILE = "/etc/juniper/version"
EDITION_FILE = "/etc/juniper/edition.conf"
ACCENTS = [("blue", "Blue", "#0067c0"), ("orange", "Orange", "#c24e00"),
           ("green", "Green", "#107c41"), ("purple", "Purple", "#7a4fb5")]
LOCK_CHOICES = [("5", "After 5 minutes"), ("10", "After 10 minutes"),
                ("15", "After 15 minutes"), ("30", "After 30 minutes"),
                ("0", "Never")]
TEXT_SIZES = [("100", "100% (normal)"), ("110", "110%"), ("125", "125%"),
              ("150", "150%"), ("175", "175%"), ("200", "200%")]
CURSOR_SIZES = [("24", "Normal"), ("32", "Large"), ("48", "Extra large"), ("64", "Huge")]
LANGUAGES = [
    ("en_US.UTF-8", "English (United States)"), ("en_GB.UTF-8", "English (United Kingdom)"),
    ("en_CA.UTF-8", "English (Canada)"), ("en_AU.UTF-8", "English (Australia)"),
    ("es_ES.UTF-8", "Espa\u00f1ol (Espa\u00f1a)"), ("es_MX.UTF-8", "Espa\u00f1ol (M\u00e9xico)"),
    ("fr_FR.UTF-8", "Fran\u00e7ais (France)"), ("fr_CA.UTF-8", "Fran\u00e7ais (Canada)"),
    ("de_DE.UTF-8", "Deutsch"), ("it_IT.UTF-8", "Italiano"),
    ("pt_BR.UTF-8", "Portugu\u00eas (Brasil)"), ("pt_PT.UTF-8", "Portugu\u00eas (Portugal)"),
    ("nl_NL.UTF-8", "Nederlands"), ("pl_PL.UTF-8", "Polski"), ("sv_SE.UTF-8", "Svenska"),
    ("nb_NO.UTF-8", "Norsk bokm\u00e5l"), ("da_DK.UTF-8", "Dansk"), ("fi_FI.UTF-8", "Suomi"),
    ("cs_CZ.UTF-8", "\u010ce\u0161tina"), ("hu_HU.UTF-8", "Magyar"), ("ro_RO.UTF-8", "Rom\u00e2n\u0103"),
    ("el_GR.UTF-8", "\u0395\u03bb\u03bb\u03b7\u03bd\u03b9\u03ba\u03ac"), ("tr_TR.UTF-8", "T\u00fcrk\u00e7e"),
    ("ru_RU.UTF-8", "\u0420\u0443\u0441\u0441\u043a\u0438\u0439"),
    ("uk_UA.UTF-8", "\u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430"),
    ("ja_JP.UTF-8", "\u65e5\u672c\u8a9e"), ("ko_KR.UTF-8", "\ud55c\uad6d\uc5b4"),
    ("zh_CN.UTF-8", "\u4e2d\u6587 (\u7b80\u4f53)"), ("zh_TW.UTF-8", "\u4e2d\u6587 (\u7e41\u9ad4)"),
    ("hi_IN.UTF-8", "\u0939\u093f\u0928\u094d\u0926\u0940"), ("ar_EG.UTF-8", "\u0627\u0644\u0639\u0631\u0628\u064a\u0629"),
]
CLOCKS = [("%-I:%M %p", "12-hour (1:30 PM)"), ("%H:%M", "24-hour (13:30)")]
DATES = [("%-m/%-d/%Y", "12/31/2026"), ("%d/%m/%Y", "31/12/2026"),
         ("%Y-%m-%d", "2026-12-31"), ("%d.%m.%Y", "31.12.2026")]
ROTATIONS = [("normal", "Landscape"), ("left", "Portrait"),
             ("inverted", "Landscape (flipped)"), ("right", "Portrait (flipped)")]
NIGHT_GAMMA = "1.0:0.82:0.64"


# ============================================================ helpers ======
def run(args, timeout=20):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def xfconf(channel, prop, value=None, typ="string"):
    """Read (value=None) or write an xfconf setting."""
    if not shutil.which("xfconf-query"):
        return None
    if value is None:
        code, out = run(["xfconf-query", "-c", channel, "-p", prop])
        return out.strip() if code == 0 else None
    subprocess.run(["xfconf-query", "-c", channel, "-p", prop, "-n",
                    "-t", typ, "-s", str(value).lower() if typ == "bool" else str(value)],
                   capture_output=True)


def read_ini(path, section):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(path)
    return dict(cp[section]) if cp.has_section(section) else {}


def write_ini(path, section, values):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(path)
    if not cp.has_section(section):
        cp.add_section(section)
    for k, v in values.items():
        cp.set(section, k, str(v))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        cp.write(f)
    os.replace(tmp, path)


def edition():
    """Juniper (PCs, blue) or Orange Juniper (Orange Pi, orange)."""
    e = {"id": "juniper", "name": "Juniper OS", "accent": "blue", "wallpaper": "juniper"}
    e.update(read_ini(EDITION_FILE, "edition"))
    return e


def is_live():
    try:
        return "boot=live" in open("/proc/cmdline").read()
    except OSError:
        return False


# ======================================================= personalization ==
def default_wall(mode):
    return f"{WALL_DIR}/{edition()['wallpaper']}-{mode}.svg"


def all_default_walls():
    return {f"{WALL_DIR}/{ed}-{m}.svg" for ed in ("juniper", "orange") for m in ("light", "dark")}


def current_mode():
    return read_ini(APPEARANCE, "appearance").get("mode", "light")


def current_accent():
    return read_ini(APPEARANCE, "appearance").get("accent", edition()["accent"])


def theme_name(mode, accent):
    name = "Juniper-Dark" if mode == "dark" else "Juniper-Light"
    return name if accent == "blue" else f"{name}-{accent.capitalize()}"


def lock_minutes():
    return read_ini(APPEARANCE, "appearance").get("lock_minutes", "10")


def apply_lock(minutes=None):
    """Lock the screen after this many idle minutes (0 = never)."""
    if minutes is None:
        minutes = lock_minutes()
    write_ini(APPEARANCE, "appearance", {"lock_minutes": minutes})
    secs = 0 if is_live() else int(minutes) * 60   # never lock while trying Juniper from USB
    if shutil.which("xset"):
        subprocess.run(["xset", "s", str(secs), str(secs)] if secs else ["xset", "s", "off"],
                       capture_output=True)


def monitor_names():
    names = set()
    code, out = run(["xrandr", "--listmonitors"])
    for line in out.splitlines()[1:] if code == 0 else []:
        names.add(line.split()[-1])
    return names


def set_wallpaper(path):
    """Set the wallpaper on every monitor xfdesktop knows about (and any
    monitor xrandr reports, so it works on the very first login too)."""
    props = []
    _c, listing = run(["xfconf-query", "-c", "xfce4-desktop", "-l"])
    for p in listing.split():
        if p.endswith("/last-image"):
            props.append(p)
    for name in monitor_names() | {"0", "screen", "default"}:
        props.append(f"/backdrop/screen0/monitor{name}/workspace0/last-image")
    for p in set(props):
        xfconf("xfce4-desktop", p, path)
        xfconf("xfce4-desktop", p.replace("last-image", "image-style"), 5, "int")
    write_ini(APPEARANCE, "appearance", {"wallpaper": path})


def apply_mode(mode, accent=None):
    accent = accent or current_accent()
    xfconf("xsettings", "/Net/ThemeName", theme_name(mode, accent))
    xfconf("xsettings", "/Net/IconThemeName", "Papirus-Dark" if mode == "dark" else "Papirus")
    xfconf("xfwm4", "/general/theme", "Juniper-Dark" if mode == "dark" else "Juniper-Light")
    # Let GTK4/libadwaita apps follow too
    if shutil.which("gsettings"):
        subprocess.run(["gsettings", "set", "org.gnome.desktop.interface",
                        "color-scheme", "prefer-dark" if mode == "dark" else "default"],
                       capture_output=True)
    wall = read_ini(APPEARANCE, "appearance").get("wallpaper", "")
    write_ini(APPEARANCE, "appearance", {"mode": mode, "accent": accent})
    if not wall or wall in all_default_walls():
        set_wallpaper(default_wall(mode))


def text_size():
    try:
        dpi = int(xfconf("xsettings", "/Xft/DPI") or 96)
    except ValueError:
        dpi = 96
    pct = round(dpi / 96 * 100) if dpi > 0 else 100
    return str(min((int(k) for k, _t in TEXT_SIZES), key=lambda k: abs(k - pct)))


def set_text_size(pct):
    xfconf("xsettings", "/Xft/DPI", round(96 * int(pct) / 100), "int")


def first_login():
    marker = os.path.join(CONF_DIR, ".first-login-done")
    if os.path.exists(marker):
        return
    apply_mode(current_mode())
    os.makedirs(CONF_DIR, exist_ok=True)
    open(marker, "w").close()


# =============================================================== display ==
def xrandr_outputs():
    """Connected screens: [{name, primary, active, x, y, w, h, rotation,
    modes: {"1920x1080": ["60.00", ...]}, mode, rate, preferred}]"""
    code, out = run(["xrandr", "--query"])
    outputs, cur = [], None
    for line in out.splitlines() if code == 0 else []:
        if not line.startswith((" ", "\t")):
            parts = line.split()
            cur = None
            if len(parts) > 1 and parts[1] == "connected":
                cur = {"name": parts[0], "primary": "primary" in parts, "active": False,
                       "x": 0, "y": 0, "w": 0, "h": 0, "rotation": "normal",
                       "modes": {}, "mode": None, "rate": None, "preferred": None}
                head = line.split("(")[0].split()
                for i, p in enumerate(head):
                    m = re.match(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", p)
                    if m:
                        cur.update(active=True, w=int(m[1]), h=int(m[2]), x=int(m[3]), y=int(m[4]))
                        if i + 1 < len(head) and head[i + 1] in ("left", "right", "inverted"):
                            cur["rotation"] = head[i + 1]
                outputs.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^\s+(\d+x\d+)(i?)\s+(.*)$", line)
        if not m or m[2]:
            continue                         # skip interlaced modes
        res = m[1]
        # "60.00*+" = current and preferred, "60.00 +" = preferred only
        for rate, star, plus in re.findall(r"(\d+\.\d+)([ *]?)([ +]?)", m[3]):
            star, plus = star == "*", plus == "+"
            cur["modes"].setdefault(res, [])
            if rate not in cur["modes"][res]:
                cur["modes"][res].append(rate)
            if star:
                cur["mode"], cur["rate"] = res, rate
            if plus and not cur["preferred"]:
                cur["preferred"] = res
    return outputs


def res_key(res):
    w, h = res.split("x")
    return int(w) * int(h), int(w)


def display_config():
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(DISPLAY_CONF)
    return cp


def xrandr_command(outputs, layout, primary, settings):
    """settings: {name: {mode, rate, rotation}}; layout: extend|duplicate|only:NAME"""
    args = ["xrandr"]
    if layout.startswith("only:"):
        keep = layout[5:]
        for o in outputs:
            s = settings.get(o["name"], {})
            if o["name"] == keep:
                mode = s.get("mode") or o["mode"] or o["preferred"]
                args += ["--output", o["name"]] + (["--mode", mode] if mode else ["--auto"])
                args += ["--rotate", s.get("rotation", "normal"), "--pos", "0x0", "--primary"]
                if s.get("rate"):
                    args += ["--rate", s["rate"]]
            else:
                args += ["--output", o["name"], "--off"]
        return args
    if layout == "duplicate":
        common = None
        for o in outputs:
            common = set(o["modes"]) if common is None else common & set(o["modes"])
        best = max(common, key=res_key) if common else None
        for o in outputs:
            mode = best or o["preferred"]
            args += ["--output", o["name"]] + (["--mode", mode] if mode else ["--auto"])
            args += ["--pos", "0x0", "--rotate", "normal"]
            if o["name"] == primary:
                args += ["--primary"]
        return args
    # extend: main screen first, the rest to its right
    order = sorted(outputs, key=lambda o: o["name"] != primary)
    x = 0
    for o in order:
        s = settings.get(o["name"], {})
        mode = s.get("mode") or o["mode"] or o["preferred"]
        if not mode:
            continue
        rot = s.get("rotation", "normal")
        args += ["--output", o["name"], "--mode", mode, "--rotate", rot, "--pos", f"{x}x0"]
        if s.get("rate"):
            args += ["--rate", s["rate"]]
        if o["name"] == primary:
            args += ["--primary"]
        w, h = (int(v) for v in mode.split("x"))
        x += h if rot in ("left", "right") else w
    return args


def save_display(layout, primary, settings, night=None):
    cp = display_config()
    for sec in [s for s in cp.sections() if s.startswith("output ")]:
        cp.remove_section(sec)
    if not cp.has_section("display"):
        cp.add_section("display")
    cp.set("display", "layout", layout)
    cp.set("display", "primary", primary or "")
    if night is not None:
        cp.set("display", "night_light", "yes" if night else "no")
    for name, s in settings.items():
        cp[f"output {name}"] = {k: v for k, v in s.items() if v}
    os.makedirs(CONF_DIR, exist_ok=True)
    with open(DISPLAY_CONF, "w") as f:
        cp.write(f)


def night_light_on():
    return display_config().get("display", "night_light", fallback="no") == "yes"


def refresh_desktop():
    """Redraw the desktop background after the screen mode changed (otherwise
    parts of it can stay black)."""
    if shutil.which("xfdesktop"):
        subprocess.Popen(["xfdesktop", "--reload"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def apply_night_light(on=None):
    if on is None:
        on = night_light_on()
    for o in xrandr_outputs():
        if o["active"]:
            subprocess.run(["xrandr", "--output", o["name"], "--gamma", NIGHT_GAMMA if on else "1:1:1"],
                           capture_output=True)


def apply_display():
    """Re-apply the saved layout (at login, or when screens change)."""
    cp = display_config()
    if cp.has_section("display") and shutil.which("xrandr"):
        outputs = xrandr_outputs()
        names = {o["name"] for o in outputs}
        layout = cp.get("display", "layout", fallback="extend")
        primary = cp.get("display", "primary", fallback="")
        if layout.startswith("only:") and layout[5:] not in names:
            layout = "extend"
        if primary not in names and outputs:
            primary = outputs[0]["name"]
        settings = {}
        for o in outputs:
            sec = f"output {o['name']}"
            if cp.has_section(sec):
                s = dict(cp[sec])
                if s.get("mode") and s["mode"] not in o["modes"]:
                    s.pop("mode")
                    s.pop("rate", None)
                settings[o["name"]] = s
        def matches():                  # already as saved? then don't touch the screens
            if layout.startswith("only:") or layout == "duplicate":
                return False
            for o in outputs:
                want = settings.get(o["name"], {})
                if not o["active"] or (want.get("mode") and want["mode"] != o["mode"]) \
                        or want.get("rotation", "normal") != o["rotation"] \
                        or (want.get("rate") and o["rate"] and abs(float(want["rate"]) - float(o["rate"])) > 0.05):
                    return False
            return any(o["primary"] and o["name"] == primary for o in outputs) or len(outputs) == 1
        if outputs and not matches():
            subprocess.run(xrandr_command(outputs, layout, primary, settings), capture_output=True)
            if subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "xfdesktop"],
                              capture_output=True).returncode == 0:
                # the desktop was already running at the old size: restart it so the
                # wallpaper covers the whole screen
                subprocess.Popen(["sh", "-c", "sleep 2; xfdesktop --quit; sleep 1; "
                                  "pgrep -u $(id -u) -x xfdesktop >/dev/null || setsid xfdesktop"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    apply_night_light()


def backlight():
    """(percent) of the laptop screen, or None if there isn't one."""
    if not shutil.which("brightnessctl") or not os.path.isdir("/sys/class/backlight") \
            or not os.listdir("/sys/class/backlight"):
        return None
    code, out = run(["brightnessctl", "-m", "-c", "backlight"])
    try:
        return int(out.strip().split(",")[3].rstrip("%")) if code == 0 else None
    except (IndexError, ValueError):
        return None


def set_backlight(pct):
    """Set the laptop screen brightness (percent). brightnessctl works once the
    udev rule has given the video group access (after a restart); otherwise
    use the power manager's helper, which polkit allows for the person at the
    screen without a password."""
    pct = max(5, min(100, int(pct)))
    if subprocess.run(["brightnessctl", "-q", "-c", "backlight", "set", f"{pct}%"],
                      capture_output=True).returncode == 0:
        return True
    helper = "/usr/sbin/xfpm-power-backlight-helper"
    if not (os.path.exists(helper) and shutil.which("pkexec")):
        return False
    try:
        code, out = run([helper, "--get-max-brightness"])
        top = int(out.strip())
    except (ValueError, TypeError):
        return False
    if code != 0 or top <= 0:
        return False
    return subprocess.run(["pkexec", helper, "--set-brightness", str(round(top * pct / 100))],
                          capture_output=True).returncode == 0


# ========================================================= mouse/touchpad ==
def apply_input():
    import juniper_input
    juniper_input.apply()


# ===================================================== language & region ==
def system_locale():
    loc = {}
    try:
        for line in open("/etc/default/locale"):
            if "=" in line:
                k, v = line.strip().split("=", 1)
                loc[k] = v.strip('"')
    except OSError:
        pass
    return loc


def timezones():
    zones = {}
    try:
        out = open("/usr/share/zoneinfo/tzdata.zi").read()
        names = re.findall(r"^Z (\S+)", out, re.M) + re.findall(r"^L \S+ (\S+)", out, re.M)
    except OSError:
        names = []
    for z in sorted(set(names)):
        if "/" in z and z.split("/")[0] in ("Africa", "America", "Antarctica", "Asia", "Atlantic",
                                            "Australia", "Europe", "Indian", "Pacific"):
            region, city = z.split("/", 1)
            zones.setdefault(region, []).append(city)
    return zones


def current_timezone():
    code, out = run(["timedatectl", "show", "-p", "Timezone", "--value"], 5)
    if code == 0 and "/" in out:
        return out.strip()
    try:
        return os.path.realpath("/etc/localtime").split("/zoneinfo/", 1)[1]
    except (IndexError, OSError):
        return "America/New_York"


def keyboard_layouts():
    layouts, section = [], None
    try:
        for line in open("/usr/share/X11/xkb/rules/evdev.lst"):
            if line.startswith("!"):
                section = line[1:].strip()
                continue
            if section == "layout" and line.strip():
                code, _, desc = line.strip().partition(" ")
                layouts.append((code, desc.strip()))
    except OSError:
        layouts = [("us", "English (US)")]
    return sorted(layouts, key=lambda t: t[1].lower())


def current_layout():
    v = xfconf("keyboard-layout", "/Default/XkbLayout")
    if v:
        return v.split(",")[0]
    code, out = run(["setxkbmap", "-query"])
    m = re.search(r"^layout:\s*(\S+)", out, re.M) if code == 0 else None
    return m[1].split(",")[0] if m else "us"


def set_layout(code):
    xfconf("keyboard-layout", "/Default/XkbDisable", False, "bool")
    xfconf("keyboard-layout", "/Default/XkbLayout", code)
    xfconf("keyboard-layout", "/Default/XkbVariant", "")
    subprocess.run(["setxkbmap", code], capture_output=True)


# ======================================================= change history ===
HISTORY = os.path.join(CONF_DIR, "settings-history.json")
RECOMMENDED_DEFAULTS = [("Choose your mode", "personalization"), ("Wi-Fi", "connections"),
                        ("Display resolution", "display"), ("Text size", "personalization"),
                        ("Power mode", "power"), ("Look for updates automatically", "updates")]


def read_history():
    import json
    try:
        return json.load(open(HISTORY))
    except (OSError, ValueError):
        return {}


def note_change(title, page_key):
    """Remember which settings get changed, for the Home page."""
    import json
    import time
    hist = read_history()
    item = hist.get(title, {"page": page_key, "count": 0, "last": 0})
    if time.time() - item["last"] > 3:          # a slider being dragged counts once
        item["count"] += 1
    item.update(page=page_key, last=time.time())
    hist[title] = item
    os.makedirs(CONF_DIR, exist_ok=True)
    with open(HISTORY + ".tmp", "w") as f:
        json.dump(hist, f)
    os.replace(HISTORY + ".tmp", HISTORY)


# ==================================================================== GUI ===
BUTTON_ACTIONS = [
    ("none", "Do nothing"), ("start-menu", "Open the Start menu"),
    ("screenshot", "Take a screenshot"), ("lock", "Lock the screen"),
    ("mute", "Mute / unmute sound"), ("show-desktop", "Show the desktop"),
    ("file-manager", "Open Files"), ("terminal", "Open Terminal"),
    ("browser", "Open the web browser"), ("power-menu", "Show the power menu"),
    ("suspend", "Sleep"), ("reboot", "Restart"), ("custom", "Run my own command…"),
]
HOLD_ACTIONS = [("shutdown", "Shut down"), ("power-menu", "Show the power menu"),
                ("reboot", "Restart"), ("none", "Do nothing")]


def run_gui(argv):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gio, GLib, Gtk, Pango
    import juniper_i18n
    juniper_i18n.install(Gtk)              # show Juniper's text in the chosen language
    import juniper_ui as ui
    import juniper_settings_index as settings_index
    import juniper_input as inp
    import juniper_power as power
    import juniper_updates as upd
    import juniper_apps as apps
    import juniper_drivers as drv
    import juniper_appupdates as appupd
    building = {"page": "home"}       # which page is being built (for history)
    app_ref = {}

    GLib.set_prgname("juniper-settings")
    GLib.set_application_name("Settings")

    def label(text, cls=None, xalign=0, wrap=False):
        lb = Gtk.Label(label=text, xalign=xalign)
        if wrap:
            lb.set_line_wrap(True)
            lb.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        if cls:
            lb.get_style_context().add_class(cls)
        return lb

    def card(title, subtitle, widget, icon=None):
        """A Windows 11-style settings row: text on the left, control right."""
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        box.get_style_context().add_class("juniper-card")
        if icon:
            img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
            box.pack_start(img, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text.set_valign(Gtk.Align.CENTER)
        text.pack_start(label(title), False, False, 0)
        if subtitle:
            sub = label(subtitle, "juniper-dim", wrap=True)
            text.pack_start(sub, False, False, 0)
            box.subtitle = sub
        box.pack_start(text, True, True, 0)
        if widget:
            widget.set_valign(Gtk.Align.CENTER)
            box.pack_end(widget, False, False, 0)
            track(widget, title, building["page"])
        return box

    def track(widget, title, page_key):
        """Changing this control counts as changing the setting `title`."""
        note = lambda *_: note_change(title, page_key)  # noqa: E731
        if isinstance(widget, (Gtk.Scale, Gtk.SpinButton)):
            widget.connect("value-changed", note)
        elif isinstance(widget, Gtk.Switch):
            widget.connect("notify::active", note)
        elif isinstance(widget, Gtk.ComboBox):
            widget.connect("changed", note)
        elif isinstance(widget, Gtk.ToggleButton):
            widget.connect("toggled", lambda b: b.get_active() and note())
        elif isinstance(widget, Gtk.Button):
            if not getattr(widget, "is_link", False):
                widget.connect("clicked", note)
        elif isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                track(child, title, page_key)

    def panel_card(child):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.get_style_context().add_class("juniper-card")
        box.pack_start(child, True, True, 0)
        return box

    def restart_now(*_):
        subprocess.Popen(["xfce4-session-logout", "--reboot"])

    def ask_restart(win, reason):
        """After an update that needs a restart: Restart now, or later."""
        dlg = Gtk.MessageDialog(transient_for=win, modal=True, message_type=Gtk.MessageType.QUESTION,
                                text="Restart to finish updating?")
        dlg.format_secondary_text(upd.restart_reason_text(reason) +
                                  " Save your work first. If you restart later, the update "
                                  "finishes the next time you turn on your device.")
        dlg.add_buttons("Restart later", Gtk.ResponseType.CANCEL, "Restart now", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        ok = dlg.get_widget_for_response(Gtk.ResponseType.OK)
        if ok is not None:
            ok.get_style_context().add_class("suggested-action")
            ok.grab_focus()
        resp = dlg.run()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK:
            restart_now()
            return True
        return False

    def heading(text):
        lb = label(text, "j-section-title")
        lb.set_margin_top(14)
        lb.set_margin_bottom(2)
        return lb

    def page(title):
        outer = Gtk.ScrolledWindow()
        outer.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        vb.set_margin_top(24)
        vb.set_margin_bottom(24)
        vb.set_margin_start(32)
        vb.set_margin_end(32)
        vb.pack_start(label(title, "juniper-page-title"), False, False, 12)
        outer.add(vb)
        return outer, vb

    def combo(options, active, on_change):
        c = Gtk.ComboBoxText()
        for key, text in options:
            c.append(key, text)
        c.set_active_id(active if active in dict(options) else options[0][0])
        c.connect("changed", lambda w: w.get_active_id() and on_change(w.get_active_id()))
        return c

    def switch(active, on_change):
        s = Gtk.Switch(active=active)
        s.connect("notify::active", lambda w, _p: on_change(w.get_active()))
        return s

    def link_button(text, cmd):
        b = Gtk.Button(label=text)
        b.is_link = True
        b.connect("clicked", lambda *_: subprocess.Popen(cmd, start_new_session=True))
        return b

    def looking_for(items):
        """'Looking for ...?' links at the bottom of a page: [(text, page key or command)]."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.set_margin_top(18)
        box.pack_start(label("Related settings", "j-section-title"), False, False, 4)
        for text, target in items:
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_halign(Gtk.Align.START)
            b.get_style_context().add_class("j-link")
            b.is_link = True
            hb = Gtk.Box(spacing=6)
            hb.pack_start(Gtk.Label(label=text), False, False, 0)
            hb.pack_start(Gtk.Label(label="\u203a"), False, False, 0)
            b.add(hb)
            if isinstance(target, str):
                b.connect("clicked", lambda *_a, t=target: app_ref["app"].show_page(t))
            else:
                b.connect("clicked", lambda *_a, t=target: subprocess.Popen(t, start_new_session=True))
            box.pack_start(b, False, False, 0)
        return box

    def open_page_button(key, text="Open"):
        b = Gtk.Button(label=text)
        b.is_link = True
        b.connect("clicked", lambda *_: app_ref["app"].show_page(key))
        return b

    def clear(box):
        for child in box.get_children():
            box.remove(child)

    def info(parent, text, secondary=None):
        dlg = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.INFO,
                                buttons=Gtk.ButtonsType.OK, text=text)
        if secondary:
            dlg.format_secondary_text(secondary)
        dlg.run()
        dlg.destroy()

    # ------------------------------------------------------- connections
    def connections_page(win):
        sw, vb = page("Connections")
        eth = ui.EthernetPanel(always=True)
        wifi = ui.WifiPanel(compact=False)
        bt = ui.BluetoothPanel(compact=False)
        vb.pack_start(panel_card(eth), False, False, 0)
        vb.pack_start(panel_card(wifi), False, False, 0)
        vb.pack_start(panel_card(bt), False, False, 0)
        vb.pack_start(heading("More options"), False, False, 0)
        vb.pack_start(card("Advanced network settings",
                           "VPNs, fixed IP addresses, proxies and work or school networks",
                           link_button("Open", ["nm-connection-editor"]), "preferences-system-network"),
                      False, False, 0)
        vb.pack_start(card("More Bluetooth options",
                           "Send files, and pair devices that ask for a PIN code",
                           link_button("Open", ["blueman-manager"]), "bluetooth"), False, False, 0)

        def refresh(*_):
            for p in (eth, wifi, bt):
                p.refresh()
            return False

        sw.connect("map", refresh)
        sw.refresh = refresh
        vb.pack_start(looking_for([("Looking for Wi-Fi or Bluetooth drivers?", "drivers"),
                                   ("Looking for a VPN or a fixed IP address?", ["nm-connection-editor"])]),
                      False, False, 0)
        return sw

    # ------------------------------------------------------------ display
    def display_page(win):
        sw, vb = page("Display")
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        vb.pack_start(content, False, False, 0)
        state = {"selected": None}

        def rebuild(*_):
            for child in content.get_children():
                content.remove(child)
            outputs = xrandr_outputs()
            if not outputs:
                content.pack_start(card("No display settings here",
                                        "Juniper couldn't read this screen's settings.", None), False, False, 0)
                content.show_all()
                return False
            names = [o["name"] for o in outputs]
            if state["selected"] not in names:
                state["selected"] = next((o["name"] for o in outputs if o["primary"]), names[0])
            primary = next((o["name"] for o in outputs if o["primary"]), names[0])
            active = [o for o in outputs if o["active"]]
            layout = "extend"                    # one screen (most PCs and laptops)
            if len(outputs) > 1:
                if len(active) == 1:
                    layout = f"only:{active[0]['name']}"
                elif all(o["x"] == 0 and o["y"] == 0 for o in active):
                    layout = "duplicate"
                else:
                    layout = "extend"
                opts = [("extend", "Extend these displays"), ("duplicate", "Duplicate these displays")]
                opts += [(f"only:{n}", f"Show only on {i + 1} ({n})") for i, n in enumerate(names)]
                content.pack_start(card("Multiple displays", "How to use more than one screen",
                                        combo(opts, layout, lambda v: apply(outputs, v, primary, {}))),
                                   False, False, 0)
                pick = combo([(n, f"{i + 1}: {n}") for i, n in enumerate(names)], state["selected"],
                             lambda v: (state.update(selected=v), GLib.idle_add(rebuild)))
                content.pack_start(card("Choose a display", "The settings below are for this screen",
                                        pick, "video-display"), False, False, 0)
            o = next(x for x in outputs if x["name"] == state["selected"])
            if len(outputs) > 1:
                main_sw = Gtk.Switch(active=o["primary"])
                main_sw.set_sensitive(not o["primary"])
                main_sw.connect("notify::active", lambda w, _p: w.get_active()
                                and apply(outputs, layout, o["name"], {}))
                content.pack_start(card("Make this my main display",
                                        "The taskbar and new windows appear here", main_sw), False, False, 0)
            content.pack_start(heading("Scale & layout"), False, False, 0)
            if o["modes"]:
                res_opts = []
                for res in sorted(o["modes"], key=lambda r: tuple(int(v) for v in r.split("x")), reverse=True):
                    nice = res.replace("x", " \u00d7 ")
                    res_opts.append((res, nice + ("  (Recommended)" if res == o["preferred"] else "")))
                cur_res = o["mode"] or o["preferred"]
                content.pack_start(card("Display resolution", "Adjust the resolution to fit your screen",
                                        combo(res_opts, cur_res,
                                              lambda v: apply(outputs, layout, primary,
                                                              {o["name"]: {"mode": v, "rotation": o["rotation"]}}))),
                                   False, False, 0)
                rates = sorted((r for r in o["modes"].get(cur_res, []) if float(r) > 1), key=float, reverse=True)
                rate_opts = [(r, f"{round(float(r))} Hz" if abs(float(r) - round(float(r))) < 0.05
                              else f"{float(r):.2f} Hz") for r in rates]
                if rate_opts:
                    content.pack_start(card("Refresh rate",
                                            "A higher rate makes moving things look smoother",
                                            combo(rate_opts, o["rate"] or rates[0],
                                                  lambda v: apply(outputs, layout, primary,
                                                                  {o["name"]: {"mode": cur_res, "rate": v,
                                                                               "rotation": o["rotation"]}}))),
                                       False, False, 0)
                content.pack_start(card("Display orientation", None,
                                        combo(ROTATIONS, o["rotation"],
                                              lambda v: apply(outputs, layout, primary,
                                                              {o["name"]: {"mode": cur_res, "rate": o["rate"],
                                                                           "rotation": v}}))),
                                   False, False, 0)
            scale = xfconf("xsettings", "/Gdk/WindowScalingFactor") or "1"
            content.pack_start(card("Scale", "Make everything bigger on very sharp (4K) screens. "
                                             "Sign out and back in to update every app.",
                                    combo([("1", "100%"), ("2", "200%")], scale,
                                          lambda v: xfconf("xsettings", "/Gdk/WindowScalingFactor", v, "int"))),
                               False, False, 0)
            content.pack_start(heading("Brightness & color"), False, False, 0)
            level = backlight()
            if level is not None:
                sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 5)
                sc.set_value(level)
                sc.set_size_request(220, -1)
                sc.set_draw_value(False)
                pending = {"id": 0}

                def bright_later(s):          # wait until the slider stops, then set it once
                    if pending["id"]:
                        GLib.source_remove(pending["id"])
                    pending["id"] = GLib.timeout_add(150, lambda: (pending.update(id=0),
                                                                   set_backlight(s.get_value()))[0] and False)

                sc.connect("value-changed", bright_later)
                content.pack_start(card("Brightness", "Adjust the brightness of the built-in screen", sc),
                                   False, False, 0)
            content.pack_start(card("Night light", "Use warmer colors to help you sleep",
                                    switch(night_light_on(), set_night)), False, False, 0)
            content.show_all()
            return False

        def set_night(on):
            cp = display_config()
            if not cp.has_section("display"):
                cp.add_section("display")
            cp.set("display", "night_light", "yes" if on else "no")
            os.makedirs(CONF_DIR, exist_ok=True)
            with open(DISPLAY_CONF, "w") as f:
                cp.write(f)
            apply_night_light(on)

        def apply(outputs, layout, primary, changes):
            old = {o["name"]: {"mode": o["mode"], "rate": o["rate"], "rotation": o["rotation"]}
                   for o in outputs if o["active"]}
            old_active = [o for o in outputs if o["active"]]
            old_layout = (f"only:{old_active[0]['name']}" if len(old_active) == 1 and len(outputs) > 1
                          else "duplicate" if len(old_active) > 1 and all(o["x"] == 0 for o in old_active)
                          else "extend")
            old_primary = next((o["name"] for o in outputs if o["primary"]), primary)
            new = {k: dict(v) for k, v in old.items()}
            for name, ch in changes.items():
                new.setdefault(name, {}).update(ch)
                if "rate" not in ch:
                    new[name].pop("rate", None)
            r = subprocess.run(xrandr_command(outputs, layout, primary, new), capture_output=True, text=True)
            if r.returncode != 0:
                # nothing changed: say why instead of asking to keep it
                subprocess.run(xrandr_command(outputs, old_layout, old_primary, old), capture_output=True)
                err = Gtk.MessageDialog(transient_for=win, modal=True, message_type=Gtk.MessageType.WARNING,
                                        buttons=Gtk.ButtonsType.CLOSE, text="Couldn't change the display")
                err.format_secondary_text("This screen didn't accept that setting. " +
                                          (r.stderr.strip().splitlines() or [""])[-1])
                err.run()
                err.destroy()
                GLib.idle_add(rebuild)
                return
            apply_night_light()
            GLib.timeout_add(300, lambda: refresh_desktop() or False)
            GLib.timeout_add(1500, lambda: refresh_desktop() or False)
            GLib.timeout_add(400, fit_window)
            GLib.timeout_add(600, lambda: confirm(outputs, (layout, primary, new),
                                                  (old_layout, old_primary, old)) or False)

        def fit_window():
            """After the screen size changed, keep Settings fully on the screen."""
            gdk_win = win.get_window()
            if gdk_win is None:
                return False
            mon = win.get_display().get_monitor_at_window(gdk_win)
            area = mon.get_workarea() if mon else None
            if area is None:
                return False
            w, h = win.get_size()
            nw, nh = min(w, area.width - 40), min(h, area.height - 40)
            if (nw, nh) != (w, h):
                win.resize(max(nw, 600), max(nh, 400))
            x, y = win.get_position()
            if x + nw > area.x + area.width or y + nh > area.y + area.height or x < area.x or y < area.y:
                win.move(area.x + max(0, (area.width - nw) // 2), area.y + max(0, (area.height - nh) // 2))
            return False

        def confirm(outputs, new, old):
            dlg = Gtk.MessageDialog(transient_for=win, modal=True, message_type=Gtk.MessageType.QUESTION,
                                    text="Keep these display settings?")
            dlg.add_buttons("Revert", Gtk.ResponseType.CANCEL, "Keep changes", Gtk.ResponseType.OK)
            keep = dlg.get_widget_for_response(Gtk.ResponseType.OK)
            keep.get_style_context().add_class("suggested-action")
            keep.grab_focus()
            dlg.set_keep_above(True)             # stays visible even if the screen changed a lot
            dlg.set_position(Gtk.WindowPosition.CENTER)
            left = {"n": 15}

            def tick():
                left["n"] -= 1
                dlg.format_secondary_text(f"Going back to the old settings in {left['n']} seconds.")
                if left["n"] <= 0:
                    dlg.response(Gtk.ResponseType.CANCEL)
                    return False
                return True

            dlg.format_secondary_text("Going back to the old settings in 15 seconds.")
            timer = GLib.timeout_add(1000, tick)
            resp = dlg.run()
            GLib.source_remove(timer) if left["n"] > 0 else None
            dlg.destroy()
            if resp == Gtk.ResponseType.OK:
                save_display(*new)
            else:
                subprocess.run(xrandr_command(outputs, *old), capture_output=True)
                apply_night_light()
                GLib.timeout_add(300, lambda: refresh_desktop() or False)
                GLib.timeout_add(1500, lambda: refresh_desktop() or False)
                GLib.timeout_add(400, fit_window)
            GLib.idle_add(rebuild)

        sw.connect("map", rebuild)
        vb.pack_start(looking_for([("Looking for text size?", "personalization"),
                                   ("Looking for when the screen turns off?", "power"),
                                   ("Looking for graphics drivers?", "drivers")]), False, False, 0)
        return sw

    # ---------------------------------------------------- personalization
    def personalization_page(win):
        sw, vb = page("Personalization")
        mode_combo = combo([("light", "Light"), ("dark", "Dark")], current_mode(), apply_mode)
        vb.pack_start(card("Choose your mode", "Change the colors of windows, menus and the taskbar",
                           mode_combo, "preferences-desktop-theme"), False, False, 0)

        # accent color: round swatches like Windows 11
        swatches = Gtk.Box(spacing=8)
        group = None
        css = Gtk.CssProvider()
        css.load_from_data("".join(
            f".swatch-{k} {{ background: {c}; min-width: 28px; min-height: 28px;"
            f" border-radius: 99px; border: 2px solid transparent; padding: 0; }}"
            f" .swatch-{k}:checked {{ border-color: @j_fg; }}"
            for k, _t, c in ACCENTS).encode())
        Gtk.StyleContext.add_provider_for_screen(win.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for key, text, _c in ACCENTS:
            rb = Gtk.RadioButton.new_from_widget(group)
            group = group or rb
            rb.set_mode(False)          # draw as a button, not a radio dot
            rb.set_tooltip_text(text)
            rb.get_style_context().add_class(f"swatch-{key}")
            rb.set_active(key == current_accent())
            rb.connect("toggled", lambda b, k=key: b.get_active() and apply_mode(current_mode(), k))
            swatches.pack_start(rb, False, False, 0)
        vb.pack_start(card("Accent color", "Used for highlights, switches and the taskbar",
                           swatches, "preferences-color"), False, False, 0)

        walls = Gtk.Box(spacing=8)
        for m in ("light", "dark"):
            b = Gtk.Button(label=m.capitalize())
            b.connect("clicked", lambda _b, m=m: set_wallpaper(default_wall(m)))
            walls.pack_start(b, False, False, 0)
        browse = Gtk.Button(label="Browse photos…")

        def pick(_b):
            dlg = Gtk.FileChooserDialog(title="Choose a wallpaper", parent=win,
                                        action=Gtk.FileChooserAction.OPEN)
            dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Choose", Gtk.ResponseType.OK)
            f = Gtk.FileFilter()
            f.set_name("Pictures")
            f.add_mime_type("image/*")
            dlg.add_filter(f)
            if dlg.run() == Gtk.ResponseType.OK:
                set_wallpaper(dlg.get_filename())
            dlg.destroy()

        browse.connect("clicked", pick)
        walls.pack_start(browse, False, False, 0)
        vb.pack_start(card("Background", "Pick a Juniper wallpaper or your own photo",
                           walls, "preferences-desktop-wallpaper"), False, False, 0)
        vb.pack_start(card("Text size", "Make text bigger or smaller everywhere",
                           combo(TEXT_SIZES, text_size(), set_text_size), "preferences-desktop-font"),
                      False, False, 0)

        centered = xfconf("xfce4-panel", "/plugins/plugin-1/expand") != "false"
        align = combo([("center", "Center"), ("left", "Left")], "center" if centered else "left",
                      lambda v: xfconf("xfce4-panel", "/plugins/plugin-1/expand", v == "center", "bool"))
        vb.pack_start(card("Taskbar alignment", "Where the Start button and apps sit on the taskbar",
                           align, "preferences-desktop"), False, False, 0)
        vb.pack_start(card("Lock screen", "Lock the screen when the device hasn't been used for a while",
                           combo(LOCK_CHOICES, lock_minutes(), apply_lock), "system-lock-screen"),
                      False, False, 0)
        vb.pack_start(looking_for([("Looking for screen resolution or scale?", "display"),
                                   ("Looking for when the screen turns off or sleeps?", "power"),
                                   ("Looking for the cursor size?", "cursor")]), False, False, 0)
        return sw

    # ----------------------------------------------------- cursor controls
    def cursor_page(win):
        sw, vb = page("Cursor controls")
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        vb.pack_start(content, False, False, 0)

        def speed(kind, value):
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -1, 1, 0.1)
            sc.set_value(float(value))
            sc.set_draw_value(False)
            sc.set_size_request(220, -1)
            sc.add_mark(0, Gtk.PositionType.BOTTOM, None)
            sc.connect("value-changed", lambda s: inp.save(kind, "speed", f"{s.get_value():.2f}"))
            return sc

        def toggle(kind, key, value):
            return switch(value == "yes", lambda on: inp.save(kind, key, "yes" if on else "no"))

        def rebuild(*_):
            clear(content)
            building["page"] = "cursor"
            m = inp.settings("mouse")
            content.pack_start(heading("Mouse"), False, False, 0)
            content.pack_start(card("Pointer speed", "How fast the pointer moves", speed("mouse", m["speed"]),
                                    "input-mouse"), False, False, 0)
            content.pack_start(card("Primary mouse button", None,
                                    combo([("no", "Left"), ("yes", "Right")], m["left_handed"],
                                          lambda v: inp.save("mouse", "left_handed", v))), False, False, 0)
            content.pack_start(card("Scroll direction", "Which way the page moves when you turn the scroll wheel",
                                    combo(inp.SCROLL_CHOICES, m["natural"],
                                          lambda v: inp.save("mouse", "natural", v))), False, False, 0)
            dct = xfconf("xsettings", "/Net/DoubleClickTime") or "400"
            content.pack_start(card("Double-click speed", "How quickly you need to click twice",
                                    combo([("250", "Fast"), ("400", "Normal"), ("600", "Slow"), ("800", "Slowest")],
                                          dct, lambda v: xfconf("xsettings", "/Net/DoubleClickTime", v, "int"))),
                               False, False, 0)
            content.pack_start(heading("Touchpad"), False, False, 0)
            if inp.has_touchpad():
                t = inp.settings("touchpad")
                content.pack_start(card("Touchpad", "Turn the touchpad on or off",
                                        toggle("touchpad", "enabled", t["enabled"]), "input-touchpad"),
                                   False, False, 0)
                content.pack_start(card("Touchpad speed", None, speed("touchpad", t["speed"])), False, False, 0)
                content.pack_start(card("Tap to click", "Tap the touchpad instead of pressing it down",
                                        toggle("touchpad", "tap", t["tap"])), False, False, 0)
                content.pack_start(card("Scroll with two fingers", "Otherwise, scroll along the right edge",
                                        toggle("touchpad", "two_finger", t["two_finger"])), False, False, 0)
                content.pack_start(card("Touchpad scroll direction", "Which way the page moves when you scroll",
                                        combo(inp.SCROLL_CHOICES, t["natural"],
                                              lambda v: inp.save("touchpad", "natural", v))), False, False, 0)
                content.pack_start(card("Turn off while typing", "Avoid moving the pointer by accident",
                                        toggle("touchpad", "dwt", t["dwt"])), False, False, 0)
            else:
                content.pack_start(card("No touchpad found",
                                        "These settings appear here on laptops with a touchpad.", None,
                                        "input-touchpad"), False, False, 0)
            content.pack_start(heading("Cursor"), False, False, 0)
            size = xfconf("xsettings", "/Gtk/CursorThemeSize") or "24"
            content.pack_start(card("Cursor size", "Changes fully after you sign out and back in",
                                    combo(CURSOR_SIZES, size,
                                          lambda v: xfconf("xsettings", "/Gtk/CursorThemeSize", v, "int"))),
                               False, False, 0)
            content.show_all()
            return False

        sw.connect("map", rebuild)
        vb.pack_start(looking_for([("Looking for the keyboard layout?", "language"),
                                   ("Looking for text size?", "personalization")]), False, False, 0)
        return sw

    # ------------------------------------------------------------------ home
    def home_page(win):
        import time
        sw, vb = page("Home")
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        vb.pack_start(content, False, False, 0)

        def ago(ts):
            secs = time.time() - ts
            if secs < 90:
                return "just now"
            if secs < 3600:
                return f"{int(secs // 60)} minutes ago"
            if secs < 86400:
                h = int(secs // 3600)
                return "1 hour ago" if h == 1 else f"{h} hours ago"
            d = int(secs // 86400)
            return "yesterday" if d == 1 else f"{d} days ago"

        def page_name(key):
            return next((t for k, t, _i, _b in pages if k == key), key.capitalize())

        def page_icon(key):
            return next((i for k, _t, i, _b in pages if k == key), "preferences-system")

        def rebuild(*_):
            clear(content)
            # this device
            top = Gtk.Box(spacing=16)
            top.get_style_context().add_class("juniper-card")
            img = Gtk.Image.new_from_icon_name("computer", Gtk.IconSize.DIALOG)
            img.set_pixel_size(56)
            top.pack_start(img, False, False, 0)
            tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tb.set_valign(Gtk.Align.CENTER)
            name = label(platform.node())
            name.get_style_context().add_class("j-section-title")
            tb.pack_start(name, False, False, 0)
            try:
                version = open(VERSION_FILE).read().strip()
            except OSError:
                version = ""
            tb.pack_start(label(f"{edition()['name']} {version}", "juniper-dim"), False, False, 0)
            top.pack_start(tb, True, True, 0)
            b = power.battery()
            if b:
                bl = label(f"{b['percent']}%  \u00b7  {power.battery_text(b)}", "juniper-dim")
                bl.set_valign(Gtk.Align.CENTER)
                top.pack_end(bl, False, False, 0)
            content.pack_start(top, False, False, 0)

            hist = read_history()
            items = sorted(hist.items(), key=lambda kv: -kv[1]["last"])
            valid = {k for k, _t, _i, _b in pages}
            items = [(t, h) for t, h in items if h.get("page") in valid]
            content.pack_start(heading("Recently changed"), False, False, 0)
            if items:
                t, h = items[0]
                content.pack_start(card(t, f"{page_name(h['page'])} \u00b7 changed {ago(h['last'])}",
                                        open_page_button(h["page"]), page_icon(h["page"])), False, False, 0)
            else:
                content.pack_start(card("Nothing yet", "The last setting you change will show up here.",
                                        None, "document-open-recent"), False, False, 0)

            content.pack_start(heading("Recommended settings"), False, False, 0)
            recent = items[0][0] if items else None
            picks = [(t, h["page"], h["count"]) for t, h in sorted(hist.items(), key=lambda kv: -kv[1]["count"])
                     if t != recent and h.get("page") in valid]
            chosen = [(t, pg, f"You change this often ({c} times)") for t, pg, c in picks if c >= 2][:2]
            for t, pg in RECOMMENDED_DEFAULTS:
                if len(chosen) >= 2:
                    break
                if t != recent and t not in [c[0] for c in chosen] and pg in valid:
                    chosen.append((t, pg, f"Popular in {page_name(pg)}"))
            for t, pg, why in chosen:
                content.pack_start(card(t, why, open_page_button(pg), page_icon(pg)), False, False, 0)

            content.pack_start(heading("At a glance"), False, False, 0)
            st = upd.read_status()
            if st["juniper"]:
                utext = f"Juniper {st['juniper']} is available"
            elif st["apt"]:
                utext = f"{st['apt']} updates are ready to install"
            elif st["checked"]:
                utext = "You're up to date"
            else:
                utext = None
            content.pack_start(card("Updates", f"{utext} \u00b7 last checked: {upd.describe_time(st['checked'])}"
                                    if utext else "Juniper hasn't looked for updates yet",
                                    open_page_button("updates"), "system-software-update"), False, False, 0)
            content.show_all()
            return False

        sw.connect("map", rebuild)
        return sw

    # ------------------------------------------------------ power & battery
    def power_page(win):
        sw, vb = page("Power & battery")
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        vb.pack_start(content, False, False, 0)
        timer = {"id": None}

        def battery_card(b):
            box = Gtk.Box(spacing=16)
            timer["card"] = box
            box.get_style_context().add_class("juniper-card")
            lvl = min(100, (b["percent"] + 5) // 10 * 10)
            icon = f"battery-level-{lvl}{'-charging' if b['charging'] else ''}-symbolic"
            img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DIALOG)
            img.set_pixel_size(48)
            box.pack_start(img, False, False, 0)
            tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            pct = label(f"{b['percent']}%")
            pct.get_style_context().add_class("juniper-page-title")
            tb.pack_start(pct, False, False, 0)
            tb.pack_start(label(power.battery_text(b), "juniper-dim"), False, False, 0)
            box.pack_start(tb, True, True, 0)
            return box

        def rebuild(*_):
            clear(content)
            building["page"] = "power"
            b = power.battery()
            if b:
                content.pack_start(battery_card(b), False, False, 0)
            content.pack_start(heading("Power"), False, False, 0)
            if power.has_power_modes():
                content.pack_start(card("Power mode", "Balance speed and energy use",
                                        combo(power.available_modes(), power.power_mode(), power.set_power_mode),
                                        "power-profile-balanced-symbolic"), False, False, 0)
            content.pack_start(card("Energy saver", "Use less power by dimming the screen and slowing things "
                                                    "down a little" + (" so the battery lasts longer" if b else ""),
                                    switch(power.saver_on(), power.set_saver), "battery-good-symbolic"),
                               False, False, 0)
            if b:
                content.pack_start(card("Turn energy saver on automatically", None,
                                        combo(power.SAVER_CHOICES, power.read_conf().get("saver_auto", "20"),
                                              lambda v: power.write_conf(saver_auto=v))), False, False, 0)

            content.pack_start(heading("Screen and sleep"), False, False, 0)
            sources = [("ac", "when plugged in" if b else "")] + ([("battery", "on battery power")] if b else [])
            for src, words in sources:
                on_ac = src == "ac"
                suffix = f" ({words})" if words else ""
                off = power.xfpm_get(f"dpms-on-{src}-off", 10 if on_ac else 5)
                content.pack_start(card("Turn off my screen after" + suffix, None,
                                        combo(power.TIMES, off, lambda v, a=on_ac: power.set_screen_off(v, a)),
                                        "video-display"), False, False, 0)
                sleep = power.xfpm_get(f"inactivity-on-{src}", 30 if on_ac else 15)
                content.pack_start(card("Put my device to sleep after" + suffix, None,
                                        combo(power.TIMES, sleep, lambda v, a=on_ac: power.set_sleep_after(v, a)),
                                        "weather-clear-night-symbolic"), False, False, 0)
            if power.can_hibernate():
                mode = power.xfpm_get("inactivity-sleep-mode-on-ac", power.DO_SUSPEND)
                content.pack_start(card("When it's time to sleep",
                                        "Hibernate saves everything to the disk and turns the device off "
                                        "completely. It uses no power but takes longer to start.",
                                        combo([("1", "Sleep"), ("2", "Hibernate")], mode,
                                              lambda v: (power.set_sleep_mode(v, True),
                                                         power.set_sleep_mode(v, False)))), False, False, 0)
            else:
                content.pack_start(card("Hibernate", "Not available on this device. It needs swap space at "
                                                     "least as big as the memory.", None), False, False, 0)

            content.pack_start(heading("Buttons" + (" and lid" if power.has_lid() else "")), False, False, 0)
            choices = [("3", "Ask me what to do"), ("1", "Sleep")]
            if power.can_hibernate():
                choices.append(("2", "Hibernate"))
            choices += [("4", "Shut down"), ("0", "Do nothing")]
            content.pack_start(card("When I press the power button", None,
                                    combo(choices, power.xfpm_get("power-button-action", 3),
                                          lambda v: power.xfpm_set("power-button-action", v)),
                                    "system-shutdown-symbolic"), False, False, 0)
            if power.has_lid():
                lid = [("1", "Sleep")] + ([("2", "Hibernate")] if power.can_hibernate() else []) + [
                    ("3", "Lock the screen"), ("0", "Turn off the screen"), ("6", "Shut down"), ("4", "Do nothing")]
                for src, words in sources:
                    suffix = f" ({words})" if words else ""
                    content.pack_start(card("When I close the lid" + suffix, None,
                                            combo(lid, power.xfpm_get(f"lid-action-on-{src}", 1),
                                                  lambda v, s=src: power.xfpm_set(f"lid-action-on-{s}", v))),
                                       False, False, 0)
            content.show_all()
            return False

        def tick():
            b = power.battery()
            if sw.get_mapped() and b and timer.get("card") is not None:
                old = timer["card"]
                parent = old.get_parent()
                pos = parent.get_children().index(old)
                parent.remove(old)
                new = battery_card(b)
                parent.pack_start(new, False, False, 0)
                parent.reorder_child(new, pos)
                new.show_all()
            return sw.get_mapped()

        def on_map(*_):
            rebuild()
            if power.battery():
                timer["id"] = GLib.timeout_add_seconds(30, tick)

        sw.connect("map", on_map)
        vb.pack_start(looking_for([("Looking for brightness or night light?", "display"),
                                   ("Looking for the lock screen?", "personalization")]), False, False, 0)
        return sw

    # ------------------------------------------------------------------ apps
    def apps_page(win):
        sw, vb = page("Apps")
        tabs = Gtk.Stack()
        tabs.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        tabs.set_homogeneous(False)
        switcher = Gtk.StackSwitcher(stack=tabs)
        switcher.get_style_context().add_class("js-tabs")
        switcher.set_halign(Gtk.Align.START)
        switcher.set_margin_bottom(8)
        vb.pack_start(switcher, False, False, 0)
        vb.pack_start(tabs, False, False, 0)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        tabs.add_titled(content, "apps", "Apps")
        tabs.add_titled(app_updates_tab(win), "app-updates", "Updates")
        app_ref["apps_tabs"] = tabs
        status = label("", "juniper-dim", wrap=True)
        status.set_no_show_all(True)

        def rebuild(*_):
            clear(content)
            building["page"] = "apps"
            content.pack_start(heading("Windows programs"), False, False, 0)
            if not apps.wine_supported():
                content.pack_start(card("Windows program support",
                                        "Windows programs (.exe) only work on 64-bit PCs.", None,
                                        "application-x-executable"), False, False, 0)
            elif apps.wine_installed():
                rm = Gtk.Button(label="Remove")
                rm.connect("clicked", remove_wine)
                content.pack_start(card("Windows program support",
                                        "Added. Double-click any .exe or .msi file to open it.", rm,
                                        "application-x-executable"), False, False, 0)
            else:
                add = Gtk.Button(label="Add")
                add.get_style_context().add_class("suggested-action")
                add.connect("clicked", add_wine)
                content.pack_start(card("Windows program support",
                                        f"Open .exe and .msi files. Downloads {apps.WINE_DOWNLOAD} "
                                        f"and uses {apps.WINE_SPACE} of space.", add,
                                        "application-x-executable"), False, False, 0)
            content.pack_start(status, False, False, 0)
            content.pack_start(heading("Apps"), False, False, 0)
            content.pack_start(card("Recommended apps", "Steam, Chromium, Heroic, VLC, LibreOffice and more",
                                    link_button("Browse", ["juniper-extra-apps"]), "system-software-install"),
                               False, False, 0)
            content.pack_start(card("Default apps", "Choose which apps open your files, links and email",
                                    link_button("Open", ["xfce4-mime-settings"]),
                                    "preferences-desktop-default-applications"), False, False, 0)
            content.pack_start(card("Startup apps", "Apps that start by themselves when you sign in",
                                    link_button("Open", ["xfce4-session-settings"]), "system-run"),
                               False, False, 0)
            content.pack_start(looking_for([("Looking for app updates?", "app-updates"),
                                            ("Looking for more apps to install?", ["juniper-extra-apps"])]),
                               False, False, 0)
            content.show_all()
            return False

        def add_wine(_b):
            pid = subprocess.Popen(["juniper-windows-support", "--install"]).pid
            GLib.child_watch_add(GLib.PRIORITY_DEFAULT, pid, lambda *_: rebuild())

        def remove_wine(btn):
            btn.set_sensitive(False)
            status.set_text("Removing Windows program support…")
            status.show()

            def done(code):
                status.set_text("Removed." if code == 0 else apps.permission_problem(code)
                                or "Couldn't remove it. Please try again.")
                rebuild()

            ui.background(lambda: apps.run_admin(["wine-remove"], lambda *_: None), done)

        sw.connect("map", rebuild)
        return sw

    # ----------------------------------------------------------- app updates
    def app_updates_tab(win):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        top = Gtk.Box(spacing=12)
        top.get_style_context().add_class("juniper-card")
        top.pack_start(Gtk.Image.new_from_icon_name("system-software-update", Gtk.IconSize.DIALOG),
                       False, False, 0)
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tb.set_valign(Gtk.Align.CENTER)
        ttitle = label("App updates", wrap=True)
        ttitle.get_style_context().add_class("j-section-title")
        tstatus = label("", "juniper-dim", wrap=True)
        tb.pack_start(ttitle, False, False, 0)
        tb.pack_start(tstatus, False, False, 0)
        top.pack_start(tb, True, True, 0)
        update_all = Gtk.Button(label="Update all")
        update_all.get_style_context().add_class("suggested-action")
        update_all.set_no_show_all(True)
        check_all = Gtk.Button(label="Check all apps")
        for b in (update_all, check_all):
            b.set_valign(Gtk.Align.CENTER)
            top.pack_end(b, False, False, 0)
        box.pack_start(top, False, False, 0)
        bar = Gtk.ProgressBar()
        bar.set_no_show_all(True)
        box.pack_start(bar, False, False, 0)
        avail_head = heading("Updates available")
        avail_head.set_no_show_all(True)
        box.pack_start(avail_head, False, False, 0)
        avail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(avail, False, False, 0)
        box.pack_start(heading("Installed apps"), False, False, 0)
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(listing, False, False, 0)
        st = {"apps": [], "busy": False, "loaded": False}

        def last_checked():
            u = upd.read_status()
            text = f"Last checked: {upd.describe_time(u['checked'])}"
            return f"{u['error']}\n{text}" if u["error"] else text

        def set_busy(on, text=""):
            st["busy"] = on
            for b in [check_all, update_all] + [b for c in avail.get_children() + listing.get_children()
                                                for b in getattr(c, "buttons", [])]:
                b.set_sensitive(not on)
            if on:
                ttitle.set_text(text)
                bar.set_fraction(0)
                bar.show()
                st["pulse"] = True
                GLib.timeout_add(150, lambda: st["busy"] and st.get("pulse") and (bar.pulse() or True))
            else:
                bar.hide()

        def progress(fraction, text):
            def update():
                if fraction is not None:
                    st["pulse"] = False
                    bar.set_fraction(min(1.0, max(0.02, fraction)))
                if text:
                    tstatus.set_text(text)
            GLib.idle_add(update)

        def describe(a):
            if a["kind"] == "juniper":
                return ("Juniper " + a["new"] + " is available" if a["new"]
                        else f"Part of Juniper {a['installed']}, updated with Juniper")
            where = " \u00b7 from Flathub" if a["kind"] == "flatpak" else ""
            if a["new"]:
                old = a["installed"] or "?"
                return f"Update available: {old} \u2192 {a['new']}{where}"
            return (f"Version {a['installed']}" if a["installed"] else "Installed") + f" \u00b7 up to date{where}"

        def row(a):
            c = Gtk.Box(spacing=14)
            c.get_style_context().add_class("juniper-card")
            img = Gtk.Image.new_from_gicon(a["icon"], Gtk.IconSize.LARGE_TOOLBAR) if a["icon"] else \
                Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.LARGE_TOOLBAR)
            img.set_pixel_size(28)
            c.pack_start(img, False, False, 0)
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            t.set_valign(Gtk.Align.CENTER)
            t.pack_start(label(a["name"]), False, False, 0)
            t.pack_start(label(describe(a), "juniper-dim", wrap=True), False, False, 0)
            c.pack_start(t, True, True, 0)
            if a["new"]:
                b = Gtk.Button(label="Update")
                b.get_style_context().add_class("suggested-action")
                b.connect("clicked", lambda *_: update_apps([a]))
            else:
                b = Gtk.Button(label="Check for update")
                b.connect("clicked", lambda *_: check())
            b.set_valign(Gtk.Align.CENTER)
            c.pack_end(b, False, False, 0)
            c.buttons = [b]
            return c

        def show(apps_):
            st["apps"] = apps_ if isinstance(apps_, list) else []
            clear(avail)
            clear(listing)
            waiting = [a for a in st["apps"] if a["new"]]
            for a in waiting:
                avail.pack_start(row(a), False, False, 0)
            avail_head.set_visible(bool(waiting))
            for a in st["apps"]:
                listing.pack_start(row(a), False, False, 0)
            if not st["busy"]:
                n = len([a for a in waiting if a["kind"] != "juniper"])
                jun = next((a["new"] for a in waiting if a["kind"] == "juniper"), None)
                ttitle.set_text(f"{n} app updates are available" if n > 1 else
                                "1 app update is available" if n == 1 else
                                f"Juniper {jun} is available" if jun else "Your apps are up to date")
                tstatus.set_text(last_checked())
            update_all.set_visible(any(a["kind"] in ("apt", "flatpak") for a in waiting))
            avail.show_all()
            listing.show_all()
            return False

        def load():
            spin = Gtk.Spinner()
            spin.start()
            spin.set_halign(Gtk.Align.START)
            clear(listing)
            listing.pack_start(spin, False, False, 6)
            listing.show_all()
            ui.background(lambda: appupd.status(appupd.installed_apps(), upd.read_status()["juniper"]), show)

        def check(*_):
            if not shutil.which("pkexec"):
                tstatus.set_text(apps.permission_problem(apps.NO_PKEXEC))
                return
            set_busy(True, "Checking every app for updates…")
            tstatus.set_text("This can take a minute.")

            def done(code):
                set_busy(False)
                if code != 0:
                    tstatus.set_text(apps.permission_problem(code) or "The check stopped unexpectedly.")
                load()

            ui.background(lambda: run(["pkexec", "/usr/local/bin/juniper-update-check"], 600)[0], done)

        def update_apps(chosen):
            if any(a["kind"] == "juniper" for a in chosen) and len(chosen) == 1:
                app_ref["app"].show_page("updates")      # Juniper itself: Updates & drivers
                return
            args = ["upgrade-apps"]
            for a in chosen:
                if a["kind"] == "flatpak":
                    args += ["--flatpak", a["package"]]
                elif a["kind"] == "apt":
                    args.append(a["package"])
            if len(args) == 1:
                return
            names = chosen[0]["name"] if len(chosen) == 1 else f"{len(chosen)} apps"
            set_busy(True, f"Updating {names}…")
            info = {}

            def done(code):
                set_busy(False)
                if code != 0:
                    tstatus.set_text(apps.permission_problem(code) or
                                     "Some apps couldn't be updated. Check your internet connection.")
                load()
                if code == 0 and info.get("restart"):
                    ask_restart(win, info["restart"])

            ui.background(lambda: apps.run_admin(args, progress, info=info), done)

        check_all.connect("clicked", check)
        update_all.connect("clicked", lambda *_: update_apps(
            [a for a in st["apps"] if a["new"] and a["kind"] in ("apt", "flatpak")]))

        def on_map(*_):
            if not st["loaded"]:
                st["loaded"] = True
                tstatus.set_text(last_checked())
                load()

        box.connect("map", on_map)
        box.pack_start(looking_for([("Looking for Juniper and system updates?", "updates"),
                                    ("Looking for driver updates?", "drivers"),
                                    ("Looking for more apps to install?", ["juniper-extra-apps"])]),
                       False, False, 0)
        return box

    # --------------------------------------------------------------- drivers
    def drivers_tab(win):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        intro = label("Drivers let Juniper use your hardware. Most come built in; here you can "
                      "get the newest drivers and firmware for each device, or pick a different "
                      "driver yourself.", "juniper-dim", wrap=True)
        box.pack_start(intro, False, False, 0)
        top = Gtk.Box(spacing=12)
        top.get_style_context().add_class("juniper-card")
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tb.set_valign(Gtk.Align.CENTER)
        ttitle = label("Find the best drivers for everything", wrap=True)
        ttitle.get_style_context().add_class("j-section-title")
        tstatus = label("Juniper looks online (in Debian) for the newest drivers and firmware "
                        "for all of your hardware.", "juniper-dim", wrap=True)
        tb.pack_start(ttitle, False, False, 0)
        tb.pack_start(tstatus, False, False, 0)
        top.pack_start(Gtk.Image.new_from_icon_name("system-search", Gtk.IconSize.DIALOG), False, False, 0)
        top.pack_start(tb, True, True, 0)
        all_btn = Gtk.Button(label="Check all")
        all_btn.get_style_context().add_class("suggested-action")
        all_btn.set_valign(Gtk.Align.CENTER)
        restart = Gtk.Button(label="Restart now")
        restart.set_valign(Gtk.Align.CENTER)
        restart.set_no_show_all(True)
        restart.connect("clicked", restart_now)
        top.connect("map", lambda *_: restart.set_visible(bool(upd.restart_needed())))
        top_btns = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        top_btns.set_valign(Gtk.Align.CENTER)
        top_btns.pack_start(all_btn, False, False, 0)
        top_btns.pack_start(restart, False, False, 0)
        top.pack_end(top_btns, False, False, 0)
        box.pack_start(top, False, False, 0)
        bar = Gtk.ProgressBar()
        bar.set_no_show_all(True)
        box.pack_start(bar, False, False, 0)
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(listing, False, False, 0)
        st = {"devices": [], "busy": False, "loaded": False}

        def set_busy(on, text=""):
            st["busy"] = on
            all_btn.set_sensitive(not on)
            for b in listing_buttons():
                b.set_sensitive(not on)
            if on:
                ttitle.set_text(text)
                tstatus.set_text("This can take a few minutes. You can keep using your device.")
                bar.set_fraction(0)
                bar.show()
                st["pulse"] = True
                GLib.timeout_add(150, lambda: st["busy"] and st.get("pulse") and (bar.pulse() or True))
            else:
                bar.hide()

        def listing_buttons():
            out = []
            for card_ in listing.get_children():
                for w in getattr(card_, "buttons", []):
                    out.append(w)
            return out

        def progress(fraction, text):
            def update():
                if fraction is not None:
                    st["pulse"] = False
                    bar.set_fraction(min(1.0, max(0.02, fraction)))
                if text:
                    tstatus.set_text(text)
            GLib.idle_add(update)

        def install(args, what):
            info = {}
            set_busy(True, f"Looking for the best drivers for {what}…")

            def done(code):
                set_busy(False)
                if code == 0 and info.get("result") == "changed":
                    ttitle.set_text("Drivers updated")
                    if info.get("restart"):
                        tstatus.set_text(f"New drivers or firmware for {what} are installed. Restart your "
                                         "device to start using them.")
                        restart.show()
                    else:
                        tstatus.set_text(f"New drivers or firmware for {what} are installed and ready.")
                elif code == 0:
                    ttitle.set_text("Your drivers are up to date")
                    tstatus.set_text(f"{what[0].upper() + what[1:]} already has the best drivers Juniper "
                                     "could find.")
                else:
                    ttitle.set_text("Couldn't update drivers")
                    tstatus.set_text(apps.permission_problem(code) or
                                     "Check that you're connected to the internet, then try again.")
                refresh()
                if code == 0 and info.get("restart"):
                    ask_restart(win, info["restart"])

            ui.background(lambda: apps.run_admin(args, progress, info=info), done)

        def friendly(d):
            return {"wifi": "your Wi-Fi card", "ethernet": "your Ethernet adapter",
                    "bluetooth": "your Bluetooth adapter", "graphics": "your graphics card",
                    "sound": "your sound card"}.get(d["category"], "this device")

        def auto_one(d):
            install(["drivers"] + d["packages"], friendly(d))

        def auto_all(*_):
            pkgs = []
            for d in st["devices"]:
                pkgs += [p for p in d["packages"] if p not in pkgs]
            if not pkgs:
                pkgs = list(drv.KERNEL)
            install(["drivers"] + pkgs, "all of your hardware")

        all_btn.connect("clicked", auto_all)

        def manual(d):
            dlg = Gtk.Dialog(title=f"Choose a driver: {d['name']}", transient_for=win, modal=True)
            dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Install", Gtk.ResponseType.OK)
            dlg.set_default_size(520, -1)
            area = dlg.get_content_area()
            area.set_spacing(10)
            area.set_border_width(18)
            ok, text = drv.status(d)
            area.add(label(f"Right now: {text}", "juniper-dim", wrap=True))
            group = None
            radios = []
            for cid, text_, pkgs, nonfree in d["choices"]:
                rb = Gtk.RadioButton.new_with_label_from_widget(group, text_)
                rb.get_child().set_line_wrap(True)
                group = group or rb
                radios.append((rb, ["drivers"] + (["--nonfree"] if nonfree else []) + pkgs))
                area.add(rb)
            fw = Gtk.RadioButton.new_with_label_from_widget(
                group, "Reinstall the standard driver's firmware and updates from Debian")
            group = group or fw
            radios.append((fw, ["drivers"] + d["packages"]))
            area.add(fw)
            file_rb = Gtk.RadioButton.new_with_label_from_widget(
                group, "Install a driver file I downloaded (a .deb package from the device's maker)")
            area.add(file_rb)
            if not d["choices"]:
                area.add(label("Debian doesn't offer other drivers for this device.", "juniper-dim", wrap=True))
            dlg.show_all()
            resp = dlg.run()
            chosen = next((a for rb, a in radios if rb.get_active()), None) if not file_rb.get_active() else None
            want_file = file_rb.get_active()
            dlg.destroy()
            if resp != Gtk.ResponseType.OK:
                return
            if want_file:
                fc = Gtk.FileChooserDialog(title="Choose a driver package (.deb)", parent=win,
                                           action=Gtk.FileChooserAction.OPEN)
                fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Install", Gtk.ResponseType.OK)
                flt = Gtk.FileFilter()
                flt.set_name("Driver packages (.deb)")
                flt.add_pattern("*.deb")
                fc.add_filter(flt)
                fc.set_current_folder(os.path.expanduser("~/Downloads"))
                if fc.run() == Gtk.ResponseType.OK and fc.get_filename():
                    path = fc.get_filename()
                    fc.destroy()
                    install(["install-deb", path], friendly(d))
                else:
                    fc.destroy()
            elif chosen:
                install(chosen, friendly(d))

        def device_card(d):
            ok, text = drv.status(d)
            c = Gtk.Box(spacing=14)
            c.get_style_context().add_class("juniper-card")
            icon = next((i for k, _t, i in drv.CATEGORIES if k == d["category"]), "computer")
            c.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR), False, False, 0)
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            t.set_valign(Gtk.Align.CENTER)
            name = label(d["name"], wrap=True)
            t.pack_start(name, False, False, 0)
            sub = label(text, "j-error" if not ok else "juniper-dim", wrap=True)
            t.pack_start(sub, False, False, 0)
            c.pack_start(t, True, True, 0)
            b1 = Gtk.Button(label="Find best driver")
            b1.connect("clicked", lambda *_: auto_one(d))
            b2 = Gtk.Button(label="Update manually")
            b2.connect("clicked", lambda *_: manual(d))
            bb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)   # stacked, so long words fit
            bb.set_valign(Gtk.Align.CENTER)
            for b in (b1, b2):
                bb.pack_start(b, False, False, 0)
            c.pack_end(bb, False, False, 0)
            c.buttons = [b1, b2]
            return c

        def show_devices(devs):
            st["devices"] = devs if isinstance(devs, list) else []
            clear(listing)
            for key, title_, icon in drv.CATEGORIES:
                these = [d for d in st["devices"] if d["category"] == key]
                listing.pack_start(heading(title_), False, False, 0)
                if these:
                    for d in these:
                        listing.pack_start(device_card(d), False, False, 0)
                else:
                    none = card(f"No {title_} hardware found", "If you add some later, it shows up here.",
                                None, icon)
                    listing.pack_start(none, False, False, 0)
            listing.show_all()
            return False

        def refresh(*_):
            clear(listing)
            spin = Gtk.Spinner()
            spin.start()
            spin.set_halign(Gtk.Align.START)
            listing.pack_start(spin, False, False, 6)
            listing.show_all()
            ui.background(drv.devices, show_devices)

        def on_map(*_):
            if not st["loaded"]:
                st["loaded"] = True
                refresh()

        box.connect("map", on_map)
        box.pack_start(looking_for([("Looking for Juniper and system updates?", "updates"),
                                    ("Looking for app updates?", "app-updates"),
                                    ("Looking for Wi-Fi and Bluetooth settings?", "connections")]),
                       False, False, 0)
        return box

    # --------------------------------------------------------------- updates
    def updates_page(win):
        sw, vb = page("Updates & drivers")
        state = {"busy": False}
        tabs = Gtk.Stack()
        tabs.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        tabs.set_homogeneous(False)
        switcher = Gtk.StackSwitcher(stack=tabs)
        switcher.get_style_context().add_class("js-tabs")
        switcher.set_halign(Gtk.Align.START)
        switcher.set_margin_bottom(8)
        vb.pack_start(switcher, False, False, 0)
        vb.pack_start(tabs, False, False, 0)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        tabs.add_titled(content, "updates", "Updates")
        tabs.add_titled(drivers_tab(win), "drivers", "Drivers")
        app_ref["update_tabs"] = tabs

        top = Gtk.Box(spacing=16)
        top.get_style_context().add_class("juniper-card")
        icon = Gtk.Image.new_from_icon_name("system-software-update", Gtk.IconSize.DIALOG)
        icon.set_pixel_size(48)
        top.pack_start(icon, False, False, 0)
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tb.set_valign(Gtk.Align.CENTER)
        title = label("")
        title.get_style_context().add_class("j-section-title")
        sub = label("", "juniper-dim", wrap=True)
        tb.pack_start(title, False, False, 0)
        tb.pack_start(sub, False, False, 0)
        top.pack_start(tb, True, True, 0)
        buttons = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)   # stacked, so long words fit
        buttons.set_valign(Gtk.Align.CENTER)
        buttons.set_valign(Gtk.Align.CENTER)
        check_btn = Gtk.Button(label="Check for updates")
        install_btn = Gtk.Button(label="Install updates")
        install_btn.get_style_context().add_class("suggested-action")
        juniper_btn = Gtk.Button(label="Get it")
        juniper_btn.get_style_context().add_class("suggested-action")
        restart_btn = Gtk.Button(label="Restart now")
        restart_btn.get_style_context().add_class("suggested-action")
        for w in (check_btn, install_btn, juniper_btn, restart_btn):
            w.set_no_show_all(True)
            buttons.pack_start(w, False, False, 0)
        top.pack_end(buttons, False, False, 0)
        bar = Gtk.ProgressBar()
        bar.set_no_show_all(True)
        progress_text = label("", "juniper-dim")
        progress_text.set_no_show_all(True)
        progress_text.set_ellipsize(Pango.EllipsizeMode.END)

        def show_status():
            st = upd.read_status()
            if state["busy"]:
                return
            check_btn.show()
            install_btn.set_visible(st["apt"] > 0)
            install_btn.set_label(f"Install {st['apt']} updates" if st["apt"] > 1 else "Install update")
            juniper_btn.set_visible(bool(st["juniper"]))
            juniper_btn.set_label(f"Get Juniper {st['juniper']}" if st["juniper"] else "Get it")
            if st["juniper"]:
                title.set_text(f"Juniper {st['juniper']} is available")
                icon.set_from_icon_name("software-update-available", Gtk.IconSize.DIALOG)
            elif st["apt"]:
                title.set_text(f"{st['apt']} updates are available" if st["apt"] > 1 else "1 update is available")
                icon.set_from_icon_name("software-update-available", Gtk.IconSize.DIALOG)
            elif st["error"]:
                title.set_text("Couldn't check for updates")
                icon.set_from_icon_name("dialog-warning", Gtk.IconSize.DIALOG)
            elif st["checked"]:
                title.set_text("You're up to date")
                icon.set_from_icon_name("system-software-update", Gtk.IconSize.DIALOG)
            else:
                title.set_text("Juniper hasn't looked for updates yet")
            text = f"Last checked: {upd.describe_time(st['checked'])}"
            pending = upd.restart_needed()          # "Restart later" was chosen
            restart_btn.set_visible(bool(pending))
            if pending:
                title.set_text("Restart to finish updating")
                icon.set_from_icon_name("system-reboot", Gtk.IconSize.DIALOG)
                text = upd.restart_reason_text(pending)
                install_btn.hide()
                juniper_btn.hide()
            elif st["error"]:
                text = f"{st['error']}\n{text}"
            if state.get("note"):
                text = f"{state.pop('note')}\n{text}"
            sub.set_text(text)
            jlabel.set_text(st["juniper_error"])
            jlabel.set_visible(bool(st["juniper_error"]))
            details.set_visible(bool(st["error"] or st["juniper_error"])
                                and os.path.exists("/var/log/juniper-update.log"))

        def busy(on, text=""):
            state["busy"] = on
            for w in (check_btn, install_btn, juniper_btn):
                w.set_sensitive(not on)
            if on:
                title.set_text(text)
                bar.show()
                progress_text.show()
                progress_text.set_text("")
                bar.set_fraction(0)
                state["pulse"] = GLib.timeout_add(150, lambda: state["busy"] and bar.get_fraction() == 0
                                                  and (bar.pulse() or True))
            else:
                bar.hide()
                progress_text.hide()

        def progress(fraction, text):
            def ui_update():
                if fraction is not None:
                    bar.set_fraction(min(1.0, max(0.01, fraction)))
                if text:
                    progress_text.set_text(text)
            GLib.idle_add(ui_update)

        def check(*_):
            if not shutil.which("pkexec"):
                state["note"] = apps.permission_problem(apps.NO_PKEXEC)
                show_status()
                return
            busy(True, "Checking for updates…")

            def done(code):
                busy(False)
                if code != 0:
                    state["note"] = apps.permission_problem(code) or "The update check stopped unexpectedly."
                show_status()

            ui.background(lambda: run(["pkexec", "/usr/local/bin/juniper-update-check"], 600)[0], done)

        def install(*_):
            busy(True, "Installing updates…")
            sub.set_text("This can take a while. You can keep using your device.")
            info = {}

            def done(c):
                busy(False)
                show_status()
                if c != 0:
                    sub.set_text(apps.permission_problem(c) or "Some updates couldn't be installed. Try again later.")
                elif info.get("restart"):
                    ask_restart(win, info["restart"])

            ui.background(lambda: apps.run_admin(["upgrade"], progress, info=info), done)

        def get_juniper(*_):
            st = upd.read_status()
            busy(True, f"Installing Juniper {st['juniper']}…")
            sub.set_text("Downloading and installing. This can take a few minutes.")

            def done(code):
                busy(False)
                show_status()
                if code == 0:
                    title.set_text("Restart to finish updating")
                    sub.set_text(f"Juniper {st['juniper']} is installed.")
                    for w in (check_btn, install_btn, juniper_btn):
                        w.hide()
                    restart_btn.show()
                    ask_restart(win, "juniper")
                elif apps.permission_problem(code):
                    sub.set_text(apps.permission_problem(code))
                else:
                    sub.set_text("Couldn't download or install the new version. Check your internet "
                                 "connection and try again.")

            ui.background(lambda: apps.run_admin(["juniper-update", st["juniper_tag"]], progress), done)

        check_btn.connect("clicked", check)
        install_btn.connect("clicked", install)
        juniper_btn.connect("clicked", get_juniper)
        restart_btn.connect("clicked", restart_now)

        jlabel = label("", "juniper-dim", wrap=True)
        jlabel.set_no_show_all(True)
        tb.pack_start(jlabel, False, False, 0)
        details = Gtk.Button(label="Show details")
        details.set_relief(Gtk.ReliefStyle.NONE)
        details.set_halign(Gtk.Align.START)
        details.set_no_show_all(True)
        details.connect("clicked", lambda *_: subprocess.Popen(["mousepad", "/var/log/juniper-update.log"],
                                                               start_new_session=True))
        tb.pack_start(details, False, False, 0)
        content.pack_start(top, False, False, 0)
        content.pack_start(bar, False, False, 0)
        content.pack_start(progress_text, False, False, 0)

        # automatic checks
        building["page"] = "updates"
        prefs = upd.user_settings()
        content.pack_start(heading("Automatic updates"), False, False, 0)
        custom_box = Gtk.Box(spacing=8)
        spin = Gtk.SpinButton.new_with_range(1, 365, 1)
        try:
            spin.set_value(int(prefs["custom_number"]))
        except ValueError:
            spin.set_value(1)
        spin.connect("value-changed", lambda w: upd.save_user_settings(custom_number=int(w.get_value())))
        unit = combo([("hours", "hours"), ("days", "days")], prefs["custom_unit"],
                     lambda v: upd.save_user_settings(custom_unit=v))
        custom_box.pack_start(label("Every"), False, False, 0)
        custom_box.pack_start(spin, False, False, 0)
        custom_box.pack_start(unit, False, False, 0)
        custom_card = card("Custom", "Pick your own schedule", custom_box)
        often = combo(upd.FREQUENCIES, prefs["every"], lambda v: (upd.save_user_settings(every=v),
                                                                  custom_card.set_visible(v == "custom")))
        often_card = card("How often", "How often Juniper looks for updates", often)
        revealer = Gtk.Revealer()
        rbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        rbox.pack_start(often_card, False, False, 0)
        rbox.pack_start(custom_card, False, False, 0)
        revealer.add(rbox)

        def on_auto(on):
            upd.save_user_settings(auto="yes" if on else "no")
            revealer.set_reveal_child(on)

        content.pack_start(card("Look for updates automatically",
                                "Juniper only looks. It never installs anything without asking you.",
                                switch(prefs["auto"] == "yes", on_auto), "system-software-update"),
                           False, False, 0)
        content.pack_start(revealer, False, False, 0)
        try:
            version = open(VERSION_FILE).read().strip()
        except OSError:
            version = "?"
        # update from an .iso file or a Juniper USB stick (keeps everything)
        content.pack_start(heading("Update from a file or USB stick"), False, False, 0)
        media_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        iso_btn = Gtk.Button(label="Choose .iso file\u2026")
        usb_btn = Gtk.Button(label="Use USB stick")
        media_box.pack_start(iso_btn, False, False, 0)
        media_box.pack_start(usb_btn, False, False, 0)
        content.pack_start(card("Update with a Juniper .iso or USB stick",
                                "Use a newer Juniper .iso file, or a Juniper USB stick, to update this "
                                "device. Your files, apps and settings stay.",
                                media_box, "media-removable"), False, False, 0)

        def juniper_usb():
            """Path of a plugged-in Juniper USB stick (or its mount point), or None."""
            import json as _json
            out = run(["lsblk", "-J", "-o", "PATH,LABEL,FSTYPE,MOUNTPOINT"])[1]
            try:
                devs = _json.loads(out).get("blockdevices", [])
            except ValueError:
                return None
            stack_ = list(devs)
            while stack_:
                d = stack_.pop(0)
                stack_ += d.get("children", []) or []
                if (d.get("label") or "") == "JUNIPER_OS" and (d.get("fstype") or "") == "iso9660":
                    live = is_live() and d.get("mountpoint") in ("/run/live/medium", "/lib/live/mount/medium")
                    if not live:
                        return d.get("mountpoint") or d.get("path")
            return None

        def to_top():
            """Scroll up to the status box, where progress and results show."""
            w = title
            while w is not None and not isinstance(w, Gtk.ScrolledWindow):
                w = w.get_parent()
            if w is not None:
                w.get_vadjustment().set_value(0)

        def update_from(src):
            info = {}
            to_top()
            busy(True, "Reading the Juniper update\u2026")
            sub.set_text("Waiting for your password\u2026")

            def checked(code):
                busy(False)
                if code == 4 or info.get("result") == "not-juniper":
                    show_status()
                    sub.set_text("That isn't a Juniper .iso or USB stick that can update this device "
                                 "(it needs Juniper 0.4.6 or newer).")
                    return
                if code != 0 or "version" not in info:
                    show_status()
                    sub.set_text(apps.permission_problem(code) or "Couldn't read that file or USB stick.")
                    return
                new = info["version"]
                cur = upd.installed_version()
                if upd.is_newer(cur, new):
                    show_status()
                    sub.set_text(f"That's Juniper {new}, which is older than the {cur} you have. "
                                 "Juniper can't go back to an older version.")
                    return
                same = not upd.is_newer(new, cur)
                dlg = Gtk.MessageDialog(transient_for=win, modal=True, message_type=Gtk.MessageType.QUESTION,
                                        text=(f"Reinstall Juniper {new}?" if same else f"Update to Juniper {new}?"))
                dlg.format_secondary_text(
                    ("This is the version you already have. Reinstalling it can repair Juniper. " if same else "")
                    + "Your files, apps and settings stay. It takes a few minutes, then you restart.")
                dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL,
                                "Reinstall" if same else "Update", Gtk.ResponseType.OK)
                dlg.set_default_response(Gtk.ResponseType.OK)
                ok = dlg.get_widget_for_response(Gtk.ResponseType.OK)
                if ok is not None:
                    ok.get_style_context().add_class("suggested-action")
                    ok.grab_focus()
                resp = dlg.run()
                dlg.destroy()
                if resp != Gtk.ResponseType.OK:
                    show_status()
                    return
                busy(True, f"Installing Juniper {new}\u2026")
                sub.set_text("This can take a few minutes. Please keep the device on.")

                def done(code2):
                    busy(False)
                    show_status()
                    to_top()
                    if code2 == 0:
                        title.set_text("Restart to finish updating")
                        sub.set_text(f"Juniper {new} is installed.")
                        if getattr(version_card, "subtitle", None):
                            version_card.subtitle.set_text(f"{edition()['name']} {new}")
                        ask_restart(win, "juniper")
                        for w in (check_btn, install_btn, juniper_btn):
                            w.hide()
                        restart_btn.show()
                    else:
                        sub.set_text(apps.permission_problem(code2) or
                                     "The update didn't finish. Try again, or use another .iso or USB stick.")

                ui.background(lambda: apps.run_admin(["update-from", src], progress), done)

            ui.background(lambda: apps.run_admin(["update-from", src, "--check"], progress, info=info), checked)

        def choose_iso(*_):
            fc = Gtk.FileChooserDialog(title="Choose a Juniper .iso file", parent=win,
                                       action=Gtk.FileChooserAction.OPEN)
            fc.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Use this file", Gtk.ResponseType.OK)
            flt = Gtk.FileFilter()
            flt.set_name("Juniper .iso files")
            flt.add_pattern("*.iso")
            flt.add_pattern("*.ISO")
            fc.add_filter(flt)
            fc.set_current_folder(os.path.expanduser("~/Downloads"))
            path = fc.get_filename() if fc.run() == Gtk.ResponseType.OK else None
            fc.destroy()
            if path:
                update_from(path)

        def use_usb(*_):
            src = juniper_usb()
            if not src:
                show_status()
                sub.set_text("No Juniper USB stick was found. Plug one in, wait a moment, and try again.")
                return
            update_from(src)

        iso_btn.connect("clicked", choose_iso)
        usb_btn.connect("clicked", use_usb)

        content.pack_start(heading("About"), False, False, 0)
        version_card = card("Your version", f"{edition()['name']} {version}", None, edition().get("logo"))
        content.pack_start(version_card, False, False, 0)

        def on_map(*_):
            show_status()
            custom_card.set_no_show_all(False)
            custom_card.show_all()
            custom_card.set_visible(upd.user_settings()["every"] == "custom")
            revealer.set_reveal_child(upd.user_settings()["auto"] == "yes")

        custom_card.set_no_show_all(True)
        sw.connect("map", on_map)
        content.pack_start(looking_for([("Looking for app updates?", "app-updates"),
                                        ("Looking for driver updates?", "drivers")]), False, False, 0)
        return sw

    # --------------------------------------------------- language & region
    def language_page(win):
        sw, vb = page("Language & region")
        loc = system_locale()
        status = label("", "juniper-dim", wrap=True)

        def admin(action, value, done_text):
            def work():
                return run(["pkexec", "/usr/local/bin/juniper-admin", action, value], 300)[0]

            def done(code):
                if code == 0:
                    status.set_text(done_text)
                    signout.show()
                elif not shutil.which("pkexec"):
                    status.set_text(apps.permission_problem(apps.NO_PKEXEC))
                elif code in (126, 127):
                    status.set_text(apps.permission_problem(code))
                else:
                    status.set_text("Couldn't change it. Please try again.")
                status.show()

            status.set_text("Working on it… (this can take a minute)")
            status.show()
            ui.background(work, done)

        def language_done_text(loc_name):
            code = loc_name.split(".")[0]
            text = "Sign out and back in to see the new language."
            if not code.startswith("en") and not any(
                    os.path.exists(f"/usr/share/juniper/locale/{c}.json") for c in (code, code.split("_")[0])):
                text += (" Juniper's own menus and Settings aren't translated into this language yet, "
                         "so they stay in English. Other apps will use the new language.")
            return text

        vb.pack_start(heading("Language"), False, False, 0)
        vb.pack_start(card("Juniper display language", "Menus, apps and Settings will use this language",
                           combo(LANGUAGES, loc.get("LANG", "en_US.UTF-8"),
                                 lambda v: admin("language", v, language_done_text(v))),
                           "preferences-desktop-locale"), False, False, 0)
        vb.pack_start(card("Regional format", "How dates, numbers and money are written",
                           combo(LANGUAGES, loc.get("LC_TIME", loc.get("LANG", "en_US.UTF-8")),
                                 lambda v: admin("formats", v, "Sign out and back in to use the new format.")),
                           "preferences-desktop-locale"), False, False, 0)
        signout = Gtk.Button(label="Sign out now")
        signout.set_halign(Gtk.Align.START)
        signout.set_no_show_all(True)
        signout.connect("clicked", lambda *_: subprocess.Popen(["xfce4-session-logout", "--logout"]))
        status.set_no_show_all(True)
        vb.pack_start(status, False, False, 0)
        vb.pack_start(signout, False, False, 0)

        vb.pack_start(heading("Date & time"), False, False, 0)
        zones = timezones()
        creg, _, ccity = current_timezone().partition("/")
        if creg not in zones or ccity not in zones[creg]:
            creg, ccity = "America", "New_York"
        region = combo([(r, r.replace("_", " ")) for r in sorted(zones)], creg, lambda v: fill_cities(v))
        city = Gtk.ComboBoxText()
        tz_status = label("", "juniper-dim")
        tz_status.set_no_show_all(True)

        def set_tz(c):
            tz = f"{region.get_active_id()}/{c}"

            def done(res):
                code = res[0] if isinstance(res, tuple) else 1
                tz_status.set_text(f"Time zone set to {tz.replace('_', ' ')}" if code == 0
                                   else "Couldn't change the time zone.")
                tz_status.show()
            ui.background(lambda: run(["timedatectl", "set-timezone", tz], 120), done)

        city_handler = city.connect("changed", lambda w: w.get_active_id() and set_tz(w.get_active_id()))

        def fill_cities(reg, select=None):
            city.handler_block(city_handler)
            city.remove_all()
            for c in zones.get(reg, []):
                city.append(c, c.replace("_", " ").replace("/", " \u2013 "))
            city.set_active_id(select) if select else None
            city.handler_unblock(city_handler)

        fill_cities(creg, ccity)
        tzbox = Gtk.Box(spacing=6)
        tzbox.pack_start(region, False, False, 0)
        tzbox.pack_start(city, False, False, 0)
        vb.pack_start(card("Time zone", None, tzbox, "preferences-system-time"), False, False, 0)
        vb.pack_start(tz_status, False, False, 0)
        code, out = run(["timedatectl", "show", "-p", "NTP", "--value"], 5)
        if code == 0:
            vb.pack_start(card("Set the time automatically", "Keep the clock right using the internet",
                               switch(out.strip() == "yes",
                                      lambda on: ui.background(lambda: run(["timedatectl", "set-ntp",
                                                                            "true" if on else "false"], 120)))),
                          False, False, 0)
        vb.pack_start(card("Clock", "How the taskbar shows the time",
                           combo(CLOCKS, xfconf("xfce4-panel", "/plugins/plugin-11/digital-time-format") or CLOCKS[0][0],
                                 lambda v: xfconf("xfce4-panel", "/plugins/plugin-11/digital-time-format", v))),
                      False, False, 0)
        vb.pack_start(card("Date format", "How the taskbar shows the date",
                           combo(DATES, xfconf("xfce4-panel", "/plugins/plugin-11/digital-date-format") or DATES[0][0],
                                 lambda v: xfconf("xfce4-panel", "/plugins/plugin-11/digital-date-format", v))),
                      False, False, 0)

        vb.pack_start(heading("Keyboard"), False, False, 0)
        vb.pack_start(card("Keyboard layout", "Which letters your keys type",
                           combo(keyboard_layouts(), current_layout(), set_layout), "input-keyboard"),
                      False, False, 0)
        vb.pack_start(looking_for([("Looking for keyboard or mouse settings?", "cursor"),
                                   ("Looking for text size?", "personalization")]), False, False, 0)
        return sw

    # ----------------------------------------------------- front button
    def button_page(win):
        sw, vb = page("Front button")
        conf = {}
        conf.update(read_ini(BUTTON_SYSTEM, "button"))
        conf.update(read_ini(BUTTON_USER, "button"))

        def save(key, value):
            write_ini(BUTTON_USER, "button", {key: value})

        line = conf.get("line", "").strip()
        if line:
            status = f"Connected on GPIO line {line} ({conf.get('chip', '')})."
        elif os.path.exists("/dev/gpiochip0"):
            status = "Not set up yet. Open Terminal and run:  sudo juniper-button-finder"
        else:
            status = ("This device has no GPIO pins, so the button can't be used here. "
                      "Press Super+F12 to pretend to press it.")
        vb.pack_start(card("Button status", status, None), False, False, 0)

        custom_short = Gtk.Entry(text=conf.get("short_command", ""))
        custom_short.set_placeholder_text("Command to run, e.g. thunar ~/Downloads")
        custom_short.connect("changed", lambda e: save("short_command", e.get_text()))

        def on_short(v):
            save("short_action", v)
            custom_short.set_visible(v == "custom")

        vb.pack_start(card("Press", "What a quick press of the button does",
                           combo(BUTTON_ACTIONS, conf.get("short_action", "start-menu"), on_short)),
                      False, False, 0)
        vb.pack_start(custom_short, False, False, 0)
        custom_double = Gtk.Entry(text=conf.get("double_command", ""))
        custom_double.set_placeholder_text("Command to run")
        custom_double.connect("changed", lambda e: save("double_command", e.get_text()))

        def on_double(v):
            save("double_action", v)
            custom_double.set_visible(v == "custom")

        vb.pack_start(card("Double press", "Two quick presses. Turning this on makes single presses "
                                           "wait a moment to be sure it isn't a double press.",
                           combo(BUTTON_ACTIONS, conf.get("double_action", "none"), on_double)),
                      False, False, 0)
        vb.pack_start(custom_double, False, False, 0)
        vb.pack_start(card("Hold", "What holding the button down does",
                           combo(HOLD_ACTIONS, conf.get("hold_action", "shutdown"),
                                 lambda v: save("hold_action", v))), False, False, 0)
        spin = Gtk.SpinButton.new_with_range(1, 10, 1)
        spin.set_value(float(conf.get("hold_seconds", 3)))
        spin.connect("value-changed", lambda s: save("hold_seconds", int(s.get_value())))
        vb.pack_start(card("Hold time", "Seconds to hold before it counts as a hold", spin), False, False, 0)
        sw_notify = Gtk.Switch(active=conf.get("notify", "yes") in ("yes", "true", "1"))
        sw_notify.connect("notify::active", lambda s, _p: save("notify", "yes" if s.get_active() else "no"))
        vb.pack_start(card("Warning popup", "Show \u201cKeep holding to shut down\u201d while you hold",
                           sw_notify), False, False, 0)
        sw.connect("map", lambda *_: (custom_short.set_visible(conf.get("short_action") == "custom"),
                                      custom_double.set_visible(conf.get("double_action") == "custom")))
        return sw

    # -------------------------------------------------------------- about
    def about_page(win):
        sw, vb = page("About")
        top = Gtk.Box(spacing=16)
        img = Gtk.Image.new_from_icon_name(edition().get("logo", "juniper-logo"), Gtk.IconSize.DIALOG)
        img.set_pixel_size(72)
        top.pack_start(img, False, False, 0)
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        tb.set_valign(Gtk.Align.CENTER)
        version = "beta"
        try:
            version = open(VERSION_FILE).read().strip()
        except OSError:
            pass
        name = label(edition()["name"])
        name.get_style_context().add_class("juniper-page-title")
        tb.pack_start(name, False, False, 0)
        tb.pack_start(label(f"Version {version}", "juniper-dim"), False, False, 0)
        top.pack_start(tb, False, False, 0)
        vb.pack_start(top, False, False, 8)

        model = None
        for p in ("/proc/device-tree/model", "/sys/firmware/devicetree/base/model"):
            try:
                model = open(p).read().strip("\x00\n ")
                break
            except OSError:
                pass
        if not model:
            parts = []
            for p in ("sys_vendor", "product_name"):
                try:
                    v = open(f"/sys/class/dmi/id/{p}").read().strip()
                    if v and "filled" not in v.lower() and v not in parts:
                        parts.append(v)
                except OSError:
                    pass
            model = " ".join(parts) or "Unknown device"
        cpu = None
        try:
            for ln in open("/proc/cpuinfo"):
                if ln.startswith("model name"):
                    cpu = ln.split(":", 1)[1].strip()
                    break
        except OSError:
            pass
        cpu = f"{cpu or platform.machine()} ({os.cpu_count()} cores)"
        mem = "?"
        try:
            for ln in open("/proc/meminfo"):
                if ln.startswith("MemTotal"):
                    mem = f"{int(ln.split()[1]) / 1024 / 1024:.1f} GB"
        except OSError:
            pass
        du = shutil.disk_usage("/")
        base = "Debian"
        try:
            for ln in open("/etc/os-release"):
                if ln.startswith("PRETTY_NAME="):
                    base = ln.split("=", 1)[1].strip().strip('"')
        except OSError:
            pass
        for k, v in (("Device name", platform.node()), ("Device", model), ("Processor", cpu),
                     ("Memory", mem), ("Storage", f"{du.used / 1e9:.1f} GB used of {du.total / 1e9:.1f} GB"),
                     ("Built on", base), ("Linux kernel", platform.release())):
            lb = label(v, "juniper-dim", xalign=1)
            lb.set_selectable(True)
            lb.set_line_wrap(True)
            lb.set_max_width_chars(40)
            vb.pack_start(card(k, None, lb), False, False, 0)
        vb.pack_start(looking_for([("Looking for updates?", "updates"),
                                   ("Looking for drivers?", "drivers")]), False, False, 0)
        return sw

    # ---------------------------------------------------------------- window
    pages = [
        ("home", "Home", "go-home", home_page),
        ("connections", "Connections", "preferences-system-network", connections_page),
        ("display", "Display", "video-display", display_page),
        ("personalization", "Personalization", "preferences-desktop-wallpaper", personalization_page),
        ("cursor", "Cursor controls", "input-mouse", cursor_page),
        ("power", "Power & battery", "battery", power_page),
        ("apps", "Apps", "applications-all", apps_page),
        ("language", "Language & region", "preferences-desktop-locale", language_page),
        ("updates", "Updates & drivers", "system-software-update", updates_page),
    ]
    if edition()["id"] == "orange":
        pages.append(("button", "Front button", "input-keyboard", button_page))
    pages.append(("about", "About", "help-about", about_page))
    page_keys = [p[0] for p in pages] + ["drivers", "app-updates"]

    class SettingsApp(Gtk.Application):
        def __init__(self):
            super().__init__(application_id="org.juniper.Settings",
                             flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
            self.win = None

        def do_command_line(self, cmdline):
            args = cmdline.get_arguments()[1:]
            want = args[1] if len(args) >= 2 and args[0] == "--page" else None
            if self.win is None:
                self.build()
            if want in page_keys:
                self.show_page(want)
            self.win.present()
            return 0

        def ensure_page(self, key):
            if key in self.built or key not in self.builders:
                return
            self.built.add(key)
            building["page"] = key
            holder = self.stack.get_child_by_name(key)
            widget = self.builders[key](self.win)
            holder.pack_start(widget, True, True, 0)
            widget.show_all()

        def open_page(self, key):
            self.ensure_page(key)
            self.stack.set_visible_child_name(key)

        def show_page(self, key):
            if key == "app-updates":              # the Updates tab of Apps
                key = "apps"
                GLib.idle_add(lambda: app_ref["apps_tabs"].set_visible_child_name("app-updates") or False)
            elif key == "drivers":                  # the Drivers tab of Updates & drivers
                key = "updates"
                GLib.idle_add(lambda: app_ref["update_tabs"].set_visible_child_name("drivers") or False)
            elif key == "updates" and "update_tabs" in app_ref:
                app_ref["update_tabs"].set_visible_child_name("updates")
            self.ensure_page(key)
            for row in self.sidebar.get_children():
                if getattr(row, "page_key", None) == key:
                    self.sidebar.select_row(row)
            self.stack.set_visible_child_name(key)

        def build(self):
            win = Gtk.ApplicationWindow(application=self, title="Settings")
            self.win = win
            # if Settings is opened again while this window is closing, build a new one
            win.connect("destroy", lambda *_: setattr(self, "win", None))
            dw, dh = 980, 680
            try:                                 # smaller on small screens (e.g. 1024 x 768)
                gi.require_version("Gdk", "3.0")
                from gi.repository import Gdk
                disp = Gdk.Display.get_default()
                mon = disp.get_primary_monitor() or disp.get_monitor(0)
                area = mon.get_workarea()
                dw, dh = min(dw, area.width - 40), min(dh, area.height - 40)
            except Exception:
                pass
            win.set_default_size(max(dw, 600), max(dh, 400))
            win.set_icon_name("juniper-settings")
            ui.install_css(win)
            self.stack = Gtk.Stack()
            self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
            self.sidebar = Gtk.ListBox()
            self.sidebar.get_style_context().add_class("sidebar")
            self.sidebar.set_size_request(250, -1)
            # pages are built the first time they're shown (opens much faster)
            self.builders = {key: build for key, _t, _i, build in pages}
            self.built = set()
            for key, title, icon, build in pages:
                self.stack.add_named(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), key)
                row = Gtk.ListBoxRow()
                row.page_key = key
                hb = Gtk.Box(spacing=12)
                hb.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR), False, False, 0)
                hb.pack_start(label(title), False, False, 0)
                row.add(hb)
                self.sidebar.add(row)
            self.sidebar.connect("row-selected", lambda _l, r: r and self.open_page(r.page_key))

            # search bar across the top of the window
            self.search = Gtk.SearchEntry(placeholder_text="Find a setting")
            self.search.set_size_request(460, -1)
            self.search.get_style_context().add_class("js-settings-search")
            store = Gtk.ListStore(str, str, str)        # title, target page or "", icon
            for title, target, words, icon in settings_index.all_settings():
                store.append([juniper_i18n.tr(title), target if isinstance(target, str) else "", icon])
            for key, title, icon, _b in pages:
                store.append([juniper_i18n.tr(title), key, icon])
            comp = Gtk.EntryCompletion(model=store, minimum_key_length=1)
            comp.set_popup_set_width(True)
            icon_cell = Gtk.CellRendererPixbuf()
            comp.pack_start(icon_cell, False)
            comp.add_attribute(icon_cell, "icon-name", 2)
            text_cell = Gtk.CellRendererText()
            comp.pack_start(text_cell, True)
            comp.add_attribute(text_cell, "text", 0)
            words_of = {juniper_i18n.tr(t): w for t, _tg, w, _i in settings_index.all_settings()}

            def matches(text, title):
                q = text.lower().strip()
                return bool(q) and (q in title.lower() or q in words_of.get(title, ""))

            comp.set_match_func(lambda c, key, it: matches(self.search.get_text(), store[it][0]))

            def open_target(title, target):
                if target in page_keys:
                    self.show_page(target)
                else:
                    for t, tg, _w, _i in settings_index.all_settings():
                        if juniper_i18n.tr(t) == title and isinstance(tg, list):
                            subprocess.Popen(tg, start_new_session=True)
                self.search.set_text("")

            comp.connect("match-selected", lambda c, model, it: open_target(model[it][0], model[it][1]) or True)

            def on_enter(entry):
                q = entry.get_text().lower().strip()
                rows = [r for r in store if matches(q, r[0])]
                rows.sort(key=lambda r: (not r[0].lower().startswith(q), q not in r[0].lower()))
                if rows:
                    open_target(rows[0][0], rows[0][1])

            self.search.connect("activate", on_enter)
            self.search.set_completion(comp)
            topbar = Gtk.Box()
            topbar.get_style_context().add_class("js-settings-top")
            topbar.set_center_widget(self.search)
            topbar.set_margin_top(10)
            topbar.set_margin_bottom(10)

            side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            side.get_style_context().add_class("sidebar")
            side.set_margin_top(6)
            side.pack_start(self.sidebar, True, True, 0)
            body = Gtk.Box()
            body.pack_start(side, False, False, 0)
            body.pack_start(self.stack, True, True, 0)
            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            root.pack_start(topbar, False, False, 0)
            root.pack_start(body, True, True, 0)
            win.add(root)
            win.show_all()
            self.show_page("home")
            self.sidebar.get_row_at_index(0).grab_focus()

    app = SettingsApp()
    app_ref["app"] = app
    return app.run(argv)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) >= 2 and argv[0] == "--apply-mode" and argv[1] in ("light", "dark"):
        apply_mode(argv[1], argv[2] if len(argv) > 2 else None)
    elif len(argv) >= 2 and argv[0] == "--set-wallpaper":
        set_wallpaper(os.path.abspath(argv[1]))
    elif argv[:1] in (["--login"], ["--first-login"]):
        first_login()
        if is_live():                   # trying Juniper from USB: never sleep by itself
            for prop in ("inactivity-on-ac", "inactivity-on-battery", "dpms-on-ac-off",
                         "dpms-on-ac-sleep", "dpms-on-battery-off", "dpms-on-battery-sleep"):
                xfconf("xfce4-power-manager", f"/xfce4-power-manager/{prop}", 0, "uint")
        apply_lock()                    # idle lock time resets every login
        apply_display()
        apply_input()
    elif argv[:1] == ["--apply-display"]:
        apply_display()
    elif argv[:1] == ["--apply-input"]:
        apply_input()
    else:
        sys.exit(run_gui([sys.argv[0]] + argv))


if __name__ == "__main__":
    main(sys.argv[1:])
