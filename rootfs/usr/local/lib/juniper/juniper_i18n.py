"""Translations for Juniper's own apps (Settings, Start menu, taskbar popups,
first-boot setup...).

Each language is a JSON file in /usr/share/juniper/locale (English text ->
translated text). Text with changing parts is written with {0}, {1}... in the
files, e.g. "Version {0}" -> "Versión {0}", and the parts are translated too.

Apps call install() right after importing GTK: from then on, text put into
labels, buttons, windows, menus and so on is translated as it's shown, so the
apps themselves are written in plain English.
"""

import json
import os
import re

LOCALE_DIR = "/usr/share/juniper/locale"
_table = {}
_patterns = []
_installed = False


def _languages():
    """['es_MX', 'es'] for LANG=es_MX.UTF-8 (LANGUAGE wins if set)."""
    raw = os.environ.get("LANGUAGE") or os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") \
        or os.environ.get("LANG") or ""
    if not raw:
        try:   # e.g. first-boot setup runs before anyone signs in
            for line in open("/etc/default/locale"):
                if line.startswith(("LANGUAGE=", "LANG=")):
                    raw = line.split("=", 1)[1].strip().strip('"')
                    if line.startswith("LANGUAGE="):
                        break
        except OSError:
            pass
    out = []
    for part in raw.split(":"):
        code = part.split(".")[0].split("@")[0]
        if code and code not in ("C", "POSIX"):
            out += [code, code.split("_")[0]]
    return list(dict.fromkeys(out))


def load(languages=None):
    global _table, _patterns
    _table, _patterns = {}, []
    for code in languages or _languages():
        if code.startswith("en"):
            return
        path = os.path.join(LOCALE_DIR, f"{code}.json")
        if os.path.exists(path):
            try:
                _table = json.load(open(path, encoding="utf-8"))
            except (OSError, ValueError):
                _table = {}
            break
    for src, dst in _table.items():
        if "{0}" in src:
            rx = "^" + re.sub(r"\\\{(\d)\\\}", r"(?P<g\1>.+?)", re.escape(src)) + "$"
            _patterns.append((re.compile(rx, re.S), dst))
    # longer patterns first, so the most specific one wins
    _patterns.sort(key=lambda p: -len(p[0].pattern))


def tr(text, _depth=0):
    """Translate one piece of text (unchanged if there's no translation)."""
    if not _table or not isinstance(text, str) or not text.strip():
        return text
    hit = _table.get(text)
    if hit is not None:
        return hit
    stripped = text.strip()
    if stripped != text and stripped in _table:
        return text.replace(stripped, _table[stripped])
    if _depth > 2:
        return text
    for rx, dst in _patterns:
        m = rx.match(text)
        if m:
            parts = {k: tr(v, _depth + 1) for k, v in m.groupdict().items()}
            try:
                return dst.format(*[parts[f"g{i}"] for i in range(len(parts))])
            except (IndexError, KeyError):
                return text
    # "61%  ·  Charging": translate each part
    for sep in ("  ·  ", " · ", " – "):
        if sep in text:
            return sep.join(tr(t, _depth + 1) for t in text.split(sep))
    _note_missing(text)
    return text


def _note_missing(text):
    """With JUNIPER_I18N_MISSING=<file>, list text that has no translation (for translators)."""
    path = os.environ.get("JUNIPER_I18N_MISSING")
    if path and _depth_ok(text):
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(text.replace("\n", "\\n") + "\n")
        except OSError:
            pass


def _depth_ok(text):
    return any(c.isalpha() for c in text)


def _markup(text):
    """Translate the words in Pango markup, keep the tags."""
    return re.sub(r">([^<>]+)<", lambda m: ">" + tr(m.group(1)) + "<", text) if "<" in text else tr(text)


def install(Gtk):
    """Translate text as GTK widgets get it."""
    global _installed
    if _installed:
        return
    _installed = True
    load()
    if not _table:
        return

    def wrap_method(cls, name, which=(0,), markup=False):
        orig = getattr(cls, name, None)
        if orig is None:
            return

        def wrapper(self, *args, **kwargs):
            args = list(args)
            for i in which:
                if i < len(args) and isinstance(args[i], str):
                    args[i] = _markup(args[i]) if markup else tr(args[i])
            return orig(self, *args, **kwargs)

        setattr(cls, name, wrapper)

    def wrap_init(cls, keys=("label", "title", "text", "secondary_text", "placeholder_text",
                             "tooltip_text")):
        orig = cls.__init__

        def init(self, *args, **kwargs):
            for k in keys:
                if isinstance(kwargs.get(k), str):
                    kwargs[k] = tr(kwargs[k])
            if args and isinstance(args[0], str) and cls in (Gtk.Label, Gtk.Button, Gtk.MenuItem):
                args = (tr(args[0]),) + tuple(args[1:])
            orig(self, *args, **kwargs)

        cls.__init__ = init

    for cls in (Gtk.Label, Gtk.Button, Gtk.Window, Gtk.Entry, Gtk.MenuItem, Gtk.CheckButton,
                Gtk.Dialog, Gtk.MessageDialog, Gtk.FileChooserDialog):
        wrap_init(cls)
    wrap_method(Gtk.Label, "set_text")
    wrap_method(Gtk.Label, "set_label")
    wrap_method(Gtk.Label, "set_markup", markup=True)
    wrap_method(Gtk.Button, "set_label")
    wrap_method(Gtk.MenuItem, "set_label")
    wrap_method(Gtk.Window, "set_title")
    wrap_method(Gtk.Entry, "set_placeholder_text")
    wrap_method(Gtk.Widget, "set_tooltip_text")
    wrap_method(Gtk.ComboBoxText, "append", which=(1,))
    wrap_method(Gtk.ComboBoxText, "append_text")
    wrap_method(Gtk.Stack, "add_titled", which=(2,))
    wrap_method(Gtk.MessageDialog, "format_secondary_text")
    wrap_method(Gtk.FileFilter, "set_name")
    wrap_method(Gtk.Dialog, "add_button")

    orig_add_buttons = Gtk.Dialog.add_buttons

    def add_buttons(self, *args):
        return orig_add_buttons(self, *[tr(a) if isinstance(a, str) else a for a in args])

    Gtk.Dialog.add_buttons = add_buttons

    for cls in (Gtk.RadioButton,):
        for name in ("new_with_label_from_widget", "new_with_label"):
            orig = getattr(cls, name, None)
            if orig is None:
                continue

            def make(orig_):
                def f(*args):
                    args = [tr(a) if isinstance(a, str) else a for a in args]
                    return orig_(*args)
                return staticmethod(f)

            setattr(cls, name, make(orig))
