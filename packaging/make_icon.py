#!/usr/bin/env python3
"""make_icon.py - generates packaging/flownex.png and packaging/flownex.ico
from assets/flownex_logo_nobg.png.

Run once (or when the source logo changes):
    .venv/bin/python packaging/make_icon.py
"""

from pathlib import Path

from PIL import Image

HERE = Path(__file__).parent
ROOT = HERE.parent
SOURCE_LOGO = ROOT / "assets" / "flownex_logo_nobg.png"


def build() -> Image.Image:
    """Crop the transparent outer margin tightly while leaving ~4% breathing room."""
    src = Image.open(SOURCE_LOGO).convert("RGBA")
    bbox = src.getbbox()
    if bbox:
        src = src.crop(bbox)

    size = max(src.width, src.height)
    pad = round(size * 0.04)
    canvas_size = size + pad * 2
    canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    offset_x = (canvas_size - src.width) // 2
    offset_y = (canvas_size - src.height) // 2
    canvas.paste(src, (offset_x, offset_y), src)
    return canvas


def main() -> None:
    icon = build()
    icon.resize((512, 512), Image.LANCZOS).save(HERE / "flownex.png")
    icon.resize((256, 256), Image.LANCZOS).save(
        HERE / "flownex.ico",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("wrote packaging/flownex.png and packaging/flownex.ico from assets/flownex_logo_nobg.png")


if __name__ == "__main__":
    main()
