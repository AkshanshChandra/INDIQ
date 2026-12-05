"""Grouped global search across regions, datasets, indicators and insights (pg_trgm)."""

from sqlalchemy import text
from sqlalchemy.orm import Session

LEVEL_LABEL = {"state": "State / UT", "district": "District", "city": "City (monitoring network)", "country": "Country", "former_state": "Former state (2011)"}


def search(db: Session, q: str, limit: int = 6) -> dict:
    q = q.strip()[:80]
    like = f"%{q}%"
    groups: dict[str, list] = {"regions": [], "datasets": [], "indicators": [], "insights": []}
    if len(q) < 2:
        return groups
    for r in db.execute(text(
        """
        SELECT r.id, r.name, r.level, s.name AS state,
               greatest(similarity(r.name, :q), CASE WHEN r.name ILIKE :prefix THEN 0.9 ELSE 0 END,
                        CASE WHEN EXISTS (SELECT 1 FROM unnest(r.name_variants) v WHERE v ILIKE :like) THEN 0.6 ELSE 0 END)
               + CASE r.level WHEN 'state' THEN 0.15 WHEN 'city' THEN 0.1 WHEN 'district' THEN 0.05 ELSE 0 END AS score
        FROM regions r LEFT JOIN regions s ON s.id = r.state_id
        WHERE r.name % :q OR r.name ILIKE :like OR EXISTS (SELECT 1 FROM unnest(r.name_variants) v WHERE v ILIKE :like)
        ORDER BY score DESC, r.name LIMIT :n
        """
    ), {"q": q, "like": like, "prefix": f"{q}%", "n": limit + 2}):
        groups["regions"].append({"type": "region", "id": r.id, "title": r.name,
                                  "subtitle": LEVEL_LABEL.get(r.level, r.level) + (f" · {r.state}" if r.state and r.level != "state" else ""),
                                  "href": f"/explore?region={r.id}", "score": float(r.score)})
    for d in db.execute(text(
        """
        SELECT id, title, provider, category, greatest(similarity(title, :q), CASE WHEN title ILIKE :like OR summary ILIKE :like THEN 0.5 ELSE 0 END,
               CASE WHEN EXISTS (SELECT 1 FROM unnest(tags) t WHERE t ILIKE :like) THEN 0.7 ELSE 0 END) AS score
        FROM datasets WHERE title ILIKE :like OR summary ILIKE :like OR category ILIKE :like OR provider ILIKE :like
             OR EXISTS (SELECT 1 FROM unnest(tags) t WHERE t ILIKE :like) OR title % :q
        ORDER BY score DESC LIMIT :n
        """
    ), {"q": q, "like": like, "n": limit}):
        groups["datasets"].append({"type": "dataset", "id": d.id, "title": d.title, "subtitle": d.provider, "href": f"/datasets/{d.id}", "score": float(d.score)})
    for i in db.execute(text(
        "SELECT id, name, unit, dataset_id FROM indicators WHERE name ILIKE :like OR short_name ILIKE :like OR description ILIKE :like ORDER BY sort_order LIMIT :n"
    ), {"like": like, "n": limit}):
        groups["indicators"].append({"type": "indicator", "id": i.id, "title": i.name, "subtitle": i.unit,
                                     "href": f"/explore?indicator={i.id}", "score": 0.5})
    for s in db.execute(text("SELECT fingerprint, title, kind FROM insights WHERE title ILIKE :like ORDER BY magnitude DESC LIMIT 4"), {"like": like}):
        groups["insights"].append({"type": "insight", "id": s.fingerprint, "title": s.title, "subtitle": s.kind.title(),
                                   "href": f"/insights/{s.fingerprint}", "score": 0.4})
    groups["regions"] = groups["regions"][:limit]
    return groups
