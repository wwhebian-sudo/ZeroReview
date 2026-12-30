"""320x170 developer HUD graphics primitives for ZeroReview."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore

WIDTH = 320
HEIGHT = 170

# Palette — clean dark developer HUD inspired by GitHub Dark + iOS clarity
BG_TOP = (10, 14, 24)
BG_BOT = (18, 26, 44)
CARD_FILL = (255, 255, 255, 16)
CARD_SELECTED = (56, 189, 248, 34)
CARD_BORDER = (255, 255, 255, 30)
CARD_BORDER_SEL = (56, 189, 248, 175)

TEXT_PRI = (248, 250, 252)
TEXT_SEC = (196, 210, 228)
TEXT_DIM = (162, 178, 202)

COL_OPEN = (245, 158, 11)     # Amber
COL_MERGED = (52, 211, 153)   # Emerald
COL_CLOSED = (248, 113, 113)  # Coral red
COL_PENDING = (56, 189, 248)  # Sky blue
COL_UNKNOWN = (148, 163, 184) # Slate

FONT_REG_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
]
FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def _find_font(candidates: List[str]) -> str:
    for p in candidates:
        if os.path.exists(p):
            return p
    return ""


_FONT_REG = _find_font(FONT_REG_CANDIDATES)
_FONT_BOLD = _find_font(FONT_BOLD_CANDIDATES)


@lru_cache(maxsize=32)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = _FONT_BOLD if bold else _FONT_REG
    if not path:
        return ImageFont.load_default()
    if path.endswith(".ttc"):
        for idx in (0, 2):
            try:
                return ImageFont.truetype(path, size, index=idx)
            except Exception:
                continue
    return ImageFont.truetype(path, size)


_BG_CACHE: Optional[Image.Image] = None


def make_bg() -> Image.Image:
    global _BG_CACHE
    if _BG_CACHE is not None:
        return _BG_CACHE.copy()
    if np is not None:
        t = np.linspace(0.0, 1.0, HEIGHT, dtype=np.float32)[:, None]
        arr = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
        for ch in range(3):
            arr[:, :, ch] = np.clip(BG_TOP[ch] * (1.0 - t) + BG_BOT[ch] * t, 0, 255).astype(np.uint8)
        img = Image.fromarray(arr, mode="RGB")
    else:
        img = Image.new("RGB", (WIDTH, HEIGHT), BG_TOP)
        d = ImageDraw.Draw(img)
        for y in range(HEIGHT):
            t = y / max(1, HEIGHT - 1)
            col = tuple(int(BG_TOP[c] * (1.0 - t) + BG_BOT[c] * t) for c in range(3))
            d.line((0, y, WIDTH, y), fill=col)
    # Subtle grid accent lines for HUD feel
    d = ImageDraw.Draw(img)
    d.line((0, 18, WIDTH, 18), fill=(36, 48, 72), width=1)
    _BG_CACHE = img
    return img.copy()


def glass_card(
    img: Image.Image,
    box: Tuple[int, int, int, int],
    radius: int = 6,
    fill: Tuple[int, int, int, int] = CARD_FILL,
    outline: Optional[Tuple[int, int, int, int]] = CARD_BORDER,
    width: int = 1,
) -> None:
    x0, y0, x1, y1 = max(0, int(box[0])), max(0, int(box[1])), min(WIDTH, int(box[2])), min(HEIGHT, int(box[3]))
    if x1 <= x0 or y1 <= y0:
        return
    crop = img.crop((x0, y0, x1, y1)).convert("RGBA")
    overlay = Image.new("RGBA", crop.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle((0, 0, x1 - x0 - 1, y1 - y0 - 1), radius=radius, fill=fill, outline=outline, width=width)
    img.paste(Image.alpha_composite(crop, overlay).convert("RGB"), (x0, y0))


def truncate_text(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, max_w: float) -> str:
    if draw.textlength(text, font=fnt) <= max_w:
        return text
    s = text
    while len(s) > 1 and draw.textlength(s + "...", font=fnt) > max_w:
        s = s[:-1]
    return s + "..."


def wrap_text(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, max_w: float, max_lines: int = 2) -> List[str]:
    words = text.replace("\n", " ").split()
    if not words:
        return []
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = cur + " " + w
        if draw.textlength(cand, font=fnt) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            if len(lines) >= max_lines - 1:
                cur = w
                break
            cur = w
    # Append remaining words to last line
    used = sum(len(l.split()) for l in lines)
    rem = " ".join(words[used:])
    lines.append(truncate_text(draw, rem, fnt, max_w))
    return lines[:max_lines]


def state_color(state: str) -> Tuple[int, int, int]:
    if state == "merged":
        return COL_MERGED
    if state == "open":
        return COL_OPEN
    if state == "closed":
        return COL_CLOSED
    return COL_UNKNOWN


def ci_color(ci_state: str) -> Tuple[int, int, int]:
    if ci_state == "pass":
        return COL_MERGED
    if ci_state == "fail":
        return COL_CLOSED
    if ci_state == "pending":
        return COL_PENDING
    return COL_UNKNOWN


def draw_badge(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    bg: Tuple[int, int, int],
    fg: Tuple[int, int, int] = (10, 14, 24),
    fsize: int = 9,
) -> int:
    f = font(fsize, bold=True)
    tw = draw.textlength(text, font=f)
    w = int(tw + 9)
    draw.rounded_rectangle((x, y, x + w, y + 13), radius=4, fill=bg)
    draw.text((x + 4, y + 1), text, font=f, fill=fg)
    return w


def draw_status_bar(
    draw: ImageDraw.ImageDraw,
    title: str,
    time_str: str,
    battery_pct: Optional[int],
    charging: bool,
    wifi_ok: bool,
    rate_remaining: Optional[int] = None,
    syncing: bool = False,
    rate_unit: str = "h",
) -> None:
    f_b = font(10, bold=True)
    f_sm = font(9, bold=False)
    # Left app mark + title
    draw.rounded_rectangle((7, 4, 15, 14), radius=3, fill=COL_PENDING)
    draw.text((9, 3), "Z", font=font(8, bold=True), fill=(10, 14, 24))
    draw.text((19, 3), title, font=f_b, fill=TEXT_PRI)

    x = WIDTH - 7
    # Time
    tw = draw.textlength(time_str, font=f_sm)
    draw.text((x - tw, 4), time_str, font=f_sm, fill=TEXT_PRI)
    x -= tw + 6

    # Battery
    bw, bh = 14, 8
    by = 5
    draw.rounded_rectangle((x - bw, by, x - 2, by + bh), radius=2, outline=TEXT_SEC, width=1)
    draw.rectangle((x - 1, by + 2, x, by + bh - 2), fill=TEXT_SEC)
    if battery_pct is not None:
        fw = max(1, int((bw - 4) * max(0, min(100, battery_pct)) / 100))
        bcol = COL_MERGED if (charging or battery_pct > 25) else COL_CLOSED
        draw.rectangle((x - bw + 2, by + 2, x - bw + 2 + fw, by + bh - 2), fill=bcol)
    x -= bw + 5

    # Wi-Fi dot
    wcol = COL_PENDING if syncing else (COL_MERGED if wifi_ok else COL_CLOSED)
    draw.ellipse((x - 5, 7, x, 12), fill=wcol)
    x -= 9

    # Rate limit pill
    if rate_remaining is not None:
        rt = f"{rate_remaining}/{rate_unit}"
        rf = font(9, bold=True)
        rw = draw.textlength(rt, font=rf)
        low = (rate_remaining < 3) if rate_unit == "m" else (rate_remaining < 10)
        rcol = COL_CLOSED if low else TEXT_SEC
        draw.text((x - rw, 4), rt, font=rf, fill=rcol)


TABS = ["1:Queue", "2:Detail", "3:Sync", "4:Config"]


def draw_tab_bar(draw: ImageDraw.ImageDraw, active_idx: int) -> None:
    f_act = font(9, bold=True)
    f_dim = font(9, bold=False)
    tab_w = 72
    gap = 6
    total_w = len(TABS) * tab_w + (len(TABS) - 1) * gap
    x = (WIDTH - total_w) // 2
    y0, y1 = HEIGHT - 15, HEIGHT - 1
    for i, label in enumerate(TABS):
        if i == active_idx:
            draw.rounded_rectangle((x, y0, x + tab_w, y1), radius=4, fill=(241, 245, 249))
            tw = draw.textlength(label, font=f_act)
            draw.text((x + (tab_w - tw) / 2, y0 + 1), label, font=f_act, fill=(10, 14, 24))
        else:
            draw.rounded_rectangle((x, y0, x + tab_w, y1), radius=4, fill=(28, 38, 58))
            tw = draw.textlength(label, font=f_dim)
            draw.text((x + (tab_w - tw) / 2, y0 + 1), label, font=f_dim, fill=TEXT_SEC)
        x += tab_w + gap


def draw_toast(img: Image.Image, msg: str) -> None:
    if not msg:
        return
    d = ImageDraw.Draw(img)
    f = font(10, bold=True)
    tw = d.textlength(msg, font=f)
    pw = int(tw + 20)
    x0 = (WIDTH - pw) // 2
    y0 = (HEIGHT - 22) // 2
    glass_card(img, (x0, y0, x0 + pw, y0 + 22), radius=8, fill=(15, 23, 42, 235), outline=(56, 189, 248, 210))
    d = ImageDraw.Draw(img)
    d.text((x0 + 10, y0 + 5), msg, font=f, fill=TEXT_PRI)
