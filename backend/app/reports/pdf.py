"""Branded PDF reports (ReportLab).

Layout: cover page, optional table of contents, running header and footer with "page X of Y", numbered sections,
charts kept together with their captions, tables whose cells wrap (never clipped) and whose header repeats across
pages, a sources table and a methodology appendix. Fonts: DejaVu Sans (ships with matplotlib, has the ₹ glyph).
"""

from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

from app.reports.charts import FONT_DIR
from app.reports.writer import fmt_num

NAVY = colors.HexColor("#102033")
TEAL = colors.HexColor("#0e8fa0")
INK = colors.HexColor("#16181d")
INK2 = colors.HexColor("#474c55")
INK3 = colors.HexColor("#686e78")
LINE = colors.HexColor("#dcdbd5")
ZEBRA = colors.HexColor("#f6f6f3")
LOGO = Path(__file__).parent / "assets" / "indiq-logo-light.png"
PAGE_W, PAGE_H = A4
MARGIN = 20 * mm
FRAME_W = PAGE_W - 2 * MARGIN

_fonts = False


def _register_fonts() -> None:
    global _fonts
    if _fonts:
        return
    pdfmetrics.registerFont(TTFont("Sans", f"{FONT_DIR}/DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont("Sans-Bold", f"{FONT_DIR}/DejaVuSans-Bold.ttf"))
    pdfmetrics.registerFont(TTFont("Sans-Italic", f"{FONT_DIR}/DejaVuSans-Oblique.ttf"))
    from reportlab.pdfbase.pdfmetrics import registerFontFamily

    registerFontFamily("Sans", normal="Sans", bold="Sans-Bold", italic="Sans-Italic", boldItalic="Sans-Bold")
    _fonts = True


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("body", fontName="Sans", fontSize=9.6, leading=14.2, textColor=INK, alignment=TA_LEFT, spaceAfter=6)
    return {
        "body": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=11, textColor=INK3, spaceAfter=4),
        "caption": ParagraphStyle("caption", parent=base, fontSize=7.8, leading=10.5, textColor=INK3, spaceBefore=2, spaceAfter=10),
        "h1": ParagraphStyle("h1", parent=base, fontName="Sans-Bold", fontSize=15, leading=19, textColor=NAVY, spaceBefore=6, spaceAfter=8),
        "contents": ParagraphStyle("contents", parent=base, fontName="Sans-Bold", fontSize=15, leading=19, textColor=NAVY, spaceAfter=10),
        "h3": ParagraphStyle("h3", parent=base, fontName="Sans-Bold", fontSize=9.6, leading=13, textColor=INK, spaceBefore=8, spaceAfter=3),
        "h2": ParagraphStyle("h2", parent=base, fontName="Sans-Bold", fontSize=11.5, leading=15, textColor=NAVY, spaceBefore=10, spaceAfter=5),
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=12, bulletIndent=2, spaceAfter=4),
        "cell": ParagraphStyle("cell", parent=base, fontSize=7.8, leading=10, spaceAfter=0),
        "head": ParagraphStyle("head", parent=base, fontName="Sans-Bold", fontSize=7.8, leading=10, textColor=colors.white, spaceAfter=0),
        "cover_title": ParagraphStyle("ct", parent=base, fontName="Sans-Bold", fontSize=24, leading=30, textColor=NAVY, spaceAfter=10),
        "cover_sub": ParagraphStyle("cs", parent=base, fontSize=11.5, leading=16, textColor=INK2, spaceAfter=4),
        "toc1": ParagraphStyle("toc1", parent=base, fontSize=9.6, leading=15, leftIndent=0),
    }


class ReportDoc(BaseDocTemplate):
    def __init__(self, buf: io.BytesIO, meta: dict) -> None:
        super().__init__(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=24 * mm, bottomMargin=20 * mm,
                         title=meta["title"], author="INDIQ Report Studio", subject=meta.get("scope", ""), creator="INDIQ (indiq.co.in)")
        self.meta = meta
        frame = Frame(MARGIN, 20 * mm, FRAME_W, PAGE_H - 44 * mm, id="body", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        cover = Frame(MARGIN, MARGIN, FRAME_W, PAGE_H - 2 * MARGIN, id="cover", leftPadding=0, rightPadding=0)
        self.addPageTemplates([PageTemplate("cover", [cover], onPage=self._cover_page), PageTemplate("body", [frame], onPage=self._body_page)])

    def afterFlowable(self, flowable) -> None:  # noqa: ANN001, N802 - ReportLab hook
        if isinstance(flowable, Paragraph) and flowable.style.name == "h1":
            self.notify("TOCEntry", (0, flowable.getPlainText(), self.page))

    def _cover_page(self, canv, doc) -> None:  # noqa: ANN001
        canv.saveState()
        canv.setFillColor(NAVY)
        canv.rect(0, 0, PAGE_W, 14 * mm, stroke=0, fill=1)
        canv.setFillColor(TEAL)
        canv.rect(0, 14 * mm, PAGE_W, 1.2 * mm, stroke=0, fill=1)
        canv.setFillColor(colors.white)
        canv.setFont("Sans", 8)
        canv.drawString(MARGIN, 5.5 * mm, "INDIQ Report Studio · indiq.co.in · India, Decoded.")
        canv.drawRightString(PAGE_W - MARGIN, 5.5 * mm, f"Generated {self.meta['generated']}")
        canv.restoreState()

    def _body_page(self, canv, doc) -> None:  # noqa: ANN001
        canv.saveState()
        canv.setStrokeColor(LINE)
        canv.setLineWidth(0.5)
        canv.line(MARGIN, PAGE_H - 15 * mm, PAGE_W - MARGIN, PAGE_H - 15 * mm)
        canv.setFont("Sans-Bold", 8)
        canv.setFillColor(NAVY)
        canv.drawString(MARGIN, PAGE_H - 12.5 * mm, "INDIQ")
        canv.setFont("Sans", 8)
        canv.setFillColor(INK3)
        title = self.meta["title"] if len(self.meta["title"]) < 90 else self.meta["title"][:87] + "…"
        canv.drawString(MARGIN + 11 * mm, PAGE_H - 12.5 * mm, title)
        canv.line(MARGIN, 14 * mm, PAGE_W - MARGIN, 14 * mm)
        canv.drawString(MARGIN, 9.5 * mm, f"{self.meta['scope']} · {self.meta['period']}"[:110])
        canv.restoreState()


class NumberedCanvas:
    """Second pass to print 'Page X of Y' (classic ReportLab recipe)."""

    @staticmethod
    def make():  # noqa: ANN205
        from reportlab.pdfgen import canvas

        class _C(canvas.Canvas):
            def __init__(self, *a, **k) -> None:
                super().__init__(*a, **k)
                self._saved: list[dict] = []

            def showPage(self) -> None:  # noqa: N802
                self._saved.append(dict(self.__dict__))
                self._startPage()

            def save(self) -> None:
                total = len(self._saved)
                for state in self._saved:
                    self.__dict__.update(state)
                    if self._pageNumber > 1:
                        self.setFont("Sans", 8)
                        self.setFillColor(INK3)
                        self.drawRightString(PAGE_W - MARGIN, 9.5 * mm, f"Page {self._pageNumber} of {total}")
                    super().showPage()
                super().save()

        return _C


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text or ""), style)


def _table(rows: list[list[str]], widths: list[float], st: dict) -> Table:
    data = [[_p(c, st["head"]) for c in rows[0]]] + [[_p(str(c), st["cell"]) for c in r] for r in rows[1:]]
    t = Table(data, colWidths=[w * FRAME_W for w in widths], repeatRows=1, hAlign="LEFT")
    style = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    style += [("BACKGROUND", (0, i), (-1, i), ZEBRA) for i in range(2, len(data), 2)]
    t.setStyle(TableStyle(style))
    return t


def _image(png: bytes, max_h: float = 105 * mm) -> Image:
    from reportlab.lib.utils import ImageReader

    reader = ImageReader(io.BytesIO(png))
    w, h = reader.getSize()
    scale = min(FRAME_W / w, max_h / h)
    return Image(io.BytesIO(png), width=w * scale, height=h * scale)


def build_pdf(report: dict) -> tuple[bytes, int]:
    """report: {title, scope, period, generated, category, depth, sections[], narrative{}, facts{}, figures[{indicator, png, caption, title}],
    sources[], methodology{...}}. Returns (pdf bytes, page count)."""
    _register_fonts()
    st = _styles()
    buf = io.BytesIO()
    doc = ReportDoc(buf, {"title": report["title"], "scope": report["scope"], "period": report["period"], "generated": report["generated"]})
    story: list = []
    nar = report["narrative"]
    facts = report["facts"]
    sections = [s["id"] for s in report["sections"]]
    labels = {s["id"]: s["label"] for s in report["sections"]}

    # ---- cover
    if LOGO.exists():
        story.append(Image(str(LOGO), width=62 * mm, height=62 * mm * 429 / 1200, hAlign="LEFT"))
    story += [Spacer(1, 38 * mm), _p(report["category_label"].upper(), ParagraphStyle("k", parent=st["small"], textColor=TEAL, fontName="Sans-Bold")),
              Spacer(1, 3 * mm), _p(report["title"], st["cover_title"]), _p(report["scope"], st["cover_sub"]), _p(f"Reporting period: {report['period']}", st["cover_sub"]),
              Spacer(1, 10 * mm)]
    story.append(_table([["Generated", "Report type", "Narrative", "Data"],
                         [report["generated"], report["type_label"], report["narrative_label"], f"{len(report['sources'])} official datasets"]],
                        [0.22, 0.22, 0.28, 0.28], st))
    story += [Spacer(1, 8 * mm), _p("All figures are reproduced from official publications stored in INDIQ, with their periods and sources. Changes, growth "
                                    "rates, ranks and distributions are calculated by INDIQ and labelled as such.", st["small"])]
    story += [NextPageTemplate("body"), PageBreak()]

    # ---- contents (standard and detailed reports)
    if report["depth"] != "summary":
        toc = TableOfContents()
        toc.levelStyles = [st["toc1"]]
        story += [_p("Contents", st["contents"]), toc, PageBreak()]

    n = 0

    def h1(label: str) -> None:
        nonlocal n
        n += 1
        story.append(CondPageBreak(45 * mm))
        story.append(Paragraph(f"{n}. {escape(label)}", st["h1"]))

    def para(text: str) -> None:
        for chunk in [c for c in (text or "").split("\n") if c.strip()]:
            story.append(_p(chunk.strip(), st["body"]))

    figs_by_ind: dict[str, list] = {}
    for f in report["figures"]:
        figs_by_ind.setdefault(f["indicator"], []).append(f)

    def figure(f: dict, titled: bool = True) -> None:
        head = [_p(f["title"], st["h3"])] if titled else []
        story.append(KeepTogether([*head, _image(f["png"], 120 * mm if f["kind"] == "map" else 95 * mm), _p(f["caption"], st["caption"])]))

    for sid in sections:
        if sid == "executive_summary":
            h1(labels[sid])
            para(nar.get("executive_summary", ""))
            rows = [["Indicator", "Region", "Latest value", "Period", "Change", "Nature"]]
            for ind in facts["indicators"]:
                for r in ind["regions"]:
                    if r["status"] == "ok":
                        ch = f"{r['change_pct']:+.1f}% since {r['first']['period']}" if r.get("change_pct") is not None and r["first"]["period"] != r["latest"]["period"] else "—"
                        rows.append([ind["name"], r["region"], fmt_num(r["latest"]["value"], ind["unit"]), r["latest"]["period"], ch, ind["value_kind"]])
            if len(rows) > 1:
                story += [Spacer(1, 2 * mm), _p("Key indicators", st["h2"]), _table(rows[:40], [0.24, 0.13, 0.16, 0.14, 0.16, 0.17], st),
                          _p("Change is calculated by INDIQ from the stored series (latest versus first period shown).", st["caption"])]
        elif sid == "scope_methodology":
            h1(labels[sid])
            para(nar.get("introduction", ""))
            m = report["methodology"]
            for line in m["points"]:
                story.append(Paragraph(escape(line), st["bullet"], bulletText="•"))
        elif sid == "regional_overview" and nar.get("regional_overview"):
            h1(labels[sid])
            para(nar["regional_overview"])
        elif sid == "indicator_analysis":
            h1(labels[sid])
            texts = {x["indicator_id"]: x["text"] for x in nar.get("indicator_analysis", [])}
            for ind in facts["indicators"]:
                story.append(CondPageBreak(60 * mm))
                story.append(_p(ind["name"], st["h2"]))
                story.append(_p(f"{ind['value_kind']} · {ind['unit']} · {ind['publisher']}", st["small"]))
                para(texts.get(ind["id"], ""))
                for f in [f for f in figs_by_ind.get(ind["id"], []) if f["kind"] == "line"]:
                    figure(f, titled=False)
                for r in ind["regions"]:
                    if r["status"] != "ok" and r.get("note"):
                        story.append(_p(f"{r['region']}: {r['note']}", st["small"]))
        elif sid == "comparison" and facts.get("comparisons"):
            h1(labels[sid])
            para(nar.get("comparison", ""))
            rows = [["Indicator", "Status", "Latest common period", "Values", "Notes"]]
            for c in facts["comparisons"]:
                vals = "; ".join(f"{x['region']}: {fmt_num(x['value'], c.get('unit', ''))}" for x in c.get("latest", []))
                rows.append([c["indicator"], c["status"], c.get("latest_common_period") or "—", vals or "—", "; ".join((c.get("reasons") or []) + (c.get("cautions") or []))[:300]])
            story.append(_table(rows, [0.22, 0.1, 0.16, 0.24, 0.28], st))
            story.append(_p("'Blocked' comparisons are not valid (different levels, totals across different-sized areas, or no common period). "
                            "'Caution' lists differences to keep in mind.", st["caption"]))
        elif sid == "distribution":
            h1(labels[sid])
            para(nar.get("distribution", ""))
            for ind in facts["indicators"]:
                d = ind.get("distribution")
                if not d:
                    continue
                figs = [f for f in figs_by_ind.get(ind["id"], []) if f["kind"] in ("map", "bar")]
                for f in figs:
                    figure(f)
                sm = d["summary"]
                story.append(_p(f"{ind['name']}, {d['period']}: {d['coverage']['with_data']} of {d['coverage']['total']} {d['level']}s"
                                + (f" of {d['within']}" if d.get("within") else "") + f" with data; median {fmt_num(sm['median'], ind['unit'])}, "
                                f"range {fmt_num(sm['min'], ind['unit'])} to {fmt_num(sm['max'], ind['unit'])}." + (f" India, same period: {fmt_num(d['india']['value'], ind['unit'])}." if d.get("india") else "")
                                + (f" {d['note']}" if d.get("note") else ""), st["small"]))
        elif sid == "key_findings" and nar.get("key_findings"):
            h1(labels[sid])
            for f in nar["key_findings"]:
                story.append(Paragraph(escape(f), st["bullet"], bulletText="•"))
        elif sid == "conclusions" and nar.get("conclusions"):
            h1(labels[sid])
            para(nar["conclusions"])
        elif sid == "limitations":
            h1(labels[sid])
            for t in report["limitations"]:
                story.append(Paragraph(escape(t), st["bullet"], bulletText="•"))
        elif sid == "sources":
            h1(labels[sid])
            rows = [["Dataset", "Publisher", "Periods used", "Version / updated", "Nature"]]
            for s in report["sources"]:
                rows.append([s["dataset_title"], s["publisher"], ", ".join(s.get("periods", [])[:6]) or "—",
                             f"v{s['version_number']}" + (f", {s['last_updated'][:10]}" if s.get("last_updated") else "") if s.get("version_number") else (s.get("last_updated") or "—")[:10],
                             ", ".join(s.get("value_kinds", []))])
            story.append(_table(rows, [0.32, 0.22, 0.16, 0.13, 0.17], st))
            story.append(Spacer(1, 3 * mm))
            for s in report["sources"]:
                if s.get("source_url"):
                    story.append(Paragraph(f'{escape(s["dataset_title"])}: <link href="{escape(s["source_url"])}" color="#0e8fa0">{escape(s["source_url"][:110])}</link>',
                                           st["small"]))
            story += [Spacer(1, 4 * mm), _p("Methodology note", st["h2"])]
            for line in report["methodology"]["notes"]:
                story.append(Paragraph(escape(line), st["bullet"], bulletText="•"))

    doc.multiBuild(story, canvasmaker=NumberedCanvas.make())
    pdf = buf.getvalue()
    from pypdf import PdfReader

    pages = len(PdfReader(io.BytesIO(pdf)).pages)
    return pdf, pages


def generated_stamp(now: datetime) -> str:
    from datetime import timedelta, timezone

    return now.astimezone(timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %Y, %H:%M IST")
