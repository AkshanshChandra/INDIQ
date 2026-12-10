"""Article images: uploaded in the admin area, re-encoded and served from ``/api/v1/media/<name>.webp``.

Uploads are decoded with Pillow (so only real PNG, JPEG or WebP images are accepted), resized to at most 1600 px wide,
stripped of metadata (EXIF, GPS) by re-encoding to WebP, and stored under a content hash. Nothing the uploader sends
is served as is.
"""

from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings

MAX_BYTES = 8 * 1024 * 1024
MAX_WIDTH = 1600
NAME = re.compile(r"^[a-f0-9]{20}\.webp$")


class MediaError(ValueError):
    pass


def media_dir() -> Path:
    d = get_settings().media_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_image(raw: bytes) -> dict:
    if len(raw) > MAX_BYTES:
        raise MediaError("The image is larger than 8 MB.")
    try:
        img = Image.open(io.BytesIO(raw))
        if img.format not in ("PNG", "JPEG", "WEBP"):
            raise MediaError("Upload a PNG, JPEG or WebP image.")
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise MediaError("The file is not a readable image.") from exc
    img = ImageOps.exif_transpose(img)
    if img.width < 600:
        raise MediaError("The image should be at least 600 pixels wide (1200 or more for sharp link previews).")
    if img.width > MAX_WIDTH:
        img = img.resize((MAX_WIDTH, round(img.height * MAX_WIDTH / img.width)), Image.LANCZOS)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    out = io.BytesIO()
    img.save(out, "WEBP", quality=82, method=6)
    data = out.getvalue()
    name = hashlib.sha256(data).hexdigest()[:20] + ".webp"
    (media_dir() / name).write_bytes(data)
    return {"url": f"/api/v1/media/{name}", "width": img.width, "height": img.height, "bytes": len(data)}


def path_for(name: str) -> Path | None:
    if not NAME.match(name):
        return None
    p = media_dir() / name
    return p if p.is_file() else None
