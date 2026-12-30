"""The 4 compact 320x170 views for ZeroReview."""

from __future__ import annotations

from typing import List, Optional

from PIL import Image, ImageDraw

from .config import Config
from .github_client import ReviewPR
from .gfx import (
    CARD_BORDER,
    CARD_BORDER_SEL,
    CARD_FILL,
    CARD_SELECTED,
    COL_CLOSED,
    COL_MERGED,
    COL_OPEN,
    COL_PENDING,
    COL_UNKNOWN,
    TEXT_DIM,
    TEXT_PRI,
    TEXT_SEC,
    WIDTH,
    ci_color,
    draw_badge,
    draw_status_bar,
    draw_tab_bar,
    draw_toast,
    font,
    glass_card,
    make_bg,
    state_color,
    truncate_text,
    wrap_text,
)


def _header(
    img: Image.Image,
    title: str,
    time_str: str,
    battery_pct: Optional[int],
    charging: bool,
    wifi_ok: bool,
    rate_remaining: Optional[int],
    syncing: bool,
    active_tab: int,
    rate_unit: str = "h",
) -> ImageDraw.ImageDraw:
    d = ImageDraw.Draw(img)
    draw_status_bar(d, title, time_str, battery_pct, charging, wifi_ok, rate_remaining, syncing, rate_unit=rate_unit)
    draw_tab_bar(d, active_tab)
    return d


def render_queue(
    prs: List[ReviewPR],
    selected_idx: int,
    cfg: Config,
    time_str: str,
    battery_pct: Optional[int],
    charging: bool,
    wifi_ok: bool,
    rate_remaining: Optional[int] = None,
    syncing: bool = False,
    error: str = "",
    toast: str = "",
    rate_unit: str = "h",
) -> Image.Image:
    img = make_bg()
    d = _header(img, "ZeroReview", time_str, battery_pct, charging, wifi_ok, rate_remaining, syncing, 0, rate_unit=rate_unit)

    # Sub-header bar: owner + counts + [U] hint
    n_open = sum(1 for p in prs if p.state == "open")
    n_merged = sum(1 for p in prs if p.state == "merged")
    f_xs = font(9, bold=True)
    owner_lbl = f"@{cfg.github_user}" if cfg.github_user else "No user"
    d.text((8, 21), truncate_text(d, owner_lbl, f_xs, 118), font=f_xs, fill=TEXT_SEC)
    draw_badge(d, 134, 20, f"{n_open} OPEN", (52, 36, 16), COL_OPEN, fsize=9)
    draw_badge(d, 198, 20, f"{n_merged} LIVE", (14, 48, 36), COL_MERGED, fsize=9)
    u_lbl = "U:User"
    uw = int(d.textlength(u_lbl, font=f_xs) + 10)
    d.rounded_rectangle((WIDTH - 7 - uw, 20, WIDTH - 7, 33), radius=4, outline=COL_PENDING, width=1)
    d.text((WIDTH - 2 - uw, 21), u_lbl, font=f_xs, fill=COL_PENDING)

    if not prs:
        glass_card(img, (8, 42, WIDTH - 8, 138), radius=8)
        d = ImageDraw.Draw(img)
        if not cfg.github_user:
            msg = "Press U to set GitHub user"
            hint = "ENTER to save  •  No SSH needed"
        else:
            msg = error if error else ("Loading your PRs..." if syncing else "No PRs found")
            hint = "Press R to refresh  •  U to change user"
        tw = d.textlength(msg, font=font(10, bold=True))
        d.text(((WIDTH - tw) / 2, 74), truncate_text(d, msg, font(10, bold=True), WIDTH - 32), font=font(10, bold=True), fill=TEXT_SEC)
        hw = d.textlength(hint, font=font(9))
        d.text(((WIDTH - hw) / 2, 96), hint, font=font(9), fill=TEXT_DIM)
        draw_toast(img, toast)
        return img

    # Visible window of 4 compact PR cards
    visible = 4
    start = max(0, min(selected_idx - 1, len(prs) - visible))
    y = 37
    row_h = 26
    f_pkg = font(11, bold=True)
    f_meta = font(9, bold=False)

    for i in range(start, min(len(prs), start + visible)):
        pr = prs[i]
        is_sel = i == selected_idx
        glass_card(
            img,
            (7, y, WIDTH - 7, y + row_h),
            radius=6,
            fill=CARD_SELECTED if is_sel else CARD_FILL,
            outline=CARD_BORDER_SEL if is_sel else CARD_BORDER,
        )
        d = ImageDraw.Draw(img)
        sc = state_color(pr.state)
        # Left vertical status bar
        d.rounded_rectangle((9, y + 4, 12, y + row_h - 4), radius=2, fill=sc)
        # Package name + version
        ver = f" v{pr.version}" if pr.version else ""
        label = truncate_text(d, f"{pr.display_pkg}{ver}", f_pkg, 168)
        d.text((17, y + 1), label, font=f_pkg, fill=TEXT_PRI)
        # Meta line
        meta = truncate_text(d, f"#{pr.number} @{pr.author} {pr.short_time}", f_meta, 196)
        d.text((17, y + 13), meta, font=f_meta, fill=TEXT_SEC)

        # Right side: CI dot + state pill
        st_txt = pr.state.upper()
        st_f = font(8, bold=True)
        st_w = int(d.textlength(st_txt, font=st_f) + 10)
        sx = WIDTH - 11 - st_w
        d.rounded_rectangle((sx, y + 6, sx + st_w, y + 20), radius=4, fill=sc)
        d.text((sx + 5, y + 8), st_txt, font=st_f, fill=(10, 14, 24))
        # CI dot left of badge
        d.ellipse((sx - 10, y + 10, sx - 4, y + 16), fill=ci_color(pr.ci_state))
        y += row_h + 3

    draw_toast(img, toast)
    return img


def render_detail(
    pr: Optional[ReviewPR],
    cfg: Config,
    time_str: str,
    battery_pct: Optional[int],
    charging: bool,
    wifi_ok: bool,
    rate_remaining: Optional[int] = None,
    syncing: bool = False,
    toast: str = "",
    rate_unit: str = "h",
) -> Image.Image:
    img = make_bg()
    d = _header(img, "PR Detail", time_str, battery_pct, charging, wifi_ok, rate_remaining, syncing, 1, rate_unit=rate_unit)

    if pr is None:
        glass_card(img, (8, 34, WIDTH - 8, 138), radius=8)
        d = ImageDraw.Draw(img)
        d.text((20, 76), "Select a PR in Queue and press ENTER", font=font(10), fill=TEXT_SEC)
        draw_toast(img, toast)
        return img

    # Top PR summary card
    sc = state_color(pr.state)
    glass_card(img, (7, 23, WIDTH - 7, 57), radius=6, fill=CARD_FILL, outline=CARD_BORDER)
    d = ImageDraw.Draw(img)
    title_str = f"#{pr.number} {pr.display_pkg}" + (f" v{pr.version}" if pr.version else "")
    d.text((13, 27), truncate_text(d, title_str, font(11, bold=True), 222), font=font(11, bold=True), fill=TEXT_PRI)
    st_w = int(d.textlength(pr.state.upper(), font=font(9, bold=True)) + 10)
    draw_badge(d, WIDTH - 13 - st_w, 26, pr.state.upper(), sc, (10, 14, 24), fsize=9)
    d.text((13, 42), truncate_text(d, f"by @{pr.author}  •  {pr.short_time}", font(9), 290), font=font(9), fill=TEXT_SEC)

    # CI checks card
    glass_card(img, (7, 61, WIDTH - 7, 108), radius=6)
    d = ImageDraw.Draw(img)
    d.text((13, 63), "CI CHECKS", font=font(8, bold=True), fill=TEXT_SEC)
    if not pr.checks:
        d.text((13, 80), "No check runs loaded. Press R to fetch.", font=font(9), fill=TEXT_SEC)
    else:
        col_x = [13, 165]
        for idx, ck in enumerate(pr.checks[:4]):
            cx = col_x[idx % 2]
            cy = 76 + (idx // 2) * 15
            if ck.status != "completed":
                cc = COL_PENDING
                mark = ".."
            elif ck.conclusion == "success":
                cc = COL_MERGED
                mark = "OK"
            elif ck.conclusion in ("failure", "timed_out"):
                cc = COL_CLOSED
                mark = "NO"
            else:
                cc = COL_UNKNOWN
                mark = "--"
            d.rounded_rectangle((cx, cy + 1, cx + 19, cy + 13), radius=3, fill=cc)
            d.text((cx + 2, cy + 1), mark, font=font(8, bold=True), fill=(10, 14, 24))
            d.text((cx + 23, cy), truncate_text(d, ck.name, font(9), 124), font=font(9), fill=TEXT_PRI)

    # Latest comment card
    glass_card(img, (7, 112, WIDTH - 7, 151), radius=6)
    d = ImageDraw.Draw(img)
    who = f"@{pr.last_comment_author}" if pr.last_comment_author else "LATEST COMMENT"
    d.text((13, 114), who.upper(), font=font(8, bold=True), fill=COL_PENDING)
    if pr.last_comment_body:
        lines = wrap_text(d, pr.last_comment_body, font(9), WIDTH - 28, max_lines=2)
        for li, line in enumerate(lines):
            d.text((13, 126 + li * 11), line, font=font(9), fill=TEXT_PRI)
    else:
        d.text((13, 128), "No review comments yet.", font=font(9), fill=TEXT_DIM)

    draw_toast(img, toast)
    return img


def _sync_pill(d: ImageDraw.ImageDraw, cx: int, cy: int, title: str, state: str, sub: str) -> None:
    if state == "ok":
        col = COL_MERGED
        sym = "OK"
    elif state == "wait":
        col = COL_OPEN
        sym = ".."
    elif state == "fail":
        col = COL_CLOSED
        sym = "X"
    else:
        col = COL_UNKNOWN
        sym = "?"
    r = 16
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(18, 28, 46), outline=col, width=2)
    sw = d.textlength(sym, font=font(10, bold=True))
    d.text((cx - sw / 2, cy - 6), sym, font=font(10, bold=True), fill=col)
    tw = d.textlength(title, font=font(9, bold=True))
    d.text((cx - tw / 2, cy + 19), title, font=font(9, bold=True), fill=TEXT_PRI)
    sw2 = d.textlength(sub, font=font(9))
    d.text((cx - sw2 / 2, cy + 31), sub, font=font(9), fill=TEXT_SEC)


def render_sync(
    pr: Optional[ReviewPR],
    cfg: Config,
    time_str: str,
    battery_pct: Optional[int],
    charging: bool,
    wifi_ok: bool,
    rate_remaining: Optional[int] = None,
    syncing: bool = False,
    toast: str = "",
    rate_unit: str = "h",
) -> Image.Image:
    img = make_bg()
    d = _header(img, "Store Sync", time_str, battery_pct, charging, wifi_ok, rate_remaining, syncing, 2, rate_unit=rate_unit)

    if pr is None:
        glass_card(img, (8, 34, WIDTH - 8, 138), radius=8)
        d = ImageDraw.Draw(img)
        d.text((34, 76), "Select a PR to inspect pipeline sync", font=font(10), fill=TEXT_SEC)
        draw_toast(img, toast)
        return img

    pkg_line = f"{pr.display_pkg}" + (f" v{pr.version}" if pr.version else "") + f"  (#{pr.number})"
    d.text((12, 24), truncate_text(d, pkg_line, font(11, bold=True), 296), font=font(11, bold=True), fill=TEXT_PRI)
    d.text((12, 38), "3-stage CardputerZero publishing pipeline", font=font(9), fill=TEXT_SEC)

    glass_card(img, (7, 54, WIDTH - 7, 130), radius=8)
    d = ImageDraw.Draw(img)

    # Connector lines
    y_c = 80
    d.line((62, y_c, 160, y_c), fill=(52, 68, 96), width=2)
    d.line((160, y_c, 258, y_c), fill=(52, 68, 96), width=2)

    # Stage 1: PR Review
    if pr.state == "merged":
        s1, s1_sub = "ok", "Merged"
    elif pr.state == "closed":
        s1, s1_sub = "fail", "Closed"
    else:
        s1, s1_sub = "wait", "In Review"

    # Stage 2: Global Registry
    if pr.global_synced is True:
        s2, s2_sub = "ok", "Live"
    elif pr.global_synced is False:
        s2, s2_sub = "wait", "Pending"
    else:
        s2, s2_sub = "unk", "Unchecked"

    # Stage 3: CN OSS Mirror
    if pr.cn_synced is True:
        s3, s3_sub = "ok", "Synced"
    elif pr.cn_synced is False:
        s3, s3_sub = "wait", "Pending"
    else:
        s3, s3_sub = "unk", "Unchecked"

    _sync_pill(d, 62, y_c, "PR Review", s1, s1_sub)
    _sync_pill(d, 160, y_c, "Global Hub", s2, s2_sub)
    _sync_pill(d, 258, y_c, "CN Mirror", s3, s3_sub)

    d.text((12, 136), "Press S or R to probe Global & CN registries", font=font(9), fill=TEXT_SEC)
    draw_toast(img, toast)
    return img


def render_settings(
    cfg: Config,
    time_str: str,
    battery_pct: Optional[int],
    charging: bool,
    wifi_ok: bool,
    rate_remaining: Optional[int] = None,
    rate_limit: Optional[int] = None,
    toast: str = "",
    rate_unit: str = "h",
) -> Image.Image:
    img = make_bg()
    _header(img, "Config", time_str, battery_pct, charging, wifi_ok, rate_remaining, False, 3, rate_unit=rate_unit)

    rows = [
        ("REPO", cfg.repo, ""),
        ("MODE", "My Submissions Only", ""),
        ("USER", cfg.github_user or "(press U to set)", "[U]"),
        ("TOKEN", "Configured (5000/hr)" if cfg.github_token else "Anonymous (60/hr)", "config.json"),
        ("POLL", f"Every {cfg.poll_interval_sec // 60} min", "[P]"),
        ("SOUND", "ON" if cfg.sound_alert else "OFF", "[A]"),
    ]
    y = 24
    rh = 18
    for key, val, hint in rows:
        glass_card(img, (7, y, WIDTH - 7, y + rh), radius=5)
        d = ImageDraw.Draw(img)
        d.text((14, y + 3), key, font=font(9, bold=True), fill=COL_PENDING)
        d.text((68, y + 3), truncate_text(d, val, font(9), 182), font=font(9), fill=TEXT_PRI)
        if hint:
            hw = d.textlength(hint, font=font(8, bold=True))
            d.text((WIDTH - 14 - hw, y + 4), hint, font=font(8, bold=True), fill=TEXT_SEC)
        y += rh + 3

    d = ImageDraw.Draw(img)
    quota = f"{rate_remaining}/{rate_limit} per {rate_unit}" if (rate_remaining is not None and rate_limit is not None) else "--"
    d.text((10, 143), f"API quota: {quota}  •  HOLD ESC to exit", font=font(8), fill=TEXT_SEC)
    draw_toast(img, toast)
    return img


def draw_user_input_modal(img: Image.Image, text_buf: str) -> None:
    """Centered overlay for typing a GitHub username with the 46-key keyboard."""
    x0, y0, x1, y1 = 22, 46, WIDTH - 22, 124
    glass_card(img, (x0, y0, x1, y1), radius=8, fill=(10, 16, 30, 245), outline=(56, 189, 248, 220), width=2)
    d = ImageDraw.Draw(img)
    d.text((x0 + 14, y0 + 10), "Enter GitHub Username", font=font(10, bold=True), fill=TEXT_PRI)
    # Input box
    d.rounded_rectangle((x0 + 14, y0 + 30, x1 - 14, y0 + 52), radius=5, fill=(22, 32, 52), outline=COL_PENDING, width=1)
    shown = text_buf + "_"
    d.text((x0 + 20, y0 + 34), truncate_text(d, shown, font(11, bold=True), (x1 - x0) - 44), font=font(11, bold=True), fill=COL_MERGED)
    d.text((x0 + 14, y0 + 59), "ENTER: Save & View Mine   ESC: Cancel", font=font(8, bold=False), fill=TEXT_SEC)


def draw_esc_progress(img: Image.Image, progress: float) -> None:
    """Centered hold-ESC-to-exit progress bar (1.5s)."""
    progress = max(0.0, min(1.0, progress))
    pw, ph = 186, 34
    x0 = (WIDTH - pw) // 2
    y0 = 68
    glass_card(img, (x0, y0, x0 + pw, y0 + ph), radius=8, fill=(15, 23, 42, 238), outline=(248, 113, 113, 210), width=1)
    d = ImageDraw.Draw(img)
    txt = "Hold ESC to exit..."
    tw = d.textlength(txt, font=font(9, bold=True))
    d.text((x0 + (pw - tw) / 2, y0 + 5), txt, font=font(9, bold=True), fill=(255, 240, 240))
    bx0, bx1 = x0 + 14, x0 + pw - 14
    d.rounded_rectangle((bx0, y0 + 21, bx1, y0 + 27), radius=3, fill=(52, 62, 82))
    fw = max(4, int((bx1 - bx0) * progress))
    d.rounded_rectangle((bx0, y0 + 21, bx0 + fw, y0 + 27), radius=3, fill=COL_CLOSED)
