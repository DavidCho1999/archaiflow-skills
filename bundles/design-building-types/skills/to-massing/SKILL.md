---
name: to-massing
description: "Read the Revit model that is open now and draw how its shape comes together, as six white study-model panels on one board (Block, Carve, Step, Roof, Openings, Final), with measured captions. Reads walls, levels, roofs and openings through the Revit connector and changes nothing in the model. Use when the user types /to-massing, or asks for massing stages, a massing diagram, form steps, or \"how did this shape come together\"."
license: MIT
metadata:
  title: "To Massing"
  summary: "Six white study panels showing how the open Revit model's shape comes together"
  discipline: "design-building-types"
  tags: "Revit, Massing, Diagrams"
---

# to-massing

The open Revit model in, `mass_steps_white.png` (and one SVG per panel) out.

1 Block: the box around every floor, to the top of the walls
2 Carve: what the plan takes out of that box
3 Step: floor by floor, each height band keeps only what its walls enclose
4 Roof: the model's own roofs on the stepped mass
5 Openings: the outside walls as modelled, with windows, doors and glass
6 Final: the whole model

## What you need

- Revit open with the model, and the Revit connector's `execute_revit_code` tool. If you cannot see it, stop and say so in one line.
- Python with `shapely`, `numpy` and `matplotlib`. Install only what is missing. Scripts are in this skill's `scripts/` folder; call them by full path. Work folder: `<model name>-massing/` in the current folder.

## Steps

1. **Read the model** (two read-only calls, each through `execute_revit_code`):

   ```
   from System.IO import File
   OVERRIDE = '{"out": "<work folder>/model.json"}'
   exec(File.ReadAllText(r"<skill folder>\scripts\dump_model.py").replace("\r\n", "\n"))
   ```

   then the same with `mass_export.py` and `{"out": "<work folder>/mesh.json", "tri": 0.5}`. Use forward slashes in the JSON paths.

2. **Draw the panels**: `python scripts/mass_steps.py "<work>/mesh.json" "<work>/model.json" "<work>" --style white --name "<model title>"`.
   It answers `STEPS|{...}` with the block size, the height bands, the area carved out and the overlap check
   (`iou_mass_vs_model`: the stepped mass with roofs against the model, as seen from the same camera).

3. **Look at `mass_steps_white.png`** before you answer. Panel 4 should read like panel 6. If the overlap is under 0.6,
   or a panel is empty, say which panel looks wrong. The camera looks from the south-west (`--az 225`); another side
   is `--az 135`, `315` or `45` if the user asks.

## Answer

Two or three plain sentences: the block size and height, how many height bands, how much the plan carves out, and the
roofs. Say plainly that this is a reading of the final shape from the model, not the order the designer worked in.

## If a helper script can't run

The Revit steps run inside Revit through the connector; `mass_steps.py` needs Python with `shapely`, `numpy` and
`matplotlib` on the same computer, because it reads the files Revit just wrote. Try `pip install` once. If Python
still cannot run there (for example in a sandbox that cannot see your disk), stop and say so in one line, with what
to install. Never draw the panels from a guess.

## Never

- Never change the model. Every Revit call in this skill only reads.
- Never call the panels the real design history.
