#!/usr/bin/env python3
"""ZeroReview — Personal CardputerZero AppStore (cardputer.cc) review tracker."""

from __future__ import annotations

import argparse
import math
import os
import struct
import subprocess
import threading
import time
import wave
from typing import Optional

from zeroreview.config import Config
from zeroreview.github_client import (
    ReviewPR,
    check_registry_sync,
    fetch_my_prs,
    fetch_pr_details,
    load_cache,
    make_demo_prs,
)
from zeroreview.sysinfo import get_battery, get_time_str, is_wifi_connected
from zeroreview.views import (
    draw_esc_progress,
    draw_user_input_modal,
    render_detail,
    render_queue,
    render_settings,
    render_sync,
)

POLL_CHOICES = [120, 300, 600, 900]
CHIME_PATH = "/tmp/zr_chime.wav"
REFRESH_COOLDOWN_SEC = 3.0


def _ensure_chime_wav() -> str:
    if os.path.exists(CHIME_PATH):
        return CHIME_PATH
    sr = 22050
    dur = 0.14
    n = int(sr * dur)
    frames = bytearray()
    for i in range(n):
        t = i / sr
        env = math.sin(math.pi * i / n)
        freq = 880.0 if t < 0.07 else 1175.0
        val = int(12000 * env * math.sin(2.0 * math.pi * freq * t))
        frames += struct.pack("<h", val)
    with wave.open(CHIME_PATH, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))
    return CHIME_PATH


def beep() -> None:
    """Play a gentle two-tone chime via aplay, with terminal bell fallback."""
    try:
        wav = _ensure_chime_wav()
        subprocess.Popen(
            ["aplay", "-q", wav],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        try:
            print("\a", end="", flush=True)
        except Exception:
            pass


def run_demo(out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    cfg = Config(github_user="hebian", poll_interval_sec=300)
    prs = make_demo_prs()
    t = "19:30"
    render_queue(prs, 0, cfg, t, 86, False, True, rate_remaining=54, rate_unit="m").save(os.path.join(out_dir, "01_queue.png"))
    render_detail(prs[0], cfg, t, 86, False, True, rate_remaining=54, rate_unit="h").save(os.path.join(out_dir, "02_detail.png"))
    render_sync(prs[2], cfg, t, 86, False, True, rate_remaining=54, rate_unit="h").save(os.path.join(out_dir, "03_sync.png"))
    render_settings(cfg, t, 86, False, True, rate_remaining=54, rate_limit=60, rate_unit="h").save(os.path.join(out_dir, "04_settings.png"))
    print(f"Saved 4 demo screenshots to {out_dir}")


def run_preview() -> None:
    cfg = Config.load()
    if not cfg.github_user:
        print("No github_user configured in ~/.config/zeroreview/config.json")
        return
    res = fetch_my_prs(cfg)
    print(f"Fetched {len(res.prs)} PRs for @{cfg.github_user} (rate={res.rate_remaining}/{res.rate_unit}, error={res.error!r})")
    for p in res.prs:
        print(f"  #{p.number:<4} [{p.state:<6}] {p.display_pkg} {p.version} ({p.short_time})")


def run_fb() -> None:
    from zeroreview.fb import Framebuffer
    from zeroreview.input_evdev import EvdevReader

    cfg = Config.load()
    fb = Framebuffer()
    ev = EvdevReader()

    lock = threading.Lock()
    cached = load_cache()
    state = {
        "prs": cached.prs,
        "selected": 0,
        "page": 0,
        "syncing": False,
        "rate_rem": cached.rate_remaining,
        "rate_lim": cached.rate_limit,
        "rate_unit": cached.rate_unit,
        "error": "",
        "toast": "",
        "toast_until": 0.0,
        "last_poll": 0.0,
        "last_manual": 0.0,
        "prev_states": {p.number: p.state for p in cached.prs},
        "editing_user": False,
        "user_buf": cfg.github_user,
    }

    def set_toast(msg: str, dur: float = 2.0) -> None:
        state["toast"] = msg
        state["toast_until"] = time.time() + dur

    def bg_refresh_queue() -> None:
        with lock:
            if state["syncing"]:
                return
            state["syncing"] = True
        try:
            if not cfg.github_user:
                with lock:
                    state["prs"] = []
                    state["error"] = ""
                    state["last_poll"] = time.time()
                return
            res = fetch_my_prs(cfg)
            with lock:
                changed = False
                for p in res.prs:
                    old = state["prev_states"].get(p.number)
                    if old and old != p.state:
                        changed = True
                        set_toast(f"#{p.number} -> {p.state.upper()}", 3.0)
                    state["prev_states"][p.number] = p.state
                if res.prs or not res.error:
                    state["prs"] = res.prs
                if res.rate_remaining is not None:
                    state["rate_rem"] = res.rate_remaining
                if res.rate_limit is not None:
                    state["rate_lim"] = res.rate_limit
                state["rate_unit"] = res.rate_unit
                state["error"] = res.error
                state["last_poll"] = time.time()
                if res.error:
                    set_toast(res.error[:24], 2.2)
            if changed and cfg.sound_alert:
                beep()
        finally:
            with lock:
                state["syncing"] = False

    def bg_check_sync(pr: ReviewPR) -> None:
        with lock:
            if state["syncing"]:
                return
            state["syncing"] = True
        try:
            check_registry_sync(cfg, pr)
            with lock:
                set_toast(f"Probed {pr.display_pkg}", 1.5)
        finally:
            with lock:
                state["syncing"] = False

    def bg_refresh_detail(pr: ReviewPR) -> None:
        with lock:
            if state["syncing"]:
                return
            state["syncing"] = True
        try:
            rem, err = fetch_pr_details(cfg, pr)
            with lock:
                if rem is not None:
                    state["rate_rem"] = rem
                    state["rate_unit"] = "h"
                if err:
                    if "403" in err or "429" in err:
                        set_toast("API rate limit (wait)", 2.2)
                    elif "timed out" in err.lower():
                        set_toast("Network timeout", 2.2)
                    else:
                        set_toast(err[:24], 2.2)
                else:
                    set_toast(f"Synced #{pr.number}", 1.5)
        finally:
            with lock:
                state["syncing"] = False

    def can_manual_refresh() -> bool:
        now = time.time()
        if now - state["last_manual"] < REFRESH_COOLDOWN_SEC:
            set_toast("Wait a moment...", 1.0)
            return False
        state["last_manual"] = now
        return True

    # Initial async fetch
    threading.Thread(target=bg_refresh_queue, daemon=True).start()
    esc_down_at: Optional[float] = None
    running = True

    try:
        while running:
            now = time.time()
            if not state["syncing"] and now - state["last_poll"] >= cfg.poll_interval_sec:
                threading.Thread(target=bg_refresh_queue, daemon=True).start()

            if state["editing_user"]:
                for tok in ev.poll_text_events(timeout=0.05):
                    if tok == "ESC":
                        state["editing_user"] = False
                        set_toast("Cancelled", 1.2)
                    elif tok == "BACK":
                        state["user_buf"] = state["user_buf"][:-1]
                    elif tok == "ENTER":
                        new_user = state["user_buf"].strip()
                        cfg.github_user = new_user
                        cfg.save()
                        state["editing_user"] = False
                        state["selected"] = 0
                        state["last_manual"] = time.time()
                        set_toast(f"User: {new_user or 'cleared'}", 1.8)
                        threading.Thread(target=bg_refresh_queue, daemon=True).start()
                    elif len(state["user_buf"]) < 39:
                        state["user_buf"] += tok
                esc_down_at = None
            else:
                for key, val in ev.poll_events(timeout=0.05):
                    if key == "ESC":
                        if val == 1:
                            esc_down_at = time.time()
                        elif val == 0:
                            esc_down_at = None
                        continue
                    if val not in (1, 2):
                        continue
                    with lock:
                        visible = state["prs"]
                        cur_pr = visible[state["selected"]] if (visible and 0 <= state["selected"] < len(visible)) else None

                    if key in ("1", "2", "3", "4"):
                        state["page"] = int(key) - 1
                        if state["page"] == 1 and cur_pr and not cur_pr.checks and not state["syncing"]:
                            threading.Thread(target=bg_refresh_detail, args=(cur_pr,), daemon=True).start()
                        elif state["page"] == 2 and cur_pr and cur_pr.global_synced is None and not state["syncing"]:
                            threading.Thread(target=bg_check_sync, args=(cur_pr,), daemon=True).start()
                    elif key in ("LEFT", "["):
                        state["page"] = (state["page"] - 1) % 4
                    elif key in ("RIGHT", "]"):
                        state["page"] = (state["page"] + 1) % 4
                    elif key == "UP" and state["page"] == 0 and visible:
                        state["selected"] = max(0, state["selected"] - 1)
                    elif key == "DOWN" and state["page"] == 0 and visible:
                        state["selected"] = min(len(visible) - 1, state["selected"] + 1)
                    elif key == "ENTER" and state["page"] == 0 and cur_pr:
                        state["page"] = 1
                        if not cur_pr.checks:
                            threading.Thread(target=bg_refresh_detail, args=(cur_pr,), daemon=True).start()
                    elif key in ("BACK", "SPACE") and state["page"] != 0:
                        state["page"] = 0
                    elif key == "r":
                        if can_manual_refresh():
                            if state["page"] == 1 and cur_pr:
                                threading.Thread(target=bg_refresh_detail, args=(cur_pr,), daemon=True).start()
                            elif state["page"] == 2 and cur_pr:
                                threading.Thread(target=bg_check_sync, args=(cur_pr,), daemon=True).start()
                            else:
                                threading.Thread(target=bg_refresh_queue, daemon=True).start()
                    elif key == "s" and cur_pr:
                        if can_manual_refresh():
                            threading.Thread(target=bg_check_sync, args=(cur_pr,), daemon=True).start()
                    elif key in ("u", "m"):
                        state["user_buf"] = cfg.github_user
                        state["editing_user"] = True
                    elif key == "p":
                        try:
                            idx = (POLL_CHOICES.index(cfg.poll_interval_sec) + 1) % len(POLL_CHOICES)
                        except ValueError:
                            idx = 1
                        cfg.poll_interval_sec = POLL_CHOICES[idx]
                        cfg.save()
                        set_toast(f"Poll: {cfg.poll_interval_sec // 60} min", 1.5)
                    elif key == "a":
                        cfg.sound_alert = not cfg.sound_alert
                        cfg.save()
                        set_toast(f"Sound: {'ON' if cfg.sound_alert else 'OFF'}", 1.5)
                        if cfg.sound_alert:
                            beep()

            esc_progress = 0.0
            if esc_down_at is not None and not state["editing_user"]:
                esc_progress = (time.time() - esc_down_at) / 1.5
                if esc_progress >= 1.0:
                    running = False
                    break

            toast = state["toast"] if time.time() < state["toast_until"] else ""
            batt, chg = get_battery()
            wifi = is_wifi_connected()
            t_str = get_time_str()
            with lock:
                visible = state["prs"]
                if state["selected"] >= len(visible):
                    state["selected"] = max(0, len(visible) - 1)
                cur_pr = visible[state["selected"]] if visible else None
                page = state["page"]
                if page == 0:
                    frame = render_queue(visible, state["selected"], cfg, t_str, batt, chg, wifi, state["rate_rem"], state["syncing"], state["error"], toast, rate_unit=state["rate_unit"])
                elif page == 1:
                    frame = render_detail(cur_pr, cfg, t_str, batt, chg, wifi, state["rate_rem"], state["syncing"], toast, rate_unit=state["rate_unit"])
                elif page == 2:
                    frame = render_sync(cur_pr, cfg, t_str, batt, chg, wifi, state["rate_rem"], state["syncing"], toast, rate_unit=state["rate_unit"])
                else:
                    frame = render_settings(cfg, t_str, batt, chg, wifi, state["rate_rem"], state["rate_lim"], toast, rate_unit=state["rate_unit"])
                if state["editing_user"]:
                    draw_user_input_modal(frame, state["user_buf"])
                elif esc_progress > 0.05:
                    draw_esc_progress(frame, esc_progress)
            fb.blit(frame)
            time.sleep(0.05)
    finally:
        ev.close()
        fb.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="ZeroReview — Personal CardputerZero AppStore review tracker")
    parser.add_argument("--fb", action="store_true", help="Run on CardputerZero /dev/fb0 + evdev")
    parser.add_argument("--demo", action="store_true", help="Render 320x170 demo screenshots")
    parser.add_argument("--out", default="screenshots", help="Output directory for --demo")
    parser.add_argument("--preview", action="store_true", help="Fetch your live PR list to stdout")
    args = parser.parse_args()

    if args.demo:
        run_demo(args.out)
    elif args.preview:
        run_preview()
    elif args.fb:
        run_fb()
    else:
        run_preview()


if __name__ == "__main__":
    main()
