"""Turn the editor's edits.json into Nano Banana 3 inputs, one job per edit.
usage: python make_masks.py <run folder>
Reads layers.json, edits.json and render.png from the run folder and writes, per edit:
  job_<n>_mask.png   white = where Nano Banana 3 may paint (the layer, grown by 12 px;
                     for a move, the old place and the new place together)
  job_<n>_guide.png  for a move: the render with the layer pasted at its new place
  jobs.json          what each job is, its prompt and its files
A moved layer only holds the pixels that were visible, so the old place must be
redrawn by Nano Banana 3 (whatever was hidden behind the object), not filled from
the background layer. That is why every edit goes through a masked job."""
import json, os, sys
from PIL import Image, ImageChops, ImageFilter

run = sys.argv[1]
L = json.load(open(os.path.join(run, "layers.json"), encoding="utf-8"))
E = json.load(open(os.path.join(run, "edits.json"), encoding="utf-8"))
render = Image.open(os.path.join(run, L.get("render", "render.png"))).convert("RGB")
W, H = render.size
sx, sy = W / L["size"][0], H / L["size"][1]


def layer_alpha(lay, dx=0, dy=0):
    im = Image.open(os.path.join(run, lay["file"])).convert("RGBA").resize((round(lay["w"] * sx), round(lay["h"] * sy)))
    a = Image.new("L", (W, H), 0)
    a.paste(im.split()[3], (round((lay["x"] + dx) * sx), round((lay["y"] + dy) * sy)))
    return a, im


def grow(a, px=12):
    return a.point(lambda v: 255 if v > 20 else 0).filter(ImageFilter.MaxFilter(px * 2 + 1))


jobs = []
for m in E.get("moves", []):
    lay = L["layers"][m["i"]]
    old, _ = layer_alpha(lay)
    new, im = layer_alpha(lay, m["dx"], m["dy"])
    n = len(jobs)
    grow(ImageChops.lighter(old, new)).save(os.path.join(run, f"job_{n}_mask.png"))
    guide = render.copy(); guide.paste(im, (round((lay["x"] + m["dx"]) * sx), round((lay["y"] + m["dy"]) * sy)), im)
    guide.save(os.path.join(run, f"job_{n}_guide.png"))
    jobs.append({"kind": "move", "label": lay["label"], "mask": f"job_{n}_mask.png", "images": [L.get("render", "render.png"), f"job_{n}_guide.png"],
                 "prompt": f"Move the {lay['label']} to the place shown in image 2. Redraw everything that was behind it at its old place (floor, furniture, walls) so it matches the room, and give it a soft contact shadow at the new place. Keep everything outside the mask exactly as it is."})
for h in E.get("hidden", []):
    lay = L["layers"][h["i"]]; a, _ = layer_alpha(lay); n = len(jobs)
    grow(a).save(os.path.join(run, f"job_{n}_mask.png"))
    jobs.append({"kind": "remove", "label": lay["label"], "mask": f"job_{n}_mask.png", "images": [L.get("render", "render.png")],
                 "prompt": f"Remove the masked {lay['label']} and fill in what is behind it so it matches the room. Keep everything outside the mask exactly as it is."})
for c in E.get("changes", []):
    lay = L["layers"][c["i"]]; a, _ = layer_alpha(lay); n = len(jobs)
    grow(a, 8).save(os.path.join(run, f"job_{n}_mask.png"))
    jobs.append({"kind": "change", "label": lay["label"], "mask": f"job_{n}_mask.png", "images": [L.get("render", "render.png")],
                 "prompt": f"Make only the masked {lay['label']} {c['text']}, with real light and shadow. Keep its shape, and keep everything outside the mask exactly as it is."})
json.dump(jobs, open(os.path.join(run, "jobs.json"), "w", encoding="utf-8"), indent=1)
print(f"{len(jobs)} jobs written to jobs.json")
