"""NITI Aayog — National Multidimensional Poverty Index: A Progress Review 2023.

The report publishes headcount ratio (H), intensity (A) and MPI for India, every state/UT (annexe Table 1) and
every district ("<State>: Overview of Districts" tables), for NFHS-4 (2015-16) and NFHS-5 (2019-21). It is
only published as a PDF, so INDIQ reads it in two guarded steps:

1. The state table is read line by line (``Name H4 H5 dH A4 A5 dA M4 M5 dM``).
2. District tables are read by position: text fragments are grouped into rows by their y coordinate, so each
   value is attached to the district printed on the same line (reading order alone would mis-pair them).

Every row is then checked arithmetically: MPI = H × A must hold within rounding for both rounds, and a row
that fails is rejected, never stored. District names are matched to current boundaries within the state.
"""

from __future__ import annotations

import hashlib
import io
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd
from sqlalchemy import text

from app.services.economy_catalogue import MPI_SOURCE
from ingestion.base import IngestionContext, RawArtefact
from ingestion.http import FetchError, fetch_bytes
from ingestion.regions import norm_name
from ingestion.sources.economy_common import SURVEY_ROUNDS, EconomyAdapter, apply_territory_rule, econ_region_id
from ingestion.validators.report import ValidationReport

DATASET_ID = "niti-mpi-2023"
ROUNDS = ("nfhs-4", "nfhs-5")
MPI_TOLERANCE = 0.0011  # H and A are printed to 0.01 %, MPI to 0.001

_PCT = r"(-?\d+(?:\.\d+)?)%"
_DEC = r"(-?\d*\.\d+)"
STATE_ROW = re.compile(rf"^(?P<name>[A-Za-z&.,()' \-]+?)\s+{_PCT}\s+{_PCT}\s+{_PCT}\s+{_PCT}\s+{_PCT}\s+{_PCT}\s+{_DEC}\s+{_DEC}\s+{_DEC}\s*$")

# Published spelling -> spelling in the current boundary layer, per state (both normalised with norm_name).
# Each entry is a renaming or transliteration of the same district, checked by hand; boundary changes are never aliased.
DISTRICT_ALIASES: dict[str, dict[str, str]] = {
    "in-ap": {"visakhapatanam": "visakhapatnam", "spsrnellore": "sripottisriramulunellore", "ysrkadapa": "kadapaysr"},
    "in-as": {"southsalmaramancachar": "southsalmaramankachar", "karbianglong": "karbianglongeast", "westkarbianglong": "karbianglongwest", "kamrupmetro": "kamrupmetropolitan", "marigaon": "morigaon"},
    "in-br": {"purbichamparan": "purbachamparan"},
    "in-cg": {"bemetara": "bemetra", "gariyaband": "gariaband", "dantewada": "dakshinbastardantewada", "kabirdham": "kabeerdham", "korea": "koriya", "kanker": "uttarbastarkanker"},
    "in-gj": {"ahmedabad": "ahmadabad", "chhotaudepur": "chhotaudaipur", "arvalli": "aravali", "botad": "batod", "dang": "thedangs", "panchmahal": "panchmahals", "dahod": "dohad", "kutch": "kachchh",
              "mehsana": "mahesana", "banaskantha": "banaskantha", "sabarkantha": "sabarkantha"},
    "in-hr": {"charkidadri": "charkhidadri", "gurugram": "gurgaon", "nuh": "mewat"},
    "in-jh": {"sahebganj": "sahibganj", "koderma": "kodarma", "westsinghbhum": "pashchimisinghbhum", "eastsinghbhum": "purbisinghbhum"},
    "in-ka": {"bagalkote": "bagalkot", "chamarajanagara": "chamarajanagar", "davangere": "davanagere", "belagavi": "belgaum", "ballari": "bellary", "vijayapura": "bijapur", "kalaburagi": "gulbarga", "mysuru": "mysore", "shivamogga": "shimoga",
              "tumakuru": "tumkur", "bengaluru": "bangalore", "bengaluruurban": "bangalore", "bengalururural": "bangalorerural", "chikkamagaluru": "chikmagalur"},
    "in-mh": {"ahmednagar": "ahmadnagar", "buldhana": "buldana", "gondia": "gondiya", "beed": "bid", "raigad": "raigarh"},
    "in-mp": {"narsinghpur": "narsimhapur", "agarmalwa": "agar", "khandwa": "khandwaeastnimar", "khargone": "khargonewestnimar"},
    "in-od": {"nabarangpur": "nabarangapur", "boudh": "baudh", "deogarh": "debagarh", "sonepur": "subarnapur", "angul": "anugul", "balasore": "baleshwar", "keonjhar": "kendujhar", "jajpur": "jajapur"},
    "in-pb": {"sahibzadaajitsingh": "sahibzadaajitsinghnagar", "shahidbhagatsingh": "shahidbhagatsinghnagar", "ferozepur": "firozpur", "srimuktsarsahib": "muktsar", "sasnagar": "sahibzadaajitsinghnagar", "shahidbhagatsinghnagar": "shahidbhagatsinghnagar"},
    "in-rj": {"chittorgarh": "chittaurgarh", "jalore": "jalor", "jhunjhunu": "jhunjhunun", "dholpur": "dhaulpur"},
    # Sikkim renamed its districts after their headquarters in 2021 (East -> Gangtok etc.); norm_name drops the word "district".
    "in-sk": {"gangtok": "east", "mangan": "north", "namchi": "south", "gyalshing": "west"},
    "in-tg": {"hyderabad": "hydrabad", "jagitial": "jagtial", "bhadradrikothagudem": "bhadradri", "jangoan": "jangaon", "jayashankarbhupalapally": "jayashankar", "jogulambagadwal": "jogulamba",
              "kumurambheemasifabad": "komarambheem", "medchalmalkajgiri": "medchal", "warangalrural": "warangalr", "warangalurban": "warangalu",
              "yadadribhuvanagiri": "yadadribhongiri", "rangareddy": "rangareddy"},
    "in-tn": {"kanchipuram": "kancheepuram", "villupuram": "viluppuram", "thoothukkudi": "thoothukkudi", "tuticorin": "thoothukkudi"},
    "in-tr": {"sepahijala": "sipahijula", "unakoti": "unokoti"},
    "in-up": {"santkabeernagar": "santkabirnagar", "shamli": "samli", "shravasti": "shrawasti", "prayagraj": "allahabad", "ayodhya": "faizabad", "amroha": "jyotibaphulenagar", "kasganj": "kanshiramnagar", "hathras": "mahamayanagar"},
    "in-uk": {"paurigarhwal": "garhwal", "haridwar": "hardwar"},
    "in-wb": {"paschimbardhaman": "paschimbarddhaman", "darjeeling": "darjiling", "hooghly": "hugli", "coochbehar": "kochbihar", "purbabardhaman": "barddhaman", "howrah": "haora", "malda": "maldah",
              "purulia": "puruliya", "north24parganas": "northtwentyfourparganas", "south24parganas": "southtwentyfourparganas"},
    "in-jk": {"budgam": "badgam", "baramulla": "baramula", "bandipora": "bandipore", "poonch": "punch", "shopian": "shupiyan"},
}
# Successor regions searched as well, for districts now in a different state/UT.
SUCCESSORS = {"in-jk": ["in-la"], "in-ap": ["in-tg"]}


@dataclass
class MpiRow:
    name: str
    values: dict[str, tuple[float, float | None, float] | None]  # round -> (H %, A %, MPI); None where not surveyed; A is None when H = 0
    tokens: list[str] | None = None  # the printed values, for recognising this row where it is repeated elsewhere


def consistent(h: float, a: float | None, m: float) -> bool:
    if a is None:  # intensity is undefined when nobody is poor
        return h == 0 and abs(m) <= MPI_TOLERANCE
    return abs(h * a / 10000 - m) <= MPI_TOLERANCE


def parse_state_table(lines: list[str]) -> list[MpiRow]:
    out = []
    for line in lines:
        m = STATE_ROW.match(" ".join(line.split()))
        if not m:
            continue
        g = [float(x) for x in m.groups()[1:]]
        out.append(MpiRow(m.group("name").strip(), {"nfhs-4": (g[0], g[3], g[6]), "nfhs-5": (g[1], g[4], g[7])}))
    return out


_TOKEN = re.compile(r"^(?:[-\d.%]+|[–—-]{1,3})$")
COLUMN_TOLERANCE = 14.0  # columns are ~60 pt apart


@dataclass
class Line:
    y: float
    names: list[tuple[float, str, float]]  # (x, text, text size)
    nums: list[tuple[float, str]]  # (x, text): numbers and "–––" markers, left to right


def build_lines(frags: list[tuple[float, float, str, float]], y_tolerance: float = 2.5) -> list[Line]:
    """Group positioned fragments into lines by y (top to bottom), splitting names from numbers."""
    groups: list[list] = []
    for f in sorted(frags, key=lambda f: -f[1]):
        if groups and abs(groups[-1][0][1] - f[1]) <= y_tolerance:
            groups[-1].append(f)
        else:
            groups.append([f])
    out = []
    for g in groups:
        g.sort(key=lambda f: f[0])
        names: list[tuple[float, str, float]] = []
        nums: list[tuple[float, str]] = []
        for x, _y, t, sz in g:
            t = re.sub(r"(\d)\s+%", r"\1%", t)
            t = re.sub(r"([–—-])\s+(?=[–—-])", r"\1", t)
            # Some pages set a whole row as one fragment ("Anantnag 8.36% 46.54% ..."): split it, keeping order.
            for i, w in enumerate(t.split()):
                (nums.append((x + 40 * i, w)) if _TOKEN.match(w) else names.append((x + 40 * i, w, sz)))
        out.append(Line(g[0][1], names, nums))
    # A district name printed slightly above or below its numbers: join a names-only line with an adjacent numbers-only line.
    joined: list[Line] = []
    for ln in out:
        prev = joined[-1] if joined else None
        if prev and abs(prev.y - ln.y) < 8 and ((prev.names and not prev.nums and ln.nums and not ln.names) or (prev.nums and not prev.names and ln.names and not ln.nums)):
            joined[-1] = Line(prev.y, prev.names + ln.names, prev.nums + ln.nums)
        else:
            joined.append(ln)
    return joined


def merge_numbers(nums: list[tuple[float, str]]) -> list[tuple[float, str]]:
    """Rejoin numbers split into adjacent fragments ("3" + "1.07%")."""
    out: list[tuple[float, str]] = []
    for x, t in nums:
        if out and t == "%" and not out[-1][1].endswith("%"):
            out[-1] = (out[-1][0], out[-1][1] + t)  # a detached percent sign belongs to the number before it
        elif out and x - out[-1][0] < 20 and not out[-1][1].endswith("%") and not re.fullmatch(r"[–—-]{1,3}", t) and not re.fullmatch(r"[–—-]{1,3}", out[-1][1]):
            out[-1] = (out[-1][0], out[-1][1] + t)
        else:
            out.append((x, t))
    return out


def subtract(nums: list[tuple[float, str]], tokens: list[str], centers: list[float]) -> list[tuple[float, str]] | None:
    """Remove a known row's values from a line, column by column (a value may be split over two fragments). None if any is missing."""
    rest = list(nums)
    col = 0
    for tok in tokens:
        span = range(col, col + 3) if _GAP_ROUND.match(tok) else range(col, col + 1)
        col = span.stop
        xs = [centers[c] for c in span if c < len(centers)]
        near = [i for i, (x, _t) in enumerate(rest) if not xs or min(abs(x - cx) for cx in xs) <= COLUMN_TOLERANCE + (60 if len(span) == 3 else 0)]
        hit = next((i for i in near if rest[i][1] == tok), None)
        if hit is not None:
            rest.pop(hit)
            continue
        if len(span) == 3:
            continue  # a "–––" marker carries no number; if it is absent there is nothing to remove
        pair = next((i for i in near if i + 1 < len(rest) and rest[i][1] + rest[i + 1][1] == tok and rest[i + 1][0] - rest[i][0] < 15), None)
        if pair is None:
            return None
        del rest[pair:pair + 2]
    return rest


_GAP_ROUND = re.compile(r"^[–—-]{3}$")  # district not surveyed in this round
_NO_VALUE = re.compile(r"^[–—-]$")  # intensity undefined (headcount 0)
_PCT_TOKEN = re.compile(r"^(-?\d+(?:\.\d+)?)%$")
_DEC_TOKEN = re.compile(r"^-?\d*\.\d+$")


def _round(tokens: list[str], i: int) -> tuple[tuple[float, float | None, float] | None, int] | None:
    if i < len(tokens) and _GAP_ROUND.match(tokens[i]):
        return None, i + 1
    if i + 2 >= len(tokens):
        return None
    h, a, m = tokens[i:i + 3]
    if not (_PCT_TOKEN.match(h) and (_PCT_TOKEN.match(a) or _NO_VALUE.match(a)) and _DEC_TOKEN.match(m)):
        return None
    return (float(h[:-1]), None if _NO_VALUE.match(a) else float(a[:-1]), float(m)), i + 3


def parse_district_lines(lines: list[str]) -> list[MpiRow]:
    """Lines of the form ``<district> <NFHS-4 H A MPI | –––> <NFHS-5 H A MPI | –––>``."""
    out = []
    for line in lines:
        words = line.split()
        first = next((i for i, w in enumerate(words) if _TOKEN.match(w)), None)
        if not first:
            continue
        name = re.sub(r"\s*\*+$", "", " ".join(words[:first])).strip()
        tokens = words[first:]
        if not re.search(r"[A-Za-z]", name) or re.search(r"\d", name) or name.lower().startswith(("headcount", "district", "india", "state", "percentage")):
            continue
        r4 = _round(tokens, 0)
        r5 = _round(tokens, r4[1]) if r4 else None
        if r4 is None or r5 is None or r5[1] != len(tokens) or (r4[0] is None and r5[0] is None):
            continue
        out.append(MpiRow(name, {"nfhs-4": r4[0], "nfhs-5": r5[0]}, tokens))
    return out


def rows_from_fragments(frags: list[tuple[float, float, str, float]]) -> list[str]:
    """Plain text lines (names then rejoined numbers); used where no stray table is present."""
    return [" ".join([t for _, t, _ in ln.names] + [t for _, t in merge_numbers(ln.nums)]) for ln in build_lines(frags)]


def page_rows(lines: list[Line], is_home: Callable[[str], bool], foreign: dict[str, list[str]]) -> tuple[list[MpiRow], list[str]]:
    """District rows of one page.

    Some pages also carry a stray copy of another state's table. Its district names are set at a different text size,
    so the page's own size is the one used by names that are districts of the page's state. Lines with only stray names
    are skipped. Where a stray row shares a line with a real row, the stray row's values (known from its own state's
    page, passed in ``foreign``) are removed column by column; the arithmetic check later confirms what remains.
    """
    sizes: Counter = Counter()
    for ln in lines:
        for sz in {n[2] for n in ln.names}:
            if is_home(" ".join(t for _x, t, z in ln.names if z == sz)):
                sizes[sz] += 1
    if not sizes:
        return [], []
    home = sizes.most_common(1)[0][0]
    # A stray row's name can sit on its own line just above or below the line where its numbers collided with a real row.
    lines = list(lines)
    for i, ln in enumerate(lines):
        if ln.names and not ln.nums and all(sz != home for *_, sz in ln.names):
            for j in (i - 1, i + 1):
                if 0 <= j < len(lines) and abs(lines[j].y - ln.y) < 8 and len(lines[j].nums) >= 9 and all(sz == home for *_, sz in lines[j].names):
                    lines[j] = Line(lines[j].y, lines[j].names + ln.names, lines[j].nums)
                    lines[i] = Line(ln.y, [], [])
                    break
    clean = [ln for ln in lines if ln.names and all(sz == home for *_, sz in ln.names)]
    cols: dict[int, list[float]] = defaultdict(list)
    for ln in clean:
        merged = merge_numbers(ln.nums)
        if len(merged) == 6:
            for k, (x, _t) in enumerate(merged):
                cols[k].append(x)
    centers = [sorted(cols[k])[len(cols[k]) // 2] for k in sorted(cols)]
    rows: list[MpiRow] = []
    problems: list[str] = []
    for ln in lines:
        own = [n for n in ln.names if n[2] == home]
        stray = [n for n in ln.names if n[2] != home]
        if not own:
            continue
        nums = ln.nums
        if stray:
            stray_name = " ".join(t for _, t, _ in stray)
            tokens = foreign.get(stray_name)
            nums = subtract(nums, tokens, centers) if tokens else None
            if nums is None:
                problems.append(f"{' '.join(t for _, t, _ in own)} (line shared with stray row '{stray_name}')")
                continue
        rows += parse_district_lines([" ".join([t for _, t, _ in own] + [t for _, t in merge_numbers(nums)])])
    return rows, problems


def extract_pages(content: bytes) -> list[tuple[int, str, list[tuple[float, float, str, float]]]]:
    """(page number, plain text, positioned fragments (x, y, text, text size)) for each page."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    pages = []
    for i, page in enumerate(reader.pages):
        frags: list[tuple[float, float, str, float]] = []

        def visit(t, cm, tm, _fd, fs, frags=frags):  # noqa: ANN001
            if t and t.strip():
                size = round(abs(float(tm[3]) * float(cm[3]) * float(fs or 1)), 1)
                frags.append((float(tm[4]) + float(cm[4]), float(tm[5]) + float(cm[5]), t.strip(), size))

        txt = page.extract_text(visitor_text=visit) or ""
        pages.append((i + 1, txt, frags))
    return pages


def state_of_page(txt: str, known: dict[str, str]) -> str | None:
    """The state a district page belongs to, from its title ('X: Overview of Districts') or running header ('X MPI: PROGRESS REVIEW')."""
    m = re.search(r"([A-Z][A-Za-z&. ]+?):\s*Overview of Districts", txt)
    if m and econ_region_id(m.group(1)):
        return econ_region_id(m.group(1))
    m = re.search(r"([A-Z][A-Z&. ]{3,}?)\s*MPI: PROGRESS REVIEW", txt)
    if m:
        return econ_region_id(m.group(1).title())
    return None


def name_variants(name: str) -> list[str]:
    """'Bellary (Ballari)' -> ['bellaryballari', 'bellary', 'ballari']."""
    out = [norm_name(name)]
    m = re.match(r"^(.*?)\((.*?)\)\s*$", name)
    if m:
        out += [norm_name(m.group(1)), norm_name(m.group(2))]
    return [v for v in out if v]


def match_district(name: str, candidates: dict[str, str], state: str | None = None) -> tuple[str | None, str]:
    """candidates: normalised name -> region id, for one state (and its successors). Returns (id, method).

    Only exact names, the published alternative in parentheses and the reviewed aliases match. There is no fuzzy
    matching: a near-miss can be a different district (e.g. an undivided parent and one of its successors).
    """
    aliases = DISTRICT_ALIASES.get(state or "", {})
    for key in name_variants(name):
        key = aliases.get(key, key)
        if key in candidates:
            return candidates[key], "exact"
    return None, "unmatched"


_METHOD = ("NITI Aayog's National MPI (Alkire–Foster method): 12 indicators across health, education and standard of living, computed from NFHS "
           "unit-level data. A person is multidimensionally poor if deprived in at least one third of the weighted indicators. Headcount ratio (H) is "
           "the share of people who are poor; intensity (A) is the average deprivation share among the poor; MPI = H × A. INDIQ reads the published "
           "tables and keeps a row only if MPI = H × A holds within rounding.")


class NitiMpiAdapter(EconomyAdapter):
    id = "niti-mpi-2023"
    source = {
        "id": "niti-aayog",
        "name": "NITI Aayog publications",
        "provider": "NITI Aayog, Government of India",
        "homepage_url": "https://www.niti.gov.in/",
        "access_method": "download",
        "requires_credentials": False,
        "terms_notes": "Copyright NITI Aayog; no open licence. Its copyright policy allows reproduction free of charge with permission, reproduced accurately and with the source acknowledged.",
    }
    bounds = {"mpi_headcount": (0, 100), "mpi_intensity": (33, 100), "mpi_index": (0, 1)}
    datasets = [{
        "id": DATASET_ID, "title": "Multidimensional poverty by state and district — NITI Aayog National MPI 2023",
        "summary": "Share of people multidimensionally poor, intensity of poverty and MPI for India, every state/UT and every district, 2015-16 and 2019-21.",
        "description": ("National Multidimensional Poverty Index: A Progress Review 2023 (NITI Aayog, with OPHI and UNDP) estimates multidimensional poverty "
                        "for 36 states/UTs and 707 districts from NFHS-4 (2015-16) and NFHS-5 (2019-21). This is the only official district-level poverty "
                        "measure covering all of India."),
        "category": "economy", "tags": ["poverty", "mpi", "district", "living standards", "niti aayog"], "provider": "NITI Aayog", "source_url": MPI_SOURCE,
        # Verified against the report and NITI Aayog's website policy (2026-12-11): the report says only "Copyright @ NITI Aayog, 2023"
        # and states no open licence; NITI's copyright policy allows reproduction free of charge with NITI's permission and attribution.
        "license_name": "© NITI Aayog 2023. No open licence: reproduction needs NITI Aayog's permission and attribution",
        "license_url": "https://www.niti.gov.in/website-policy",
        "attribution": "Source: NITI Aayog, National Multidimensional Poverty Index: A Progress Review 2023.",
        "citation": "NITI Aayog (2023). National Multidimensional Poverty Index: A Progress Review 2023. New Delhi.", "update_frequency": "static",
        "expected_update_days": None, "geographic_levels": ["country", "state", "district"], "source_format": "PDF", "export_formats": ["csv", "json"],
        "methodology": _METHOD,
        "caveats": ["Read from a PDF: each row is checked (MPI = H × A) and rejected if inconsistent.",
                    "District names are matched to current boundaries within each state. In states that created districts after the survey, a district's "
                    "surveyed area may be larger than today's district of the same name; those values carry a boundary note. New districts have no value.",
                    "Survey-based estimates: NITI publishes standard errors for states only."],
        "schema_fields": [], "integration_status": "integrated",
    }]
    _common = {"dataset_id": DATASET_ID, "granularity": "survey", "geographic_levels": ["country", "state", "district"], "methodology": _METHOD,
               "category_id": "econ-living", "value_kind": "official_estimate", "reference_period": "survey_round", "breakdown": {},
               "source_table": "Annexe Table 1 (states) and 'Overview of Districts' tables", "price_basis": None, "base_year": None}
    indicators = [
        {**_common, "id": "mpi_headcount", "name": "Multidimensional poverty headcount ratio", "short_name": "MPI headcount", "unit": "%",
         "comparability_key": "mpi_headcount_niti2023", "aggregation": "mean", "higher_is": "worse", "sort_order": 0,
         "description": "Share of the population who are multidimensionally poor (H)."},
        {**_common, "id": "mpi_intensity", "name": "Intensity of multidimensional poverty", "short_name": "MPI intensity", "unit": "%",
         "comparability_key": "mpi_intensity_niti2023", "aggregation": "mean", "higher_is": "worse", "sort_order": 1,
         "description": "Average share of weighted deprivations experienced by poor people (A)."},
        {**_common, "id": "mpi_index", "name": "Multidimensional Poverty Index (MPI)", "short_name": "MPI", "unit": "index",
         "comparability_key": "mpi_index_niti2023", "aggregation": "mean", "higher_is": "worse", "sort_order": 2,
         "description": "MPI = H × A, between 0 and 1."},
    ]

    def fetch(self, ctx: IngestionContext) -> list[RawArtefact]:
        """Download the report, or read a copy saved by an administrator (``--param file=/path/to/report.pdf``).

        niti.gov.in answers some automated clients with HTTP 403. INDIQ identifies itself honestly and does not
        disguise its requests; if the download is refused, save the PDF from the source URL in a browser and pass it as ``file``.
        """
        path = ctx.params.get("file")
        if path:
            from pathlib import Path

            content = Path(path).read_bytes()
            url = f"{MPI_SOURCE} (administrator-supplied copy)"
        else:
            try:
                res = fetch_bytes(MPI_SOURCE, max_bytes=80 * 1024 * 1024, attempts=2)
            except FetchError as exc:
                raise FetchError(f"{exc}. niti.gov.in refused the automated download: save the PDF from {MPI_SOURCE} "
                                 "and run `indiq ingest niti-mpi-2023 --param file=/path/to/the.pdf`.") from exc
            content, url = res.content, res.url
        if not content.startswith(b"%PDF"):
            raise ValueError("Not a PDF: expected NITI Aayog's National MPI 2023 report")
        return [RawArtefact("India-National-MPI-2023.pdf", content, hashlib.sha256(content).hexdigest(), url)]

    def transform(self, ctx: IngestionContext, raw: list[RawArtefact], report: ValidationReport) -> dict[str, pd.DataFrame]:
        pages = extract_pages(raw[0].content)
        districts = ctx.db.execute(text("SELECT id, name, name_variants, state_id FROM regions WHERE level = 'district'")).all()
        by_state: dict[str, dict[str, str]] = defaultdict(dict)
        for d in districts:
            for n in [d.name, *(d.name_variants or [])]:
                for v in name_variants(n):
                    by_state[d.state_id].setdefault(v, d.id)
        recs: list[dict] = []

        # ---- states and India
        state_rows: list[MpiRow] = []
        for _n, txt, _f in pages:
            if "Table 1 - State/UT-Wise: Headcount Ratio, Intensity, MPI" in txt and "(Rural)" not in txt.split("\n")[0]:
                state_rows += parse_state_table(txt.split("\n"))
        rounds_with_ladakh = {r for row in state_rows if econ_region_id(row.name) == "in-la" for r in ROUNDS}
        for row in state_rows:
            rid = econ_region_id(row.name)
            if rid is None:
                report.unmatched_regions += 1
                report.add_issue("unmapped_state", example=row.name)
                continue
            recs += self._records(row, rid, report, rounds_with_ladakh)
        report.check("parse.state_table", len(state_rows) >= 30, f"{len(state_rows)} state/UT/India rows read from annexe Table 1")

        # ---- districts: pass 1 reads each page on its own; pass 2 re-reads pages whose lines collided with a stray table
        district_pages = []
        for _n, txt, frags in pages:
            if "Headcount Ratio" not in txt or "Intensity" not in txt or "MPI" not in txt or "Table 1 -" in txt:
                continue
            state = state_of_page(txt, {})
            if state in (None, "in"):
                continue  # national chart pages list states, not districts
            candidates = dict(by_state.get(state, {}))
            for succ in SUCCESSORS.get(state, []):
                candidates.update(by_state.get(succ, {}))
            district_pages.append((state, candidates, build_lines(frags)))
        foreign: dict[str, list[str]] = {}
        first: list[tuple[str, dict, list[MpiRow], list[str]]] = []
        for state, candidates, lines in district_pages:
            rows, problems = page_rows(lines, lambda t, c=candidates, st=state: match_district(t, c, st)[0] is not None, {})
            first.append((state, candidates, rows, problems))
            for row in rows:
                if row.tokens:
                    foreign.setdefault(row.name, row.tokens)
        parsed = 0
        seen: set[str] = set()
        matched_by_state: dict[str, set[str]] = defaultdict(set)
        for (state, candidates, rows, problems), (_s, _c, lines) in zip(first, district_pages, strict=True):
            if problems:
                rows, problems = page_rows(lines, lambda t, c=candidates, st=state: match_district(t, c, st)[0] is not None, foreign)
                for p in problems:
                    report.add_issue("district_row_unreadable", example=f"{p} [{state}]")
            for row in rows:
                parsed += 1
                if row.values.get("nfhs-5") is None:
                    # Only a 2015-16 value: a district split up before NFHS-5. Its area matches no current district.
                    report.add_issue("district_split_before_nfhs5", example=f"{row.name} ({state})")
                    continue
                rid, method = match_district(row.name, candidates, state)
                if rid is None:
                    report.unmatched_regions += 1
                    report.add_issue("unmatched_district", example=f"{row.name} ({state})")
                    continue
                if rid in seen:
                    report.add_issue("district_matched_twice", example=f"{row.name} -> {rid}")
                    continue
                seen.add(rid)
                matched_by_state[state].add(rid)
                recs += self._records(row, rid, report, set(ROUNDS), match=method, published_name=row.name, state=state)
        # Boundary note where the state now has districts the survey did not have.
        for state, ids in matched_by_state.items():
            new = len(set(by_state.get(state, {}).values())) - len(ids)
            if new > 0:
                note = (f"{new} current district(s) in this state have no NFHS-5 estimate (created after the survey or not matched). Districts they were carved "
                        "from kept their names, so this value may describe a larger area than today's district.")
                for r in recs:
                    if r["region_id"] in ids:
                        r["attributes"]["boundary_note"] = note
        report.check("parse.district_tables", parsed >= 650, f"{parsed} district rows read; {len(seen)} matched to current districts")
        return {DATASET_ID: pd.DataFrame(recs)}

    @staticmethod
    def _records(row: MpiRow, rid: str, report: ValidationReport, rounds_with_ladakh: set[str], **attrs) -> list[dict]:
        out = []
        for rnd in ROUNDS:
            if row.values.get(rnd) is None:
                continue  # district not surveyed in this round (shown as "–––" in the report)
            h, a, m = row.values[rnd]
            if not consistent(h, a, m):
                report.rows_rejected += 1
                report.add_issue("mpi_inconsistent_row", example=f"{row.name} {rnd}: {h}% × {a}% ≠ {m}")
                continue
            start, end, label = SURVEY_ROUNDS[rnd]
            target, note = apply_territory_rule(rid, start, rnd in rounds_with_ladakh)
            base = {"period_label": label, "survey": rnd.upper(), "territory_note": note, **attrs}
            base = {k: v for k, v in base.items() if v is not None}
            for ind, v in (("mpi_headcount", h), ("mpi_intensity", a), ("mpi_index", m)):
                if v is None:
                    continue  # intensity is undefined where the headcount is 0
                out.append({"indicator_id": ind, "region_id": target, "station_key": None, "period_start": start, "period_end": end, "granularity": "survey",
                            "value": v, "quality_flag": "ok", "attributes": dict(base)})
        return out
