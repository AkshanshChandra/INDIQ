#!/usr/bin/env python3
"""Build INDIQ's logo files from the two original artworks, used as they are.

Sources (never edited): frontend/public/brand/source/indiq-logo-{light,dark}-original.png
The artwork is only trimmed of empty margin and resized; nothing is redrawn or recoloured.

    pip install pillow && python3 scripts/build_brand.py
"""

import io
import struct
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend" / "public"
BRAND = PUBLIC / "brand"
SRC = {"light": BRAND / "source" / "indiq-logo-light-original.png", "dark": BRAND / "source" / "indiq-logo-dark-original.png"}


def content_box(im: Image.Image, right: int | None = None) -> tuple[int, int, int, int]:
    bg = im.getpixel((4, 4))
    region = im if right is None else im.crop((0, 0, right, im.height))
    mask = ImageChops.difference(region, Image.new("RGB", region.size, bg)).convert("L").point(lambda v: 255 if v > 40 else 0)
    return mask.getbbox()


def pad(box, im, frac=0.035):
    x0, y0, x1, y1 = box
    p = int((y1 - y0) * frac)
    return max(0, x0 - p), max(0, y0 - p), min(im.width, x1 + p), min(im.height, y1 + p)


def divider_x(im: Image.Image) -> int:
    """x of the thin vertical divider: the first column, right of the map, that is content over most of the height."""
    bg = im.getpixel((4, 4))
    box = content_box(im)
    for x in range(box[0] + im.width // 6, box[2]):
        col = [im.getpixel((x, y)) for y in range(box[1], box[3])]
        hits = sum(1 for c in col if sum(abs(a - b) for a, b in zip(c, bg)) > 60)
        if hits > 0.5 * len(col):
            return x
    raise SystemExit("divider not found")


def square(im: Image.Image, bg, size: int, fill: float) -> Image.Image:
    tile = Image.new("RGB", (size, size), bg)
    m = im.copy()
    m.thumbnail((int(size * fill), int(size * fill)), Image.LANCZOS)
    tile.paste(m, ((size - m.width) // 2, (size - m.height) // 2))
    return tile


def write_ico(images: list[Image.Image], out: Path) -> None:
    blobs = []
    for im in images:
        buf = io.BytesIO()
        im.save(buf, "PNG")
        blobs.append((im.width, buf.getvalue()))
    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset, entries, data = 6 + 16 * len(blobs), b"", b""
    for size, blob in blobs:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(blob), offset + len(data))
        data += blob
    out.write_bytes(header + entries + data)


def main() -> None:
    marks = {}
    for theme, path in SRC.items():
        im = Image.open(path).convert("RGB")
        bg = im.getpixel((4, 4))
        full = im.crop(pad(content_box(im), im))
        full.thumbnail((1200, 1200), Image.LANCZOS)
        full.save(BRAND / f"indiq-logo-{theme}.png", optimize=True)
        web = full.copy()
        web.thumbnail((560, 560), Image.LANCZOS)
        web.save(BRAND / f"indiq-logo-{theme}.webp", quality=92, method=6)  # in-app size (2x of its largest display)
        mark = im.crop(pad(content_box(im, right=divider_x(im) - 10), im))
        marks[theme] = (mark, bg)
        m = mark.copy()
        m.thumbnail((256, 256), Image.LANCZOS)
        m.save(BRAND / f"indiq-mark-{theme}.png", optimize=True)
        m.thumbnail((96, 96), Image.LANCZOS)
        m.save(BRAND / f"indiq-mark-{theme}.webp", quality=92, method=6)
        print(theme, "logo", full.size, "mark", m.size)

    dark_mark, dark_bg = marks["dark"]
    light_mark, light_bg = marks["light"]
    square(dark_mark, dark_bg, 512, 0.82).save(BRAND / "icon-512.png", optimize=True)
    square(dark_mark, dark_bg, 192, 0.82).save(BRAND / "icon-192.png", optimize=True)
    square(dark_mark, dark_bg, 180, 0.82).save(PUBLIC / "apple-touch-icon.png", optimize=True)
    square(light_mark, light_bg, 64, 0.94).save(PUBLIC / "favicon.png", optimize=True)
    write_ico([square(light_mark, light_bg, s, 0.94) for s in (16, 32, 48)], PUBLIC / "favicon.ico")

    light = Image.open(SRC["light"]).convert("RGB")
    og = Image.new("RGB", (1200, 630), light.getpixel((4, 4)))
    logo = light.crop(pad(content_box(light), light, 0.02))
    logo.thumbnail((1040, 520), Image.LANCZOS)
    og.paste(logo, ((1200 - logo.width) // 2, (630 - logo.height) // 2))
    og.save(BRAND / "og-image.png", optimize=True)
    print("icons, favicon and og-image written")


if __name__ == "__main__":
    main()
