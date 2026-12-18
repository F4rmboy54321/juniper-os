#!/usr/bin/python3
"""The Juniper Start menu (Windows 11 style).

Stays running in the background after login so it opens instantly.
`juniper-start` (the Start button and the Windows key) shows and hides it.

    juniper-start-menu [--show]
"""

import os
import pwd
import signal
import subprocess
import sys
import time

sys.path.insert(0, "/usr/local/lib/juniper")
import gi  # noqa: E402
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

import juniper_settings_index as settings_index  # noqa: E402
import juniper_i18n  # noqa: E402

juniper_i18n.install(Gtk)                  # show Juniper's text in the chosen language

HOME = os.path.expanduser("~")
RUN = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/juniper-{os.getuid()}"
PIDFILE = os.path.join(RUN, "juniper-start-menu.pid")
PINS_USER = os.path.join(HOME, ".config", "juniper", "start-pins")
PINS_DEFAULT = "/etc/juniper/start-pins"
DOCK_USER = os.path.join(HOME, ".config", "xfce4", "panel", "docklike-3.rc")
DOCK_DEFAULTS = ["/etc/xdg/juniper/xfce4/panel/docklike.rc", "/etc/xdg/xfce4/panel/docklike.rc"]
COLUMNS = 6
WIDTH, HEIGHT = 640, 680

CSS = b"""
window.js-window { background-color: transparent; }
.js-card {
  background-color: @j_menu;
  border: 1px solid @j_border;
  border-radius: 8px;
  box-shadow: 0 2px 7px rgba(0, 0, 0, 0.25);
  margin: 12px;
}
.js-top { padding: 24px 28px 8px 28px; }
.js-search {
  border-radius: 99px; padding: 6px 14px; min-height: 26px;
  border-bottom-width: 1px;
}
.js-search:focus { border-bottom: 2px solid @j_accent; }
.js-heading { font-weight: 600; font-size: 11pt; }
.js-small-button { padding: 2px 10px; font-size: 9pt; }
.js-tile { border-radius: 6px; padding: 10px 4px 6px 4px; }
.js-tile:hover, flowboxchild:hover .js-tile { background-color: @j_hover; }
flowboxchild { padding: 0; border-radius: 6px; }
flowboxchild:selected, flowboxchild:focus { background-color: @j_hover; color: @j_fg; outline: none; }
flowboxchild:selected label { color: @j_fg; }
.js-tile-label { font-size: 9pt; }
.js-list row { border-radius: 6px; padding: 4px 8px; }
.js-list row:hover { background-color: @j_hover; }
.js-list row:selected, .js-list row:selected:focus { background-color: @j_hover; color: @j_fg; }
.js-list row:selected label { color: @j_fg; }
.js-letter { font-weight: 600; color: @j_accent; padding: 8px 8px 2px 8px; }
.js-dim { color: @j_fg_dim; font-size: 9pt; }
.js-tabs button {
  border-radius: 99px; padding: 3px 14px; margin-right: 6px;
  background-color: transparent; border: 1px solid @j_border;
}
.js-tabs button:checked {
  background-image: none; background-color: @j_accent; color: @j_accent_fg; border-color: @j_accent;
}
.js-tabs button:hover:not(:checked) { background-image: none; background-color: @j_hover; }
.js-list, list.js-list { background-color: transparent; }
.js-card.js-flat { margin: 0; box-shadow: none; border-radius: 0; }
.js-recent-name { font-size: 9.5pt; }
.js-tabs button:checked label { color: @j_accent_fg; }
.js-best {
  background-color: @j_card; border: 1px solid @j_border;
  border-radius: 8px; padding: 14px;
}
.js-best-title { font-size: 14pt; font-weight: 600; }
.js-bottom {
  background-color: @j_bg;
  border-top: 1px solid @j_border;
  border-radius: 0 0 8px 8px;
  padding: 8px 28px;
}
.js-bottom button { border-radius: 6px; padding: 6px 10px; }
"""


# ================================================================ helpers ==
def read_lines(path):
    try:
        return [ln.strip() for ln in open(path) if ln.strip() and not ln.startswith("#")]
    except OSError:
        return None


def app_id(app):
    return (app.get_id() or "").removesuffix(".desktop")


def score_text(query, text, full, word, part):
    t = (text or "").lower()
    if not t:
        return 0
    if t.startswith(query):
        return full
    if any(w.startswith(query) for w in t.replace("-", " ").split()):
        return word
    if query in t:
        return part
    return 0


def user_name():
    pw = pwd.getpwuid(os.getuid())
    return (pw.pw_gecos.split(",")[0] or pw.pw_name).strip()


# ================================================================== menu ===
class StartMenu(Gtk.Window):
    def __init__(self):
        super().__init__(title="Start")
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
        self.get_style_context().add_class("js-window")
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(screen, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.apps = []
        self.hidden_at = 0.0
        self.shown_at = 0.0

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.card = card
        card.get_style_context().add_class("js-card")
        card.set_size_request(WIDTH, HEIGHT)
        self.add(card)

        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        top.get_style_context().add_class("js-top")
        self.search = Gtk.SearchEntry(placeholder_text="Search for apps and settings")
        self.search.get_style_context().add_class("js-search")
        self.search.connect("search-changed", self.on_search)
        self.search.connect("activate", self.on_activate_top)
        self.search.connect("key-press-event", self.on_search_key)
        top.pack_start(self.search, False, False, 0)
        card.pack_start(top, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        card.pack_start(self.stack, True, True, 0)
        self.stack.add_named(self.build_home(), "home")
        self.stack.add_named(self.build_all(), "all")
        self.stack.add_named(self.build_search(), "search")
        card.pack_end(self.build_bottom(), False, False, 0)

        self.connect("key-press-event", self.on_key)
        self.connect("focus-out-event", self.on_focus_out)
        self.connect("delete-event", lambda *_: self.hide_menu() or True)

        self.monitor = Gio.AppInfoMonitor.get()
        self.monitor.connect("changed", lambda *_: self.load_apps())
        self.load_apps()
        card.show_all()

    # ------------------------------------------------------------- layout
    def scroller(self, child):
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.add(child)
        return sw

    def section_header(self, title, button_label, on_click):
        hb = Gtk.Box()
        hb.set_margin_start(28)
        hb.set_margin_end(28)
        hb.set_margin_top(6)
        hb.set_margin_bottom(6)
        lb = Gtk.Label(label=title, xalign=0)
        lb.get_style_context().add_class("js-heading")
        hb.pack_start(lb, True, True, 0)
        if button_label and on_click:
            b = Gtk.Button(label=button_label)
            b.get_style_context().add_class("js-small-button")
            b.connect("clicked", lambda *_: on_click())
            hb.pack_end(b, False, False, 0)
        return hb

    def build_home(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(self.section_header("Pinned", "All apps  \u203a", self.show_all_apps),
                       False, False, 0)
        self.grid = Gtk.FlowBox()
        self.grid.set_max_children_per_line(COLUMNS)
        self.grid.set_min_children_per_line(COLUMNS)
        self.grid.set_homogeneous(True)
        self.grid.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.grid.set_activate_on_single_click(True)
        self.grid.set_valign(Gtk.Align.START)
        self.grid.set_margin_start(20)
        self.grid.set_margin_end(20)
        self.grid.set_row_spacing(4)
        self.grid.set_column_spacing(4)
        self.grid.connect("child-activated", lambda _g, child: self.launch(child.app))
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        inner.pack_start(self.grid, False, False, 0)
        inner.pack_start(self.section_header("Recommended", None, None), False, False, 8)
        self.recent = Gtk.FlowBox()
        self.recent.set_max_children_per_line(2)
        self.recent.set_min_children_per_line(2)
        self.recent.set_homogeneous(True)
        self.recent.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.recent.set_activate_on_single_click(True)
        self.recent.set_margin_start(20)
        self.recent.set_margin_end(20)
        self.recent.connect("child-activated", lambda _g, child: self.open_file(child.uri))
        inner.pack_start(self.recent, False, False, 0)
        self.recent_empty = Gtk.Label(label="Files you open will show up here.", xalign=0)
        self.recent_empty.get_style_context().add_class("js-dim")
        self.recent_empty.set_margin_start(28)
        self.recent_empty.set_no_show_all(True)
        inner.pack_start(self.recent_empty, False, False, 0)
        box.pack_start(self.scroller(inner), True, True, 0)
        return box

    def fill_recent(self):
        for child in self.recent.get_children():
            self.recent.remove(child)
        items = [i for i in Gtk.RecentManager.get_default().get_items() if i.exists()]
        items.sort(key=lambda i: i.get_modified(), reverse=True)
        for item in items[:6]:
            hb = Gtk.Box(spacing=10)
            hb.get_style_context().add_class("js-tile")
            img = Gtk.Image.new_from_gicon(item.get_gicon(), Gtk.IconSize.LARGE_TOOLBAR)
            img.set_pixel_size(28)
            hb.pack_start(img, False, False, 4)
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            name = Gtk.Label(label=item.get_display_name(), xalign=0)
            name.set_ellipsize(Pango.EllipsizeMode.END)
            name.get_style_context().add_class("js-recent-name")
            vb.pack_start(name, False, False, 0)
            age = Gtk.Label(label=self.age(item.get_modified()), xalign=0)
            age.get_style_context().add_class("js-dim")
            vb.pack_start(age, False, False, 0)
            hb.pack_start(vb, True, True, 0)
            child = Gtk.FlowBoxChild()
            child.uri = item.get_uri()
            child.add(hb)
            self.recent.add(child)
        self.recent.show_all()
        self.recent_empty.set_visible(not items)

    @staticmethod
    def age(ts):
        secs = time.time() - ts
        if secs < 3600:
            return "Recently"
        if secs < 86400:
            return f"{int(secs // 3600)}h ago"
        if secs < 7 * 86400:
            days = int(secs // 86400)
            return "Yesterday" if days == 1 else f"{days} days ago"
        return time.strftime("%b %-d", time.localtime(ts))

    def open_file(self, uri):
        try:
            Gio.AppInfo.launch_default_for_uri(uri, Gdk.Display.get_default().get_app_launch_context())
        except GLib.Error as e:
            print("could not open", uri, e, file=sys.stderr)
        self.hide_menu()

    def build_all(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(self.section_header("All apps", "\u2039  Back", self.show_home), False, False, 0)
        self.all_list = Gtk.ListBox()
        self.all_list.get_style_context().add_class("js-list")
        self.all_list.set_margin_start(20)
        self.all_list.set_margin_end(20)
        self.all_list.connect("row-activated", lambda _l, row: self.activate_row(row))
        box.pack_start(self.scroller(self.all_list), True, True, 0)
        return box

    def build_search(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        tabs = Gtk.Box()
        tabs.get_style_context().add_class("js-tabs")
        tabs.set_margin_start(28)
        self.tab_buttons = {}
        group = None
        for key, label in (("best", "Best match"), ("apps", "Apps"), ("settings", "Settings")):
            b = Gtk.RadioButton.new_with_label_from_widget(group, label)
            group = group or b
            b.set_mode(False)
            b.connect("toggled", lambda btn, k=key: btn.get_active() and self.fill_results())
            tabs.pack_start(b, False, False, 0)
            self.tab_buttons[key] = b
        box.pack_start(tabs, False, False, 0)
        self.results = Gtk.ListBox()
        self.results.get_style_context().add_class("js-list")
        self.results.set_margin_start(20)
        self.results.set_margin_end(20)
        self.results.connect("row-activated", lambda _l, row: self.activate_row(row))
        box.pack_start(self.scroller(self.results), True, True, 0)
        return box

    def build_bottom(self):
        bar = Gtk.Box(spacing=8)
        bar.get_style_context().add_class("js-bottom")
        user = Gtk.Button()
        user.set_relief(Gtk.ReliefStyle.NONE)
        ub = Gtk.Box(spacing=10)
        face = os.path.join(HOME, ".face")
        if os.path.exists(face):
            try:
                from gi.repository import GdkPixbuf
                img = Gtk.Image.new_from_pixbuf(
                    GdkPixbuf.Pixbuf.new_from_file_at_scale(face, 28, 28, True))
            except GLib.Error:
                img = Gtk.Image.new_from_icon_name("avatar-default", Gtk.IconSize.LARGE_TOOLBAR)
        else:
            img = Gtk.Image.new_from_icon_name("avatar-default", Gtk.IconSize.LARGE_TOOLBAR)
        img.set_pixel_size(28)
        ub.pack_start(img, False, False, 0)
        ub.pack_start(Gtk.Label(label=user_name()), False, False, 0)
        user.add(ub)
        user.set_tooltip_text("Account settings")
        user.connect("clicked", lambda *_: self.run(["juniper-settings", "--page", "about"]))
        bar.pack_start(user, False, False, 0)

        power = Gtk.MenuButton()
        power.set_relief(Gtk.ReliefStyle.NONE)
        power.set_image(Gtk.Image.new_from_icon_name("system-shutdown-symbolic", Gtk.IconSize.LARGE_TOOLBAR))
        power.set_tooltip_text("Power")
        menu = Gtk.Menu()
        for label, cmd in (("Lock", ["xflock4"]),
                           ("Sign out", ["xfce4-session-logout", "--logout"]),
                           ("Sleep", ["xfce4-session-logout", "--suspend"]),
                           ("Restart", ["xfce4-session-logout", "--reboot"]),
                           ("Shut down", ["xfce4-session-logout", "--halt"])):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _i, c=cmd: self.run(c))
            menu.append(item)
        menu.show_all()
        power.set_popup(menu)
        bar.pack_end(power, False, False, 0)
        settings = Gtk.Button.new_from_icon_name("emblem-system-symbolic", Gtk.IconSize.LARGE_TOOLBAR)
        settings.set_relief(Gtk.ReliefStyle.NONE)
        settings.set_tooltip_text("Settings")
        settings.connect("clicked", lambda *_: self.run(["juniper-settings"]))
        bar.pack_end(settings, False, False, 0)
        files = Gtk.Button.new_from_icon_name("folder-symbolic", Gtk.IconSize.LARGE_TOOLBAR)
        files.set_relief(Gtk.ReliefStyle.NONE)
        files.set_tooltip_text("Files")
        files.connect("clicked", lambda *_: self.run(["thunar"]))
        bar.pack_end(files, False, False, 0)
        return bar

    # --------------------------------------------------------------- data
    def load_apps(self):
        apps = [a for a in Gio.AppInfo.get_all() if a.should_show()]
        self.apps = sorted(apps, key=lambda a: a.get_name().lower())
        self.by_id = {app_id(a): a for a in self.apps}
        self.fill_pins()
        self.fill_all()

    def pins(self):
        pins = read_lines(PINS_USER)
        if pins is None:
            pins = read_lines(PINS_DEFAULT) or []
        return [p.removesuffix(".desktop") for p in pins]

    def save_pins(self, pins):
        os.makedirs(os.path.dirname(PINS_USER), exist_ok=True)
        with open(PINS_USER, "w") as f:
            f.write("\n".join(pins) + "\n")
        self.fill_pins()

    def fill_pins(self):
        for child in self.grid.get_children():
            self.grid.remove(child)
        for pid in self.pins():
            app = self.by_id.get(pid)
            if app is None:
                continue
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            tile.get_style_context().add_class("js-tile")
            img = Gtk.Image.new_from_gicon(app.get_icon() or Gio.ThemedIcon.new("application-x-executable"),
                                           Gtk.IconSize.DIALOG)
            img.set_pixel_size(32)
            tile.pack_start(img, False, False, 0)
            lb = Gtk.Label(label=app.get_name())
            lb.set_ellipsize(Pango.EllipsizeMode.END)
            lb.set_max_width_chars(11)
            lb.set_justify(Gtk.Justification.CENTER)
            lb.get_style_context().add_class("js-tile-label")
            tile.pack_start(lb, False, False, 0)
            child = Gtk.FlowBoxChild()
            child.app = app
            child.set_tooltip_text(app.get_description() or app.get_name())
            ev = Gtk.EventBox()
            ev.add(tile)
            ev.connect("button-press-event", self.on_tile_button, app)
            child.add(ev)
            self.grid.add(child)
        self.grid.show_all()

    def app_row(self, app, subtitle=None):
        row = Gtk.ListBoxRow()
        row.app = app
        hb = Gtk.Box(spacing=12)
        img = Gtk.Image.new_from_gicon(app.get_icon() or Gio.ThemedIcon.new("application-x-executable"),
                                       Gtk.IconSize.LARGE_TOOLBAR)
        img.set_pixel_size(24)
        hb.pack_start(img, False, False, 0)
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        lb = Gtk.Label(label=app.get_name(), xalign=0)
        lb.set_ellipsize(Pango.EllipsizeMode.END)
        vb.pack_start(lb, False, False, 0)
        if subtitle:
            s = Gtk.Label(label=subtitle, xalign=0)
            s.get_style_context().add_class("js-dim")
            vb.pack_start(s, False, False, 0)
        hb.pack_start(vb, True, True, 0)
        ev = Gtk.EventBox()
        ev.add(hb)
        ev.connect("button-press-event", self.on_tile_button, app)
        row.add(ev)
        return row

    def setting_row(self, item):
        title, target, _words, icon = item
        row = Gtk.ListBoxRow()
        row.setting = item
        hb = Gtk.Box(spacing=12)
        img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
        img.set_pixel_size(24)
        hb.pack_start(img, False, False, 0)
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        vb.pack_start(Gtk.Label(label=title, xalign=0), False, False, 0)
        s = Gtk.Label(label="Settings", xalign=0)
        s.get_style_context().add_class("js-dim")
        vb.pack_start(s, False, False, 0)
        hb.pack_start(vb, True, True, 0)
        row.add(hb)
        return row

    def fill_all(self):
        for child in self.all_list.get_children():
            self.all_list.remove(child)
        letter = None
        for app in self.apps:
            first = app.get_name()[:1].upper()
            first = first if first.isalpha() else "#"
            if first != letter:
                letter = first
                head = Gtk.ListBoxRow()
                head.set_selectable(False)
                head.set_activatable(False)
                lb = Gtk.Label(label=letter, xalign=0)
                lb.get_style_context().add_class("js-letter")
                head.add(lb)
                self.all_list.add(head)
            self.all_list.add(self.app_row(app))
        self.all_list.show_all()

    # ------------------------------------------------------------- search
    def search_apps(self, q):
        scored = []
        for app in self.apps:
            s = max(score_text(q, app.get_name(), 100, 85, 60),
                    score_text(q, app.get_generic_name() if hasattr(app, "get_generic_name") else "", 50, 45, 35),
                    score_text(q, " ".join(app.get_keywords() if hasattr(app, "get_keywords") else []), 45, 40, 30),
                    score_text(q, app.get_description() or "", 0, 25, 15),
                    score_text(q, os.path.basename(app.get_executable() or ""), 40, 35, 20))
            if s:
                scored.append((s, app))
        scored.sort(key=lambda t: (-t[0], t[1].get_name().lower()))
        return scored

    def search_settings(self, q):
        scored = []
        for item in settings_index.all_settings():
            s = max(score_text(q, item[0], 95, 80, 55), score_text(q, juniper_i18n.tr(item[0]), 95, 80, 55),
                    score_text(q, item[2], 0, 65, 40))
            if s:
                scored.append((s, item))
        scored.sort(key=lambda t: -t[0])
        return scored

    def on_search(self, entry):
        q = entry.get_text().strip().lower()
        if not q:
            self.show_home()
            return
        self.query = q
        if self.stack.get_visible_child_name() != "search":
            self.tab_buttons["best"].set_active(True)
            self.stack.set_visible_child_name("search")
        self.fill_results()

    def fill_results(self):
        q = getattr(self, "query", "")
        if not q:
            return
        tab = next(k for k, b in self.tab_buttons.items() if b.get_active())
        for child in self.results.get_children():
            self.results.remove(child)
        apps = self.search_apps(q)
        sets = self.search_settings(q)
        if tab == "apps":
            rows = [self.app_row(a, "App") for _s, a in apps]
        elif tab == "settings":
            rows = [self.setting_row(i) for _s, i in sets]
        else:
            merged = [(s, "app", a) for s, a in apps[:6]] + [(s, "set", i) for s, i in sets[:6]]
            merged.sort(key=lambda t: -t[0])
            rows = []
            if merged:
                rows.append(self.best_row(merged[0]))
            if len(merged) > 1:
                rows.append(self.label_row("More results"))
            for _s, kind, obj in merged[1:8]:
                rows.append(self.app_row(obj, "App") if kind == "app" else self.setting_row(obj))
        if not rows:
            rows = [self.label_row(f"No results for \u201c{q}\u201d")]
        for r in rows:
            self.results.add(r)
        self.results.show_all()
        first = next((r for r in rows if r.get_activatable()), None)
        if first:
            self.results.select_row(first)

    def label_row(self, text):
        row = Gtk.ListBoxRow()
        row.set_selectable(False)
        row.set_activatable(False)
        lb = Gtk.Label(label=text, xalign=0)
        lb.get_style_context().add_class("js-dim")
        lb.set_margin_top(8)
        row.add(lb)
        return row

    def best_row(self, entry):
        _s, kind, obj = entry
        row = Gtk.ListBoxRow()
        box = Gtk.Box(spacing=16)
        box.get_style_context().add_class("js-best")
        if kind == "app":
            row.app = obj
            img = Gtk.Image.new_from_gicon(obj.get_icon() or Gio.ThemedIcon.new("application-x-executable"),
                                           Gtk.IconSize.DIALOG)
            title, sub = obj.get_name(), obj.get_description() or "App"
        else:
            row.setting = obj
            img = Gtk.Image.new_from_icon_name(obj[3], Gtk.IconSize.DIALOG)
            title, sub = obj[0], "Settings"
        img.set_pixel_size(48)
        box.pack_start(img, False, False, 0)
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        vb.set_valign(Gtk.Align.CENTER)
        t = Gtk.Label(label=title, xalign=0)
        t.get_style_context().add_class("js-best-title")
        vb.pack_start(t, False, False, 0)
        s = Gtk.Label(label=sub, xalign=0)
        s.set_ellipsize(Pango.EllipsizeMode.END)
        s.get_style_context().add_class("js-dim")
        vb.pack_start(s, False, False, 0)
        box.pack_start(vb, True, True, 0)
        opened = Gtk.Button(label="Open")
        opened.get_style_context().add_class("suggested-action")
        opened.set_valign(Gtk.Align.CENTER)
        opened.connect("clicked", lambda *_: self.activate_row(row))
        box.pack_end(opened, False, False, 0)
        row.add(box)
        return row

    # ------------------------------------------------------------ actions
    def activate_row(self, row):
        if getattr(row, "app", None) is not None:
            self.launch(row.app)
        elif getattr(row, "setting", None) is not None:
            self.run(settings_index.command_for(row.setting[1]))

    def on_activate_top(self, _entry):
        row = self.results.get_selected_row()
        if self.stack.get_visible_child_name() == "search" and row is not None:
            self.activate_row(row)

    def launch(self, app):
        ctx = Gdk.Display.get_default().get_app_launch_context()
        ctx.set_timestamp(Gtk.get_current_event_time())
        try:
            app.launch([], ctx)
        except GLib.Error as e:
            print("could not start", app_id(app), e, file=sys.stderr)
        self.hide_menu()

    def run(self, cmd):
        try:
            subprocess.Popen(cmd, start_new_session=True)
        except OSError as e:
            print("could not run", cmd, e, file=sys.stderr)
        self.hide_menu()

    def on_tile_button(self, _widget, event, app):
        if event.button != 3:
            return False
        menu = Gtk.Menu()
        pid = app_id(app)
        pins = self.pins()
        if pid in pins:
            item = Gtk.MenuItem(label="Unpin from Start")
            item.connect("activate", lambda *_: self.save_pins([p for p in pins if p != pid]))
        else:
            item = Gtk.MenuItem(label="Pin to Start")
            item.connect("activate", lambda *_: self.save_pins(pins + [pid]))
        menu.append(item)
        docked = self.dock_pins()
        if pid in docked:
            item = Gtk.MenuItem(label="Unpin from taskbar")
            item.connect("activate", lambda *_: self.set_dock_pins([p for p in docked if p != pid]))
        else:
            item = Gtk.MenuItem(label="Pin to taskbar")
            item.connect("activate", lambda *_: self.set_dock_pins(docked + [pid]))
        menu.append(item)
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_pointer(event)
        return True

    def dock_file(self):
        import configparser
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        for path in [DOCK_USER] + DOCK_DEFAULTS:
            if os.path.exists(path):
                cp.read(path)
                break
        if not cp.has_section("user"):
            cp.add_section("user")
        return cp

    def dock_pins(self):
        return [p for p in self.dock_file().get("user", "pinned", fallback="").split(";") if p]

    def set_dock_pins(self, pins):
        cp = self.dock_file()
        cp.set("user", "pinned", ";".join(pins) + ";")
        os.makedirs(os.path.dirname(DOCK_USER), exist_ok=True)
        with open(DOCK_USER, "w") as f:
            cp.write(f, space_around_delimiters=False)
        # the taskbar reads its pins when it starts
        subprocess.Popen(["xfce4-panel", "-r"], start_new_session=True)

    # ----------------------------------------------------- show and hide
    def show_home(self):
        self.stack.set_visible_child_name("home")

    def show_all_apps(self):
        self.stack.set_visible_child_name("all")
        adj = self.all_list.get_parent().get_vadjustment() if self.all_list.get_parent() else None
        if adj:
            adj.set_value(0)

    def place(self):
        display = Gdk.Display.get_default()
        seat = display.get_default_seat()
        _s, px, py = seat.get_pointer().get_position()
        mon = display.get_monitor_at_point(px, py) or display.get_primary_monitor() or display.get_monitor(0)
        area = mon.get_workarea()
        w, h = WIDTH + 24, HEIGHT + 24
        h = min(h, area.height)
        centered = subprocess.run(["xfconf-query", "-c", "xfce4-panel", "-p", "/plugins/plugin-1/expand"],
                                  capture_output=True, text=True).stdout.strip() != "false"
        x = area.x + (area.width - w) // 2 if centered else area.x
        y = area.y + area.height - h
        self.move(max(area.x, x), max(area.y, y))

    def toggle(self):
        if self.get_visible():
            self.hide_menu()
        elif time.time() - self.hidden_at > 0.4:
            # (if it closed a moment ago, it was this same click that closed it)
            self.show_menu()
        return True

    def show_menu(self):
        screen = self.get_screen()
        flat = not (screen.is_composited() and self.get_visual() == screen.get_rgba_visual())
        (self.card.get_style_context().add_class if flat else
         self.card.get_style_context().remove_class)("js-flat")
        self.fill_recent()
        self.search.set_text("")
        self.show_home()
        self.place()
        self.show()
        self.present_with_time(Gtk.get_current_event_time() or Gdk.CURRENT_TIME)
        # make sure we get the keyboard even when opened by a hotkey
        GLib.timeout_add(60, self.grab_keyboard_focus)
        self.search.grab_focus()
        self.shown_at = time.time()

    def grab_keyboard_focus(self):
        win = self.get_window()
        if win is not None:
            win.focus(Gdk.CURRENT_TIME)
        self.search.grab_focus()
        return False

    def hide_menu(self):
        if self.get_visible():
            self.hide()
            self.hidden_at = time.time()

    def on_focus_out(self, *_):
        if time.time() - self.shown_at < 0.3:
            return False
        GLib.timeout_add(100, self.hide_if_unfocused)
        return False

    def hide_if_unfocused(self):
        if not self.is_active() and not any(isinstance(w, Gtk.Menu) and w.get_visible()
                                            for w in Gtk.Window.list_toplevels()):
            self.hide_menu()
        return False

    def on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.stack.get_visible_child_name() == "home":
                self.hide_menu()
            else:
                self.search.set_text("")
                self.show_home()
            return True
        # typing anywhere goes into the search box
        if not self.search.has_focus() and event.string and event.string.isprintable():
            self.search.grab_focus_without_selecting()
            return self.search.event(event)
        return False

    def on_search_key(self, _w, event):
        if event.keyval == Gdk.KEY_Down:
            view = self.stack.get_visible_child_name()
            target = self.results if view == "search" else self.grid if view == "home" else self.all_list
            target.child_focus(Gtk.DirectionType.TAB_FORWARD)
            return True
        return False


def main():
    os.makedirs(RUN, exist_ok=True)
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    menu = StartMenu()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, menu.toggle)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: Gtk.main_quit() or False)
    if "--show" in sys.argv:
        GLib.idle_add(lambda: menu.show_menu() or False)
    Gtk.main()


if __name__ == "__main__":
    main()
