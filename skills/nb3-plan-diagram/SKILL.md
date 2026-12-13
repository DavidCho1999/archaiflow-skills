---
name: nb3-plan-diagram
description: "A plan diagram by room type, in soft colours, with Nano Banana 3. Run only when the user types /nb3-plan-diagram."
license: MIT
metadata:
  title: "Plan Diagram"
  summary: "A plan diagram by room type, in soft colours"
  discipline: "visualization"
  tags: "Visualization, Revit, Nano Banana 3"
  disable-model-invocation: "true"
---

# Plan Diagram (/nb3-plan-diagram)

A plan diagram by room type, in soft colours.

Needs the Revit MCP and an image tool the user has connected. An MCP that runs Nano Banana 3 works best; other image models work, with different results. Look for it in your own tools. If something is missing, say what to connect and stop.

## Steps

1. Copy the floor plan of the level the user names, hide annotations, and read each room's type or department.
2. Export the plan twice at about 2000 px wide: plain, and with each room filled in the flat colour of its type. Cut one mask per type.
3. Run Nano Banana 3 with the plain export as the first image and the masks, asking it to turn the masked rooms into a clean plan diagram: one soft flat colour per room type, thin dark walls, no textures, and a small legend with the type names.
4. Keep every line, edge and object exactly where Revit drew it, and keep everything outside the masks unchanged.

## Rules

- Work on copies of the user's views and never save the model.
- Before anything goes to the image tool, say what will be sent and what it costs, and wait for a yes.
- Keep every export, mask, result and prompt in `<model name>-nb3/nb3-plan-diagram-<date and time>/` next to the model file.
- Revit exports: load `scripts/revit_helpers.py` with `OUT = r"<run folder>"` set first.
- Masks: `python scripts/nb3kit.py masks <plain.png> <key.png> <run folder>`. If the image tool takes no mask, send the mask as an extra image and add "Change only the area that is white in the mask image."
- Check each result with `python scripts/nb3kit.py check <in.png> <result.png> <mask.png>` and show the numbers. If lines moved or parts were invented, say so and offer one more run.
- Stop after 10 minutes or two failed jobs, and tell the user what happened.
