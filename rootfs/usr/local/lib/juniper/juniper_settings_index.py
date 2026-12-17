"""Everything you can search for in Settings, used by the Start menu.

Each entry: (title, page or command, extra words people might type, icon).
A page opens with `juniper-settings --page PAGE`; a list is run as a command.
"""

import configparser

SETTINGS = [
    ("Wi-Fi", "connections", "wifi wireless network internet hotspot router password", "network-wireless"),
    ("Bluetooth", "connections", "bluetooth headphones earbuds speaker mouse keyboard pair devices", "bluetooth"),
    ("Ethernet", "connections", "ethernet cable wired lan network internet ip address", "network-wired"),
    ("Display resolution", "display", "screen resolution size monitor pixels", "video-display"),
    ("Refresh rate", "display", "hz hertz refresh rate monitor fps smooth", "video-display"),
    ("Screen orientation", "display", "rotate rotation portrait landscape flip", "video-display"),
    ("Multiple displays", "display", "second monitor extend duplicate mirror projector main display", "video-display"),
    ("Brightness", "display", "brightness dim bright screen laptop", "display-brightness"),
    ("Night light", "display", "night light warm blue light eyes evening", "video-display"),
    ("Scale", "display", "scale zoom hidpi 4k bigger everything", "video-display"),
    ("Dark mode", "personalization", "dark light mode theme colors black white", "preferences-desktop-theme"),
    ("Accent color", "personalization", "accent color colour theme highlight", "preferences-desktop-theme"),
    ("Background", "personalization", "wallpaper background picture desktop photo image", "preferences-desktop-wallpaper"),
    ("Text size", "personalization", "text size font bigger smaller larger read zoom dpi", "preferences-desktop-font"),
    ("Taskbar alignment", "personalization", "taskbar center left start button position", "preferences-desktop"),
    ("Lock screen", "personalization", "lock screen timeout idle password sleep minutes", "system-lock-screen"),
    ("Mouse", "cursor", "mouse pointer speed sensitivity buttons left handed primary button double click", "input-mouse"),
    ("Touchpad", "cursor", "touchpad trackpad tap to click scroll laptop", "input-touchpad"),
    ("Scroll direction", "cursor", "natural scrolling reverse scroll direction wheel", "input-mouse"),
    ("Cursor size", "cursor", "cursor pointer size big large arrow", "input-mouse"),
    ("Language", "language", "language translate english spanish french german", "preferences-desktop-locale"),
    ("Region and formats", "language", "region country date format currency numbers", "preferences-desktop-locale"),
    ("Time zone", "language", "time zone clock city", "preferences-system-time"),
    ("Date and time", "language", "date time clock 24 hour 12 hour automatic sync", "preferences-system-time"),
    ("Keyboard layout", "language", "keyboard layout input typing qwerty azerty", "input-keyboard"),
    ("About this device", "about", "about version system info memory ram storage disk processor cpu specs", "help-about"),
    ("Sound", ["pavucontrol"], "sound audio volume speakers headphones microphone mic output input", "audio-speakers"),
    ("Default apps", ["xfce4-mime-settings"], "default apps applications open with browser file types", "preferences-desktop-default-applications"),
]

BUTTON_SETTING = ("Front button", "button",
                  "front button power button press hold gpio case", "input-keyboard")


def all_settings():
    items = list(SETTINGS)
    cp = configparser.ConfigParser()
    cp.read("/etc/juniper/edition.conf")
    if cp.get("edition", "id", fallback="juniper") == "orange":
        items.append(BUTTON_SETTING)
    return items


def command_for(target):
    return target if isinstance(target, list) else ["juniper-settings", "--page", target]
