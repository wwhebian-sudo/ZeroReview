"""Generate a crisp 256x256 app icon for ZeroReview (assets/zeroreview.png)."""

from __future__ import annotations

import os

from PIL import Image, ImageDraw

SIZE = 256


def generate(out_path: str = "assets/zeroreview.png") -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Rounded dark HUD background
    d.rounded_rectangle((8, 8, SIZE - 8, SIZE - 8), radius=52, fill=(14, 21, 38, 255), outline=(56, 189, 248, 220), width=6)

    # Inner glowing subtle circle
    d.ellipse((46, 46, SIZE - 46, SIZE - 46), fill=(22, 34, 58, 255), outline=(52, 211, 153, 180), width=5)

    # Checkmark symbol (review approved!)
    pts = [(82, 134), (114, 166), (176, 98)]
    d.line(pts, fill=(52, 211, 153, 255), width=22, joint="curve")

    # Small PR branch dots accent in top-left & bottom-right
    d.ellipse((54, 54, 78, 78), fill=(245, 158, 11, 255))
    d.ellipse((178, 178, 202, 202), fill=(56, 189, 248, 255))

    img.save(out_path)
    print(f"Saved icon to {out_path}")


if __name__ == "__main__":
    generate()
