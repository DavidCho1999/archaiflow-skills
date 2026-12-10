"""Find the marks on a marked-up drawing so none get missed.

usage: python find_marks.py <image or pdf> <work_dir> [--page N]

Writes to work_dir:
  overview.jpg          the whole sheet, long side 1600 px
  overview_boxes.jpg    same, with every coloured-ink group boxed and numbered
  ink_NN.jpg            full-resolution close-up of each coloured-ink group (red pen, blue pen, highlighter...)
  tile_rRcC.jpg         the sheet cut into 6 overlapping full-resolution tiles (for pencil or black ink)
  annotations.json      PDF comments / sticky notes / typed markups, word for word (PDF only)
  marks.json            boxes of the ink groups as % of the sheet (x0, y0, x1, y1), in reading order

It finds *where* to look. Claude still reads every close-up and tile by eye.
Pure Pillow + PyMuPDF, no numpy needed.
"""
import json, os, sys
from collections import deque
from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageFilter

Image.MAX_IMAGE_PIXELS = None


def font(size):
    for f in ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
              "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def load(path, page_no, work):
    annots = []
    if path.lower().endswith(".pdf"):
        import pymupdf
        doc = pymupdf.open(path)
        pages = [page_no - 1] if page_no else range(len(doc))
        ims = []
        for i in pages:
            pg = doc[i]
            for a in pg.annots() or []:
                info = a.info or {}
                annots.append({"page": i + 1, "type": a.type[1], "text": (info.get("content") or "").strip(),
                               "author": info.get("title", ""), "date": info.get("modDate", ""),
                               "box_pct": [round(100 * a.rect.x0 / pg.rect.width, 1), round(100 * a.rect.y0 / pg.rect.height, 1),
                                           round(100 * a.rect.x1 / pg.rect.width, 1), round(100 * a.rect.y1 / pg.rect.height, 1)]})
            zoom = 3200 / max(pg.rect.width, pg.rect.height)
            pix = pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), annots=True)
            ims.append((i + 1, Image.frombytes("RGB", (pix.width, pix.height), pix.samples)))
        return ims, annots
    return [(1, Image.open(path).convert("RGB"))], annots


def ink_groups(im):
    """Boxes of saturated (coloured) ink. Returns list of (x0,y0,x1,y1) in pixels."""
    W, H = im.size
    h, s, v = im.convert("HSV").split()
    sm = s.point(lambda p: 255 if p > 90 else 0)
    vm = v.point(lambda p: 255 if p > 70 else 0)
    mask = ImageChops.multiply(sm, vm)
    step = max(4, round(max(W, H) / 700))
    gw, gh = W // step, H // step
    small = mask.resize((gw, gh), Image.BOX).point(lambda p: 255 if p > 10 else 0)
    small = small.filter(ImageFilter.MaxFilter(3))  # join pen strokes that belong together
    px = small.load()
    seen = bytearray(gw * gh)
    boxes = []
    for y in range(gh):
        for x in range(gw):
            if px[x, y] and not seen[y * gw + x]:
                q = deque([(x, y)]); seen[y * gw + x] = 1
                x0 = x1 = x; y0 = y1 = y; n = 0
                while q:
                    cx, cy = q.popleft(); n += 1
                    x0, x1, y0, y1 = min(x0, cx), max(x1, cx), min(y0, cy), max(y1, cy)
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < gw and 0 <= ny < gh and px[nx, ny] and not seen[ny * gw + nx]:
                            seen[ny * gw + nx] = 1; q.append((nx, ny))
                if n >= 6:
                    boxes.append([x0 * step, y0 * step, (x1 + 1) * step, (y1 + 1) * step])
    # merge boxes that touch or nearly touch
    pad = max(W, H) * 0.006
    merged = True
    while merged:
        merged = False
        out = []
        for b in boxes:
            for o in out:
                if b[0] - pad < o[2] and o[0] - pad < b[2] and b[1] - pad < o[3] and o[1] - pad < b[3]:
                    o[0], o[1], o[2], o[3] = min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])
                    merged = True
                    break
            else:
                out.append(list(b))
        boxes = out
    # reading order: top to bottom in bands, then left to right
    band = H / 8
    boxes.sort(key=lambda b: (int(b[1] // band), b[0]))
    return boxes


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    page = None
    if "--page" in sys.argv:
        page = int(sys.argv[sys.argv.index("--page") + 1])
        args = [a for a in args if a != str(page)]
    src, work = args[0], args[1]
    os.makedirs(work, exist_ok=True)
    ims, annots = load(src, page, work)
    result = {"source": os.path.abspath(src), "pages": []}
    for pno, im in ims:
        pre = "" if len(ims) == 1 else f"p{pno:02d}_"
        W, H = im.size
        sc = 1600 / max(W, H)
        ov = im.resize((round(W * sc), round(H * sc)), Image.LANCZOS)
        ov.save(f"{work}/{pre}overview.jpg", quality=88)
        boxes = ink_groups(im)
        ovb = ov.copy(); d = ImageDraw.Draw(ovb); f = font(22)
        marks = []
        for k, b in enumerate(boxes, 1):
            m = max(W, H) * 0.015
            c = [max(0, b[0] - m), max(0, b[1] - m), min(W, b[2] + m), min(H, b[3] + m)]
            crop = im.crop(tuple(int(v) for v in c))
            if max(crop.size) < 700:  # small marks: enlarge so handwriting is readable
                s2 = 700 / max(crop.size)
                crop = crop.resize((round(crop.width * s2), round(crop.height * s2)), Image.LANCZOS)
            crop.save(f"{work}/{pre}ink_{k:02d}.jpg", quality=92)
            r = [v * sc for v in c]
            d.rectangle(r, outline=(0, 90, 255), width=3)
            d.rectangle([r[0], r[1] - 26, r[0] + 44, r[1]], fill=(0, 90, 255))
            d.text((r[0] + 5, r[1] - 26), f"{k}", fill="white", font=f)
            marks.append({"ink_group": k, "file": f"{pre}ink_{k:02d}.jpg",
                          "box_pct": [round(100 * c[0] / W, 1), round(100 * c[1] / H, 1), round(100 * c[2] / W, 1), round(100 * c[3] / H, 1)]})
        ovb.save(f"{work}/{pre}overview_boxes.jpg", quality=88)
        # 3 x 2 overlapping tiles at full resolution
        cols, rows, ol = 3, 2, 0.08
        tw, th = W / cols, H / rows
        for r in range(rows):
            for c in range(cols):
                box = (int(max(0, c * tw - ol * tw)), int(max(0, r * th - ol * th)),
                       int(min(W, (c + 1) * tw + ol * tw)), int(min(H, (r + 1) * th + ol * th)))
                im.crop(box).save(f"{work}/{pre}tile_r{r + 1}c{c + 1}.jpg", quality=90)
        result["pages"].append({"page": pno, "size_px": [W, H], "ink_groups": marks})
        print(f"page {pno}: {W}x{H}px, coloured-ink groups found: {len(marks)}")
        for m in marks:
            print(f"  #{m['ink_group']:>2}  box % {m['box_pct']}  -> {m['file']}")
    if annots:
        with open(f"{work}/annotations.json", "w", encoding="utf-8") as fh:
            json.dump(annots, fh, indent=1, ensure_ascii=False)
        print(f"PDF comments / markups found: {len(annots)} (annotations.json)")
    with open(f"{work}/marks.json", "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1)
    print("look at: overview_boxes.jpg, every ink_NN.jpg, and the tiles for pencil or black ink")


if __name__ == "__main__":
    main()
