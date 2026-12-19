# Juniper OS (beta)

A lightweight, Windows 11-style desktop built on Debian 13, in two editions:

| Edition | For | Looks |
|---|---|---|
| **Juniper** | PCs and laptops (64-bit) | Blue |
| **Orange Juniper** | Orange Pi Zero 3W (and other Orange Pi boards) | Orange |

![Juniper desktop with the Start menu](docs/screenshots/desktop-light.jpg)
![Start menu search with Best match, Apps and Settings tabs](docs/screenshots/start-search.jpg)
![Wi-Fi and Bluetooth quick settings](docs/screenshots/quick-settings.jpg)
![Settings: Home](docs/screenshots/settings-home.jpg)
![First-boot setup: extra apps](docs/screenshots/setup-extra-apps.jpg)

## Features

- **Taskbar like Windows 11**: centered, pinned apps get a line under them when
  they're open (unpinned apps appear as new icons), sound and network icons,
  and on laptops the battery with its percentage (hover for time left)
- **Quick settings**: click the network icon for Ethernet, Wi-Fi and Bluetooth;
  click the speaker for volume, speakers/headphones and microphone
- **Start menu**: pinned apps, All apps, Recommended files, and search with
  **Best match / Apps / Settings** tabs. Right-click an app to pin it to Start or
  the taskbar
- **Settings** with a search bar at the top and a **Home** page (the setting you
  changed last, plus two recommended ones): Connections (Wi-Fi, Ethernet, Bluetooth), Display (resolution,
  refresh rate, orientation, multiple screens, scale, brightness, night light),
  Personalization (mode, accent color, wallpaper, **text size**, taskbar, lock
  screen), Cursor controls (mouse, touchpad, scroll direction, cursor size),
  **Power & battery** (power mode, energy saver, screen and sleep times, lid and
  power button), **Apps** (Windows programs, recommended apps, default and
  startup apps, and an Updates tab to check and update every app), Language & region (language, formats, time zone, clock,
  keyboard), **Updates & drivers** (check now, last checked, automatic checks every day,
  week, month or your own schedule; **update from a Juniper .iso file or USB
  stick** without wiping anything; asks to **restart now or later** when an update
  (a new kernel, drivers or core system parts) needs it; a Drivers tab for Wi-Fi, Ethernet,
  Bluetooth, graphics and sound), About. Many pages end with "Related settings"
  links that jump straight to the setting you were probably looking for
- **Languages**: Juniper's own Settings, Start menu, taskbar pop-ups and setup are
  translated into **Spanish, French, German, Portuguese and Russian**; changing the
  language also gets language packs for Firefox, LibreOffice and spell checking
- Light and dark mode, accent colors (blue, orange, green, purple)
- **First-boot setup**: mouse and touchpad, optional Wi-Fi, time zone, your name,
  username, password, device name, Windows programs (add now or later) and
  **extra apps you might like** (Steam, Chromium, Heroic, Discord, VLC,
  LibreOffice and more; nothing is ticked unless you choose)
- **Login screen** showing your name with a password box; the screen **locks
  itself** after a while
- **Windows programs (.exe, .msi)** on 64-bit PCs: add support during setup, in
  Settings > Apps, or simply open an .exe and Juniper offers to add it
- **Front button** (Orange Juniper only): hold to shut down, press for an action
  you choose
- Windows-style shortcuts: Win = Start, Win+E = Files, Win+D = desktop,
  Win+L = lock, Win+I = Settings, Win+A = quick settings, Win+Shift+S = screenshot,
  Ctrl+Shift+Esc = Task Manager, volume keys (one small pop-up, like brightness)

## Juniper for PCs: the .iso

1. Download the newest `juniper-os-…-amd64.iso` from the **Releases** page of this
   project (on the right side of the project's GitHub page).
2. Write it to a USB stick (8 GB or bigger) with **balenaEtcher** or **Rufus**
   (in Rufus, pick "DD image" mode if it asks). This erases the stick.
3. Start the computer from the USB stick (usually F12, F9 or Esc at power-on).
   Secure Boot can stay on.
4. Pick from the start-up menu:
   - **Try Juniper**: nothing on the computer changes
   - **Install Juniper**: opens the installer
   - Try from memory, safe graphics, check the USB stick, restart, shut down
5. After installing and restarting, Juniper asks for your name and password.

**Building the .iso yourself:** GitHub builds it for you. Open the **Actions**
tab → **Build Juniper ISO** → **Run workflow**. About 30 minutes later the .iso
appears under **Releases**. On a Debian or Ubuntu computer you can also run
`sudo iso/build-iso.sh`.

## Orange Juniper on the Orange Pi

Orange Juniper is on hold while the PC edition gets finished; it will then catch
up with all of the features above. Until then you can try the current version:

1. Flash Orange Pi's official **Debian** image for the Zero 3W onto your microSD
   card and start the Pi with internet.
2. In a terminal:
   ```
   sudo apt install -y git
   git clone https://github.com/F4rmboy54321/juniper-os
   cd juniper-os
   sudo ./juniper-setup.sh
   sudo reboot
   ```
   (It detects the Orange Pi and picks the orange edition by itself.)
3. Find your front button: `sudo juniper-button-finder`, press the button a few
   times, then put the `chip` and `line` it prints into `/etc/juniper/button.conf`.

## Try it on an Android phone

Install **Termux** and **Termux:X11** (from F-Droid / GitHub, not the Play Store),
then in Termux:
```
pkg upgrade -y
pkg install -y git
git clone https://github.com/F4rmboy54321/juniper-os
bash juniper-os/phone/juniper-phone.sh
juniper
```
Turn the phone sideways (landscape) for the best view.

## What's in here

| Path | What it is |
|---|---|
| `juniper-setup.sh` | Turns Debian into Juniper (`--edition`, `--image`, `--phone`) |
| `iso/` | .iso builder, start-up menu (`grub.cfg`) and installer settings (`calamares/`) |
| `theme/` | Theme sources, accent colors, window buttons and artwork generators |
| `rootfs/` | Files copied onto the system: settings, apps, icons, wallpapers |
| `rootfs/usr/local/lib/juniper/juniper_settings_main.py` | The Settings app (`juniper-settings` starts it) |
| `rootfs/usr/local/lib/juniper/juniper_start_menu_main.py` | The Start menu |
| `rootfs/usr/local/lib/juniper/juniper_flyout_main.py` | Network and sound quick settings |
| `rootfs/usr/local/lib/juniper/` | Shared code: Wi-Fi, Bluetooth, sound, settings search |
| `rootfs/usr/local/bin/juniper-firstboot` | First-boot setup (try: `juniper-firstboot --test`) |
| `rootfs/usr/local/bin/juniper-button*` | Front button service and pin finder |
| `phone/` | Phone test setup |
| `.github/workflows/` | Builds the .iso on GitHub |

## Roadmap

- **0.1**: desktop, theme, Settings, front button, phone preview
- **0.2**: two editions, accent colors, first-boot setup, login and lock
  screens, PC .iso with start-up menu and installer
- **0.3**: new taskbar, quick settings, new Start menu with search tabs,
  Connections, Display, Cursor controls and Language & region settings, text
  size, Wi-Fi in first-boot setup, Windows programs, Secure Boot, laptop battery
- **0.4** (now, 0.4.8): Settings Home page and top search bar, Power & battery, Apps and
  Updates pages, battery percentage on the taskbar, scroll direction choice,
  Windows programs added only when wanted, mouse/touchpad and extra apps in
  first-boot setup, Drivers tab, app updates, update from an .iso or USB stick,
  translations (including Russian), a single volume pop-up, "Restart now or later"
  after updates that need a restart, working Display settings with "Keep changes or
  Revert" (goes back by itself after 15 seconds)
- **Next**: polish the PC edition, then bring Orange Juniper up to date and make a
  ready-to-flash image for the Zero 3W
