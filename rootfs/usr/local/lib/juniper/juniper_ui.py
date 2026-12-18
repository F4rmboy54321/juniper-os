"""Shared GTK pieces for Juniper apps: Wi-Fi list, Bluetooth list, Ethernet
status and sound controls. Used by the taskbar popups (juniper-flyout),
Settings (juniper-settings) and first-boot setup (juniper-firstboot).
"""

import shutil
import subprocess
import threading

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

import juniper_audio as audio  # noqa: E402
import juniper_net as net  # noqa: E402

CSS = b"""
.j-section-title { font-weight: 600; font-size: 11pt; }
.j-dim { color: @j_fg_dim; font-size: 9pt; }
.j-error { color: #c42b1c; font-size: 9pt; }
list.j-list, .j-list { background-color: transparent; }
.j-list row { border-radius: 6px; padding: 6px 8px; margin: 1px 0; }
.j-list row:hover { background-color: @j_hover; }
.j-list row.j-active { background-color: @j_hover; }
.j-list row:selected { background-color: @j_hover; color: @j_fg; }
.j-list row:selected label { color: @j_fg; }
button.j-icon-button { padding: 4px; min-width: 24px; min-height: 24px; }
.js-tabs button {
  border-radius: 99px; padding: 3px 16px; margin-right: 6px;
  background-image: none; background-color: transparent; border: 1px solid @j_border;
}
.js-tabs button:checked {
  background-image: none; background-color: @j_accent; color: @j_accent_fg; border-color: @j_accent;
}
.js-tabs button:checked label { color: @j_accent_fg; }
.js-tabs button:hover:not(:checked) { background-color: @j_hover; }
button.j-link { padding: 3px 6px; }
button.j-link label { color: @j_accent; }
button.j-link:hover label { text-decoration: underline; }
entry.js-settings-search { border-radius: 99px; padding: 4px 14px; min-height: 26px; }
.js-settings-top { border-bottom: 1px solid @j_border; }
"""


def install_css(widget):
    css = Gtk.CssProvider()
    css.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(widget.get_screen(), css,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def background(work, done=None):
    """Run work() in a thread, then done(result) back on the GTK thread."""
    def runner():
        try:
            result = work()
        except Exception as e:      # never leave a spinner spinning forever
            result = e
        if done:
            GLib.idle_add(done, result)
    threading.Thread(target=runner, daemon=True).start()


def refresh_taskbar():
    """Ask the taskbar's sound and network icons to update right away."""
    if shutil.which("xfce4-panel"):
        for plugin in ("genmon-10", "genmon-13"):
            subprocess.Popen(["xfce4-panel", f"--plugin-event={plugin}:refresh:bool:true"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _label(text, cls=None, xalign=0, ellipsize=True):
    lb = Gtk.Label(label=text, xalign=xalign)
    if ellipsize:
        lb.set_ellipsize(Pango.EllipsizeMode.END)
    if cls:
        lb.get_style_context().add_class(cls)
    return lb


def _icon(name, size=20):
    img = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.LARGE_TOOLBAR)
    img.set_pixel_size(size)
    return img


def _header(title, extra=None):
    hb = Gtk.Box(spacing=8)
    hb.pack_start(_label(title, "j-section-title"), True, True, 0)
    if extra:
        for w in extra:
            w.set_valign(Gtk.Align.CENTER)
            hb.pack_end(w, False, False, 0)
    return hb


def _icon_button(icon, tooltip):
    b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
    b.set_relief(Gtk.ReliefStyle.NONE)
    b.set_tooltip_text(tooltip)
    b.get_style_context().add_class("j-icon-button")
    return b


class _Row(Gtk.ListBoxRow):
    """A list row with an icon, two lines of text and hidden action area."""

    def __init__(self, icon, title, subtitle):
        super().__init__()
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        top = Gtk.Box(spacing=10)
        self.image = _icon(icon)
        top.pack_start(self.image, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        text.pack_start(_label(title), False, False, 0)
        self.sub = _label(subtitle, "j-dim")
        text.pack_start(self.sub, False, False, 0)
        top.pack_start(text, True, True, 0)
        outer.pack_start(top, False, False, 0)
        self.revealer = Gtk.Revealer()
        self.actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.actions.set_margin_start(30)
        self.revealer.add(self.actions)
        outer.pack_start(self.revealer, False, False, 0)
        self.add(outer)

    def toggle(self):
        show = not self.revealer.get_reveal_child()
        self.revealer.set_reveal_child(show)
        if show:
            # put the cursor in the password box, if there is one
            for w in self.actions.get_children():
                if isinstance(w, Gtk.Entry):
                    w.grab_focus()
                    break


# ===================================================================== Wi-Fi
class WifiPanel(Gtk.Box):
    """Wi-Fi on/off switch and a list of networks to join."""

    def __init__(self, compact=True, max_rows=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.compact = compact
        self.max_rows = max_rows
        self.busy = False
        self.switch = Gtk.Switch()
        self.switch_handler = self.switch.connect("notify::active", self.on_switch)
        self.spinner = Gtk.Spinner()
        self.refresh_btn = _icon_button("view-refresh-symbolic", "Look for networks again")
        self.refresh_btn.connect("clicked", lambda *_: self.refresh(rescan=True))
        self.pack_start(_header("Wi-Fi", [self.switch, self.refresh_btn, self.spinner]), False, False, 0)
        self.status = _label("", "j-dim", ellipsize=False)
        self.status.set_line_wrap(True)
        self.pack_start(self.status, False, False, 0)
        self.list = Gtk.ListBox()
        self.list.get_style_context().add_class("j-list")
        self.list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.list.set_activate_on_single_click(True)
        self.list.connect("row-activated", lambda _l, row: row.toggle())
        self.pack_start(self.list, False, False, 0)
        if not compact:
            hidden = Gtk.Button(label="Join a hidden network…")
            hidden.set_halign(Gtk.Align.START)
            hidden.connect("clicked", self.on_hidden)
            self.pack_start(hidden, False, False, 4)
        self.set_status("Looking for networks…")

    def set_status(self, text, error=False):
        self.status.set_text(text)
        ctx = self.status.get_style_context()
        (ctx.add_class if error else ctx.remove_class)("j-error")
        self.status.set_visible(bool(text))

    def refresh(self, rescan=False):
        if self.busy:
            return
        self.busy = True
        self.spinner.start()

        def work():
            if not net.has_networkmanager():
                return None
            dev = net.wifi_device()
            on = net.wifi_enabled()
            problem = net.wifi_problem(dev) if dev else None
            nets = net.wifi_networks(rescan) if dev and on and not problem else []
            return dev, on, nets, problem

        background(work, self.show_networks)

    def show_networks(self, result):
        self.busy = False
        self.spinner.stop()
        for child in self.list.get_children():
            self.list.remove(child)
        if result is None or isinstance(result, Exception):
            self.switch.set_visible(False)
            self.refresh_btn.set_visible(False)
            self.set_status("Wi-Fi settings aren't available on this device.")
            return
        dev, on, nets, problem = result
        self.switch.handler_block(self.switch_handler)
        self.switch.set_active(on)
        self.switch.handler_unblock(self.switch_handler)
        self.switch.set_visible(dev is not None)
        self.refresh_btn.set_visible(dev is not None and on)
        if dev is None:
            self.set_status("No Wi-Fi adapter was found.")
            return
        if problem:
            self.set_status(problem, error=True)
            return
        if not on:
            self.set_status("Wi-Fi is turned off.")
            return
        self.set_status("" if nets else "No networks found nearby. Press \u21bb to look again.")
        for n in nets[: self.max_rows] if self.max_rows else nets:
            self.list.add(self.make_row(n))
        self.list.show_all()
        for row in self.list.get_children():
            row.revealer.set_reveal_child(False)

    def make_row(self, n):
        if n["active"]:
            sub = "Connected" + (", secured" if n["secure"] else "")
        else:
            sub = ("Saved, " if n["known"] else "") + ("Secured" if n["secure"] else "Open")
        row = _Row(net.signal_icon(n["signal"]), n["ssid"], sub)
        if n["active"]:
            row.get_style_context().add_class("j-active")
        buttons = Gtk.Box(spacing=6)
        if n["active"]:
            b = Gtk.Button(label="Disconnect")
            b.connect("clicked", lambda *_: self.act(net.disconnect_wifi, "Disconnecting…"))
            buttons.pack_end(b, False, False, 0)
        else:
            pw = None
            if n["secure"] and not n["known"]:
                pw = Gtk.Entry(visibility=False, placeholder_text="Network password",
                               input_purpose=Gtk.InputPurpose.PASSWORD)
                pw.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic")
                pw.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, "Show password")
                pw.connect("icon-press", lambda e, *_: e.set_visibility(not e.get_visibility()))
                row.actions.pack_start(pw, False, False, 0)
            b = Gtk.Button(label="Connect")
            b.get_style_context().add_class("suggested-action")

            def connect(*_a, ssid=n["ssid"], entry=pw):
                if entry is not None and not entry.get_text():
                    self.set_status("Type the network's password first.", error=True)
                    entry.grab_focus()
                    return
                password = entry.get_text() if entry is not None else None
                self.act(lambda: net.connect_wifi(ssid, password), f"Connecting to {ssid}…")

            b.connect("clicked", connect)
            if pw is not None:
                pw.connect("activate", connect)
            buttons.pack_end(b, False, False, 0)
        if n["known"] and not self.compact:
            f = Gtk.Button(label="Forget")
            f.connect("clicked", lambda *_a, s=n["ssid"]: self.act(lambda: net.forget_wifi(s), "Forgetting…"))
            buttons.pack_end(f, False, False, 0)
        row.actions.pack_start(buttons, False, False, 0)
        return row

    def act(self, func, message):
        self.set_status(message)
        self.spinner.start()

        def done(result):
            self.spinner.stop()
            if isinstance(result, tuple):
                ok, msg = result
                self.set_status(msg, error=not ok)
                if not ok:
                    return
            refresh_taskbar()
            GLib.timeout_add(1500, lambda: self.refresh() or False)

        background(func, done)

    def on_switch(self, switch, _p):
        on = switch.get_active()
        self.set_status("Turning Wi-Fi on…" if on else "Turning Wi-Fi off…")
        background(lambda: net.set_wifi_enabled(on),
                   lambda _r: (refresh_taskbar(), GLib.timeout_add(2500 if on else 300,
                                                                    lambda: self.refresh() or False)))

    def on_hidden(self, button):
        dlg = Gtk.Dialog(title="Join a hidden network", transient_for=button.get_toplevel(), modal=True)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Connect", Gtk.ResponseType.OK)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_border_width(16)
        name = Gtk.Entry(placeholder_text="Network name (SSID)")
        pw = Gtk.Entry(visibility=False, placeholder_text="Password (leave empty if open)")
        box.add(name)
        box.add(pw)
        dlg.show_all()
        if dlg.run() == Gtk.ResponseType.OK and name.get_text().strip():
            ssid, password = name.get_text().strip(), pw.get_text() or None
            self.act(lambda: net.connect_wifi(ssid, password, hidden=True), f"Connecting to {ssid}…")
        dlg.destroy()


# ================================================================== Ethernet
class EthernetPanel(Gtk.Box):
    """Shows the wired connection when there is one; hides itself otherwise."""

    def __init__(self, always=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.always = always
        self.set_no_show_all(not always)
        self.pack_start(_header("Ethernet"), False, False, 0)
        row = Gtk.Box(spacing=10)
        row.set_margin_start(8)
        row.pack_start(_icon("network-wired-symbolic"), False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.name = _label("Ethernet")
        self.sub = _label("Connected", "j-dim")
        text.pack_start(self.name, False, False, 0)
        text.pack_start(self.sub, False, False, 0)
        row.pack_start(text, True, True, 0)
        self.pack_start(row, False, False, 0)
        for w in self.get_children():
            w.show_all()

    def refresh(self):
        def work():
            d = net.connected_ethernet()
            return (d, net.ip_address(d["device"])) if d else None

        def done(result):
            if result and not isinstance(result, Exception):
                d, ip = result
                self.name.set_text(d["connection"] or "Ethernet")
                self.sub.set_text("Connected" + (f" \u00b7 {ip}" if ip else ""))
                self.show()
            elif self.always:
                self.name.set_text("Ethernet")
                self.sub.set_text("Not connected. Plug in a network cable to use it.")
            else:
                self.hide()

        background(work, done)


# ================================================================= Bluetooth
class BluetoothPanel(Gtk.Box):
    def __init__(self, compact=True):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.compact = compact
        self.switch = Gtk.Switch()
        self.switch_handler = self.switch.connect("notify::active", self.on_switch)
        self.spinner = Gtk.Spinner()
        self.pack_start(_header("Bluetooth", [self.switch, self.spinner]), False, False, 0)
        self.status = _label("", "j-dim", ellipsize=False)
        self.status.set_line_wrap(True)
        self.pack_start(self.status, False, False, 0)
        self.list = Gtk.ListBox()
        self.list.get_style_context().add_class("j-list")
        self.list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.list.connect("row-activated", lambda _l, row: row.toggle())
        self.pack_start(self.list, False, False, 0)
        self.add_btn = Gtk.Button(label="Add a device")
        self.add_btn.set_halign(Gtk.Align.START)
        self.add_btn.connect("clicked", self.on_scan)
        self.pack_start(self.add_btn, False, False, 2)
        self.found = Gtk.ListBox()
        self.found.get_style_context().add_class("j-list")
        self.found.set_selection_mode(Gtk.SelectionMode.NONE)
        self.found.connect("row-activated", lambda _l, row: row.toggle())
        self.pack_start(self.found, False, False, 0)

    def set_status(self, text, error=False):
        self.status.set_text(text)
        ctx = self.status.get_style_context()
        (ctx.add_class if error else ctx.remove_class)("j-error")
        self.status.set_visible(bool(text))

    def refresh(self):
        self.spinner.start()

        def work():
            if not net.bt_available():
                return net.bt_problem() or None
            on = net.bt_powered()
            return on, (net.bt_devices() if on else [])

        background(work, self.show_devices)

    def show_devices(self, result):
        self.spinner.stop()
        for child in self.list.get_children():
            self.list.remove(child)
        if result is None or isinstance(result, (Exception, str)):
            self.switch.set_visible(False)
            self.add_btn.set_visible(False)
            self.set_status(result if isinstance(result, str) else "No Bluetooth adapter was found.",
                            error=isinstance(result, str))
            return
        on, devs = result
        self.switch.handler_block(self.switch_handler)
        self.switch.set_active(on)
        self.switch.handler_unblock(self.switch_handler)
        self.switch.set_visible(True)
        self.add_btn.set_visible(on)
        if not on:
            self.set_status("Bluetooth is turned off.")
            self.found.hide()
            return
        self.set_status("" if devs else "No devices paired yet.")
        for d in sorted(devs, key=lambda d: not d["connected"]):
            row = _Row(net.bt_icon(d["icon"]), d["name"], "Connected" if d["connected"] else "Paired")
            if d["connected"]:
                row.get_style_context().add_class("j-active")
            buttons = Gtk.Box(spacing=6)
            if d["connected"]:
                b = Gtk.Button(label="Disconnect")
                b.connect("clicked", lambda *_a, m=d["mac"]: self.act(lambda: net.bt_disconnect(m), "Disconnecting…"))
            else:
                b = Gtk.Button(label="Connect")
                b.get_style_context().add_class("suggested-action")
                b.connect("clicked", lambda *_a, m=d["mac"]: self.act(lambda: net.bt_connect(m), "Connecting…"))
            buttons.pack_end(b, False, False, 0)
            r = Gtk.Button(label="Remove")
            r.connect("clicked", lambda *_a, m=d["mac"]: self.act(lambda: net.bt_remove(m), "Removing…"))
            buttons.pack_end(r, False, False, 0)
            row.actions.pack_start(buttons, False, False, 0)
            self.list.add(row)
        self.list.show_all()
        for row in self.list.get_children():
            row.revealer.set_reveal_child(False)

    def act(self, func, message):
        self.set_status(message)
        self.spinner.start()

        def done(result):
            self.spinner.stop()
            ok = result[0] if isinstance(result, tuple) else bool(result) and not isinstance(result, Exception)
            self.set_status("" if ok else "That didn't work. Make sure the device is on and nearby.",
                            error=not ok)
            self.refresh()

        background(func, done)

    def on_switch(self, switch, _p):
        on = switch.get_active()
        self.set_status("Turning Bluetooth on…" if on else "Turning Bluetooth off…")
        background(lambda: net.bt_set_power(on), lambda _r: self.refresh())

    def on_scan(self, _b):
        self.add_btn.set_sensitive(False)
        self.set_status("Looking for devices… Put your device in pairing mode.")
        self.spinner.start()

        def done(found):
            self.spinner.stop()
            self.add_btn.set_sensitive(True)
            for child in self.found.get_children():
                self.found.remove(child)
            if isinstance(found, Exception) or not found:
                self.set_status("No new devices found. Make sure yours is in pairing mode and try again.")
                return
            self.set_status("Pick a device to pair with:")
            for d in found:
                row = _Row("bluetooth", d["name"], d["mac"])
                b = Gtk.Button(label="Pair")
                b.get_style_context().add_class("suggested-action")
                b.set_halign(Gtk.Align.END)
                b.connect("clicked", lambda *_a, m=d["mac"]: self.act(lambda: net.bt_pair(m),
                                                                      "Pairing… Confirm on the device if it asks."))
                row.actions.pack_start(b, False, False, 0)
                self.found.add(row)
            self.found.show_all()
            for row in self.found.get_children():
                row.revealer.set_reveal_child(False)

        background(lambda: net.bt_scan(10), done)


# ===================================================================== sound
class VolumePanel(Gtk.Box):
    """Volume slider, mute button and device picker for speakers or the mic."""

    def __init__(self, kind="sink"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.kind = kind
        self.updating = False
        title = "Sound output" if kind == "sink" else "Microphone"
        self.pack_start(_header(title), False, False, 0)
        row = Gtk.Box(spacing=8)
        self.mute = _icon_button(audio.volume_icon(50, False, kind),
                                 "Mute" if kind == "sink" else "Mute the microphone")
        self.mute.connect("clicked", self.on_mute)
        row.pack_start(self.mute, False, False, 0)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.connect("value-changed", self.on_scale)
        row.pack_start(self.scale, True, True, 0)
        self.value = Gtk.Label(label="0")
        self.value.set_width_chars(3)
        row.pack_start(self.value, False, False, 0)
        self.pack_start(row, False, False, 0)
        self.devices = Gtk.ComboBoxText()
        self.devices_handler = self.devices.connect("changed", self.on_device)
        self.pack_start(self.devices, False, False, 0)
        self.status = _label("", "j-dim")
        self.pack_start(self.status, False, False, 0)
        self.muted = False

    def refresh(self):
        def work():
            if not audio.available():
                return None
            devs = audio.outputs() if self.kind == "sink" else audio.inputs()
            return devs, audio.default(self.kind), audio.get_volume(self.kind)

        background(work, self.show)

    def show(self, result):
        self.updating = True
        if result is None or isinstance(result, Exception):
            self.status.set_text("No sound device was found.")
            self.scale.set_sensitive(False)
            self.mute.set_sensitive(False)
            self.devices.set_visible(False)
            self.updating = False
            return
        devs, current, (pct, muted) = result
        self.muted = muted
        self.scale.set_value(min(pct, 100))
        self.value.set_text(str(pct))
        self.mute.set_image(Gtk.Image.new_from_icon_name(audio.volume_icon(pct, muted, self.kind),
                                                         Gtk.IconSize.BUTTON))
        self.devices.handler_block(self.devices_handler)
        self.devices.remove_all()
        for d in devs:
            self.devices.append(d["name"], d["description"])
        self.devices.set_active_id(current)
        self.devices.handler_unblock(self.devices_handler)
        self.devices.set_visible(bool(devs))
        if not devs:
            self.status.set_text("No microphone was found." if self.kind == "source"
                                 else "No speakers or headphones were found.")
        else:
            self.status.set_text("")
        self.status.set_visible(bool(self.status.get_text()))
        self.updating = False

    def on_scale(self, scale):
        if self.updating:
            return
        pct = int(scale.get_value())
        self.value.set_text(str(pct))
        audio.set_volume(pct, self.kind)
        if self.muted and pct > 0:
            audio.set_mute(False, self.kind)
            self.muted = False
        self.mute.set_image(Gtk.Image.new_from_icon_name(audio.volume_icon(pct, self.muted, self.kind),
                                                         Gtk.IconSize.BUTTON))
        refresh_taskbar()

    def on_mute(self, _b):
        self.muted = not self.muted
        audio.set_mute(self.muted, self.kind)
        pct = int(self.scale.get_value())
        self.mute.set_image(Gtk.Image.new_from_icon_name(audio.volume_icon(pct, self.muted, self.kind),
                                                         Gtk.IconSize.BUTTON))
        refresh_taskbar()

    def on_device(self, combo):
        name = combo.get_active_id()
        if name and not self.updating:
            background(lambda: audio.set_default(self.kind, name),
                       lambda _r: (self.refresh(), refresh_taskbar()))


# ============================================================== extra apps
class AppPicker(Gtk.Box):
    """Checklist of extra recommended apps with sizes and a Select all button.
    Nothing is selected to start with."""

    def __init__(self, show_installed=True):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        import juniper_extra_apps as extra
        self.extra = extra
        self.checks = {}
        top = Gtk.Box(spacing=8)
        self.summary = _label("Nothing selected", "j-dim")
        top.pack_start(self.summary, True, True, 0)
        self.all_btn = Gtk.Button(label="Select all")
        self.all_btn.connect("clicked", self.on_all)
        top.pack_end(self.all_btn, False, False, 0)
        self.pack_start(top, False, False, 0)
        self.list = Gtk.ListBox()
        self.list.get_style_context().add_class("j-list")
        self.list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.list.connect("row-activated", lambda _l, row: row.check.get_sensitive()
                          and row.check.set_active(not row.check.get_active()))
        theme = Gtk.IconTheme.get_default()
        for app in extra.available_apps():
            done = show_installed and extra.installed(app)
            broken = done and bool(extra.missing_parts(app))
            if broken:
                done = False          # installed but missing parts: offer a repair
            row = Gtk.ListBoxRow()
            hb = Gtk.Box(spacing=12)
            check = Gtk.CheckButton()
            check.set_valign(Gtk.Align.CENTER)
            check.connect("toggled", lambda *_: self.update())
            row.check = check
            hb.pack_start(check, False, False, 0)
            icon = app["icon"] if theme.has_icon(app["icon"]) else "application-x-executable"
            hb.pack_start(_icon(icon, 32), False, False, 0)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            name = Gtk.Box(spacing=8)
            name.pack_start(_label(app["name"]), False, False, 0)
            size_text = extra.format_size(app["size"])
            if app.get("shared"):
                name_, mb = extra.SHARED[app["shared"]]
                size_text += f" (+ {extra.format_size(mb)} shared by LibreOffice apps, counted once)"
            if broken:
                size_text = "Installed, but missing some parts. Tick it to repair"
            size = _label("Installed" if done else size_text, "j-dim")
            name.pack_start(size, False, False, 0)
            text.pack_start(name, False, False, 0)
            text.pack_start(_label(app["description"], "j-dim"), False, False, 0)
            hb.pack_start(text, True, True, 0)
            row.add(hb)
            if done:
                check.set_active(True)
                check.set_sensitive(False)
            else:
                self.checks[app["id"]] = (check, app)
            self.list.add(row)
        self.pack_start(self.list, False, False, 0)
        self.update()

    def selected(self):
        return [aid for aid, (c, _a) in self.checks.items() if c.get_active()]

    def update(self):
        chosen = [a for aid, (c, a) in self.checks.items() if c.get_active()]
        if chosen:
            total = self.extra.total_size(chosen)
            self.summary.set_text(f"{len(chosen)} selected, about {self.extra.format_size(total)}")
        else:
            self.summary.set_text("Nothing selected")
        everything = bool(self.checks) and len(chosen) == len(self.checks)
        self.all_btn.set_label("Deselect all" if everything else "Select all")
        self.all_btn.set_sensitive(bool(self.checks))

    def on_all(self, _b):
        select = self.all_btn.get_label() == "Select all"
        for c, _a in self.checks.values():
            c.set_active(select)
