"""Build the clean deck from deck.json.  usage: python build_pptx.py <deck.json> <out.pptx>

deck.json: {"project", "subtitle", "source_pdf", "notes_for_cover": [..],
            "sheets": [{"page", "number", "title", "image", "summary", "refs": [..], "refs_note", "notes"}]}
Image paths are relative to deck.json. One fixed design, 16:9, Calibri.
"""
import json, os, sys
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image

INK = RGBColor(0x11, 0x18, 0x27)
GREY = RGBColor(0x6B, 0x72, 0x80)
LIGHT = RGBColor(0xF3, 0xF4, 0xF6)
LINE = RGBColor(0xE5, 0xE7, 0xEB)
ACCENT = RGBColor(0x1D, 0x4E, 0xD8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Calibri"
MAX_REFS = 6


def rect(slide, x, y, w, h, fill):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid(); s.fill.fore_color.rgb = fill
    s.line.fill.background()
    s.shadow.inherit = False
    return s


def text(slide, x, y, w, h, lines, size, color=INK, bold=False, align=PP_ALIGN.LEFT, spacing=1.08,
         after=0, anchor=MSO_ANCHOR.TOP):
    """lines: str or list of str or list of (str, dict) for per-paragraph overrides."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    if isinstance(lines, str):
        lines = [lines]
    for i, ln in enumerate(lines):
        opts = {}
        if isinstance(ln, tuple):
            ln, opts = ln
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = opts.get("align", align)
        p.line_spacing = spacing
        p.space_after = Pt(opts.get("after", after))
        r = p.add_run()
        r.text = ln
        f = r.font
        f.name = FONT
        f.size = Pt(opts.get("size", size))
        f.bold = opts.get("bold", bold)
        f.color.rgb = opts.get("color", color)
    return tb


def picture_fit(slide, path, x, y, w, h):
    im = Image.open(path)
    ar = im.width / im.height
    if w / h > ar:
        ph, pw = h, h * ar
    else:
        pw, ph = w, w / ar
    slide.shapes.add_picture(path, Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2), Inches(pw), Inches(ph))


def cell_style(cell, txt, size, bold=False, color=INK, fill=None, align=PP_ALIGN.LEFT):
    cell.text = ""
    tf = cell.text_frame
    tf.word_wrap = True
    cell.margin_left = cell.margin_right = Inches(0.12)
    cell.margin_top = cell.margin_bottom = Inches(0.03)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run(); r.text = txt
    r.font.name = FONT; r.font.size = Pt(size); r.font.bold = bold; r.font.color.rgb = color
    if fill is not None:
        cell.fill.solid(); cell.fill.fore_color.rgb = fill


def sheet_table(slide, rows, x, y, w, h, dup_numbers):
    n = len(rows) + 1
    gf = slide.shapes.add_table(n, 3, Inches(x), Inches(y), Inches(w), Inches(h))
    t = gf.table
    widths = [0.19, 0.64, 0.17]
    for i, fr in enumerate(widths):
        t.columns[i].width = Emu(int(Inches(w) * fr))
    rh = Emu(int(Inches(h) / n))
    for r in t.rows:
        r.height = rh
    size = 16 if n <= 16 else 14
    for c, head in enumerate(["Sheet", "Title", "PDF page"]):
        cell_style(t.cell(0, c), head, size, bold=True, color=WHITE, fill=INK,
                   align=PP_ALIGN.CENTER if c == 2 else PP_ALIGN.LEFT)
    for i, s in enumerate(rows, 1):
        fill = WHITE if i % 2 else LIGHT
        num = s.get("number") or "not readable"
        cell_style(t.cell(i, 0), num + (" *" if num in dup_numbers else ""), size, bold=True, fill=fill)
        cell_style(t.cell(i, 1), s.get("title") or "not readable", size, fill=fill)
        cell_style(t.cell(i, 2), str(s["page"]), size, fill=fill, align=PP_ALIGN.CENTER)
    return gf


def main(deck_path, out):
    base = os.path.dirname(os.path.abspath(deck_path))
    D = json.load(open(deck_path, encoding="utf-8"))
    sheets = sorted(D["sheets"], key=lambda s: s["page"])
    total = D.get("page_count") or len(sheets)
    counts = {}
    for s in sheets:
        counts[s.get("number")] = counts.get(s.get("number"), 0) + 1
    dup = {k for k, v in counts.items() if k and v > 1}

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    # 1. cover
    s = prs.slides.add_slide(blank)
    text(s, 0.7, 0.8, 5.6, 0.4, "DRAWING SET", 16, ACCENT, bold=True)
    text(s, 0.7, 1.3, 5.6, 2.6, D.get("project") or "not readable", 50, INK, bold=True, spacing=0.95,
         anchor=MSO_ANCHOR.TOP)
    sub = D.get("subtitle") or f"{total} pages"
    text(s, 0.7, 4.0, 5.6, 0.9, sub, 24, GREY)
    notes = D.get("notes_for_cover") or []
    if notes:
        text(s, 0.7, 5.0, 5.6, 1.6, [("Heads-up", {"bold": True, "color": INK, "size": 16, "after": 4})] +
             [(n, {}) for n in notes[:3]], 16, GREY)
    rect(s, 6.75, 0, 6.583, 7.5, LIGHT)
    if sheets and sheets[0].get("image"):
        picture_fit(s, os.path.join(base, sheets[0]["image"]), 7.05, 0.6, 6.0, 6.3)

    # 2. sheet list (16 rows per column, two columns per slide)
    per_col = 16
    chunks = [sheets[i:i + per_col] for i in range(0, len(sheets), per_col)]
    for k in range(0, len(chunks), 2):
        s = prs.slides.add_slide(blank)
        text(s, 0.6, 0.45, 8, 0.7, "Sheet list", 36, INK, bold=True)
        text(s, 8.7, 0.6, 4.0, 0.5, f"{len(sheets)} sheets, {total} PDF pages", 18, GREY, align=PP_ALIGN.RIGHT)
        pair = chunks[k:k + 2]
        if len(pair) == 1:
            rows = pair[0]
            h = min(5.6, 0.36 * (len(rows) + 1))
            sheet_table(s, rows, 0.6, 1.35, 12.1, h, dup)
        else:
            for j, rows in enumerate(pair):
                h = min(5.6, 0.34 * (len(rows) + 1))
                sheet_table(s, rows, 0.6 + j * 6.15, 1.35, 5.95, h, dup)
        if dup:
            text(s, 0.6, 6.95, 12.1, 0.4,
                 "* Same sheet number on more than one page: " + ", ".join(sorted(dup)), 14, GREY)

    # 3. one slide per sheet
    for sh in sheets:
        s = prs.slides.add_slide(blank)
        rect(s, 0, 0, 8.05, 7.5, LIGHT)
        if sh.get("image"):
            picture_fit(s, os.path.join(base, sh["image"]), 0.3, 0.35, 7.45, 6.8)
        X, W = 8.45, 4.5
        text(s, X, 0.5, W, 0.35, f"PDF PAGE {sh['page']} OF {total}", 15, ACCENT, bold=True)
        num = sh.get("number") or "not readable"
        text(s, X, 0.85, W, 0.85, num, 54 if len(num) <= 8 else 36, INK, bold=True)
        title = sh.get("title") or "not readable"
        text(s, X, 1.75, W, 0.95, title, 28 if len(title) <= 28 else 24, INK, spacing=0.95)
        rect(s, X, 2.78, W, 0.025, LINE)
        summ = sh.get("summary") or "not readable"
        size = 20 if len(summ) <= 190 else (18 if len(summ) <= 250 else 16)
        text(s, X, 2.95, W, 2.0, summ, size, INK, spacing=1.05)
        refs = sh.get("refs") or []
        text(s, X, 5.05, W, 0.35, "POINTS TO", 14, GREY, bold=True)
        if refs:
            shown = refs[:MAX_REFS] if len(refs) <= MAX_REFS else refs[:MAX_REFS - 1]
            lines = [("→ " + r, {"after": 2}) for r in shown]
            if len(refs) > len(shown):
                lines.append((f"+ {len(refs) - len(shown)} more (see notes)", {"color": GREY}))
            if sh.get("refs_note"):
                lines.append((sh["refs_note"], {"color": GREY, "size": 14}))
            rsize = 17 if len(lines) <= 5 else 15
            text(s, X, 5.4, W, 1.95, lines, rsize, INK, spacing=1.0)
        else:
            text(s, X, 5.4, W, 0.5, "No references to other sheets found", 17, GREY)
        nt = s.notes_slide.notes_text_frame
        nt.text = (f"{num} {title} (PDF page {sh['page']})\n\nReferences:\n" +
                   ("\n".join("- " + r for r in refs) if refs else "- none found") +
                   (f"\n({sh['refs_note']})" if sh.get("refs_note") else "") +
                   (f"\n\nNotes: {sh['notes']}" if sh.get("notes") else ""))

    prs.save(out)
    print(f"saved {out}: {len(prs.slides)} slides ({len(sheets)} sheets)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
