"""Windows 11 (Fluent) look for the Tk interface.

Uses the Sun Valley ttk theme (sv-ttk) and follows the system light/dark
setting. On Windows 11 the title bar is tinted to match the window. If sv-ttk
is missing, the app keeps working with Tk's default theme.
"""

from __future__ import annotations

import os
import sys
import threading
import tkinter as tk
from tkinter import ttk

try:
    import sv_ttk
except Exception:  # pragma: no cover - optional dependency
    sv_ttk = None

try:
    import darkdetect
except Exception:  # pragma: no cover - optional dependency
    darkdetect = None

PALETTES = {
    "light": {"bg": "#fafafa", "fg": "#1c1c1c", "muted": "#5c5c5c", "field": "#ffffff",
              "border": "#e5e5e5", "accent": "#005fb8"},
    "dark": {"bg": "#1c1c1c", "fg": "#fafafa", "muted": "#ababab", "field": "#2b2b2b",
             "border": "#3a3a3a", "accent": "#57c8ff"},
}

_current = "light"


def system_mode() -> str:
    forced = os.environ.get("EDIFIER_THEME", "").lower()
    if forced in PALETTES:
        return forced
    try:
        return "dark" if darkdetect and darkdetect.isDark() else "light"
    except Exception:
        return "light"


def mode() -> str:
    return _current


def palette() -> dict:
    return PALETTES[_current]


def windows_build() -> int:
    try:
        return sys.getwindowsversion().build
    except AttributeError:
        return 0


def is_windows_11() -> bool:
    return windows_build() >= 22000


# Glyphs from Segoe Fluent Icons (Windows 11) / Segoe MDL2 Assets (Windows 10).
_ICONS = {"settings": ("\ue713", "\u2699"), "save": ("\ue74e", "+"), "delete": ("\ue74d", "\u2212"),
          "previous": ("\ue892", "\u23ee"), "next": ("\ue893", "\u23ed"),
          "play": ("\ue768", "\u25b6"), "pause": ("\ue769", "\u23f8")}


def icon_font() -> str | None:
    if sys.platform != "win32":
        return None
    return "Segoe Fluent Icons" if is_windows_11() else "Segoe MDL2 Assets"


def icon(name: str) -> str:
    glyph, fallback = _ICONS[name]
    return glyph if icon_font() else fallback


def apply(root: tk.Tk, which: str | None = None) -> None:
    """Load the Fluent theme in light or dark mode and (re)define our styles."""
    global _current
    _current = which or system_mode()
    p = palette()
    style = ttk.Style(root)
    if sv_ttk is not None:
        sv_ttk.set_theme(_current, root)
        # sv-ttk sets the base colours and font from a <<ThemeChanged>> binding,
        # which does not always fire before the window is drawn (seen on Windows):
        # run it now so frames and labels never keep Tk's default grey.
        try:
            root.tk.call("configure_colors")
        except tk.TclError:
            pass
        body, strong = "SunValleyBodyFont", "SunValleyBodyStrongFont"
        caption, title = "SunValleyCaptionFont", "SunValleySubtitleFont"
        style.configure(".", background=p["bg"], foreground=p["fg"], troughcolor=p["bg"],
                        fieldbackground=p["bg"], font=body)
    else:
        body, strong = ("Segoe UI", 10), ("Segoe UI Semibold", 10)
        caption, title = ("Segoe UI", 9), ("Segoe UI Semibold", 14)
        style.configure(".", background=p["bg"], foreground=p["fg"])
    style.configure("TLabel", font=body)
    style.configure("Title.TLabel", font=title)
    style.configure("Section.TLabel", font=strong)
    style.configure("Muted.TLabel", font=caption, foreground=p["muted"])
    style.configure("Value.TLabel", font=body, foreground=p["muted"])
    style.configure("Icon.TButton", font=(icon_font(), 12) if icon_font() else body, padding=(6, 3), width=0)
    root.configure(bg=p["bg"])
    for win in _all_windows(root):
        style_window(win)


def _all_windows(root: tk.Misc):
    yield root
    for child in root.winfo_children():
        if isinstance(child, tk.Toplevel):
            yield child


def style_window(win: tk.Misc) -> None:
    """Match a window's background and, on Windows 11, its title bar to the theme."""
    p = palette()
    try:
        win.configure(bg=p["bg"])
    except tk.TclError:
        pass
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        dwm = ctypes.windll.dwmapi

        def set_attr(attr: int, value: int) -> None:
            val = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(val), ctypes.sizeof(val))

        dark = 1 if _current == "dark" else 0
        set_attr(20, dark)  # DWMWA_USE_IMMERSIVE_DARK_MODE (Windows 10 20H1+ / 11)
        if is_windows_11():
            def colorref(hex_color: str) -> int:
                r, g, b = int(hex_color[1:3], 16), int(hex_color[3:5], 16), int(hex_color[5:7], 16)
                return r | (g << 8) | (b << 16)

            set_attr(35, colorref(p["bg"]))  # DWMWA_CAPTION_COLOR: blend title bar with content
            set_attr(36, colorref(p["fg"]))  # DWMWA_TEXT_COLOR
        # Repaint the non-client area so the change shows without a resize.
        SWP = 0x0001 | 0x0002 | 0x0004 | 0x0020  # NOSIZE | NOMOVE | NOZORDER | FRAMECHANGED
        ctypes.windll.user32.SetWindowPos(wintypes.HWND(hwnd), None, 0, 0, 0, 0, SWP)
    except Exception:
        pass


def watch_system(root: tk.Tk, on_change) -> None:
    """Call on_change(mode) on the Tk thread when Windows switches light/dark."""
    if darkdetect is None or os.environ.get("EDIFIER_THEME"):
        return

    def listen() -> None:
        try:
            darkdetect.listener(lambda m: root.after(0, on_change, "dark" if str(m).lower() == "dark" else "light"))
        except Exception:
            pass

    threading.Thread(target=listen, name="theme-watch", daemon=True).start()


def ask_string(parent: tk.Misc, title: str, prompt: str, initial: str = "",
               ok_text: str = "OK", cancel_text: str = "Cancel") -> str | None:
    """A small themed replacement for simpledialog.askstring."""
    win = tk.Toplevel(parent)
    win.title(title)
    win.resizable(False, False)
    win.transient(parent.winfo_toplevel())
    style_window(win)
    result: dict = {"value": None}
    body = ttk.Frame(win, padding=(20, 16, 20, 16))
    body.pack(fill="both", expand=True)
    ttk.Label(body, text=prompt).pack(anchor="w")
    var = tk.StringVar(value=initial)
    entry = ttk.Entry(body, textvariable=var, width=32)
    entry.pack(fill="x", pady=(8, 14))
    btns = ttk.Frame(body)
    btns.pack(fill="x")

    def ok(_event=None) -> None:
        result["value"] = var.get().strip() or None
        win.destroy()

    ttk.Button(btns, text=ok_text, style="Accent.TButton", command=ok).pack(side="right")
    ttk.Button(btns, text=cancel_text, command=win.destroy).pack(side="right", padx=(0, 8))
    win.bind("<Return>", ok)
    win.bind("<Escape>", lambda e: win.destroy())
    entry.focus_set()
    win.grab_set()
    parent.wait_window(win)
    return result["value"]


def tooltip(widget: tk.Widget, text: str, delay_ms: int = 500) -> None:
    """Show a small themed tooltip while hovering an icon-only button."""
    state: dict = {"job": None, "tip": None}

    def show() -> None:
        state["job"] = None
        if state["tip"] is not None:
            return
        p = palette()
        tip = tk.Toplevel(widget)
        tip.wm_overrideredirect(True)
        tip.configure(bg=p["border"])
        tk.Label(tip, text=text, bg=p["field"], fg=p["fg"], padx=8, pady=4,
                 font="SunValleyCaptionFont" if sv_ttk else ("Segoe UI", 9)).pack(padx=1, pady=1)
        x = widget.winfo_rootx() + widget.winfo_width() // 2
        y = widget.winfo_rooty() + widget.winfo_height() + 6
        tip.update_idletasks()
        tip.wm_geometry(f"+{x - tip.winfo_width() // 2}+{y}")
        state["tip"] = tip

    def hide(_event=None) -> None:
        if state["job"] is not None:
            widget.after_cancel(state["job"])
            state["job"] = None
        if state["tip"] is not None:
            state["tip"].destroy()
            state["tip"] = None

    def enter(_event=None) -> None:
        hide()
        state["job"] = widget.after(delay_ms, show)

    widget.bind("<Enter>", enter, add="+")
    widget.bind("<Leave>", hide, add="+")
    widget.bind("<ButtonPress>", hide, add="+")


class Osd:
    """A small on-screen notice (like the Windows volume flyout) for actions
    triggered by keyboard shortcuts while the window may be hidden."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.win: tk.Toplevel | None = None
        self.var = tk.StringVar(value="")
        self._job = None

    def _build(self) -> None:
        p = palette()
        win = tk.Toplevel(self.root)
        win.wm_overrideredirect(True)
        win.attributes("-topmost", True)
        try:
            win.attributes("-alpha", 0.96)
        except tk.TclError:
            pass
        win.configure(bg=p["border"])
        tk.Label(win, textvariable=self.var, bg=p["field"], fg=p["fg"], padx=22, pady=12,
                 font="SunValleyBodyStrongFont" if sv_ttk else ("Segoe UI Semibold", 11)).pack(padx=1, pady=1)
        self.win = win
        if sys.platform == "win32" and is_windows_11():
            try:
                import ctypes
                from ctypes import wintypes

                win.update_idletasks()
                hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
                pref = ctypes.c_int(2)  # DWMWCP_ROUND
                ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 33, ctypes.byref(pref),
                                                           ctypes.sizeof(pref))
            except Exception:
                pass

    def show(self, text: str, ms: int = 1400) -> None:
        if self.win is None or not self.win.winfo_exists():
            self._build()
        self.var.set(text)
        win = self.win
        win.deiconify()
        win.update_idletasks()
        x = (win.winfo_screenwidth() - win.winfo_width()) // 2
        y = win.winfo_screenheight() - win.winfo_height() - 140
        win.geometry(f"+{x}+{y}")
        win.lift()
        if self._job is not None:
            self.root.after_cancel(self._job)
        self._job = self.root.after(ms, self.hide)

    def hide(self) -> None:
        self._job = None
        if self.win is not None and self.win.winfo_exists():
            self.win.withdraw()

    def restyle(self) -> None:
        """Rebuild with the current palette after a light/dark switch."""
        if self.win is not None and self.win.winfo_exists():
            self.win.destroy()
        self.win = None
