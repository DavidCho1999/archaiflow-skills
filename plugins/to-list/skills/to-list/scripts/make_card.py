"""Draw the to-do list as one clean phone screen (1080 x 1920 PNG) plus the HTML behind it.

usage: python make_card.py <todo.json> <out.png>

todo.json:
{
  "title": "A101 Floor Plan",              # what was marked up
  "source": "A101-redlines.jpg",           # file name, shown small
  "items": [
    {"n": 1, "task": "Add a sink and dishwasher to the Break Room",
     "where": "Break Room 3C05, top middle", "status": "do"},        # do | ask | unreadable
    {"n": 2, "task": "Circle around the column, no words", "where": "Column at grid D/2",
     "status": "ask", "question": "What should change here?"},
    {"n": 3, "task": "? Can't read the scribble above '2 HR WALL HERE?'", "where": "Left of Server Room",
     "status": "unreadable"}
  ]
}
Text shrinks to fit one screen. Headless Chrome via Playwright (channel="chrome", else Chromium).
"""
import html, json, os, sys
from playwright.sync_api import sync_playwright

PILL = {"do": ("Do as drawn", "#DCFCE7", "#166534"),
        "ask": ("Ask first", "#FEF3C7", "#92400E"),
        "unreadable": ("? Can't read", "#FEE2E2", "#991B1B")}


def build(d):
    items = d["items"]
    c = {k: sum(1 for i in items if i.get("status") == k) for k in PILL}
    rows = []
    for i in items:
        label, bg, fg = PILL.get(i.get("status"), PILL["ask"])
        q = f'<div class="q">{html.escape(i["question"])}</div>' if i.get("question") else ""
        rows.append(f'''<div class="item">
  <div class="num">{i.get("n", "")}</div>
  <div class="body">
    <div class="task">{html.escape(i["task"])}</div>
    <div class="where">{html.escape(i.get("where", ""))}</div>{q}
    <span class="pill" style="background:{bg};color:{fg}">{label}</span>
  </div></div>''')
    counts = (f'<b>{len(items)}</b> marks &nbsp;·&nbsp; <span style="color:#166534">{c["do"]} do</span> &nbsp;·&nbsp; '
              f'<span style="color:#92400E">{c["ask"]} ask</span> &nbsp;·&nbsp; <span style="color:#991B1B">{c["unreadable"]} can\'t read</span>')
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;background:#fff}}
#card{{width:1080px;height:1920px;box-sizing:border-box;padding:96px 72px 64px;font-family:"Segoe UI",Inter,Arial,sans-serif;
  color:#111827;display:flex;flex-direction:column;overflow:hidden}}
#fit{{font-size:var(--f,34px)}}
.kicker{{font-size:.82em;font-weight:700;letter-spacing:.08em;color:#B91C1C}}
h1{{font-size:2.05em;line-height:1.05;margin:.18em 0 .25em;font-weight:800}}
.counts{{font-size:.9em;color:#374151;padding-bottom:.7em;border-bottom:3px solid #111827;margin-bottom:.35em}}
.item{{display:flex;gap:.6em;padding:.62em 0;border-bottom:2px solid #E5E7EB}}
.num{{flex:0 0 1.55em;height:1.55em;border-radius:50%;background:#111827;color:#fff;font-weight:800;
  display:flex;align-items:center;justify-content:center;font-size:.92em;margin-top:.05em}}
.body{{flex:1}}
.task{{font-weight:650;line-height:1.18}}
.where{{color:#4B5563;font-size:.74em;margin-top:.15em;line-height:1.2}}
.q{{color:#92400E;font-size:.74em;margin-top:.15em;line-height:1.2}}
.pill{{display:inline-block;margin-top:.32em;font-size:.66em;font-weight:700;padding:.18em .7em;border-radius:999px}}
.foot{{margin-top:auto;font-size:22px;color:#9CA3AF;padding-top:18px}}
</style></head><body><div id="card"><div id="fit">
<div class="kicker">TO-DO FROM MARKUPS</div>
<h1>{html.escape(d.get("title", ""))}</h1>
<div class="counts">{counts}</div>
{"".join(rows)}
</div><div class="foot">{html.escape(d.get("source", ""))}</div></div>
<script>
const card=document.getElementById('card'), fit=document.getElementById('fit');
let f=40; fit.style.setProperty('--f', f+'px');
while (f>18 && fit.scrollHeight > card.clientHeight-96-64-60) {{ f-=1; fit.style.setProperty('--f', f+'px'); }}
document.body.dataset.font=f;
</script></body></html>'''


def main(src, out):
    d = json.load(open(src, encoding="utf-8"))
    hp = os.path.splitext(out)[0] + ".html"
    with open(hp, "w", encoding="utf-8") as f:
        f.write(build(d))
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome", headless=True)
        except Exception:
            b = p.chromium.launch(headless=True)
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.goto("file:///" + os.path.abspath(hp).replace("\\", "/"))
        pg.wait_for_timeout(400)
        fs = pg.evaluate("document.body.dataset.font")
        pg.locator("#card").screenshot(path=out)
        b.close()
    print(f"saved {out} (1080x1920, base font {fs}px)")
    if int(fs) < 26:
        print("warning: long list, text is small. Consider shorter task lines.")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
