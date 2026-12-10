"""Get any table source ready to read.

usage: python look.py <file> <work_dir>

- PDF:   per page pNN.png (long side 2400 px), pNN_words.txt (text layer), and
         pNN_tables.json: PyMuPDF's own table finder (cells as printed in the text layer).
         The text layer is exact when it exists; the picture shows the layout.
- image: zoom_NN.png horizontal bands, enlarged so small table text is readable,
         plus overview.png. (Phone photos, screenshots, scans.)
- xlsx / xls / csv: cells.txt, every non-empty cell with its address, plus merged ranges.

Claude reads these, then writes tables.json for write_xlsx.py.
"""
import json, os, sys
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def do_pdf(path, work):
    import pymupdf
    doc = pymupdf.open(path)
    for i, pg in enumerate(doc):
        tag = f"p{i + 1:02d}"
        z = 2400 / max(pg.rect.width, pg.rect.height)
        pg.get_pixmap(matrix=pymupdf.Matrix(z, z)).save(f"{work}/{tag}.png")
        txt = pg.get_text()
        with open(f"{work}/{tag}_words.txt", "w", encoding="utf-8") as f:
            f.write(txt)
        found = []
        try:
            tabs = pg.find_tables()
            for t in tabs.tables:
                rows = t.extract()
                if len(rows) < 2:
                    continue
                b = t.bbox
                found.append({"box_pct": [round(100 * b[0] / pg.rect.width, 1), round(100 * b[1] / pg.rect.height, 1),
                                          round(100 * b[2] / pg.rect.width, 1), round(100 * b[3] / pg.rect.height, 1)],
                              "rows": rows})
                # close-up of each table for checking by eye
                clip = pymupdf.Rect(b) + (-10, -30, 10, 10)
                zz = min(4.0, 2000 / max(clip.width, 1))
                pg.get_pixmap(matrix=pymupdf.Matrix(zz, zz), clip=clip).save(f"{work}/{tag}_table{len(found)}.png")
        except Exception as e:
            found.append({"error": str(e)})
        with open(f"{work}/{tag}_tables.json", "w", encoding="utf-8") as f:
            json.dump(found, f, indent=1, ensure_ascii=False)
        print(f"page {i + 1}: text layer {'yes' if len(txt.strip()) > 20 else 'NO (read the picture)'}; "
              f"tables found by PyMuPDF: {len([t for t in found if 'rows' in t])}")


def do_image(path, work):
    im = Image.open(path).convert("RGB")
    W, H = im.size
    s = 1600 / max(W, H)
    im.resize((round(W * s), round(H * s)), Image.LANCZOS).save(f"{work}/overview.png")
    # bands about 1/4 of the height with overlap; enlarge so each band is ~2400 px wide
    n = 1 if H < 500 else (2 if H < 1100 else 4)
    if W / max(H, 1) > 3:  # very wide crop: also cut into left/right halves
        cols = 2
    else:
        cols = 1
    bh, bw = H / n, W / cols
    k = 0
    for r in range(n):
        for c in range(cols):
            box = (int(max(0, c * bw - 0.06 * bw)), int(max(0, r * bh - 0.12 * bh)),
                   int(min(W, (c + 1) * bw + 0.06 * bw)), int(min(H, (r + 1) * bh + 0.12 * bh)))
            crop = im.crop(box)
            sc = min(3.0, max(1.0, 2400 / crop.width))
            crop = crop.resize((round(crop.width * sc), round(crop.height * sc)), Image.LANCZOS)
            k += 1
            crop.save(f"{work}/zoom_{k:02d}.png")
            print(f"zoom_{k:02d}.png  covers x {box[0]}-{box[2]}, y {box[1]}-{box[3]} (x{sc:.1f})")
    print(f"image {W}x{H}px -> overview.png + {k} zoomed parts")


def do_sheet(path, work):
    lines = []
    if path.lower().endswith(".csv"):
        import csv
        with open(path, newline="", encoding="utf-8-sig") as f:
            for r, row in enumerate(csv.reader(f), 1):
                for c, v in enumerate(row, 1):
                    if v.strip():
                        lines.append(f"R{r}C{c}: {v}")
    else:
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        for ws in wb.worksheets:
            lines.append(f"=== sheet '{ws.title}'  size {ws.max_row} rows x {ws.max_column} cols")
            if ws.merged_cells.ranges:
                lines.append("merged: " + ", ".join(str(m) for m in ws.merged_cells.ranges))
            for row in ws.iter_rows():
                for cell in row:
                    if cell.value is not None and str(cell.value).strip() != "":
                        lines.append(f"{cell.coordinate}: {cell.value!r}")
    with open(f"{work}/cells.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"cells.txt: {len(lines)} lines")


def main(path, work):
    os.makedirs(work, exist_ok=True)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        do_pdf(path, work)
    elif ext in (".xlsx", ".xlsm", ".xls", ".csv"):
        do_sheet(path, work)
    else:
        do_image(path, work)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
