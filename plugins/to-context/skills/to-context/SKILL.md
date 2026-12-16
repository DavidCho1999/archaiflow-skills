---
name: to-context
description: "Build the real neighbourhood around the Revit model that is open now, inside Revit - every building from the City of Toronto 3D massing with its real roof shape (pitched or flat), or from OpenStreetMap outside Toronto, roads, sidewalks, parks, street trees and road paint - placed by the model's own location and true north, then a white study-model aerial and a close-up with the model in orange. Use when the user types /to-context, or asks for a context model, the buildings around the site, a neighbourhood model or a context aerial."
license: MIT
metadata:
  title: "To Context"
  summary: "Build the real buildings, roads and trees around the open Revit model"
  discipline: "code-life-safety"
  tags: "Revit, Site, 3D"
---

# to-context

The open Revit model in; the city around it added as native Revit elements, plus two 3D views and their pictures out.

## What you need

- Revit open with the model, and the Revit connector's `execute_revit_code` tool. If you cannot see it, stop and say so.
- The model's location and true north set (Manage > Location, and Project North vs True North). Check it in step 1:
  if the latitude/longitude is still Revit's default, stop and ask the user to set it.
- Python with `requests`, `shapely`, `numpy`, `Pillow`. City of Toronto open data (optional, for property lines and real roof heights) in
  `C:/Users/<you>/Documents/Atlas/context/toronto_open`, or the folder in `TORONTO_OPEN` (3D massing, property boundaries, edge of roadway, sidewalks,
  street trees, green spaces). Scripts are in this skill's `scripts/` folder; call them by full path.
  Work folder: `<model name>-context/` in the current folder.

## Steps

Revit calls go through `execute_revit_code` like this (forward slashes in the JSON):

```
from System.IO import File
OVERRIDE = '{...}'
exec(File.ReadAllText(r"<skill folder>\scripts\<script>.py").replace("\r\n", "\n"))
```

1. **Where the model is** (read only): `house_info.py` with `{"out": "<work>/house.json"}`. It prints the floor
   outlines and the centre. Read `lat`, `lon` from `house.json`.
2. **Fetch the city** (about 40 s): `python scripts/context_fetch.py <lat> <lon> 300 "<work>/city" <toronto_open folder>`.
   If Overpass answers 502, wait a minute and run it again; do not switch sources.
3. **Place it on the model**: `python scripts/context_to_house.py "<work>/city" "<work>/house.json" "<work>/model_ctx.json"`,
   then `python scripts/tree_size.py "<work>/model_ctx.json" "<work>/house.json"` (no tree within 3 m of a building).
4. **Build it in Revit**, one call per part, in this order: `ctx_build.py` with
   `{"ctx": "<work>/model_ctx.json", "part": "floors"}`, then `"part": "buildings"`, `"trees"`, `"markings"`.
   If the model already has elements whose Comments start with `context`, skip this step (it is built).
5. **Views and pictures**: `ctx_views.py` with `{"ctx": ..., "house": ..., "png_dir": "<work>"}`. It makes
   "Context Aerial" and "Context Close-up", hides the context in every other view with one "Context" filter, and
   exports both as PNG.
6. **Look at both PNGs** before you answer. The model must be orange and sit on its own lot, not inside a neighbour.

## Answer

Two or three plain sentences: how many buildings (and how many got pitched or flat roofs), the streets around, the
trees, and the two new views. Name the sources: City of Toronto open data (Open Government Licence - Toronto) and
OpenStreetMap (ODbL).

## If a helper script can't run

The Revit steps run inside Revit through the connector; the fetch and the placement need Python with `requests`,
`shapely` and `numpy` on the same computer. Try `pip install` once. If OpenStreetMap's Overpass server answers 502,
wait a minute and try again. Without the City of Toronto files the buildings still come in, from OpenStreetMap,
with flat roofs; say so in the answer. If Python cannot run at all, stop and say so in one line.

## Never

- Never move, edit or delete anything that was in the model. Only add context elements, the two views and the filter.
- Never guess the location. No location, no context.
