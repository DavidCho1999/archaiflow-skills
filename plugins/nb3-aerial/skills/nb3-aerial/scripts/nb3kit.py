"""Small helpers shared by the NB3 x Revit skills. Python 3.8+, Pillow and numpy only.

  python nb3kit.py doctor
      Whether Python has the two packages this script needs (Pillow and numpy).
  python nb3kit.py masks <plain.png> <key.png> <run folder> [--long 2048]
      Crop both exports to the drawing, resize, and cut one black and white mask per
      flat key colour. Writes in.png, key.png, mask_<part>.png, mask_all.png, overlay.jpg
      and masks.json into the run folder.
  python nb3kit.py check <in.png> <out.png> <mask.png>
      How much changed outside the mask, how much stayed the same more than 20 px away
      from it, and how many Revit lines are still there. Prints JSON.
"""
import json, os, shutil, subprocess, sys

# The key colours revit_helpers.py paints, by part name. Other flat colours are kept as mask_<hex>.
KEY = {"roof": (255, 255, 0), "walls": (255, 0, 0), "glazing": (0, 255, 0), "floors": (0, 0, 255),
       "stairs": (0, 255, 255), "doors": (128, 0, 0), "furniture": (0, 128, 255), "structure": (128, 128, 0),
       "ground": (255, 128, 0), "planting": (0, 128, 0), "paving": (128, 0, 255), "ceilings": (255, 0, 255),
       "wood": (128, 64, 0)}


def doctor():
    out = {"python": sys.version.split()[0]}
    for mod in ("PIL", "numpy"):
        try:
            __import__(mod); out[mod] = "ok"
        except ImportError:
            out[mod] = "missing (pip install pillow numpy)"
    print(json.dumps(out, indent=1))


def _np_img(p, mode="RGB"):
    import numpy as np
    from PIL import Image
    return np.asarray(Image.open(p).convert(mode)).astype(int)


def _grow(mask, px):
    """Grow a boolean mask by px pixels (square), with Pillow only."""
    import numpy as np
    from PIL import Image, ImageFilter
    if px <= 0: return mask
    im = Image.fromarray((mask * 255).astype("uint8"))
    while px > 0:
        k = min(px, 12); im = im.filter(ImageFilter.MaxFilter(2 * k + 1)); px -= k
    return np.asarray(im) > 127


def masks(plain, key, run, long_side=2048, pad=40):
    import numpy as np
    from PIL import Image
    os.makedirs(run, exist_ok=True)
    P = Image.open(plain).convert("RGB"); K = Image.open(key).convert("RGB").resize(P.size)
    pa = np.asarray(P).astype(int); ka = np.asarray(K).astype(int)
    ys, xs = np.where((pa.min(2) < 245) | (ka.min(2) < 245))
    if len(xs) == 0: sys.exit("both exports are blank")
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad, pa.shape[1]); y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad, pa.shape[0])
    s = long_side / max(x1 - x0, y1 - y0); size = (int(round((x1 - x0) * s)) // 2 * 2, int(round((y1 - y0) * s)) // 2 * 2)
    Pc = P.crop((x0, y0, x1, y1)).resize(size, Image.LANCZOS); Kc = K.crop((x0, y0, x1, y1)).resize(size, Image.NEAREST)
    Pc.save(os.path.join(run, "in.png")); Kc.save(os.path.join(run, "key.png"))
    kc = np.asarray(Kc).astype(int); used = np.zeros(kc.shape[:2], bool); info = {"size": list(size), "parts": {}}
    def save(name, m):
        Image.fromarray((m * 255).astype("uint8")).save(os.path.join(run, f"mask_{name}.png")); info["parts"][name] = round(float(m.mean() * 100), 2)
    for name, c in KEY.items():
        m = np.abs(kc - np.array(c)).max(2) <= 40
        if m.mean() >= 0.0005: save(name, m); used |= m
    # any other flat colour (for example a room-type colour map): one exact colour covering
    # at least 0.3 percent of the picture; shaded gradients never reach that with one value
    rest = kc[(kc.max(2) - kc.min(2) > 60) & ~used]
    if len(rest):
        cols, counts = np.unique(rest, axis=0, return_counts=True)
        for c in cols[counts / used.size >= 0.003]:
            m = (np.abs(kc - c).max(2) <= 6) & ~used
            if m.mean() >= 0.003: save("%02x%02x%02x" % tuple(int(v) for v in c), m); used |= m
    save("all", used)
    ov = np.asarray(Pc).astype(float); ov[used] = ov[used] * 0.45 + np.array([255, 60, 180]) * 0.55
    Image.fromarray(ov.astype("uint8")).save(os.path.join(run, "overlay.jpg"), quality=88)
    json.dump(info, open(os.path.join(run, "masks.json"), "w"), indent=1)
    print(json.dumps(info, indent=1))


def check(inp, outp, maskp):
    import numpy as np
    from PIL import Image
    A = _np_img(inp).astype(float); S = (A.shape[1], A.shape[0])
    B = np.asarray(Image.open(outp).convert("RGB").resize(S, Image.LANCZOS)).astype(float)
    m = np.asarray(Image.open(maskp).convert("L").resize(S, Image.NEAREST)) > 127
    dif = np.abs(B - A).max(2); far = ~_grow(m, 20)
    lines = A.max(2) < 70; dark = _grow(B.max(2) < 110, 1)
    r = {"changed_outside_mask_pct": round(float((dif[~m] > 20).mean() * 100), 2),
         "same_far_from_mask_pct": round(float((dif[far] <= 8).mean() * 100), 2) if far.any() else None,
         "changed_inside_mask_pct": round(float((dif[m] > 20).mean() * 100), 1) if m.any() else None,
         "revit_lines_kept_pct": round(float((lines & dark).sum() / max(lines.sum(), 1) * 100), 1)}
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] == "doctor": doctor()
    elif a[0] == "masks":
        ls = int(a[a.index("--long") + 1]) if "--long" in a else 2048
        masks(a[1], a[2], a[3], ls)
    elif a[0] == "check": check(a[1], a[2], a[3])
    else: print(__doc__)
