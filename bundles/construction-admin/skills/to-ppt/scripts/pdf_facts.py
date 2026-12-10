"""Read a drawing set PDF and write the facts Claude needs to make the deck.

usage: python pdf_facts.py <set.pdf> <work_dir>

Per page NN (01, 02, ...):
  pNN.png        whole sheet, long side 2000 px (used on the slide)
  pNN_title.png  close-up of the title block (biggest text on the page)
  pNN_refs.png   numbered close-ups of every callout candidate (if any)
  pNN.txt        all text on the page
facts.json      biggest text per page + callout candidates per page

Nothing here decides what is true. It only collects what is printed, so Claude
can look and confirm.
"""
import json, os, re, sys
import pymupdf
from PIL import Image, ImageDraw, ImageFont

SHEET_RE = re.compile(r"^([A-Z]{1,3})[-.]?(\d{1,4})(?:\.\d+)?$")
SMALL_RE = re.compile(r"^[A-Z]?\d{1,3}[A-Z]?$|^[A-Z]$")
SEE_RE = re.compile(r"\b(?:SEE|REFER TO|REF\.?)\s+(?:SHEET|DWG\.?|DRAWING)?\s*([A-Z]{1,3}[-.]?\d{1,4}(?:\.\d+)?)", re.I)


def font(size):
    for f in ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
              "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def render(page, clip, out, long_side=None, dpi=None):
    if long_side:
        r = clip or page.rect
        dpi = 72 * long_side / max(r.width, r.height)
    pix = page.get_pixmap(dpi=max(20, int(dpi)), clip=clip)
    pix.save(out)
    return out


def spans(page):
    out = []
    d = page.get_text("dict")
    for b in d["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                t = s["text"].strip()
                if t:
                    out.append({"text": t, "size": round(s["size"], 1), "bbox": [round(v, 1) for v in s["bbox"]]})
    return out


def main(pdf, work):
    os.makedirs(work, exist_ok=True)
    doc = pymupdf.open(pdf)
    n = len(doc)
    pages = []
    # pass 1: biggest text per page and the sheet-number style of this set
    for i, page in enumerate(doc):
        sp = spans(page)
        sp_sorted = sorted(sp, key=lambda s: -s["size"])
        big = sp_sorted[:10]
        sheet_like = [s["text"] for s in sp_sorted[:15] if SHEET_RE.match(s["text"])]
        pages.append({"page": i + 1, "spans": sp, "biggest_text": [{"text": s["text"], "size": s["size"]} for s in big],
                      "sheet_number_guess": sheet_like[0] if sheet_like else None})
    prefixes, digit_counts = set(), set()
    for p in pages:
        g = p["sheet_number_guess"]
        if g:
            m = SHEET_RE.match(g)
            prefixes.add(m.group(1)[0])
            digit_counts.add(len(m.group(2)))
    sheet_numbers = {}
    for p in pages:
        if p["sheet_number_guess"]:
            sheet_numbers.setdefault(p["sheet_number_guess"], []).append(p["page"])

    for i, page in enumerate(doc):
        P = pages[i]
        tag = f"p{i + 1:02d}"
        W, H = page.rect.width, page.rect.height
        render(page, None, f"{work}/{tag}.png", long_side=2000)
        text = page.get_text()
        with open(f"{work}/{tag}.txt", "w", encoding="utf-8") as f:
            f.write(text)
        P["has_text_layer"] = len(text.strip()) > 20

        # title block close-up: around the biggest text, else bottom-right corner
        sp = P["spans"]
        tb = None
        if sp:
            mx = max(s["size"] for s in sp)
            big = [s for s in sp if s["size"] >= 0.45 * mx]
            x0 = min(s["bbox"][0] for s in big); y0 = min(s["bbox"][1] for s in big)
            x1 = max(s["bbox"][2] for s in big); y1 = max(s["bbox"][3] for s in big)
            if (x1 - x0) < 0.45 * W and (y1 - y0) < 0.6 * H:
                pad = 0.04 * max(W, H)
                tb = pymupdf.Rect(max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad))
        if tb is None:
            tb = pymupdf.Rect(W * 0.78, H * 0.55, W, H) if W >= H else pymupdf.Rect(W * 0.5, H * 0.8, W, H)
        P["title_block_box"] = [round(v) for v in tb]
        render(page, tb, f"{work}/{tag}_title.png", long_side=1100)

        # callout candidates: sheet-like words outside the title block
        words = page.get_text("words")
        cands = []
        for w in words:
            x0, y0, x1, y1, t = w[:5]
            m = SHEET_RE.match(t)
            if not m or not prefixes:
                continue
            if m.group(1)[0] not in prefixes or len(m.group(2)) not in digit_counts:
                continue
            r = pymupdf.Rect(x0, y0, x1, y1)
            if r.intersects(tb):
                continue
            h = y1 - y0
            near = []
            for v in words:
                if v is w:
                    continue
                vt = v[4]
                if not SMALL_RE.match(vt) or SHEET_RE.match(vt) and len(vt) > 3:
                    continue
                cx, cy = (v[0] + v[2]) / 2, (v[1] + v[3]) / 2
                if abs(cx - (x0 + x1) / 2) < 3.0 * h and abs(cy - (y0 + y1) / 2) < 2.6 * h:
                    near.append(vt)
            cands.append({"sheet": t, "near_marks": sorted(set(near)), "box": [round(x0), round(y0), round(x1), round(y1)],
                          "sheet_in_this_set_pages": sheet_numbers.get(t, [])})
        for m in SEE_RE.finditer(text):
            cands.append({"sheet": m.group(1).upper(), "near_marks": [], "box": None, "from_note": m.group(0),
                          "sheet_in_this_set_pages": sheet_numbers.get(m.group(1).upper(), [])})

        # cluster positions so one callout = one close-up
        groups = []
        for c in cands:
            if not c["box"]:
                continue
            cx, cy = (c["box"][0] + c["box"][2]) / 2, (c["box"][1] + c["box"][3]) / 2
            for g in groups:
                if abs(g["cx"] - cx) < 40 and abs(g["cy"] - cy) < 40:
                    g["items"].append(c); break
            else:
                groups.append({"cx": cx, "cy": cy, "items": [c]})
        for k, g in enumerate(groups, 1):
            for c in g["items"]:
                c["closeup"] = k
        P["callout_candidates"] = cands

        if groups:
            groups = groups[:48]
            cell = 260
            cols = 8 if len(groups) > 24 else 6
            rows = (len(groups) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * cell, rows * (cell + 34)), "white")
            dr = ImageDraw.Draw(sheet)
            f = font(24)
            for k, g in enumerate(groups):
                half = 70
                clip = pymupdf.Rect(g["cx"] - half, g["cy"] - half, g["cx"] + half, g["cy"] + half) & page.rect
                pix = page.get_pixmap(dpi=int(72 * cell / (2 * half)), clip=clip)
                im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                x, y = (k % cols) * cell, (k // cols) * (cell + 34)
                sheet.paste(im, (x, y + 34))
                dr.rectangle([x, y + 34, x + cell - 1, y + 34 + cell - 1], outline=(200, 200, 200))
                dr.text((x + 6, y + 4), f"#{k + 1}  " + ", ".join(sorted({c['sheet'] for c in g['items']})), fill=(200, 0, 0), font=f)
            sheet.save(f"{work}/{tag}_refs.png")
            P["refs_image"] = f"{tag}_refs.png"
        del P["spans"]

    facts = {"pdf": os.path.abspath(pdf), "page_count": n,
             "sheet_numbers_found": sheet_numbers,
             "sheet_numbers_used_on_more_than_one_page": {k: v for k, v in sheet_numbers.items() if len(v) > 1},
             "pages": pages}
    with open(f"{work}/facts.json", "w", encoding="utf-8") as f:
        json.dump(facts, f, indent=1, ensure_ascii=False)
    print(f"pages: {n}")
    for p in pages:
        print(f"  page {p['page']:>3}: sheet {p['sheet_number_guess']}  biggest: "
              + " | ".join(b['text'] for b in p['biggest_text'][:5])
              + f"  callouts: {len(p.get('callout_candidates', []))}")
    if facts["sheet_numbers_used_on_more_than_one_page"]:
        print("same sheet number on more than one page:", facts["sheet_numbers_used_on_more_than_one_page"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
