"""Optional extras for Juniper, like Windows program support (Wine)."""

import os
import platform
import shutil
import subprocess

WINE_DOWNLOAD = "about 650 MB"
WINE_SPACE = "about 1.7 GB"


def wine_supported():
    """Windows programs need a 64-bit PC (x86). Orange Pi boards are ARM."""
    return platform.machine() in ("x86_64", "amd64")


def wine_installed():
    return shutil.which("wine") is not None


def run_admin(args, on_progress, as_root=False):
    """Run `juniper-admin ARGS` (through pkexec unless already root) and report
    progress: on_progress(fraction 0..1, text). Returns the exit code
    (126/127 = the password prompt was cancelled)."""
    cmd = ["/usr/local/bin/juniper-admin", *args]
    if not as_root and os.geteuid() != 0:
        cmd = ["pkexec"] + cmd
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, bufsize=1)
    except OSError:
        return 127
    for line in proc.stdout:
        parts = line.strip().split(":", 3)
        if parts[0] == "dlstatus" and len(parts) == 4:
            on_progress(0.05 + float(parts[2]) / 100 * 0.55, "Downloading… " + parts[3])
        elif parts[0] == "pmstatus" and len(parts) == 4:
            on_progress(0.60 + float(parts[2]) / 100 * 0.40, "Installing… " + parts[3])
        elif parts[0] == "status" and len(parts) >= 2:
            on_progress(None, parts[1])
    return proc.wait()
