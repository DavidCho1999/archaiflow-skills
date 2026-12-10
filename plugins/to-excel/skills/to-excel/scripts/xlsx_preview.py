"""Picture of an .xlsx sheet as a spreadsheet grid, sized for a phone screen.

usage: python xlsx_preview.py <file.xlsx> <out_dir> [--sheet NAME] [--width 1080] [--height 1920]

One PNG per sheet (Notes sheet skipped unless asked): column letters, row numbers,
grid lines, bold frozen header, numbers right-aligned, '?' cells yellow, sheet tabs at the
bottom. Text shrinks until the table fits the width. Headless Chrome via Playwright.
"""
import argparse, html, os, re
import openpyxl
from openpyxl.utils import get_column_letter
from playwright.sync_api import sync_playwright


def page_html(wb, ws, W, H):
    rows = list(ws.iter_rows(values_only=True))
    ncol = ws.max_column
    letters = "".join(f"<th class='cl'>{get_column_letter(c)}</th>" for c in range(1, ncol + 1))
    body = []
    for r_i, row in enumerate(rows, 1):
        tds = []
        for c_i in range(ncol):
            v = row[c_i] if c_i < len(row) else None
            cls = []
            if r_i == 1:
                cls.append("hd")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cls.append("num"); txt = f"{v:,}" if isinstance(v, int) and abs(v) >= 10000 else str(v)
            else:
                txt = "" if v is None else str(v)
            if txt == "?":
                cls.append("q")
            if len(txt) > 26 or r_i == 1:
                cls.append("w")
            tds.append(f"<td class='{' '.join(cls)}'><div>{html.escape(txt)}</div></td>")
        body.append(f"<tr><th class='rn'>{r_i}</th>{''.join(tds)}</tr>")
    tabs = "".join(f"<span class='tab{' on' if s.title == ws.title else ''}'>{html.escape(s.title)}</span>"
                   for s in wb.worksheets)
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;background:#fff}}
#scr{{width:{W}px;height:{H}px;display:flex;flex-direction:column;font-family:Calibri,"Segoe UI",Arial,sans-serif;overflow:hidden;background:#fff}}
#top{{flex:0 0 auto;padding:34px 28px 22px;border-bottom:1px solid #D0D0D0;background:#FAFAFA}}
#top .f{{font:600 30px "Segoe UI",Arial,sans-serif;color:#1F2937}}
#top .s{{font:400 22px "Segoe UI",Arial,sans-serif;color:#6B7280;margin-top:4px}}
#grid{{flex:1;overflow:hidden;position:relative}}
table{{border-collapse:collapse;font-size:var(--f,24px);color:#111}}
th,td{{border:1px solid #D9D9D9;padding:.32em .45em;vertical-align:top}}
td div{{white-space:nowrap;line-height:1.18;min-height:1.18em}}
td.w div{{max-width:var(--mw,330px);white-space:normal}}
th.cl{{background:#F3F3F3;color:#666;font-weight:400;font-size:.72em;padding:.2em .4em;text-align:center}}
th.rn{{background:#F3F3F3;color:#666;font-weight:400;font-size:.72em;min-width:2.2em;text-align:center;vertical-align:middle}}
th.corner{{background:#E9E9E9}}
td.hd{{font-weight:700;background:#F2F2F2;border-bottom:3px solid #404040;vertical-align:bottom}}
td.num{{text-align:right}}
td.q{{background:#FFF2CC;font-weight:700;text-align:center}}
tr.empty td{{height:1.2em}}
#tabs{{flex:0 0 auto;display:flex;gap:4px;padding:0 16px;border-top:1px solid #C8C8C8;background:#F3F3F3;height:78px;align-items:flex-start}}
.tab{{font:400 24px "Segoe UI",Arial,sans-serif;color:#444;padding:16px 22px 14px}}
.tab.on{{background:#fff;color:#107C41;font-weight:700;border-bottom:4px solid #107C41}}
</style></head><body><div id="scr">
<div id="top"><div class="f">{html.escape(os.path.basename(wb_path_holder[0]))}</div><div class="s">Sheet: {html.escape(ws.title)} &nbsp;·&nbsp; {len(rows) - 1} rows</div></div>
<div id="grid"><table id="t"><thead><tr><th class="corner"></th>{letters}</tr></thead><tbody id="b">{''.join(body)}</tbody></table></div>
<div id="tabs">{tabs}</div></div>
<script>
const t=document.getElementById('t'), g=document.getElementById('grid'), root=document.documentElement;
let f=26, mw=340;
root.style.setProperty('--f', f+'px'); root.style.setProperty('--mw', mw+'px');
while (t.offsetWidth > g.clientWidth && f > 13) {{
  f -= 1; mw = Math.max(200, mw - 8);
  root.style.setProperty('--f', f+'px'); root.style.setProperty('--mw', mw+'px');
}}
// fill the rest of the screen with empty grid rows, like a real sheet
const b=document.getElementById('b'); const n={ncol}; let r={len(rows)};
while (t.offsetHeight < g.clientHeight && r < 400) {{
  r += 1; const tr=document.createElement('tr'); tr.className='empty';
  tr.innerHTML='<th class="rn">'+r+'</th>'+'<td><div></div></td>'.repeat(n); b.appendChild(tr);
}}
document.body.dataset.font=f; document.body.dataset.fits = (t.offsetWidth <= g.clientWidth) ? '1' : '0';
</script></body></html>'''


wb_path_holder = [""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx"); ap.add_argument("out")
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    wb_path_holder[0] = a.xlsx
    wb = openpyxl.load_workbook(a.xlsx)
    sheets = [wb[a.sheet]] if a.sheet else [s for s in wb.worksheets if s.title != "Notes"]
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome", headless=True)
        except Exception:
            b = p.chromium.launch(headless=True)
        pg = b.new_page(viewport={"width": a.width, "height": a.height})
        for ws in sheets:
            hp = os.path.join(a.out, "_preview.html")
            with open(hp, "w", encoding="utf-8") as f:
                f.write(page_html(wb, ws, a.width, a.height))
            pg.goto("file:///" + os.path.abspath(hp).replace("\\", "/"))
            pg.wait_for_timeout(400)
            fs, fits = pg.evaluate("[document.body.dataset.font, document.body.dataset.fits]")
            name = re.sub(r"[^A-Za-z0-9_-]+", "-", ws.title).strip("-") or "sheet"
            out = os.path.join(a.out, f"{name}.png")
            pg.locator("#scr").screenshot(path=out)
            os.remove(hp)
            print(f"saved {out} (font {fs}px, fits width: {'yes' if fits == '1' else 'NO'})")
        b.close()


if __name__ == "__main__":
    main()
