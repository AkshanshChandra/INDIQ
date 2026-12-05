"""Rule-based insights engine.

Every rule reads stored records only, states its method, attaches the evidence
it used, and stays silent when the data is insufficient. No text is generated
from anything other than these computed numbers.
"""

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime

import numpy as np
from scipy import stats
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from app.models import Insight

MIN_BASELINE_YEARS = 5
MIN_TREND_YEARS = 10
IMD_DEPARTURE_CATEGORIES = [  # IMD terminology for seasonal rainfall departure from normal
    (60, "large excess"), (20, "excess"), (-19, "normal"), (-59, "deficient"), (-99, "large deficient"),
]


def imd_category(departure_pct: float) -> str:
    d = round(departure_pct)
    if d >= 60:
        return "large excess"
    if d >= 20:
        return "excess"
    if d >= -19:
        return "normal"
    if d >= -59:
        return "deficient"
    return "large deficient"


@dataclass
class Draft:
    rule: str
    key: str
    title: str
    summary: str
    kind: str
    indicator_id: str
    dataset_id: str
    period_start: date
    period_end: date
    magnitude: float
    method: str
    region_id: str | None = None
    direction: str | None = None
    related_region_ids: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        slug = f"{self.rule}-{self.key}".lower().replace(" ", "-")
        return f"{slug[:120]}-{hashlib.sha1(slug.encode()).hexdigest()[:6]}"


def _fmt(v: float, unit: str = "") -> str:
    return f"{v:,.0f}{(' ' + unit) if unit else ''}"


# ---------------------------------------------------------------- rainfall rules
def _seasonal_series(db: Session, indicator: str, level: str) -> dict[str, dict]:
    rows = db.execute(text(
        """
        SELECT r.id, r.name, extract(year FROM d.period_start)::int AS y, d.value
        FROM dataset_records d JOIN regions r ON r.id = d.region_id
        WHERE d.indicator_id = :ind AND r.level = :level AND d.value IS NOT NULL
        ORDER BY r.id, y
        """
    ), {"ind": indicator, "level": level}).all()
    out: dict[str, dict] = {}
    for rid, name, y, v in rows:
        out.setdefault(rid, {"name": name, "years": [], "values": []})
        out[rid]["years"].append(y)
        out[rid]["values"].append(float(v))
    return out


def monsoon_anomalies(db: Session, level: str, limit: int | None) -> list[Draft]:
    """Departures beyond ±20%. With a limit, keep the largest excesses and deficits in equal measure."""
    drafts = []
    names = dict(db.execute(text("SELECT id, name FROM regions WHERE level='state'")).all())
    for rid, s in _seasonal_series(db, "rainfall_jjas", level).items():
        if level == "district":
            s = {**s, "name": f"{s['name']} ({names.get(rid[:5], rid[:5].upper())})"}
        if len(s["years"]) < MIN_BASELINE_YEARS + 1:
            continue
        latest_y, latest = s["years"][-1], s["values"][-1]
        base_years, base = s["years"][:-1], np.array(s["values"][:-1])
        mean = float(base.mean())
        if mean <= 0:
            continue
        dep = 100 * (latest - mean) / mean
        cat = imd_category(dep)
        if cat == "normal":
            continue
        word = "above" if dep > 0 else "below"
        drafts.append(Draft(
            rule=f"monsoon-anomaly-{level}", key=f"{rid}-{latest_y}", kind="anomaly", direction="up" if dep > 0 else "down",
            title=f"{s['name']}: {latest_y} monsoon {abs(dep):.0f}% {word} its {base_years[0]}–{base_years[-1]} average",
            summary=(f"June–September rainfall in {s['name']} totalled {_fmt(latest, 'mm')} in {latest_y}, against a "
                     f"{len(base_years)}-year mean of {_fmt(mean, 'mm')} ({base_years[0]}–{base_years[-1]}). "
                     f"By IMD's departure categories this would be '{cat}'."),
            indicator_id="rainfall_jjas", dataset_id="imd-rainfall-gridded", region_id=rid,
            period_start=date(latest_y, 6, 1), period_end=date(latest_y, 9, 30), magnitude=abs(dep),
            evidence={"latest_year": latest_y, "latest_mm": round(latest, 1), "baseline_mean_mm": round(mean, 1),
                      "baseline_years": base_years, "departure_pct": round(dep, 1), "category": cat,
                      "series": [{"year": y, "value": round(v, 1)} for y, v in zip(s["years"], s["values"], strict=True)]},
            method=(f"Departure = (JJAS total in {latest_y} − mean of JJAS totals for {base_years[0]}–{base_years[-1]}) ÷ that mean. "
                    "The baseline is the years stored in CivicPulse, not IMD's 1971–2020 long-period average, so categories are indicative. "
                    f"Requires ≥{MIN_BASELINE_YEARS} baseline years; |departure| < 20% is not reported."),
        ))
    drafts.sort(key=lambda d: -d.magnitude)
    if not limit:
        return drafts
    ups = [d for d in drafts if d.direction == "up"][: limit // 2]
    downs = [d for d in drafts if d.direction == "down"][: limit // 2]
    return ups + downs


def rainfall_trends(db: Session) -> list[Draft]:
    drafts = []
    for rid, s in _seasonal_series(db, "rainfall_annual", "state").items():
        n = len(s["years"])
        if n < MIN_TREND_YEARS:
            continue
        years, values = np.array(s["years"], dtype=float), np.array(s["values"])
        slope, _, lo, hi = stats.theilslopes(values, years)
        tau, p = stats.kendalltau(years, values)
        if p >= 0.05 or np.sign(lo) != np.sign(hi):
            continue
        mean = values.mean()
        pct_decade = 100 * slope * 10 / mean
        drafts.append(Draft(
            rule="rainfall-trend-state", key=f"{rid}-{int(years[0])}-{int(years[-1])}", kind="trend",
            direction="up" if slope > 0 else "down",
            title=f"{s['name']}: annual rainfall trending {'up' if slope > 0 else 'down'} since {int(years[0])}",
            summary=(f"Across {n} years ({int(years[0])}–{int(years[-1])}) annual rainfall in {s['name']} changed by about "
                     f"{slope:+.0f} mm per year ({pct_decade:+.0f}% per decade relative to the period mean of {_fmt(mean, 'mm')}). "
                     f"The Mann–Kendall test gives p = {p:.3f}."),
            indicator_id="rainfall_annual", dataset_id="imd-rainfall-gridded", region_id=rid,
            period_start=date(int(years[0]), 1, 1), period_end=date(int(years[-1]), 12, 31), magnitude=abs(pct_decade),
            evidence={"years": n, "slope_mm_per_year": round(float(slope), 2), "slope_ci95": [round(float(lo), 2), round(float(hi), 2)],
                      "kendall_tau": round(float(tau), 3), "p_value": round(float(p), 4), "mean_mm": round(float(mean), 1),
                      "series": [{"year": int(y), "value": round(float(v), 1)} for y, v in zip(years, values, strict=True)]},
            method=(f"Theil–Sen slope of annual totals with a Mann–Kendall test. Reported only when p < 0.05, the 95% slope interval "
                    f"excludes zero, and ≥{MIN_TREND_YEARS} years are available. Short records are sensitive to individual wet or dry years."),
        ))
    return drafts


def rainfall_contrast(db: Session) -> list[Draft]:
    row = db.execute(text(
        """
        SELECT extract(year FROM period_start)::int y FROM dataset_records WHERE indicator_id='rainfall_annual' AND region_id='in'
        ORDER BY period_start DESC LIMIT 1
        """
    )).scalar()
    if row is None:
        return []
    vals = db.execute(text(
        """
        SELECT r.id, r.name, d.value FROM dataset_records d JOIN regions r ON r.id=d.region_id
        WHERE d.indicator_id='rainfall_annual' AND r.level='state' AND extract(year FROM d.period_start)=:y AND d.value IS NOT NULL
        AND (r.area_km2 IS NULL OR r.area_km2 > 3000) ORDER BY d.value DESC
        """
    ), {"y": row}).all()
    if len(vals) < 10:
        return []
    wet, dry = vals[0], vals[-1]
    ratio = wet.value / dry.value
    return [Draft(
        rule="rainfall-contrast-state", key=str(row), kind="contrast",
        title=f"In {row}, {wet.name} received {ratio:.0f}× the rainfall of {dry.name}",
        summary=(f"Among states and UTs larger than 3,000 km², {wet.name} recorded the highest annual rainfall in {row} "
                 f"({_fmt(wet.value, 'mm')}) and {dry.name} the lowest ({_fmt(dry.value, 'mm')})."),
        indicator_id="rainfall_annual", dataset_id="imd-rainfall-gridded", region_id=wet.id, related_region_ids=[dry.id],
        period_start=date(row, 1, 1), period_end=date(row, 12, 31), magnitude=ratio,
        evidence={"year": row, "ranking": [{"region_id": v.id, "name": v.name, "value": round(v.value, 1)} for v in vals]},
        method="Annual totals (unweighted grid-cell means) for every state/UT larger than 3,000 km²; small UTs are excluded because one or two grid cells represent them.",
    )]


# ---------------------------------------------------------------- air quality rules
def aqi_hotspots(db: Session) -> list[Draft]:
    latest = db.scalar(text("SELECT max(period_start) FROM dataset_records WHERE indicator_id='aqi' AND value IS NOT NULL"))
    if latest is None:
        return []
    rows = db.execute(text(
        """
        SELECT r.id, r.name, s2.name AS state, avg(d.value) AS aqi, count(*) AS n
        FROM dataset_records d JOIN regions r ON r.id=d.region_id LEFT JOIN regions s2 ON s2.id=r.state_id
        WHERE d.indicator_id='aqi' AND d.value IS NOT NULL AND d.quality_flag='ok' AND d.period_start = :t
        GROUP BY r.id, r.name, s2.name ORDER BY aqi DESC
        """
    ), {"t": latest}).all()
    if len(rows) < 20:
        return []
    severe = [r for r in rows if r.aqi > 300]
    hour = latest.astimezone(__import__("zoneinfo").ZoneInfo("Asia/Kolkata"))
    when = hour.strftime("%d %b %Y, %H:%M IST")
    top = rows[:10]
    drafts = [Draft(
        rule="aqi-hotspots", key=latest.strftime("%Y%m%d%H"), kind="ranking", direction="up",
        title=(f"{len(severe)} cities averaged 'Very Poor' or worse AQI at {hour.strftime('%H:%M')} IST" if severe
               else f"Highest station-average AQI at {hour.strftime('%H:%M')} IST: {top[0].name}"),
        summary=(f"At {when}, {len(rows)} monitored cities reported station AQI values. The highest city averages were "
                 + ", ".join(f"{r.name} ({r.aqi:.0f})" for r in top[:5])
                 + ". AQI above 300 is 'Very Poor' and above 400 'Severe' on CPCB's National AQI scale."),
        indicator_id="aqi", dataset_id="cpcb-aqi-realtime", region_id=top[0].id, related_region_ids=[r.id for r in top[1:]],
        period_start=hour.date(), period_end=hour.date(), magnitude=float(top[0].aqi),
        evidence={"observed_at": latest.isoformat(), "cities_reporting": len(rows), "cities_above_300": len(severe),
                  "ranking": [{"region_id": r.id, "name": r.name, "state": r.state, "aqi": round(float(r.aqi), 1), "stations": r.n} for r in top]},
        method=("Mean of station AQI values per CPCB city at the latest common hour, using stations with quality flag 'ok'. "
                "City means are CivicPulse calculations, not official CPCB bulletins."),
    )]
    return drafts


def aqi_changes(db: Session) -> list[Draft]:
    """Compare each city's last-24h mean AQI with the previous 24h. Needs ≥18 hourly obs per window."""
    rows = db.execute(text(
        """
        WITH bounds AS (SELECT max(period_start) AS t FROM dataset_records WHERE indicator_id='aqi'),
        w AS (
          SELECT d.region_id, CASE WHEN d.period_start > b.t - interval '24 hours' THEN 'cur' ELSE 'prev' END AS win,
                 avg(d.value) v, count(DISTINCT d.period_start) hours
          FROM dataset_records d, bounds b
          WHERE d.indicator_id='aqi' AND d.value IS NOT NULL AND d.period_start > b.t - interval '48 hours'
          GROUP BY 1, 2
        )
        SELECT c.region_id, r.name, c.v cur, p.v prev, c.hours ch, p.hours ph, (SELECT t FROM bounds) AS tmax
        FROM w c JOIN w p ON p.region_id=c.region_id AND p.win='prev' JOIN regions r ON r.id=c.region_id
        WHERE c.win='cur' AND c.hours >= 18 AND p.hours >= 18
        """
    )).all()
    drafts = []
    for r in rows:
        change = r.cur - r.prev
        if abs(change) < 50 or abs(change) / r.prev < 0.25:
            continue
        drafts.append(Draft(
            rule="aqi-change-24h", key=f"{r.region_id}-{r.tmax:%Y%m%d%H}", kind="anomaly", direction="up" if change > 0 else "down",
            title=f"{r.name}: average AQI {'rose' if change > 0 else 'fell'} {abs(change):.0f} points in 24 hours",
            summary=f"Mean station AQI in {r.name} was {r.cur:.0f} over the last 24 hours, compared with {r.prev:.0f} in the 24 hours before.",
            indicator_id="aqi", dataset_id="cpcb-aqi-realtime", region_id=r.region_id,
            period_start=r.tmax.date(), period_end=r.tmax.date(), magnitude=abs(change),
            evidence={"current_mean": round(r.cur, 1), "previous_mean": round(r.prev, 1), "hours_current": r.ch, "hours_previous": r.ph},
            method="Mean of all station AQI observations per window. Reported when both windows have ≥18 hourly snapshots and the change is ≥50 points and ≥25%.",
        ))
    return sorted(drafts, key=lambda d: -d.magnitude)[:10]


# ---------------------------------------------------------------- census rules
def census_rankings(db: Session) -> list[Draft]:
    dense = db.execute(text(
        """
        SELECT r.id, r.name, s.name st, d.value FROM dataset_records d JOIN regions r ON r.id=d.region_id JOIN regions s ON s.id=r.state_id
        WHERE d.indicator_id='population_density' AND r.level='district' AND d.value IS NOT NULL ORDER BY d.value DESC LIMIT 10
        """
    )).all()
    out = []
    if len(dense) >= 5:
        out.append(Draft(
            rule="census-density-districts", key="2011", kind="ranking", direction="up",
            title=f"{dense[0].name} ({dense[0].st}) was the most densely populated mapped district in 2011",
            summary=(f"Census 2011 recorded {_fmt(dense[0].value)} persons per km² in {dense[0].name} district, {dense[0].st}. The next were "
                     + ", ".join(f"{d.name}, {d.st} ({_fmt(d.value)})" for d in dense[1:4]) + "."),
            indicator_id="population_density", dataset_id="census-2011-population", region_id=dense[0].id,
            related_region_ids=[d.id for d in dense[1:]], period_start=date(2011, 3, 1), period_end=date(2011, 3, 1), magnitude=float(dense[0].value),
            evidence={"ranking": [{"region_id": d.id, "name": d.name, "state": d.st, "value": d.value} for d in dense]},
            method="Ranking of Census 2011 published density for districts that map to current boundaries (see the dataset's area check).",
        ))
    urban = db.execute(text(
        """
        SELECT r.id, r.name, d.value FROM dataset_records d JOIN regions r ON r.id=d.region_id
        WHERE d.indicator_id='urban_share' AND r.level='state' AND r.area_km2 > 10000 AND d.value IS NOT NULL ORDER BY d.value DESC
        """
    )).all()
    if len(urban) >= 10:
        hi, lo = urban[0], urban[-1]
        out.append(Draft(
            rule="census-urbanisation-states", key="2011", kind="contrast",
            title=f"Urbanisation in 2011 ranged from {lo.value:.0f}% in {lo.name} to {hi.value:.0f}% in {hi.name}",
            summary=(f"Among states larger than 10,000 km², {hi.name} had the highest share of people living in towns ({hi.value:.1f}%) "
                     f"and {lo.name} the lowest ({lo.value:.1f}%). The all-India figure was 31.1%."),
            indicator_id="urban_share", dataset_id="census-2011-population", region_id=hi.id, related_region_ids=[lo.id],
            period_start=date(2011, 3, 1), period_end=date(2011, 3, 1), magnitude=hi.value - lo.value,
            evidence={"ranking": [{"region_id": u.id, "name": u.name, "value": u.value} for u in urban]},
            method="Urban share = urban persons ÷ total persons (Census 2011 A-01), for states mapped to current boundaries and larger than 10,000 km².",
        ))
    return out


RULES = [
    lambda db: monsoon_anomalies(db, "state", None),
    lambda db: monsoon_anomalies(db, "district", 12),
    rainfall_trends,
    rainfall_contrast,
    aqi_hotspots,
    aqi_changes,
    census_rankings,
]


def regenerate_insights(db: Session) -> int:
    drafts: list[Draft] = []
    for rule in RULES:
        drafts.extend(rule(db))
    db.execute(delete(Insight))
    now = datetime.now().astimezone()
    for d in drafts:
        db.add(Insight(
            rule=d.rule, fingerprint=d.fingerprint, title=d.title, summary=d.summary, kind=d.kind, direction=d.direction,
            indicator_id=d.indicator_id, dataset_id=d.dataset_id, region_id=d.region_id, related_region_ids=d.related_region_ids,
            period_start=d.period_start, period_end=d.period_end, magnitude=float(d.magnitude), evidence=d.evidence,
            method=d.method, generated_at=now,
        ))
    db.flush()
    return len(drafts)
