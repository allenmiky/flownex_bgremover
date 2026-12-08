#!/usr/bin/env python3
"""bench_quality.py - compare rembg edge-refinement options on the same photos.

Variants:
    u2net             baseline (what the GUI calls "High quality")
    u2net+clean       post_process_mask=True (cheap mask cleanup)
    u2net+alpha       alpha_matting=True (slow, soft hair edges)
    birefnet-lite     birefnet-general-lite model (bigger download)

It saves one transparent PNG per variant, one comparison sheet per image and a
timings CSV, then prints averages.

Usage:
    python bench_quality.py photos/
    python bench_quality.py photos/ --variants u2net u2net+clean u2net+alpha
    python bench_quality.py photos/ --limit 2
"""

import argparse
import csv
import time
from pathlib import Path

from PIL import Image
from rembg import new_session, remove

from compare_models import IMAGE_EXTENSIONS, make_sheet

VARIANTS: dict[str, dict] = {
    "u2net": {"model": "u2net"},
    "u2net+dc": {"model": "u2net", "decontaminate": True},
    "u2net+clean": {"model": "u2net", "post_process_mask": True},
    "u2net+alpha": {"model": "u2net", "alpha_matting": True},
    "u2net+alpha-tuned": {
        "model": "u2net",
        "alpha_matting": True,
        "alpha_matting_erode_size": 18,
        "alpha_matting_foreground_threshold": 200,
    },
    "birefnet-lite": {"model": "birefnet-general-lite"},
}


def crop_top_center(img: Image.Image) -> Image.Image:
    """Zoom on the head/hair area (top middle) so fine strands are visible."""
    width, height = img.size
    crop_w, crop_h = int(width * 0.55), int(height * 0.38)
    x0 = (width - crop_w) // 2
    y0 = int(height * 0.04)
    return img.crop((x0, y0, x0 + crop_w, y0 + crop_h))


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare rembg refinement options.")
    parser.add_argument("folder")
    parser.add_argument("--variants", nargs="+", default=list(VARIANTS),
                        choices=list(VARIANTS))
    parser.add_argument("--out", default="output/bench")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    src = Path(args.folder)
    images = sorted(p for p in src.iterdir()
                    if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)
    if args.limit:
        images = images[:args.limit]
    if not images:
        raise SystemExit(f"No images in {src.resolve()}")

    out_root = Path(args.out)
    print(f"{len(images)} image(s), variants: {', '.join(args.variants)}")

    # One ONNX session per model, loaded once and reused.
    sessions: dict[str, object] = {}
    for variant in args.variants:
        model = VARIANTS[variant]["model"]
        if model not in sessions:
            print(f"Loading {model} ...", end=" ", flush=True)
            t0 = time.perf_counter()
            sessions[model] = new_session(model)
            print(f"{time.perf_counter() - t0:.1f}s")

    rows: list[dict] = []
    for image_path in images:
        print(f"\n{image_path.name}")
        original = Image.open(image_path)
        original.load()
        data = image_path.read_bytes()
        results: dict[str, Image.Image] = {}

        for variant in args.variants:
            options = dict(VARIANTS[variant])
            session = sessions[options.pop("model")]
            t0 = time.perf_counter()
            png = remove(data, session=session, **options)
            elapsed = time.perf_counter() - t0

            target_dir = out_root / variant
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / f"{image_path.stem}.png"
            target.write_bytes(png)

            results[variant] = Image.open(target)
            rows.append({"image": image_path.name, "variant": variant,
                         "seconds": elapsed})
            print(f"  {variant:<14} {elapsed:6.1f}s")

        make_sheet(original, results, out_root / "compare" / f"{image_path.stem}_compare.png")

        # 1:1-ish hair crop for judging fine strands.
        make_sheet(
            crop_top_center(original),
            {name: crop_top_center(img) for name, img in results.items()},
            out_root / "compare" / f"{image_path.stem}_detail.png",
            tile_height=520,
        )

    with open(out_root / "timings.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["image", "variant", "seconds"])
        writer.writeheader()
        writer.writerows(rows)

    print("\nAverage time per variant:")
    for variant in args.variants:
        secs = [r["seconds"] for r in rows if r["variant"] == variant]
        print(f"  {variant:<14} {sum(secs) / len(secs):6.1f}s  ({len(secs)} image(s))")
    print(f"\nSheets: {out_root}/compare/")


if __name__ == "__main__":
    main()
