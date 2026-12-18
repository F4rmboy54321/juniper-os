#!/usr/bin/python3
"""Juniper taskbar popups (Windows 11 style "quick settings").

    juniper-flyout network   Ethernet, Wi-Fi and Bluetooth
    juniper-flyout audio     volume, speakers and microphone

Clicking the taskbar icon again closes the popup. It also closes when you
click somewhere else or press Esc.
"""

import os
import signal
import subprocess
import sys
import time

sys.path.insert(0, "/usr/local/lib/juniper")
import gi  # noqa: E402
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

import juniper_ui as ui  # noqa: E402
import juniper_i18n  # noqa: E402

juniper_i18n.install(Gtk)

RUN = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/juniper-{os.getuid()}"
PIDFILE = os.path.join(RUN, "juniper-flyout.pid")
CLOSED = os.path.join(RUN, "juniper-flyout.closed")
WIDTH = 360

CSS = b"""
window.jf-window { background-color: transparent; }
.jf-card {
  background-color: @j_menu;
  border: 1px solid @j_border;
  border-radius: 8px;
  box-shadow: 0 2px 7px rgba(0, 0, 0, 0.25);
  margin: 12px;
}
.jf-card.jf-flat { margin: 0; box-shadow: none; border-radius: 0; }
.jf-body { padding: 16px 16px 10px 16px; }
.jf-footer {
  background-color: @j_bg;
  border-top: 1px solid @j_border;
  border-radius: 0 0 8px 8px;
  padding: 6px 10px;
}
.jf-footer button { padding: 4px 10px; }
.jf-sep { margin: 8px 0; }
"""


def other_instance():
    """PID of an open popup, or None."""
    try:
        pid = int(open(PIDFILE).read().split()[0])
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError, IndexError):
        return None


class Flyout(Gtk.Window):
    def __init__(self, kind):
        super().__init__(title="Quick settings")
        self.kind = kind
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.stick()
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)
            self.set_app_paintable(True)
        self.get_style_context().add_class("jf-window")
        ui.install_css(self)
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(screen, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.get_style_context().add_class("jf-card")
        if self.get_visual() != screen.get_rgba_visual():
            card.get_style_context().add_class("jf-flat")
        card.set_size_request(WIDTH, -1)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        body.get_style_context().add_class("jf-body")
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_propagate_natural_height(True)
        scroller.set_max_content_height(self.max_height())
        scroller.add(body)
        card.pack_start(scroller, True, True, 0)
        footer = Gtk.Box(spacing=6)
        footer.get_style_context().add_class("jf-footer")
        card.pack_end(footer, False, False, 0)
        self.add(card)

        self.panels = []
        if kind == "network":
            for panel in (ui.EthernetPanel(), ui.WifiPanel(compact=True, max_rows=8),
                          ui.BluetoothPanel(compact=True)):
                self.add_panel(body, panel)
            link = Gtk.Button(label="Network & Bluetooth settings")
            link.connect("clicked", lambda *_: self.launch(["juniper-settings", "--page", "connections"]))
        else:
            for panel in (ui.VolumePanel("sink"), ui.VolumePanel("source")):
                self.add_panel(body, panel)
            link = Gtk.Button(label="More sound settings")
            link.connect("clicked", lambda *_: self.launch(["pavucontrol"]))
        link.set_relief(Gtk.ReliefStyle.NONE)
        footer.pack_end(link, False, False, 0)

        self.connect("key-press-event", self.on_key)
        self.connect("focus-out-event", self.on_focus_out)
        self.connect("destroy", self.on_destroy)
        self.connect("size-allocate", lambda *_: self.place())
        self.ready = False
        self.show_all()
        self.place()
        self.present_with_time(Gdk.CURRENT_TIME)
        GLib.timeout_add(400, self.set_ready)
        for panel in self.panels:
            panel.refresh()

    def add_panel(self, body, panel):
        if self.panels:
            sep = Gtk.Separator()
            sep.get_style_context().add_class("jf-sep")
            if isinstance(self.panels[-1], ui.EthernetPanel):
                # hide the line together with the Ethernet section
                self.panels[-1].sep = sep
                sep.set_no_show_all(True)
                self.panels[-1].connect("show", lambda *_: sep.show())
                self.panels[-1].connect("hide", lambda *_: sep.hide())
            body.pack_start(sep, False, False, 0)
        body.pack_start(panel, False, False, 0)
        self.panels.append(panel)

    def workarea(self):
        display = Gdk.Display.get_default()
        mon = display.get_monitor_at_point(*self.pointer()) or display.get_primary_monitor() \
            or display.get_monitor(0)
        return mon.get_workarea()

    def pointer(self):
        seat = Gdk.Display.get_default().get_default_seat()
        _s, x, y = seat.get_pointer().get_position()
        return x, y

    def max_height(self):
        return max(300, self.workarea().height - 60)

    def place(self):
        area = self.workarea()
        w, h = self.get_size()
        x = area.x + area.width - w - 4
        y = area.y + area.height - h - 4
        cur = self.get_position()
        if (cur.root_x, cur.root_y) != (x, y):
            self.move(x, y)

    def set_ready(self):
        self.ready = True
        return False

    def launch(self, cmd):
        subprocess.Popen(cmd, start_new_session=True)
        self.close()

    def on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def on_focus_out(self, *_):
        # dialogs we open (e.g. "join a hidden network") keep the popup open
        if not self.ready:
            return False
        GLib.timeout_add(150, self.close_if_unfocused)
        return False

    def close_if_unfocused(self):
        if not self.is_active() and not any(w.is_active() for w in Gtk.Window.list_toplevels()
                                            if w is not self and w.get_transient_for() is self):
            self.close()
        return False

    def on_destroy(self, *_):
        try:
            if open(PIDFILE).read().split()[0] == str(os.getpid()):
                os.remove(PIDFILE)
        except (OSError, IndexError):
            pass
        with open(CLOSED, "w") as f:
            f.write(f"{time.time()} {self.kind}")
        Gtk.main_quit()


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ("network", "audio") else "network"
    os.makedirs(RUN, exist_ok=True)
    pid = other_instance()
    if pid:
        # a popup is open: clicking the icon again closes it
        try:
            old_kind = open(PIDFILE).read().split()[1]
        except (OSError, IndexError):
            old_kind = ""
        os.kill(pid, signal.SIGTERM)
        if old_kind == kind:
            return
        time.sleep(0.1)
    else:
        # it closed itself a moment ago because this very click took the focus
        try:
            when, old_kind = open(CLOSED).read().split()
            if old_kind == kind and time.time() - float(when) < 0.5:
                return
        except (OSError, ValueError):
            pass
    with open(PIDFILE, "w") as f:
        f.write(f"{os.getpid()} {kind}")
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: Gtk.main_quit() or False)
    win = Flyout(kind)
    Gtk.main()
    if win.get_window() is not None:
        win.destroy()


if __name__ == "__main__":
    main()
