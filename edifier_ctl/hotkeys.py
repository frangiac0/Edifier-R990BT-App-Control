"""System-wide keyboard shortcuts (Windows), so the speaker can be controlled
while the app is minimized or in the tray.

RegisterHotKey delivers WM_HOTKEY to the thread that registered the keys, so a
small dedicated thread registers them and runs its own message loop. Keys that
another program already owns are skipped and reported.
"""

from __future__ import annotations

import sys
import threading
from typing import Callable

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012

VK = {"up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "space": 0x20,
      "1": 0x31, "2": 0x32, "3": 0x33, "e": 0x45}

# (key, action, label shown to the user). All use Ctrl+Alt.
SHORTCUTS = (
    ("up", "volume_up", "Ctrl+Alt+\u2191"),
    ("down", "volume_down", "Ctrl+Alt+\u2193"),
    ("space", "play_pause", "Ctrl+Alt+Space"),
    ("right", "next", "Ctrl+Alt+\u2192"),
    ("left", "previous", "Ctrl+Alt+\u2190"),
    ("1", "source_1", "Ctrl+Alt+1"),
    ("2", "source_2", "Ctrl+Alt+2"),
    ("3", "source_3", "Ctrl+Alt+3"),
    ("e", "next_eq", "Ctrl+Alt+E"),
)


def available() -> bool:
    return sys.platform == "win32"


class Hotkeys:
    def __init__(self, on_action: Callable[[str], None]) -> None:
        self._on_action = on_action
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self.failed: list[str] = []

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if not available() or self.running:
            return
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,), name="hotkeys", daemon=True)
        self._thread.start()
        ready.wait(2)

    def stop(self) -> None:
        if self.running and self._thread_id:
            import ctypes

            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join(2)
        self._thread = None
        self._thread_id = 0

    def _run(self, ready: threading.Event) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        actions = {}
        self.failed = []
        for ident, (key, action, label) in enumerate(SHORTCUTS, start=1):
            if user32.RegisterHotKey(None, ident, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK[key]):
                actions[ident] = action
            else:
                self.failed.append(label)
        ready.set()
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam in actions:
                    try:
                        self._on_action(actions[msg.wParam])
                    except Exception:
                        pass
        finally:
            for ident in actions:
                user32.UnregisterHotKey(None, ident)
