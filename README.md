# Juniper OS (beta)

A lightweight, Windows 11-style desktop built on Debian, made for the
**Orange Pi Zero 3W** (4 GB). It also runs on an Android phone for testing.

- Centered taskbar, Start menu with search, light and dark mode
- Its own original theme, icons and wallpapers
- **Front button**: hold to shut down, press for an action you choose in Settings
- **Juniper Settings** app (Personalization, Front button, About)
- Windows-style shortcuts: Win = Start, Win+E = Files, Win+D = desktop,
  Win+L = lock, Win+I = Settings, Win+Shift+S = screenshot, Ctrl+Shift+Esc = Task Manager

![Juniper desktop with the Start menu](docs/screenshots/desktop-light.jpg)
![Settings in dark mode](docs/screenshots/settings-dark.jpg)

## Install on the Orange Pi (version 0.1)

1. Flash Orange Pi's official **Debian** image for the Zero 3W onto your microSD
   card (from orangepi.org > Zero 3W > Downloads; any Debian version works,
   Trixie or Bookworm). Start the Pi and connect it to the internet.
2. Open a terminal and run:
   ```
   sudo apt install -y git
   git clone https://github.com/F4rmboy54321/juniper-os
   cd juniper-os
   sudo ./juniper-setup.sh
   sudo reboot
   ```
3. Find your front button: `sudo juniper-button-finder`, press the button a few
   times, then put the `chip` and `line` it prints into `/etc/juniper/button.conf`
   (`sudo mousepad /etc/juniper/button.conf`) and restart.

## Try it on an Android phone

See [`phone/juniper-phone.sh`](phone/juniper-phone.sh). In short: install
**Termux** and **Termux:X11** (from F-Droid / GitHub, not the Play Store), then
in Termux:
```
pkg upgrade -y
pkg install -y git
git clone https://github.com/F4rmboy54321/juniper-os
bash juniper-os/phone/juniper-phone.sh
juniper
```

## What's in here

| Path | What it is |
|---|---|
| `juniper-setup.sh` | Turns Debian into Juniper OS |
| `theme/` | Juniper-Light / Juniper-Dark theme sources (window buttons are drawn by `make-xfwm4-theme.py`) |
| `rootfs/` | Files copied onto the system: settings defaults, apps, icons, wallpapers |
| `rootfs/usr/local/bin/juniper-button` | Front button service |
| `rootfs/usr/local/bin/juniper-button-finder` | Finds which GPIO pin the button uses |
| `rootfs/usr/local/bin/juniper-settings` | The Settings app |
| `rootfs/usr/local/bin/juniper-boot-menu` | The USB start-up menu (try it: `juniper-boot-menu --preview`) |
| `phone/` | Phone test setup |

## Roadmap

- **0.1** (now): setup script, desktop, theme, Settings, front button, phone preview
- **0.2**: bootable USB live image with the start-up menu, and an installer that
  copies Juniper to the microSD card. The Zero 3W can't start from USB by itself
  (its chip boots from microSD, SPI flash or UFS), so a small boot helper on
  the microSD card will hand over to the USB stick.
- Later: your ideas!
