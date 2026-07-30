#!/usr/bin/env python3
"""Render the iOS app icon from the traced brand mark.

`BrandMark.swift` holds the only vector form of the Financier "f" — the brand
otherwise exists just as raster. Deriving the icon from those same points keeps
the mark on the sign-in screen and the mark on the home screen identical, and
means nobody has to upscale `frontend/public/icon-512.png` (the web tile, which
carries its own rounded corners).

The output is opaque and full-bleed: iOS applies its own corner mask, so the
artwork must not round or feather its own edges.

    python3 ios/scripts/generate_app_icon.py     # needs Pillow
"""

import pathlib
import re
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("Pillow is required: pip install Pillow")

ROOT = pathlib.Path(__file__).resolve().parents[2]
MARK = ROOT / "ios/Financier/Sources/BrandMark.swift"
OUT = ROOT / "ios/Financier/Sources/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png"

SIDE = 1024
SUPERSAMPLE = 4
# The icon keeps the original mint-on-ink pairing rather than the app's pine
# accent — it is the shipped mark, and changing it changes every home screen.
INK = (8, 9, 14)
MINT = (160, 248, 171)
# Glyph height as a fraction of the tile — matches the icon Financier already
# shipped, so regenerating does not resize the mark on anyone's home screen.
GLYPH_SCALE = 0.6914


def read_mark() -> tuple[list[tuple[float, float]], float]:
    """Pull the normalised contour and aspect ratio out of the Swift source."""
    source = MARK.read_text()

    aspect = re.search(r"aspectRatio:\s*CGFloat\s*=\s*([\d.]+)", source)
    if not aspect:
        sys.exit(f"no aspectRatio in {MARK}")

    body = re.search(r"vertices:\s*\[CGFloat\]\s*=\s*\[(.*?)\]", source, re.DOTALL)
    if not body:
        sys.exit(f"no vertices in {MARK}")

    numbers = [float(n) for n in re.findall(r"-?\d*\.\d+|-?\d+", body.group(1))]
    if len(numbers) % 2:
        sys.exit("vertices must be x,y pairs")
    return list(zip(numbers[0::2], numbers[1::2])), float(aspect.group(1))


def main() -> None:
    points, aspect = read_mark()
    canvas = SIDE * SUPERSAMPLE

    image = Image.new("RGB", (canvas, canvas), INK)
    height = GLYPH_SCALE * canvas
    width = height * aspect
    left, top = (canvas - width) / 2, (canvas - height) / 2

    ImageDraw.Draw(image).polygon(
        [(left + x * width, top + y * height) for x, y in points], fill=MINT
    )
    image.resize((SIDE, SIDE), Image.LANCZOS).save(OUT)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(points)} vertices)")


if __name__ == "__main__":
    main()
