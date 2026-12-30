"""Non-blocking evdev keyboard reader for CardputerZero (tca8418c) with bare arrows."""

from __future__ import annotations

import select
from typing import List, Optional, Tuple

try:
    import evdev
    from evdev import ecodes
except ImportError:
    evdev = None  # type: ignore
    ecodes = None  # type: ignore


# Supports CardputerZero 46-key bare arrows (F=UP, X=DOWN, Z=LEFT, C=RIGHT)
# plus standard Fn+arrows and Vim HJKL.
KEY_MAP = {
    "KEY_LEFT": "LEFT",
    "KEY_RIGHT": "RIGHT",
    "KEY_UP": "UP",
    "KEY_DOWN": "DOWN",
    # Bare 46-key arrow legends
    "KEY_Z": "LEFT",
    "KEY_C": "RIGHT",
    "KEY_F": "UP",
    "KEY_X": "DOWN",
    # Vim secondary arrows
    "KEY_H": "LEFT",
    "KEY_L": "RIGHT",
    "KEY_K": "UP",
    "KEY_J": "DOWN",
    # Controls
    "KEY_ENTER": "ENTER",
    "KEY_KPENTER": "ENTER",
    "KEY_SPACE": "SPACE",
    "KEY_ESC": "ESC",
    "KEY_BACKSPACE": "BACK",
    "KEY_TAB": "TAB",
    "KEY_LEFTBRACE": "[",
    "KEY_RIGHTBRACE": "]",
    "KEY_1": "1",
    "KEY_2": "2",
    "KEY_3": "3",
    "KEY_4": "4",
    # Actions (avoiding Z/X/C/F bare arrows)
    "KEY_R": "r",  # refresh now
    "KEY_M": "m",  # cycle filter: all -> mine -> open
    "KEY_S": "s",  # check store registry sync
    "KEY_A": "a",  # toggle sound alert
    "KEY_P": "p",  # cycle poll interval
    "KEY_U": "u",  # edit GitHub username
}


class EvdevReader:
    def __init__(self, device_path: str = "/dev/input/cardputer-zero-internal", grab: bool = True) -> None:
        self.device_path = device_path
        self.dev: Optional["evdev.InputDevice"] = None
        self._grabbed = False
        if evdev is not None:
            try:
                self.dev = evdev.InputDevice(device_path)
            except Exception:
                for path in evdev.list_devices():
                    try:
                        d = evdev.InputDevice(path)
                        if "tca8418" in d.name.lower():
                            self.dev = d
                            break
                    except Exception:
                        continue
            if self.dev is not None and grab:
                try:
                    self.dev.grab()
                    self._grabbed = True
                except Exception:
                    pass

    def poll_events(self, timeout: float = 0.05) -> List[Tuple[str, int]]:
        """Return list of (mapped_key_name, value) where 1=down, 2=repeat, 0=up."""
        if self.dev is None:
            return []
        out: List[Tuple[str, int]] = []
        try:
            r, _, _ = select.select([self.dev.fd], [], [], timeout)
            if not r:
                return []
            for ev in self.dev.read():
                if ev.type == ecodes.EV_KEY and ev.value in (0, 1, 2):
                    code_name = ecodes.KEY.get(ev.code, "")
                    if isinstance(code_name, list):
                        code_name = code_name[0]
                    mapped = KEY_MAP.get(code_name)
                    if mapped:
                        out.append((mapped, ev.value))
        except Exception:
            pass
        return out

    def poll_text_events(self, timeout: float = 0.05) -> List[str]:
        """Return typed username tokens ('a'-'z','0'-'9','-','BACK','ENTER','ESC')."""
        if self.dev is None:
            return []
        out: List[str] = []
        try:
            r, _, _ = select.select([self.dev.fd], [], [], timeout)
            if not r:
                return []
            for ev in self.dev.read():
                if ev.type != ecodes.EV_KEY or ev.value not in (1, 2):
                    continue
                code_name = ecodes.KEY.get(ev.code, "")
                if isinstance(code_name, list):
                    code_name = code_name[0]
                if code_name in ("KEY_ENTER", "KEY_KPENTER"):
                    out.append("ENTER")
                elif code_name == "KEY_BACKSPACE":
                    out.append("BACK")
                elif code_name == "KEY_ESC":
                    out.append("ESC")
                elif code_name == "KEY_MINUS":
                    out.append("-")
                elif code_name.startswith("KEY_") and len(code_name) == 5:
                    ch = code_name[4].lower()
                    if ch.isalnum():
                        out.append(ch)
        except Exception:
            pass
        return out

    def close(self) -> None:
        if self.dev is not None:
            if self._grabbed:
                try:
                    self.dev.ungrab()
                except Exception:
                    pass
                self._grabbed = False
            try:
                self.dev.close()
            except Exception:
                pass
