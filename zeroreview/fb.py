"""Fast framebuffer writer (320x170 RGB565) for /dev/fb0."""

from __future__ import annotations

import os

from PIL import Image

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore

FB_WIDTH = 320
FB_HEIGHT = 170


class Framebuffer:
    def __init__(self, path: str = "/dev/fb0") -> None:
        self.path = path
        self._fd = os.open(path, os.O_RDWR)

    def blit(self, img: Image.Image) -> None:
        if img.mode != "RGB":
            img = img.convert("RGB")
        if img.size != (FB_WIDTH, FB_HEIGHT):
            img = img.resize((FB_WIDTH, FB_HEIGHT), Image.Resampling.BILINEAR)
        if np is not None:
            arr = np.asarray(img, dtype=np.uint16)
            r = (arr[:, :, 0] >> 3) << 11
            g = (arr[:, :, 1] >> 2) << 5
            b = arr[:, :, 2] >> 3
            rgb565 = (r | g | b).astype("<u2").tobytes()
        else:
            raw = img.tobytes()
            out = bytearray((len(raw) // 3) * 2)
            j = 0
            for i in range(0, len(raw), 3):
                val = ((raw[i] >> 3) << 11) | ((raw[i + 1] >> 2) << 5) | (raw[i + 2] >> 3)
                out[j] = val & 0xFF
                out[j + 1] = (val >> 8) & 0xFF
                j += 2
            rgb565 = bytes(out)
        os.lseek(self._fd, 0, os.SEEK_SET)
        os.write(self._fd, rgb565)

    def close(self) -> None:
        try:
            os.close(self._fd)
        except Exception:
            pass
