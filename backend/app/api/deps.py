from fastapi import HTTPException, Query
from sqlalchemy.orm import Session

from app.models import Indicator, Region


class Paging:
    def __init__(self, page: int = Query(1, ge=1, le=10_000), page_size: int = Query(50, ge=1, le=500)) -> None:
        self.page, self.page_size = page, page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def get_region_or_404(db: Session, region_id: str) -> Region:
    region = db.get(Region, region_id.lower())
    if region is None:
        raise HTTPException(404, f"Region '{region_id}' not found")
    return region


def get_indicator_or_404(db: Session, indicator_id: str) -> Indicator:
    ind = db.get(Indicator, indicator_id)
    if ind is None:
        raise HTTPException(404, f"Indicator '{indicator_id}' not found")
    return ind


def point_xy(geom) -> tuple[float | None, float | None]:  # noqa: ANN001
    """Decode an (E)WKB point without a GEOS dependency."""
    import struct

    raw = bytes(geom.data) if hasattr(geom, "data") else bytes(geom)
    if isinstance(raw, bytes) and raw[:1] in (b"0",):  # hex-encoded
        raw = bytes.fromhex(raw.decode())
    endian = "<" if raw[0] == 1 else ">"
    gtype = struct.unpack(endian + "I", raw[1:5])[0]
    offset = 9 if gtype & 0x20000000 else 5
    x, y = struct.unpack(endian + "dd", raw[offset:offset + 16])
    return round(x, 5), round(y, 5)


def region_out(r: Region, db: Session | None = None) -> dict:
    lon = lat = None
    if r.centroid is not None:
        lon, lat = point_xy(r.centroid)
    return {"id": r.id, "name": r.name, "level": r.level, "parent_id": r.parent_id, "state_id": r.state_id, "iso_code": r.iso_code,
            "area_km2": None if r.area_km2 is None else round(r.area_km2, 1), "lon": lon, "lat": lat}
