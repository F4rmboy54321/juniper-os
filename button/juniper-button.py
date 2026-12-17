#!/usr/bin/env python3
"""Juniper OS front-button service.

Watches one GPIO pin wired to a push button (button connects the pin to GND).
  * Hold (default 3 s)  -> power action (shut down by default)
  * Short press         -> the action chosen in Settings
  * Double press        -> optional second action (off by default)

Settings are read from /etc/juniper/button.conf, then overridden by
~/.config/juniper/button.conf (the file the Settings app writes).
Send SIGHUP (or just save in Settings) to reload without restarting.
"""

import configparser
import datetime
import os
import shlex
import signal
import subprocess
import sys
import time

try:
    import gpiod
    from gpiod.line import Bias, Direction, Edge
except ImportError:
    sys.exit("python3-libgpiod is not installed (apt install python3-libgpiod)")

SYSTEM_CONF = "/etc/juniper/button.conf"
USER_CONF = os.path.expanduser("~/.config/juniper/button.conf")

# Actions offered in Settings. "custom" runs the user's own command.
ACTIONS = {
    "none":        None,
    "start-menu":  "xfce4-popup-whiskermenu",
    "screenshot":  "xfce4-screenshooter --fullscreen",
    "lock":        "xflock4",
    "mute":        "pactl set-sink-mute @DEFAULT_SINK@ toggle",
    "show-desktop": "xdotool key super+d",
    "file-manager": "thunar",
    "terminal":    "xfce4-terminal",
    "browser":     "xdg-open about:blank",
    "shutdown":    "systemctl poweroff",
    "reboot":      "systemctl reboot",
    "suspend":     "systemctl suspend",
    "power-menu":  "xfce4-session-logout",
}

DEFAULTS = {
    "chip": "/dev/gpiochip0",
    "line": "",               # GPIO line number; find it with juniper-button-finder
    "active_low": "yes",      # button pulls the pin to GND when pressed
    "debounce_ms": "30",
    "hold_seconds": "3",
    "hold_action": "shutdown",
    "short_action": "start-menu",
    "short_command": "",      # used when short_action = custom
    "double_action": "none",
    "double_command": "",
    "double_window_ms": "350",
    "notify": "yes",
}


def load_config():
    cp = configparser.ConfigParser()
    cp.read_dict({"button": DEFAULTS})
    cp.read([SYSTEM_CONF, USER_CONF])
    return cp["button"]


def notify(conf, text):
    if conf.getboolean("notify"):
        subprocess.Popen(["notify-send", "-a", "Juniper", "-t", "1500",
                          "Front button", text],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run_action(conf, which):
    name = conf.get(f"{which}_action", "none")
    cmd = conf.get(f"{which}_command", "") if name == "custom" else ACTIONS.get(name)
    if not cmd:
        return
    print(f"[button] {which} -> {name}: {cmd}", flush=True)
    try:
        subprocess.Popen(shlex.split(cmd), start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        print(f"[button] could not run {cmd!r}: {e}", flush=True)


def open_line(conf):
    line = conf.get("line", "").strip()
    if not line:
        sys.exit("No GPIO line set. Run 'juniper-button-finder' to find it, "
                 "then set line = N in " + SYSTEM_CONF)
    line = int(line)
    settings = gpiod.LineSettings(
        direction=Direction.INPUT,
        edge_detection=Edge.BOTH,
        bias=Bias.PULL_UP if conf.getboolean("active_low") else Bias.PULL_DOWN,
        active_low=conf.getboolean("active_low"),
        debounce_period=datetime.timedelta(milliseconds=conf.getint("debounce_ms")),
    )
    req = gpiod.request_lines(conf["chip"], consumer="juniper-button",
                              config={line: settings})
    return req, line


def main():
    reload_flag = {"now": False}
    signal.signal(signal.SIGHUP, lambda *_: reload_flag.update(now=True))

    while True:  # outer loop lets us reload settings
        conf = load_config()
        req, line = open_line(conf)
        print(f"[button] watching {conf['chip']} line {line}", flush=True)

        hold_s = conf.getfloat("hold_seconds")
        dbl_on = conf.get("double_action", "none") != "none"
        dbl_win = conf.getint("double_window_ms") / 1000

        pressed_at = None      # time the button went down
        hold_fired = False
        warned = False
        last_release = None    # time of a short press waiting for a 2nd press
        last_conf_mtime = _mtime(USER_CONF)

        while not reload_flag["now"]:
            # Settings app saved a new file? reload.
            if _mtime(USER_CONF) != last_conf_mtime:
                break

            now = time.monotonic()
            timeout = 0.5
            if pressed_at is not None and not hold_fired:
                timeout = max(0.0, min(timeout, pressed_at + hold_s - now))
            if last_release is not None:
                timeout = max(0.0, min(timeout, last_release + dbl_win - now))

            if req.wait_edge_events(datetime.timedelta(seconds=timeout)):
                for ev in req.read_edge_events():
                    t = time.monotonic()
                    if ev.event_type == ev.Type.RISING_EDGE:      # pressed
                        pressed_at, hold_fired, warned = t, False, False
                    else:                                          # released
                        if pressed_at is None or hold_fired:
                            pressed_at = None
                            continue
                        pressed_at = None
                        if not dbl_on:
                            run_action(conf, "short")
                        elif last_release is not None:
                            last_release = None
                            run_action(conf, "double")
                        else:
                            last_release = t
                continue

            now = time.monotonic()
            if pressed_at is not None and not hold_fired:
                if not warned and now - pressed_at >= min(1.0, hold_s / 2):
                    warned = True
                    notify(conf, "Keep holding to shut down…")
                if now - pressed_at >= hold_s:
                    hold_fired = True
                    last_release = None
                    run_action(conf, "hold")
            if last_release is not None and now - last_release >= dbl_win:
                last_release = None
                run_action(conf, "short")

        req.release()
        reload_flag["now"] = False
        print("[button] reloading settings", flush=True)


def _mtime(path):
    try:
        return os.stat(path).st_mtime
    except OSError:
        return None


if __name__ == "__main__":
    main()
