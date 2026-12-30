"""Lightweight battery, charging, Wi-Fi, and clock helpers for CardputerZero."""

from __future__ import annotations

import glob
import os
import time
from typing import Optional, Tuple


def get_time_str() -> str:
    return time.strftime("%H:%M")


def get_battery() -> Tuple[Optional[int], bool]:
    """Return (percent, charging) from /sys/class/power_supply if available."""
    for base in sorted(glob.glob("/sys/class/power_supply/*")):
        cap_p = os.path.join(base, "capacity")
        stat_p = os.path.join(base, "status")
        if os.path.exists(cap_p):
            try:
                pct = int(open(cap_p, "r", encoding="utf-8").read().strip())
                status = ""
                if os.path.exists(stat_p):
                    status = open(stat_p, "r", encoding="utf-8").read().strip().lower()
                return max(0, min(100, pct)), status in ("charging", "full")
            except Exception:
                continue
    return None, False


def is_wifi_connected() -> bool:
    """Quick non-blocking check via /proc/net/wireless or operstate."""
    for iface in ("wlan0", "wlan1"):
        p = f"/sys/class/net/{iface}/operstate"
        if os.path.exists(p):
            try:
                if open(p, "r", encoding="utf-8").read().strip() == "up":
                    return True
            except Exception:
                pass
    # Fallback for desktop testing
    return os.name == "nt"
