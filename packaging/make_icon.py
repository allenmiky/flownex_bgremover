#!/usr/bin/env python3
"""make_icon.py - generates packaging/flownex.png and packaging/flownex.ico.

Run once (or when you want to tweak the icon):
    .venv/bin/python packaging/make_icon.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).parent
SIZE = 1024  # draw big, downscale at the end for smooth edges


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1],
                                           radius=radius, fill=255)
    return mask


def build() -> Image.Image:
    # Diagonal gradient background (violet -> teal).
    top = Image.new("RGB", (SIZE, SIZE), (108, 92, 231))
    bottom = Image.new("RGB", (SIZE, SIZE), (0, 184, 148))
    gradient = (Image.linear_gradient("L")
                .resize((SIZE * 2, SIZE * 2))
                .rotate(45, resample=Image.BICUBIC))
    # Crop the centre: rotating leaves black-filled corners at the edges.
    offset = (gradient.width - SIZE) // 2
    gradient = gradient.crop((offset, offset, offset + SIZE, offset + SIZE))
    bg = Image.composite(bottom, top, gradient)

    icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    icon.paste(bg, (0, 0), rounded_mask(SIZE, 220))

    draw = ImageDraw.Draw(icon)

    # White photo frame.
    draw.rounded_rectangle([140, 140, 884, 884], radius=110,
                           fill=(255, 255, 255, 255))

    # Inner picture area, clipped to a rounded rectangle.
    inner = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    idraw = ImageDraw.Draw(inner)

    # Left half: a simple landscape.
    idraw.rectangle([190, 190, 520, 834], fill=(128, 203, 245, 255))
    idraw.ellipse([330, 260, 430, 360], fill=(255, 210, 90, 255))
    idraw.ellipse([130, 620, 610, 1000], fill=(60, 160, 110, 255))

    # Right half: transparency checkerboard.
    cell = 64
    for y in range(190, 834, cell):
        for x in range(520, 834, cell):
            color = (232, 232, 232, 255) if (x // cell + y // cell) % 2 else (255, 255, 255, 255)
            idraw.rectangle([x, y, x + cell - 1, y + cell - 1], fill=color)

    # Clip the picture to a rounded rectangle inside the white frame.
    inner_mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(inner_mask).rounded_rectangle([190, 190, 834, 834],
                                                 radius=60, fill=255)
    icon.paste(inner, (0, 0), inner_mask)

    # Vertical divider.
    draw.rectangle([512, 190, 520, 834], fill=(255, 255, 255, 255))
    return icon


def main() -> None:
    icon = build()
    icon.resize((512, 512), Image.LANCZOS).save(HERE / "flownex.png")
    icon.resize((256, 256), Image.LANCZOS).save(HERE / "flownex.ico",
                                               sizes=[(16, 16), (32, 32), (48, 48),
                                                      (64, 64), (128, 128), (256, 256)])
    print("wrote packaging/flownex.png and packaging/flownex.ico")


if __name__ == "__main__":
    main()
