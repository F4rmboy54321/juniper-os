# Juniper OS (beta)

A lightweight, Windows 11-style desktop built on Debian 13, in two editions:

| Edition | For | Looks |
|---|---|---|
| **Juniper** | PCs and laptops (64-bit) | Blue |
| **Orange Juniper** | Orange Pi Zero 3W (and other Orange Pi boards) | Orange |

![Juniper desktop with the Start menu](docs/screenshots/desktop-light.jpg)
![Settings in dark mode](docs/screenshots/settings-dark.jpg)

## Features

- Centered taskbar, Start menu with search, light and dark mode
- Accent colors (blue, orange, green, purple), like Windows 11
- Its own original theme, icons and wallpapers
- **First-boot setup**: asks for your name, username, password, time zone and device name
- **Login screen** showing your name with a password box; the screen **locks itself**
  after a while (Settings → Personalization → Lock screen)
- **Juniper Settings** app (Personalization, Front button, About)
- **Front button** (Orange Juniper): hold to shut down, press for an action you choose
- Windows-style shortcuts: Win = Start, Win+E = Files, Win+D = desktop,
  Win+L = lock, Win+I = Settings, Win+Shift+S = screenshot, Ctrl+Shift+Esc = Task Manager

## Juniper for PCs: the .iso

1. Download the newest `juniper-os-…-amd64.iso` from the **Releases** page of this
   project (on the right side of the project's GitHub page).
2. Write it to a USB stick (8 GB or bigger) with **balenaEtcher** or **Rufus**.
   This erases the stick.
3. Turn **Secure Boot off** in the computer's firmware settings (needed for this beta).
4. Start the computer from the USB stick (usually F12, F9 or Esc at power-on).
5. Pick from the start-up menu:
   - **Try Juniper**: nothing on the computer changes
   - **Install Juniper**: opens the installer
   - Try from memory, safe graphics, check the USB stick, restart, shut down
6. After installing and restarting, Juniper asks for your name and password.

**Building the .iso yourself:** GitHub builds it for you. Open the **Actions**
tab → **Build Juniper ISO** → **Run workflow**. About 30 minutes later the .iso
appears under **Releases**. On a Debian or Ubuntu computer you can also run
`sudo iso/build-iso.sh`.

## Orange Juniper on the Orange Pi

A ready-to-flash Orange Juniper image is coming next. Until then:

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
| `rootfs/usr/local/bin/juniper-settings` | The Settings app |
| `rootfs/usr/local/bin/juniper-firstboot` | First-boot setup (try: `juniper-firstboot --test`) |
| `rootfs/usr/local/bin/juniper-button*` | Front button service and pin finder |
| `phone/` | Phone test setup |
| `.github/workflows/` | Builds the .iso on GitHub |

## Roadmap

- **0.1**: desktop, theme, Settings, front button, phone preview
- **0.2** (now): two editions, accent colors, first-boot setup, login and lock
  screens, PC .iso with start-up menu and installer
- **Next**: ready-to-flash Orange Juniper image for the Zero 3W, Secure Boot support
