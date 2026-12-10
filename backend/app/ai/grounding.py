"""Figure check: are the numbers in a generated text traceable to data the tools returned?

Every number sent to the model is recorded (``ToolContext.numbers``). After generation, each figure in the text is
matched against those values, allowing for the roundings and unit changes a writer normally makes (₹ crore to
lakh crore, percentages to one decimal, Indian digit grouping). Figures that match nothing are reported; Report Studio
removes sentences that contain them, and the analyst marks the answer.

Years, ranks within the result set, counts of 1-12 and similar small structural numbers are not checked.
"""

from __future__ import annotations

import re

NUM = re.compile(r"(?<![\w.])(-?\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)(\s*(?:lakh crore|lakh|crore|thousand|million|billion|%|per cent|percent))?",
                 re.IGNORECASE)
SCALE = {"lakh crore": 1e12, "lakh": 1e5, "crore": 1e7, "thousand": 1e3, "million": 1e6, "billion": 1e9}


def _candidates(value: float, suffix: str) -> list[float]:
    s = (suffix or "").strip().lower()
    out = [value]
    if s in SCALE:
        out.append(value * SCALE[s])
        if s == "lakh crore":
            out.append(value * 1e5)  # ₹ crore figures quoted in lakh crore
        if s == "crore":
            out.append(value)  # already in crore units
    return out


def _matches(v: float, known: set[float]) -> bool:
    for k in known:
        if k == 0:
            if abs(v) < 1e-9:
                return True
            continue
        if abs(v - k) <= max(0.051, abs(k) * 0.006):  # rounding to one decimal or ~0.5 %
            return True
        for scale in (1e5, 1e7, 1e9, 1e12, 100.0, 0.01):  # unit conversions a writer may make
            if abs(v * scale - k) <= abs(k) * 0.006:
                return True
    return False


def is_structural(token: str, value: float, suffix: str) -> bool:
    if suffix:
        return False
    if re.fullmatch(r"(19|20)\d{2}", token):  # years
        return True
    return float(value).is_integer() and 0 <= value <= 12  # small counts and ordinals


def check(text: str, known: set[float]) -> dict:
    """Return {'checked': n, 'unmatched': [figures], 'status': 'verified'|'unverified'|'none'}."""
    checked, unmatched = 0, []
    # periods such as 2023-24, dates and "NFHS-5" are not figures
    cleaned = re.sub(r"\b(19|20)\d{2}[-–](\d{2}|\d{4})\b", " ", text)
    cleaned = re.sub(r"\b[A-Z]{2,}-\d+\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}:\d{2}\b", " ", cleaned)
    for m in NUM.finditer(cleaned):
        token, suffix = m.group(1), m.group(2) or ""
        try:
            value = float(token.replace(",", ""))
        except ValueError:
            continue
        if is_structural(token, value, suffix):
            continue
        checked += 1
        if not any(_matches(c, known) or _matches(-c, known) for c in _candidates(value, suffix)):
            unmatched.append((token + suffix).strip())
    return {"checked": checked, "unmatched": unmatched[:20], "status": "none" if not checked else "verified" if not unmatched else "unverified"}


def strip_unverified_sentences(text: str, known: set[float]) -> tuple[str, int]:
    """Remove sentences whose figures cannot be traced. Returns (text, sentences removed)."""
    kept, removed = [], 0
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if sentence and check(sentence, known)["unmatched"]:
            removed += 1
            continue
        kept.append(sentence)
    return " ".join(kept).strip(), removed
