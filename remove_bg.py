#!/usr/bin/env python3
"""remove_bg.py - STAGE 1 smoke test.

Removes the background from ONE photo using rembg's lightweight `u2netp` model
and saves a transparent PNG.

Usage:
    python remove_bg.py              # uses input.jpg / input.png if present
    python remove_bg.py photo.jpg    # or point it at any image

Works fully offline after the first run (the model is downloaded once into
~/.rembg/models/u2netp/).
"""

import sys
import time
from pathlib import Path

from rembg import new_session, remove

# --- configuration ---------------------------------------------------------
MODEL = "u2netp"  # lightest general model, ~4.7 MB, best fit for an old CPU


def pick_input() -> Path:
    """Use the command-line argument if given, else input.jpg / input.png."""
    if len(sys.argv) > 1:
        return Path(sys.argv[1])

    for name in ("input.jpg", "input.jpeg", "input.png"):
        if Path(name).exists():
            return Path(name)

    sys.exit(
        "No input image found.\n"
        "Either pass one:  python remove_bg.py photo.jpg\n"
        "Or put a photo here as input.jpg"
    )


def main() -> None:
    input_path = pick_input()
    if not input_path.is_file():
        sys.exit(f"Input not found: {input_path.resolve()}")

    # Output goes next to the input: photo.jpg -> photo_nobg.png
    output_path = input_path.with_name(input_path.stem + "_nobg.png")

    # 1) Create the session once. First run downloads the model, later runs
    #    just load it from disk.
    print(f"Loading model '{MODEL}' (first run downloads ~5 MB)...")
    start = time.perf_counter()
    session = new_session(MODEL)
    print(f"Model ready in {time.perf_counter() - start:.1f}s")

    # 2) Run inference. rembg accepts bytes and returns PNG bytes, which keeps
    #    this script tiny and avoids temporary files.
    print(f"Processing {input_path.name} ...")
    start = time.perf_counter()
    result = remove(input_path.read_bytes(), session=session)
    output_path.write_bytes(result)
    elapsed = time.perf_counter() - start

    print(f"Done in {elapsed:.1f}s -> {output_path.resolve()}")


if __name__ == "__main__":
    main()
