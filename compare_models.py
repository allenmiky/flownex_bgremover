#!/usr/bin/env python3
"""compare_models.py - STAGE 2: compare rembg models on your own photos.

For every image in a folder it runs each selected rembg model, saves the cutout
as a transparent PNG, measures the time, and builds one side-by-side contact
sheet per image (original + every model) so you can judge quality vs. speed.

Usage:
    python compare_models.py photos/
    python compare_models.py photos/ --models u2netp u2net
    python compare_models.py photos/ --models u2netp u2net u2net_human_seg birefnet-general
    python compare_models.py photos/ --limit 3

Model sizes / speed notes on a 2-core Sandy Bridge CPU:
    u2netp            ~ 4.7 MB   fastest, good for simple subjects
    u2net             ~176 MB    slower, sharper edges
    u2net_human_seg   ~176 MB    people only
    birefnet-general  ~973 MB    best quality, VERY slow on CPU (minutes/image)
"""

import argparse
import csv
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from rembg import new_session, remove

ALL_MODELS = ["u2netp", "u2net", "u2net_human_seg", "birefnet-general"]
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

# Grey checkerboard = transparency is easy to see in the contact sheet.
LIGHT = (240, 240, 240)
DARK = (210, 210, 210)


def checkerboard(width: int, height: int, cell: int = 16) -> Image.Image:
    """Grey checkerboard used as the backdrop for transparent PNGs."""
    img = Image.new("RGB", (width, height), LIGHT)
    draw = ImageDraw.Draw(img)
    for y in range(0, height, cell):
        for x in range(0, width, cell):
            if (x // cell + y // cell) % 2:
                draw.rectangle([x, y, x + cell - 1, y + cell - 1], fill=DARK)
    return img


def load_font(size: int = 22) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Pillow's built-in font, big enough to read."""
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow: no size argument
        return ImageFont.load_default()


def make_sheet(original: Image.Image, results: dict[str, Image.Image], out_path: Path,
               tile_height: int = 420) -> None:
    """Original + one tile per model, side by side, on a checkerboard."""
    tiles: list[tuple[str, Image.Image]] = [("Original", original)]
    tiles += [(name, img) for name, img in results.items()]

    font = load_font(20)
    label_h = 30
    padding = 10

    # Scale every tile to the same height, keep aspect ratio.
    prepared = []
    for label, img in tiles:
        img = img.convert("RGBA")
        width = max(1, round(img.width * tile_height / img.height))
        thumb = img.resize((width, tile_height), Image.LANCZOS)
        backdrop = checkerboard(width, tile_height).convert("RGBA")
        flat = Image.alpha_composite(backdrop, thumb).convert("RGB")
        prepared.append((label, flat))

    sheet_w = sum(t.width for _, t in prepared) + padding * (len(prepared) + 1)
    sheet_h = tile_height + label_h + padding * 3
    sheet = Image.new("RGB", (sheet_w, sheet_h), "white")
    draw = ImageDraw.Draw(sheet)

    x = padding
    for label, tile in prepared:
        sheet.paste(tile, (x, label_h + padding))
        draw.text((x + 4, 8), label, fill="black", font=font)
        x += tile.width + padding

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    print(f"  sheet -> {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare rembg models on a folder of photos.")
    parser.add_argument("folder", help="folder containing your test photos")
    parser.add_argument("--models", nargs="+", default=["u2netp", "u2net"],
                        choices=ALL_MODELS, help="models to compare (default: u2netp u2net)")
    parser.add_argument("--out", default="output", help="output folder (default: output)")
    parser.add_argument("--limit", type=int, default=0, help="only use the first N images")
    args = parser.parse_args()

    src = Path(args.folder)
    if not src.is_dir():
        raise SystemExit(f"Not a folder: {src.resolve()}")

    images = sorted(p for p in src.iterdir()
                    if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)
    if args.limit:
        images = images[:args.limit]
    if not images:
        raise SystemExit(f"No images found in {src.resolve()}")

    out_root = Path(args.out)
    print(f"{len(images)} image(s), models: {', '.join(args.models)}")

    # --- load each model once (first run downloads it) ---------------------
    sessions = {}
    for model in args.models:
        print(f"Loading {model} ...", end=" ", flush=True)
        t0 = time.perf_counter()
        sessions[model] = new_session(model)
        print(f"{time.perf_counter() - t0:.1f}s")

    # --- run every model on every image ------------------------------------
    timings: list[dict] = []  # one row per (image, model)

    for image_path in images:
        print(f"\n{image_path.name}")
        original = Image.open(image_path)
        original.load()
        data = image_path.read_bytes()  # read once, reuse for every model

        results: dict[str, Image.Image] = {}
        for model in args.models:
            t0 = time.perf_counter()
            png_bytes = remove(data, session=sessions[model])
            elapsed = time.perf_counter() - t0

            # Full-resolution transparent PNG, one folder per model.
            model_dir = out_root / model
            model_dir.mkdir(parents=True, exist_ok=True)
            (model_dir / f"{image_path.stem}.png").write_bytes(png_bytes)

            results[model] = Image.open(model_dir / f"{image_path.stem}.png")
            timings.append({"image": image_path.name, "model": model, "seconds": elapsed})
            print(f"  {model:<18} {elapsed:6.1f}s")

        make_sheet(original, results, out_root / "compare" / f"{image_path.stem}_compare.png")

    # --- summary -----------------------------------------------------------
    print("\nAverage time per model:")
    with open(out_root / "timings.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["image", "model", "seconds"])
        writer.writeheader()
        writer.writerows(timings)

    for model in args.models:
        secs = [t["seconds"] for t in timings if t["model"] == model]
        print(f"  {model:<18} {sum(secs) / len(secs):6.1f}s  ({len(secs)} image(s))")
    print(f"\nPer-model PNGs: {out_root}/<model>/")
    print(f"Comparison sheets: {out_root}/compare/")
    print(f"Raw timings: {out_root}/timings.csv")


if __name__ == "__main__":
    main()
