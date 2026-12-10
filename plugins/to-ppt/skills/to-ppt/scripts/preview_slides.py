"""Draw slides of a .pptx into PNGs, read from the .pptx itself (no PowerPoint needed).

usage: python preview_slides.py <deck.pptx> <out_dir> [--slides 1,2,3] [--width 1920]

Supports what build_pptx.py makes: pictures, filled rectangles, text boxes, tables.
Uses headless Chrome through Playwright (channel="chrome"), falls back to Playwright's Chromium.
"""
import argparse, base64, html, os
from pptx import Presentation
from pptx.util import Emu
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE_TYPE
from playwright.sync_api import sync_playwright


def rgb(c, default="#111827"):
    try:
        return "#" + str(c.rgb)
    except Exception:
        return default


def para_html(p, scale):
    al = {PP_ALIGN.CENTER: "center", PP_ALIGN.RIGHT: "right"}.get(p.alignment, "left")
    ls = p.line_spacing if isinstance(p.line_spacing, float) else 1.1
    after = (p.space_after.pt if p.space_after is not None else 0) * scale
    runs = []
    for r in p.runs:
        f = r.font
        size = (f.size.pt if f.size else 18) * scale
        runs.append(f'<span style="font-size:{size:.1f}px;font-weight:{700 if f.bold else 400};'
                    f'color:{rgb(f.color)}">{html.escape(r.text)}</span>')
    if not runs:
        runs = ["&nbsp;"]
    return f'<div style="text-align:{al};line-height:{ls * 1.2:.2f};margin-bottom:{after:.1f}px">{"".join(runs)}</div>'


def frame_html(tf, scale):
    return "".join(para_html(p, scale) for p in tf.paragraphs)


def slide_html(slide, W, H, px):
    out = []
    for sh in slide.shapes:
        x, y, w, h = sh.left * px, sh.top * px, sh.width * px, sh.height * px
        box = f"position:absolute;left:{x:.1f}px;top:{y:.1f}px;width:{w:.1f}px;height:{h:.1f}px;"
        scale = px * 12700  # px per point
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            b64 = base64.b64encode(sh.image.blob).decode()
            out.append(f'<img style="{box}" src="data:{sh.image.content_type};base64,{b64}">')
        elif sh.has_table if hasattr(sh, "has_table") else False:
            t = sh.table
            cols = [c.width * px for c in t.columns]
            rows_html = []
            for r in t.rows:
                cells = []
                for ci, c in enumerate(r.cells):
                    fill = "transparent"
                    try:
                        if c.fill.type == 1:
                            fill = rgb(c.fill.fore_color, "transparent")
                    except Exception:
                        pass
                    pad = f"{c.margin_top * px:.1f}px {c.margin_right * px:.1f}px {c.margin_bottom * px:.1f}px {c.margin_left * px:.1f}px"
                    cells.append(f'<td style="width:{cols[ci]:.1f}px;background:{fill};padding:{pad};'
                                 f'vertical-align:middle;border:1px solid #fff;box-sizing:border-box">{frame_html(c.text_frame, scale)}</td>')
                rows_html.append(f'<tr style="height:{r.height * px:.1f}px">{"".join(cells)}</tr>')
            out.append(f'<table style="{box}height:auto;border-collapse:collapse;table-layout:fixed">{"".join(rows_html)}</table>')
        else:
            bg = ""
            try:
                if sh.fill.type == 1:
                    bg = f"background:{rgb(sh.fill.fore_color)};"
            except Exception:
                pass
            inner = ""
            if sh.has_text_frame and sh.text_frame.text.strip():
                tf = sh.text_frame
                anchor = {MSO_ANCHOR.MIDDLE: "center", MSO_ANCHOR.BOTTOM: "flex-end"}.get(tf.vertical_anchor, "flex-start")
                pad = f"{(tf.margin_top or 0) * px:.1f}px {(tf.margin_right or 0) * px:.1f}px {(tf.margin_bottom or 0) * px:.1f}px {(tf.margin_left or 0) * px:.1f}px"
                inner = (f'<div style="display:flex;flex-direction:column;justify-content:{anchor};height:100%;'
                         f'box-sizing:border-box;padding:{pad}">{frame_html(tf, scale)}</div>')
            out.append(f'<div style="{box}{bg}overflow:visible">{inner}</div>')
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>body{{margin:0}}'
            f'#s{{position:relative;width:{W}px;height:{H}px;background:#fff;overflow:hidden;'
            f'font-family:Calibri,Carlito,"Segoe UI",Arial,sans-serif}}</style></head>'
            f'<body><div id="s">{"".join(out)}</div></body></html>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pptx"); ap.add_argument("out")
    ap.add_argument("--slides", default="")
    ap.add_argument("--width", type=int, default=1920)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    prs = Presentation(a.pptx)
    W = a.width
    px = W / prs.slide_width
    H = round(prs.slide_height * px)
    want = [int(x) for x in a.slides.split(",") if x.strip()] or list(range(1, len(prs.slides) + 1))
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome", headless=True)
        except Exception:
            b = p.chromium.launch(headless=True)
        pg = b.new_page(viewport={"width": W, "height": H})
        for n in want:
            slide = prs.slides[n - 1]
            hp = os.path.join(a.out, f"slide{n:02d}.html")
            with open(hp, "w", encoding="utf-8") as f:
                f.write(slide_html(slide, W, H, px))
            pg.goto("file:///" + os.path.abspath(hp).replace("\\", "/"))
            pg.wait_for_timeout(300)
            pg.locator("#s").screenshot(path=os.path.join(a.out, f"slide{n:02d}.png"))
            os.remove(hp)
            print("saved", os.path.join(a.out, f"slide{n:02d}.png"))
        b.close()


if __name__ == "__main__":
    main()
