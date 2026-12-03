"""Render LLM_Ch1-5_Question_Paper.pdf and LLM_Ch1-5_Solutions.pdf from questions.json.

Usage:  python render_pdfs.py [questions.json] [output_folder]
Needs:  pip install reportlab matplotlib   (matplotlib only supplies the DejaVu fonts on Windows)
Add Chapter 6 later by appending its questions (numbers 101-120, chapter 6) to questions.json
and re-running; titles below pick up the chapter count automatically.
"""
import json, re, sys
from collections import OrderedDict
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageBreak, PageTemplate,
                                Paragraph, Preformatted, Spacer, Table, TableStyle)

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "questions.json")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else ".")

# ---------- fonts (DejaVu covers ₹ ≈ × → Σ ² etc.) ----------
def _font_dir():
    """DejaVu fonts: system folder on Linux, else the copy bundled with matplotlib (works on Windows)."""
    for d in ["/usr/share/fonts/truetype/dejavu/"]:
        if Path(d, "DejaVuSans.ttf").exists():
            return d
    import matplotlib
    return str(Path(matplotlib.get_data_path(), "fonts", "ttf")) + "/"


FD = _font_dir()
for name, file in [("Sans", "DejaVuSans.ttf"), ("Sans-B", "DejaVuSans-Bold.ttf"),
                   ("Sans-I", "DejaVuSans-Oblique.ttf"), ("Sans-BI", "DejaVuSans-BoldOblique.ttf"),
                   ("Mono", "DejaVuSansMono.ttf"), ("Mono-B", "DejaVuSansMono-Bold.ttf")]:
    pdfmetrics.registerFont(TTFont(name, FD + file))
pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-B", italic="Sans-I", boldItalic="Sans-BI")
pdfmetrics.registerFontFamily("Mono", normal="Mono", bold="Mono-B", italic="Mono", boldItalic="Mono-B")

NAVY = colors.HexColor("#1F3A5F")
GREY = colors.HexColor("#5B6573")
LIGHT = colors.HexColor("#F2F4F7")
RULE = colors.HexColor("#D5DAE1")
GREEN = colors.HexColor("#1E6B3A")

def S(name, **kw):
    base = dict(fontName="Sans", fontSize=10, leading=14, textColor=colors.black)
    base.update(kw)
    return ParagraphStyle(name, **base)

ST = {
    "title": S("title", fontName="Sans-B", fontSize=22, leading=28, textColor=NAVY, alignment=TA_CENTER),
    "subtitle": S("subtitle", fontSize=12, leading=17, textColor=GREY, alignment=TA_CENTER),
    "h1": S("h1", fontName="Sans-B", fontSize=15, leading=20, textColor=NAVY, spaceAfter=2),
    "h1sub": S("h1sub", fontSize=9.5, leading=13, textColor=GREY, spaceAfter=8),
    "h2": S("h2", fontName="Sans-B", fontSize=11.5, leading=16, textColor=NAVY, spaceBefore=8, spaceAfter=4),
    "body": S("body", fontSize=10, leading=14.5),
    "small": S("small", fontSize=9, leading=12.5, textColor=GREY),
    "qhead": S("qhead", fontName="Sans-B", fontSize=10.5, leading=14.5),
    "tag": S("tag", fontSize=8.5, leading=11, textColor=GREY),
    "stem": S("stem", fontSize=10, leading=14.5, spaceBefore=2, spaceAfter=3),
    "opt": S("opt", fontSize=10, leading=14, leftIndent=18, firstLineIndent=-18, spaceAfter=1.5),
    "ar": S("ar", fontSize=10, leading=14.5, leftIndent=0, spaceAfter=2),
    "ans": S("ans", fontName="Sans-B", fontSize=10, leading=14, textColor=GREEN),
    "expl": S("expl", fontSize=9.6, leading=13.6, spaceBefore=1),
    "calc": S("calc", fontName="Mono", fontSize=8.6, leading=12, textColor=colors.HexColor("#222222"),
              backColor=LIGHT, borderPadding=(3, 4, 3, 4), spaceBefore=4, spaceAfter=2),
    "code": S("code", fontName="Mono", fontSize=8.2, leading=10.6),
    "grid": S("grid", fontName="Mono", fontSize=9, leading=11.5),
    "gridh": S("gridh", fontName="Sans-B", fontSize=9, leading=11.5, textColor=colors.white, alignment=TA_CENTER),
}

FORMAT_LABEL = {"Single-correct": "Single-correct", "Multiple-correct": "Multiple-correct",
                "Assertion-Reason": "Assertion–Reason", "Code/output": "Code/output"}


def rich(text):
    """Escape XML, then turn `code` into monospace."""
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for p in parts:
        if p.startswith("`") and p.endswith("`") and len(p) > 1:
            out.append(f'<font name="Mono" size="9">{escape(p[1:-1])}</font>')
        else:
            out.append(escape(p))
    return "".join(out)


def code_block(code):
    pre = Preformatted(code, ST["code"])
    t = Table([[pre]], colWidths=[170 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                           ("BOX", (0, 0), (-1, -1), 0.5, RULE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return t


def tag_line(q):
    return f"[{q['type']} | {FORMAT_LABEL[q['format']]} | {q['difficulty']}]"


def chapters(qs):
    ch = OrderedDict()
    for q in qs:
        ch.setdefault(q["chapter"], []).append(q)
    return ch


class Doc(BaseDocTemplate):
    def __init__(self, path, footer, **kw):
        super().__init__(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                         topMargin=18 * mm, bottomMargin=18 * mm, **kw)
        self.footer = footer
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=self._decorate)])

    def _decorate(self, canv, doc):
        canv.saveState()
        canv.setStrokeColor(RULE)
        canv.setLineWidth(0.5)
        canv.line(20 * mm, 13 * mm, A4[0] - 20 * mm, 13 * mm)
        canv.setFont("Sans", 8)
        canv.setFillColor(GREY)
        canv.drawString(20 * mm, 8.5 * mm, self.footer)
        canv.drawRightString(A4[0] - 20 * mm, 8.5 * mm, f"Page {doc.page}")
        canv.restoreState()


# ---------------------------------------------------------------- question paper
def question_block(q):
    items = [Paragraph(f"Q{q['number']}.", ST["qhead"]), Paragraph(escape(tag_line(q)), ST["tag"])]
    if q["format"] == "Assertion-Reason":
        items.append(Spacer(1, 2))
        items.append(Paragraph(f"<b>Assertion (A):</b> {rich(q['assertion'])}", ST["ar"]))
        items.append(Paragraph(f"<b>Reason (R):</b> {rich(q['reason'])}", ST["ar"]))
    else:
        stem = rich(q["stem"])
        if q["format"] == "Multiple-correct":
            stem += " <b>(One or more correct)</b>"
        items.append(Paragraph(stem, ST["stem"]))
    if q.get("code"):
        items.append(Spacer(1, 2))
        items.append(code_block(q["code"]))
        items.append(Spacer(1, 4))
    for L, o in zip("ABCD", q["options"]):
        items.append(Paragraph(f"<b>({L})</b>&nbsp;&nbsp;{rich(o)}", ST["opt"]))
    items.append(Spacer(1, 9))
    return KeepTogether(items)


def title_page(story, data, kind):
    qs = data["questions"]
    n = len(qs)
    chs = chapters(qs)
    story += [Spacer(1, 30 * mm), Paragraph(escape(data["title"]), ST["title"]), Spacer(1, 6)]
    if kind == "paper":
        story.append(Paragraph(f"Question Paper · {n} questions · Suggested time: 150 minutes", ST["subtitle"]))
    else:
        story.append(Paragraph(f"Solutions and Answer Key · {n} questions", ST["subtitle"]))
    story.append(Spacer(1, 4))
    story.append(Paragraph(escape(data.get("source", "")), ST["subtitle"]))
    story.append(Spacer(1, 12 * mm))

    rows = [[Paragraph("<b>Chapter</b>", ST["body"]), Paragraph("<b>Topic</b>", ST["body"]),
             Paragraph("<b>Questions</b>", ST["body"])]]
    for c, cq in chs.items():
        rows.append([Paragraph(f"Chapter {c} ({cq[0]['unit']})", ST["body"]),
                     Paragraph(escape(cq[0]["chapter_title"]), ST["body"]),
                     Paragraph(f"Q{cq[0]['number']}–{cq[-1]['number']}", ST["body"])])
    t = Table(rows, colWidths=[45 * mm, 85 * mm, 35 * mm])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, NAVY),
                           ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
                           ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story += [t, Spacer(1, 10 * mm)]

    if kind == "paper":
        story.append(Paragraph("How the questions work", ST["h2"]))
        notes = [
            "<b>Tag line.</b> Every question shows [type | format | difficulty]. Types: Theory, Numerical, "
            "Scenario, Reasoning. Each chapter has 20 questions, about 40% medium and 60% difficult.",
            "<b>Single-correct.</b> Four options; exactly one is correct.",
            "<b>Multiple-correct.</b> Marked <b>(One or more correct)</b>. Choose every correct option; "
            "an answer counts only if it matches the full set.",
            "<b>Code/output.</b> A short Python snippet in the style of your Day 1–5 scripts. Work out what it "
            "prints, the bug, or the behaviour. Code is shown in a monospace font.",
            "<b>Assertion–Reason.</b> Two statements, Assertion (A) and Reason (R). Decide whether each is true, "
            "and, if both are, whether R correctly explains A. Choose:",
        ]
        for nline in notes:
            story.append(Paragraph(nline, ST["body"]))
            story.append(Spacer(1, 3))
        ar = [("A", "Both A and R are true, and R is the correct explanation of A"),
              ("B", "Both A and R are true, but R is NOT the correct explanation of A"),
              ("C", "A is true, R is false"), ("D", "A is false, R is true")]
        for L, txt in ar:
            story.append(Paragraph(f"<b>({L})</b>&nbsp;&nbsp;{escape(txt)}",
                                   ParagraphStyle("arl", parent=ST["opt"], leftIndent=32, firstLineIndent=-18)))
        story.append(Spacer(1, 6))
        story.append(Paragraph(
            "Use a calculator for numericals. Prices, token counts and benchmark figures are given in the "
            "question wherever they are needed; they come from your notes and change over time. "
            "Answers and explanations are in the separate Solutions file.", ST["small"]))
    else:
        story.append(Paragraph("How to use this file", ST["h2"]))
        for nline in [
            "Questions are grouped by chapter with the same numbering as the Question Paper.",
            "Each entry gives the correct option(s), a short explanation, and, for numericals, the key "
            "calculation line. Assertion–Reason entries say whether A and R are each true and whether R explains A.",
            "A one-page answer grid for quick checking is on the last page.",
        ]:
            story.append(Paragraph("• " + escape(nline), ST["body"]))
            story.append(Spacer(1, 3))
    story.append(PageBreak())


def chapter_heading(c, cq):
    return [Paragraph(f"Chapter {c} · {escape(cq[0]['chapter_title'])}", ST["h1"]),
            Paragraph(f"{cq[0]['unit']} · Questions {cq[0]['number']}–{cq[-1]['number']}", ST["h1sub"])]


def build_paper(data, path):
    doc = Doc(path, "LLM Fundamentals · Chapters 1–5 Practice Test · Question Paper",
              title="LLM Fundamentals: Chapters 1–5 Practice Test — Question Paper", author="Practice test")
    story = []
    title_page(story, data, "paper")
    chs = chapters(data["questions"])
    for i, (c, cq) in enumerate(chs.items()):
        story += chapter_heading(c, cq)
        for q in cq:
            story.append(question_block(q))
        if i < len(chs) - 1:
            story.append(PageBreak())
    doc.build(story)


# ---------------------------------------------------------------- solutions
AR_TEXT = {"A": "Both true; R explains A", "B": "Both true; R does NOT explain A",
           "C": "A true, R false", "D": "A false, R true"}


def solution_block(q):
    letters = q["answer"]
    items = [Paragraph(f"Q{q['number']}. &nbsp;<font size='8.5' color='#5B6573'>{escape(tag_line(q))}</font>",
                       ST["qhead"])]
    if q["format"] == "Assertion-Reason":
        items.append(Paragraph(f"Answer: ({letters[0]}) {escape(AR_TEXT[letters[0]])}", ST["ans"]))
    else:
        label = "Answers" if len(letters) > 1 else "Answer"
        items.append(Paragraph(f"{label}: {', '.join('(' + L + ')' for L in letters)}", ST["ans"]))
        for L in letters:
            items.append(Paragraph(f"<b>({L})</b>&nbsp;&nbsp;{rich(q['options']['ABCD'.index(L)])}",
                                   ParagraphStyle("sopt", parent=ST["opt"], textColor=colors.HexColor("#333333"),
                                                  fontSize=9.4, leading=13)))
    items.append(Paragraph(rich(q["explanation"]), ST["expl"]))
    if q.get("calc"):
        items.append(Paragraph("Key calculation: " + escape(q["calc"]), ST["calc"]))
    items.append(Spacer(1, 8))
    return KeepTogether(items)


def answer_grid(data):
    chs = chapters(data["questions"])
    cols = list(chs.items())
    header = [Paragraph(f"Ch {c}", ST["gridh"]) for c, _ in cols]
    nrows = max(len(cq) for _, cq in cols)
    rows = [header]
    for r in range(nrows):
        row = []
        for _, cq in cols:
            if r < len(cq):
                q = cq[r]
                row.append(Paragraph(f"Q{q['number']:<3} <b>{', '.join(q['answer'])}</b>", ST["grid"]))
            else:
                row.append("")
        rows.append(row)
    w = 170 * mm / len(cols)
    t = Table(rows, colWidths=[w] * len(cols), rowHeights=[16] + [15.5] * nrows)
    style = [("BACKGROUND", (0, 0), (-1, 0), NAVY),
             ("GRID", (0, 0), (-1, -1), 0.4, RULE),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("LEFTPADDING", (0, 0), (-1, -1), 8)]
    for r in range(1, nrows + 1):
        if r % 2 == 0:
            style.append(("BACKGROUND", (0, r), (-1, r), LIGHT))
    t.setStyle(TableStyle(style))
    return t


def build_solutions(data, path):
    doc = Doc(path, "LLM Fundamentals · Chapters 1–5 Practice Test · Solutions",
              title="LLM Fundamentals: Chapters 1–5 Practice Test — Solutions", author="Practice test")
    story = []
    title_page(story, data, "solutions")
    chs = chapters(data["questions"])
    for c, cq in chs.items():
        story += chapter_heading(c, cq)
        for q in cq:
            story.append(solution_block(q))
        story.append(PageBreak())
    story.append(Paragraph("Answer grid", ST["h1"]))
    story.append(Paragraph("Multiple-correct questions list every correct option; Assertion–Reason answers use "
                           "the standard (A)–(D) options.", ST["h1sub"]))
    story.append(answer_grid(data))
    doc.build(story)


if __name__ == "__main__":
    data = json.load(open(SRC, encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    build_paper(data, OUT / "LLM_Ch1-5_Question_Paper.pdf")
    build_solutions(data, OUT / "LLM_Ch1-5_Solutions.pdf")
    print("wrote", OUT / "LLM_Ch1-5_Question_Paper.pdf", "and", OUT / "LLM_Ch1-5_Solutions.pdf")
