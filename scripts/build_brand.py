#!/usr/bin/env python3
"""Regenerate INDIQ's standalone brand files from the in-app logo.

The geometry (India outline, data points) is read from
frontend/src/components/navigation/Logo.tsx, so the files cannot drift from the app.
SVGs are written directly; PNGs and favicon.ico are rasterised with headless Chrome.

    python3 scripts/build_brand.py            # needs Google Chrome installed
"""

import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend" / "public"
BRAND = PUBLIC / "brand"
LOGO_TSX = ROOT / "frontend" / "src" / "components" / "navigation" / "Logo.tsx"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

INK_LIGHT, INK_DARK = "#16181d", "#eceef1"
TEAL_LIGHT, TEAL_DARK = "#0e8fa0", "#2cc7db"
NAVY = "#102033"  # icon tile background
PAPER = "#f7f7f5"

src = LOGO_TSX.read_text()
INDIA = "".join(re.findall(r"'([^']*)'", src.split("const INDIA =", 1)[1].split("const NODES", 1)[0]))
NODES = [tuple(map(float, p)) for p in re.findall(r"\[([\d.]+), ([\d.]+)\]", src.split("const NODES", 1)[1].split("\n", 1)[0])]
assert INDIA.startswith("M") and INDIA.endswith("Z") and len(NODES) == 4, "Logo.tsx geometry not found"


def arc(r: float) -> str:
    sx, sy = NODES[-1]
    a0, a1 = math.radians(205), math.radians(335)
    return f"M{sx + r * math.cos(a0):.2f} {sy + r * math.sin(a0):.2f}A{r} {r} 0 0 1 {sx + r * math.cos(a1):.2f} {sy + r * math.sin(a1):.2f}"


def mark(ink: str, teal: str, weight: float = 1.0) -> str:
    """Symbol in its 30x32 box. `weight` thickens strokes for small icons."""
    pts = " ".join(f"{x},{y}" for x, y in NODES)
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="{1.25 * min(weight, 1.3):.2f}" fill="{teal}" stroke="{ink}" stroke-width="{0.6 * weight:.2f}"/>' for x, y in NODES)
    return (f'<path d="{INDIA}" fill="none" stroke="{ink}" stroke-width="{1.25 * weight:.2f}" stroke-linejoin="round"/>'
            f'<path d="{arc(3.7)}" fill="none" stroke="{teal}" stroke-width="{1.0 * weight:.2f}" stroke-linecap="round"/>'
            f'<path d="{arc(2.3)}" fill="none" stroke="{teal}" stroke-opacity=".55" stroke-width="{1.0 * weight:.2f}" stroke-linecap="round"/>'
            f'<polyline points="{pts}" fill="none" stroke="{ink}" stroke-width="{0.9 * weight:.2f}" stroke-linejoin="round"/>{dots}')


def wordmark(ink: str, teal: str) -> str:
    """Wordmark in its 109x25 box (same paths as <Wordmark />)."""
    w = src.split("export function Wordmark", 1)[1].split("</svg>", 1)[0]
    body = w[w.index("<g"):]
    body = re.sub(r'fill="currentColor"', f'fill="{ink}"', body)
    body = body.replace('fill="var(--brand)"', f'fill="{teal}"').replace("fillRule", "fill-rule")
    return re.sub(r"\s*\n\s*", "", body)


def svg(w: float, h: float, inner: str, vb: str | None = None, size: tuple[int, int] | None = None) -> str:
    dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb or f"0 0 {w} {h}"}"{dims} role="img" aria-label="INDIQ">{inner}</svg>\n'


def lockup(ink: str, teal: str, divider: str) -> str:
    # mark 30x32 | divider | wordmark scaled to 15/25 of the mark height ratio used in the app
    s = 0.6  # wordmark scale (25 -> 15 units, mark is 32 units tall)
    return svg(30 + 6 + 1 + 6 + 109 * s, 32,
               f"{mark(ink, teal)}<rect x=\"36\" y=\"5\" width=\".6\" height=\"22\" fill=\"{divider}\"/>"
               f"<g transform=\"translate(43 8.5) scale({s})\">{wordmark(ink, teal)}</g>")


def icon_tile(size: int | None, rounded: bool, weight: float) -> str:
    rx = ' rx="7"' if rounded else ""
    return svg(32, 32, f'<rect width="32" height="32"{rx} fill="{NAVY}"/><g transform="translate(4.6 3.4) scale(.75)">{mark("#ffffff", TEAL_DARK, weight)}</g>',
               size=(size, size) if size else None)


def og_image() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">'
        f'<rect width="1200" height="630" fill="{PAPER}"/>'
        f'<g transform="translate(96 150) scale(7)">{mark(INK_LIGHT, TEAL_LIGHT, 0.8)}</g>'
        f'<rect x="336" y="170" width="3" height="190" fill="#c9c8c1"/>'
        f'<g transform="translate(380 180) scale(4.4)">{wordmark(INK_LIGHT, TEAL_LIGHT)}</g>'
        f'<text x="382" y="340" font-family="Helvetica Neue, Arial, sans-serif" font-size="46" font-weight="500" fill="{INK_LIGHT}">India, Decoded.</text>'
        '<text x="96" y="470" font-family="Helvetica Neue, Arial, sans-serif" font-size="27" fill="#474c55">Official statistics on India\'s economy, people and environment,</text>'
        '<text x="96" y="508" font-family="Helvetica Neue, Arial, sans-serif" font-size="27" fill="#474c55">for every state and district, with the source of every number.</text>'
        f'<rect x="96" y="556" width="64" height="4" fill="{TEAL_LIGHT}"/></svg>\n'
    )


def rasterise(svg_text: str, w: int, h: int, out: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "a.html"
        page.write_text(f'<html><body style="margin:0;background:transparent">{svg_text.replace("<svg ", f"<svg width=\"{w}\" height=\"{h}\" ", 1)}</body></html>')
        shot = Path(tmp) / "a.png"
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--default-background-color=00000000",
                        f"--window-size={w},{h}", f"--screenshot={shot}", page.as_uri()], check=True, capture_output=True, timeout=60)
        shutil.copy(shot, out)


def write_ico(pngs: list[tuple[int, bytes]], out: Path) -> None:
    """ICO with embedded PNG images (supported by every current browser)."""
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, data = b"", b""
    for size, blob in pngs:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(blob), offset + len(data))
        data += blob
    out.write_bytes(header + entries + data)


def main() -> None:
    files = {
        BRAND / "indiq-mark.svg": svg(30, 32, mark(INK_LIGHT, TEAL_LIGHT)),
        BRAND / "indiq-logo-on-light.svg": lockup(INK_LIGHT, TEAL_LIGHT, "#c9c8c1"),
        BRAND / "indiq-logo-on-dark.svg": lockup(INK_DARK, TEAL_DARK, "#3a3f48"),
        BRAND / "indiq-wordmark-on-light.svg": svg(109, 25, wordmark(INK_LIGHT, TEAL_LIGHT)),
        BRAND / "indiq-wordmark-on-dark.svg": svg(109, 25, wordmark(INK_DARK, TEAL_DARK)),
        BRAND / "app-icon.svg": icon_tile(512, rounded=False, weight=1.0),
        BRAND / "og-image.svg": og_image(),
        PUBLIC / "favicon.svg": icon_tile(None, rounded=True, weight=1.5),
    }
    for path, text in files.items():
        path.write_text(text)
        print("wrote", path.relative_to(ROOT))
    if not Path(CHROME).exists():
        sys.exit("Google Chrome not found: SVGs written, PNG/ICO not regenerated.")
    rasterise(files[BRAND / "app-icon.svg"], 512, 512, BRAND / "icon-512.png")
    rasterise(files[BRAND / "app-icon.svg"], 192, 192, BRAND / "icon-192.png")
    rasterise(files[BRAND / "app-icon.svg"], 180, 180, PUBLIC / "apple-touch-icon.png")
    rasterise(files[BRAND / "og-image.svg"], 1200, 630, BRAND / "og-image.png")
    pngs = []
    with tempfile.TemporaryDirectory() as tmp:
        for s in (16, 32, 48):
            p = Path(tmp) / f"{s}.png"
            rasterise(files[PUBLIC / "favicon.svg"], s, s, p)
            pngs.append((s, p.read_bytes()))
    write_ico(pngs, PUBLIC / "favicon.ico")
    print("wrote PNGs and favicon.ico")


if __name__ == "__main__":
    main()
