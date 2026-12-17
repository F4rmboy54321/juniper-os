"""Sound for Juniper: speakers, microphones and volume, via `pactl`.

Works with PipeWire (what Juniper uses) and with PulseAudio.
"""

import json
import shutil
import subprocess


def _pactl(*args, timeout=5):
    if not shutil.which("pactl"):
        return 1, ""
    try:
        r = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def available():
    return _pactl("info")[0] == 0


def _volume_percent(vol):
    try:
        values = [int(str(ch["value_percent"]).rstrip("%")) for ch in vol.values()]
        return round(sum(values) / len(values)) if values else 0
    except (AttributeError, KeyError, ValueError, TypeError):
        return 0


def _devices(kind):
    code, out = _pactl("-f", "json", "list", kind)
    if code != 0:
        return []
    try:
        items = json.loads(out)
    except ValueError:
        return []
    result = []
    for d in items:
        name = d.get("name", "")
        if kind == "sources" and (name.endswith(".monitor") or d.get("monitor_of_sink") not in (None, "n/a")):
            continue                    # "monitor" sources aren't real microphones
        result.append({"name": name,
                       "description": d.get("description") or name,
                       "volume": _volume_percent(d.get("volume", {})),
                       "mute": bool(d.get("mute"))})
    return result


def outputs():
    return _devices("sinks")


def inputs():
    return _devices("sources")


def default(kind):
    """kind: 'sink' (speakers) or 'source' (microphone)"""
    code, out = _pactl(f"get-default-{kind}")
    return out.strip() if code == 0 else ""


def set_default(kind, name):
    _pactl(f"set-default-{kind}", name)
    # move sound that is already playing (or recording) to the new device
    code, out = _pactl("list", "short", f"{kind}-inputs" if kind == "sink" else "source-outputs")
    for line in out.splitlines() if code == 0 else []:
        stream = line.split("\t")[0]
        if kind == "sink":
            _pactl("move-sink-input", stream, name)
        else:
            _pactl("move-source-output", stream, name)


def get_volume(kind="sink"):
    """(percent, muted) of the default device"""
    code, out = _pactl(f"get-{kind}-volume", f"@DEFAULT_{kind.upper()}@")
    pct = 0
    if code == 0:
        nums = [int(p.rstrip("%")) for p in out.split() if p.endswith("%") and p[:-1].isdigit()]
        pct = round(sum(nums) / len(nums)) if nums else 0
    code, out = _pactl(f"get-{kind}-mute", f"@DEFAULT_{kind.upper()}@")
    return pct, code == 0 and "yes" in out


def set_volume(pct, kind="sink"):
    pct = max(0, min(150, int(pct)))
    _pactl(f"set-{kind}-volume", f"@DEFAULT_{kind.upper()}@", f"{pct}%")


def set_mute(muted, kind="sink"):
    _pactl(f"set-{kind}-mute", f"@DEFAULT_{kind.upper()}@", "1" if muted else "0")


def volume_icon(pct, muted, kind="sink"):
    if kind == "source":
        return "microphone-sensitivity-muted-symbolic" if muted else "audio-input-microphone-symbolic"
    if muted or pct == 0:
        return "audio-volume-muted-symbolic"
    if pct < 34:
        return "audio-volume-low-symbolic"
    if pct < 67:
        return "audio-volume-medium-symbolic"
    return "audio-volume-high-symbolic"
