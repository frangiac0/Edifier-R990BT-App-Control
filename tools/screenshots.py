"""Capture README screenshots of the app on Windows with a simulated speaker.

Run from the repository root:  python tools/screenshots.py [output_dir]
Used by the build workflow when started manually.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import sys
import tempfile
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp()  # don't touch the real config
os.environ.setdefault("EDIFIER_LANG", "en")
os.environ.setdefault("EDIFIER_THEME", "light")  # independent of the runner's setting
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ctypes.windll.shcore.SetProcessDpiAwareness(2)

from PIL import ImageGrab  # noqa: E402

from edifier_ctl import config, gui  # noqa: E402
from edifier_ctl.controller import State  # noqa: E402
from edifier_ctl.i18n import t  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots")
config.set_values(tray_icon=True, scenes=[
    {"name": "TV", "source": 2, "eq": 2},
    {"name": "PC", "source": 1, "eq": 0},
    {"name": "Gaming", "source": 1, "eq": 1},
])  # the update check starts after 10 s, past the capture


class FakeController:
    def __init__(self, on_state) -> None:
        self._on_state = on_state
        self.state = State(
            status=t("connected", name="EDIFIER R990BT"), connected=True, name="EDIFIER R990BT",
            source=1, volume=9, eq=0, prompt_tone=True,
            eq_mode="custom", custom_gains=(2.5, 1.5, -1, -0.5, 1.5, 2), custom_name="Rock",
            track_title="Creep", track_artist="Radiohead",
        )

    def start(self) -> None:
        self._on_state(self.state)

    def stop(self) -> None:
        pass

    def __getattr__(self, name):
        return lambda *a, **k: None


gui.Controller = FakeController


def window_rect(widget) -> tuple[int, int, int, int]:
    hwnd = int(widget.wm_frame(), 16)
    rect = wt.RECT()
    DWMWA_EXTENDED_FRAME_BOUNDS = 9
    ctypes.windll.dwmapi.DwmGetWindowAttribute(
        wt.HWND(hwnd), DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)
    )
    # Drop the 1 px border, which can show whatever is behind the window.
    return rect.left + 1, rect.top + 1, rect.right - 1, rect.bottom - 1


def grab(widget, name: str) -> None:
    widget.update()
    OUT.mkdir(parents=True, exist_ok=True)
    ImageGrab.grab(bbox=window_rect(widget), all_screens=True).save(OUT / name)
    print("saved", OUT / name)


app = gui.App()
root = app.root
root.geometry("+20+20")
root.attributes("-topmost", True)


def step1() -> None:
    app._show_settings()
    win = app._settings_window
    win.update()
    root.update()
    # Same height for both so the images line up in the README; never taller than
    # the screen (GitHub's runners use 1024x768) and never shorter than either.
    height = max(win.winfo_height(), root.winfo_height())
    print("natural heights: main", root.winfo_height(), "settings", win.winfo_height())
    root.geometry(f"{root.winfo_width()}x{height}+20+20")
    win.geometry(f"{win.winfo_width()}x{height}+20+20")
    win.withdraw()  # one window at a time: the screen is too small for both
    root.lift()
    root.after(1200, lambda: step2(win))


def step2(win) -> None:
    grab(root, "window-main.png")
    win.deiconify()
    win.attributes("-topmost", True)
    win.lift()
    root.after(1200, lambda: step3(win))


def step3(win) -> None:
    grab(win, "window-settings.png")
    app._quit()


root.after(2500, step1)
app.run()
