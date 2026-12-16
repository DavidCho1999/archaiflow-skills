---
name: to-site-plan
description: "Turn the Revit model that is open now into a clean site plan of its real place - the buildings, roads, sidewalks, parks and street trees around it (City of Toronto open data, or OpenStreetMap elsewhere), street names along the streets and a true-north arrow, the model in orange - as a Revit plan view and a picture. Places everything by the model's own location and true north. Use when the user types /to-site-plan, or asks for a site plan, a location plan or a plan of the neighbourhood."
license: MIT
metadata:
  title: "To Site Plan"
  summary: "Turn the open Revit model into a site plan of its real place, streets named"
  discipline: "code-life-safety"
  tags: "Revit, Site, Drawings"
---

# to-site-plan

The open Revit model in; a "Site Plan (Context)" plan view and `Site_Plan.png` out.

## What you need

- Revit open with the model, and the Revit connector's `execute_revit_code` tool. If you cannot see it, stop and say so.
- The model's location and true north set (Manage > Location). Check it in step 1: if the latitude/longitude is
  still Revit's default, stop and ask the user to set it.
- Python with `requests`, `shapely`, `numpy`, `Pillow`, and City of Toronto open data (optional, for property lines and real roof heights) in
  `C:/Users/<you>/Documents/Atlas/context/toronto_open`, or the folder in `TORONTO_OPEN`. Scripts are in this skill's `scripts/` folder.
  Work folder: `<model name>-site-plan/` in the current folder.

## Steps

Revit calls go through `execute_revit_code`:

```
from System.IO import File
OVERRIDE = '{...}'
exec(File.ReadAllText(r"<skill folder>\scripts\<script>.py").replace("\r\n", "\n"))
```

1. **Where the model is** (read only): `house_info.py` with `{"out": "<work>/house.json"}`.
2. **The city around it**: if the model has no elements whose Comments start with `context` yet, build them exactly
   as /to-context does: `python scripts/context_fetch.py <lat> <lon> 300 "<work>/city" <toronto_open folder>`,
   `python scripts/context_to_house.py "<work>/city" "<work>/house.json" "<work>/model_ctx.json"`,
   `python scripts/tree_size.py "<work>/model_ctx.json" "<work>/house.json"`, then `ctx_build.py` parts `floors`,
   `buildings`, `trees`, `markings`, and `ctx_views.py` (it also sets the filters this plan uses).
3. **Street names for the plan's frame**: run the placement again with a tighter frame,
   `CROP_M=120,85 python scripts/context_to_house.py "<work>/city" "<work>/house.json" "<work>/model_ctx_plan.json"`
   (set `CROP_M` in the environment the way your shell does it).
4. **The plan**: `ctx_plan.py` with `{"ctx": "<work>/model_ctx_plan.json", "house": "<work>/house.json", "scale": 1000, "png": "<work>/Site_Plan"}`.
5. **Look at the PNG** before you answer: the model in orange on its lot, street names on the streets, the north arrow.

## Answer

Two or three plain sentences: the streets that frame the site, what is around it (parks, the nearest big buildings),
the scale, and the new view's name. Sources: City of Toronto open data (Open Government Licence - Toronto),
OpenStreetMap (ODbL).

## If a helper script can't run

The Revit steps run inside Revit through the connector; the fetch and the placement need Python with `requests`,
`shapely` and `numpy` on the same computer. Try `pip install` once. If OpenStreetMap's Overpass server answers 502,
wait a minute and try again. Without the City of Toronto files the plan still comes out, from OpenStreetMap; say so
in the answer. If Python cannot run at all, stop and say so in one line.

## Never

- Never move, edit or delete anything that was in the model. Only add context elements, views, the filters and the
  plan's text and north arrow.
- Never guess the location.
