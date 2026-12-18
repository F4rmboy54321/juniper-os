"""Extra recommended apps, offered in first-boot setup and in Settings > Apps.

Each app is installed from Debian (apt) or, for apps Debian doesn't have, from
Flathub (Flatpak). Sizes are approximate disk space after installing.

    python3 juniper_extra_apps.py install ID [ID...]   (as root; prints progress)
"""

import os
import platform
import shutil
import subprocess
import sys

ARCH = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())

# id, name, what it does, size in MB, kind, packages or Flatpak id, icon, CPU types
APPS = [
    ("chromium", "Chromium", "Fast, open-source web browser (what Google Chrome is built on)",
     300, "apt", ["chromium"], "chromium", ("amd64", "arm64")),
    ("steam", "Steam", "Valve's game store and launcher (games need extra space)",
     350, "apt", ["steam-installer"], "steam", ("amd64",)),
    ("heroic", "Heroic Games Launcher", "Play your games from Epic, GOG and Amazon",
     900, "flatpak", "com.heroicgameslauncher.hgl", "com.heroicgameslauncher.hgl", ("amd64",)),
    ("lutris", "Lutris", "Run games from many stores and classic consoles",
     150, "apt", ["lutris"], "lutris", ("amd64", "arm64")),
    ("discord", "Discord", "Chat with friends by voice, video and text",
     600, "flatpak", "com.discordapp.Discord", "com.discordapp.Discord", ("amd64",)),
    ("spotify", "Spotify", "Stream music and podcasts",
     500, "flatpak", "com.spotify.Client", "com.spotify.Client", ("amd64",)),
    ("vlc", "VLC media player", "Plays almost any video or music file",
     120, "apt", ["vlc"], "vlc", ("amd64", "arm64")),
    ("lo-writer", "LibreOffice Writer", "Write letters, reports and other documents (opens Word files)",
     60, "apt", ["libreoffice-writer", "libreoffice-gtk3"], "libreoffice-writer", ("amd64", "arm64")),
    ("lo-calc", "LibreOffice Calc", "Spreadsheets and charts (opens Excel files)",
     60, "apt", ["libreoffice-calc", "libreoffice-gtk3"], "libreoffice-calc", ("amd64", "arm64")),
    ("lo-impress", "LibreOffice Impress", "Slide shows and presentations (opens PowerPoint files)",
     40, "apt", ["libreoffice-impress", "libreoffice-gtk3"], "libreoffice-impress", ("amd64", "arm64")),
    ("lo-draw", "LibreOffice Draw", "Drawings, diagrams, flowcharts and simple PDF editing",
     30, "apt", ["libreoffice-draw", "libreoffice-gtk3"], "libreoffice-draw", ("amd64", "arm64")),
    ("lo-base", "LibreOffice Base", "Databases, forms and reports (like Microsoft Access)",
     40, "apt", ["libreoffice-base", "libreoffice-gtk3"], "libreoffice-base", ("amd64", "arm64")),
    ("lo-math", "LibreOffice Math", "Write math formulas for documents",
     15, "apt", ["libreoffice-math", "libreoffice-gtk3"], "libreoffice-math", ("amd64", "arm64")),
    ("thunderbird", "Thunderbird", "Email and calendar",
     250, "apt", ["thunderbird"], "thunderbird", ("amd64", "arm64")),
    ("gimp", "GIMP", "Edit photos and make images",
     300, "apt", ["gimp"], "gimp", ("amd64", "arm64")),
    ("obs", "OBS Studio", "Record your screen and stream live",
     250, "apt", ["obs-studio"], "com.obsproject.Studio", ("amd64", "arm64")),
    ("shotcut", "Shotcut", "Edit videos",
     250, "apt", ["shotcut"], "org.shotcut.Shotcut", ("amd64", "arm64")),
    ("audacity", "Audacity", "Record and edit audio",
     100, "apt", ["audacity"], "audacity", ("amd64", "arm64")),
    ("vscode", "Visual Studio Code", "Code editor for programming",
     550, "flatpak", "com.visualstudio.code", "com.visualstudio.code", ("amd64", "arm64")),
    ("keepassxc", "KeePassXC", "Keep your passwords safe in one place",
     60, "apt", ["keepassxc"], "keepassxc", ("amd64", "arm64")),
    ("transmission", "Transmission", "Download torrents",
     20, "apt", ["transmission-gtk"], "transmission", ("amd64", "arm64")),
]


# Parts several apps share, counted once: (name, size in MB)
SHARED = {"libreoffice": ("LibreOffice's shared parts", 400)}


def available_apps():
    """The apps that can run on this device, as dicts."""
    keys = ("id", "name", "description", "size", "kind", "source", "icon", "arches")
    apps = []
    for a in APPS:
        if ARCH in a[7]:
            d = dict(zip(keys, a))
            d["shared"] = "libreoffice" if d["id"].startswith("lo-") else None
            apps.append(d)
    return apps


def total_size(apps):
    """Disk space for these apps, counting shared parts once (MB)."""
    return sum(a["size"] for a in apps) + sum(SHARED[g][1] for g in {a["shared"] for a in apps if a["shared"]})


def format_size(mb):
    return f"{mb / 1000:.1f} GB".replace(".0 GB", " GB") if mb >= 1000 else f"{mb} MB"


def installed(app):
    if app["kind"] == "apt":
        r = subprocess.run(["dpkg-query", "-W", "-f=${Status}", app["source"][0]],
                           capture_output=True, text=True)
        return "install ok installed" in r.stdout
    if not shutil.which("flatpak"):
        return False
    return subprocess.run(["flatpak", "info", app["source"]], capture_output=True).returncode == 0


# ============================================================ installing ===
def _say(text):
    print(f"status:{text}", flush=True)


def _run(cmd, env=None):
    return subprocess.run(cmd, env=env).returncode


def install(ids):
    """Install the chosen apps (as root). Prints status lines for the progress bar."""
    apps = [a for a in available_apps() if a["id"] in ids]
    if not apps:
        return 0
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    failed = []
    apt_apps = [a for a in apps if a["kind"] == "apt"]
    flat_apps = [a for a in apps if a["kind"] == "flatpak"]
    if any(a["id"] == "steam" for a in apt_apps):
        # Steam needs 32-bit parts and its licence accepted up front
        arches = subprocess.run(["dpkg", "--print-foreign-architectures"], capture_output=True, text=True).stdout
        if "i386" not in arches.split():
            _run(["dpkg", "--add-architecture", "i386"])
        subprocess.run(["debconf-set-selections"], input="steam steam/question select I AGREE\n"
                       "steam steam/license note \n", text=True)
    if apt_apps or flat_apps:
        _say("Getting the list of apps")
        _run(["apt-get", "update", "-q"], env)
    apt_cmd = ["apt-get", "install", "-y", "-q", "-o", "APT::Status-Fd=1",
               "-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold"]
    if apt_apps:
        pkgs = [p for a in apt_apps for p in a["source"]]
        _say("Installing " + ", ".join(a["name"] for a in apt_apps))
        if _run(apt_cmd + pkgs, env) != 0:
            # try them one at a time so one problem doesn't stop the rest
            for a in apt_apps:
                if _run(apt_cmd + a["source"], env) != 0:
                    failed.append(a["name"])
    if flat_apps:
        if not shutil.which("flatpak"):
            _say("Adding Flatpak (for apps from Flathub)")
            _run(apt_cmd + ["flatpak"], env)
        _run(["flatpak", "remote-add", "--if-not-exists", "flathub",
              "https://dl.flathub.org/repo/flathub.flatpakrepo"])
        for i, a in enumerate(flat_apps, 1):
            _say(f"Installing {a['name']} ({i} of {len(flat_apps)})")
            if _run(["flatpak", "install", "-y", "--noninteractive", "flathub", a["source"]]) != 0:
                failed.append(a["name"])
    if failed:
        print("failed:" + ", ".join(failed), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "install":
        if os.geteuid() != 0:
            sys.exit("run as root")
        sys.exit(install(sys.argv[2:]))
    for a in available_apps():
        print(f"{a['id']:14} {format_size(a['size']):>8}  {a['name']}")
