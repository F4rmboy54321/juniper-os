"""App updates for Juniper: which installed apps have updates, and their
versions. Apps come from Debian (apt), from Flathub (Flatpak), or are part of
Juniper itself (updated with Juniper's own updates).

Checking needs fresh package lists: Settings runs `juniper-update-check`
(through pkexec) first, then reads the results here without admin rights.
"""

import os
import re
import shutil
import subprocess

FLATPAK_EXPORTS = ("/var/lib/flatpak/exports/share/applications",
                   os.path.expanduser("~/.local/share/flatpak/exports/share/applications"))
JUNIPER_APPS = {"juniper-settings", "install-juniper", "juniper-wine"}


def _run(args, timeout=60):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def installed_apps():
    """[{id, name, icon (Gio.Icon), kind: apt|flatpak|juniper, package}] for
    every app shown in the Start menu."""
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio

    apps, files = [], {}
    for info in Gio.AppInfo.get_all():
        if not info.should_show():
            continue
        app_id = (info.get_id() or "").removesuffix(".desktop")
        path = info.get_filename() if hasattr(info, "get_filename") else None
        entry = {"id": app_id, "name": info.get_name(), "icon": info.get_icon(),
                 "kind": None, "package": None}
        if any(path and path.startswith(d) for d in FLATPAK_EXPORTS):
            entry.update(kind="flatpak", package=app_id)
        elif app_id in JUNIPER_APPS or app_id.startswith("juniper"):
            entry.update(kind="juniper", package="juniper")
        elif path:
            # Juniper's renamed copies live in /usr/local; the package owns the original
            original = f"/usr/share/applications/{app_id}.desktop"
            files[app_id] = original if path.startswith("/usr/local/") and os.path.exists(original) else path
        apps.append(entry)
    # Juniper's own apps (Settings, the installer...) are one entry: Juniper itself
    if any(a["kind"] == "juniper" for a in apps):
        apps = [a for a in apps if a["kind"] != "juniper"]
        apps.append({"id": "juniper", "name": "Juniper OS (Settings, Start menu and more)",
                     "icon": Gio.ThemedIcon.new("juniper-logo"), "kind": "juniper", "package": "juniper"})
    owners = _owners(list(files.values()))
    for entry in apps:
        if entry["kind"] is None:
            pkg = owners.get(files.get(entry["id"], ""))
            if pkg:
                entry.update(kind="apt", package=pkg)
    return sorted([a for a in apps if a["kind"]], key=lambda a: a["name"].lower())


def _owners(paths):
    """{file: package} using dpkg."""
    if not paths:
        return {}
    out = _run(["dpkg", "-S", *paths])
    owners = {}
    for line in out.splitlines():
        pkg, _, path = line.partition(": ")
        if path:
            owners[path.strip()] = pkg.split(",")[0].split(":")[0].strip()
    return owners


def friendly_version(v):
    """'1:0.5.4.25-2' -> '0.5.4.25' (drop Debian's epoch and packaging number)."""
    if not v:
        return v
    v = v.split(":", 1)[-1]
    return v.rsplit("-", 1)[0] if "-" in v else v


def versions(packages):
    """{package: installed version}"""
    if not packages:
        return {}
    out = _run(["dpkg-query", "-W", "-f=${Package}\\t${Version}\\n", *sorted(set(packages))])
    return dict(line.split("\t", 1) for line in out.splitlines() if "\t" in line)


def apt_updates():
    """{package: (installed version, new version)} from the last check."""
    out = _run(["apt", "list", "--upgradable"])
    ups = {}
    for line in out.splitlines():
        m = re.match(r"^([^/]+)/\S+\s+(\S+)\s+\S+\s+\[upgradable from: ([^\]]+)\]", line)
        if m:
            ups[m[1]] = (m[3], m[2])
    return ups


def flatpak_updates():
    """{flatpak id: new version or ''}"""
    if not shutil.which("flatpak"):
        return {}
    out = _run(["flatpak", "remote-ls", "--updates", "--columns=application,version"], 120)
    ups = {}
    for line in out.splitlines():
        parts = line.split("\t")
        if parts and parts[0] and "." in parts[0]:
            ups[parts[0]] = parts[1] if len(parts) > 1 else ""
    return ups


def flatpak_versions():
    if not shutil.which("flatpak"):
        return {}
    out = _run(["flatpak", "list", "--app", "--columns=application,version"])
    return {p[0]: (p[1] if len(p) > 1 else "") for p in (l.split("\t") for l in out.splitlines()) if p[0]}


def status(apps, juniper_new=""):
    """Add 'installed', 'new' (None if up to date) to each app."""
    apt_ups = apt_updates()
    flat_ups = flatpak_updates()
    vers = versions([a["package"] for a in apps if a["kind"] == "apt"])
    fvers = flatpak_versions()
    try:
        juniper_ver = open("/etc/juniper/version").read().strip()
    except OSError:
        juniper_ver = ""
    for a in apps:
        if a["kind"] == "apt":
            a["installed"] = friendly_version(vers.get(a["package"], ""))
            a["new"] = friendly_version(apt_ups.get(a["package"], (None, None))[1])
        elif a["kind"] == "flatpak":
            a["installed"] = fvers.get(a["package"], "")
            a["new"] = flat_ups.get(a["package"]) if a["package"] in flat_ups else None
            if a["new"] == "":
                a["new"] = "newer version"
        else:
            a["installed"] = juniper_ver
            a["new"] = juniper_new or None
    return apps
